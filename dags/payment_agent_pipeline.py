"""Execução local em modo diagnóstico; sem envio e sem chamadas externas."""
import argparse
import sys
from pathlib import Path
from datetime import datetime, timezone
from time import perf_counter
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.agent.retrieval import fetch_requests
from src.agent.agent import process_request

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--pedido")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit deve ser positivo")
    results = []
    with duckdb.connect(str(ROOT / "data/olx.duckdb"), read_only=True) as con:
        for request in fetch_requests(con, args.limit, args.pedido):
            start = perf_counter()
            result = process_request(con, request)
            result["tempo_execucao_ms"] = round((perf_counter() - start) * 1000, 2)
            result["data_execucao"] = datetime.now(timezone.utc).isoformat()
            results.append(result)
    if not results:
        print("Nenhuma solicitação encontrada.")
        return
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    df = pd.DataFrame(results)
    df.to_parquet(out / "agent_diagnostic.parquet", index=False)
    print(df.groupby(["acao", "guardrail_status"]).size().to_string())
    print("Modo diagnóstico: não representa avaliação de um LLM.")

if __name__ == "__main__":
    main()
