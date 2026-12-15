"""Contrato de Tool Calling independente do provedor; sem chamadas externas por padrão."""
from pathlib import Path
import json
import xml.etree.ElementTree as ET

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "payment_agent.xml"
MAX_TOOL_ROUNDS = 4
MIN_CALL_INTERVAL_SECONDS = 5.0

def render_prompt(payload):
    root = ET.parse(PROMPT).getroot()
    for node in root.find("inputs"):
        node.text = json.dumps(payload.get(node.tag), ensure_ascii=False, default=str)
    return ET.tostring(root, encoding="unicode")

def run_llm(payload, tool, execute, provider):
    # provider(messages, tools) retorna {"tool_calls": [{"id":..., "name":...,
    # "arguments": {...}}]} OU {"decision": {...}}.
    messages = [{"role": "system", "content": render_prompt(payload)}]
    for turn in range(MAX_TOOL_ROUNDS + 1):
        response = provider(messages, [tool] if turn < MAX_TOOL_ROUNDS else [])
        if not isinstance(response, dict):
            raise ValueError("Resposta inválida")
        calls = response.get("tool_calls")
        if not calls:
            decision = response.get("decision")
            if not isinstance(decision, dict):
                raise ValueError("Decisão ausente")
            return decision
        if turn == MAX_TOOL_ROUNDS or len(calls) != 1:
            raise ValueError("Limite de consultas excedido; use uma ferramenta por rodada")
        call = calls[0]
        if call.get("name") != tool["name"]:
            raise ValueError("Ferramenta não permitida")
        messages.append({"role": "assistant", "tool_calls": calls})
        try:
            result = execute(call["arguments"])
        except (ValueError, TypeError, KeyError):
            result = {"erro": "Filtros inválidos; revise os parâmetros."}
        messages.append({"role": "tool", "tool_call_id": call["id"],
                         "content": json.dumps(result, default=str, ensure_ascii=False)})
    raise RuntimeError("Decisão não concluída")

def gemini_provider(model=None):
    """Cria um provedor por solicitação, preservando o histórico nativo do Gemini."""
    import os
    import time
    from google import genai
    from google.genai import errors
    from google.genai import types
    key = os.getenv("GEMINI_API_KEY_LLM") or os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Configure GEMINI_API_KEY_LLM no Codespaces.")
    client = genai.Client(api_key=key,
                          http_options=types.HttpOptions(api_version="v1beta", timeout=120000))
    model = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    history = []
    # Compartilhado entre todos os pedidos deste provedor; não reiniciar
    # junto com o histórico de uma solicitação.
    last_call_started = None

    def throttle():
        nonlocal last_call_started
        if last_call_started is not None:
            remaining = MIN_CALL_INTERVAL_SECONDS - (time.monotonic() - last_call_started)
            if remaining > 0:
                time.sleep(remaining)
        last_call_started = time.monotonic()

    usage = {"tokens_input": 0, "tokens_output": 0, "tokens_total": 0, "chamadas_llm": 0}
    def provider(messages, tools):
        if len(messages) == 1:
            history.clear()
            for k in usage:
                usage[k] = 0
            history.append(types.Content(role="user", parts=[
                types.Part.from_text(text="Analise a solicitação fornecida nas instruções.")]))
        else:
            last = messages[-1]
            history.append(types.Content(role="user", parts=[
                types.Part.from_function_response(name="buscar_comprovantes",
                    response=json.loads(last["content"]))]))
        declarations = [types.Tool(function_declarations=[
            types.FunctionDeclaration(name=t["name"], description=t["description"],
                                      parameters_json_schema=t["parameters"]) for t in tools])] if tools else []
        config = types.GenerateContentConfig(
            system_instruction=messages[0]["content"], tools=declarations,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
        for attempt in range(4):
            throttle()
            usage["chamadas_llm"] += 1
            try:
                response = client.models.generate_content(model=model, contents=history, config=config)
                break
            except errors.APIError as exc:
                code = getattr(exc, "code", None)
                if code not in (429, 500, 502, 503, 504) or attempt == 3:
                    raise
                delay = (30 if code == 429 else 2) * 2 ** attempt
                print(f"Gemini HTTP {code}: nova tentativa em {delay}s.", flush=True)
                time.sleep(delay)
        metadata = response.usage_metadata
        if metadata:
            usage["tokens_input"] += metadata.prompt_token_count or 0
            usage["tokens_output"] += (metadata.candidates_token_count or 0) + (getattr(metadata, "thoughts_token_count", None) or 0)
            usage["tokens_total"] += metadata.total_token_count or 0
        content = response.candidates[0].content
        history.append(content)
        calls = response.function_calls or []
        if calls:
            return {"tool_calls": [{"id": c.id or str(i), "name": c.name,
                                    "arguments": dict(c.args or {})} for i,c in enumerate(calls)]}
        raw = (response.text or "").strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        return {"decision": json.loads(raw)}
    provider.usage = usage
    return provider
