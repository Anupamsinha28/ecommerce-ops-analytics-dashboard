"""Execute SQL files against the configured PostgreSQL database and print result tables."""

from __future__ import annotations

import sys
from pathlib import Path
import pandas as pd
import psycopg

from src.etl.load_postgres import _get_pg_config


def run_sql_file(sql_path: Path) -> None:
    """Execute a SQL script and print any returned result sets."""
    if not sql_path.is_file():
        raise FileNotFoundError(f"SQL file not found: {sql_path}")

    cfg = _get_pg_config()
    conn_str = (
        f"host={cfg['host']} port={cfg['port']} dbname={cfg['dbname']} "
        f"user={cfg['user']} password={cfg['password']}"
    )
    sql_text = sql_path.read_text(encoding="utf-8")

    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_text)
            result_idx = 0
            while True:
                if cur.description is not None:
                    result_idx += 1
                    cols = [desc.name for desc in cur.description]
                    rows = cur.fetchall()
                    df = pd.DataFrame(rows, columns=cols)
                    print(f"\n--- Result Set {result_idx} ({len(df)} rows) ---")
                    print(df.head(20).to_string(index=False))
                if not cur.nextset():
                    break
        conn.commit()
    print(f"\nExecuted {sql_path} successfully.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m src.etl.run_sql <path_to_sql_file>")
    run_sql_file(Path(sys.argv[1]))
