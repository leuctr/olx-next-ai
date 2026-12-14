
import json
import logging
import re

from pathlib import Path
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime

import pandas as pd


# ============================================================
# CONFIGURACAO
# ============================================================

ROOT_PATH = Path(__file__).resolve().parents[2]

RAW_PATH = (
    ROOT_PATH
    / "data"
    / "raw"
    / "base_candidato"
)

EMAIL_PATH = RAW_PATH / "pedidos" / "emails"

BRONZE_PATH = ROOT_PATH / "data" / "bronze"

BRONZE_PATH.mkdir(
    parents=True,
    exist_ok=True
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

PADRAO_ID = re.compile(r"PED-\d+")

CAMPOS_EMAIL = [
    "id_pedido",
    "message_id",
    "data_hora",
    "solicitante",
    "email",
    "destinatario",
    "assunto",
    "texto",
    "charset",
    "content_type",
    "transfer_encoding",
    "canal_origem",
    "arquivo_origem",
    "registro_origem",
    "status_parsing",
    "data_ingestao"
]

CAMPOS_REJEITADOS = [
    "arquivo_origem",
    "id_pedido",
    "motivo",
    "tipo_erro",
    "data_ingestao"
]


# ============================================================
# FUNCOES AUXILIARES
# ============================================================

def obter_cabecalho(mensagem, campo):

    valor = mensagem.get(campo)

    if valor is None:
        return None

    return str(valor)


def campo_preenchido(valor):

    return (
        valor is not None
        and bool(str(valor).strip())
    )


def completude(serie):

    valores = serie.astype("string").str.strip()

    return round(
        (
            valores.notna()
            & valores.ne("")
        ).fillna(False).mean() * 100,
        4
    )


def classificar_data(valor):

    if not campo_preenchido(valor):
        return "VAZIA"

    try:

        data = parsedate_to_datetime(valor)

        if data.tzinfo is None:
            return "VALIDA_SEM_TIMEZONE"

        return "VALIDA_COM_TIMEZONE"

    except (ValueError, TypeError, OverflowError):

        return "INVALIDA"


def id_presente_message_id(id_pedido, message_id):

    if not campo_preenchido(message_id):
        return False

    padrao = (
        r"(?<![A-Za-z0-9])"
        + re.escape(id_pedido)
        + r"(?![A-Za-z0-9])"
    )

    return bool(
        re.search(
            padrao,
            message_id,
            flags=re.IGNORECASE
        )
    )


# ============================================================
# EXTRACAO DOS EMAILS
# ============================================================

def extrair_email(arquivo, data_ingestao):

    mensagem = BytesParser(
        policy=policy.default
    ).parsebytes(
        arquivo.read_bytes()
    )

    id_pedido = arquivo.stem

    if not PADRAO_ID.fullmatch(id_pedido):

        raise ValueError(
            "ID_PEDIDO_FORA_DO_PADRAO"
        )

    if mensagem.defects:

        raise ValueError(
            "DEFEITO_ESTRUTURAL_EMAIL"
        )

    remetente = obter_cabecalho(
        mensagem,
        "From"
    )

    solicitante, email = parseaddr(
        remetente or ""
    )

    # O layout observado possui apenas text/plain.
    # Multipart e outros formatos ficam para revisao.

    if mensagem.is_multipart():

        raise ValueError(
            "EMAIL_MULTIPART_NAO_SUPORTADO"
        )

    content_type = mensagem.get_content_type()

    if content_type != "text/plain":

        raise ValueError(
            "CONTENT_TYPE_NAO_SUPORTADO"
        )

    texto = mensagem.get_content(
        errors="strict"
    )

    if mensagem.defects:

        raise ValueError(
            "DEFEITO_DECODIFICACAO_EMAIL"
        )

    registro = {

        "id_pedido": id_pedido,

        "message_id": obter_cabecalho(
            mensagem,
            "Message-ID"
        ),

        "data_hora": obter_cabecalho(
            mensagem,
            "Date"
        ),

        "solicitante": solicitante,

        "email": email,

        "destinatario": obter_cabecalho(
            mensagem,
            "To"
        ),

        "assunto": obter_cabecalho(
            mensagem,
            "Subject"
        ),

        "texto": texto,

        "charset": mensagem.get_content_charset(),

        "content_type": content_type,

        "transfer_encoding": obter_cabecalho(
            mensagem,
            "Content-Transfer-Encoding"
        ),

        "canal_origem": "EMAIL",

        "arquivo_origem": arquivo.name,

        "registro_origem": 1,

        "status_parsing": "OK",

        "data_ingestao": data_ingestao
    }

    return registro


# ============================================================
# PROCESSO PRINCIPAL
# ============================================================

def ingest_email():

    data_ingestao = datetime.now(
        timezone.utc
    ).isoformat()

    if not EMAIL_PATH.is_dir():

        raise FileNotFoundError(
            "Diretorio de emails nao encontrado"
        )

    arquivos = sorted(
        EMAIL_PATH.glob("*.eml")
    )

    if not arquivos:

        raise FileNotFoundError(
            "Nenhum arquivo EML encontrado"
        )

    registros = []
    rejeitados = []

    logging.info(
        "Iniciando ingestao dos emails"
    )

    for arquivo in arquivos:

        try:

            registro = extrair_email(
                arquivo,
                data_ingestao
            )

            registros.append(registro)

        except Exception as erro:

            motivo = (
                str(erro)
                if isinstance(erro, ValueError)
                and str(erro) in {
                    "ID_PEDIDO_FORA_DO_PADRAO",
                    "DEFEITO_ESTRUTURAL_EMAIL",
                    "EMAIL_MULTIPART_NAO_SUPORTADO",
                    "CONTENT_TYPE_NAO_SUPORTADO",
                    "DEFEITO_DECODIFICACAO_EMAIL"
                }
                else "ERRO_EXTRACAO"
            )

            rejeitados.append({

                "arquivo_origem": arquivo.name,

                "id_pedido": arquivo.stem,

                "motivo": motivo,

                "tipo_erro": type(erro).__name__,

                "data_ingestao": data_ingestao
            })

    # ========================================================
    # DATAFRAMES
    # ========================================================

    df_pedidos = pd.DataFrame(
        registros,
        columns=CAMPOS_EMAIL
    )

    df_rejeitados = pd.DataFrame(
        rejeitados,
        columns=CAMPOS_REJEITADOS
    ).astype("string")

    for coluna in CAMPOS_EMAIL:

        if coluna == "registro_origem":

            df_pedidos[coluna] = (
                df_pedidos[coluna]
                .astype("Int64")
            )

        else:

            df_pedidos[coluna] = (
                df_pedidos[coluna]
                .astype("string")
            )

    # ========================================================
    # QUALIDADE E RASTREABILIDADE
    # ========================================================

    total_identificados = len(arquivos)

    total_extraidos = len(df_pedidos)

    total_rejeitados = len(df_rejeitados)

    datas = df_pedidos["data_hora"].apply(
        classificar_data
    )

    ids_message_id = sum(

        id_presente_message_id(
            pedido,
            mensagem
        )

        for pedido, mensagem in zip(
            df_pedidos["id_pedido"],
            df_pedidos["message_id"].fillna("")
        )
    )

    reconciliacao = (
        total_identificados
        == total_extraidos + total_rejeitados
    )

    cobertura = round(
        total_extraidos / total_identificados * 100,
        4
    )

    campos_negocio = [
        "id_pedido",
        "message_id",
        "data_hora",
        "solicitante",
        "email",
        "destinatario",
        "assunto",
        "texto",
        "charset"
    ]

    qualidade = {

        "fonte": "EMAIL",

        "data_ingestao": data_ingestao,

        "arquivos_processados": total_identificados,

        "registros_identificados": total_identificados,

        "registros_extraidos": total_extraidos,

        "registros_rejeitados": total_rejeitados,

        "ids_vazios": int(
            (
                df_pedidos["id_pedido"].isna()
                | df_pedidos["id_pedido"]
                    .str.strip().eq("")
            ).fillna(False).sum()
        ),

        "ids_distintos": int(
            df_pedidos["id_pedido"].nunique()
        ),

        "ids_duplicados": int(
            df_pedidos["id_pedido"].duplicated().sum()
        ),

        "message_ids_distintos": int(
            df_pedidos["message_id"].nunique()
        ),

        "message_ids_duplicados": int(
            df_pedidos["message_id"]
            .dropna().duplicated().sum()
        ),

        "linhas_duplicadas": int(
            df_pedidos[campos_negocio]
            .duplicated().sum()
        ),

        "ids_presentes_message_id": int(
            ids_message_id
        ),

        "ids_ausentes_message_id": int(
            total_extraidos - ids_message_id
        ),

        "solicitantes_distintos": int(
            df_pedidos["solicitante"].nunique()
        ),

        "emails_distintos": int(
            df_pedidos["email"].nunique()
        ),

        "assuntos_distintos": int(
            df_pedidos["assunto"].nunique()
        ),

        "textos_distintos": int(
            df_pedidos["texto"].nunique()
        ),

        "datas_validas_com_timezone": int(
            datas.eq("VALIDA_COM_TIMEZONE").sum()
        ),

        "datas_validas_sem_timezone": int(
            datas.eq("VALIDA_SEM_TIMEZONE").sum()
        ),

        "datas_invalidas": int(
            datas.eq("INVALIDA").sum()
        ),

        "datas_vazias": int(
            datas.eq("VAZIA").sum()
        ),

        "cobertura_estrutural_pct": cobertura,

        "reconciliacao_registros": (
            "OK" if reconciliacao else "ERRO"
        ),

        "completude_campos": {

            campo: (
                completude(df_pedidos[campo])
                if total_extraidos
                else None
            )

            for campo in campos_negocio
        },

        "motivos_rejeicao": {

            str(motivo): int(quantidade)

            for motivo, quantidade in
            df_rejeitados["motivo"]
            .value_counts().items()
        }
    }

    if not reconciliacao:

        raise RuntimeError(
            "Falha na reconciliacao dos registros"
        )

    # ========================================================
    # PERSISTENCIA NA CAMADA BRONZE
    # ========================================================

    df_pedidos.to_parquet(

        BRONZE_PATH / "requests_email.parquet",

        index=False
    )

    df_rejeitados.to_parquet(

        BRONZE_PATH / "rejected_email.parquet",

        index=False
    )

    with open(

        BRONZE_PATH / "quality_email.json",

        "w",

        encoding="utf-8"

    ) as arquivo:

        json.dump(

            qualidade,

            arquivo,

            ensure_ascii=False,

            indent=4
        )

    # ========================================================
    # LOGS
    # ========================================================

    indicadores_log = {

        "Arquivos processados":
            "arquivos_processados",

        "Registros identificados":
            "registros_identificados",

        "Registros extraidos":
            "registros_extraidos",

        "Registros rejeitados":
            "registros_rejeitados",

        "IDs vazios":
            "ids_vazios",

        "IDs duplicados":
            "ids_duplicados",

        "Message IDs duplicados":
            "message_ids_duplicados",

        "Linhas duplicadas":
            "linhas_duplicadas",

        "Solicitantes distintos":
            "solicitantes_distintos",

        "Assuntos distintos":
            "assuntos_distintos",

        "IDs presentes no Message-ID":
            "ids_presentes_message_id",

        "Datas validas com timezone":
            "datas_validas_com_timezone",

        "Datas invalidas":
            "datas_invalidas"
    }

    for descricao, chave in indicadores_log.items():

        logging.info(
            "%s: %s",
            descricao,
            qualidade[chave]
        )

    logging.info(
        "Cobertura estrutural: %.4f%%",
        cobertura
    )

    logging.info(
        "Reconciliacao dos registros: %s",
        qualidade["reconciliacao_registros"]
    )

    logging.info(
        "Ingestao Email concluida"
    )

    return qualidade


if __name__ == "__main__":

    ingest_email()
