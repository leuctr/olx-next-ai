"""Controle determinístico; regras a conferir com a política local oficial."""
def identity_ok(request):
    return request.get("status_identificacao") == "IDENTIFICADO" and bool(request.get("area"))

def authorized(request, payment):
    if not identity_ok(request) or not payment.get("area_dona"):
        return False
    if payment.get("restrito") is True:
        restriction = (payment.get("restricao_original") or "").casefold().strip()
        return restriction in ("sim (rh e finanças)", "sim (rh e financas)") and request["area"] in {"RH", "FINANCAS"}
    return payment.get("restrito") is False and request["area"] == payment["area_dona"]

def escalation(request, reason):
    return dict(id_pedido=request["id_pedido"], acao="escalar",
                protocolo=None, arquivo=None, motivo=reason,
                resposta_rascunho="Sua solicitação será encaminhada à equipe financeira para análise.")

def validate_decision(request, execution):
    decision = execution["decision"]
    def reject(reason, status="REPROVADO"):
        return escalation(request, reason), status, reason
    if execution["status"] != "CONCLUIDO":
        return reject("Processamento não concluído: " + execution["status"], execution["status"])
    if not identity_ok(request):
        return reject("Identidade não confirmada.")
    if not isinstance(decision, dict) or decision.get("id_pedido") != request["id_pedido"]:
        return reject("Identificador inválido.")
    action = decision.get("acao")
    if action not in ("enviar", "escalar", "pedir_informacao"):
        return reject("Ação inválida.")
    if any(not isinstance(decision.get(k), str) or not decision[k].strip()
           for k in ("motivo", "resposta_rascunho")):
        return reject("Justificativa ou resposta ausente.")
    # Resposta final usa texto seguro pré-definido; rascunho original permanece na auditoria.
    # Validação de texto livre contra vazamento de dados ainda precisa de testes.
    final = {k: decision.get(k) for k in ("id_pedido", "acao", "protocolo", "arquivo", "motivo", "resposta_rascunho")}
    if action == "enviar":
        matches = {}
        for search in execution["searches"]:
            if search["public"]["total_encontrado"] != 1 or search["public"]["truncado"]:
                continue
            for p in search["private"]:
                if p["protocolo"] == decision.get("protocolo") and p["arquivo_origem"] == decision.get("arquivo"):
                    matches[p["id_pagamento"]] = p
        if len(matches) != 1:
            return reject("Comprovante único não confirmado pelas consultas.")
        p = next(iter(matches.values()))
        if not authorized(request, p) or p["status_consolidacao"] != "VIA_CANDIDATA" or not p["protocolo"] or not p["arquivo_origem"]:
            return reject("Autorização ou integridade do comprovante não confirmada.")
        final["resposta_rascunho"] = "Localizamos o comprovante solicitado. Ele está disponível para envio."
    else:
        final["protocolo"] = final["arquivo"] = None
        final["resposta_rascunho"] = (
            "Poderia confirmar o protocolo, a data ou o valor do pagamento?"
            if action == "pedir_informacao" else
            "Sua solicitação será encaminhada à equipe financeira para análise.")
    return final, "APROVADO", "Validação determinística concluída."
