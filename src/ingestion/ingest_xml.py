import re
import json
import logging
import pandas as pd
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timezone


# Configuração dos diretórios

ROOT = Path(__file__).resolve().parents[2]

INPUT_PATH = ROOT / "data/raw/base_candidato/comprovantes/xml"
OUTPUT_PATH = ROOT / "data/bronze"

OUTPUT_PATH.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

# Padrões para recuperação estrutural

PADRAO_INICIO = re.compile(
    rb"<(?:pagamento|Registro)(?=[\s>])"
)

PADRAO_REGISTRO = re.compile(
    rb"<(pagamento|Registro)(?=[\s>])[^>]*>.*?</\1\s*>",
    re.DOTALL
)

PADRAO_AMPERSAND = re.compile(
    rb"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)"
)


def get_attribute(elemento, atributo):
    """Retorna um atributo XML, quando existente."""
    if elemento is None:
        return None

    return elemento.get(atributo)


def parse_v1(elemento):
    """Extrai os campos do layout XML v1."""

    conta = elemento.find("contaDestino")
    segunda_via = elemento.find("segundaVia")

    return {
        "protocolo": elemento.findtext("protocolo"),
        "data_pagamento": elemento.findtext("dataPagamento"),
        "valor": elemento.findtext("valor"),
        "forma_pagamento": elemento.findtext("tipo"),
        "favorecido": elemento.findtext("favorecido/nome"),
        "cnpj": elemento.findtext("favorecido/cnpj"),
        "centro_custo": elemento.findtext("centroCusto"),
        "banco": get_attribute(conta, "banco"),
        "agencia": get_attribute(conta, "agencia"),
        "conta_destino": get_attribute(conta, "conta"),
        "codigo_barras": elemento.findtext("codigoBarras"),
        "descricao": elemento.findtext("descricao"),
        "autenticacao": elemento.findtext("autenticacao"),
        "via": 2 if segunda_via is not None else 1,
        "segunda_via_raw": (
            ET.tostring(segunda_via, encoding="unicode")
            if segunda_via is not None else None
        ),
        "layout_origem": "v1"
    }


def parse_v2(elemento):
    """Extrai os campos do layout XML v2."""

    favorecido = elemento.find("Fav")
    conta = elemento.find("Conta")

    return {
        "protocolo": elemento.get("protocolo"),
        "data_pagamento": elemento.get("data"),
        "valor": elemento.get("vlr"),
        "forma_pagamento": elemento.get("forma"),
        "favorecido": elemento.findtext("Fav"),
        "cnpj": get_attribute(favorecido, "cnpj"),
        "centro_custo": elemento.findtext("CC"),
        "banco": get_attribute(conta, "b"),
        "agencia": get_attribute(conta, "a"),
        "conta_destino": get_attribute(conta, "c"),
        "codigo_barras": elemento.findtext("CodBarras"),
        "descricao": elemento.findtext("Obs"),
        "autenticacao": None,
        "via": elemento.get("via", "1"),
        "segunda_via_raw": elemento.get("emitido"),
        "layout_origem": "v2"
    }


def extrair_registro(
    elemento,
    arquivo,
    posicao,
    status
):
    """Identifica o layout e adiciona rastreabilidade."""

    if elemento.tag == "pagamento":
        registro = parse_v1(elemento)

    elif elemento.tag == "Registro":
        registro = parse_v2(elemento)

    else:
        raise ValueError("Layout XML desconhecido")

    registro.update({
        "arquivo_origem": arquivo.name,
        "registro_origem": posicao,
        "status_parsing": status,
        "data_ingestao": datetime.now(
            timezone.utc
        ).isoformat()
    })

    return registro



def recuperar_parcial_xml(fragmento, arquivo, posicao, motivo):
    """Recupera campos fechados/atributos completos sem reparar conteúdo por inferência."""
    import html
    texto = fragmento.decode("utf-8", errors="replace")
    registro = dict.fromkeys(("protocolo", "data_pagamento", "valor", "forma_pagamento",
        "favorecido", "cnpj", "centro_custo", "banco", "agencia", "conta_destino",
        "codigo_barras", "descricao", "autenticacao", "via", "segunda_via_raw"))
    def unico(valores):
        valores = {html.unescape(v.strip()) for v in valores if v.strip() and "\ufffd" not in v}
        return valores.pop() if len(valores) == 1 else None
    def tag(nome):
        return unico(re.findall(r"<" + nome + r"(?:\s[^<>]*)?>([^<>]*)</" + nome + r"\s*>", texto))
    def atributo(abertura, nome):
        return unico([m[1] for m in re.findall(r"(?<![\w:-])" + nome + r"\s*=\s*(['\"])(.*?)\1", abertura)])
    abertura = re.match(r"<(pagamento|Registro)(?=[\s>])[^<>]*>", texto)
    layout = "v2" if texto.startswith("<Registro") else "v1"
    if layout == "v2":
        if abertura:
            for campo, attr in (("protocolo","protocolo"),("data_pagamento","data"),("valor","vlr"),("forma_pagamento","forma"),("via","via")):
                registro[campo] = atributo(abertura.group(), attr)
        registro["favorecido"] = tag("Fav")
        registro["centro_custo"] = tag("CC")
        fav = re.findall(r"<Fav(?=[\s>])[^<>]*>", texto)
        if len(fav) == 1:
            registro["cnpj"] = atributo(fav[0], "cnpj")
    else:
        for campo, nome in (("protocolo","protocolo"),("data_pagamento","dataPagamento"),("valor","valor"),("forma_pagamento","tipo"),("favorecido","nome"),("cnpj","cnpj"),("centro_custo","centroCusto")):
            registro[campo] = tag(nome)
        if re.search(r"<segundaVia(?=[\s>/])", texto):
            registro["via"] = "2"
    registro.update(arquivo_origem=arquivo.name, registro_origem=posicao,
        layout_origem=layout, status_parsing="RECUPERACAO_PARCIAL",
        motivo_recuperacao=motivo, registro_original=texto,
        data_ingestao=datetime.now(timezone.utc).isoformat())
    return registro

def recuperar_arquivo(arquivo):
    """Recupera registros individuais de XMLs malformados."""

    conteudo = arquivo.read_bytes()

    inicios = list(
        PADRAO_INICIO.finditer(conteudo)
    )

    registros = []
    rejeitados = []

    for i, inicio in enumerate(inicios):

        fim = (
            inicios[i + 1].start()
            if i + 1 < len(inicios)
            else len(conteudo)
        )

        fragmento = conteudo[inicio.start():fim]

        registro = PADRAO_REGISTRO.match(fragmento)

        rejeicao = {
            "arquivo_origem": arquivo.name,
            "registro_origem": i + 1,
            "byte_inicio": inicio.start()
        }

        if registro is None:
            registros.append(recuperar_parcial_xml(
                fragmento, arquivo, i + 1, "REGISTRO_INCOMPLETO"
            ))
            continue

        xml_original = registro.group()

        try:
            elemento = ET.fromstring(xml_original)

            status = "RECUPERADO_SEM_ALTERACAO"

        except ET.ParseError:

            xml_corrigido = PADRAO_AMPERSAND.sub(
                b"&amp;",
                xml_original
            )

            try:
                elemento = ET.fromstring(xml_corrigido)

                status = "CORRECAO_AMPERSAND"

            except ET.ParseError as erro:

                registros.append(recuperar_parcial_xml(
                    fragmento, arquivo, i + 1, str(erro)
                ))

                continue

        registros.append(
            extrair_registro(
                elemento,
                arquivo,
                i + 1,
                status
            )
        )

    return registros, rejeitados


def ingest_xml():
    """Executa a ingestão completa dos comprovantes XML."""

    arquivos = sorted(INPUT_PATH.glob("*.xml"))

    if not arquivos:
        raise FileNotFoundError(
            "Nenhum arquivo XML encontrado"
        )

    pagamentos = []
    rejeitados = []
    arquivos_com_erro = []
    qualidade_arquivos = []

    for arquivo in arquivos:

        inicio_pagamentos = len(pagamentos)
        inicio_rejeitados = len(rejeitados)

        try:

            root = ET.parse(arquivo).getroot()

            elementos = [
                elemento
                for elemento in root.iter()
                if elemento.tag in ("pagamento", "Registro")
            ]

            for posicao, elemento in enumerate(
                elementos, start=1
            ):

                pagamentos.append(
                    extrair_registro(
                        elemento,
                        arquivo,
                        posicao,
                        "OK"
                    )
                )

            status_arquivo = "OK"

        except ET.ParseError:

            arquivos_com_erro.append(arquivo.name)

            recuperados, falhas = recuperar_arquivo(
                arquivo
            )

            pagamentos.extend(recuperados)
            rejeitados.extend(falhas)

            status_arquivo = "RECUPERACAO"

        qualidade_arquivos.append({
            "arquivo": arquivo.name,
            "status": status_arquivo,
            "registros_extraidos": (
                len(pagamentos) - inicio_pagamentos
            ),
            "registros_rejeitados": (
                len(rejeitados) - inicio_rejeitados
            )
        })

    df_pagamentos = pd.DataFrame(pagamentos)
    for campo in ("motivo_recuperacao", "registro_original"):
        if campo not in df_pagamentos:
            df_pagamentos[campo] = None

    df_rejeitados = pd.DataFrame(
        rejeitados,
        columns=[
            "arquivo_origem",
            "registro_origem",
            "byte_inicio",
            "motivo"
        ]
    )

    if df_pagamentos.empty:
        raise ValueError("Nenhum pagamento extraído")

    # Bronze: preservar os formatos dos campos de origem
    df_pagamentos["via"] = df_pagamentos["via"].astype(
        "string"
    )

    df_pagamentos.to_parquet(
        OUTPUT_PATH / "payments_xml.parquet",
        index=False
    )

    df_rejeitados.to_parquet(
        OUTPUT_PATH / "rejected_xml.parquet",
        index=False
    )

    total_identificado = (
        len(df_pagamentos) + len(df_rejeitados)
    )

    qualidade = {
        "fonte": "XML",
        "arquivos_processados": len(arquivos),
        "arquivos_com_erro": len(arquivos_com_erro),
        "registros_identificados": total_identificado,
        "registros_extraidos": len(df_pagamentos),
        "registros_rejeitados": len(df_rejeitados),
        "cobertura_estrutural_pct": round(
            len(df_pagamentos) /
            total_identificado * 100,
            4
        ),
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
        "detalhamento_arquivos": qualidade_arquivos
    }

    with open(
        OUTPUT_PATH / "quality_xml.json",
        "w",
        encoding="utf-8"
    ) as arquivo:

        json.dump(
            qualidade,
            arquivo,
            indent=4,
            ensure_ascii=False
        )

    logging.info(
        "Arquivos processados: %s", len(arquivos)
    )

    logging.info(
        "Registros extraídos: %s", len(df_pagamentos)
    )

    logging.info(
        "Registros rejeitados: %s", len(df_rejeitados)
    )

    logging.info(
        "Ingestão XML concluída"
    )

    return qualidade


if __name__ == "__main__":
    ingest_xml()