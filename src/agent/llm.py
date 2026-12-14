"""Contrato de Tool Calling independente do provedor; sem chamadas externas por padrão."""
from pathlib import Path
import json
import xml.etree.ElementTree as ET

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "payment_agent.xml"
MAX_TOOL_ROUNDS = 4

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
