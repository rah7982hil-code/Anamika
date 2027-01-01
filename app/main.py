from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.cloud_engine import get_cloud_status, synthesize_sarvam_tts
from app.config import BASE_DIR, SYSTEM_PROMPT, get_settings
from app.db import SQLITE_VEC_AVAILABLE, Database
from app.local_engine import check_ollama_health
from app.privacy import detect_secret
from app.router import handle_user_message

STATIC_DIR = BASE_DIR / "static"

cfg = get_settings()
app = FastAPI(title="अनामिका — पर्सनल कंपेनियन AI", version="1.0.0")

if cfg["cors_origins"]:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg["cors_origins"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

db = Database(cfg["db_path"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)


class ConsentRequest(BaseModel):
    approved: bool


class MemoryCreate(BaseModel):
    category: str = Field(default="पसंद", max_length=40)
    text: str = Field(..., min_length=1, max_length=1000)
    cloudAllowed: bool = False


class MemoryUpdate(BaseModel):
    cloudAllowed: bool | None = None
    text: str | None = Field(default=None, max_length=1000)


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    time: str = Field(default="आज", max_length=80)
    type: str = Field(default="रिमाइंडर", max_length=40)


class ReminderUpdate(BaseModel):
    done: bool | None = None
    title: str | None = Field(default=None, max_length=200)
    time: str | None = Field(default=None, max_length=80)


class SettingsUpdate(BaseModel):
    mode: str | None = None
    piiScrub: bool | None = None
    requireConsent: bool | None = None
    conciseVoice: bool | None = None


@app.get("/api/health")
async def health() -> dict[str, Any]:
    ollama = await check_ollama_health()
    cloud = get_cloud_status()
    app_settings = db.get_app_settings()
    return {
        "status": "ok",
        "mode": app_settings["mode"],
        "database": {
            "engine": "sqlite",
            "path": str(db.db_path.name),
            "sqliteVecAvailable": SQLITE_VEC_AVAILABLE,
            "vectorSearch": "sqlite-vec" if db.vec_enabled else "cosine-python",
        },
        "localEngine": ollama,
        "cloudEngine": cloud,
    }


@app.get("/api/system-prompt")
def get_system_prompt() -> dict[str, str]:
    return {"prompt": SYSTEM_PROMPT}


@app.get("/api/settings")
def get_app_settings() -> dict[str, Any]:
    s = db.get_app_settings()
    return {
        "mode": s["mode"],
        "piiScrub": bool(s["pii_scrub"]),
        "requireConsent": bool(s["require_consent"]),
        "conciseVoice": bool(s["concise_voice"]),
    }


@app.patch("/api/settings")
def update_app_settings(payload: SettingsUpdate) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if payload.mode is not None:
        if payload.mode not in {"hybrid", "offline", "cloud"}:
            raise HTTPException(status_code=400, detail="Invalid mode")
        updates["mode"] = payload.mode
    if payload.piiScrub is not None:
        updates["pii_scrub"] = payload.piiScrub
    if payload.requireConsent is not None:
        updates["require_consent"] = payload.requireConsent
    if payload.conciseVoice is not None:
        updates["concise_voice"] = payload.conciseVoice

    updated = db.update_app_settings(updates)
    db.add_log("MODE" if "mode" in updates else "PRIVACY", f"सेटिंग अपडेट की गई: {updates}")
    return {
        "mode": updated["mode"],
        "piiScrub": bool(updated["pii_scrub"]),
        "requireConsent": bool(updated["require_consent"]),
        "conciseVoice": bool(updated["concise_voice"]),
    }


@app.get("/api/messages")
def list_messages(limit: int = Query(default=100, ge=1, le=500)) -> list[dict[str, Any]]:
    return db.list_messages(limit=limit)


@app.post("/api/chat")
async def chat(payload: ChatRequest) -> dict[str, Any]:
    reply = await handle_user_message(db, payload.message.strip())
    return {
        "reply": reply,
        "messages": db.list_messages(limit=100),
    }


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2400)


@app.post("/api/tts")
async def tts(payload: TTSRequest) -> dict[str, Any]:
    ok, audio_b64, engine = await synthesize_sarvam_tts(payload.text)
    if not ok:
        raise HTTPException(status_code=503, detail=engine)
    return {"audioBase64": audio_b64, "mimeType": "audio/wav", "engine": engine}


@app.delete("/api/messages")
def clear_messages() -> dict[str, Any]:
    db.clear_messages()
    db.add_log("LOCAL", "चैट इतिहास साफ़ किया गया (यूज़र पुष्टि के बाद)।")
    return {"ok": True, "messages": db.list_messages()}


@app.post("/api/consent/{action_id}")
def resolve_consent(action_id: str, payload: ConsentRequest) -> dict[str, Any]:
    existing = db.get_pending_action(action_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Action not found")
    note = (
        f"अनुमति स्वीकृत ({existing['actionType']}) — बाहरी इंटीग्रेशन हुक तैयार (सुरक्षित ड्राई-रन)।"
        if payload.approved
        else "यूज़र द्वारा रद्द किया गया — कोई कार्य नहीं हुआ।"
    )
    resolved = db.resolve_pending_action(action_id, payload.approved, note)
    db.add_log("APPROVED" if payload.approved else "DENIED", f"{existing['actionType']}: {'हाँ' if payload.approved else 'ना'} ({action_id})")
    return {"action": resolved}


@app.get("/api/memories")
def list_memories(category: str | None = None) -> list[dict[str, Any]]:
    return db.list_memories(category=category)


@app.post("/api/memories")
def create_memory(payload: MemoryCreate) -> dict[str, Any]:
    if detect_secret(payload.text):
        db.add_log("BLOCK", "मेमोरी में संवेदनशील क्रेडेंशियल सेव करने से रोका गया।")
        raise HTTPException(
            status_code=400,
            detail="सुरक्षा नियम: पासवर्ड, OTP या बैंक विवरण लोकल मेमोरी में सेव नहीं किए जाते।",
        )
    mem = db.create_memory(payload.category, payload.text.strip(), payload.cloudAllowed)
    db.add_log("LOCAL", f"मेमोरी जोड़ी गई [{payload.category}] ({'क्लाउड अनुमत' if payload.cloudAllowed else 'केवल लोकल'})")
    return mem


@app.patch("/api/memories/{mem_id}")
def update_memory(mem_id: str, payload: MemoryUpdate) -> dict[str, Any]:
    if payload.text is not None and detect_secret(payload.text):
        raise HTTPException(status_code=400, detail="संवेदनशील क्रेडेंशियल सेव नहीं किए जाते।")
    updated = db.update_memory(mem_id, cloud_allowed=payload.cloudAllowed, text=payload.text)
    if not updated:
        raise HTTPException(status_code=404, detail="Memory not found")
    if payload.cloudAllowed is not None:
        db.add_log("PRIVACY", f"मेमोरी क्लाउड अनुमति {'चालू' if payload.cloudAllowed else 'बंद'} की गई।")
    return updated


@app.delete("/api/memories/{mem_id}")
def delete_memory(mem_id: str) -> dict[str, bool]:
    ok = db.delete_memory(mem_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory not found")
    db.add_log("DELETE", "लोकल मेमोरी आइटम हटाया गया।")
    return {"ok": True}


@app.get("/api/reminders")
def list_reminders() -> list[dict[str, Any]]:
    return db.list_reminders()


@app.post("/api/reminders")
def create_reminder(payload: ReminderCreate) -> dict[str, Any]:
    rem = db.create_reminder(payload.title.strip(), payload.time.strip() or "आज", payload.type)
    db.add_log("LOCAL", f"रिमाइंडर जोड़ा गया: '{payload.title[:40]}'")
    return rem


@app.patch("/api/reminders/{rem_id}")
def update_reminder(rem_id: str, payload: ReminderUpdate) -> dict[str, Any]:
    updated = db.update_reminder(rem_id, done=payload.done, title=payload.title, due_time=payload.time)
    if not updated:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return updated


@app.delete("/api/reminders/{rem_id}")
def delete_reminder(rem_id: str) -> dict[str, bool]:
    ok = db.delete_reminder(rem_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Reminder not found")
    db.add_log("DELETE", "रिमाइंडर हटाया गया।")
    return {"ok": True}


@app.get("/api/logs")
def list_logs(limit: int = Query(default=40, ge=1, le=200)) -> list[dict[str, Any]]:
    return db.list_logs(limit=limit)


@app.delete("/api/logs")
def clear_logs() -> dict[str, bool]:
    db.clear_logs()
    return {"ok": True}


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=500, detail="Frontend static/index.html missing")
    return FileResponse(str(index_path))
