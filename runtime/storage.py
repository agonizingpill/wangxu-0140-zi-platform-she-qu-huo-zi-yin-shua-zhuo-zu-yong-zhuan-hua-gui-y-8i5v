"""Open the small SQLite store and apply local migrations atomically."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3

from runtime.errors import BusinessError

BASE = Path(__file__).resolve().parents[1]
DOMAIN = BASE / "domain"
# 迁移文件随代码版本固定，进程内按 (schema 目录, 文件名集合) 缓存一次目录扫描，
# 避免每个连接都重复 glob 与读盘；具体哪些已应用仍以数据库元数据为准。
_MIGRATION_SCAN = None


def location():
    return Path(os.environ.get("SERVICE_DATABASE", "./data/service.sqlite3"))


def statements(path):
    buffer = []
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        buffer.append(line)
        value = "".join(buffer)
        if sqlite3.complete_statement(value):
            yield value.strip()
            buffer.clear()
    if any(line.strip() and not line.lstrip().startswith("--") for line in buffer):
        raise RuntimeError(f"Incomplete SQL in {path.name}")


def _migration_files():
    global _MIGRATION_SCAN
    if _MIGRATION_SCAN is None:
        _MIGRATION_SCAN = tuple(sorted((DOMAIN / "migrations").glob("*.sql")))
    return _MIGRATION_SCAN


def initialize(conn):
    schema = DOMAIN / "schema.sql"
    migrations = _migration_files()
    known = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='service_metadata'"
    ).fetchone()
    if known and not migrations and conn.execute(
        "SELECT 1 FROM service_metadata WHERE name='schema:domain'"
    ).fetchone():
        return
    # 已初始化的库：只需核对当前代码携带的迁移是否都登记过，全部在案即免开写锁。
    if known and migrations:
        applied = {
            row["name"] for row in conn.execute(
                "SELECT name FROM service_metadata WHERE name LIKE 'schema:%'"
            )
        }
        keys = ["schema:domain", *(f"schema:{path.name}" for path in migrations)]
        if all(key in applied for key in keys):
            return
    conn.execute("BEGIN IMMEDIATE")
    try:
        for sql in statements(BASE / "runtime" / "schema.sql"):
            conn.execute(sql)
        for key, path in [("schema:domain", schema), *((f"schema:{p.name}", p) for p in migrations)]:
            if not path.is_file() or conn.execute(
                "SELECT 1 FROM service_metadata WHERE name=?", (key,),
            ).fetchone():
                continue
            for sql in statements(path):
                conn.execute(sql)
            conn.execute("INSERT INTO service_metadata VALUES (?, 'applied')", (key,))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def connect(path=None):
    path = Path(path) if path is not None else location()
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=8)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=8000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        initialize(conn)
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def transaction(path=None, *, write=True):
    conn = connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        # 只读事务没有任何改动，回滚释放共享锁即可，避免一次无意义的 WAL 提交。
        if write:
            conn.commit()
        else:
            conn.rollback()
    except sqlite3.IntegrityError as error:
        conn.rollback()
        raise BusinessError("This record conflicts with persistent constraints", code="constraint") from error
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
