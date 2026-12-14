
import json
import logging

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


# ============================================================
# CONFIGURACOES
# ============================================================

ROOT_PATH = Path(__file__).resolve().parents[2]

RAW_PATH = ROOT_PATH / "data" / "raw" / "base_candidato"

BRONZE_PATH = ROOT_PATH / "data" / "bronze"

CC_PATH = RAW_PATH / "centros_de_custo.xlsx"


SCHEMAS = {
    "centros_de_custo": [
        "codigo",
        "descricao",
        "area_dona",
        "restrito"
    ],
    "fornecedores": [
        "razao_social",
        "cnpj",
        "centro_custo_padrao"
    ],
    "solicitantes": [
        "nome",
        "email",
        "area",
        "id_slack"
    ]
}


CHAVES = {
    "centros_de_custo": ["codigo"],
    "fornecedores": ["cnpj"],
    "solicitantes": ["email", "id_slack"]
}


ARQUIVOS_SAIDA = {
    "centros_de_custo": "centros_custo.parquet",
    "fornecedores": "fornecedores.parquet",
    "solicitantes": "solicitantes.parquet"
}


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


# ============================================================
# VALIDACAO DE SCHEMA
# ============================================================

def validar_schema(df, cadastro):

    esperadas = set(SCHEMAS[cadastro])
    encontradas = set(df.columns)

    ausentes = esperadas - encontradas
    adicionais = encontradas - esperadas

    return {
        "colunas_esperadas": sorted(esperadas),
        "colunas_encontradas": sorted(encontradas),
        "colunas_ausentes": sorted(ausentes),
        "colunas_adicionais": sorted(adicionais),
        "status": (
            "OK"
            if not ausentes and not adicionais
            else "SCHEMA_DIVERGENTE"
        )
    }


# ============================================================
# QUALIDADE DOS CAMPOS
# ============================================================

def avaliar_campos(df):

    resultado = {}

    for campo in df.columns:

        valores = df[campo].astype("string").str.strip()

        nulos = int(valores.isna().sum())

        vazios = int(valores.eq("").sum())

        preenchidos = len(df) - nulos - vazios

        resultado[campo] = {
            "total": len(df),
            "nulos": nulos,
            "vazios": vazios,
            "preenchidos": preenchidos,
            "valores_distintos": int(
                valores.replace("", pd.NA).nunique()
            ),
            "completude_pct": round(
                preenchidos / len(df) * 100,
                4
            ) if len(df) else 0.0
        }

    return resultado


# ============================================================
# VALIDACAO DAS CHAVES
# ============================================================

def validar_chaves(df, cadastro):

    resultado = {}

    for chave in CHAVES[cadastro]:

        valores = (
            df[chave]
            .astype("string")
            .str.strip()
        )

        preenchidos = valores[
            valores.notna() & valores.ne("")
        ]

        ausentes = len(valores) - len(preenchidos)

        duplicados = int(
            preenchidos.duplicated().sum()
        )

        resultado[chave] = {
            "total_registros": len(df),
            "chaves_ausentes": ausentes,
            "chaves_distintas": int(
                preenchidos.nunique()
            ),
            "chaves_duplicadas": duplicados,
            "status": (
                "OK"
                if ausentes == 0 and duplicados == 0
                else "CHAVE_INVALIDA"
            )
        }

    return resultado


# ============================================================
# INTEGRIDADE REFERENCIAL
# ============================================================

def validar_integridade(cadastros):

    centros = cadastros["centros_de_custo"]

    fornecedores = cadastros["fornecedores"]

    solicitantes = cadastros["solicitantes"]

    codigos_cc = set(
        centros["codigo"]
        .dropna()
        .str.strip()
    ) - {""}

    cc_fornecedores = (
        fornecedores["centro_custo_padrao"]
        .astype("string")
        .str.strip()
    )

    ausentes = (
        cc_fornecedores.isna()
        | cc_fornecedores.eq("")
    )

    existentes = cc_fornecedores.isin(codigos_cc)

    inexistentes = ~ausentes & ~existentes

    areas_centros = set(
        centros["area_dona"]
        .dropna()
        .str.strip()
    ) - {""}

    areas_solicitantes = set(
        solicitantes["area"]
        .dropna()
        .str.strip()
    ) - {""}

    areas_sem_centro = (
        areas_solicitantes - areas_centros
    )

    return {
        "fornecedores_centros_custo": {
            "total_fornecedores": len(fornecedores),
            "centros_existentes": int(existentes.sum()),
            "centros_inexistentes": int(inexistentes.sum()),
            "centros_ausentes": int(ausentes.sum()),
            "integridade_pct": round(
                existentes.sum() / len(fornecedores) * 100,
                4
            ) if len(fornecedores) else 0.0,
            "status": (
                "OK"
                if inexistentes.sum() == 0
                and ausentes.sum() == 0
                and len(fornecedores) > 0
                else "FALHA_INTEGRIDADE"
            )
        },
        "solicitantes_areas": {
            "areas_centros_custo": len(areas_centros),
            "areas_solicitantes": len(areas_solicitantes),
            "areas_sem_centro_custo": sorted(areas_sem_centro),
            "status": (
                "OK"
                if not areas_sem_centro
                else "DIVERGENCIA_AREAS"
            )
        }
    }


# ============================================================
# METADADOS DE RASTREABILIDADE
# ============================================================

def adicionar_metadados(df, cadastro, data_ingestao):

    resultado = df.copy()

    resultado["arquivo_origem"] = CC_PATH.name

    resultado["aba_origem"] = cadastro

    resultado["registro_origem"] = range(
        2,
        len(resultado) + 2
    )

    resultado["layout_origem"] = "CADASTRO_EXCEL_V1"

    resultado["status_parsing"] = "OK"

    resultado["data_ingestao"] = data_ingestao

    return resultado


# ============================================================
# INGESTAO
# ============================================================

def ingest_cadastros():

    logging.info("Iniciando ingestao cadastral")

    BRONZE_PATH.mkdir(
        parents=True,
        exist_ok=True
    )

    if not CC_PATH.is_file():
        raise FileNotFoundError(CC_PATH)

    data_ingestao = datetime.now(
        timezone.utc
    ).isoformat()

    cadastros = pd.read_excel(
        CC_PATH,
        sheet_name=None,
        dtype="string",
        keep_default_na=False
    )

    qualidade = {
        "arquivo": CC_PATH.name,
        "data_ingestao": data_ingestao,
        "abas_identificadas": len(cadastros),
        "cadastros": {},
        "integridade_referencial": {},
        "erros_criticos": []
    }

    erros = qualidade["erros_criticos"]

    abas_ausentes = set(SCHEMAS) - set(cadastros)

    if abas_ausentes:

        erros.append(
            f"Abas ausentes: {sorted(abas_ausentes)}"
        )

    total_registros = 0

    bronze = {}

    for cadastro in SCHEMAS:

        if cadastro not in cadastros:
            continue

        logging.info(
            "Processando cadastro: %s",
            cadastro
        )

        df = cadastros[cadastro]

        schema = validar_schema(df, cadastro)

        qualidade["cadastros"][cadastro] = {
            "registros_identificados": len(df),
            "schema": schema
        }

        if schema["status"] != "OK":

            erros.append(
                f"Schema divergente: {cadastro}"
            )

            continue

        if df.empty:

            erros.append(
                f"Cadastro vazio: {cadastro}"
            )

            continue

        campos = avaliar_campos(df)

        chaves = validar_chaves(df, cadastro)

        linhas_duplicadas = int(
            df.duplicated().sum()
        )

        qualidade["cadastros"][cadastro].update({
            "registros_extraidos": len(df),
            "linhas_duplicadas": linhas_duplicadas,
            "qualidade_campos": campos,
            "validacao_chaves": chaves
        })

        for chave, resultado in chaves.items():

            if resultado["status"] != "OK":

                erros.append(
                    f"Chave invalida: {cadastro}.{chave}"
                )

        for campo, resultado in campos.items():

            if resultado["completude_pct"] < 100:

                erros.append(
                    f"Campo incompleto: {cadastro}.{campo}"
                )

        bronze[cadastro] = adicionar_metadados(
            df,
            cadastro,
            data_ingestao
        )

        total_registros += len(df)

        logging.info(
            "%s: %s registros identificados",
            cadastro,
            len(df)
        )

    # Integridade referencial

    if len(bronze) == len(SCHEMAS):

        integridade = validar_integridade(cadastros)

        qualidade["integridade_referencial"] = integridade

        for relacionamento, resultado in integridade.items():

            if resultado["status"] != "OK":

                erros.append(
                    f"Integridade divergente: {relacionamento}"
                )

        # Distribuicao de restricoes

        qualidade["distribuicao_restricoes"] = {
            str(chave): int(valor)
            for chave, valor in (
                cadastros["centros_de_custo"]["restrito"]
                .value_counts()
                .items()
            )
        }

        qualidade["solicitantes_por_area"] = {
            str(chave): int(valor)
            for chave, valor in (
                cadastros["solicitantes"]["area"]
                .value_counts()
                .items()
            )
        }

    qualidade["total_registros"] = total_registros

    qualidade["total_registros_publicados"] = 0

    qualidade["status"] = (
        "FALHA_VALIDACAO" if erros else "VALIDADO"
    )

    quality_path = BRONZE_PATH / "quality_cadastros.json"

    # Bloqueia publicacao em caso de inconsistencias

    if erros:

        quality_path.write_text(
            json.dumps(
                qualidade,
                ensure_ascii=False,
                indent=4
            ),
            encoding="utf-8"
        )

        for erro in erros:

            logging.error(erro)

        raise ValueError(
            "Ingestao interrompida por falhas cadastrais"
        )

    # Publicacao dos arquivos Bronze

    for cadastro, df in bronze.items():

        destino = (
            BRONZE_PATH / ARQUIVOS_SAIDA[cadastro]
        )

        df.to_parquet(
            destino,
            index=False
        )

        logging.info(
            "Arquivo gerado: %s",
            destino.name
        )

    qualidade["total_registros_publicados"] = (
        total_registros
    )

    qualidade["status"] = "OK"

    quality_path.write_text(
        json.dumps(
            qualidade,
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    logging.info(
        "Cadastros processados: %s",
        len(bronze)
    )

    logging.info(
        "Total de registros publicados: %s",
        total_registros
    )

    logging.info(
        "Integridade fornecedor/centro de custo: %.4f%%",
        qualidade["integridade_referencial"]
        ["fornecedores_centros_custo"]
        ["integridade_pct"]
    )

    logging.info(
        "Erros criticos: %s",
        len(erros)
    )

    logging.info("Ingestao cadastral concluida")

    return qualidade


if __name__ == "__main__":

    ingest_cadastros()
