# अनामिका (Anamika) — हाइब्रिड AI कंपेनियन ऐप

ऑनलाइन (Gemini / OpenAI) और ऑन-डिवाइस (SQLite + Ollama) हाइब्रिड आर्किटेक्चर पर आधारित पर्सनल कंपेनियन वेब ऐप — गोपनीयता, PII स्क्रबिंग, हाँ/ना अनुमति और स्वाभाविक हिंदी संवाद के साथ।

## फ़्री लाइव डिप्लॉय (2 तरीके)
- **GitHub Pages (हमेशा फ़्री, बिना स्लीप — ब्राउज़र-लोकल मोड):** `https://rah7982hil-code.github.io/Anamika/` (`docs/` फ़ोल्डर से)
- **Render Free Web Service (पूरा FastAPI + Gemini/OpenAI बैकएंड):** [Deploy to Render](https://render.com/deploy?repo=https://github.com/rah7982hil-code/Anamika) (`render.yaml` पहले से शामिल है; फ़्री टियर में 15 मिनट निष्क्रिय रहने पर सर्वर सोता है और रीस्टार्ट पर लोकल SQLite डेटा रीसेट हो सकता है)

## मुख्य फ़ीचर्स (सभी एक साथ जुड़े हुए)
- **FastAPI बैकएंड + ऑफ़लाइन-रेडी वेब UI** (`static/index.html`) — एक ही सर्वर से सब चलता है।
- **असली लोकल SQLite मेमोरी** (`data/anamika.db`) — `sqlite-vec` मौजूद होने पर उसका उपयोग, नहीं तो बिल्ट-इन Python cosine similarity।
- **क्लाउड इंजन**: `GEMINI_API_KEY` (Google Search ग्राउंडिंग सहित) या `OPENAI_API_KEY` (+ वैकल्पिक `TAVILY_API_KEY`)।
- **लोकल LLM इंजन**: वैकल्पिक **Ollama** (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`), बंद होने पर सुरक्षित नियम-आधारित फ़ॉलबैक।
- **सुरक्षा प्रोटोकॉल**: PII स्क्रबिंग, OTP/पासवर्ड ब्लॉक, `Send / Delete / Pay / Share` के लिए SQLite-बैक्ड **हाँ / ना अनुमति कार्ड**, और ऑडिट लॉग।
- **वॉइस पाइपलाइन**: हिंदी (`hi-IN`) Web Speech API STT/TTS।

## 1) लोकल चलाएँ (1 कमांड)
```bash
cp .env.example .env
# .env में GEMINI_API_KEY या OPENAI_API_KEY जोड़ें (वैकल्पिक — बिना कुंजी के लोकल मोड चलेगा)
pip install -r requirements.txt
./start.sh
```
ब्राउज़र में खोलें: `http://localhost:8000`

## 2) Docker के साथ लाइव करें
```bash
cp .env.example .env
# केवल ऐप + SQLite वॉल्यूम:
docker compose up -d --build

# या लोकल Ollama LLM के साथ:
docker compose --profile local-llm up -d --build
docker exec -it anamika-ollama ollama pull gemma3:4b
```

## 3) क्लाउड पर डिप्लॉय (Render / Railway / Fly.io / VPS)
- रिपॉज़िटरी में `Dockerfile` पहले से तैयार है।
- Environment Variables सेट करें: `GEMINI_API_KEY` (या `OPENAI_API_KEY`), `PORT=8000`, `ANAMIKA_DB_PATH=/app/data/anamika.db`।
- Persistent Disk `/app/data` पर माउंट करें ताकि SQLite मेमोरी व रिमाइंडर सुरक्षित रहें।
- Health check endpoint: `/api/health`।

## 4) ऑटोमेटेड टेस्ट चलाएँ
```bash
pytest -v
```

## 5) बाहरी एक्शन (Email / Payment) जोड़ना
`app/main.py` में `/api/consent/{action_id}` अभी सुरक्षित **ड्राई-रन** के रूप में काम करता है ताकि बिना आपकी टेस्टिंग के कोई असली ईमेल या पेमेंट न हो। जब आप तैयार हों, वहाँ अपना SMTP/WhatsApp/Webhook इंटीग्रेशन जोड़ दें (वह केवल `approved == True` होने पर ही चलेगा)।
