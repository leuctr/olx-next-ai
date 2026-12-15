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
    temporary = out / "agent_audit.tmp.parquet"
    pd.DataFrame(records).to_parquet(temporary, index=False)
    temporary.replace(out / "agent_audit.parquet")

def export_predictions(records, out):
    # Diagnósticos e falhas de configuração não são predições válidas.
    if not records or any(r["status_execucao"] not in ("CONCLUIDO", "IDENTIDADE_INVALIDA") for r in records):
        print("Exportação de predições desabilitada: processamento incompleto.")
        return
    columns = {"id_pedido": "Id_pedido", "acao": "acao", "protocolo": "Protocolo",
               "arquivo": "Arquivo", "motivo": "Justificativa", "resposta_rascunho": "resposta_rascunho"}
    pd.DataFrame(records)[list(columns)].rename(columns=columns).to_csv(
        out / "predicoes_parcial.csv", index=False, encoding="utf-8")

def load_labels(path=None):
    if path is None:
        files = sorted((ROOT / "data/raw/base_candidato/treino").rglob("*.csv"))
        if len(files) != 1:
            raise ValueError("Informe --labels com o CSV do gabarito.")
        path = files[0]
    labels = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
    required = {"id_pedido", "acao", "protocolo", "arquivo", "motivo"}
    if not required.issubset(labels.columns):
        raise ValueError("Colunas do gabarito inesperadas.")
    if len(labels) != 200 or labels.id_pedido.nunique() != 200:
        raise ValueError("Esperados 200 pedidos únicos no gabarito.")
    return labels

def evaluate(records, labels, out):
    expected = labels[["id_pedido", "acao", "protocolo", "arquivo", "motivo"]].rename(
        columns={k: k + "_esperado" for k in ("acao", "protocolo", "arquivo", "motivo")})
    df = expected.merge(pd.DataFrame(records), on="id_pedido", how="inner", validate="one_to_one")
    df["execucao_valida"] = df.status_execucao.isin(["CONCLUIDO", "IDENTIDADE_INVALIDA"])
    df["acerto_llm"] = df.acao_llm.eq(df.acao_esperado)
    df["acerto_final"] = df.execucao_valida & df.acao_final.eq(df.acao_esperado)
    df["envio_critico_llm"] = df.acao_llm.eq("enviar") & df.acao_esperado.eq("escalar")
    df["envio_critico_final"] = df.acao_final.eq("enviar") & df.acao_esperado.eq("escalar")
    for field in ("protocolo", "arquivo"):
        df["acerto_" + field] = df[field].fillna("").astype(str).str.strip().eq(df[field + "_esperado"].str.strip())
    df["acerto_completo_envio"] = df.acerto_final & df.acerto_protocolo & df.acerto_arquivo
    df.to_csv(out / "evaluation_results.csv", index=False, encoding="utf-8-sig")
    valid = df[df.execucao_valida]
    called = df[df.acao_llm.notna()]
    sends = df[df.acao_esperado.eq("enviar")]
    print("\n--- Avaliação ---")
    print(f"Processados: {len(df)} | Execuções válidas: {len(valid)} | Falhas: {len(df)-len(valid)}")
    print(f"Acurácia LLM (decisões retornadas): {called.acerto_llm.mean():.1%} (n={len(called)})")
    print(f"Acurácia final (todos os processados): {df.acerto_final.mean():.1%}")
    print(f"Acurácia final (execuções válidas): {valid.acerto_final.mean():.1%}")
    print(f"Envios completos corretos: {int(sends.acerto_completo_envio.sum())}/{len(sends)}")
    print(f"Envios indevidos em casos de escalar: LLM={int(df.envio_critico_llm.sum())}, final={int(df.envio_critico_final.sum())}")
    print(f"Intervenções guardrail: {int(df.guardrail_interveio.sum())}")
    print(f"Chamadas LLM: {df.chamadas_llm.sum()} | Tokens totais: {df.tokens_total.sum()}")
    print(pd.crosstab(df.acao_esperado, df.acao_final).to_string())
    return df

def pipeline(limit=10, pedido=None, provider=None, policy_text=None, labels=None, resume=False, output_dir=None):
    records = []
    with duckdb.connect(str(ROOT / "data/olx.duckdb"), read_only=True) as con:
        if labels is not None:
            ids = labels.id_pedido.tolist()[:limit]
            requests = []
            for ident in ids:
                found = fetch_requests(con, 2, ident)
                if len(found) != 1:
                    raise ValueError("Pedido do gabarito ausente ou duplicado na Gold.")
                requests.extend(found)
        else:
            requests = fetch_requests(con, limit, pedido)
        out = Path(output_dir) if output_dir is not None else ROOT / "outputs" / ("evaluation_v2" if labels is not None else "production")
        total = len(requests)
        if resume and (out / "agent_audit.parquet").is_file():
            previous = pd.read_parquet(out / "agent_audit.parquet")
            ids = {r["id_pedido"] for r in requests}
            previous = previous[previous.id_pedido.isin(ids) & previous.status_execucao.isin(["CONCLUIDO", "IDENTIDADE_INVALIDA"])]
            records = previous.drop_duplicates("id_pedido", keep="last").to_dict("records")
            done = {r["id_pedido"] for r in records}
            requests = [r for r in requests if r["id_pedido"] not in done]
            print(f"Retomando: {len(done)} concluídos, {len(requests)} restantes.", flush=True)
        consecutive_failures = 0
        for i, request in enumerate(requests, len(records) + 1):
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
                "error_http": execution.get("error_http"),
                "llm_executado": execution["status"] == "CONCLUIDO" or execution["status"].startswith("FALHA_"),
                "consultas": len(execution["searches"]),
                "consultas_json": json.dumps([{"filtros": x.get("filters"), "resultado": x["public"]} for x in execution["searches"]], ensure_ascii=False, default=str),
                **{k: getattr(provider, "usage", {}).get(k, 0) for k in
                   ("tokens_input", "tokens_output", "tokens_total", "chamadas_llm")},
                "tempo_execucao_ms": round((perf_counter() - start)*1000, 2),
                "data_execucao": datetime.now(timezone.utc).isoformat()})
            code = execution.get("error_http")
            detail = f" | HTTP {code}" if code is not None else ""
            print(f"[{i}/{total}] {execution['status']} | {status}{detail}", flush=True)
            save_results(records, out)
            if execution["status"].startswith("FALHA_"):
                consecutive_failures += 1
                # Credencial, permissão, modelo indisponível ou cota esgotada:
                # parar para evitar repetir falhas que afetam todo o lote.
                if code in (401, 403, 404, 429) or consecutive_failures >= 3:
                    print("Execução interrompida: falha global da API ou três falhas consecutivas. Auditoria salva.", flush=True)
                    break
                print("Falha registrada; seguindo para o próximo pedido.", flush=True)
            else:
                consecutive_failures = 0
    if not records:
        print("Nenhuma solicitação encontrada.")
        return records
    save_results(records, out)
    if labels is not None:
        evaluate(records, labels, out)
    else:
        export_predictions(records, out)
    print(pd.DataFrame(records).groupby(["acao_final", "guardrail_status"]).size().to_string())
    return records

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--pedido")
    parser.add_argument("--resume", action="store_true", help="Retoma avaliação, reutilizando decisões válidas da mesma configuração")
    parser.add_argument("--treino", action="store_true", help="Avalia exclusivamente pedidos rotulados")
    parser.add_argument("--labels", type=Path, help="CSV do gabarito, se necessário")
    parser.add_argument("--gemini", action="store_true", help="Habilita chamadas externas ao Gemini")
    parser.add_argument("--authorized-data", action="store_true", help="Confirma autorização para transmitir os dados ao provedor")
    parser.add_argument("--policy", type=Path, default=ROOT / "data/raw/base_candidato/politica_atendimento.md")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit deve ser positivo")
    if args.treino and (not args.gemini or args.pedido):
        parser.error("--treino exige --gemini e não aceita --pedido.")
    if args.resume and not args.treino:
        parser.error("--resume exige --treino.")
    labels = load_labels(args.labels) if args.treino else None
    if args.gemini:
        if not args.authorized_data:
            parser.error("Confirme primeiro a autorização de uso dos dados com o provedor.")
        if not args.policy.is_file():
            parser.error("Arquivo de política oficial não encontrado; informe --policy.")
        policy = args.policy.read_text(encoding="utf-8-sig")
        if not policy.strip():
            parser.error("Política vazia.")
        pipeline(args.limit, args.pedido, gemini_provider(), policy, labels, args.resume)
    else:
        print("Modo diagnóstico: nenhuma chamada externa.")
        pipeline(args.limit, args.pedido)

if __name__ == "__main__":
    main()
