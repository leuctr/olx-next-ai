"""Política provisória: precisa ser conferida com o documento oficial."""
def identity_ok(request):
    return request.get("status_identificacao") == "IDENTIFICADO" and bool(request.get("area"))

def authorized(request, payment):
    if not identity_ok(request) or not payment.get("area_dona"):
        return False
    if payment.get("restrito") is True:
        # Apenas a restrição explicitamente observada no cadastro.
        restriction = (payment.get("restricao_original") or "").casefold().strip()
        if restriction not in ("sim (rh e finanças)", "sim (rh e financas)"):
            return False
        return request["area"] in {"RH", "FINANCAS"}
    if payment.get("restrito") is False:
        return request["area"] == payment["area_dona"]
    return False

def escalation(request, reason):
    return dict(id_pedido=request["id_pedido"], acao="escalar",
                protocolo=None, arquivo=None, motivo=reason)

def validate_output(request, decision, candidates, search_complete=False):
    if not isinstance(decision, dict) or decision.get("id_pedido") != request["id_pedido"]:
        return escalation(request, "Resposta do modelo inválida.")
    if decision.get("acao") not in {"enviar", "escalar", "pedir_informacao"}:
        return escalation(request, "Ação inválida.")
    if not isinstance(decision.get("motivo"), str) or not decision["motivo"].strip():
        return escalation(request, "Justificativa ausente.")
    if not identity_ok(request):
        return escalation(request, "Identidade ou área não confirmada.")
    if decision["acao"] != "enviar":
        # Saídas conservadoras: sem referência a documentos não liberados.
        return {**{k: decision.get(k) for k in ("id_pedido", "acao", "motivo")},
                "protocolo": None, "arquivo": None}
    matches = [p for p in candidates if
               p["protocolo"] == decision.get("protocolo") and
               p["arquivo_origem"] == decision.get("arquivo")]
    if (not search_complete or len(candidates) != 1 or len(matches) != 1
            or not authorized(request, matches[0])
            or matches[0]["status_consolidacao"] != "VIA_CANDIDATA"
            or not matches[0].get("protocolo") or not matches[0].get("arquivo_origem")):
        return escalation(request, "Envio bloqueado: correspondência ou autorização não confirmada.")
    return {k: decision.get(k) for k in ("id_pedido", "acao", "protocolo", "arquivo", "motivo")}
