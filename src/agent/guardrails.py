"""Controle determinístico; regras a conferir com a política local oficial."""
import re

def normalize_protocol(value):
    return re.sub(r'[^A-Z0-9]', '', str(value or '').upper())

def identity_ok(request):
    return request.get("status_identificacao") == "IDENTIFICADO" and bool(request.get("area"))

def authorized(request, payment):
    # Centro de custo extraído de fragmento não é evidência confiável de autorização.
    if payment.get("status_parsing") == "RECUPERACAO_PARCIAL":
        return False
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
            public, private = search["public"], search["private"]
            if public["truncado"] or not private:
                continue
            if len({p["id_pagamento"] for p in private}) != 1:
                continue
            if any(not authorized(request, p) for p in private):
                continue
            for p in private:
                if (normalize_protocol(p.get("protocolo")) and
                    normalize_protocol(p.get("protocolo")) == normalize_protocol(decision.get("protocolo")) and
                    p["arquivo_origem"] == decision.get("arquivo")):
                    key = (p["id_pagamento"], p.get("arquivo_origem"), p.get("aba_origem"), p.get("registro_origem"))
                    matches[key] = p
        if len(matches) != 1:
            # Ambiguidade comprovada por busca integral, sem restrições de acesso:
            # solicitar esclarecimento, nunca escolher arbitrariamente um pagamento.
            searches = execution["searches"]
            if searches and all(
                not s["public"]["truncado"] and not s["public"]["restricao_detectada"]
                and s["private"] and all(authorized(request, p) for p in s["private"])
                and len({p["id_pagamento"] for p in s["private"]}) > 1
                for s in searches
            ):
                reason = "Mais de um pagamento identificado; solicite dados para distinguir os pagamentos."
                return dict(id_pedido=request["id_pedido"], acao="pedir_informacao",
                            protocolo=None, arquivo=None, motivo=reason,
                            resposta_rascunho="Poderia confirmar o protocolo, a data ou o valor do pagamento?"), "REPROVADO", reason
            return reject("Pagamento único e comprovante inequívoco não confirmados pelas consultas.")
        p = next(iter(matches.values()))
        if not authorized(request, p) or not p.get("protocolo") or not p.get("arquivo_origem"):
            return reject("Autorização ou referência do comprovante não confirmada.")
        # Campos opcionais ausentes não são motivo de bloqueio.
        # Conflitos de protocolo e vias continuam impedindo envio automático.
        if p["status_consolidacao"] in ("PROTOCOLO_AMBIGUO", "VIA_DESCONHECIDA", "EMPATE_VIA"):
            return reject("Conflito entre pagamentos ou vias não resolvido.")
        if p.get("quantidade_comprovantes", 1) > 1:
            if p.get("via") is None or p.get("via") != p.get("maior_via"):
                return reject("Via mais recente não confirmada.")
        final["protocolo"] = p["protocolo"]
        final["resposta_rascunho"] = "Localizamos o comprovante solicitado. Ele está disponível para envio."
    else:
        final["protocolo"] = final["arquivo"] = None
        final["resposta_rascunho"] = (
            "Poderia confirmar o protocolo, a data ou o valor do pagamento?"
            if action == "pedir_informacao" else
            "Sua solicitação será encaminhada à equipe financeira para análise.")
    return final, "APROVADO", "Validação determinística concluída."
