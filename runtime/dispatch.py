"""Dispatch a domain command and persist its typed outcome and audit event."""
from functools import lru_cache
from hashlib import sha256
from importlib import import_module
import json
import sqlite3

from runtime import auth, storage
from runtime.errors import BusinessError


@lru_cache(maxsize=1)
def operations():
    return import_module("domain.commands").OPERATIONS


@lru_cache(maxsize=1)
def no_replay():
    return getattr(import_module("domain.commands"), "NO_REPLAY", frozenset())


# 纯查询命令不产生任何写入，走只读事务，避免抢占写锁和无意义的 WAL 提交。
READ_PREFIXES = ("get-", "browse-", "revisions-")


def is_read_only(command):
    return command.startswith(READ_PREFIXES) or command in {
        "table-operating-window",
        "desk-offer-capacity",
        "mature-offer-views",
        "attribute-desk-rentals",
        "rank-desk-offers",
    }


def canonical(value):
    def convert(item):
        if isinstance(item, sqlite3.Row):
            return dict(item)
        raise TypeError(f"Non-JSON result {type(item).__name__}")
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=convert, allow_nan=False)


def invoke(command, body, role, path=None, request_key=None):
    if not isinstance(body, dict):
        raise BusinessError("Command body must be an object", 400)
    if role not in auth.ROLES:
        raise BusinessError("Unknown service role", 403)
    record = operations().get(command)
    if record is None:
        raise BusinessError("Unknown command", 404)
    handler, roles = record
    if role not in roles:
        raise BusinessError("Role cannot perform this command", 403, code="forbidden")
    checksum = sha256(canonical(body).encode()).hexdigest()
    if request_key is not None and (not request_key.isascii() or not 1 <= len(request_key) <= 96):
        raise BusinessError("Invalid idempotency key", 400)
    # Authorization-sensitive reads must see the currently committed policy.
    if command in no_replay():
        request_key = None
    with storage.transaction(path, write=not is_read_only(command)) as conn:
        if request_key:
            old = conn.execute(
                "SELECT request_digest,result FROM service_replies WHERE operation=? AND role=? AND request_key=?",
                (command, role, request_key),
            ).fetchone()
            if old:
                if old["request_digest"] != checksum:
                    raise BusinessError("Idempotency key was used with a different body")
                return json.loads(old["result"])
        outcome = json.loads(canonical(handler(conn, body, role)))
        conn.execute("INSERT INTO service_events(operation,role) VALUES(?,?)", (command, role))
        if request_key:
            conn.execute(
                "INSERT INTO service_replies VALUES(?,?,?,?,?)",
                (command, role, request_key, checksum, canonical(outcome)),
            )
        return outcome


def list_for(role):
    return sorted(name for name, (_, roles) in operations().items() if role in roles)
