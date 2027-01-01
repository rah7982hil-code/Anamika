from __future__ import annotations

import httpx
from app.config import SYSTEM_PROMPT, get_settings


def get_cloud_status() -> dict:
    cfg = get_settings()
    has_gemini = bool(cfg["gemini_api_key"])
    has_openai = bool(cfg["openai_api_key"])
    has_tavily = bool(cfg["tavily_api_key"])

    if has_gemini:
        return {
            "configured": True,
            "provider": "gemini",
            "model": cfg["gemini_model"],
            "webSearch": cfg["gemini_enable_search"],
        }
    if has_openai:
        return {
            "configured": True,
            "provider": "openai-compatible",
            "model": cfg["openai_model"],
            "webSearch": has_tavily,
        }
    return {
        "configured": False,
        "provider": None,
        "model": None,
        "webSearch": False,
    }


async def _tavily_search(query: str, api_key: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={"api_key": api_key, "query": query, "max_results": 4, "include_answer": True},
            )
        if resp.status_code != 200:
            return ""
        data = resp.json()
        parts = []
        if data.get("answer"):
            parts.append(f"सारांश: {data['answer']}")
        for item in data.get("results", [])[:3]:
            parts.append(f"- {item.get('title', '')}: {item.get('content', '')[:220]} ({item.get('url', '')})")
        return "\n".join(parts)
    except Exception:
        return ""


async def _call_gemini(
    prompt_text: str,
    memory_context: list[dict],
    concise_voice: bool,
    wants_live_search: bool,
) -> tuple[bool, str, str]:
    cfg = get_settings()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['gemini_model']}:generateContent"
    mem_block = ""
    if memory_context:
        lines = [f"- [{m['category']}] {m['text']}" for m in memory_context]
        mem_block = "\n\nकेवल यूज़र द्वारा अनुमत संदर्भ:\n" + "\n".join(lines)
    style_note = "\n\n(उत्तर स्पष्ट, संक्षिप्त और स्वाभाविक देवनागरी हिंदी में दें।)" if concise_voice else ""

    body: dict = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT + mem_block + style_note}]},
        "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
    }
    if wants_live_search and cfg["gemini_enable_search"]:
        body["tools"] = [{"google_search": {}}]

    async with httpx.AsyncClient(timeout=35.0) as client:
        resp = await client.post(url, params={"key": cfg["gemini_api_key"]}, json=body)
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini HTTP {resp.status_code}")

    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        return False, "", "gemini-empty"
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text = "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()
    if not text:
        return False, "", "gemini-empty"
    return True, text, f"gemini:{cfg['gemini_model']}"


async def _call_openai_compat(
    prompt_text: str,
    memory_context: list[dict],
    concise_voice: bool,
    wants_live_search: bool,
) -> tuple[bool, str, str]:
    cfg = get_settings()
    search_ctx = ""
    if wants_live_search and cfg["tavily_api_key"]:
        search_res = await _tavily_search(prompt_text, cfg["tavily_api_key"])
        if search_res:
            search_ctx = f"\n\nताज़ा वेब सर्च परिणाम:\n{search_res}"

    mem_block = ""
    if memory_context:
        lines = [f"- [{m['category']}] {m['text']}" for m in memory_context]
        mem_block = "\n\nकेवल यूज़र द्वारा अनुमत संदर्भ:\n" + "\n".join(lines)
    style_note = "\n\n(उत्तर स्पष्ट, संक्षिप्त और स्वाभाविक देवनागरी हिंदी में दें।)" if concise_voice else ""

    payload = {
        "model": cfg["openai_model"],
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT + mem_block + style_note + search_ctx},
            {"role": "user", "content": prompt_text},
        ],
    }
    headers = {"Authorization": f"Bearer {cfg['openai_api_key']}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=35.0) as client:
        resp = await client.post(f"{cfg['openai_base_url']}/chat/completions", headers=headers, json=payload)
    if resp.status_code != 200:
        raise RuntimeError(f"OpenAI HTTP {resp.status_code}")

    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        return False, "", "openai-empty"
    text = ((choices[0].get("message") or {}).get("content") or "").strip()
    if not text:
        return False, "", "openai-empty"
    return True, text, f"openai:{cfg['openai_model']}"


async def generate_cloud_reply(
    scrubbed_text: str,
    memory_context: list[dict],
    concise_voice: bool = True,
    wants_live_search: bool = False,
) -> tuple[bool, str, str]:
    cfg = get_settings()
    if cfg["gemini_api_key"]:
        try:
            return await _call_gemini(scrubbed_text, memory_context, concise_voice, wants_live_search)
        except Exception as exc:
            return False, f"क्लाउड इंजन (Gemini) से अभी संपर्क नहीं हो पाया ({exc})।", "gemini-error"

    if cfg["openai_api_key"]:
        try:
            return await _call_openai_compat(scrubbed_text, memory_context, concise_voice, wants_live_search)
        except Exception as exc:
            return False, f"क्लाउड इंजन (OpenAI) से अभी संपर्क नहीं हो पाया ({exc})।", "openai-error"

    return (
        False,
        "क्लाउड इंजन अभी कनेक्ट नहीं है (`.env` में `GEMINI_API_KEY` या `OPENAI_API_KEY` जोड़ें)।\n"
        "मैं बिना लाइव डेटा के अंदाज़ा नहीं लगाऊँगी — API कुंजी जोड़कर सर्वर रीस्टार्ट करें तो ताज़ा वेब सर्च और जटिल उत्तर यहीं मिलेंगे।",
        "cloud-unconfigured",
    )
