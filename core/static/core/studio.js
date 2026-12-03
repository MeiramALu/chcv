// МнемоСурет — «Үйрену», «Жасау» және киоск беттері
// Архитектура: бір бағытты ағын (Flux). View → dispatch(action) → reducer → store → render + аналитика.
(() => {
  const { $, toast, post, speak, preload, sketch, esc, createStore, track } = Mnemo;
  const D = JSON.parse($('#mnemo-data').textContent);
  const P = JSON.parse($('#mnemo-prefs').textContent);
  const SLOTS = D.slots, CARDS = D.cards, PH = D.phrases;
  const MODE = window.MNEMO_MODE, KIOSK = !!window.MNEMO_KIOSK;
  const IDLE_MS = 45000;   // киоск: әрекетсіздіктен кейін автоматты қайта бастау

  // ---------- күй (Model) ----------
  const reducer = (s, a) => {
    switch (a.type) {
      case 'PICK': {
        const sel = { ...s.sel, [a.slot]: a.card };
        const idx = SLOTS.findIndex(x => x.id === a.slot);
        const after = SLOTS.findIndex((x, i) => i > idx && !sel[x.id]);
        const any = SLOTS.findIndex(x => !sel[x.id]);
        return { ...s, sel, active: after >= 0 ? after : (any >= 0 ? any : s.active) };
      }
      case 'UNPICK': {
        const sel = { ...s.sel }; delete sel[a.slot];
        return { ...s, sel, active: SLOTS.findIndex(x => x.id === a.slot) };
      }
      case 'GO': return { ...s, active: Math.max(0, Math.min(SLOTS.length - 1, a.i)) };
      case 'CLEAR': return { sel: {}, active: 0 };
      default: return s;
    }
  };
  const store = createStore(reducer, { sel: {}, active: 0 });
  const { dispatch } = store;
  let sel = {}, active = 0;
  store.subscribe((s) => { sel = s.sel; active = s.active; });   // 1-ші: жергілікті көшірме

  let busy = false, lastError = false;
  let sess = newSess();
  function newSess() { return { start: Date.now(), cards: 0, typed: 0, fixes: 0, voice: 0, hints: 0 }; }

  const firstEmpty = () => { const i = SLOTS.findIndex(s => !sel[s.id]); return i < 0 ? SLOTS.length - 1 : i; };
  const allDone = () => SLOTS.every(s => sel[s.id]);
  const sayWord = (k) => D.word_tpl.replace('{k}', k);
  const guideSpeech = () => allDone() ? PH.all_done : D.steps[active];
  const isLocked = (i) => MODE === 'learn' && i > firstEmpty();

  // ---------- сөз (буын + бірінші әріп) ----------
  function wordHTML(card, color) {
    const txt = P.syllables ? card.syl : card.k;
    if (!P.first_letter) return esc(txt);
    return `<span class="fl" style="color:${color}">${esc(txt[0])}</span>${esc(txt.slice(1))}`;
  }

  // ---------- View: кемпірқосақ жолы ----------
  function renderRoad() {
    $('#road').innerHTML = SLOTS.map((s, i) => {
      const c = sel[s.id];
      const cls = ['slot', i === active && 'active', c && 'done', isLocked(i) && 'locked'].filter(Boolean).join(' ');
      return `<button class="${cls}" data-i="${i}" style="--c:${s.color}" aria-label="${i + 1}-қадам: ${esc(s.q)}${c ? ' — ' + esc(c.k) : ''}">
        <span class="num">${i + 1}</span><span class="mas">${s.mascot}</span>
        <span class="slot-txt"><span class="qq">${s.q}</span>
        <span class="val">${c ? `<span class="e">${c.e}</span>${esc(c.k)}` : '<span class="empty">таңдалмаған</span>'}</span></span>
        ${c ? '<span class="ok"><svg viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5"/></svg></span>' : ''}
      </button>`;
    }).join('');
    document.querySelectorAll('.slot').forEach(el => el.onclick = () => gotoStep(+el.dataset.i));
  }

  function gotoStep(i) {
    if (isLocked(i)) { track('locked', { tg: SLOTS[i].id }); toast('Алдымен алдыңғы қадамды толтыр'); speak(PH.locked); return; }
    dispatch({ type: 'GO', i });
    if (P.auto_speak) speak(guideSpeech());
  }

  function renderGuide() {
    const s = SLOTS[active];
    $('#guideMascot').textContent = allDone() ? '✅' : s.mascot;
    $('#guideText').innerHTML = allDone()
      ? 'Барлық бес қадам толтырылды. Енді <b>«Сурет салу»</b> батырмасын бас.'
      : `<b style="color:${s.color}">${active + 1}-қадам.</b> ${esc(s.rhyme)}`;
  }

  function renderCards() {
    const s = SLOTS[active];
    $('#cards').innerHTML = CARDS[s.id].map((c, j) => `
      <button class="card ${sel[s.id] === c ? 'sel' : ''}" data-j="${j}" data-track="card:${esc(c.k)}" aria-pressed="${sel[s.id] === c}" style="--c:${s.color};--cs:${s.soft}">
        ${j < 9 ? `<span class="kb" aria-hidden="true">${j + 1}</span>` : ''}
        <div class="e">${c.e}</div><div class="w">${wordHTML(c, s.color)}</div></button>`).join('');
    document.querySelectorAll('.card').forEach(el => el.onclick = () => chooseCard(+el.dataset.j));
  }

  // әрекет: карточка таңдау / алу (қайта басу — Нильсен №3: қолданушы бақылауы)
  function chooseCard(j, via = 'card') {
    const s = SLOTS[active], card = CARDS[s.id][j];
    if (!card) return;
    if (sel[s.id] === card) {
      dispatch({ type: 'UNPICK', slot: s.id });
      track('unpick', { tg: s.id, v: card.k });
      return;
    }
    if (via === 'card') sess.cards++;
    pick(s, card, via);
  }

  function pick(slot, card, via = 'card') {
    const wasEmpty = !sel[slot.id];
    dispatch({ type: 'PICK', slot: slot.id, card });
    track('pick', { tg: slot.id, v: card.k + ':' + via });
    if (MODE === 'learn' && wasEmpty) bumpStars(1);
    // алдымен таңдалған сөз, сосын келесі сұрақ (үйрену режимінде)
    if (P.auto_speak) {
      const follow = MODE === 'learn' ? guideSpeech() : (allDone() ? PH.all_done : '');
      speak([sayWord(card.k), follow]);
    }
  }

  function bumpStars(n) { const el = $('#starCount'); if (el) el.textContent = +el.textContent + n; }

  // ---------- сөйлем (core/mnemonics.py sentence_segments-пен бірдей) ----------
  function segments() {
    const seg = [], cap = (t) => t[0].toUpperCase() + t.slice(1);
    const main = [];
    if (sel.who) main.push(['who', sel.who.k]);
    if (sel.where) main.push(['where', sel.where.loc]);
    if (sel.act) main.push(['act', sel.act.k]);
    main.forEach(([id, t], i) => {
      if (i === 0) t = cap(t);
      if (i === main.length - 1) t += '.';
      seg.push({ slot: id, text: t });
    });
    const { look, style } = sel;
    if (look || style) {
      const second = look ? [['look', look.phr], [null, style ? 'суретті' : 'сурет']] : [[null, 'суретті']];
      if (style) second.push(['style', style.phr]);
      second.push([null, 'саламыз.']);
      second.forEach(([id, t], i) => seg.push({ slot: id, text: i === 0 ? cap(t) : t }));
    }
    return seg;
  }
  const sentence = () => segments().map(s => s.text).join(' ');

  function renderSentence() {
    const seg = segments();
    $('#sentence').innerHTML = seg.length
      ? seg.map(x => {
          const s = SLOTS.find(v => v.id === x.slot);
          return s ? `<span class="wd" style="background:${s.soft};border-color:${s.color}">${esc(x.text)}</span>` : `<span class="glue">${esc(x.text)}</span>`;
        }).join(' ')
      : '<span class="ph">Карточкаларды таңда — сөйлем өзі құралады</span>';
    $('#genBtn').disabled = busy || !(sel.who && sel.act);
    $('#genBtn').title = sel.who && sel.act ? '' : '«Кім?» және «Не істейді?» қадамдары міндетті';
    $('#promptEn').textContent = buildPrompt() || '—';
  }

  function buildPrompt() {
    if (!sel.who) return '';
    return [[sel.who, sel.act, sel.where].filter(Boolean).map(c => c.en).join(' '),
      sel.look?.en, sel.style?.en, "children's book illustration, bright, friendly, safe for kids, no text, no letters"]
      .filter(Boolean).join(', ');
  }

  // ---------- қатемен жазуды түсіну (сервердегі core/fuzzy.py) ----------
  let sugTimer, sugSeq = 0;
  function onType(text, fromVoice = false) {
    clearTimeout(sugTimer);
    const box = $('#suggest');
    if (!text.trim()) { box.innerHTML = ''; return; }
    sugTimer = setTimeout(async () => {
      const my = ++sugSeq;
      let items = [];
      try { items = (await (await fetch('/api/suggest/?q=' + encodeURIComponent(text))).json()).items; } catch (e) {}
      if (my !== sugSeq) return;
      renderSuggest(items, fromVoice);
    }, fromVoice ? 0 : 180);
  }

  function renderSuggest(items, fromVoice) {
    const box = $('#suggest');
    if (!items.length) {
      box.innerHTML = '<div class="sg-label">Сәйкес сөз табылмады. Басқаша жазып көр немесе карточканы таңда.</div>';
      track('not_found', { v: fromVoice ? 'voice' : 'typed' });
      if (fromVoice) speak(PH.not_found);
      return;
    }
    box.innerHTML = `<div class="sg-label">${fromVoice ? 'Танылған сөз' : 'Мүмкін, сен мына сөзді айтқың келді'}:</div>` +
      items.map((r, i) => {
        const s = SLOTS.find(v => v.id === r.slot);
        return `<button class="chip" data-i="${i}" style="border-color:${s.color};color:${s.color}">
          ${!r.exact && !fromVoice ? `<span class="typo">${esc(r.typed)}</span> →` : ''} ${r.e} ${esc(r.k)}</button>`;
      }).join('');
    box.querySelectorAll('.chip').forEach(el => el.onclick = () => {
      const r = items[+el.dataset.i];
      if (!r.exact) { sess.fixes++; track('fix', { v: r.typed + '→' + r.k }); }
      fromVoice ? sess.voice++ : sess.typed++;
      $('#typeInput').value = ''; box.innerHTML = '';
      const slot = SLOTS.find(v => v.id === r.slot);
      dispatch({ type: 'GO', i: SLOTS.indexOf(slot) });
      pick(slot, CARDS[slot.id].find(c => c.k === r.k), fromVoice ? 'voice' : 'typed');
      toast(`«${r.k}» сөзі қосылды`);
    });
  }

  // ---------- VUI: дауыстық енгізу және командалар (Web Speech API, kk-KZ) ----------
  const COMMANDS = [
    [/сурет\s*сал|салшы|сал\b/, 'generate'], [/тыңда|оқы|айт/, 'say'], [/келесі|әрі қарай|алға/, 'next'],
    [/артқа|алдыңғы|кері/, 'prev'], [/тазала|өшір/, 'clear'], [/көмек|қалай/, 'help'],
  ];
  function voiceCommand(t) {
    const s = t.toLowerCase().trim();
    const hit = COMMANDS.find(([re]) => re.test(s));
    if (!hit || s.split(/\s+/).length > 4) return false;   // қысқа ғана команда; ұзын сөз — карточка іздеу
    const cmd = hit[1];
    track('command', { v: cmd });
    ({
      generate: generate,
      say: () => { const x = sentence(); speak(x || guideSpeech()); },
      next: () => gotoStep(Math.min(SLOTS.length - 1, active + 1)),
      prev: () => gotoStep(Math.max(0, active - 1)),
      clear: clearAll,
      help: () => { sess.hints++; speak(guideSpeech()); },
    })[cmd]();
    toast('Команда: ' + t);
    return true;
  }

  function initMic() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    const btn = $('#micBtn');
    if (!SR) { btn.onclick = () => toast('Браузер дауыстық енгізуді қолдамайды (Chrome ұсынылады)'); return; }
    const rec = new SR(); rec.lang = 'kk-KZ'; rec.interimResults = false;
    rec.onresult = (e) => {
      const t = e.results[0][0].transcript;
      if (voiceCommand(t)) return;
      $('#typeInput').value = t; onType(t, true);
    };
    rec.onend = () => btn.classList.remove('rec');
    rec.onerror = () => { btn.classList.remove('rec'); toast('Дауыс танылмады, қайталап көр'); };
    btn.onclick = () => { Mnemo.stop(); btn.classList.add('rec'); try { rec.start(); } catch (e) {} };
  }

  // ---------- сурет генерациясы (сервер арқылы) ----------
  async function generate() {
    if (busy || !(sel.who && sel.act)) return;
    busy = true; lastError = false; renderSentence();
    const r = $('#result');
    r.innerHTML = '<div class="loader" role="status"><div class="bar"></div>Сурет салынып жатыр… (кейде 1 минутқа дейін)</div>';
    const text = sentence();
    speak([text, PH.drawing]);
    track('generate', { v: text.slice(0, 100) });
    const selection = Object.fromEntries(Object.entries(sel).map(([k, c]) => [k, c.k]));
    const stats = { ...sess, seconds: Math.round((Date.now() - sess.start) / 1000) };
    try {
      const res = await post('/api/generate/', { selection, stats, mode: MODE });
      r.innerHTML = '';
      if (res.ok) {
        const img = new Image(); img.alt = res.sentence; img.src = res.image; r.appendChild(img);
        speak(PH.ready);
      } else {
        r.appendChild(sketch(res.emojis, sel.look ? SLOTS[3].soft : '#EEF0FA'));
        r.insertAdjacentHTML('beforeend', '<span class="badge-off">Офлайн эскиз</span>');
        speak(PH.offline);
      }
      track('generate_ok', { v: res.ok ? 'image' : 'sketch' });
      $('#starCount').textContent = res.stars;
      toast(`Сурет галереяға сақталды (+${res.gained} ұпай)`);
      sess = newSess();
    } catch (e) {
      lastError = true;
      track('generate_fail', { v: String(e.message).slice(0, 80) });
      r.innerHTML = `<div class="result-empty" role="alert">Қате шықты: ${esc(e.message)}<br><button class="btn" id="retryBtn">Қайталау</button></div>`;
      $('#retryBtn').onclick = () => { track('retry'); generate(); };
      toast('Сервер қатесі: ' + e.message);
    } finally {
      busy = false; renderSentence();
    }
  }

  function clearAll() {
    track('clear');
    dispatch({ type: 'CLEAR' });
    $('#result').innerHTML = '<div class="result-empty">Нәтиже осы жерде көрсетіледі</div>';
  }

  function renderAll() { renderRoad(); renderGuide(); renderCards(); renderSentence(); }
  store.subscribe(renderAll);               // 2-ші: View әр action-нан кейін қайта салынады

  // ---------- NUI: пернетақта (тәжірибелі қолданушыға жылдам жол) ----------
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const typing = !!e.target.matches?.('input, textarea, select');
    if (e.key === 'Escape') { if (typing) e.target.blur(); else { clearAll(); track('key', { v: 'Esc' }); } return; }
    if (typing) return;
    if (scan.on && (e.key === ' ' || e.key === 'Spacebar')) { e.preventDefault(); scan.choose(); return; }
    if (/^[1-9]$/.test(e.key)) { track('key', { v: e.key }); chooseCard(+e.key - 1, 'key'); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); gotoStep(active + 1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); gotoStep(active - 1); }
    else if (e.key === 'Enter' && !e.target.closest?.('button')) { track('key', { v: 'Enter' }); generate(); }
    else if (e.key.toLowerCase() === 's' || e.key.toLowerCase() === 'ы') { speak(sentence() || guideSpeech()); }
  });

  // ---------- бір түймемен енгізу (switch scanning): моторикасы шектеулі балаларға ----------
  // Карточкалар кезекпен жарқырайды; бос орын пернесі (немесе үлкен «Таңдау» батырмасы) таңдайды.
  const scan = (() => {
    let on = false, idx = 0, timer = null;
    const cards = () => [...document.querySelectorAll('.card')];
    const mark = () => cards().forEach((c, i) => c.classList.toggle('scanning', on && i === idx));
    function tick() { idx = (idx + 1) % cards().length; mark(); }
    return {
      get on() { return on; },
      toggle() {
        on = !on; idx = -1; clearInterval(timer);
        const b = $('#scanBtn'); b.setAttribute('aria-pressed', on); b.classList.toggle('primary', on);
        track('scan', { v: on ? 'on' : 'off' });
        if (on) { timer = setInterval(tick, 1400); tick(); toast('Сканерлеу: бос орын пернесімен таңда'); } else mark();
      },
      choose() { const c = cards()[idx]; if (c) { track('scan', { v: 'choose' }); chooseCard(idx, 'scan'); idx = -1; } },
      refresh: mark,
    };
  })();
  store.subscribe(() => scan.refresh());

  // ---------- киоск: әрекетсіздіктен кейін автоматты қайта бастау ----------
  function initKiosk() {
    let timer;
    const reset = () => { clearTimeout(timer); timer = setTimeout(idle, IDLE_MS); };
    const idle = () => {
      if (!Object.keys(sel).length || busy) return reset();
      track('idle'); Mnemo.flush(); clearAll(); sess = newSess();
      toast('Жаңа оқушы үшін экран тазартылды'); reset();
    };
    ['pointerdown', 'keydown', 'pointermove'].forEach(ev => document.addEventListener(ev, reset, { passive: true }));
    reset();
    const rb = $('#restartBtn'); if (rb) rb.onclick = () => { clearAll(); sess = newSess(); };
  }

  // ---------- іске қосу ----------
  $('#genBtn').onclick = generate;
  $('#sayBtn').onclick = () => { const t = sentence(); t ? speak(t) : speak(guideSpeech()); };
  $('#guideSay').onclick = () => { sess.hints++; track('hint'); speak(guideSpeech()); };
  $('#clearBtn').onclick = clearAll;
  $('#scanBtn').onclick = () => scan.toggle();
  $('#typeInput').oninput = (e) => onType(e.target.value);
  initMic();
  if (KIOSK) initKiosk();
  renderAll();
  preload([...D.steps, PH.all_done, PH.drawing, PH.ready]);
  // браузер дыбысты тек қолданушы әрекетінен кейін ғана ойнатады
  if (MODE === 'learn' && P.auto_speak) document.addEventListener('pointerdown', (e) => {
    if (!e.target.closest('button, input, a, select')) speak([PH.welcome, D.steps[0]]);
  }, { once: true });
})();
