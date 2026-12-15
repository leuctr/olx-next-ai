"""Execução paralela, auditoria persistente e exportação estrita de predições."""
import argparse
import json
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
from datetime import datetime, timezone
from time import perf_counter
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dags.payment_agent_pipeline import load_labels, evaluate, save_results
from src.agent.agent import run_agent
from src.agent.guardrails import validate_decision
from src.agent.openai_provider import openai_provider, Budget

VALID = {"CONCLUIDO","IDENTIDADE_INVALIDA"}
COLS = {"id_pedido":"Id_pedido","acao":"acao","protocolo":"Protocolo",
        "arquivo":"Arquivo","motivo":"Justificativa","resposta_rascunho":"resposta_rascunho"}

def cost(r):
    return (float(r.get("tokens_input") or 0)*0.10+
            float(r.get("tokens_output") or 0)*0.50)/1e6

def process(req, policy, budget):
    start = perf_counter()
    provider = openai_provider(budget=budget)
    with duckdb.connect(str(ROOT/"data/olx.duckdb"), read_only=True) as con:
        result = run_agent(con,req,provider,policy)
    final,status,reason = validate_decision(req,result)
    original = result["decision"] or {}
    return {**final,"acao_llm":original.get("acao"),
            "decisao_llm_json":json.dumps(original,ensure_ascii=False,default=str),
            "acao_final":final["acao"],"guardrail_status":status,"guardrail_motivo":reason,
            "guardrail_interveio":status=="REPROVADO","status_execucao":result["status"],
            "error_http":result.get("error_http"),"llm_executado":bool(provider.usage["chamadas_llm"]),
            "consultas":len(result["searches"]),
            "consultas_json":json.dumps([{"filtros":x.get("filters"),"resultado":x["public"]}
                for x in result["searches"]],ensure_ascii=False,default=str),
            **provider.usage,"modelo_llm":provider.model,
            "tempo_execucao_ms":round((perf_counter()-start)*1000,2),
            "data_execucao":datetime.now(timezone.utc).isoformat()}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=["evaluation","production"],required=True)
    p.add_argument("--workers",type=int,default=8)
    p.add_argument("--budget",type=float,default=8.0)
    p.add_argument("--limit",type=int)
    p.add_argument("--authorized-data",action="store_true")
    args=p.parse_args()
    if not args.authorized_data or not 1<=args.workers<=24 or args.budget<=0 or (args.limit is not None and args.limit<1):
        p.error("Confirme autorização e parâmetros positivos (workers 1–24).")
    labels=load_labels()
    is_eval=args.mode=="evaluation"
    out=ROOT/"outputs"/("evaluation_v3_full" if is_eval else "production_openai")
    out.mkdir(parents=True,exist_ok=True)
    policy=(ROOT/"data/raw/base_candidato/politica_atendimento.md").read_text(encoding="utf-8-sig")
    if not policy.strip():
        raise ValueError("Política vazia")
    with duckdb.connect(str(ROOT/"data/olx.duckdb"),read_only=True) as con:
        requests=con.execute("SELECT * FROM gold.fct_requests ORDER BY id_pedido").fetchdf()
    if len(requests)!=8000 or requests.id_pedido.nunique()!=8000:
        raise ValueError("Gold deve conter 8.000 pedidos únicos")
    if not set(labels.id_pedido)<=set(requests.id_pedido):
        raise ValueError("Gabarito não está integralmente na Gold")
    requests=requests[requests.id_pedido.isin(labels.id_pedido)==is_eval]
    expected=set(requests.id_pedido)
    if len(expected)!=(200 if is_eval else 7800):
        raise ValueError("Quantidade de pedidos inesperada")
    # SQLite centralizado: commit por resultado, inclusive falhas; não compartilhar
    # conexão de escrita com workers. Parquet e CSV são materializados ao encerrar.
    db=sqlite3.connect(out/"checkpoint.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS results(id TEXT PRIMARY KEY, payload TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS spend(id INTEGER PRIMARY KEY CHECK(id=1), usd REAL)")
    db.execute("INSERT OR IGNORE INTO spend VALUES(1,0)")
    if is_eval and (out/"agent_audit.parquet").exists():
        for r in pd.read_parquet(out/"agent_audit.parquet").to_dict("records"):
            if r["id_pedido"] in expected and r["status_execucao"] in VALID:
                r["modelo_llm"]=r.get("modelo_llm") or "gemini-3.1-flash-lite (checkpoint anterior)"
                db.execute("INSERT OR IGNORE INTO results VALUES(?,?)",
                           (r["id_pedido"],json.dumps(r,ensure_ascii=False,default=str)))
    db.commit()
    records={k:json.loads(v) for k,v in db.execute("SELECT id,payload FROM results") if k in expected}
    done={k for k,v in records.items() if v["status_execucao"] in VALID}
    pending=requests[~requests.id_pedido.isin(done)].to_dict("records")
    if args.limit is not None:
        pending=pending[:args.limit]
    # Orçamento acumulado da avaliação e produção, sem recontar tokens Gemini.
    spent=db.execute("SELECT usd FROM spend WHERE id=1").fetchone()[0]
    initial_local=spent
    other=ROOT/"outputs"/("production_openai" if is_eval else "evaluation_v3_full")/"checkpoint.sqlite"
    if other.exists():
        with sqlite3.connect(other) as previous:
            row=previous.execute("SELECT usd FROM spend WHERE id=1").fetchone()
            spent+=float(row[0]) if row else 0
    budget=Budget(args.budget,spent)
    print(f"Retomando: {len(done)} concluídos, {len(pending)} a executar. Custo OpenAI acumulado estimado: US$ {spent:.4f}",flush=True)
    stop=False
    failures=0
    active={}
    iterator=iter(pending)
    pool=ThreadPoolExecutor(max_workers=args.workers)
    def submit():
        req=next(iterator,None)
        if req is not None:
            active[pool.submit(process,req,policy,budget)]=req["id_pedido"]
    try:
        for _ in range(args.workers): submit()
        while active:
            finished,_=wait(active,return_when=FIRST_COMPLETED)
            for future in finished:
                ident=active.pop(future)
                try:
                    r=future.result()
                except Exception as exc:
                    print(f"Falha de worker {type(exc).__name__}; interrompendo novos pedidos.",flush=True)
                    stop=True
                    continue
                records[ident]=r
                db.execute("INSERT OR REPLACE INTO results VALUES(?,?)",
                           (ident,json.dumps(r,ensure_ascii=False,default=str)))
                if r["status_execucao"] in VALID:
                    done.add(ident)
                    failures=0
                else:
                    failures+=1
                if r.get("error_http") in (400,401,402,403,404,429) or failures>=5:
                    stop=True
                print(f"[{len(done)}/{len(expected)}] {r['status_execucao']} | {r['guardrail_status']} | US$ {budget.spent:.4f}",flush=True)
            # Persistir saldo acumulado desta execução, sem custo da outra pasta.
            db.execute("UPDATE spend SET usd=? WHERE id=1",(initial_local+budget.spent-spent,))
            db.commit()
            if not stop:
                for _ in range(args.workers-len(active)): submit()
    except KeyboardInterrupt:
        print("Interrompido; finalizando chamadas em andamento.",flush=True)
    finally:
        pool.shutdown(wait=True,cancel_futures=True)
        for future,ident in active.items():
            if future.cancelled(): continue
            try: r=future.result()
            except Exception: continue
            records[ident]=r
            db.execute("INSERT OR REPLACE INTO results VALUES(?,?)",(ident,json.dumps(r,ensure_ascii=False,default=str)))
        db.execute("UPDATE spend SET usd=? WHERE id=1",(initial_local+budget.spent-spent,))
        db.commit()
        db.close()
        rows=list(records.values())
        if rows:
            save_results(rows,out)
            if is_eval:
                evaluate(rows,labels,out)
            else:
                valid=pd.DataFrame([r for r in rows if r["status_execucao"] in VALID])
                if not valid.empty:
                    final=valid[list(COLS)].rename(columns=COLS).sort_values("Id_pedido")
                    complete=set(final.Id_pedido)==expected and len(final)==7800
                    target=out/("predicoes.csv" if complete else "predicoes_parcial.csv")
                    final.to_csv(target,index=False,encoding="utf-8")
                    print(f"Exportado: {target} ({len(final)} pedidos válidos)",flush=True)
        print(f"Custo OpenAI acumulado estimado: US$ {budget.spent:.4f}",flush=True)

if __name__=="__main__":
    main()
