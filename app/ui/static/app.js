import { gsap, reducedMotion } from '/static/fx.js';
import { Mic, Player, LatencyClock, percentile } from '/static/audio.js';
import { Stage } from '/static/stage.js';

const $ = (id) => document.getElementById(id);
const STEPS = ['DISCLOSURE', 'IDENTITY', 'DISCOVERY', 'CORRECTION', 'TEACH_BACK', 'CLOSE'];
const OUTCOME_VAR = { CONFIRMED: '--good', CONFUSED: '--confused', HUMAN_REVIEW: '--human', POSSIBLE_DISPUTE: '--dispute' };
const OUTCOME_WORDS = {
  CONFIRMED: 'Understood', CONFUSED: 'Confused', HUMAN_REVIEW: 'Human review',
  POSSIBLE_DISPUTE: 'Possible dispute', REFUSED: 'Refused', UNREACHED: 'Unreached',
};
const fmt = (n) => (n == null ? '—' : Number(n).toLocaleString('en-IN'));
const isHindi = (t) => /[ऀ-ॿ]/.test(t || '');

const S = {
  cfg: null, people: [], filter: 'all', selected: null, backend: 'mock', clockKind: 'browser',
  ws: null, mic: null, player: null, clock: null, micLevel: 0,
  browserLat: [], serverLat: [], barges: 0, tools: 0, t0: 0, timer: null, caption: null,
  lastResult: null, knownCases: new Set(),
};
const stage = new Stage($('orb'));

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null) continue;
    if (k === 'class') n.className = v; else if (k === 'text') n.textContent = v; else n.setAttribute(k, v);
  }
  for (const k of kids) if (k != null) n.append(k);
  return n;
}
const outcome = (o) => el('span', { class: 'oc', 'data-oc': o, text: OUTCOME_WORDS[o] || o || '—' });
const quote = (q) => el('blockquote', { lang: isHindi(q) ? 'hi' : null, class: isHindi(q) ? 'deva' : null, text: q });

// ================================================================== boot
async function init() {
  const [cfg, pol] = await Promise.all([fetch('/api/config').then((r) => r.json()), fetch('/api/policies').then((r) => r.json())]);
  S.cfg = cfg;
  S.people = pol.policies;
  S.backend = cfg.default_backend;
  setupSegments();
  setupPacing(cfg.silence_ms);
  renderPeople();
  select(S.people.find((p) => p.age >= 60)?.policy_id || S.people[0]?.policy_id, false);
  renderLatency();
  await Promise.all([loadRecent(), loadLedger(true)]);
  setInterval(() => loadLedger(false), 5000);
  setInterval(() => { $('clock').textContent = new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' }); }, 1000);
  wireKeys();
  intro();
  requestAnimationFrame(levelsLoop);
}

function intro() {
  if (reducedMotion) return;
  const tl = gsap.timeline({ defaults: { ease: 'power3.out' } });
  tl.from('.mast > *', { y: -14, opacity: 0, stagger: 0.06, duration: 0.6 })
    .from('.eyebrow', { opacity: 0, x: -10, stagger: 0.08, duration: 0.5 }, '-=0.3')
    .from('.person', { opacity: 0, y: 16, stagger: 0.035, duration: 0.5 }, '-=0.4')
    .from('.who-name, .timer', { opacity: 0, y: 20, duration: 0.7 }, '-=0.6')
    .from('.rail li', { opacity: 0, y: 8, stagger: 0.05, duration: 0.4 }, '-=0.5')
    .from('.readout-n b', { opacity: 0, y: 30, duration: 0.8 }, '-=0.6')
    .from('.call', { scale: 0.85, opacity: 0, duration: 0.6, ease: 'back.out(2)' }, '-=0.5');
}

// ================================================================== dossier
function setupSegments() {
  for (const b of document.querySelectorAll('.seg [data-b]')) {
    if (!S.cfg.backends[b.dataset.b]) { b.disabled = true; b.title = 'Needs GEMINI_API_KEY (or Vertex AI settings) in .env'; }
    b.setAttribute('aria-checked', String(b.dataset.b === S.backend));
    b.onclick = () => {
      if (S.ws) return;
      S.backend = b.dataset.b;
      document.querySelectorAll('.seg [data-b]').forEach((x) => x.setAttribute('aria-checked', String(x === b)));
      agentTag();
    };
  }
  for (const b of document.querySelectorAll('.seg [data-c]')) {
    b.onclick = () => {
      S.clockKind = b.dataset.c;
      document.querySelectorAll('.seg [data-c]').forEach((x) => x.setAttribute('aria-checked', String(x === b)));
      renderLatency(true);
    };
  }
  agentTag();
  for (const c of document.querySelectorAll('.chip')) {
    c.onclick = () => {
      S.filter = c.dataset.f;
      document.querySelectorAll('.chip').forEach((x) => x.classList.toggle('on', x === c));
      renderPeople(true);
    };
  }
}

function agentTag(name = S.backend, mock = name === 'mock') {
  const t = $('agent-tag');
  t.className = `tag ${mock ? 'warn' : 'live'}`;
  t.textContent = mock ? 'Mock agent · numbers not real'
    : name === 'adk_live' ? 'Gemini Live · ConsentIQ voice agent' : 'Gemini Live · stand-in agent';
}

function setupPacing(ms) {
  const r = $('silence');
  const paint = () => {
    $('silence-v').textContent = r.value;
    r.style.setProperty('--fill', `${((r.value - r.min) / (r.max - r.min)) * 100}%`);
  };
  r.value = ms;
  r.oninput = paint;
  paint();
}

function visiblePeople() {
  const f = S.filter;
  return S.people.filter((p) => f === 'all' || (/^\d+$/.test(f) ? p.age >= Number(f) : p.product_type === f));
}

function renderPeople(animate) {
  const list = $('people');
  list.replaceChildren(...visiblePeople().map((p) => {
    const more = el('div', { class: 'person-more' }, el('dl', {},
      el('dt', { text: 'Policy' }), el('dd', { class: 'mono', text: p.policy_id }),
      el('dt', { text: 'Premium' }), el('dd', { class: 'mono', text: `₹${fmt(p.premium_inr)}` }),
      el('dt', { text: 'Sold' }), el('dd', { class: 'mono', text: p.sale_date }),
      el('dt', { text: 'Speaks' }), el('dd', { text: p.language })));
    const card = el('button', { class: 'person', 'aria-pressed': String(p.policy_id === S.selected), 'data-id': p.policy_id },
      el('span', { class: 'person-name', text: p.customer_name }),
      el('span', { class: 'person-age', text: p.age }),
      el('span', { class: 'person-meta', text: `${p.product_name} · ${p.language}` }),
      p.age >= 75 ? el('span', { class: 'person-flag', text: 'senior · slow pacing advised' }) : null,
      more);
    card.onclick = () => select(p.policy_id, true);
    tilt(card);
    return el('li', {}, card);
  }));
  const open = list.querySelector('[aria-pressed="true"] .person-more');
  if (open) open.style.height = 'auto';
  if (animate) gsap.from(list.querySelectorAll('.person'), { opacity: 0, x: -14, stagger: 0.03, duration: 0.35, ease: 'power2.out' });
}

function tilt(card) {
  if (reducedMotion || !gsap.quickTo) return;
  const rx = gsap.quickTo(card, 'rotationX', { duration: 0.4 }), ry = gsap.quickTo(card, 'rotationY', { duration: 0.4 });
  gsap.set(card, { transformPerspective: 600 });
  card.addEventListener('pointermove', (e) => {
    const b = card.getBoundingClientRect();
    ry(((e.clientX - b.left) / b.width - 0.5) * 8);
    rx(-((e.clientY - b.top) / b.height - 0.5) * 8);
  });
  card.addEventListener('pointerleave', () => { rx(0); ry(0); });
}

function select(id, animate) {
  if (S.ws || !id) return;
  S.selected = id;
  const p = S.people.find((x) => x.policy_id === id);
  for (const c of document.querySelectorAll('.person')) {
    const on = c.dataset.id === id;
    const more = c.querySelector('.person-more');
    if (on !== (c.getAttribute('aria-pressed') === 'true') || !animate) {
      c.setAttribute('aria-pressed', String(on));
      if (animate) gsap.to(more, { height: on ? 'auto' : 0, duration: 0.45, ease: 'power3.inOut' });
      else more.style.height = on ? 'auto' : '0';
    }
  }
  if (p?.age >= 75 && Number($('silence').value) < 1500) { $('silence').value = 1600; $('silence').oninput(); }
  setWho(p, animate);
}

function setWho(p, animate) {
  const name = $('who').querySelector('.who-name'), meta = $('who').querySelector('.who-meta');
  const apply = () => {
    name.textContent = p.customer_name;
    meta.textContent = `${p.age} yrs · ${p.product_name} · ${p.language} · sold ${p.sale_date}`;
  };
  if (!animate) return apply();
  gsap.timeline().to([name, meta], { opacity: 0, y: -10, duration: 0.18 }).call(apply)
    .fromTo([name, meta], { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.45, stagger: 0.05, ease: 'power3.out' });
}

// ================================================================== call
async function toggleCall() {
  if (S.ws) return hangup();
  if (!S.selected) return;
  resetCall();
  const btn = $('call');
  btn.disabled = true;
  try {
    S.player = new Player(24000);
    S.clock = new LatencyClock();
    S.mic = new Mic((buf) => { if (S.ws?.readyState === 1) S.ws.send(buf); }, (db) => {
      S.clock.onMicFrame(db);
      S.micLevel = Math.max(0, Math.min(1, (db + 58) / 42));
    });
    await S.mic.start();
  } catch (e) {
    caption('sys', `Microphone unavailable — ${e.message}`, true);
    btn.disabled = false;
    return;
  }
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  S.ws = new WebSocket(`${proto}://${location.host}/ws/call`);
  S.ws.binaryType = 'arraybuffer';
  S.ws.onopen = () => S.ws.send(JSON.stringify({ type: 'start', policy_id: S.selected, backend: S.backend,
    silence_ms: Number($('silence').value) }));
  S.ws.onmessage = (e) => (typeof e.data === 'string' ? onEvent(JSON.parse(e.data)) : onAudio(e.data));
  S.ws.onclose = endCall;
  setCallButton(true);
  btn.disabled = false;
}

function setCallButton(on) {
  const b = $('call');
  b.classList.toggle('on', on);
  b.querySelector('.call-label').textContent = on ? 'End call' : 'Place call';
  gsap.fromTo(b, { scale: 0.94 }, { scale: 1, duration: 0.5, ease: 'back.out(3)' });
  document.querySelectorAll('.person, .chip, .seg [data-b]').forEach((x) => { x.style.pointerEvents = on ? 'none' : ''; });
  gsap.to('.dossier .people, .dossier .filters, .dossier .setup', { opacity: on ? 0.45 : 1, duration: 0.4 });
}

function onAudio(buf) {
  if (S.player?.speaking) S.clock?.cancel(); // continuation of the agent's current turn
  const ms = S.clock?.onAgentAudio();
  if (ms != null) {
    S.browserLat.push(ms);
    renderLatency();
    S.ws?.send(JSON.stringify({ type: 'client_latency', latency_ms: S.browserLat }));
  }
  S.player?.play(buf);
}

function onEvent(m) {
  switch (m.type) {
    case 'ready': {
      agentTag(m.backend === 'mock' ? 'mock' : m.backend === 'adk_live' ? 'adk_live' : 'gemini_live', m.mock);
      caption('sys', m.mock ? 'connected · mock agent — tone voice, scripted outcome'
        : m.backend === 'adk_live' ? 'connected · ConsentIQ voice agent (Gemini Live)' : 'connected · Gemini Live', true);
      S.t0 = performance.now();
      $('timer').classList.add('on');
      S.timer = setInterval(() => {
        const s = Math.floor((performance.now() - S.t0) / 1000);
        $('timer').textContent = `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
      }, 250);
      stage.live(true);
      break;
    }
    case 'model': caption('sys', `model · ${m.model}`, true); break;
    case 'state': setStep(m.state); break;
    case 'transcript': transcript(m.role, m.text, m.final); break;
    case 'interrupted':
      S.player?.flush();
      stage.interrupt();
      $('barges').textContent = ++S.barges;
      gsap.fromTo('#barges', { color: '#ffb347' }, { color: '#ece6da', duration: 1.2 });
      caption('sys', 'barge-in · agent yields', true);
      break;
    case 'tool': ticker(m.name, m.args); break;
    case 'turn': S.serverLat.push(m.latency_ms); renderLatency(); break;
    case 'usage': $('tok-in').textContent = fmt(m.tokens_in); $('tok-out').textContent = fmt(m.tokens_out); break;
    case 'result': showVerdict(m); break;
    case 'error': caption('sys', `error · ${m.message}`, true); break;
  }
}

function hangup() {
  if (S.ws?.readyState === 1) S.ws.send(JSON.stringify({ type: 'hangup' }));
  $('call').disabled = true;
}

function endCall() {
  S.mic?.stop(); S.mic = null;
  const p = S.player; S.player = null;
  setTimeout(() => p?.close(), 400);
  S.ws = null;
  S.micLevel = 0;
  clearInterval(S.timer);
  $('timer').classList.remove('on');
  $('call').disabled = false;
  setCallButton(false);
  stage.live(false);
  loadRecent(); loadLedger(false);
}

function resetCall() {
  Object.assign(S, { browserLat: [], serverLat: [], barges: 0, tools: 0, caption: null, lastResult: null });
  $('captions').replaceChildren();
  $('transcript-list').replaceChildren();
  $('ticker').replaceChildren();
  for (const id of ['tok-in', 'tok-out']) $(id).textContent = '—';
  $('barges').textContent = '0'; $('ntools').textContent = '0';
  $('timer').textContent = '00:00';
  hideVerdict(true);
  stage.tint(null);
  setStep(null);
  renderLatency();
}

// ---------------- steps rail
function setStep(s) {
  const idx = STEPS.indexOf(s);
  [...$('rail').querySelectorAll('li')].forEach((li, i) => { li.className = i === idx ? 'now' : i < idx ? 'done' : ''; });
  gsap.to('#rail-fill', { scaleX: idx < 0 ? 0 : (idx + 0.5) / STEPS.length, duration: 0.9, ease: 'power3.inOut' });
  const now = $('rail').querySelector('.now');
  if (now) gsap.fromTo(now, { y: 6, opacity: 0.4 }, { y: 0, opacity: 1, duration: 0.5, ease: 'power2.out' });
}

// ---------------- captions (cinematic) + transcript
function caption(role, text, final) {
  const box = $('captions');
  box.querySelector('.hint')?.remove();
  const node = el('p', { class: `cap ${role}`, lang: isHindi(text) ? 'hi' : null });
  if (role !== 'sys') node.append(el('span', { class: 'who-l', text: role === 'agent' ? 'Agent' : 'Customer' }));
  const body = el('span', { text });
  node.append(body);
  box.append(node);
  const caps = [...box.querySelectorAll('.cap')];
  caps.slice(0, -1).forEach((c) => c.classList.add('old'));
  caps.slice(0, -3).forEach((c) => gsap.to(c, { opacity: 0, height: 0, margin: 0, duration: 0.4, onComplete: () => c.remove() }));
  gsap.from(node, { y: 22, opacity: 0, duration: 0.55, ease: 'power3.out' });
  if (role !== 'sys') S.caption = final ? null : { role, node, body };
  return node;
}

function transcript(role, text, final) {
  const cur = S.caption;
  if (cur && cur.role === role) {
    if (text && !final) cur.body.textContent += text;
    if (final) {
      if (text && role === 'customer') cur.body.textContent = text;
      logLine(role, cur.body.textContent);
      S.caption = null;
    }
    if (isHindi(cur.body.textContent)) cur.node.lang = 'hi';
    return;
  }
  if (cur) { logLine(cur.role, cur.body.textContent); S.caption = null; }
  if (!text) return;
  caption(role, text, final);
  if (final) logLine(role, text);
}

function logLine(role, text) {
  if (!text) return;
  $('transcript-list').append(el('li', { class: role, lang: isHindi(text) ? 'hi' : null },
    el('span', { text: `${role} · ${$('timer').textContent}` }), text));
}

function ticker(name, args) {
  $('ntools').textContent = ++S.tools;
  const vals = Object.values(args || {}).map((v) => String(v).slice(0, 28)).join(', ');
  const line = el('span', {}, '→ ', el('b', { text: name }), `(${vals})`);
  const box = $('ticker');
  box.append(line);
  while (box.children.length > 4) box.firstElementChild.remove();
  gsap.from(line, { x: 24, opacity: 0, duration: 0.4, ease: 'power2.out' });
}

// ---------------- verdict
function showVerdict(m) {
  const r = m.result;
  S.lastResult = m;
  const v = $('verdict'), stamp = $('verdict-stamp');
  stamp.textContent = OUTCOME_WORDS[r.outcome] || r.outcome;
  stamp.style.setProperty('--c', `var(${OUTCOME_VAR[r.outcome] || '--neutral'})`);
  const meta = $('verdict-meta');
  const kv = (k, val) => el('div', {}, el('dt', { text: k }), el('dd', { text: val }));
  meta.replaceChildren(
    kv('rules', r.rule_ids?.length ? r.rule_ids.join(' · ') : 'none fired'),
    kv('turns', String(Math.max(S.browserLat.length, S.serverLat.length))),
    kv('p50', `${fmt(percentile(S.browserLat.length ? S.browserLat : S.serverLat, 0.5))} ms`),
    kv('case', m.case || 'none opened'),
    r.mock ? kv('source', 'MOCK — scripted') : kv('agent', r.model || r.backend));
  $('verdict-quotes').replaceChildren(...(r.quotes || []).slice(0, 3).map(quote));
  $('verdict-case').hidden = !m.case;
  v.hidden = false;
  stage.tint(OUTCOME_VAR[r.outcome] || '--neutral');
  gsap.timeline()
    .fromTo(v, { opacity: 0 }, { opacity: 1, duration: 0.35 })
    .fromTo(stamp, { scale: 2.6, opacity: 0, rotation: -14 }, { scale: 1, opacity: 1, rotation: -4, duration: 0.42, ease: 'power4.in' })
    .to('.stage', { x: 4, duration: 0.05, yoyo: true, repeat: 3, ease: 'none', clearProps: 'x' })
    .from(meta.children, { opacity: 0, y: 8, stagger: 0.06, duration: 0.3 }, '-=0.05')
    .from('#verdict-quotes blockquote', { opacity: 0, y: 14, stagger: 0.12, duration: 0.5, ease: 'power2.out' }, '-=0.1')
    .from('.verdict-actions', { opacity: 0, duration: 0.3 });
}

function hideVerdict(instant) {
  const v = $('verdict');
  if (v.hidden) return;
  if (instant) { v.hidden = true; return; }
  gsap.to(v, { opacity: 0, duration: 0.3, onComplete: () => { v.hidden = true; } });
  stage.tint(null);
}

// ================================================================== instruments
function levelsLoop() {
  const a = S.player ? S.player.level() : 0, c = S.ws ? S.micLevel : 0;
  stage.setLevels(a, c);
  $('lvl-agent').style.setProperty('--l', a.toFixed(3));
  $('lvl-cust').style.setProperty('--l', c.toFixed(3));
  requestAnimationFrame(levelsLoop);
}

const shown = { p50: 0 };
function renderLatency(redraw) {
  const xs = S.clockKind === 'browser' ? S.browserLat : S.serverLat;
  const p50 = percentile(xs, 0.5);
  $('p50').classList.toggle('dim', p50 == null);
  if (p50 == null) $('p50').textContent = '—';
  else gsap.to(shown, { p50, duration: 0.8, ease: 'power2.out', onUpdate: () => { $('p50').textContent = fmt(Math.round(shown.p50)); } });
  $('p95').textContent = fmt(percentile(xs, 0.95));
  $('nturns').textContent = Math.max(S.browserLat.length, S.serverLat.length);
  seismo(xs, redraw);
}

function seismo(values, redraw) {
  const host = $('seismo');
  const W = host.clientWidth || 300, H = host.clientHeight || 150, pad = { l: 34, r: 2, t: 8, b: 16 };
  const NS = 'http://www.w3.org/2000/svg';
  const mk = (tag, a) => { const n = document.createElementNS(NS, tag); for (const k in a) n.setAttribute(k, a[k]); return n; };
  const top = Math.max(1000, Math.ceil(Math.max(0, ...values) / 500) * 500);
  const y = (v) => pad.t + (H - pad.t - pad.b) * (1 - v / top);
  const svg = mk('svg', { viewBox: `0 0 ${W} ${H}` });
  for (const v of [0, top / 2, top]) {
    svg.append(mk('line', { x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v), class: 'axis' }));
    const t = mk('text', { x: pad.l - 6, y: y(v) + 3, 'text-anchor': 'end' }); t.textContent = fmt(v); svg.append(t);
  }
  if (!values.length) {
    const t = mk('text', { x: (W + pad.l) / 2, y: H / 2, 'text-anchor': 'middle' });
    t.textContent = 'waiting for the first reply'; svg.append(t);
  }
  const slot = (W - pad.l - pad.r) / Math.max(values.length, 12);
  const bw = Math.max(3, Math.min(14, slot - 3));
  const bars = [];
  values.forEach((v, i) => {
    const x = pad.l + i * slot + (slot - bw) / 2, h = Math.max(1, y(0) - y(v)), r = Math.min(3, bw / 2, h);
    const d = `M${x},${y(0)} V${y(0) - h + r} Q${x},${y(0) - h} ${x + r},${y(0) - h} H${x + bw - r} Q${x + bw},${y(0) - h} ${x + bw},${y(0) - h + r} V${y(0)} Z`;
    const bar = mk('path', { d, class: `bar${i === values.length - 1 ? ' hot' : ''}` });
    const hit = mk('rect', { x: pad.l + i * slot, y: pad.t, width: slot, height: H - pad.t - pad.b, class: 'hit' });
    hit.addEventListener('pointermove', (e) => tip(e, `turn ${i + 1} · ${fmt(S.browserLat[i])} ms browser · ${fmt(S.serverLat[i])} ms bridge`));
    hit.addEventListener('pointerleave', () => { $('tip').hidden = true; });
    svg.append(bar, hit);
    bars.push(bar);
  });
  host.replaceChildren(svg);
  const fresh = redraw ? bars : bars.slice(-1);
  gsap.from(fresh, { scaleY: 0, transformOrigin: '50% 100%', duration: 0.6, stagger: 0.03, ease: 'back.out(1.6)' });
}

function tip(e, text) {
  const t = $('tip');
  t.textContent = text; t.hidden = false;
  t.style.left = `${Math.min(e.clientX + 12, innerWidth - t.offsetWidth - 8)}px`;
  t.style.top = `${e.clientY - 30}px`;
}

async function loadRecent() {
  const data = await fetch('/api/calls?limit=6').then((r) => r.json());
  const names = Object.fromEntries(S.people.map((p) => [p.policy_id, p.customer_name]));
  const list = $('recent');
  if (!data.web_calls.length) { list.replaceChildren(el('li', { class: 'empty', text: 'No calls yet.' })); return; }
  list.replaceChildren(...data.web_calls.map((c) => {
    const lat = c.client_latency_ms?.length ? c.client_latency_ms : c.latency_ms || [];
    const when = (c.saved_at || '').replace(/^\d{4}(\d\d)(\d\d)_(\d\d)(\d\d).*/, '$2/$1 $3:$4');
    return el('li', {},
      el('span', { class: 'r-name', text: names[c.policy_id] || c.policy_id }),
      el('span', { class: 'r-lat', text: `${fmt(percentile(lat, 0.5))} ms` }),
      el('span', { class: 'r-meta' }, outcome(c.outcome), ` · ${when} · ${c.mock ? 'mock' : c.model || c.backend}`));
  }));
}

// ================================================================== ledger
async function loadLedger(first) {
  const data = await fetch('/api/cases').then((r) => r.json());
  $('ledger-count').textContent = data.cases.filter((c) => c.status !== 'decided').length;
  const fresh = [];
  for (const col of document.querySelectorAll('.col')) {
    const cases = data.cases.filter((c) => c.status === col.dataset.col);
    col.querySelector('[data-n]').textContent = String(cases.length).padStart(2, '0');
    const ol = col.querySelector('ol');
    ol.replaceChildren(...(cases.length ? cases.map((c) => {
      const card = el('button', { class: 'case', 'data-oc': c.outcome, style: `--c: var(${OUTCOME_VAR[c.outcome] || '--neutral'})` },
        el('span', { class: 'case-top' }, el('span', { text: c.case_id }), outcome(c.outcome)),
        el('span', { class: 'case-name', text: `${c.customer_name ?? c.policy_id}${c.age ? `, ${c.age}` : ''}` }),
        c.quotes?.[0] ? el('span', { class: `case-q${isHindi(c.quotes[0]) ? ' deva' : ''}`, text: `“${c.quotes[0]}”` }) : null,
        el('span', { class: 'case-rules' }, ...(c.rule_ids || []).map((r) => el('span', { text: r })),
          c.dispute_confirmed ? el('span', { class: 'agree', text: 'checks agree' }) : null));
      card.onclick = () => openCase(c.case_id);
      if (!S.knownCases.has(c.case_id)) { S.knownCases.add(c.case_id); if (!first) fresh.push(card); }
      return el('li', {}, card);
    }) : [el('li', { class: 'empty', text: 'Nothing here.' })]));
  }
  if (first) gsap.from('.case', { opacity: 0, y: 18, stagger: 0.05, duration: 0.5, ease: 'power2.out' });
  if (fresh.length) gsap.fromTo(fresh, { backgroundColor: '#2a2414', y: -10, opacity: 0 }, { backgroundColor: '#101215', y: 0, opacity: 1, duration: 1.2, ease: 'power2.out', clearProps: 'backgroundColor' });
}

async function openCase(id) {
  const c = await fetch(`/api/cases/${id}`).then((r) => r.json());
  const row = (k, v) => [el('dt', { text: k }), el('dd', { text: v ?? '—' })];
  const pcc = c.call?.post_call_check;
  $('sheet-body').replaceChildren(
    outcome(c.outcome),
    el('h2', { id: 'sheet-h', text: `${c.customer_name}, ${c.age}` }),
    el('p', { class: 'sub', text: `${c.case_id} · ${c.campaign_id} · ${c.policy_id}` }),
    el('h3', { text: 'In their words' }),
    ...((c.quotes || []).length ? c.quotes.map(quote) : [el('p', { class: 'empty', text: 'No quotes captured.' })]),
    el('dl', {},
      ...row('Product', `${c.product_name} · ₹${fmt(c.premium_inr)}`),
      ...row('Rules fired', (c.rule_ids || []).join(', ') || 'none'),
      ...row('Post-call check', pcc ? (pcc.agrees ? 'agrees with the live capture' : 'does not agree') : 'not run'),
      ...row('RM / branch', `${c.rm_id} / ${c.branch_id}`),
      ...row('Status', `${c.status}${c.decision ? ` · ${c.decision} by ${c.approver}` : ''}`)),
    el('h3', { text: `Audit trail · ${c.audit_trail.length}` }),
    el('ol', { class: 'trail' }, ...c.audit_trail.map((a) => el('li', {}, el('span', { text: `${a.ts} · ${a.actor}` }), a.action))),
    el('p', { class: 'fine', text: 'Decide in the Planner: open_case → approve_case (refund_review / re_explain_call / no_action).' }),
  );
  const sheet = $('sheet'), scrim = $('scrim');
  sheet.hidden = false; scrim.hidden = false;
  gsap.fromTo(sheet, { xPercent: 100 }, { xPercent: 0, duration: 0.55, ease: 'expo.out' });
  gsap.fromTo(scrim, { opacity: 0 }, { opacity: 1, duration: 0.3 });
  gsap.from('#sheet-body > *', { opacity: 0, x: 24, stagger: 0.04, duration: 0.45, delay: 0.1, ease: 'power2.out' });
  $('sheet-x').focus();
}

function closeCase() {
  const sheet = $('sheet'), scrim = $('scrim');
  if (sheet.hidden) return;
  gsap.to(sheet, { xPercent: 100, duration: 0.4, ease: 'power3.in', onComplete: () => { sheet.hidden = true; } });
  gsap.to(scrim, { opacity: 0, duration: 0.3, onComplete: () => { scrim.hidden = true; } });
}

// ================================================================== wiring
function wireKeys() {
  $('call').onclick = toggleCall;
  $('transcript-btn').onclick = () => toggleTranscript();
  $('transcript-close').onclick = () => toggleTranscript(false);
  $('verdict-close').onclick = () => hideVerdict();
  $('verdict-case').onclick = () => { hideVerdict(); if (S.lastResult?.case) openCase(S.lastResult.case); };
  $('sheet-x').onclick = closeCase;
  $('scrim').onclick = closeCase;
  addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { closeCase(); toggleTranscript(false); }
    if (e.code === 'Space' && !['INPUT', 'BUTTON', 'SELECT', 'TEXTAREA'].includes(document.activeElement?.tagName)) {
      e.preventDefault(); toggleCall();
    }
  });
}

function toggleTranscript(force) {
  const t = $('transcript'), b = $('transcript-btn');
  const open = force ?? t.hidden;
  if (open === !t.hidden) return;
  b.setAttribute('aria-expanded', String(open));
  if (open) {
    t.hidden = false;
    gsap.fromTo(t, { xPercent: 100 }, { xPercent: 0, duration: 0.5, ease: 'expo.out' });
  } else {
    gsap.to(t, { xPercent: 100, duration: 0.35, ease: 'power3.in', onComplete: () => { t.hidden = true; } });
  }
}

init();
