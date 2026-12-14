"""Interface injetável; nenhum dado é transmitido por padrão."""
from pathlib import Path
import json
import xml.etree.ElementTree as ET

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "payment_agent.xml"

def render_prompt(payload):
    root = ET.parse(PROMPT).getroot()
    inputs = root.find("inputs")
    for node in inputs:
        node.text = json.dumps(payload.get(node.tag), ensure_ascii=False, default=str)
    return ET.tostring(root, encoding="unicode")

def run_llm(payload, provider=None):
    if provider is None:
        raise RuntimeError("Provedor LLM não configurado; nenhuma chamada externa realizada.")
    result = provider(render_prompt(payload))
    return json.loads(result) if isinstance(result, str) else result
