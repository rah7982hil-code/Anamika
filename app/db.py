from __future__ import annotations

import json
import math
import re
import sqlite3
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings

SQLITE_VEC_AVAILABLE = False
try:
    import sqlite_vec  # type: ignore

    SQLITE_VEC_AVAILABLE = True
except Exception:
    SQLITE_VEC_AVAILABLE = False


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def display_time() -> str:
    return datetime.now().strftime("%I:%M %p").lstrip("0")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _tokenize(text: str) -> list[str]:
    # Supports both Devanagari and Latin tokens cleanly
    return [t for t in re.split(r"[^\w\u0900-\u097F]+", text.lower()) if len(t) >= 2]


def _bow_vector(text: str) -> dict[str, float]:
    counts = Counter(_tokenize(text))
    if not counts:
        return {}
    norm = math.sqrt(sum(v * v for v in counts.values()))
    return {k: round(v / norm, 4) for k, v in counts.items()}


def _cosine(v1: dict[str, float], v2: dict[str, float]) -> float:
    if not v1 or not v2:
        return 0.0
    common = set(v1.keys()) & set(v2.keys())
    return sum(v1[k] * v2[k] for k in common)


class Database:
    def __init__(self, db_path: Path | None = None) -> None:
        cfg = get_settings()
        self.db_path = db_path or cfg["db_path"]
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.vec_enabled = False
        self.init_db()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        if SQLITE_VEC_AVAILABLE:
            try:
                conn.enable_load_extension(True)
                sqlite_vec.load(conn)
                conn.enable_load_extension(False)
                self.vec_enabled = True
            except Exception:
                self.vec_enabled = False
        return conn

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    cloud_allowed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    due_time TEXT NOT NULL,
                    item_type TEXT NOT NULL DEFAULT 'रिमाइंडर',
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    sender TEXT NOT NULL,
                    content TEXT NOT NULL,
                    route TEXT NOT NULL DEFAULT 'local',
                    engine TEXT NOT NULL DEFAULT 'on-device',
                    masked_fields_json TEXT NOT NULL DEFAULT '[]',
                    consent_id TEXT,
                    created_at TEXT NOT NULL,
                    display_time TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pending_actions (
                    id TEXT PRIMARY KEY,
                    action_type TEXT NOT NULL,
                    label TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    result_note TEXT,
                    created_at TEXT NOT NULL,
                    resolved_at TEXT
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    route TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    display_time TEXT NOT NULL
                );
                """
            )
            self._seed_defaults(conn)

    def _seed_defaults(self, conn: sqlite3.Connection) -> None:
        cfg = get_settings()
        default_settings = {
            "mode": cfg["default_mode"],
            "pii_scrub": True,
            "require_consent": True,
            "concise_voice": True,
        }
        now = now_iso()
        for k, v in default_settings.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                (k, json.dumps(v), now),
            )

        mem_count = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        if mem_count == 0:
            seeds = [
                ("पसंद", "संक्षिप्त, सरल और स्वाभाविक हिंदी में सीधे जवाब पसंद हैं।", 1),
                ("रूटीन", "सुबह 7 बजे हल्की वॉक और दिन की 3 प्राथमिकताएँ तय करना।", 0),
                ("लक्ष्य", "बड़े कामों को छोटे और व्यावहारिक चरणों में पूरा करना।", 1),
            ]
            for cat, text, allowed in seeds:
                conn.execute(
                    """
                    INSERT INTO memories (id, category, content, embedding_json, cloud_allowed, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (new_id("mem"), cat, text, json.dumps(_bow_vector(text), ensure_ascii=False), allowed, now, now),
                )

        rem_count = conn.execute("SELECT COUNT(*) FROM reminders").fetchone()[0]
        if rem_count == 0:
            conn.execute(
                """
                INSERT INTO reminders (id, title, due_time, item_type, done, created_at, updated_at)
                VALUES (?, ?, ?, ?, 0, ?, ?)
                """,
                (new_id("rem"), "सुबह की वॉक और पानी", "रोज़ 7:00 AM", "दैनिक रूटीन", now, now),
            )

        msg_count = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        if msg_count == 0:
            welcome = (
                "नमस्ते! मैं अनामिका हूँ। आपकी लोकल SQLite मेमोरी, स्मार्ट राउटिंग, PII सुरक्षा और हाँ/ना अनुमति सिस्टम सक्रिय हैं।\n\n"
                "निजी काम (नोट्स, रिमाइंडर, ड्राफ्ट) लोकल रहेंगे और क्लाउड इंजन कनेक्ट होने पर ताज़ा/जटिल सवाल वहीं रूट होंगे। बताइए, आज क्या करना है?"
            )
            conn.execute(
                """
                INSERT INTO messages (id, sender, content, route, engine, masked_fields_json, consent_id, created_at, display_time)
                VALUES (?, 'anamika', ?, 'local', 'sqlite-ready', '[]', NULL, ?, ?)
                """,
                (new_id("msg"), welcome, now, display_time()),
            )

        log_count = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
        if log_count == 0:
            conn.execute(
                "INSERT INTO audit_logs (route, message, created_at, display_time) VALUES (?, ?, ?, ?)",
                ("LOCAL", "अनामिका बैकएंड और लोकल SQLite मेमोरी शुरू हुई।", now, display_time()),
            )

    # ---- Settings ----
    def get_app_settings(self) -> dict[str, Any]:
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        out: dict[str, Any] = {
            "mode": "hybrid",
            "pii_scrub": True,
            "require_consent": True,
            "concise_voice": True,
        }
        for row in rows:
            try:
                out[row["key"]] = json.loads(row["value"])
            except Exception:
                out[row["key"]] = row["value"]
        return out

    def update_app_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        allowed = {"mode", "pii_scrub", "require_consent", "concise_voice"}
        now = now_iso()
        with self.connect() as conn:
            for k, v in updates.items():
                if k not in allowed:
                    continue
                if k == "mode" and v not in {"hybrid", "offline", "cloud"}:
                    continue
                conn.execute(
                    """
                    INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                    """,
                    (k, json.dumps(v), now),
                )
        return self.get_app_settings()

    # ---- Memories ----
    def list_memories(self, category: str | None = None, cloud_only: bool = False) -> list[dict[str, Any]]:
        query = "SELECT id, category, content, cloud_allowed, created_at, updated_at FROM memories WHERE 1=1"
        params: list[Any] = []
        if category and category != "सभी":
            query += " AND category = ?"
            params.append(category)
        if cloud_only:
            query += " AND cloud_allowed = 1"
        query += " ORDER BY created_at DESC"
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            {
                "id": r["id"],
                "category": r["category"],
                "text": r["content"],
                "cloudAllowed": bool(r["cloud_allowed"]),
                "createdAt": r["created_at"],
                "updatedAt": r["updated_at"],
            }
            for r in rows
        ]

    def search_memories(self, query_text: str, cloud_only: bool = False, limit: int = 5) -> list[dict[str, Any]]:
        sql = "SELECT id, category, content, embedding_json, cloud_allowed FROM memories"
        if cloud_only:
            sql += " WHERE cloud_allowed = 1"
        with self.connect() as conn:
            rows = conn.execute(sql).fetchall()
        qvec = _bow_vector(query_text)
        scored = []
        for r in rows:
            try:
                mvec = json.loads(r["embedding_json"])
            except Exception:
                mvec = _bow_vector(r["content"])
            score = _cosine(qvec, mvec)
            scored.append(
                (
                    score,
                    {
                        "id": r["id"],
                        "category": r["category"],
                        "text": r["content"],
                        "cloudAllowed": bool(r["cloud_allowed"]),
                        "score": round(score, 3),
                    },
                )
            )
        scored.sort(key=lambda x: x[0], reverse=True)
        relevant = [item for score, item in scored if score > 0][:limit]
        if relevant:
            return relevant
        return [item for _, item in scored[:limit]]

    def create_memory(self, category: str, text: str, cloud_allowed: bool) -> dict[str, Any]:
        mid = new_id("mem")
        now = now_iso()
        vec = json.dumps(_bow_vector(text), ensure_ascii=False)
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO memories (id, category, content, embedding_json, cloud_allowed, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (mid, category, text, vec, int(cloud_allowed), now, now),
            )
        return {
            "id": mid,
            "category": category,
            "text": text,
            "cloudAllowed": cloud_allowed,
            "createdAt": now,
            "updatedAt": now,
        }

    def update_memory(self, mem_id: str, cloud_allowed: bool | None = None, text: str | None = None) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM memories WHERE id = ?", (mem_id,)).fetchone()
            if not row:
                return None
            new_text = text if text is not None else row["content"]
            new_allowed = int(cloud_allowed) if cloud_allowed is not None else row["cloud_allowed"]
            vec = json.dumps(_bow_vector(new_text), ensure_ascii=False)
            now = now_iso()
            conn.execute(
                "UPDATE memories SET content = ?, embedding_json = ?, cloud_allowed = ?, updated_at = ? WHERE id = ?",
                (new_text, vec, new_allowed, now, mem_id),
            )
            return {
                "id": mem_id,
                "category": row["category"],
                "text": new_text,
                "cloudAllowed": bool(new_allowed),
                "createdAt": row["created_at"],
                "updatedAt": now,
            }

    def delete_memory(self, mem_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (mem_id,))
            return cur.rowcount > 0

    # ---- Reminders ----
    def list_reminders(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, title, due_time, item_type, done, created_at, updated_at FROM reminders ORDER BY done ASC, created_at DESC"
            ).fetchall()
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "time": r["due_time"],
                "type": r["item_type"],
                "done": bool(r["done"]),
                "createdAt": r["created_at"],
                "updatedAt": r["updated_at"],
            }
            for r in rows
        ]

    def create_reminder(self, title: str, due_time: str, item_type: str = "रिमाइंडर") -> dict[str, Any]:
        rid = new_id("rem")
        now = now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO reminders (id, title, due_time, item_type, done, created_at, updated_at)
                VALUES (?, ?, ?, ?, 0, ?, ?)
                """,
                (rid, title, due_time, item_type, now, now),
            )
        return {
            "id": rid,
            "title": title,
            "time": due_time,
            "type": item_type,
            "done": False,
            "createdAt": now,
            "updatedAt": now,
        }

    def update_reminder(self, rem_id: str, done: bool | None = None, title: str | None = None, due_time: str | None = None) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM reminders WHERE id = ?", (rem_id,)).fetchone()
            if not row:
                return None
            new_done = int(done) if done is not None else row["done"]
            new_title = title if title is not None else row["title"]
            new_time = due_time if due_time is not None else row["due_time"]
            now = now_iso()
            conn.execute(
                "UPDATE reminders SET title = ?, due_time = ?, done = ?, updated_at = ? WHERE id = ?",
                (new_title, new_time, new_done, now, rem_id),
            )
            return {
                "id": rem_id,
                "title": new_title,
                "time": new_time,
                "type": row["item_type"],
                "done": bool(new_done),
                "createdAt": row["created_at"],
                "updatedAt": now,
            }

    def delete_reminder(self, rem_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM reminders WHERE id = ?", (rem_id,))
            return cur.rowcount > 0

    # ---- Pending Actions (Consent Queue) ----
    def create_pending_action(self, action_type: str, label: str, summary: str) -> dict[str, Any]:
        aid = new_id("act")
        now = now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO pending_actions (id, action_type, label, summary, status, created_at)
                VALUES (?, ?, ?, ?, 'pending', ?)
                """,
                (aid, action_type, label, summary, now),
            )
        return {
            "id": aid,
            "actionType": action_type,
            "label": label,
            "summary": summary,
            "status": "pending",
            "resultNote": None,
        }

    def get_pending_action(self, action_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            r = conn.execute("SELECT * FROM pending_actions WHERE id = ?", (action_id,)).fetchone()
        if not r:
            return None
        return {
            "id": r["id"],
            "actionType": r["action_type"],
            "label": r["label"],
            "summary": r["summary"],
            "status": r["status"],
            "resultNote": r["result_note"],
        }

    def resolve_pending_action(self, action_id: str, approved: bool, result_note: str) -> dict[str, Any] | None:
        status = "approved" if approved else "denied"
        now = now_iso()
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM pending_actions WHERE id = ?", (action_id,)).fetchone()
            if not row:
                return None
            if row["status"] != "pending":
                return self.get_pending_action(action_id)
            conn.execute(
                "UPDATE pending_actions SET status = ?, result_note = ?, resolved_at = ? WHERE id = ?",
                (status, result_note, now, action_id),
            )
        return self.get_pending_action(action_id)

    # ---- Messages ----
    def list_messages(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT m.*, p.id as p_id, p.action_type, p.label, p.summary, p.status, p.result_note
                FROM messages m
                LEFT JOIN pending_actions p ON m.consent_id = p.id
                ORDER BY m.created_at ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            consent = None
            if r["p_id"]:
                consent = {
                    "id": r["p_id"],
                    "actionType": r["action_type"],
                    "label": r["label"],
                    "summary": r["summary"],
                    "status": r["status"],
                    "resultNote": r["result_note"],
                }
            try:
                masked = json.loads(r["masked_fields_json"])
            except Exception:
                masked = []
            out.append(
                {
                    "id": r["id"],
                    "sender": r["sender"],
                    "text": r["content"],
                    "route": r["route"],
                    "engine": r["engine"],
                    "maskedFields": masked,
                    "consent": consent,
                    "time": r["display_time"],
                    "createdAt": r["created_at"],
                }
            )
        return out

    def add_message(
        self,
        sender: str,
        content: str,
        route: str = "local",
        engine: str = "on-device",
        masked_fields: list[str] | None = None,
        consent_id: str | None = None,
    ) -> dict[str, Any]:
        mid = new_id("msg")
        now = now_iso()
        dtime = display_time()
        masked_list = masked_fields or []
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (id, sender, content, route, engine, masked_fields_json, consent_id, created_at, display_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mid, sender, content, route, engine, json.dumps(masked_list, ensure_ascii=False), consent_id, now, dtime),
            )
        consent = self.get_pending_action(consent_id) if consent_id else None
        return {
            "id": mid,
            "sender": sender,
            "text": content,
            "route": route,
            "engine": engine,
            "maskedFields": masked_list,
            "consent": consent,
            "time": dtime,
            "createdAt": now,
        }

    def clear_messages(self) -> None:
        now = now_iso()
        welcome = "नई चैट शुरू हो गई है। आपकी लोकल मेमोरी और रिमाइंडर सुरक्षित हैं। बताइए, क्या मदद करूँ?"
        with self.connect() as conn:
            conn.execute("DELETE FROM messages")
            conn.execute(
                """
                INSERT INTO messages (id, sender, content, route, engine, masked_fields_json, consent_id, created_at, display_time)
                VALUES (?, 'anamika', ?, 'local', 'sqlite-ready', '[]', NULL, ?, ?)
                """,
                (new_id("msg"), welcome, now, display_time()),
            )

    # ---- Audit Logs ----
    def add_log(self, route: str, message: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO audit_logs (route, message, created_at, display_time) VALUES (?, ?, ?, ?)",
                (route, message, now_iso(), display_time()),
            )
            conn.execute(
                "DELETE FROM audit_logs WHERE id NOT IN (SELECT id FROM audit_logs ORDER BY id DESC LIMIT 100)"
            )

    def list_logs(self, limit: int = 40) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, route, message, display_time, created_at FROM audit_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "route": r["route"],
                "text": r["message"],
                "time": r["display_time"],
                "createdAt": r["created_at"],
            }
            for r in rows
        ]

    def clear_logs(self) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM audit_logs")
        self.add_log("LOCAL", "लॉग साफ़ किया गया।")
