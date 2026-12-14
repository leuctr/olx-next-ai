
import json
import logging
import unicodedata
import pandas as pd

from collections import Counter
from pathlib import Path
from datetime import datetime, date, timezone
from openpyxl import load_workbook


# ==================================================
# CONFIGURAÇÕES
# ==================================================

ROOT = Path(__file__).resolve().parents[2]

INPUT_PATH = ROOT / "data/raw/base_candidato/comprovantes/excel"
OUTPUT_PATH = ROOT / "data/bronze"

OUTPUT_PATH.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

MAPEAMENTO_COLUNAS = {
    "protocolo": "protocolo",
    "id": "protocolo",

    "data": "data_pagamento",
    "dt. pagamento": "data_pagamento",
    "data_pgto": "data_pagamento",

    "valor": "valor",
    "valor (r$)": "valor",
    "vlr": "valor",

    "favorecido": "favorecido",
    "fornecedor": "favorecido",
    "razao_social": "favorecido",

    "cnpj": "cnpj",
    "cnpj/cpf": "cnpj",

    "centro de custo": "centro_custo",
    "c. custo": "centro_custo",
    "cc": "centro_custo",

    "forma": "forma_pagamento",
    "meio de pagamento": "forma_pagamento",
    "tipo": "forma_pagamento",

    "conta destino": "conta_destino",
    "dados bancarios": "conta_destino",
    "destino": "conta_destino",

    "via": "via",
    "emissao": "via"
}

CAMPOS_ESPERADOS = set(
    MAPEAMENTO_COLUNAS.values()
)


# ==================================================
# FUNÇÕES AUXILIARES
# ==================================================

def normalizar_texto(valor):
    """Normaliza textos para identificar cabeçalhos."""

    if valor is None:
        return ""

    texto = str(valor).strip().lower()

    texto = unicodedata.normalize("NFKD", texto)

    return "".join(
        c for c in texto
        if not unicodedata.combining(c)
    )


def serializar_valor(valor):
    """Preserva valores em formato compatível com Parquet."""

    if valor is None:
        return None

    if isinstance(valor, (datetime, date)):
        return valor.isoformat()

    return str(valor)


def identificar_layout(cabecalho):
    """Identifica a família de nomenclatura."""

    if "id" in cabecalho:
        return "EXCEL_V2"

    if "data_pgto" in cabecalho:
        return "EXCEL_V3"

    return "EXCEL_V1"


def identificar_cabecalho(aba):
    """Localiza um cabeçalho com os nove campos esperados."""

    for numero, linha in enumerate(
        aba.iter_rows(
            min_row=1,
            max_row=10,
            values_only=True
        ),
        start=1
    ):

        cabecalho = [
            normalizar_texto(v)
            for v in linha
        ]

        mapeadas = [
            MAPEAMENTO_COLUNAS.get(c)
            for c in cabecalho
        ]

        if (
            len(mapeadas) == 9
            and set(mapeadas) == CAMPOS_ESPERADOS
        ):

            return {
                "linha": numero,
                "cabecalho": cabecalho,
                "colunas": mapeadas,
                "layout": identificar_layout(cabecalho)
            }

    return None


def identificar_tipo_linha(valores, cabecalho):
    """Classifica a estrutura de uma linha da planilha."""

    normalizados = [
        normalizar_texto(v)
        for v in valores
    ]

    preenchidos = sum(
        v is not None and str(v).strip() != ""
        for v in valores
    )

    if preenchidos == 0:
        return "LINHA_VAZIA"

    if normalizados == cabecalho:
        return "CABECALHO_REPETIDO"

    # Detecta cabeçalhos repetidos em outra ordenação

    mapeadas = [
        MAPEAMENTO_COLUNAS.get(v)
        for v in normalizados
    ]

    if (
        len(mapeadas) == 9
        and set(mapeadas) == CAMPOS_ESPERADOS
    ):
        return "CABECALHO_REPETIDO"

    if any(
        v in ("total", "total geral", "subtotal")
        for v in normalizados
    ):
        return "TOTALIZACAO_CANDIDATA"

    if preenchidos <= 2:
        return "LINHA_SUSPEITA"

    return "CANDIDATO_PAGAMENTO"


# ==================================================
# EXTRAÇÃO DOS REGISTROS
# ==================================================

def extrair_registro(
    celulas,
    referencia,
    arquivo,
    aba,
    numero,
    epoch,
    data_ingestao
):
    """Extrai os dados e preserva os tipos de origem."""

    mapeadas = referencia["colunas"]

    registro = {}

    for campo, celula in zip(mapeadas, celulas):

        registro[campo] = serializar_valor(
            celula.value
        )

    # Preservar informações de datas e valores

    celula_data = celulas[
        mapeadas.index("data_pagamento")
    ]

    celula_valor = celulas[
        mapeadas.index("valor")
    ]

    registro.update({
        "tipo_data_origem": type(
            celula_data.value
        ).__name__,

        "tipo_valor_origem": type(
            celula_valor.value
        ).__name__,

        "formato_data_excel": getattr(
            celula_data, "number_format", None
        ),

        "formato_valor_excel": getattr(
            celula_valor, "number_format", None
        ),

        "epoch_excel": epoch,

        "arquivo_origem": arquivo.name,
        "aba_origem": aba.title,
        "registro_origem": numero,

        "linha_cabecalho_origem": referencia["linha"],

        "layout_origem": referencia["layout"],

        "status_parsing": "OK",
        "data_ingestao": data_ingestao
    })

    return registro


# ==================================================
# INGESTÃO
# ==================================================

def ingest_excel():
    """Executa a ingestão dos comprovantes Excel."""

    arquivos = sorted(
        INPUT_PATH.glob("*.xlsx")
    )

    if not arquivos:
        raise FileNotFoundError(
            "Nenhum arquivo Excel encontrado"
        )

    pagamentos = []
    rejeitados = []
    linhas_revisao = []
    qualidade_abas = []

    totais = Counter()
    abas_nao_mapeadas = []

    data_ingestao = datetime.now(
        timezone.utc
    ).isoformat()

    for arquivo in arquivos:

        logging.info(
            "Processando: %s",
            arquivo.name
        )

        workbook = load_workbook(
            arquivo,
            read_only=True,
            data_only=True
        )

        try:

            epoch = workbook.epoch.isoformat()

            for aba in workbook.worksheets:

                totais["abas_processadas"] += 1

                # Abas auxiliares: preservar na Raw
                # e registrar a exclusão desta ingestão

                if aba.title.strip().lower() == "aux":

                    totais["abas_auxiliares"] += 1

                    qualidade_abas.append({
                        "arquivo": arquivo.name,
                        "aba": aba.title,
                        "status": "ABA_AUXILIAR",
                        "linhas_declaradas": aba.max_row,
                        "colunas_declaradas": aba.max_column
                    })

                    continue

                referencia = identificar_cabecalho(aba)

                if referencia is None:

                    totais["abas_nao_mapeadas"] += 1

                    abas_nao_mapeadas.append({
                        "arquivo": arquivo.name,
                        "aba": aba.title
                    })

                    qualidade_abas.append({
                        "arquivo": arquivo.name,
                        "aba": aba.title,
                        "status": "CABECALHO_NAO_IDENTIFICADO"
                    })

                    continue

                totais["abas_pagamentos"] += 1

                contagem = Counter()

                contagem["linhas_antes_cabecalho"] = (
                    referencia["linha"] - 1
                )

                contagem["cabecalho_inicial"] = 1

                for numero, celulas in enumerate(
                    aba.iter_rows(
                        min_row=referencia["linha"] + 1
                    ),
                    start=referencia["linha"] + 1
                ):

                    contagem["linhas_analisadas"] += 1

                    valores = [
                        celula.value
                        for celula in celulas
                    ]

                    tipo_linha = identificar_tipo_linha(
                        valores,
                        referencia["cabecalho"]
                    )

                    if tipo_linha == "LINHA_VAZIA":

                        contagem["linhas_vazias"] += 1
                        continue

                    if tipo_linha == "CABECALHO_REPETIDO":

                        contagem["cabecalhos_repetidos"] += 1
                        continue

                    # Preservar totalizações candidatas
                    # separadamente para auditoria

                    if tipo_linha == "TOTALIZACAO_CANDIDATA":

                        contagem["totalizacoes_candidatas"] += 1

                        linhas_revisao.append({
                            "arquivo_origem": arquivo.name,
                            "aba_origem": aba.title,
                            "registro_origem": numero,
                            "motivo": tipo_linha,
                            "linha_original": json.dumps(
                                valores,
                                default=str,
                                ensure_ascii=False
                            )
                        })

                        continue

                    contagem["registros_candidatos"] += 1

                    erros_excel = any(
                        celula.data_type == "e"
                        for celula in celulas
                    )

                    if (
                        tipo_linha == "LINHA_SUSPEITA"
                        or len(celulas) != 9
                        or erros_excel
                    ):

                        contagem["registros_rejeitados"] += 1

                        motivo = (
                            "ERRO_CELULA_EXCEL"
                            if erros_excel
                            else "ESTRUTURA_INVALIDA"
                            if len(celulas) != 9
                            else tipo_linha
                        )

                        rejeitados.append({
                            "arquivo_origem": arquivo.name,
                            "aba_origem": aba.title,
                            "registro_origem": numero,
                            "motivo": motivo,
                            "linha_original": json.dumps(
                                valores,
                                default=str,
                                ensure_ascii=False
                            )
                        })

                        continue

                    registro = extrair_registro(
                        celulas,
                        referencia,
                        arquivo,
                        aba,
                        numero,
                        epoch,
                        data_ingestao
                    )

                    pagamentos.append(registro)

                    contagem["registros_extraidos"] += 1

                # Reconciliação por aba

                total_reconciliado = (
                    contagem["linhas_vazias"]
                    + contagem["cabecalhos_repetidos"]
                    + contagem["totalizacoes_candidatas"]
                    + contagem["registros_extraidos"]
                    + contagem["registros_rejeitados"]
                )

                if (
                    total_reconciliado
                    != contagem["linhas_analisadas"]
                ):
                    raise ValueError(
                        f"Falha de reconciliação: "
                        f"{arquivo.name} / {aba.title}"
                    )

                totais.update(contagem)

                qualidade_abas.append({
                    "arquivo": arquivo.name,
                    "aba": aba.title,
                    "layout": referencia["layout"],
                    "linha_cabecalho": referencia["linha"],
                    "status": "OK",
                    **dict(contagem)
                })

        finally:
            workbook.close()

    # ==================================================
    # CONTROLE DE COBERTURA DAS ABAS
    # ==================================================

    if abas_nao_mapeadas:

        raise ValueError(
            "Abas sem cabeçalho reconhecido: "
            + json.dumps(
                abas_nao_mapeadas,
                ensure_ascii=False
            )
        )

    # ==================================================
    # CONSOLIDAÇÃO
    # ==================================================

    df_pagamentos = pd.DataFrame(pagamentos)

    colunas_auditoria = [
        "arquivo_origem",
        "aba_origem",
        "registro_origem",
        "motivo",
        "linha_original"
    ]

    df_rejeitados = pd.DataFrame(
        rejeitados,
        columns=colunas_auditoria
    )

    df_revisao = pd.DataFrame(
        linhas_revisao,
        columns=colunas_auditoria
    )

    if df_pagamentos.empty:
        raise ValueError(
            "Nenhum pagamento extraído"
        )

    # ==================================================
    # CONTROLES DE QUALIDADE
    # ==================================================

    if totais["registros_candidatos"] != (
        len(df_pagamentos) + len(df_rejeitados)
    ):

        raise ValueError(
            "Divergência na reconciliação dos registros"
        )

    chave_origem = [
        "arquivo_origem",
        "aba_origem",
        "registro_origem"
    ]

    if df_pagamentos.duplicated(
        subset=chave_origem
    ).any():

        raise ValueError(
            "Duplicidade na chave de rastreabilidade"
        )

    # ==================================================
    # GRAVAÇÃO NA BRONZE
    # ==================================================

    df_pagamentos.to_parquet(
        OUTPUT_PATH / "payments_excel.parquet",
        index=False
    )

    df_rejeitados.to_parquet(
        OUTPUT_PATH / "rejected_excel.parquet",
        index=False
    )

    df_revisao.to_parquet(
        OUTPUT_PATH / "review_excel.parquet",
        index=False
    )

    # ==================================================
    # RELATÓRIO DE QUALIDADE
    # ==================================================

    qualidade = {
        "fonte": "EXCEL",
        "data_ingestao": data_ingestao,

        "arquivos_processados": len(arquivos),

        "abas_processadas": totais["abas_processadas"],

        "abas_pagamentos": totais["abas_pagamentos"],

        "abas_auxiliares": totais["abas_auxiliares"],

        "abas_nao_mapeadas": totais["abas_nao_mapeadas"],

        "linhas_antes_cabecalho": (
            totais["linhas_antes_cabecalho"]
        ),

        "cabecalhos_iniciais": (
            totais["cabecalho_inicial"]
        ),

        "cabecalhos_repetidos": (
            totais["cabecalhos_repetidos"]
        ),

        "linhas_vazias": totais["linhas_vazias"],

        "totalizacoes_candidatas": (
            totais["totalizacoes_candidatas"]
        ),

        "registros_identificados": (
            totais["registros_candidatos"]
        ),

        "registros_extraidos": len(df_pagamentos),

        "registros_rejeitados": len(df_rejeitados),

        "registros_em_revisao": len(df_revisao),

        "cobertura_estrutural_pct": round(
            len(df_pagamentos)
            / totais["registros_candidatos"] * 100,
            4
        ),

        "reconciliacao_linhas": "OK",

        "layouts": (
            df_pagamentos["layout_origem"]
            .value_counts()
            .to_dict()
        ),

        "tipos_data": (
            df_pagamentos["tipo_data_origem"]
            .value_counts()
            .to_dict()
        ),

        "tipos_valor": (
            df_pagamentos["tipo_valor_origem"]
            .value_counts()
            .to_dict()
        ),

        "detalhamento_abas": qualidade_abas
    }

    with open(
        OUTPUT_PATH / "quality_excel.json",
        "w",
        encoding="utf-8"
    ) as arquivo:

        json.dump(
            qualidade,
            arquivo,
            indent=4,
            ensure_ascii=False
        )

    # ==================================================
    # LOGS
    # ==================================================

    logging.info(
        "Arquivos processados: %s", len(arquivos)
    )

    logging.info(
        "Abas processadas: %s",
        totais["abas_processadas"]
    )

    logging.info(
        "Abas de pagamentos: %s",
        totais["abas_pagamentos"]
    )

    logging.info(
        "Abas auxiliares: %s",
        totais["abas_auxiliares"]
    )

    logging.info(
        "Linhas vazias: %s",
        totais["linhas_vazias"]
    )

    logging.info(
        "Cabecalhos repetidos: %s",
        totais["cabecalhos_repetidos"]
    )

    logging.info(
        "Totalizacoes para revisao: %s",
        totais["totalizacoes_candidatas"]
    )

    logging.info(
        "Registros candidatos: %s",
        totais["registros_candidatos"]
    )

    logging.info(
        "Registros extraidos: %s",
        len(df_pagamentos)
    )

    logging.info(
        "Registros rejeitados: %s",
        len(df_rejeitados)
    )

    logging.info(
        "Cobertura estrutural: %.4f%%",
        qualidade["cobertura_estrutural_pct"]
    )

    logging.info(
        "Reconciliacao das linhas: OK"
    )

    logging.info(
        "Ingestão Excel concluída"
    )

    return qualidade


if __name__ == "__main__":
    ingest_excel()
