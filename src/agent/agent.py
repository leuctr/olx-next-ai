"""Orquestra uma solicitação. Não envia documentos."""
from .guardrails import identity_ok, authorized, escalation, validate_output
from .retrieval import retrieve_payments
from .llm import run_llm

SAFE_FIELDS = ("protocolo", "data_pagamento", "valor", "favorecido",
               "forma_pagamento", "via", "arquivo_origem", "status_consolidacao")

def process_request(con, request, provider=None, policy_text=None):
    if not identity_ok(request):
        return {**escalation(request, "Identidade ou área não confirmada."),
                "llm_executado": False, "guardrail_status": "BLOQUEADO"}
    candidates, complete = retrieve_payments(con, (request.get("assunto") or "") + " " + (request.get("texto") or ""))
    allowed = [p for p in candidates if authorized(request, p)]
    if candidates and not allowed:
        return {**escalation(request, "Acesso ao comprovante não autorizado."),
                "llm_executado": False, "guardrail_status": "BLOQUEADO"}
    if provider is None or policy_text is None:
        return {**escalation(request, "Processamento de IA ou política oficial ainda não configurado."),
                "llm_executado": False, "guardrail_status": "PENDENTE_CONFIGURACAO"}
    payload = {
        "solicitacao": {k: request.get(k) for k in ("id_pedido", "texto", "assunto", "canal")},
        "solicitante": {"area": request["area"], "status": request["status_identificacao"]},
        "pagamentos_candidatos": [{k: p.get(k) for k in SAFE_FIELDS} for p in allowed],
        "guardrails": {"busca_completa": complete, "ambiguidade": len(candidates) > 1,
                       "restricao_detectada": len(allowed) != len(candidates)},
        "politica_atendimento": policy_text,
    }
    try:
        decision = run_llm(payload, provider)
        final = validate_output(request, decision, candidates, complete)
        return {**final, "llm_executado": True, "guardrail_status": "VALIDADO"}
    except Exception:
        return {**escalation(request, "Falha no processamento da IA."),
                "llm_executado": True, "guardrail_status": "FALHA"}
