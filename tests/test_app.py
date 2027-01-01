from __future__ import annotations

import os
from pathlib import Path
from fastapi.testclient import TestClient

# Use an isolated temporary DB for tests
TEST_DB = Path(__file__).parent / "test_anamika.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["ANAMIKA_DB_PATH"] = str(TEST_DB)
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""

from app.main import app  # noqa: E402
from app.privacy import detect_secret, scrub_pii  # noqa: E402

client = TestClient(app)


def test_health_and_frontend() -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["database"]["engine"] == "sqlite"

    idx = client.get("/")
    assert idx.status_code == 200
    assert "अनामिका" in idx.text


def test_pii_scrub_and_secret_detection() -> None:
    masked, fields = scrub_pii("मेरा फ़ोन 9876543210 और ईमेल test@example.com है")
    assert "9876543210" not in masked
    assert "test@example.com" not in masked
    assert "फ़ोन नंबर" in fields
    assert "ईमेल" in fields

    assert detect_secret("मेरा OTP 482910 है") is True
    assert detect_secret("password: MySecretPassword123") is True
    assert detect_secret("आज का मौसम कैसा है?") is False


def test_secret_blocked_in_memory_and_chat() -> None:
    res = client.post("/api/memories", json={"category": "निजी नोट", "text": "मेरा OTP 123456 है", "cloudAllowed": False})
    assert res.status_code == 400

    chat_res = client.post("/api/chat", json={"message": "मेरा OTP 998877 सेव कर लो"})
    assert chat_res.status_code == 200
    reply = chat_res.json()["reply"]
    assert "998877" not in reply["text"]
    assert reply["engine"] == "privacy-guard"


def test_sensitive_action_requires_consent_and_resolves() -> None:
    chat_res = client.post("/api/chat", json={"message": "राहुल को ईमेल भेजो: मीटिंग 4 बजे है"})
    assert chat_res.status_code == 200
    reply = chat_res.json()["reply"]
    assert reply["consent"] is not None
    assert reply["consent"]["status"] == "pending"
    assert reply["consent"]["actionType"] == "Send"

    action_id = reply["consent"]["id"]
    resolved = client.post(f"/api/consent/{action_id}", json={"approved": False})
    assert resolved.status_code == 200
    assert resolved.json()["action"]["status"] == "denied"


def test_memory_and_reminder_crud() -> None:
    m = client.post("/api/memories", json={"category": "पसंद", "text": "मुझे फ़िल्टर कॉफ़ी पसंद है", "cloudAllowed": False})
    assert m.status_code == 200
    mid = m.json()["id"]

    p = client.patch(f"/api/memories/{mid}", json={"cloudAllowed": True})
    assert p.status_code == 200
    assert p.json()["cloudAllowed"] is True

    d = client.delete(f"/api/memories/{mid}")
    assert d.status_code == 200

    rem = client.post("/api/chat", json={"message": "कल सुबह 9 बजे कॉल करने का रिमाइंडर लगा दो"})
    assert rem.status_code == 200
    assert rem.json()["reply"]["engine"] == "sqlite-reminder"

    all_rems = client.get("/api/reminders").json()
    assert any("कॉल" in r["title"] for r in all_rems)


def test_offline_fallback_no_guess() -> None:
    client.patch("/api/settings", json={"mode": "offline"})
    r = client.post("/api/chat", json={"message": "आज की ताज़ा टेक न्यूज़ बताओ"})
    assert r.status_code == 200
    assert r.json()["reply"]["route"] == "offline-fallback"
    client.patch("/api/settings", json={"mode": "hybrid"})


def test_empty_env_vars_fallback(monkeypatch) -> None:
    from app.config import get_settings

    monkeypatch.setenv("ANAMIKA_DB_PATH", "")
    monkeypatch.setenv("DEFAULT_MODE", "")
    monkeypatch.setenv("GEMINI_MODEL", "")
    monkeypatch.setenv("OPENAI_MODEL", "")
    monkeypatch.setenv("PORT", "")
    s = get_settings()
    assert str(s["db_path"]).endswith("data/anamika.db")
    assert s["default_mode"] == "hybrid"
    assert s["gemini_model"] == "gemini-2.5-flash"
    assert s["openai_model"] == "gpt-4o-mini"
    assert s["port"] == 8000


def test_sarvam_support_and_secret_guard(monkeypatch) -> None:
    from app.cloud_engine import get_cloud_status

    assert detect_secret("sk_dummy123_fakevalue000000000000") is True

    monkeypatch.setenv("SARVAM_API_KEY", "")
    tts_res = client.post("/api/tts", json={"text": "नमस्ते"})
    assert tts_res.status_code == 503

    monkeypatch.setenv("SARVAM_API_KEY", "sk_dummy123_fakevalue000000000000")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    status = get_cloud_status()
    assert status["configured"] is True
    assert status["provider"] == "sarvam"
    assert status["ttsProvider"] == "sarvam-bulbul"


def teardown_module() -> None:
    if TEST_DB.exists():
        TEST_DB.unlink()
    for suffix in ("-wal", "-shm"):
        p = Path(str(TEST_DB) + suffix)
        if p.exists():
            p.unlink()
