"""DAG local: fetch_requests -> run_agent -> validate_decision -> save_results -> export_predictions."""
import argparse
import json
import sys
from pathlib import Path
from datetime import datetime, timezone
from time import perf_counter
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.agent.retrieval import fetch_requests
from src.agent.agent import run_agent
from src.agent.guardrails import validate_decision
from src.agent.llm import gemini_provider

def save_results(records, out):
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_parquet(out / "agent_audit.parquet", index=False)

def export_predictions(records, out):
    # Diagnósticos e falhas de configuração não são predições válidas.
    if not records or any(r["status_execucao"] not in ("CONCLUIDO", "IDENTIDADE_INVALIDA") for r in records):
        print("Exportação de predições desabilitada: processamento incompleto.")
        return
    columns = {"id_pedido": "Id_pedido", "acao": "acao", "protocolo": "Protocolo",
               "arquivo": "Arquivo", "motivo": "Justificativa", "resposta_rascunho": "resposta_rascunho"}
    pd.DataFrame(records)[list(columns)].rename(columns=columns).to_csv(
        out / "predicoes_parcial.csv", index=False, encoding="utf-8")

def pipeline(limit=10, pedido=None, provider=None, policy_text=None):
    records = []
    with duckdb.connect(str(ROOT / "data/olx.duckdb"), read_only=True) as con:
        requests = fetch_requests(con, limit, pedido)
        for request in requests:
            start = perf_counter()
            if provider is not None:
                for key in getattr(provider, "usage", {}):
                    provider.usage[key] = 0
            execution = run_agent(con, request, provider, policy_text)
            final, status, reason = validate_decision(request, execution)
            original = execution["decision"] or {}
            records.append({**final,
                "acao_llm": original.get("acao"),
                "decisao_llm_json": json.dumps(original, ensure_ascii=False, default=str),
                "acao_final": final["acao"],
                "guardrail_status": status,
                "guardrail_motivo": reason,
                "guardrail_interveio": status == "REPROVADO",
                "status_execucao": execution["status"],
                "llm_executado": execution["status"] == "CONCLUIDO" or execution["status"].startswith("FALHA_"),
                "consultas": len(execution["searches"]),
                **{k: getattr(provider, "usage", {}).get(k, 0) for k in
                   ("tokens_input", "tokens_output", "tokens_total", "chamadas_llm")},
                "tempo_execucao_ms": round((perf_counter() - start)*1000, 2),
                "data_execucao": datetime.now(timezone.utc).isoformat()})
    if not records:
        print("Nenhuma solicitação encontrada.")
        return records
    out = ROOT / "outputs"
    save_results(records, out)
    export_predictions(records, out)
    print(pd.DataFrame(records).groupby(["acao_final", "guardrail_status"]).size().to_string())
    return records

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--pedido")
    parser.add_argument("--gemini", action="store_true", help="Habilita chamadas externas ao Gemini")
    parser.add_argument("--authorized-data", action="store_true", help="Confirma autorização para transmitir os dados ao provedor")
    parser.add_argument("--policy", type=Path, default=ROOT / "data/raw/base_candidato/politica_atendimento.md")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit deve ser positivo")
    if args.gemini:
        if not args.authorized_data:
            parser.error("Confirme primeiro a autorização de uso dos dados com o provedor.")
        if not args.policy.is_file():
            parser.error("Arquivo de política oficial não encontrado; informe --policy.")
        policy = args.policy.read_text(encoding="utf-8-sig")
        if not policy.strip():
            parser.error("Política vazia.")
        pipeline(args.limit, args.pedido, gemini_provider(), policy)
    else:
        print("Modo diagnóstico: nenhuma chamada externa.")
        pipeline(args.limit, args.pedido)

if __name__ == "__main__":
    main()
