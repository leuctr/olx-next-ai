"""Orquestrador local Raw -> Bronze -> Silver -> Gold (sem Airflow)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INGESTIONS = ("xml", "txt", "excel", "csv", "slack", "email", "cadastros")

def task(path, *args):
    print(f"\n>>> {path} {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, str(ROOT / path), *args], cwd=ROOT, check=True)

def main():
    for source in INGESTIONS:
        task(f"src/ingestion/ingest_{source}.py")
    task("src/transformation/run_models.py", "silver")
    task("src/transformation/run_models.py", "gold")

if __name__ == "__main__":
    main()
