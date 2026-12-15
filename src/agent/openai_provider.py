"""Adaptador OpenAI, mantendo o contrato de ferramentas do agente."""
import json
import threading
from openai import OpenAI

class BudgetExceeded(RuntimeError):
    code = 402

class Budget:
    """Limite preventivo de consumo estimado; não substitui cobrança do provedor."""
    def __init__(self, limit=8.0, spent=0.0):
        self.limit = limit
        self.spent = spent
        self.reserved = 0.0
        self.lock = threading.Lock()

    def reserve(self, amount):
        with self.lock:
            if self.spent + self.reserved + amount > self.limit:
                raise BudgetExceeded("Limite preventivo atingido")
            self.reserved += amount

    def settle(self, reserved, cost):
        with self.lock:
            self.reserved -= reserved
            self.spent += cost

def openai_provider(model="gpt-6-luna", budget=None, client=None):
    client = client or OpenAI(max_retries=0, timeout=90.0)
    usage = dict(tokens_input=0, tokens_output=0, tokens_total=0, chamadas_llm=0)
    def provider(messages, tools):
        native = []
        for m in messages:
            if m["role"] == "assistant":
                native.append({"role":"assistant", "tool_calls":[
                    {"id":c["id"],"type":"function","function":{
                        "name":c["name"],"arguments":json.dumps(c["arguments"],ensure_ascii=False)}}
                    for c in m["tool_calls"]]})
            else:
                native.append(dict(m))
        native.insert(1, {"role":"user","content":"Analise a solicitação fornecida nas instruções. Retorne JSON na decisão final."})
        kwargs = dict(model=model, messages=native, max_completion_tokens=1500, reasoning_effort="none")
        if tools:
            kwargs.update(tools=[{"type":"function","function":t} for t in tools],
                          parallel_tool_calls=False)
        # Estimativa conservadora de reserva por chamada; contabiliza tarifa sem cache.
        reservation = ((len(json.dumps(native,ensure_ascii=False).encode("utf-8"))+
                        len(json.dumps(tools).encode("utf-8"))+1024)*0.10+1500*0.50)/1e6
        if budget is not None:
            budget.reserve(reservation)
        cost = 0.0
        try:
            usage["chamadas_llm"] += 1
            response = client.chat.completions.create(**kwargs)
            u = response.usage
            if u:
                usage["tokens_input"] += u.prompt_tokens
                usage["tokens_output"] += u.completion_tokens
                usage["tokens_total"] += u.total_tokens
                cost = (u.prompt_tokens*0.10 + u.completion_tokens*0.50)/1e6
            else:
                cost = reservation
            msg = response.choices[0].message
            if msg.tool_calls:
                return {"tool_calls":[{"id":c.id,"name":c.function.name,
                         "arguments":json.loads(c.function.arguments)} for c in msg.tool_calls]}
            raw = (msg.content or "").strip()
            if raw.startswith("```"):
                raw = raw.split("\n",1)[1].rsplit("```",1)[0].strip()
            return {"decision":json.loads(raw)}
        except Exception as exc:
            # O agente existente registra códigos HTTP via atributo code.
            status = getattr(exc,"status_code",None)
            if isinstance(status,int):
                exc.code = status
            if not cost and not isinstance(status,int):
                cost = reservation  # cobrança incerta em falhas de transporte
            raise
        finally:
            if budget is not None:
                budget.settle(reservation,cost)
    provider.usage = usage
    provider.model = model
    return provider
