from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DB = DATA / "olx.duckdb"
TABLES = ("payments_xml", "payments_txt", "payments_excel", "requests_csv",
          "requests_slack", "requests_email", "centros_custo", "fornecedores", "solicitantes")

def literal(path):
    return "'" + str(path).replace("'", "''") + "'"

def setup(con):
    paths = {name: DATA / "bronze" / f"{name}.parquet" for name in TABLES}
    missing = [str(p) for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError("Bronze incompleta: " + ", ".join(missing))
    con.execute("BEGIN")
    try:
        for schema in ("bronze", "silver", "gold"):
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        for name, path in paths.items():
            con.execute(f"CREATE OR REPLACE VIEW bronze.{name} AS SELECT * FROM read_parquet({literal(path)})")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise

if __name__ == "__main__":
    with duckdb.connect(str(DB)) as con:
        setup(con)
        for name in TABLES:
            print(name, con.execute(f"SELECT count(*) FROM bronze.{name}").fetchone()[0])
