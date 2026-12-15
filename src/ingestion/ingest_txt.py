
import re
import json
import logging
import pandas as pd

from pathlib import Path
from datetime import datetime, timezone


# ==================================================
# CONFIGURAÇÕES
# ==================================================

ROOT = Path(__file__).resolve().parents[2]

INPUT_PATH = ROOT / "data/raw/base_candidato/comprovantes/txt"
OUTPUT_PATH = ROOT / "data/bronze"

OUTPUT_PATH.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

CAMPOS = [
    "protocolo",
    "data_pagamento",
    "valor",
    "favorecido",
    "cnpj",
    "centro_custo",
    "forma_pagamento",
    "conta_destino",
    "via"
]

PADROES = [
    r"PAG-2026-\d{6}",
    r"(?:\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{2,4}|\d{2}-[A-Za-z]{3}-\d{4})",
    r"(?:R\$\s*)?-?\d+(?:\.\d{3})*[,.]\d{2}",
    r"[^\d;|][^;|]*",
    r"(?:\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{14})",
    r"CC-[A-Z]{2,4}-\d{2}",
    r"(?i:pix|ted|bol\.?|boleto|boleto bancário|transferência pix|transf\. ted)",
    r"(?:BOL:\d+|\d+/\d+/[\d-]+)",
    r"[12]"
]

ORDEM_PIPE = [6, 0, 3, 1, 2, 5, 4, 8, 7]


# ==================================================
# LEITURA E IDENTIFICAÇÃO DO LAYOUT
# ==================================================

def ler_txt(arquivo):
    """Realiza a leitura respeitando diferentes encodings."""

    conteudo = arquivo.read_bytes()

    for encoding in ["utf-8-sig", "cp1252", "latin-1"]:
        try:
            return conteudo.decode(encoding), encoding

        except UnicodeDecodeError:
            continue

    raise ValueError(
        f"Falha na leitura: {arquivo.name}"
    )


def identificar_layout(linha):
    """Identifica o layout do arquivo TXT."""

    if ";" in linha:
        return "DELIMITADO_PONTO_VIRGULA"

    if "|" in linha:
        return "DELIMITADO_PIPE"

    return "LARGURA_FIXA"


def is_rodape(linha):
    """Identifica rodapés de totalização."""

    return linha.startswith(
        ("TOTAL;", "TOTAL|", "99999999TOTAL")
    )


def remover_cabecalhos(linhas, layout):
    """Remove o cabeçalho inicial e suas repetições."""

    if layout != "DELIMITADO_PONTO_VIRGULA":
        return linhas, 0, 0

    cabecalho = linhas[0][1].strip()

    linhas_sem_cabecalho = [
        (numero, linha)
        for numero, linha in linhas[1:]
        if linha.strip() != cabecalho
    ]

    cabecalhos_repetidos = (
        len(linhas[1:]) - len(linhas_sem_cabecalho)
    )

    return (
        linhas_sem_cabecalho,
        1,
        cabecalhos_repetidos
    )


# ==================================================
# RECUPERAÇÃO ESTRUTURAL
# ==================================================

def validar_campos(campos):
    """Valida a estrutura dos campos recuperados."""

    if len(campos) != 9:
        return False

    return all(
        re.fullmatch(padrao, campo.strip())
        for padrao, campo in zip(PADROES, campos)
    )


def recuperar_ponto_virgula(linha):
    """Recupera registros com um delimitador ausente."""

    campos = linha.split(";")

    if len(campos) != 8:
        return None

    candidatos = set()

    for i, campo in enumerate(campos):

        for posicao in range(1, len(campo)):

            tentativa = (
                campos[:i]
                + [campo[:posicao], campo[posicao:]]
                + campos[i + 1:]
            )

            if validar_campos(tentativa):
                candidatos.add(tuple(tentativa))

    if len(candidatos) == 1:
        return list(candidatos.pop())

    return None


def recuperar_pipe(linha):
    """Recupera registros com um delimitador excedente."""

    campos = linha.split("|")
    candidatos = set()

    for i, campo in enumerate(campos):

        if campo != "":
            continue

        tentativa = campos[:i] + campos[i + 1:]

        if len(tentativa) != 9:
            continue

        reorganizado = [
            tentativa[j] for j in ORDEM_PIPE
        ]

        if validar_campos(reorganizado):
            candidatos.add(tuple(reorganizado))

    if len(candidatos) == 1:
        return list(candidatos.pop())

    return None


# ==================================================
# PARSERS
# ==================================================

def parse_ponto_virgula(linha):
    """Extrai registros delimitados por ponto e vírgula."""

    campos = linha.split(";")

    if len(campos) == 9:
        return dict(zip(CAMPOS, campos)), "OK"

    recuperados = recuperar_ponto_virgula(linha)

    if recuperados is not None:

        return (
            dict(zip(CAMPOS, recuperados)),
            "DELIMITADOR_AUSENTE_CORRIGIDO"
        )

    return None, "ESTRUTURA_INVALIDA"


def parse_pipe(linha):
    """Extrai registros delimitados por pipe."""

    campos = linha.split("|")

    if len(campos) == 9:

        reorganizados = [
            campos[i] for i in ORDEM_PIPE
        ]

        return (
            dict(zip(CAMPOS, reorganizados)),
            "OK"
        )

    recuperados = recuperar_pipe(linha)

    if recuperados is not None:

        return (
            dict(zip(CAMPOS, recuperados)),
            "DELIMITADOR_EXCEDENTE_CORRIGIDO"
        )

    return None, "ESTRUTURA_INVALIDA"


def parse_largura_fixa(linha):
    """Extrai registros com largura fixa de 103 caracteres."""

    if len(linha) != 103:
        return None, "LARGURA_INVALIDA"

    registro = {
        "data_pagamento": linha[0:8].strip(),
        "valor": linha[8:21].strip(),
        "cnpj": linha[21:35].strip(),
        "favorecido": linha[35:75].strip(),
        "centro_custo": linha[75:85].strip(),
        "protocolo": linha[85:99].strip(),
        "forma_pagamento": linha[99:102].strip(),
        "via": linha[102:103].strip(),
        "conta_destino": None
    }

    return registro, "OK"


def parse_linha(linha, layout):
    """Direciona o registro para o parser correspondente."""

    if layout == "DELIMITADO_PONTO_VIRGULA":
        return parse_ponto_virgula(linha)

    if layout == "DELIMITADO_PIPE":
        return parse_pipe(linha)

    if layout == "LARGURA_FIXA":
        return parse_largura_fixa(linha)

    return None, "LAYOUT_DESCONHECIDO"


# ==================================================
# INGESTÃO
# ==================================================


def recuperar_parcial(linha, layout):
    """Preserva apenas campos identificáveis; nunca adivinha limites ambíguos."""
    registro = dict.fromkeys(CAMPOS)
    if layout == "LARGURA_FIXA":
        # Prefixo de data/valor/CNPJ: aproveitar somente quando a estrutura
        # e as larguras do prefixo estiverem presentes e forem compatíveis.
        if re.fullmatch(r"\d{8}", linha[:8]):
            registro["data_pagamento"] = linha[:8]
            if re.fullmatch(r"[+-]?\d{12,13}", linha[8:21]):
                registro["valor"] = linha[8:21]
                if re.fullmatch(r"\d{14}", linha[21:35]):
                    registro["cnpj"] = linha[21:35]
        # Se o sufixo estiver ausente, não presumir que a linha foi apenas
        # truncada à direita. Nome e outros campos livres ficam indeterminados.
    else:
        delim = ";" if layout == "DELIMITADO_PONTO_VIRGULA" else "|"
        partes = [p.strip() for p in linha.split(delim)]
        for i in (0, 1, 2, 4, 6, 7):
            candidatos = {p for p in partes if re.fullmatch(PADROES[i], p)}
            if len(candidatos) == 1:
                registro[CAMPOS[i]] = candidatos.pop()
        # Via, nome e centro de custo exigem posição ou evidência inequívoca.
    protocolos = set(re.findall(r"(?<![A-Z0-9])PAG-2026-\d{6}(?!\d)", linha))
    centros = set(re.findall(r"CC-[A-Z]{2,4}-\d{2}(?!\d)", linha))
    if len(protocolos) == 1:
        registro["protocolo"] = protocolos.pop()
    if len(centros) == 1:
        registro["centro_custo"] = centros.pop()
    return registro

def ingest_txt():
    """Executa a ingestão completa dos comprovantes TXT."""

    arquivos = sorted(INPUT_PATH.glob("*.txt"))

    if not arquivos:
        raise FileNotFoundError(
            "Nenhum arquivo TXT encontrado"
        )

    pagamentos = []
    rejeitados = []
    qualidade_arquivos = []

    total_rodapes = 0
    total_candidatos = 0
    total_cabecalhos_iniciais = 0
    total_cabecalhos_repetidos = 0
    total_linhas_nao_vazias = 0

    data_ingestao = datetime.now(
        timezone.utc
    ).isoformat()

    for arquivo in arquivos:

        conteudo, encoding = ler_txt(arquivo)

        linhas = [
            (numero, linha)
            for numero, linha in enumerate(
                conteudo.splitlines(), start=1
            )
            if linha.strip()
        ]

        if not linhas:
            raise ValueError(
                f"Arquivo vazio: {arquivo.name}"
            )

        linhas_nao_vazias = len(linhas)
        total_linhas_nao_vazias += linhas_nao_vazias

        layout = identificar_layout(linhas[0][1])

        # Remover cabeçalhos iniciais e repetidos

        (
            linhas,
            cabecalhos_iniciais,
            cabecalhos_repetidos
        ) = remover_cabecalhos(linhas, layout)

        total_cabecalhos_iniciais += cabecalhos_iniciais
        total_cabecalhos_repetidos += cabecalhos_repetidos

        inicio_pagamentos = len(pagamentos)
        inicio_rejeitados = len(rejeitados)

        rodapes_arquivo = 0
        candidatos_arquivo = 0

        for numero, linha in linhas:

            # Excluir rodapés de totalização

            if is_rodape(linha):

                total_rodapes += 1
                rodapes_arquivo += 1

                continue

            total_candidatos += 1
            candidatos_arquivo += 1

            registro, status = parse_linha(
                linha, layout
            )

            metadados = {
                "arquivo_origem": arquivo.name,
                "registro_origem": numero,
                "layout_origem": layout,
                "encoding_origem": encoding
            }

            # Recuperação parcial: preservar a linha e a rastreabilidade.

            if registro is None:

                registro = recuperar_parcial(linha, layout)
                registro["motivo_recuperacao"] = status
                registro["registro_original"] = linha
                status = "RECUPERACAO_PARCIAL"

            # Registros extraídos

            registro.update({
                **metadados,
                "status_parsing": status,
                "data_ingestao": data_ingestao,
                "unidade_valor_origem": (
                    "CENTAVOS"
                    if layout == "LARGURA_FIXA"
                    else "REAIS"
                )
            })

            pagamentos.append(registro)

        # Indicadores de qualidade por arquivo

        qualidade_arquivos.append({
            "arquivo": arquivo.name,
            "layout": layout,
            "encoding": encoding,
            "linhas_nao_vazias": linhas_nao_vazias,
            "registros_candidatos": candidatos_arquivo,
            "registros_extraidos": (
                len(pagamentos) - inicio_pagamentos
            ),
            "registros_rejeitados": (
                len(rejeitados) - inicio_rejeitados
            ),
            "rodapes_excluidos": rodapes_arquivo,
            "cabecalhos_iniciais_excluidos": (
                cabecalhos_iniciais
            ),
            "cabecalhos_repetidos_excluidos": (
                cabecalhos_repetidos
            )
        })

    # ==================================================
    # CONSOLIDAÇÃO
    # ==================================================

    df_pagamentos = pd.DataFrame(pagamentos)
    for campo in ("motivo_recuperacao", "registro_original"):
        if campo not in df_pagamentos:
            df_pagamentos[campo] = None

    df_rejeitados = pd.DataFrame(
        rejeitados,
        columns=[
            "arquivo_origem",
            "registro_origem",
            "layout_origem",
            "encoding_origem",
            "motivo",
            "linha_original"
        ]
    )

    if df_pagamentos.empty:
        raise ValueError(
            "Nenhum pagamento extraído"
        )

    # ==================================================
    # CONTROLES DE QUALIDADE
    # ==================================================

    # Reconciliação dos registros candidatos

    if total_candidatos != (
        len(df_pagamentos) + len(df_rejeitados)
    ):
        raise ValueError(
            "Divergência na reconciliação dos registros candidatos"
        )

    # Reconciliação de todas as linhas não vazias

    total_reconciliado = (
        len(df_pagamentos)
        + len(df_rejeitados)
        + total_rodapes
        + total_cabecalhos_iniciais
        + total_cabecalhos_repetidos
    )

    if total_linhas_nao_vazias != total_reconciliado:
        raise ValueError(
            "Divergência na reconciliação das linhas de origem"
        )

    # ==================================================
    # GRAVAÇÃO NA BRONZE
    # ==================================================

    df_pagamentos.to_parquet(
        OUTPUT_PATH / "payments_txt.parquet",
        index=False
    )

    df_rejeitados.to_parquet(
        OUTPUT_PATH / "rejected_txt.parquet",
        index=False
    )

    # ==================================================
    # RELATÓRIO DE QUALIDADE
    # ==================================================

    qualidade = {
        "fonte": "TXT",
        "data_ingestao": data_ingestao,
        "arquivos_processados": len(arquivos),
        "linhas_nao_vazias": total_linhas_nao_vazias,
        "cabecalhos_iniciais_excluidos": (
            total_cabecalhos_iniciais
        ),
        "cabecalhos_repetidos_excluidos": (
            total_cabecalhos_repetidos
        ),
        "rodapes_excluidos": total_rodapes,
        "registros_identificados": total_candidatos,
        "registros_extraidos": len(df_pagamentos),
        "registros_rejeitados": len(df_rejeitados),
        "registros_recuperados": int(
            df_pagamentos["status_parsing"].ne("OK").sum()
        ),
        "cobertura_estrutural_pct": round(
            len(df_pagamentos)
            / total_candidatos * 100,
            4
        ),
        "reconciliacao_linhas": "OK",
        "status_parsing": (
            df_pagamentos["status_parsing"]
            .value_counts()
            .to_dict()
        ),
        "layouts": (
            df_pagamentos["layout_origem"]
            .value_counts()
            .to_dict()
        ),
        "encodings": (
            df_pagamentos["encoding_origem"]
            .value_counts()
            .to_dict()
        ),
        "detalhamento_arquivos": qualidade_arquivos
    }

    with open(
        OUTPUT_PATH / "quality_txt.json",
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
    # LOGS DE EXECUÇÃO
    # ==================================================

    logging.info(
        "Arquivos processados: %s",
        len(arquivos)
    )

    logging.info(
        "Linhas nao vazias: %s",
        total_linhas_nao_vazias
    )

    logging.info(
        "Cabecalhos iniciais excluidos: %s",
        total_cabecalhos_iniciais
    )

    logging.info(
        "Cabecalhos repetidos excluidos: %s",
        total_cabecalhos_repetidos
    )

    logging.info(
        "Rodapes excluidos: %s",
        total_rodapes
    )

    logging.info(
        "Registros candidatos: %s",
        total_candidatos
    )

    logging.info(
        "Registros extraidos: %s",
        len(df_pagamentos)
    )

    logging.info(
        "Registros recuperados: %s",
        qualidade["registros_recuperados"]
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
        "Ingestão TXT concluída"
    )

    return qualidade


if __name__ == "__main__":
    ingest_txt()