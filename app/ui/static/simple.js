// ConsentIQ customer call page: choose a customer → phone rings → talk to the bank's AI → plain-language result.
// Same /ws/call protocol as the staff console (PROTOCOL.md); audio helpers shared from audio.js.
import { Mic, Player } from '/static/audio.js';

const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) (k === 'text' ? (n.textContent = v) : n.setAttribute(k, v));
  n.append(...kids);
  return n;
};
const icon = (name) => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const u = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  u.setAttribute('href', `#i-${name}`);
  s.append(u);
  return s;
};
const isHindi = (t) => /[ऀ-ॿ]/.test(t || '');

// Ready-made roles (the same customers the simulator uses), told in plain words.
const STORIES = [
  ['POL-26005', 'Was told it is "just like an FD, 8% guaranteed" — and believes it.', 'Say the bank told you it is guaranteed, like an FD.'],
  ['POL-26020', '83 years old, speaks slowly and asks to repeat. Was told it is "like an FD".', 'Speak slowly with pauses; ask "kya? phir se boliye".'],
  ['POL-26008', 'Needs this money in one year for a daughter\'s wedding. Nobody mentioned a lock-in.', 'Say you need the money next year.'],
  ['POL-26006', 'Impatient and interrupts a lot, but understood the product well.', 'Cut in while the assistant is talking.'],
  ['POL-26011', 'Knows it is market-linked, but thinks there are no charges at all.', 'Say "koi charges nahi hain".'],
  ['POL-26017', 'Does not trust machines and wants to speak to a real person.', 'Ask to talk to a human officer.'],
];
const STEP_ORDER = ['DISCLOSURE', 'IDENTITY', 'DISCOVERY', 'TEACH_BACK', 'CLOSE'];
const STEP_OF = { CORRECTION: 'DISCOVERY' };
const RESULT = {
  CONFIRMED: ['check', 'var(--ok)', 'The customer understood the product', 'No action needed. The call is saved for the bank\'s RBI records.'],
  CONFUSED: ['alert', 'var(--warn)', 'The customer is still confused', 'The bank will call again and explain it more simply.'],
  POSSIBLE_DISPUTE: ['alert', 'var(--bad)', 'The product may have been mis-sold', 'A bank officer will review this case. The customer may be offered a refund review.'],
  HUMAN_REVIEW: ['user', 'var(--brand)', 'A bank officer will call the customer', 'Something needs a person to check it, or the customer asked for one.'],
  REFUSED: ['x', 'var(--muted)', 'The customer did not want to talk now', 'Nothing is recorded. The bank may try again later.'],
  UNREACHED: ['x', 'var(--muted)', 'The call did not really start', 'No answer was recorded. Try again and speak after the assistant says hello.'],
};
const RULE_TEXT = {
  BELIEF_GUARANTEED: 'Believed returns were guaranteed — they are not',
  NEED_LT_LOCKIN: 'Needs the money before the lock-in ends',
  AGE_OUT_OF_BAND: 'Age is outside the product\'s eligible band',
};
const PALETTE = ['#2453d6', '#0f8f7a', '#b8460d', '#7a3fd1', '#c22f6a', '#2f7d32', '#a05c00', '#3d5a80'];

function friendlyError(msg) {
  const t = String(msg || '').toLowerCase();
  if (/exhaust|1011|429|quota|1008|busy|unavailable|503/.test(t))
    return 'The assistant\'s line is busy for a moment. Please press Hang up, wait about a minute, and try again.';
  if (/timeout|timed out|handshake|1006|closed/.test(t))
    return 'The connection dropped. Please hang up and call again.';
  if (/mic|permission|notallowed/.test(t)) return 'Please allow the microphone, then try again.';
  return 'Something went wrong on our side. Please hang up and try again.';
}
const S = { cfg: null, people: [], ws: null, mic: null, player: null, cap: null, micLevel: 0, step: null,
  ended: false, ready: false, t0: 0, sale: null, told: false, campaign: null, skip: new Set() };

// ------------------------------------------------------------------ 1. choose
async function init() {
  S.cfg = await fetch('/api/config').then((r) => r.json());
  S.people = (await fetch('/api/policies').then((r) => r.json())).policies;
  S.backend = S.cfg.default_backend;
  const chip = $('engine-chip');
  chip.hidden = false;
  if (S.backend === 'mock') {
    chip.classList.add('demo');
    $('engine-text').textContent = 'Demo mode';
    const m = $('mode');
    m.hidden = false;
    m.textContent = 'Demo mode: no Gemini key is set, so the assistant answers with beeps instead of a voice and the ' +
      'result is pre-written. Add GEMINI_API_KEY to .env and restart for the real voice.';
  } else {
    $('engine-text').textContent = 'Live · Gemini';
  }
  const byId = Object.fromEntries(S.people.map((p) => [p.policy_id, p]));
  for (const [pid, story, tip] of STORIES) if (byId[pid]) $('stories').append(card(byId[pid], story, tip));
  for (const p of S.people) $('all').append(card(p, null, null));
  $('more').onclick = () => {
    $('all').hidden = !$('all').hidden;
    $('more').textContent = $('all').hidden ? 'Show all 24 customers' : 'Hide the list';
  };
  $('end').onclick = hangup;
  $('again').onclick = () => show('pick');
  watchCampaigns(byId);
}

// A campaign started by the Callback Planner (A2A, VOICE_CHANNEL=web) waits for a person to answer: ring on its own.
function watchCampaigns(byId) {
  const tipFor = Object.fromEntries(STORIES.map(([pid, , tip]) => [pid, tip]));
  const poll = async () => {
    try {
      const r = await fetch('/api/queue');
      if (!r.ok) return; // plain UI server: no campaign queue
      const { queue } = await r.json();
      const next = (queue || []).find((q) => byId[q.policy_id] && !S.skip.has(`${q.campaign_id}:${q.policy_id}`));
      if (next && !$('pick').hidden && !S.ws) {
        S.campaign = next.campaign_id;
        ring(byId[next.policy_id], tipFor[next.policy_id]);
      }
    } catch { /* server restarting */ }
  };
  setInterval(poll, 2000);
  // Background tabs and locked phones throttle timers to about 1 per minute: poll the moment the page is visible again,
  // and ask the browser to keep the screen on so a campaign call can ring.
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  window.addEventListener('focus', poll);
  try { navigator.wakeLock?.request('screen').catch(() => {}); } catch { /* not supported */ }
}

const month = (d) => new Date(d).toLocaleString('en-IN', { month: 'long' });
const productShort = (p) => ({ ULIP: 'ULIP', ANNUITY: 'Pension plan', MUTUAL_FUND: 'Mutual fund' })[p.product_type];
const product = (p) => ({ ULIP: 'ULIP (insurance + investment)', ANNUITY: 'pension plan (annuity)', MUTUAL_FUND: 'mutual fund' })[p.product_type];
const lang = (l) => ({ hinglish: 'Hinglish', hindi: 'Hindi', english: 'English' })[l] || l;
const initials = (n) => n.split(' ').map((w) => w[0]).slice(0, 2).join('');
const colour = (s) => PALETTE[[...s].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETTE.length];

function card(p, story, tip) {
  const av = el('span', { class: 'avatar', text: initials(p.customer_name) });
  av.style.background = colour(p.customer_name);
  const b = el('button', { class: 'card', type: 'button' },
    el('span', { class: 'card-top' }, av,
      el('span', {}, el('span', { class: 'name', text: p.customer_name }), el('span', { class: 'age', text: `${p.age} years old` }))),
    el('span', { class: 'tags' }, el('span', { class: 'tag', text: productShort(p) }),
      el('span', { class: 'tag', text: `Bought in ${month(p.sale_date)}` }), el('span', { class: 'tag', text: lang(p.language) })));
  if (story) b.append(el('p', { class: 'story' }, icon('quote'), el('span', { text: story })));
  const go = el('span', { class: 'go' }, el('span', { text: 'Be this customer' }), icon('arrow'));
  b.append(go);
  b.onclick = () => ring(p, tip);
  return b;
}

function show(id) {
  for (const s of ['pick', 'ring', 'call', 'done']) $(s).hidden = s !== id;
  window.scrollTo(0, 0);
}

// ------------------------------------------------------------------ 1b. the phone rings
function ring(p, tip) {
  $('r-name').textContent = `${p.customer_name} (that's you)`;
  $('r-campaign').textContent = S.campaign ? `Campaign ${S.campaign} · started by the Callback Planner` : '';
  $('answer').onclick = () => start(p, tip);
  $('decline').onclick = () => { if (S.campaign) S.skip.add(`${S.campaign}:${p.policy_id}`); S.campaign = null; show('pick'); };
  show('ring');
  $('answer').focus();
}

// ------------------------------------------------------------------ 2. call
function resetNotes() {
  $('n-identity').className = 'pending';
  $('n-identity').querySelector('i').replaceChildren();
  $('n-beliefs').replaceChildren(el('li', { class: 'empty', text: 'Nothing yet' }));
  for (const li of $('n-teach').children) { li.className = 'pending'; li.querySelector('i').replaceChildren(); }
  $('n-actions').replaceChildren();
  S.told = false;
}

async function start(p, tip) {
  S.ended = false; S.ready = false; S.sale = p;
  $('c-name').textContent = p.customer_name;
  $('c-who').textContent = p.customer_name;
  $('c-meta').textContent = `, ${p.age} — bought a ${product(p)} in ${month(p.sale_date)}.`;
  $('c-tip').textContent = `When asked, say your name and that you bought a ${productShort(p)} in ${month(p.sale_date)}. ` +
    (tip || 'Then answer in your own words.');
  $('captions').replaceChildren();
  $('end').querySelector('span').textContent = 'Hang up';
  $('timer').textContent = '00:00';
  S.cap = null;
  resetNotes();
  setStep(null);
  setStatus('wait', 'Connecting…');
  show('call');
  try {
    S.player = new Player(24000);
    S.mic = new Mic((buf) => { if (S.ws?.readyState === 1) S.ws.send(buf); },
      (db) => {
        // Relative to the room's background noise, so a noisy room does not read as "you are speaking" all the time.
        S.noise = S.noise === undefined ? db : Math.min(db, S.noise + 0.04);
        S.micLevel = db > -48 && db > S.noise + 10 ? Math.max(0.3, Math.min(1, (db + 50) / 35)) : 0;
      });
    await S.mic.start();
  } catch (e) {
    setStatus('wait', 'Microphone is blocked');
    sys('Allow the microphone in your browser (the icon in the address bar), then try again.');
    cleanup();
    $('end').querySelector('span').textContent = 'Go back';
    return;
  }
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  S.ws = new WebSocket(`${proto}://${location.host}/ws/call`);
  S.ws.binaryType = 'arraybuffer';
  S.ws.onopen = () => S.ws.send(JSON.stringify({ type: 'start', policy_id: p.policy_id, backend: S.backend,
    silence_ms: p.age >= 75 ? 1500 : 1200 }));   // older customers get a longer pause before the assistant replies
  S.ws.onmessage = (e) => (typeof e.data === 'string' ? onEvent(JSON.parse(e.data)) : S.player?.play(e.data));
  S.ws.onclose = () => { if (!S.ended) setStatus('wait', 'Call ended'); cleanup(); };
  S.t0 = performance.now();
  requestAnimationFrame(tick);
}

function tick() {
  if (!S.ws) return;
  const s = Math.floor((performance.now() - S.t0) / 1000);
  $('timer').textContent = `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
  const agent = S.player?.speaking;
  const you = S.micLevel > 0.25;
  const now = performance.now();
  if (you) S.lastYou = now;
  if (agent) { S.lastAgent = now; setStatus('agent', 'Assistant is speaking', S.player.level()); }
  else if (you) setStatus('you', 'Listening to you…', S.micLevel);
  // you spoke, then went quiet, and the assistant has not started yet: tell the person it is working on a reply
  else if (S.lastYou && S.lastYou > (S.lastAgent || 0) && now - S.lastYou > 1400) setStatus('wait', 'Thinking about your answer…');
  else if (S.ready) setStatus('', 'Your turn — speak any time');
  requestAnimationFrame(tick);
}

function setStatus(kind, text, level = 0) {
  $('status').className = `orb-wrap ${kind}`;
  if ($('status-text').textContent !== text) $('status-text').textContent = text;
  $('orb').style.transform = `scale(${0.88 + level * 0.35})`;
}

function setStep(s) {
  const cur = STEP_ORDER.indexOf(STEP_OF[s] || s);
  if (s && cur < STEP_ORDER.indexOf(S.step)) return; // never go backwards on screen
  S.step = cur >= 0 ? STEP_ORDER[cur] : null;
  document.querySelectorAll('#steps li').forEach((li, i) => {
    li.className = i < cur ? 'done' : i === cur ? 'now' : '';
  });
}

function onEvent(m) {
  switch (m.type) {
    case 'ready': S.ready = true; break;
    case 'state': setStep(m.state); break;
    case 'transcript': caption(m.role, m.text, m.final); break;
    case 'tool': note(m.name, m.args || {}, m.result || {}); break;
    case 'interrupted': S.player?.flush(); break;
    case 'result': S.ended = true; showResult(m.result); break;
    case 'notice': sys(m.text); break;
    case 'error': sys(friendlyError(m.message)); break;
    default: break;
  }
}

// ---- live notes from the agent's tool calls
function mark(li, ok) {
  li.className = ok ? 'ok' : 'bad';
  li.querySelector('i').replaceChildren(icon(ok ? 'check' : 'x'));
}
const truthy = (v) => ['true', 'yes', 'haan', '1'].includes(String(v).trim().toLowerCase());

function note(name, args, result) {
  if (name === 'verify_soft') {
    const li = $('n-identity');
    mark(li, !!result.verified);
    li.querySelector('small').textContent = result.verified ? 'Name and purchase confirmed — no codes asked'
      : 'Could not confirm — an officer will call back';
  } else if (name === 'record_belief') {
    const { slot, value, verbatim_quote: q } = args;
    const guaranteedProduct = S.sale?.product_type === 'ANNUITY';
    if (slot === 'belief_guaranteed' && !S.told) {
      S.told = true;
      const wrong = truthy(value) && !guaranteedProduct;
      belief(wrong ? 'Was told returns are guaranteed' : truthy(value) ? 'Knows the pension is fixed' : 'Knows returns are market-linked', q, wrong);
    } else if (slot === 'belief_guaranteed') {
      mark($('n-teach').querySelector('[data-f=returns]'), truthy(value) === guaranteedProduct);
    } else if (slot === 'understood_lockin') {
      mark($('n-teach').querySelector('[data-f=lockin]'), truthy(value));
    } else if (slot === 'understood_charges') {
      mark($('n-teach').querySelector('[data-f=charges]'), truthy(value));
    } else if (slot === 'liquidity_need_months') {
      belief(`Needs the money in ${value} months`, q, true);
    }
  } else if (name === 'book_callback') {
    action(`Officer call-back booked${result.slot_time ? ` · ${result.slot_time}` : ''}`);
  } else if (name === 'free_look_status' && result.applies) {
    action(`Told: ${result.days_left} free-look days left to cancel`);
  }
}

function belief(title, quote, flag) {
  const ul = $('n-beliefs');
  ul.querySelector('.empty')?.remove();
  const li = el('li', { class: flag ? 'flag' : '' }, el('b', { text: title }));
  if (quote) li.append(el('q', { lang: isHindi(quote) ? 'hi' : null, text: quote }));
  ul.append(li);
}

function action(text) { $('n-actions').append(el('li', { text })); }

// ---- captions
function caption(role, text, final) {
  if (text && /^\(customer spoke/.test(text)) text = '(you spoke)';  // mock agent has no speech recognition
  if (S.cap && S.cap.role === role) {
    if (text && !final) S.cap.body.textContent += text;
    if (final && text && role === 'customer') S.cap.body.textContent = text;
    if (final) S.cap = null;
    return;
  }
  if (!text) return;
  const body = el('span', { text });
  const node = el('p', { class: `cap ${role}`, lang: isHindi(text) ? 'hi' : null },
    el('small', { text: role === 'agent' ? 'Assistant' : 'You' }), body);
  const box = $('captions');
  box.append(node);
  while (box.children.length > 4) box.firstChild.remove();
  S.cap = final ? null : { role, body };
}

function sys(text) { $('captions').append(el('p', { class: 'cap sys', text })); }

function hangup() {
  if (!S.ws) { show('pick'); return; }
  if (S.ws.readyState === 1) S.ws.send(JSON.stringify({ type: 'hangup' }));
  setStatus('wait', 'Ending the call…');
}

function cleanup() {
  S.mic?.stop(); S.mic = null;
  setTimeout(() => { S.player?.close(); S.player = null; }, 200);
  S.ws = null; S.ready = false;
}

// ------------------------------------------------------------------ 3. result
function showResult(r) {
  const [ic, color, title, text] = RESULT[r.outcome] || RESULT.UNREACHED;
  $('v-icon').replaceChildren(icon(ic));
  $('v-icon').style.background = color;
  $('verdict').style.borderLeftColor = color;
  $('v-title').textContent = title;
  $('v-text').textContent = text;
  const quotes = (r.quotes || []).filter(Boolean);
  $('v-quotes-box').hidden = !quotes.length;
  $('v-quote-list').replaceChildren(...quotes.map((q) => el('li', { lang: isHindi(q) ? 'hi' : null, text: `“${q}”` })));
  const rules = (r.rule_ids || []).map((x) => RULE_TEXT[x] || x);
  const lat = (r.latency_ms || []).filter((x) => x > 0).sort((a, b) => a - b);
  const median = lat.length ? lat[Math.floor(lat.length / 2)] : null;
  const pc = r.post_call_check;
  const facts = [
    ['Rules that fired', rules.length ? rules.join('; ') : 'None'],
    ['Second check (Gemini Flash re-read the call)', pc ? (pc.agrees === true ? 'Agrees' : pc.agrees === false ? 'Disagrees — officer decides' : 'Not available') : '—'],
    ['Officer call-back', r.callback_booked ? 'Booked' : 'Not needed'],
    ['Call length', r.duration_s ? `${Math.round(r.duration_s)} s` : '—'],
    ['Typical reply time', median ? `${(median / 1000).toFixed(1)} s` : '—'],
  ];
  $('v-facts').replaceChildren(...facts.map(([k, v]) => el('li', {}, el('span', { text: k }), el('span', { text: v }))));
  $('v-note').textContent = r.mock ? 'Demo mode: this result was pre-written, not judged from what you said.'
    : 'The outcome comes from fixed bank rules applied to the customer\'s own words — the AI never decides it alone.';
  if (S.ws?.readyState === 1) S.ws.close();
  S.campaign = null;
  show('done');
}

init();
