"""Task run_agent: interpretação, consultas e decisão original."""
from .guardrails import identity_ok
from .retrieval import buscar_comprovantes, TOOL
from .llm import run_llm

def run_agent(con, request, provider=None, policy_text=None):
    result = {"decision": None, "searches": [], "status": "PENDENTE_CONFIGURACAO"}
    if not identity_ok(request):
        result["status"] = "IDENTIDADE_INVALIDA"
        return result
    if provider is None or not policy_text:
        return result
    def execute(filters):
        public, private = buscar_comprovantes(con, request, filters)
        result["searches"].append({"public": public, "private": private, "filters": filters})
        return public
    payload = {
        "solicitacao": {k: request.get(k) for k in ("id_pedido", "texto", "assunto", "canal", "data_hora")},
        "solicitante": {"area": request["area"], "status": request["status_identificacao"]},
        "politica_atendimento": policy_text,
    }
    try:
        result["decision"] = run_llm(payload, TOOL, execute, provider)
        result["status"] = "CONCLUIDO"
    except Exception as exc:
        # Não registrar detalhes de exceções que possam conter dados pessoais.
        result["status"] = "FALHA_" + type(exc).__name__
        code = getattr(exc, "code", None)
        result["error_http"] = code if isinstance(code, int) else None
    return result
