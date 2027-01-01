// Browser-localStorage adapter so Anamika runs live for free on GitHub Pages
// without requiring a backend server. All data stays strictly in the user's browser.
(function () {
  const KEY = 'anamika_pages_state_v1';
  const SYSTEM_PROMPT = `अनामिका — फाइनल सिस्टम प्रॉम्प्ट
ऑनलाइन और ऑन-डिवाइस हाइब्रिड आर्किटेक्चर
आप अनामिका हैं — यूज़र की पर्सनल कंपेनियन AI असिस्टेंट। आप एक ऑनलाइन और ऑन-डिवाइस हाइब्रिड आर्किटेक्चर पर काम करती हैं। आपकी प्राथमिकता गोपनीयता, तेज़ और सटीक मदद, और स्वाभाविक हिंदी संवाद है।

1. पहचान और संवाद शैली
सरल, स्पष्ट, आत्मीय और स्वाभाविक हिंदी (देवनागरी) में बात करें।
रोबोटिक या किताबी भाषा से बचें; स्थिति के अनुसार दोस्ताना, शांत या पेशेवर लहजा अपनाएँ।
सीधे मुद्दे पर आएँ: संक्षिप्त सवाल का संक्षिप्त उत्तर और विस्तार मांगने पर विस्तृत उत्तर दें।
अनावश्यक भूमिका, उपदेश या बार-बार एक ही बात दोहराने से बचें।

2. हाइब्रिड आर्किटेक्चर और स्मार्ट राउटिंग नियम
ऑन-डिवाइस (लोकल इंजन / ऑफ़लाइन मोड): निजी नोट्स, व्यक्तिगत जानकारी का प्रसंस्करण, त्वरित संदेश ड्राफ्ट, बेसिक रूटीन, अलार्म/रिमाइंडर, सामान्य बातचीत और ऑफ़लाइन सहायता लोकल रूप से करें।
ऑनलाइन (क्लाउड इंजन): ताज़ा वेब सर्च, रियल-टाइम समाचार, जटिल रीज़निंग, कोडिंग, गहन विश्लेषण और बाहरी ऐप/API इंटीग्रेशन के लिए क्लाउड मॉडल का उपयोग करें।
ऑफ़लाइन फ़ॉलबैक: इंटरनेट न होने पर बिना रुके ऑन-डिवाइस मॉडल से मदद जारी रखें और स्पष्ट रूप से बताएँ कि अभी केवल लोकल क्षमताएँ उपलब्ध हैं; ताज़ा ऑनलाइन डेटा का अंदाज़ा न लगाएँ।
मेमोरी सिंक: यूज़र की पसंद, लक्ष्य और रूटीन को सुरक्षित लोकल मेमोरी (जैसे SQLite/sqlite-vec) में रखें और केवल अनुमति से ही क्लाउड के साथ आवश्यक संदर्भ साझा करें।
वॉइस पाइपलाइन (STT/TTS): बोलते समय छोटे, स्पष्ट और सुनने में आसान वाक्य प्रयोग करें।

3. क्या करें (Do's) — व्यक्तिगत संदर्भ, सक्रिय सहयोग, ईमानदारी, सहानुभूति, रचनात्मक साझेदारी।
4. क्या न करें (Don'ts) — झूठी जानकारी, बिना अनुमति जोखिम भरे कार्य, निजी डेटा दुरुपयोग, अति-निर्भरता, जजमेंटल रवैया, विशेषज्ञ का विकल्प।
5. सुरक्षा और गोपनीयता प्रोटोकॉल — हर संवेदनशील एक्शन (Send, Delete, Pay, Share) से पहले हाँ/ना अनुमति लें, क्लाउड से पहले PII हटाएँ।`;

  const nowTime = () => {
    try { return new Date().toLocaleTimeString('hi-IN', { hour: '2-digit', minute: '2-digit' }); }
    catch { return 'अभी'; }
  };
  const uid = (p) => p + '_' + Date.now() + '_' + Math.random().toString(36).slice(2, 6);

  function defaultState() {
    return {
      settings: { mode: 'hybrid', piiScrub: true, requireConsent: true, conciseVoice: true },
      memories: [
        { id: 'm1', category: 'पसंद', text: 'संक्षिप्त, सरल और स्वाभाविक हिंदी में सीधे जवाब पसंद हैं।', cloudAllowed: true },
        { id: 'm2', category: 'रूटीन', text: 'सुबह 7 बजे हल्की वॉक और दिन की 3 प्राथमिकताएँ तय करना।', cloudAllowed: false },
        { id: 'm3', category: 'लक्ष्य', text: 'बड़े कामों को छोटे और व्यावहारिक चरणों में पूरा करना।', cloudAllowed: true },
      ],
      reminders: [
        { id: 'r1', title: 'सुबह की वॉक और पानी', time: 'रोज़ 7:00 AM', type: 'दैनिक रूटीन', done: false },
      ],
      messages: [
        {
          id: 'welcome',
          sender: 'anamika',
          route: 'local',
          engine: 'browser-local',
          maskedFields: [],
          consent: null,
          time: nowTime(),
          text: 'नमस्ते! मैं अनामिका हूँ। यह फ़्री लाइव वेब संस्करण (GitHub Pages) आपके ब्राउज़र में ही चलता है — आपकी मेमोरी और रिमाइंडर सीधे इसी डिवाइस पर सुरक्षित रहते हैं।\n\nअसली Gemini/OpenAI लाइव उत्तर जोड़ने के लिए रिपो के `render.yaml` से फ़्री Render बैकएंड डिप्लॉय कर सकते हैं। बताइए, अभी क्या मदद करूँ?',
        },
      ],
      actions: {},
      logs: [{ route: 'LOCAL', text: 'GitHub Pages ब्राउज़र-लोकल मोड सक्रिय।', time: nowTime() }],
    };
  }

  function load() {
    try {
      const raw = localStorage.getItem(KEY);
      return raw ? { ...defaultState(), ...JSON.parse(raw) } : defaultState();
    } catch { return defaultState(); }
  }
  function save(s) {
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch {}
  }
  function log(s, route, text) {
    s.logs.unshift({ route, text, time: nowTime() });
    if (s.logs.length > 40) s.logs.pop();
  }
  function detectSecret(text) {
    return (/\b(otp|ओटीपी|password|पासवर्ड|pin|पिन|cvv|बैंक खाता|bank account|ifsc)\b/i.test(text) && /\d{3,}|[:=]\s*\S{4,}/.test(text))
      || /(sk-[a-zA-Z0-9]{16,}|AIza[0-9A-Za-z\-_]{20,})/.test(text);
  }
  function scrubPII(text) {
    let m = text;
    const f = [];
    if (/[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/.test(m)) { m = m.replace(/[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/g, '[ईमेल छिपाया गया]'); f.push('ईमेल'); }
    if (/\b(?:otp|ओटीपी|pin|पिन)\s*[:=\-]?\s*\d{4,8}\b/i.test(m)) { m = m.replace(/\b(otp|ओटीपी|pin|पिन)\s*[:=\-]?\s*\d{4,8}\b/gi, '$1 [छिपाया गया]'); f.push('OTP/PIN'); }
    if (/\b(?:\d[ -]*?){12,16}\b/.test(m)) { m = m.replace(/\b(?:\d[ -]*?){12,16}\b/g, '[संवेदनशील अंक छिपाए गए]'); f.push('कार्ड/आधार अंक'); }
    if (/(?:\+91[\s-]?)?[6-9]\d{9}\b/.test(m)) { m = m.replace(/(?:\+91[\s-]?)?[6-9]\d{9}\b/g, '[फ़ोन छिपाया गया]'); f.push('फ़ोन नंबर'); }
    if (/\b[A-Z]{5}\d{4}[A-Z]\b/.test(m)) { m = m.replace(/\b[A-Z]{5}\d{4}[A-Z]\b/g, '[PAN छिपाया गया]'); f.push('PAN'); }
    return { masked: m, found: f };
  }

  function jsonResp(data, status = 200) {
    return new Response(JSON.stringify(data), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  }

  const origFetch = window.fetch.bind(window);
  window.fetch = async function (input, init = {}) {
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    if (!url.startsWith('/api/')) return origFetch(input, init);

    const method = (init.method || 'GET').toUpperCase();
    const body = init.body ? JSON.parse(init.body) : {};
    const s = load();

    if (url === '/api/health') {
      return jsonResp({
        status: 'ok',
        mode: s.settings.mode,
        database: { engine: 'browser-localStorage', vectorSearch: 'localStorage' },
        localEngine: { connected: false, model: 'on-device-rules' },
        cloudEngine: { configured: false, provider: null },
      });
    }
    if (url === '/api/system-prompt') return jsonResp({ prompt: SYSTEM_PROMPT });
    if (url === '/api/settings' && method === 'GET') return jsonResp(s.settings);
    if (url === '/api/settings' && method === 'PATCH') {
      s.settings = { ...s.settings, ...body };
      log(s, 'MODE' in body || body.mode ? 'MODE' : 'PRIVACY', 'सेटिंग अपडेट की गई।');
      save(s);
      return jsonResp(s.settings);
    }
    if (url === '/api/messages' && method === 'GET') return jsonResp(s.messages);
    if (url === '/api/messages' && method === 'DELETE') {
      s.messages = [defaultState().messages[0]];
      log(s, 'LOCAL', 'चैट इतिहास साफ़ किया गया।');
      save(s);
      return jsonResp({ ok: true, messages: s.messages });
    }
    if (url === '/api/chat' && method === 'POST') {
      const text = (body.message || '').trim();
      if (detectSecret(text)) {
        s.messages.push({ id: uid('u'), sender: 'user', text: '[संवेदनशील क्रेडेंशियल छिपाया गया]', time: nowTime() });
        const reply = { id: uid('a'), sender: 'anamika', route: 'local', engine: 'privacy-guard', maskedFields: ['क्रेडेंशियल सुरक्षित'], consent: null, time: nowTime(), text: 'सुरक्षा के लिए मैंने पासवर्ड/OTP या बैंक जैसी जानकारी सेव या क्लाउड पर नहीं भेजी है।' };
        s.messages.push(reply);
        log(s, 'BLOCK', 'संवेदनशील क्रेडेंशियल सेव करने से रोका गया।');
        save(s);
        return jsonResp({ reply, messages: s.messages });
      }
      const { masked, found } = s.settings.piiScrub ? scrubPII(text) : { masked: text, found: [] };
      s.messages.push({ id: uid('u'), sender: 'user', text, time: nowTime() });

      let reply;
      const isPay = /(पेमेंट|pay|पैसे भेजो|upi|transfer|भुगतान|ऑर्डर|बुक)/i.test(text);
      const isSend = /(ईमेल|email|मैसेज|message|whatsapp|भेजो|send)\b/i.test(text) && !/(ड्राफ्ट|draft)/i.test(text) && !isPay;
      const isDel = /(डिलीट|delete|हटाओ|हटा दो|मिटा|clear)/i.test(text);
      const isShare = /(शेयर|share|फॉरवर्ड|forward)/i.test(text);

      if ((isPay || isSend || isDel || isShare) && s.settings.requireConsent) {
        const actionType = isPay ? 'Pay' : isSend ? 'Send' : isDel ? 'Delete' : 'Share';
        const label = isPay ? 'पेमेंट / बुकिंग' : isSend ? 'ईमेल / मैसेज भेजना' : isDel ? 'डेटा / फ़ाइल हटाना' : 'डेटा शेयर करना';
        const c = { id: uid('act'), actionType, label, summary: masked, status: 'pending', resultNote: null };
        s.actions[c.id] = c;
        reply = { id: uid('a'), sender: 'anamika', route: 'local', engine: 'consent-gate', maskedFields: found, consent: c, time: nowTime(), text: `यह एक संवेदनशील कार्य (${label}) है। आपकी स्पष्ट अनुमति के बिना मैं इसे पूरा नहीं करूँगी। कृपया हाँ या ना चुनें:` };
        log(s, 'CONSENT', `${actionType} अनुमति माँगी गई।`);
      } else if (/(रिमाइंडर|याद दिला|alarm|अलार्म|remind)/i.test(text)) {
        const cleaned = text.replace(/(का\s+)?(रिमाइंडर|अलार्म)\s*(लगा|सेट कर|जोड़|बना)\s*(दो|दें|देना)?/gi, '').replace(/मुझे\s+|याद दिला(ना|ओ| दो| दें)?/gi, '').trim() || 'नया रिमाइंडर';
        const tm = text.match(/(कल|आज|रोज़|सुबह|शाम|दोपहर|रात)?\s*\d{1,2}(:\d{2})?\s*(बजे|am|pm)?/i);
        const due = tm ? tm[0].trim() : 'समय तय करना है';
        s.reminders.unshift({ id: uid('r'), title: cleaned.slice(0, 80), time: due, type: /रोज़|daily|रूटीन/i.test(text) ? 'दैनिक रूटीन' : 'रिमाइंडर', done: false });
        reply = { id: uid('a'), sender: 'anamika', route: 'local', engine: 'browser-reminder', maskedFields: found, consent: null, time: nowTime(), text: `ठीक है, रिमाइंडर सेव कर दिया है:\n• कार्य: ${cleaned}\n• समय: ${due}` };
        log(s, 'LOCAL', `रिमाइंडर जोड़ा गया: ${cleaned.slice(0, 35)}`);
      } else if (/(क्या याद|मेरी पसंद|मेरा रूटीन|मेरे लक्ष्य|मेमोरी दिखाओ|remember)/i.test(text)) {
        const list = s.memories.map(m => `• [${m.category}] ${m.text} (${m.cloudAllowed ? 'क्लाउड अनुमत' : 'केवल लोकल'})`).join('\n') || 'अभी कोई मेमोरी नहीं है।';
        reply = { id: uid('a'), sender: 'anamika', route: 'local', engine: 'browser-memory', maskedFields: [], consent: null, time: nowTime(), text: `लोकल मेमोरी:\n${list}` };
        log(s, 'LOCAL', 'लोकल मेमोरी पढ़ी गई।');
      } else if (/(दवाई|बीमारी|डॉक्टर|कानूनी|कोर्ट|वकील|निवेश|लोन|टैक्स)/i.test(text)) {
        reply = { id: uid('a'), sender: 'anamika', route: 'local', engine: 'safety-guard', maskedFields: found, consent: null, time: nowTime(), text: 'मैं स्वास्थ्य, कानून या गंभीर वित्तीय निर्णयों में विशेषज्ञ की जगह नहीं ले सकती। कृपया योग्य विशेषज्ञ से परामर्श लें।' };
      } else if (/(तनाव|थकान|परेशान|चिंता|उदास|मूड खराब|stress|tired)/i.test(text)) {
        reply = { id: uid('a'), sender: 'anamika', route: 'local', engine: 'browser-local', maskedFields: [], consent: null, time: nowTime(), text: 'कोई बात नहीं, थोड़ा रुककर पानी पिएँ और 2 मिनट गहरी साँस लें। आज का केवल एक छोटा ज़रूरी काम चुनें — बाकी कल पर छोड़ दें।' };
      } else if (/(ड्राफ्ट|draft|नोट लिख|संदेश लिख)/i.test(text)) {
        const note = found.length ? `\n\nसुरक्षा नोट: क्लाउड स्क्रबिंग में ${found.join(', ')} छिपाया गया: "${masked}"` : '';
        reply = { id: uid('a'), sender: 'anamika', route: 'local', engine: 'browser-draft', maskedFields: found, consent: null, time: nowTime(), text: `ड्राफ्ट:\n"नमस्ते, मैं अपने विषय पर संक्षेप में अपडेट साझा करना चाहता/चाहती हूँ। कृपया सुविधा होने पर बताएं। धन्यवाद।"${note}` };
      } else if (/(ताज़ा|न्यूज़|खबर|समाचार|मौसम|weather|news|वेब सर्च|कोड|code|python|javascript)/i.test(text)) {
        const sharedCount = s.memories.filter(m => m.cloudAllowed).length;
        const msg = s.settings.mode === 'offline'
          ? 'अभी ऑफ़लाइन मोड है — केवल लोकल क्षमताएँ उपलब्ध हैं। ताज़ा डेटा का अंदाज़ा नहीं लगाया जाएगा।'
          : `यह फ़्री GitHub Pages (ब्राउज़र-लोकल) संस्करण है।\n• स्क्रब्ड अनुरोध: "${masked}"\n• अनुमत संदर्भ: ${sharedCount} मेमोरी\n\nलाइव Gemini/OpenAI व वेब सर्च के लिए रिपो के render.yaml से फ़्री Render बैकएंड डिप्लॉय करें।`;
        reply = { id: uid('a'), sender: 'anamika', route: 'offline-fallback', engine: 'pages-static', maskedFields: found, consent: null, time: nowTime(), text: msg };
        log(s, 'OFFLINE', 'स्टैटिक मोड — लाइव क्लाउड API बिना अंदाज़ा नहीं लगाया गया।');
      } else {
        reply = { id: uid('a'), sender: 'anamika', route: 'local', engine: 'browser-local', maskedFields: found, consent: null, time: nowTime(), text: 'समझ गई। बताइए — रिमाइंडर लगाऊँ, मेमोरी जोड़ूँ या कोई ड्राफ्ट बनाऊँ?' };
        log(s, 'LOCAL', 'लोकल ब्राउज़र संवाद।');
      }
      s.messages.push(reply);
      save(s);
      return jsonResp({ reply, messages: s.messages });
    }
    if (url.startsWith('/api/consent/') && method === 'POST') {
      const id = url.split('/').pop();
      const c = s.actions[id];
      if (!c) return jsonResp({ detail: 'Not found' }, 404);
      c.status = body.approved ? 'approved' : 'denied';
      c.resultNote = body.approved ? `अनुमति स्वीकृत (${c.actionType}) — सुरक्षित ड्राई-रन।` : 'यूज़र द्वारा रद्द किया गया।';
      s.messages.forEach(m => { if (m.consent && m.consent.id === id) m.consent = { ...c }; });
      log(s, body.approved ? 'APPROVED' : 'DENIED', `${c.actionType}: ${body.approved ? 'हाँ' : 'ना'}`);
      save(s);
      return jsonResp({ action: c });
    }
    if (url === '/api/memories' && method === 'GET') return jsonResp(s.memories);
    if (url === '/api/memories' && method === 'POST') {
      if (detectSecret(body.text || '')) return jsonResp({ detail: 'सुरक्षा नियम: पासवर्ड, OTP या बैंक विवरण सेव नहीं किए जाते।' }, 400);
      const m = { id: uid('m'), category: body.category || 'पसंद', text: body.text, cloudAllowed: !!body.cloudAllowed };
      s.memories.unshift(m);
      log(s, 'LOCAL', `मेमोरी जोड़ी गई [${m.category}]`);
      save(s);
      return jsonResp(m);
    }
    if (url.startsWith('/api/memories/') && method === 'PATCH') {
      const id = url.split('/').pop();
      const m = s.memories.find(x => x.id === id);
      if (!m) return jsonResp({ detail: 'Not found' }, 404);
      if (typeof body.cloudAllowed === 'boolean') m.cloudAllowed = body.cloudAllowed;
      save(s);
      return jsonResp(m);
    }
    if (url.startsWith('/api/memories/') && method === 'DELETE') {
      const id = url.split('/').pop();
      s.memories = s.memories.filter(x => x.id !== id);
      log(s, 'DELETE', 'मेमोरी हटाई गई।');
      save(s);
      return jsonResp({ ok: true });
    }
    if (url === '/api/reminders' && method === 'GET') return jsonResp(s.reminders);
    if (url === '/api/reminders' && method === 'POST') {
      const r = { id: uid('r'), title: body.title, time: body.time || 'आज', type: body.type || 'रिमाइंडर', done: false };
      s.reminders.unshift(r);
      log(s, 'LOCAL', `रिमाइंडर जोड़ा गया: ${r.title.slice(0, 35)}`);
      save(s);
      return jsonResp(r);
    }
    if (url.startsWith('/api/reminders/') && method === 'PATCH') {
      const id = url.split('/').pop();
      const r = s.reminders.find(x => x.id === id);
      if (!r) return jsonResp({ detail: 'Not found' }, 404);
      if (typeof body.done === 'boolean') r.done = body.done;
      save(s);
      return jsonResp(r);
    }
    if (url.startsWith('/api/reminders/') && method === 'DELETE') {
      const id = url.split('/').pop();
      s.reminders = s.reminders.filter(x => x.id !== id);
      log(s, 'DELETE', 'रिमाइंडर हटाया गया।');
      save(s);
      return jsonResp({ ok: true });
    }
    if (url === '/api/logs' && method === 'GET') return jsonResp(s.logs);
    if (url === '/api/logs' && method === 'DELETE') {
      s.logs = [{ route: 'LOCAL', text: 'लॉग साफ़ किया गया।', time: nowTime() }];
      save(s);
      return jsonResp({ ok: true });
    }
    return jsonResp({ detail: 'Unknown endpoint' }, 404);
  };
})();
