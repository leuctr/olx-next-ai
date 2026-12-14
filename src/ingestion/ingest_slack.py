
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
    ROOT / "data/raw/base_candidato/pedidos/slack_export.json"
)

OUTPUT_PATH = ROOT / "data/bronze"

ENCODING = "utf-8-sig"

CAMPOS_ESPERADOS = [
    "pedido_id",
    "ts",
    "user",
    "user_name",
    "text"
]

CAMPOS_BRONZE = [
    "id_pedido",
    "data_hora",
    "solicitante",
    "email",
    "area",
    "texto",
    "canal_origem",
    "id_usuario_origem",
    "canal_slack",
    "arquivo_origem",
    "registro_origem",
    "status_parsing",
    "data_ingestao"
]

CAMPOS_REJEITADOS = [
    "arquivo_origem",
    "registro_origem",
    "motivo",
    "registro_original"
]

MAPEAMENTO_CAMPOS = {
    "pedido_id": "id_pedido",
    "ts": "data_hora",
    "user_name": "solicitante",
    "user": "id_usuario_origem",
    "text": "texto"
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


# ==================================================
# LEITURA DO JSON
# ==================================================

def ler_json():

    if not INPUT_PATH.is_file():

        raise FileNotFoundError(
            f"Arquivo não encontrado: {INPUT_PATH}"
        )

    with open(
        INPUT_PATH,
        "r",
        encoding=ENCODING
    ) as arquivo:

        dados = json.load(arquivo)

    if not isinstance(dados, dict):

        raise ValueError(
            "Estrutura raiz do JSON inválida"
        )

    if "messages" not in dados:

        raise ValueError(
            "Campo messages não encontrado"
        )

    if not isinstance(dados["messages"], list):

        raise ValueError(
            "Campo messages não é uma lista"
        )

    if not isinstance(dados.get("channel"), str):

        raise ValueError(
            "Campo channel ausente ou inválido"
        )

    return dados


# ==================================================
# VALIDAÇÃO ESTRUTURAL
# ==================================================

def validar_mensagem(mensagem):

    if not isinstance(mensagem, dict):

        return "REGISTRO_NAO_E_OBJETO"

    campos_ausentes = [
        campo
        for campo in CAMPOS_ESPERADOS
        if campo not in mensagem
    ]

    if campos_ausentes:

        return (
            "CAMPOS_AUSENTES: "
            + ", ".join(campos_ausentes)
        )

    campos_invalidos = [
        campo
        for campo in CAMPOS_ESPERADOS
        if mensagem[campo] is not None
        and not isinstance(mensagem[campo], str)
    ]

    if campos_invalidos:

        return (
            "TIPOS_INVALIDOS: "
            + ", ".join(campos_invalidos)
        )

    return None


# ==================================================
# QUALIDADE DOS CAMPOS
# ==================================================

def calcular_qualidade_campos(df):

    qualidade = {}

    for campo in df.columns:

        serie = df[campo].astype("string")

        preenchidos = (
            serie.notna()
            & serie.str.strip().ne("")
        ).fillna(False)

        qualidade[campo] = {

            "nulos": int(
                serie.isna().sum()
            ),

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

    return qualidade


# ==================================================
# INGESTÃO
# ==================================================

def ingest_slack():

    dados = ler_json()

    mensagens = dados["messages"]

    canal = dados["channel"]

    pedidos = []
    rejeitados = []

    total_registros = len(mensagens)

    data_ingestao = datetime.now(
        timezone.utc
    ).isoformat()

    # ==================================================
    # EXTRAÇÃO DAS MENSAGENS
    # ==================================================

    for numero, mensagem in enumerate(
        mensagens,
        start=1
    ):

        motivo = validar_mensagem(mensagem)

        if motivo is not None:

            rejeitados.append({
                "arquivo_origem": INPUT_PATH.name,

                "registro_origem": numero,

                "motivo": motivo,

                "registro_original": json.dumps(
                    mensagem,
                    ensure_ascii=False
                )
            })

            continue

        registro = {

            destino: mensagem[origem]

            for origem, destino
            in MAPEAMENTO_CAMPOS.items()
        }

        registro.update({

            "email": None,

            "area": None,

            "canal_origem": "SLACK",

            "canal_slack": canal,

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
        columns=CAMPOS_BRONZE
    )

    df_rejeitados = pd.DataFrame(
        rejeitados,
        columns=CAMPOS_REJEITADOS
    )

    if df_pedidos.empty:

        raise ValueError(
            "Nenhuma solicitação extraída"
        )

    for campo in CAMPOS_BRONZE:

        if campo == "registro_origem":

            df_pedidos[campo] = (
                df_pedidos[campo].astype("int64")
            )

        else:

            df_pedidos[campo] = (
                df_pedidos[campo].astype("string")
            )

    df_rejeitados["registro_origem"] = (
        df_rejeitados["registro_origem"].astype("int64")
    )

    for campo in CAMPOS_REJEITADOS:

        if campo != "registro_origem":

            df_rejeitados[campo] = (
                df_rejeitados[campo].astype("string")
            )

    # ==================================================
    # RECONCILIAÇÃO
    # ==================================================

    if total_registros != (
        len(df_pedidos) + len(df_rejeitados)
    ):

        raise ValueError(
            "Falha na reconciliação dos registros"
        )

    # ==================================================
    # VALIDAÇÃO DA CHAVE CANDIDATA
    # ==================================================

    ids = df_pedidos["id_pedido"].str.strip()

    ids_vazios = int(
        (ids.isna() | ids.eq("")).sum()
    )

    ids_preenchidos = ids[
        ids.notna() & ids.ne("")
    ]

    ids_duplicados = int(
        ids_preenchidos.duplicated().sum()
    )

    campos_negocio = [
        "id_pedido",
        "data_hora",
        "solicitante",
        "id_usuario_origem",
        "texto",
        "canal_slack"
    ]

    linhas_duplicadas = int(
        df_pedidos[campos_negocio]
        .duplicated()
        .sum()
    )

    if ids_vazios or ids_duplicados:

        logging.warning(
            "Problemas na chave candidata id_pedido"
        )

    # ==================================================
    # VALIDAÇÃO DO FORMATO TEMPORAL
    # ==================================================

    timestamps_decimais = int(

        df_pedidos["data_hora"]
        .str.strip()
        .str.fullmatch(
            r"\d+\.\d+",
            na=False
        )
        .sum()

    )

    timestamps_outros = (
        len(df_pedidos) - timestamps_decimais
    )

    # ==================================================
    # RELATÓRIO DE QUALIDADE
    # ==================================================

    qualidade = {

        "fonte": "SLACK",

        "data_ingestao": data_ingestao,

        "arquivos_processados": 1,

        "encoding": ENCODING,

        "registros_identificados": total_registros,

        "registros_extraidos": len(df_pedidos),

        "registros_rejeitados": len(df_rejeitados),

        "ids_vazios": ids_vazios,

        "ids_duplicados": ids_duplicados,

        "linhas_duplicadas": linhas_duplicadas,

        "usuarios_distintos": int(
            df_pedidos["id_usuario_origem"].nunique()
        ),

        "solicitantes_distintos": int(
            df_pedidos["solicitante"].nunique()
        ),

        "textos_distintos": int(
            df_pedidos["texto"].nunique()
        ),

        "timestamps_decimais": timestamps_decimais,

        "timestamps_outros": timestamps_outros,

        "campos_indisponiveis_na_origem": [
            "email",
            "area"
        ],

        "cobertura_estrutural_pct": round(
            len(df_pedidos) / total_registros * 100,
            4
        ),

        "reconciliacao_registros": "OK",

        "qualidade_campos": calcular_qualidade_campos(
            df_pedidos
        )
    }

    # ==================================================
    # GRAVAÇÃO NA BRONZE
    # ==================================================

    OUTPUT_PATH.mkdir(
        parents=True,
        exist_ok=True
    )

    df_pedidos.to_parquet(
        OUTPUT_PATH / "requests_slack.parquet",
        index=False
    )

    df_rejeitados.to_parquet(
        OUTPUT_PATH / "rejected_slack.parquet",
        index=False
    )

    with open(
        OUTPUT_PATH / "quality_slack.json",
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
        "IDs vazios: %s",
        ids_vazios
    )

    logging.info(
        "IDs duplicados: %s",
        ids_duplicados
    )

    logging.info(
        "Linhas duplicadas: %s",
        linhas_duplicadas
    )

    logging.info(
        "Usuários distintos: %s",
        qualidade["usuarios_distintos"]
    )

    logging.info(
        "Solicitantes distintos: %s",
        qualidade["solicitantes_distintos"]
    )

    logging.info(
        "Timestamps decimais: %s",
        timestamps_decimais
    )

    logging.info(
        "Timestamps outros: %s",
        timestamps_outros
    )

    logging.info(
        "Cobertura estrutural: %.4f%%",
        qualidade["cobertura_estrutural_pct"]
    )

    logging.info(
        "Reconciliação dos registros: OK"
    )

    logging.info(
        "Ingestão Slack concluída"
    )

    return qualidade


if __name__ == "__main__":

    ingest_slack()
