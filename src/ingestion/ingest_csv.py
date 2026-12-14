
import csv
import json
import logging
import pandas as pd

from pathlib import Path
from datetime import datetime, timezone


# ==================================================
# CONFIGURAÇÕES
# ==================================================

ROOT = Path(__file__).resolve().parents[2]

INPUT_PATH = (
    ROOT / "data/raw/base_candidato/pedidos/pedidos.csv"
)

OUTPUT_PATH = ROOT / "data/bronze"

OUTPUT_PATH.mkdir(parents=True, exist_ok=True)

ENCODING = "utf-8-sig"
DELIMITADOR = ","

CAMPOS_ESPERADOS = [
    "id_pedido",
    "data_hora",
    "solicitante",
    "email",
    "area",
    "texto"
]

CAMPOS_METADATA = [
    "canal_origem",
    "arquivo_origem",
    "registro_origem",
    "status_parsing",
    "data_ingestao"
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


# ==================================================
# INGESTÃO
# ==================================================

def ingest_csv():

    if not INPUT_PATH.is_file():
        raise FileNotFoundError(
            f"Arquivo não encontrado: {INPUT_PATH}"
        )

    pedidos = []
    rejeitados = []

    total_registros = 0
    linhas_vazias = 0

    data_ingestao = datetime.now(
        timezone.utc
    ).isoformat()

    # ==================================================
    # LEITURA E VALIDAÇÃO ESTRUTURAL
    # ==================================================

    with open(
        INPUT_PATH,
        "r",
        encoding=ENCODING,
        newline=""
    ) as arquivo:

        leitor = csv.reader(
            arquivo,
            delimiter=DELIMITADOR,
            strict=True
        )

        cabecalho = next(leitor, None)

        if (
            cabecalho is None
            or len(cabecalho) != len(CAMPOS_ESPERADOS)
            or set(cabecalho) != set(CAMPOS_ESPERADOS)
        ):
            raise ValueError(
                "Cabeçalho incompatível com o schema esperado"
            )

        for numero, linha in enumerate(
            leitor,
            start=2
        ):

            if not linha:
                linhas_vazias += 1
                continue

            total_registros += 1

            # Validar quantidade de campos

            if len(linha) != len(cabecalho):

                rejeitados.append({
                    "arquivo_origem": INPUT_PATH.name,
                    "registro_origem": numero,
                    "motivo": "QUANTIDADE_CAMPOS_INVALIDA",
                    "linha_original": json.dumps(
                        linha,
                        ensure_ascii=False
                    )
                })

                continue

            registro = dict(
                zip(cabecalho, linha)
            )

            # Preservar o conteúdo original

            registro.update({
                "canal_origem": "CSV",
                "arquivo_origem": INPUT_PATH.name,
                "registro_origem": numero,
                "status_parsing": "OK",
                "data_ingestao": data_ingestao
            })

            pedidos.append(registro)

    # ==================================================
    # CONSOLIDAÇÃO
    # ==================================================

    df_pedidos = pd.DataFrame(
        pedidos,
        columns=CAMPOS_ESPERADOS + CAMPOS_METADATA
    )

    df_rejeitados = pd.DataFrame(
        rejeitados,
        columns=[
            "arquivo_origem",
            "registro_origem",
            "motivo",
            "linha_original"
        ]
    )

    if df_pedidos.empty:
        raise ValueError(
            "Nenhuma solicitação extraída"
        )

    for campo in CAMPOS_ESPERADOS:

        df_pedidos[campo] = (
            df_pedidos[campo].astype("string")
        )

    # ==================================================
    # CONTROLES DE QUALIDADE
    # ==================================================

    if total_registros != (
        len(df_pedidos) + len(df_rejeitados)
    ):

        raise ValueError(
            "Falha na reconciliação dos registros"
        )

    ids_vazios = int(
        df_pedidos["id_pedido"]
        .str.strip()
        .eq("")
        .sum()
    )

    ids_duplicados = int(
        df_pedidos["id_pedido"]
        .str.strip()
        .duplicated()
        .sum()
    )

    linhas_duplicadas = int(
        df_pedidos[CAMPOS_ESPERADOS]
        .duplicated()
        .sum()
    )

    qualidade_campos = {}

    for campo in CAMPOS_ESPERADOS:

        serie = df_pedidos[campo]

        preenchidos = (
            serie.notna()
            & serie.str.strip().ne("")
        ).fillna(False)

        qualidade_campos[campo] = {
            "nulos": int(serie.isna().sum()),
            "vazios": int(
                serie.str.strip().eq("").sum()
            ),
            "valores_distintos": int(
                serie.nunique()
            ),
            "completude_pct": round(
                float(preenchidos.mean()) * 100,
                4
            )
        }

    if ids_vazios or ids_duplicados:

        logging.warning(
            "Problemas na chave candidata id_pedido"
        )

    # ==================================================
    # GRAVAÇÃO NA BRONZE
    # ==================================================

    df_pedidos.to_parquet(
        OUTPUT_PATH / "requests_csv.parquet",
        index=False
    )

    df_rejeitados.to_parquet(
        OUTPUT_PATH / "rejected_csv.parquet",
        index=False
    )

    # ==================================================
    # RELATÓRIO DE QUALIDADE
    # ==================================================

    qualidade = {
        "fonte": "CSV",
        "data_ingestao": data_ingestao,
        "arquivos_processados": 1,
        "encoding": ENCODING,
        "delimitador": DELIMITADOR,
        "colunas_origem": len(cabecalho),
        "linhas_vazias": linhas_vazias,

        "registros_identificados": total_registros,
        "registros_extraidos": len(df_pedidos),
        "registros_rejeitados": len(df_rejeitados),

        "ids_vazios": ids_vazios,
        "ids_duplicados": ids_duplicados,
        "linhas_duplicadas": linhas_duplicadas,

        "solicitantes_distintos": int(
            df_pedidos["solicitante"].nunique()
        ),

        "areas_distintas": int(
            df_pedidos["area"].nunique()
        ),

        "cobertura_estrutural_pct": round(
            len(df_pedidos) / total_registros * 100,
            4
        ),

        "reconciliacao_registros": "OK",
        "qualidade_campos": qualidade_campos
    }

    with open(
        OUTPUT_PATH / "quality_csv.json",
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
        "Arquivos processados: 1"
    )

    logging.info(
        "Registros identificados: %s",
        total_registros
    )

    logging.info(
        "Registros extraídos: %s",
        len(df_pedidos)
    )

    logging.info(
        "Registros rejeitados: %s",
        len(df_rejeitados)
    )

    logging.info(
        "IDs vazios: %s", ids_vazios
    )

    logging.info(
        "IDs duplicados: %s", ids_duplicados
    )

    logging.info(
        "Linhas duplicadas: %s", linhas_duplicadas
    )

    logging.info(
        "Solicitantes distintos: %s",
        qualidade["solicitantes_distintos"]
    )

    logging.info(
        "Áreas distintas: %s",
        qualidade["areas_distintas"]
    )

    logging.info(
        "Cobertura estrutural: %.4f%%",
        qualidade["cobertura_estrutural_pct"]
    )

    logging.info(
        "Reconciliação dos registros: OK"
    )

    logging.info(
        "Ingestão CSV concluída"
    )

    return qualidade


if __name__ == "__main__":
    ingest_csv()
