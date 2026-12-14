"""Busca inicial conservadora, sem entregar a base completa ao modelo."""
import re

def fetch_requests(con, limit, pedido=None):
    sql = "SELECT * FROM gold.fct_requests"
    params = []
    if pedido is not None:
        sql += " WHERE id_pedido = ?"
        params.append(pedido)
    sql += " ORDER BY id_pedido LIMIT ?"
    params.append(limit)
    return rows(con.execute(sql, params))

def rows(cursor):
    names = [c[0] for c in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]

def retrieve_payments(con, text):
    # Primeira versão: protocolo literal. Busca semântica será adicionada
    # após inspeção autorizada dos padrões reais de solicitações.
    tokens = list(dict.fromkeys(re.findall(r"[A-Z0-9][A-Z0-9_-]{2,}", text.upper())))
    if not tokens:
        return [], False
    placeholders = ",".join("?" for _ in tokens)
    candidates = rows(con.execute(
        f"SELECT * FROM gold.fct_payments WHERE protocolo IN ({placeholders})",
        tokens))
    # A existência de uma referência literal não resolve automaticamente
    # a solicitação: o modelo ainda interpreta e recomenda a ação.
    return candidates, bool(candidates)
