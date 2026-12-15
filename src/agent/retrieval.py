"""Ferramenta parametrizada de consulta à Gold; sem SQL livre do modelo."""
from datetime import date
from decimal import Decimal, InvalidOperation
import re
import unicodedata
from .guardrails import authorized, normalize_protocol

MAX_CANDIDATES = 25
FIELDS = ("protocolo", "fornecedor", "cnpj", "data_inicio", "data_fim", "valor", "valor_tolerancia")
TOOL = {"name": "buscar_comprovantes",
        "description": "Busca pagamentos por protocolo, fornecedor (inclusive grafia aproximada), CNPJ, intervalo de datas ou valor. Combine filtros para refinar.",
        "parameters": {"type": "object", "properties": {
            k: {"type": "string", "description": d} for k, d in zip(FIELDS, (
                "Protocolo", "Nome do fornecedor", "CNPJ", "Data inicial ISO AAAA-MM-DD",
                "Data final ISO AAAA-MM-DD", "Valor decimal em reais, ponto decimal", "Tolerância em reais apenas para valores aproximados explicitamente solicitados"))},
            "additionalProperties": False}}

def rows(cursor):
    names = [c[0] for c in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]

def fetch_requests(con, limit, pedido=None):
    sql = "SELECT * FROM gold.fct_requests"
    params = []
    if pedido is not None:
        sql += " WHERE id_pedido = ?"
        params.append(pedido)
    return rows(con.execute(sql + " ORDER BY id_pedido LIMIT ?", [*params, limit]))

def normalize(text):
    text = unicodedata.normalize("NFKD", text.upper())
    return " ".join(re.sub(r"[^A-Z0-9 ]", " ", "".join(c for c in text if not unicodedata.combining(c))).split())

def buscar_comprovantes(con, request, filters):
    if not isinstance(filters, dict) or set(filters) - set(FIELDS):
        raise ValueError("Filtros inválidos")
    if any(not isinstance(v, str) or len(v) > 200 for v in filters.values()):
        raise ValueError("Filtros devem ser strings de até 200 caracteres")
    f = {k: v.strip() for k, v in filters.items() if v.strip()}
    clauses, params = [], []
    for k in ("protocolo", "cnpj"):
        if k in f:
            v = normalize_protocol(f[k]) if k == "protocolo" else re.sub(r"\D", "", f[k])
            if k == "protocolo" and not v:
                raise ValueError("Protocolo inválido")
            if k == "cnpj" and len(v) != 14:
                raise ValueError("CNPJ deve ter 14 dígitos")
            clauses.append("regexp_replace(upper(protocolo), '[^A-Z0-9]', '', 'g') = ?" if k == "protocolo" else "cnpj = ?")
            params.append(v)
    if "fornecedor" in f:
        name = normalize(f["fornecedor"])
        if len(name) < 3:
            raise ValueError("Fornecedor muito curto")
        clauses.append("""(contains(coalesce(favorecido_normalizado,''), ?)
            OR contains(coalesce(razao_social_normalizada,''), ?)
            OR jaro_winkler_similarity(coalesce(favorecido_normalizado,''), ?) >= 0.84
            OR jaro_winkler_similarity(coalesce(razao_social_normalizada,''), ?) >= 0.84)""")
        params.extend([name] * 4)
    for key, op in (("data_inicio", ">="), ("data_fim", "<=")):
        if key in f:
            clauses.append(f"data_pagamento {op} ?")
            params.append(date.fromisoformat(f[key]))
    if "data_inicio" in f and "data_fim" in f and f["data_inicio"] > f["data_fim"]:
        raise ValueError("Intervalo de datas inválido")
    if "valor_tolerancia" in f and "valor" not in f:
        raise ValueError("Tolerância exige valor")
    if "valor" in f:
        try:
            value = Decimal(f["valor"])
            if not value.is_finite() or value < 0 or value != value.quantize(Decimal(".01")):
                raise ValueError("Valor inválido")
        except InvalidOperation as exc:
            raise ValueError("Valor inválido") from exc
        try:
            tolerance = Decimal(f.get("valor_tolerancia", "0"))
            if not tolerance.is_finite() or tolerance < 0 or tolerance > min(value * Decimal("0.10"), Decimal("10000")):
                raise ValueError("Tolerância inválida; máximo 10% do valor e R$ 10.000")
        except InvalidOperation as exc:
            raise ValueError("Tolerância inválida") from exc
        clauses.append("valor BETWEEN ? AND ?")
        params.extend([value - tolerance, value + tolerance])
    if not clauses:
        raise ValueError("Informe pelo menos um filtro")
    # Não filtrar por área antes de contar: isso esconderia ambiguidades.
    sql = " FROM gold.fct_payments WHERE " + " AND ".join(clauses)
    count = con.execute("SELECT count(*)" + sql, params).fetchone()[0]
    candidates = rows(con.execute("SELECT *" + sql + " ORDER BY id_pagamento LIMIT ?", [*params, MAX_CANDIDATES]))
    allowed = [p for p in candidates if authorized(request, p)]
    safe = ("id_pagamento", "protocolo", "data_pagamento", "valor", "favorecido", "forma_pagamento",
            "via", "arquivo_origem", "status_consolidacao", "quantidade_comprovantes",
            "area_dona", "centro_custo", "maior_via", "ordem_via",
            "data_pagamento_original", "valor_original", "via_original", "unidade_valor_original", "forma_pagamento_original")
    result = {"total_encontrado": count, "truncado": count > MAX_CANDIDATES,
              "restricao_detectada": len(allowed) != len(candidates),
              "total_pagamentos": len({p["id_pagamento"] for p in candidates}) if count <= MAX_CANDIDATES else None,
              "candidatos": [{**{k: p.get(k) for k in safe}, "acesso_autorizado": True} for p in allowed]}
    # Evidências completas ficam exclusivamente no processo local.
    return result, candidates
