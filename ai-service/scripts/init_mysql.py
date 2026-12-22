"""Safely initialize MySQL `jobsanthai` database, schema, seed data, and config files."""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA_PATH = ROOT / "backend" / "database" / "schema.sql"
SEED_PATH = ROOT / "backend" / "database" / "seed.sql"
AI_ENV_PATH = ROOT / "ai-service" / ".env"
JAVA_PROPS_PATH = ROOT / "backend" / "src" / "main" / "resources" / "application.properties"


def _upsert_kv_file(path: Path, updates: dict[str, str]) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        replaced = False
        for k, v in updates.items():
            if line.startswith(f"{k}="):
                out.append(f"{k}={v}")
                seen.add(k)
                replaced = True
                break
        if not replaced:
            out.append(line)
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={v}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def main() -> int:
    user = os.environ.get("SETUP_MYSQL_USER", "root").strip() or "root"
    password = os.environ.get("SETUP_MYSQL_PASS", "")
    host = os.environ.get("SETUP_MYSQL_HOST", "localhost")
    port = int(os.environ.get("SETUP_MYSQL_PORT", "3306"))

    try:
        conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            charset="utf8mb4",
            autocommit=True,
        )
    except Exception as exc:
        print(f"[ERROR] MySQL authentication failed: {exc}", file=sys.stderr)
        return 1

    try:
        with conn.cursor() as cur:
            cur.execute(
                "CREATE DATABASE IF NOT EXISTS jobsanthai "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
            )
            cur.execute("USE jobsanthai;")

            schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
            for stmt in schema_sql.split(";"):
                s = stmt.strip()
                if s and not s.upper().startswith("CREATE DATABASE") and not s.upper().startswith("USE "):
                    cur.execute(s)

            cur.execute("SELECT COUNT(*) FROM jobs;")
            job_count = cur.fetchone()[0]
            if job_count == 0:
                seed_sql = SEED_PATH.read_text(encoding="utf-8")
                for stmt in seed_sql.split(";"):
                    s = stmt.strip()
                    if s and not s.upper().startswith("USE "):
                        cur.execute(s)
                cur.execute("SELECT COUNT(*) FROM jobs;")
                job_count = cur.fetchone()[0]
                print(f"[OK] Seeded jobs table: {job_count} job(s)")
            else:
                print(f"[OK] Preserved existing jobs table: {job_count} job(s)")

            cur.execute("SHOW TABLES;")
            tables = [row[0] for row in cur.fetchall()]
            print(f"[OK] MySQL tables ready: {', '.join(tables)}")
    finally:
        conn.close()

    # Generate shared 48-char JWT secret
    jwt_secret = secrets.token_urlsafe(36)

    _upsert_kv_file(
        AI_ENV_PATH,
        {
            "MYSQL_HOST": host,
            "MYSQL_PORT": str(port),
            "MYSQL_DB": "jobsanthai",
            "MYSQL_USER": user,
            "MYSQL_PASSWORD": password,
            "JWT_SECRET": jwt_secret,
            "OLLAMA_TIMEOUT_SEC": "120",
        },
    )
    print("[OK] Updated ai-service/.env (credentials & shared JWT_SECRET saved)")

    _upsert_kv_file(
        JAVA_PROPS_PATH,
        {
            "spring.datasource.url": f"jdbc:mysql://{host}:{port}/jobsanthai?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=UTC",
            "spring.datasource.username": user,
            "spring.datasource.password": password,
            "app.jwt.secret": jwt_secret,
        },
    )
    print("[OK] Updated backend/src/main/resources/application.properties")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
