import argparse
from pathlib import Path
import duckdb
from setup_duckdb import DATA, DB, setup, literal

MODELS = Path(__file__).resolve().parent

def run(con, layer, name):
    model = MODELS / layer / f"{name}.sql"
    if not model.is_file():
        raise FileNotFoundError(model)
    sql = model.read_text(encoding="utf-8").strip().rstrip(";")
    target = DATA / layer / f"{name}.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp.parquet")
    try:
        con.execute(f"COPY ({sql}) TO {literal(temporary)} (FORMAT PARQUET, COMPRESSION ZSTD)")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    con.execute(f"CREATE OR REPLACE VIEW {layer}.{name} AS SELECT * FROM read_parquet({literal(target)})")
    print(f"{layer}.{name}: {con.execute(f'SELECT count(*) FROM {layer}.{name}').fetchone()[0]} registros")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("layer", choices=("silver", "gold"))
    parser.add_argument("model", nargs="?")
    args = parser.parse_args()
    available = sorted(p.stem for p in (MODELS / args.layer).glob("*.sql"))
    if args.model and args.model not in available:
        parser.error("Modelo invalido. Disponiveis: " + ", ".join(available))
    models = [args.model] if args.model else available
    if not models:
        parser.error("Nenhum modelo encontrado")
    with duckdb.connect(str(DB)) as con:
        setup(con)
        for name in models:
            run(con, args.layer, name)
