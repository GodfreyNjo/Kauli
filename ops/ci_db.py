"""Two small database jobs for the automatic deploy (ops/ci_deploy.sh), run inside the live container:

    docker exec -i kauli python - busy < ops/ci_db.py          prints how many orders are queued or processing
    docker exec -i kauli python - backup NAME < ops/ci_db.py   copies the live database to webapp/data/NAME and checks the copy

The backup uses SQLite's own backup call, never a file copy, because a copy of a database being written can be torn.
"""
import sqlite3
import sys

DB = "/app/webapp/data/kauli_demo.db"


def busy() -> int:
    conn = sqlite3.connect(DB)
    try:
        return conn.execute("SELECT COUNT(*) FROM orders WHERE status IN ('queued', 'processing')").fetchone()[0]
    finally:
        conn.close()


def backup(name: str) -> str:
    if "/" in name or not name.endswith(".db"):
        raise SystemExit("the backup name must be a plain file name ending in .db")
    src, dst = sqlite3.connect(DB), sqlite3.connect(f"/app/webapp/data/{name}")
    try:
        src.backup(dst)
        return dst.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        src.close()
        dst.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["busy"]:
        print(busy())
    elif sys.argv[1:2] == ["backup"] and len(sys.argv) == 3:
        result = backup(sys.argv[2])
        print(result)
        sys.exit(0 if result == "ok" else 1)
    else:
        raise SystemExit("use: busy | backup NAME")
