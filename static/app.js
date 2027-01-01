const state = {
  activeTab: 'chat',
  settings: { mode: 'hybrid', piiScrub: true, requireConsent: true, conciseVoice: true },
  messages: [],
  memories: [],
  reminders: [],
  logs: [],
  memoryFilter: 'सभी',
  systemPrompt: '',
  autoSpeak: localStorage.getItem('anamika_autospeak') === '1',
  sending: false,
};

let modalCb = null;
let recognition = null;
let listening = false;

function esc(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `HTTP ${res.status}`);
  }
  return data;
}

async function bootstrap() {
  initTheme();
  updateTtsUI();
  await Promise.all([
    refreshHealth(),
    loadSettings(),
    loadMessages(),
    loadMemories(),
    loadReminders(),
    loadLogs(),
    loadPrompt(),
  ]);
}

function initTheme() {
  const saved = localStorage.getItem('anamika_theme');
  if (saved) document.documentElement.setAttribute('data-theme', saved);
}

function toggleTheme() {
  const cur = document.documentElement.getAttribute('data-theme');
  const next = cur === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('anamika_theme', next);
}

async function refreshHealth() {
  try {
    const h = await api('/api/health');
    const dbEl = document.getElementById('health-db');
    dbEl.textContent = h.database.engine === 'browser-localStorage'
      ? 'ब्राउज़र लोकल'
      : (h.database.vectorSearch === 'sqlite-vec' ? 'जुड़ा (sqlite-vec)' : 'जुड़ा (SQLite)');
    dbEl.className = 'health-val text-success';

    const localEl = document.getElementById('health-local');
    if (h.localEngine.connected) {
      localEl.textContent = h.localEngine.model;
      localEl.className = 'health-val text-success';
    } else {
      localEl.textContent = 'फ़ॉलबैक नियम';
      localEl.className = 'health-val text-warning';
    }

    const cloudEl = document.getElementById('health-cloud');
    if (h.cloudEngine.configured) {
      cloudEl.textContent = `${h.cloudEngine.provider}`;
      cloudEl.className = 'health-val text-success';
    } else {
      cloudEl.textContent = 'API कुंजी बाकी';
      cloudEl.className = 'health-val text-warning';
    }
  } catch {
    document.getElementById('health-db').textContent = 'डिस्कनेक्ट';
    document.getElementById('health-db').className = 'health-val text-danger';
  }
}

async function loadSettings() {
  state.settings = await api('/api/settings');
  renderSettings();
}

async function loadMessages() {
  state.messages = await api('/api/messages');
  renderChat();
}

async function loadMemories() {
  state.memories = await api('/api/memories');
  renderMemories();
  updateBadges();
}

async function loadReminders() {
  state.reminders = await api('/api/reminders');
  renderReminders();
  updateBadges();
}

async function loadLogs() {
  state.logs = await api('/api/logs');
  renderLogs();
}

async function loadPrompt() {
  const data = await api('/api/system-prompt');
  state.systemPrompt = data.prompt;
  document.getElementById('prompt-pre').textContent = data.prompt;
}

// ---- Render ----
function updateBadges() {
  document.getElementById('badge-memory').textContent = state.memories.length;
  document.getElementById('badge-reminders').textContent = state.reminders.filter(r => !r.done).length;
  document.getElementById('health-shared').textContent = state.memories.filter(m => m.cloudAllowed).length;
}

function renderSettings() {
  const mode = state.settings.mode;
  ['hybrid', 'offline', 'cloud'].forEach(m => {
    document.getElementById('mode-' + m).classList.toggle('active', mode === m);
  });
  const dot = document.getElementById('status-dot');
  const txt = document.getElementById('status-text');
  const sub = document.getElementById('mode-sub-label');
  const hint = document.getElementById('routing-hint');

  if (mode === 'hybrid') {
    dot.className = 'dot';
    txt.textContent = 'हाइब्रिड';
    sub.textContent = 'स्मार्ट राउटिंग';
    hint.textContent = 'स्मार्ट राउटिंग: निजी काम लोकल • ताज़ा/जटिल काम क्लाउड';
  } else if (mode === 'offline') {
    dot.className = 'dot warning';
    txt.textContent = 'ऑफ़लाइन';
    sub.textContent = 'केवल लोकल';
    hint.textContent = 'ऑफ़लाइन मोड: 100% ऑन-डिवाइस • ऑनलाइन डेटा अनुमान बंद';
  } else {
    dot.className = 'dot primary';
    txt.textContent = 'क्लाउड';
    sub.textContent = 'क्लाउड रूट';
    hint.textContent = 'क्लाउड मोड: अनुरोध से पहले PII स्क्रबिंग लागू';
  }

  document.getElementById('set-pii').checked = state.settings.piiScrub;
  document.getElementById('set-consent').checked = state.settings.requireConsent;
  document.getElementById('set-voice').checked = state.settings.conciseVoice;
  updateHeader();
}

function updateHeader() {
  const titles = {
    chat: ['अनामिका से बातचीत', state.settings.mode === 'offline' ? 'ऑफ़लाइन मोड — केवल ऑन-डिवाइस क्षमताएँ' : 'निजी काम लोकल SQLite पर, ताज़ा/जटिल काम क्लाउड रूट'],
    memory: ['लोकल मेमोरी', 'SQLite मेमोरी — अनुमति से ही क्लाउड सिंक'],
    reminders: ['रिमाइंडर और रूटीन', 'लोकल SQLite में सुरक्षित शेड्यूल'],
    privacy: ['सुरक्षा और सिस्टम प्रॉम्प्ट', 'PII स्क्रबिंग, हाँ/ना पुष्टि और लाइव लॉग'],
  };
  const [t, s] = titles[state.activeTab] || titles.chat;
  document.getElementById('page-title').textContent = t;
  document.getElementById('page-sub').textContent = s;
}

function renderChat() {
  const thread = document.getElementById('chat-thread');
  thread.innerHTML = state.messages.map(m => {
    if (m.sender === 'user') {
      return `
        <div class="msg-row user">
          <div class="bubble user">
            <p>${esc(m.text)}</p>
            <div class="msg-meta"><span>${esc(m.time || '')}</span></div>
          </div>
        </div>
      `;
    }

    const routePill = m.route === 'cloud'
      ? '<span class="pill cloud">क्लाउड इंजन</span>'
      : m.route === 'offline-fallback'
        ? '<span class="pill fallback">ऑफ़लाइन फ़ॉलबैक</span>'
        : '<span class="pill local">ऑन-डिवाइस लोकल</span>';

    const scrubPill = m.maskedFields && m.maskedFields.length
      ? `<span class="pill scrub">स्क्रब: ${esc(m.maskedFields.join(', '))}</span>`
      : '';

    const enginePill = m.engine ? `<span class="pill engine">${esc(m.engine)}</span>` : '';

    let consentHtml = '';
    if (m.consent) {
      const c = m.consent;
      if (c.status === 'pending') {
        consentHtml = `
          <div class="consent-box">
            <div class="consent-head">
              <strong class="text-warning">अनुमति आवश्यक: ${esc(c.label)}</strong>
              <span class="text-muted">${esc(c.actionType)}</span>
            </div>
            <p class="consent-summary">${esc(c.summary)}</p>
            <div class="consent-actions">
              <button class="btn-primary" onclick="resolveConsent('${esc(c.id)}', true)">हाँ, अनुमति दें</button>
              <button class="btn-secondary" onclick="resolveConsent('${esc(c.id)}', false)">ना, रद्द करें</button>
            </div>
          </div>
        `;
      } else if (c.status === 'approved') {
        consentHtml = `<div class="consent-box"><span class="text-success" style="font-size:12px">✓ ${esc(c.resultNote || 'अनुमति स्वीकृत')}</span></div>`;
      } else {
        consentHtml = `<div class="consent-box"><span class="text-muted" style="font-size:12px">✕ ${esc(c.resultNote || 'रद्द किया गया')}</span></div>`;
      }
    }

    return `
      <div class="msg-row">
        <div class="avatar-sm">अ</div>
        <div class="bubble anamika">
          <div class="badge-row">${routePill}${scrubPill}${enginePill}</div>
          <p>${esc(m.text)}</p>
          ${consentHtml}
          <div class="msg-meta">
            <span>${esc(m.time || '')}</span>
            <button class="speak-btn" onclick="speakById('${esc(m.id)}')">🔊 सुनें</button>
          </div>
        </div>
      </div>
    `;
  }).join('');

  const scroll = document.getElementById('chat-scroll');
  scroll.scrollTop = scroll.scrollHeight;
}

function renderMemories() {
  document.querySelectorAll('#mem-filters .filter-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.cat === state.memoryFilter);
  });
  const list = document.getElementById('mem-list');
  const items = state.memoryFilter === 'सभी'
    ? state.memories
    : state.memories.filter(m => m.category === state.memoryFilter);

  if (!items.length) {
    list.innerHTML = `<div class="empty-state" style="grid-column:1/-1">इस श्रेणी में कोई मेमोरी नहीं है।</div>`;
    return;
  }
  list.innerHTML = items.map(m => `
    <div class="mem-card">
      <div>
        <div class="mem-top">
          <span class="pill cloud">${esc(m.category)}</span>
          <button style="font-size:12px; color:var(--muted)" onclick="requestDeleteMemory('${esc(m.id)}')">हटाएँ</button>
        </div>
        <p class="mem-text">${esc(m.text)}</p>
      </div>
      <label class="mem-foot">
        <span>${m.cloudAllowed ? 'क्लाउड संदर्भ: अनुमत' : 'केवल ऑन-डिवाइस'}</span>
        <input type="checkbox" ${m.cloudAllowed ? 'checked' : ''} onchange="toggleMemoryCloud('${esc(m.id)}', this.checked)" />
      </label>
    </div>
  `).join('');
}

function renderReminders() {
  const list = document.getElementById('rem-list');
  if (!state.reminders.length) {
    list.innerHTML = `<div class="empty-state">कोई रिमाइंडर नहीं है।</div>`;
    return;
  }
  list.innerHTML = state.reminders.map(r => `
    <div class="rem-item">
      <label class="rem-left">
        <input type="checkbox" style="margin-top:4px" ${r.done ? 'checked' : ''} onchange="toggleReminder('${esc(r.id)}', this.checked)" />
        <div style="min-width:0">
          <p class="rem-title ${r.done ? 'done' : ''}">${esc(r.title)}</p>
          <div class="rem-meta">${esc(r.time)} • ${esc(r.type)}</div>
        </div>
      </label>
      <button style="font-size:12px; color:var(--muted)" onclick="requestDeleteReminder('${esc(r.id)}')">हटाएँ</button>
    </div>
  `).join('');
}

function renderLogs() {
  const el = document.getElementById('log-list');
  if (!state.logs.length) {
    el.innerHTML = `<p class="text-muted" style="font-size:12px">कोई लॉग नहीं है।</p>`;
    return;
  }
  el.innerHTML = state.logs.map(l => `
    <div class="log-row">
      <div style="display:flex; gap:8px; align-items:flex-start; min-width:0">
        <span class="log-tag">${esc(l.route)}</span>
        <span style="word-break:break-word">${esc(l.text)}</span>
      </div>
      <span class="text-muted" style="flex-shrink:0">${esc(l.time)}</span>
    </div>
  `).join('');
}

// ---- Actions ----
function toggleSidebar(open) {
  document.getElementById('sidebar').classList.toggle('open', open);
  document.getElementById('backdrop').classList.toggle('hidden', !open);
}

function switchTab(tab) {
  state.activeTab = tab;
  ['chat', 'memory', 'reminders', 'privacy'].forEach(t => {
    document.getElementById('view-' + t).classList.toggle('hidden', t !== tab);
    document.getElementById('nav-' + t).classList.toggle('active', t === tab);
  });
  updateHeader();
  if (window.innerWidth <= 768) toggleSidebar(false);
}

async function setMode(mode) {
  state.settings = await api('/api/settings', { method: 'PATCH', body: JSON.stringify({ mode }) });
  renderSettings();
  loadLogs();
}

async function updateSetting(key, val) {
  state.settings = await api('/api/settings', { method: 'PATCH', body: JSON.stringify({ [key]: val }) });
  renderSettings();
  loadLogs();
}

function handleComposerKey(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    handleChatSubmit(e);
  }
}

function quickSend(text) {
  document.getElementById('chat-input').value = text;
  handleChatSubmit(new Event('submit'));
}

async function handleChatSubmit(e) {
  e.preventDefault();
  if (state.sending) return;
  const input = document.getElementById('chat-input');
  const text = input.value.trim();
  if (!text) return;

  input.value = '';
  input.style.height = 'auto';
  state.sending = true;
  document.getElementById('send-btn').disabled = true;

  try {
    const res = await api('/api/chat', { method: 'POST', body: JSON.stringify({ message: text }) });
    state.messages = res.messages;
    renderChat();
    if (state.autoSpeak && res.reply) speakText(res.reply.text);
    loadReminders();
    loadLogs();
  } catch (err) {
    alert('संदेश भेजने में समस्या: ' + err.message);
  } finally {
    state.sending = false;
    document.getElementById('send-btn').disabled = false;
  }
}

async function resolveConsent(actionId, approved) {
  await api(`/api/consent/${actionId}`, { method: 'POST', body: JSON.stringify({ approved }) });
  await Promise.all([loadMessages(), loadLogs()]);
}

function requestClearChat() {
  openModal('नई चैट शुरू करें?', 'वर्तमान बातचीत हट जाएगी, पर लोकल मेमोरी और रिमाइंडर सुरक्षित रहेंगे।', 'हाँ, साफ़ करें', async () => {
    const res = await api('/api/messages', { method: 'DELETE' });
    state.messages = res.messages;
    renderChat();
    loadLogs();
  });
}

async function addMemory(e) {
  e.preventDefault();
  const errEl = document.getElementById('mem-error');
  const category = document.getElementById('mem-category').value;
  const textEl = document.getElementById('mem-text');
  const cloudAllowed = document.getElementById('mem-cloud').checked;
  errEl.classList.add('hidden');
  try {
    await api('/api/memories', {
      method: 'POST',
      body: JSON.stringify({ category, text: textEl.value.trim(), cloudAllowed }),
    });
    textEl.value = '';
    document.getElementById('mem-cloud').checked = false;
    await Promise.all([loadMemories(), loadLogs()]);
  } catch (err) {
    errEl.textContent = err.message;
    errEl.classList.remove('hidden');
  }
}

function setMemoryFilter(cat) {
  state.memoryFilter = cat;
  renderMemories();
}

async function toggleMemoryCloud(id, cloudAllowed) {
  await api(`/api/memories/${id}`, { method: 'PATCH', body: JSON.stringify({ cloudAllowed }) });
  await Promise.all([loadMemories(), loadLogs()]);
}

function requestDeleteMemory(id) {
  const m = state.memories.find(x => x.id === id);
  if (!m) return;
  const doDel = async () => {
    await api(`/api/memories/${id}`, { method: 'DELETE' });
    await Promise.all([loadMemories(), loadLogs()]);
  };
  if (state.settings.requireConsent) {
    openModal('मेमोरी हटाएँ?', `क्या आप वाकई यह मेमोरी हटाना चाहते हैं: "${m.text}"`, 'हाँ, हटाएँ', doDel);
  } else {
    doDel();
  }
}

async function addReminder(e) {
  e.preventDefault();
  const titleEl = document.getElementById('rem-title');
  const timeEl = document.getElementById('rem-time');
  const typeEl = document.getElementById('rem-type');
  await api('/api/reminders', {
    method: 'POST',
    body: JSON.stringify({ title: titleEl.value.trim(), time: timeEl.value.trim() || 'आज', type: typeEl.value }),
  });
  titleEl.value = '';
  timeEl.value = '';
  await Promise.all([loadReminders(), loadLogs()]);
}

async function toggleReminder(id, done) {
  await api(`/api/reminders/${id}`, { method: 'PATCH', body: JSON.stringify({ done }) });
  loadReminders();
}

function requestDeleteReminder(id) {
  const r = state.reminders.find(x => x.id === id);
  if (!r) return;
  const doDel = async () => {
    await api(`/api/reminders/${id}`, { method: 'DELETE' });
    await Promise.all([loadReminders(), loadLogs()]);
  };
  if (state.settings.requireConsent) {
    openModal('रिमाइंडर हटाएँ?', `क्या आप वाकई "${r.title}" हटाना चाहते हैं?`, 'हाँ, हटाएँ', doDel);
  } else {
    doDel();
  }
}

async function clearLogs() {
  await api('/api/logs', { method: 'DELETE' });
  loadLogs();
}

async function copyPrompt() {
  const btn = document.getElementById('copy-btn');
  try {
    await navigator.clipboard.writeText(state.systemPrompt);
    btn.textContent = 'कॉपी हुआ ✓';
    setTimeout(() => (btn.textContent = 'कॉपी करें'), 1800);
  } catch {
    btn.textContent = 'मैन्युअली कॉपी करें';
  }
}

// Modal
function openModal(title, body, okText, cb) {
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-body').textContent = body;
  document.getElementById('modal-ok').textContent = okText;
  modalCb = cb;
  document.getElementById('modal').classList.remove('hidden');
}

async function closeModal(confirmed) {
  document.getElementById('modal').classList.add('hidden');
  const cb = modalCb;
  modalCb = null;
  if (confirmed && cb) await cb();
}

// Voice (STT/TTS)
function toggleAutoSpeak() {
  state.autoSpeak = !state.autoSpeak;
  localStorage.setItem('anamika_autospeak', state.autoSpeak ? '1' : '0');
  updateTtsUI();
  if (!state.autoSpeak && 'speechSynthesis' in window) window.speechSynthesis.cancel();
}

function updateTtsUI() {
  document.getElementById('tts-btn').classList.toggle('active', state.autoSpeak);
  document.getElementById('tts-label').textContent = state.autoSpeak ? 'वॉइस चालू' : 'वॉइस बंद';
}

function speakById(id) {
  const msg = state.messages.find(m => m.id === id);
  if (msg) speakText(msg.text);
}

let activeAudio = null;

async function speakText(text) {
  let clean = text.replace(/[•✓✕]/g, '').replace(/\n+/g, '. ').trim();
  if (state.settings.conciseVoice && clean.length > 260) clean = clean.slice(0, 260) + '...';
  if (!clean) return;

  if (activeAudio) {
    activeAudio.pause();
    activeAudio = null;
  }
  if ('speechSynthesis' in window) window.speechSynthesis.cancel();

  // Try Sarvam Bulbul Hindi TTS first when configured on backend
  try {
    const res = await fetch('/api/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: clean }),
    });
    if (res.ok) {
      const data = await res.json();
      if (data.audioBase64) {
        activeAudio = new Audio(`data:${data.mimeType || 'audio/wav'};base64,${data.audioBase64}`);
        await activeAudio.play();
        return;
      }
    }
  } catch {
    // Fall back to browser Web Speech API
  }

  if (!('speechSynthesis' in window)) return;
  const u = new SpeechSynthesisUtterance(clean);
  u.lang = 'hi-IN';
  window.speechSynthesis.speak(u);
}

function toggleVoiceInput() {
  const status = document.getElementById('voice-status');
  const mic = document.getElementById('mic-btn');
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    status.textContent = 'इस ब्राउज़र में वॉइस इनपुट उपलब्ध नहीं है।';
    status.classList.remove('hidden');
    setTimeout(() => status.classList.add('hidden'), 3000);
    return;
  }
  if (listening && recognition) {
    recognition.stop();
    return;
  }
  recognition = new SR();
  recognition.lang = 'hi-IN';
  recognition.onstart = () => {
    listening = true;
    mic.classList.add('listening');
    status.textContent = 'सुन रही हूँ...';
    status.classList.remove('hidden');
  };
  recognition.onresult = (ev) => {
    const t = ev.results[0][0].transcript;
    const inp = document.getElementById('chat-input');
    inp.value = (inp.value ? inp.value + ' ' : '') + t;
    inp.focus();
  };
  recognition.onerror = () => {
    status.textContent = 'आवाज़ नहीं मिली, दोबारा कोशिश करें।';
    status.classList.remove('hidden');
    setTimeout(() => status.classList.add('hidden'), 2500);
  };
  recognition.onend = () => {
    listening = false;
    mic.classList.remove('listening');
    if (status.textContent === 'सुन रही हूँ...') status.classList.add('hidden');
  };
  recognition.start();
}

document.getElementById('chat-input').addEventListener('input', function () {
  this.style.height = 'auto';
  this.style.height = Math.min(this.scrollHeight, 128) + 'px';
});

bootstrap();
