from __future__ import annotations

import httpx
from app.config import SYSTEM_PROMPT, get_settings


async def check_ollama_health() -> dict:
    cfg = get_settings()
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(f"{cfg['ollama_base_url']}/api/tags")
        if resp.status_code == 200:
            models = [m.get("name", "") for m in resp.json().get("models", [])]
            return {
                "connected": True,
                "url": cfg["ollama_base_url"],
                "model": cfg["ollama_model"],
                "availableModels": models,
            }
    except Exception:
        pass
    return {
        "connected": False,
        "url": cfg["ollama_base_url"],
        "model": cfg["ollama_model"],
        "availableModels": [],
    }


async def generate_local_llm(
    user_text: str,
    memory_context: list[dict],
    concise_voice: bool = True,
) -> tuple[bool, str, str]:
    """Attempt generation via local Ollama instance. Returns (ok, reply_text, engine_name)."""
    cfg = get_settings()
    mem_block = ""
    if memory_context:
        lines = [f"- [{m['category']}] {m['text']}" for m in memory_context]
        mem_block = "\n\nलोकल मेमोरी संदर्भ:\n" + "\n".join(lines)

    style_note = "\n\n(उत्तर छोटा, सरल और सुनने में आसान हिंदी वाक्यों में दें।)" if concise_voice else ""
    payload = {
        "model": cfg["ollama_model"],
        "stream": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT + mem_block + style_note},
            {"role": "user", "content": user_text},
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=cfg["ollama_timeout"]) as client:
            resp = await client.post(f"{cfg['ollama_base_url']}/api/chat", json=payload)
        if resp.status_code == 200:
            data = resp.json()
            text = (data.get("message") or {}).get("content", "").strip()
            if text:
                return True, text, f"ollama:{cfg['ollama_model']}"
    except Exception:
        pass
    return False, "", "on-device-rules"
