"""SQLite persistence shared by the terminal app, the client API and the admin API."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional

import config

_UNSET = object()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS enquiries(
            session_ref TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            customer_name TEXT, customer_phone TEXT, status TEXT NOT NULL, stage TEXT NOT NULL,
            assigned_agent_id TEXT, data TEXT NOT NULL, admin TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS assignment_history(
            id INTEGER PRIMARY KEY AUTOINCREMENT, session_ref TEXT NOT NULL, at TEXT NOT NULL,
            kind TEXT NOT NULL, agent_id TEXT NOT NULL, previous_agent_id TEXT,
            by_user TEXT NOT NULL, reason TEXT);
        CREATE TABLE IF NOT EXISTS admin_users(
            username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS admin_sessions(
            token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL);
        """)


def _enquiry(r: sqlite3.Row) -> Dict[str, Any]:
    return {"session_ref": r["session_ref"], "created_at": r["created_at"], "updated_at": r["updated_at"],
            "customer_name": r["customer_name"], "customer_phone": r["customer_phone"],
            "status": r["status"], "stage": r["stage"], "assigned_agent_id": r["assigned_agent_id"],
            "data": json.loads(r["data"]), "admin": json.loads(r["admin"])}


def upsert_enquiry(ref: str, name: str, phone: str, status: str, stage: str,
                   agent_id: Optional[str], data: Dict[str, Any], created_at: str) -> None:
    payload = json.dumps(data, default=str)
    with connect() as c:
        row = c.execute("SELECT admin, status, assigned_agent_id FROM enquiries WHERE session_ref=?", (ref,)).fetchone()
        if row is None:
            c.execute("INSERT INTO enquiries(session_ref, created_at, updated_at, customer_name, customer_phone, "
                      "status, stage, assigned_agent_id, data) VALUES(?,?,?,?,?,?,?,?,?)",
                      (ref, created_at, _now(), name, phone, status, stage, agent_id, payload))
        else:
            if json.loads(row["admin"]).get("manual"):      # admin touched it: keep admin-controlled columns
                status, agent_id = row["status"], row["assigned_agent_id"]
            c.execute("UPDATE enquiries SET updated_at=?, customer_name=?, customer_phone=?, status=?, stage=?, "
                      "assigned_agent_id=?, data=? WHERE session_ref=?",
                      (_now(), name, phone, status, stage, agent_id, payload, ref))


def get_enquiry(ref: str) -> Optional[Dict[str, Any]]:
    with connect() as c:
        r = c.execute("SELECT * FROM enquiries WHERE session_ref=?", (ref,)).fetchone()
    return _enquiry(r) if r else None


def list_enquiries() -> List[Dict[str, Any]]:
    with connect() as c:
        rows = c.execute("SELECT * FROM enquiries ORDER BY created_at DESC").fetchall()
    return [_enquiry(r) for r in rows]


def admin_update(ref: str, status: Optional[str] = None, agent_id: Any = _UNSET,
                 patch: Optional[Dict[str, Any]] = None) -> bool:
    with connect() as c:
        row = c.execute("SELECT admin FROM enquiries WHERE session_ref=?", (ref,)).fetchone()
        if row is None:
            return False
        admin = json.loads(row["admin"])
        admin["manual"] = True
        admin.update(patch or {})
        sets, vals = ["updated_at=?", "admin=?"], [_now(), json.dumps(admin)]
        if status is not None:
            sets.append("status=?")
            vals.append(status)
        if agent_id is not _UNSET:
            sets.append("assigned_agent_id=?")
            vals.append(agent_id)
        vals.append(ref)
        c.execute(f"UPDATE enquiries SET {', '.join(sets)} WHERE session_ref=?", vals)   # column names are fixed above
    return True


def add_history(ref: str, kind: str, agent_id: str, previous: Optional[str], by_user: str, reason: str) -> None:
    with connect() as c:
        c.execute("INSERT INTO assignment_history(session_ref, at, kind, agent_id, previous_agent_id, by_user, reason) "
                  "VALUES(?,?,?,?,?,?,?)", (ref, _now(), kind, agent_id, previous, by_user, reason))


def history(ref: Optional[str] = None, agent_id: Optional[str] = None, limit: int = 200) -> List[Dict[str, Any]]:
    q, args = "SELECT * FROM assignment_history", []
    conds = []
    if ref:
        conds.append("session_ref=?")
        args.append(ref)
    if agent_id:
        conds.append("(agent_id=? OR previous_agent_id=?)")
        args += [agent_id, agent_id]
    if conds:
        q += " WHERE " + " AND ".join(conds)
    q += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with connect() as c:
        return [dict(r) for r in c.execute(q, args).fetchall()]


def clear_enquiries() -> None:
    with connect() as c:
        c.execute("DELETE FROM enquiries")
        c.execute("DELETE FROM assignment_history")