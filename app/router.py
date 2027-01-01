from __future__ import annotations

import re
from typing import Any

from app.cloud_engine import generate_cloud_reply
from app.db import Database
from app.local_engine import generate_local_llm
from app.privacy import detect_secret, scrub_pii

_SEND_RE = re.compile(r"(ईमेल|email|मैसेज|message|whatsapp|भेजो|send)\b", re.IGNORECASE)
_DRAFT_RE = re.compile(r"(ड्राफ्ट|draft|नोट लिख|नोट सेव|संदेश लिख)", re.IGNORECASE)
_PAY_RE = re.compile(r"(पेमेंट|pay|पैसे भेजो|upi|transfer|भुगतान|ऑर्डर|बुक)", re.IGNORECASE)
_DELETE_RE = re.compile(r"(डिलीट|delete|हटाओ|हटा दो|मिटा|clear)", re.IGNORECASE)
_SHARE_RE = re.compile(r"(शेयर|share|फॉरवर्ड|forward)", re.IGNORECASE)
_REMIND_RE = re.compile(r"(रिमाइंडर|याद दिला|alarm|अलार्म|remind)", re.IGNORECASE)
_MEM_RECALL_RE = re.compile(r"(क्या याद|मेरी पसंद|मेरा रूटीन|मेरे लक्ष्य|मेमोरी दिखाओ|remember)", re.IGNORECASE)
_EXPERT_RE = re.compile(r"(दवाई|बीमारी|लक्षण|बुखार|डिप्रेशन|डॉक्टर|कानूनी|कोर्ट|वकील|निवेश|शेयर बाज़ार|लोन|टैक्स)", re.IGNORECASE)
_EMPATHY_RE = re.compile(r"(तनाव|थकान|परेशान|चिंता|उदास|मूड खराब|stress|tired|anxious|ओवरवेल्म)", re.IGNORECASE)
_CLOUD_RE = re.compile(
    r"(ताज़ा|न्यूज़|खबर|समाचार|मौसम|weather|news|वेब सर्च|google|कोड|code|python|javascript|रीज़निंग|विश्लेषण|तुलना|research|रिसर्च|latest)",
    re.IGNORECASE,
)
_LIVE_SEARCH_RE = re.compile(r"(ताज़ा|न्यूज़|खबर|समाचार|मौसम|weather|news|वेब सर्च|google|latest|आज की)", re.IGNORECASE)


async def handle_user_message(db: Database, user_text: str) -> dict[str, Any]:
    app_settings = db.get_app_settings()
    mode = app_settings["mode"]
    pii_scrub_on = bool(app_settings["pii_scrub"])
    require_consent = bool(app_settings["require_consent"])
    concise_voice = bool(app_settings["concise_voice"])

    # Store user message safely (mask secrets if detected so OTP/password is never persisted!)
    if detect_secret(user_text):
        db.add_message("user", "[संवेदनशील क्रेडेंशियल सुरक्षित रूप से छिपाया गया]", route="local", engine="privacy-guard")
        db.add_log("BLOCK", "पासवर्ड/OTP/बैंक क्रेडेंशियल पहचाना गया — सेव और क्लाउड दोनों से रोका गया।")
        reply_text = (
            "सुरक्षा के लिए मैंने इस संदेश में मौजूद पासवर्ड/OTP या बैंक जैसी संवेदनशील जानकारी को न तो डेटाबेस में सेव किया है और न ही क्लाउड पर भेजा है।\n\n"
            "कृपया ऐसी निजी जानकारी चैट में साझा न करें। इसके बिना मैं कैसे मदद करूँ?"
        )
        return db.add_message("anamika", reply_text, route="local", engine="privacy-guard", masked_fields=["क्रेडेंशियल सुरक्षित"])

    scrubbed, masked_fields = scrub_pii(user_text) if pii_scrub_on else (user_text, [])
    db.add_message("user", user_text, route="local", engine="user")

    # 1. Sensitive Action Gate (Send / Delete / Pay / Share)
    is_pay = bool(_PAY_RE.search(user_text))
    is_send = bool(_SEND_RE.search(user_text)) and not _DRAFT_RE.search(user_text) and not is_pay
    is_delete = bool(_DELETE_RE.search(user_text))
    is_share = bool(_SHARE_RE.search(user_text))

    if is_pay or is_send or is_delete or is_share:
        if is_pay:
            action_type, label = "Pay", "पेमेंट / बुकिंग"
        elif is_send:
            action_type, label = "Send", "ईमेल / मैसेज भेजना"
        elif is_delete:
            action_type, label = "Delete", "डेटा / फ़ाइल हटाना"
        else:
            action_type, label = "Share", "डेटा शेयर करना"

        if require_consent:
            action = db.create_pending_action(action_type, label, scrubbed)
            db.add_log("CONSENT", f"{action_type} एक्शन के लिए SQLite में अनुमति कतार बनाई गई ({action['id']})।")
            text = f"यह एक संवेदनशील कार्य ({label}) है। आपकी स्पष्ट अनुमति के बिना मैं इसे पूरा नहीं करूँगी। कृपया नीचे हाँ या ना चुनें:"
            return db.add_message(
                "anamika",
                text,
                route="local",
                engine="consent-gate",
                masked_fields=masked_fields,
                consent_id=action["id"],
            )
        else:
            db.add_log("WARN", f"{action_type} पुष्टि बंद थी — बाहरी एक्शन सुरक्षा कारणों से निष्पादित नहीं किया गया।")
            return db.add_message(
                "anamika",
                f"पुष्टि सेटिंग बंद है, लेकिन किसी भी वास्तविक {label} के लिए पहले स्पष्ट अनुमति चालू रखना और बाहरी API जोड़ना आवश्यक है।",
                route="local",
                engine="safety-guard",
                masked_fields=masked_fields,
            )

    # 2. Reminder / Routine Creation (Local SQLite)
    if _REMIND_RE.search(user_text):
        cleaned = re.sub(r"(का\s+)?(रिमाइंडर|अलार्म)\s*(लगा|सेट कर|जोड़|बना)\s*(दो|दें|देना)?", "", user_text, flags=re.IGNORECASE)
        cleaned = re.sub(r"मुझे\s+|याद दिला(ना|ओ| दो| दें)?", "", cleaned, flags=re.IGNORECASE).strip() or "नया रिमाइंडर"
        time_match = re.search(r"(कल|आज|रोज़|सुबह|शाम|दोपहर|रात)?\s*\d{1,2}(:\d{2})?\s*(बजे|am|pm)?", user_text, flags=re.IGNORECASE)
        due_time = time_match.group(0).strip() if time_match else "समय तय करना है"
        item_type = "दैनिक रूटीन" if re.search(r"(रोज़|daily|रूटीन)", user_text, flags=re.IGNORECASE) else "रिमाइंडर"

        db.create_reminder(cleaned[:100], due_time, item_type)
        db.add_log("LOCAL", f"SQLite रिमाइंडर जोड़ा गया: '{cleaned[:40]}'")
        text = f"ठीक है, मैंने इसे लोकल रिमाइंडर में सेव कर दिया है:\n• कार्य: {cleaned}\n• समय: {due_time}\n• प्रकार: {item_type}"
        return db.add_message("anamika", text, route="local", engine="sqlite-reminder")

    # 3. Memory Recall (Local SQLite + semantic similarity)
    if _MEM_RECALL_RE.search(user_text):
        mems = db.list_memories()
        db.add_log("LOCAL", f"लोकल मेमोरी से {len(mems)} आइटम पढ़े गए।")
        if not mems:
            return db.add_message(
                "anamika",
                "अभी लोकल मेमोरी खाली है। 'लोकल मेमोरी' टैब में अपनी पसंद, लक्ष्य या रूटीन जोड़ें।",
                route="local",
                engine="sqlite-memory",
            )
        lines = [
            f"• [{m['category']}] {m['text']} ({'क्लाउड अनुमत' if m['cloudAllowed'] else 'केवल लोकल'})"
            for m in mems[:8]
        ]
        return db.add_message(
            "anamika",
            "लोकल मेमोरी में मुझे ये बातें याद हैं:\n" + "\n".join(lines),
            route="local",
            engine="sqlite-memory",
        )

    # 4. Specialist Boundary (Medical / Legal / Serious Finance)
    if _EXPERT_RE.search(user_text):
        db.add_log("LOCAL", "विशेषज्ञ सीमा नियम लागू — सामान्य मार्गदर्शन दिया गया।")
        return db.add_message(
            "anamika",
            "मैं स्वास्थ्य, कानून या गंभीर वित्तीय निर्णयों में विशेषज्ञ की जगह नहीं ले सकती।\n\nमैं सामान्य जानकारी या डॉक्टर/वकील/सलाहकार से पूछने लायक सवाल तैयार करने में मदद कर सकती हूँ। कृपया सही निर्णय के लिए किसी योग्य विशेषज्ञ से परामर्श लें।",
            route="local",
            engine="safety-guard",
            masked_fields=masked_fields,
        )

    # 5. Smart Cloud vs Local Routing
    needs_cloud = bool(_CLOUD_RE.search(user_text))
    wants_live_search = bool(_LIVE_SEARCH_RE.search(user_text))
    route_to_cloud = mode == "cloud" or (mode == "hybrid" and needs_cloud)

    if needs_cloud and mode == "offline":
        db.add_log("OFFLINE", "ऑफ़लाइन मोड सक्रिय — क्लाउड डेटा का अंदाज़ा लगाए बिना फ़ॉलबैक उत्तर।")
        return db.add_message(
            "anamika",
            "अभी केवल ऑन-डिवाइस (ऑफ़लाइन) क्षमताएँ उपलब्ध हैं। मैं ताज़ा ऑनलाइन डेटा या समाचार का अंदाज़ा नहीं लगा सकती।\n\nऑनलाइन उत्तर के लिए 'हाइब्रिड' मोड चुनें।",
            route="offline-fallback",
            engine="offline-guard",
            masked_fields=masked_fields,
        )

    if route_to_cloud:
        cloud_mems = db.search_memories(scrubbed, cloud_only=True, limit=5)
        ok, cloud_text, engine = await generate_cloud_reply(
            scrubbed_text=scrubbed,
            memory_context=cloud_mems,
            concise_voice=concise_voice,
            wants_live_search=wants_live_search,
        )
        scrub_note = f", PII स्क्रब: {', '.join(masked_fields)}" if masked_fields else ""
        if ok:
            db.add_log("CLOUD", f"{engine} — {len(cloud_mems)} अनुमत मेमोरी{scrub_note}")
            return db.add_message(
                "anamika",
                cloud_text,
                route="cloud",
                engine=engine,
                masked_fields=masked_fields,
            )
        # Cloud failed or unconfigured — honest notice, no guessed facts!
        db.add_log("OFFLINE", f"क्लाउड उपलब्ध नहीं ({engine}) — लोकल फ़ॉलबैक{scrub_note}")
        return db.add_message(
            "anamika",
            cloud_text,
            route="offline-fallback",
            engine=engine,
            masked_fields=masked_fields,
        )

    # 6. Local Engine (Ollama if running, else calm rule-based Hindi assistant)
    local_mems = db.search_memories(user_text, cloud_only=False, limit=5)
    ok_local, local_text, local_engine = await generate_local_llm(user_text, local_mems, concise_voice)
    if ok_local:
        db.add_log("LOCAL", f"{local_engine} — {len(local_mems)} लोकल मेमोरी संदर्भ")
        return db.add_message(
            "anamika",
            local_text,
            route="local",
            engine=local_engine,
            masked_fields=masked_fields,
        )

    # Deterministic Local Fallback Responses
    if _EMPATHY_RE.search(user_text):
        db.add_log("LOCAL", "सहानुभूति सपोर्ट (ऑन-डिवाइस)।")
        reply = (
            "कोई बात नहीं, कभी-कभी थकान या तनाव महसूस होना सामान्य है।\n\n"
            "तीन छोटे कदम:\n"
            "1. पानी पिएँ और 2 मिनट धीरे-धीरे गहरी साँस लें।\n"
            "2. आज का केवल एक छोटा और ज़रूरी काम चुनें।\n"
            "3. चाहें तो किसी करीबी दोस्त या परिवार से बात करें।\n\n"
            "बताइए किस काम को लेकर उलझन है — हम उसे आसान चरणों में बाँट लेते हैं।"
        )
    elif _DRAFT_RE.search(user_text):
        db.add_log("LOCAL", "ऑन-डिवाइस ड्राफ्ट तैयार किया गया।")
        scrub_info = f"\n\nसुरक्षा नोट: क्लाउड स्क्रबिंग में {', '.join(masked_fields)} छिपाया गया।" if masked_fields else ""
        reply = (
            "यहाँ एक साफ़ ड्राफ्ट है:\n\n"
            "\"नमस्ते, उम्मीद है आप ठीक होंगे। मैं अपने विषय पर संक्षेप में अपडेट साझा करना चाहता/चाहती हूँ। कृपया सुविधा होने पर बताएं। धन्यवाद।\""
            f"{scrub_info}\n\nआप बदलाव करके इसे उपयोग कर सकते हैं — बिना अनुमति मैं कुछ नहीं भेजूँगी।"
        )
    else:
        db.add_log("LOCAL", "ऑन-डिवाइस सामान्य संवाद (Ollama बंद — नियम आधारित उत्तर)।")
        reply = (
            "समझ गई। बताइए, मैं इसके लिए रिमाइंडर लगाऊँ, लोकल मेमोरी में सेव करूँ या किसी मैसेज का ड्राफ्ट बनाऊँ?\n"
            "(बेहतर लोकल उत्तर के लिए Ollama चलाएँ, और ऑनलाइन/जटिल सवालों के लिए `.env` में `GEMINI_API_KEY` या `OPENAI_API_KEY` जोड़ें।)"
        )

    return db.add_message(
        "anamika",
        reply,
        route="local",
        engine="on-device-rules",
        masked_fields=masked_fields,
    )
