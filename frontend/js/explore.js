// Unknown groups, check first, map and trends, chat, alerts and proof.
import { A, Badge, Btn, Fact, Icon, KIND, Meter, Note, Pair, Panel, Pick, Wait, api, html, hush, locale, name, placeTime, say, set, speak, t, useLoad, useStore, weight, when } from './core.js';
import { useEffect, useRef, useState } from '/assets/vendor/preact-htm.js';
import { Screen } from './frame.js';
import { Item, Player, Shot } from './findings.js';

export function Unknowns() {
  const [d, error, again] = useLoad('/api/groups');
  if (!d) return html`<${Screen} at="unknowns" title=${t('Unknown groups')}><${Wait} error=${error} again=${again}/><//>`;
  const xs = d.dots.map((p) => p.x), ys = d.dots.map((p) => p.y), fit = (v, all, size) => { const a = Math.min(...all), b = Math.max(...all); return b === a ? size / 2 : 50 + (v - a) / (b - a) * (size - 100); };
  const ring = {}; d.dots.filter((p) => p.kind === 'new').forEach((p) => { (ring[p.title] ||= []).push([fit(p.x, xs, 600), fit(p.y, ys, 330)]); });
  return html`<${Screen} at="unknowns" title=${t('Unknown groups')} sub=${t('Each dot is one finding. Dots that are close together sound or look alike.')}><div class="cols"><div><${Panel} tone="night">
      ${d.dots.length ? html`<svg viewBox="0 0 600 350" role="img" aria-label=${t('Picture of all findings. Violet ones have no name yet.')} style="width:100%;height:auto">${d.dots.map((p) => html`<circle cx=${fit(p.x, xs, 600)} cy=${fit(p.y, ys, 330)} r=${p.kind === 'new' ? 7 : 5} fill=${p.kind === 'new' ? '#b3a6ff' : '#5fb083'}><title>${t(p.title)}</title></circle>`)}
        ${Object.entries(ring).map(([title, ps]) => { const x = ps.reduce((s, q) => s + q[0], 0) / ps.length, y = ps.reduce((s, q) => s + q[1], 0) / ps.length, r = Math.max(22, ...ps.map((q) => Math.hypot(q[0] - x, q[1] - y) + 14)); return html`<circle cx=${x} cy=${y} r=${r} fill="none" stroke="#f7e7b5" stroke-width="1.8" stroke-dasharray="5 5"/><text x=${Math.min(Math.max(x, 60), 540)} y=${y + r + 20 > 345 ? y - r - 8 : y + r + 20} text-anchor="middle" font-size="18" font-weight="600" fill="#fff">${t(title)}</text>`; })}</svg>` : html`<div class="empty soft">${t('Dots appear here after the animal AI has looked at your findings.')}</div>`}
      <div class="legend"><span><i style="background:#5fb083"></i>${t('Known animals')}</span><span><i style="background:#b3a6ff"></i>${t('No name yet')}</span></div><//></div>
    <div><${Panel} tone="list">${d.groups.length ? html`<div class="rows">${d.groups.map((g) => html`<${Item} f=${{ ...g.items[0], title: g.name }} right=${html`<b>${g.items.length}</b>`}/>`)}</div>` : html`<div class="empty">${t('No unknown groups yet.')}</div>`}<//></div></div><//>`;
}

// ---------- check first (scientists)
const ANSWERS = [['keep', 'Keep as unknown', 'It looks real, but has no name yet'], ['name', 'Give it a name', 'I know this animal'], ['noise', 'It is only noise', 'There is no animal here']];
export function Review({ id }) {
  const { me } = useStore();
  const [list, error, again] = useLoad('/api/findings');
  const [pick, setPick] = useState('keep'), [word, setWord] = useState(''), [busy, setBusy] = useState(false), [wrong, setWrong] = useState('');
  const queue = (list || []).filter((f) => !f.review && f.kind !== 'known' && (f.kind === 'new' || f.sent || f.priority?.clear)).sort((a, b) => (b.sent - a.sent) || weight(b) - weight(a));
  const f = (list || []).find((x) => x.id === +id) || queue[0];
  useEffect(() => { setPick('keep'); setWord(''); setWrong(''); }, [f?.id]);
  const save = async () => { setBusy(true); setWrong(''); try { await api(`/api/findings/${f.id}/review`, { method: 'POST', json: { answer: pick, name: word } }); if (!id) location.hash = `#/review/${f.id}`; await again(); } catch (e) { setWrong(e.message); } setBusy(false); };
  const undo = async () => { try { await api(`/api/findings/${f.id}/review`, { method: 'DELETE' }); await again(); } catch (e) { say(e.message); } };
  const queuePanel = html`<${Panel} title=${t('In order of importance')}>${queue.length ? html`<ol class="rows">${queue.slice(0, 12).map((q, i) => html`<li><${A} to=${`review/${q.id}`} class="item"><span class="round" style=${`width:40px;height:40px;font-weight:600;background:${q.id === f?.id ? '#f5bd4a' : '#e0eadd'}`}>${i + 1}</span><span class="text"><b>${name(q)}</b><small>${q.sent ? `${t('Sent by an officer')}. ` : ''}${placeTime(q)}</small></span><//></li>`)}</ol>` : html`<div class="empty">${t('Everything is checked. Well done.')}</div>`}<//>`;
  if (!list) return html`<${Screen} at="review" title=${t('Check first')} back="home"><${Wait} error=${error} again=${again}/><//>`;
  return html`<${Screen} at="review" title=${t('Check first')} back="home" sub=${t('For scientists. The most important findings are on top.')}><div class="cols"><div>${f && html`${f.photo && html`<${Shot} f=${f}/>`}${f.sound && html`<${Player} key=${f.id} f=${f} caption=${`${name(f)}, ${placeTime(f)}`}/>`}`}<div class="wide">${queuePanel}</div></div>
    <div>${f && html`<${Panel} title=${name(f)} side=${html`<${Badge} kind=${f.kind}/>`}>${me.role === 'officer' ? html`<p class="soft">${t('Only a scientist can answer. You can send findings to them.')}</p>` : f.review ? html`<div class="stack"><${Fact} icon="check" title=${t('Saved')} text=${`${t(ANSWERS.find((a) => a[0] === f.review.answer)[1])}. ${f.review.name}, ${when(f.review.at)}`}/><${Btn} kind="line" onClick=${undo}>${t('Change the answer')}<//></div>` : html`<div class="stack tight"><b>${t('What do you think?')}</b>${ANSWERS.map(([k, a, b]) => html`<${Pick} on=${pick === k} title=${t(a)} text=${t(b)} onClick=${() => setPick(k)}/>`)}
        ${pick === 'name' && html`<input aria-label=${t('Animal name')} placeholder=${t('Type the animal name')} maxlength="80" value=${word} onInput=${(e) => setWord(e.target.value)}/>`}${wrong && html`<${Note} bad>${wrong}<//>`}<${Btn} onClick=${save} disabled=${busy}>${t('Save my answer')}<//></div>`}<//>
      <${A} to=${`finding/${f.id}`} class="link" style="align-self:center">${t('Open the full finding')}<//>`}<div class="narrow">${queuePanel}</div></div></div><//>`;
}

// ---------- map and trends
export function MapPage() {
  const [d, error, again] = useLoad('/api/map'), [show, setShow] = useState('all');
  if (!d) return html`<${Screen} at="map" title=${t('Map and trends')} back="home"><${Wait} error=${error} again=${again}/><//>`;
  const top = Math.max(...d.hours, 1), most = d.habitats[0]?.[1] || 1, best = d.hours.indexOf(top), same = {};
  const pins = d.pins.filter((p) => show === 'all' || p.kind === show).map((p) => { const key = `${p.x},${p.y}`, n = same[key] = (same[key] ?? -1) + 1; return { ...p, dx: n ? Math.cos(n * 2.1) * 5 * Math.ceil(n / 3) : 0, dy: n ? Math.sin(n * 2.1) * 7 * Math.ceil(n / 3) : 0 }; });
  const hour = (h) => new Intl.DateTimeFormat(locale(), { hour: 'numeric' }).format(new Date(2026, 0, 1, h));
  return html`<${Screen} at="map" title=${t('Map and trends')} back="home"><div class="cols"><div><div class="chips" role="group" aria-label=${t('Show')}>${['all', 'known', 'new', 'unsure'].map((k) => html`<button type="button" class=${`chip ${k === show ? 'on' : ''}`} aria-pressed=${k === show} onClick=${() => setShow(k)}>${t(k === 'all' ? 'All' : KIND[k][0])}</button>`)}</div>
      <div class="map"><img src="/assets/bg/map.jpg?v=3" alt=${t('Terrain map of the Nilgiris')}/>${d.towns.map((p) => html`<span class="town" style=${`left:${p.x}%;top:${p.y}%`}>${t(p.name)}</span>`)}${pins.map((p) => html`<${A} to=${`finding/${p.id}`} class=${`pin ${p.kind}`} title=${t(p.title)} aria-label=${`${t(p.title)}, ${t(KIND[p.kind][0])}`} style=${`left:${p.x + p.dx}%;top:${p.y + p.dy}%`}><${Icon} name=${KIND[p.kind][1]} size=${18} w=${2.8}/><//>`)}</div>
      <p class="row" style="align-items:flex-start"><${Icon} name="shield" size=${24}/><span>${t('Officers see only the rough area of rare animals, to keep them safe.')}</span></p></div>
    <div><${Panel} title=${t('Where animals were found')}>${d.habitats.length ? html`<div class="facts">${d.habitats.map(([h, n]) => html`<${Meter} name=${t(h)} value=${n} part=${n / most}/>`)}</div>` : html`<div class="empty">${t('Nothing here yet.')}</div>`}<//>
      <${Panel} title=${t('When animals were found')}>${d.hours.some(Boolean) ? html`<p class="soft">${t('Most at {h}', { h: hour(best) })}</p><div class="hours" style="margin-top:12px" role="img" aria-label=${d.hours.map((n, h) => n && `${hour(h)}: ${n}`).filter(Boolean).join(', ')}>${d.hours.map((n) => html`<i class=${n === top ? 'top' : ''} style=${`height:${n / top * 100}%`}></i>`)}</div><div class="hoursline">${[0, 6, 12, 18, 23].map((h) => html`<span>${hour(h)}</span>`)}</div>` : html`<div class="empty">${t('Nothing here yet.')}</div>`}<//></div></div><//>`;
}

// ---------- chat
const FIRST = 'What did you find?';
let talk = [];                                                         // stays when you open another screen and come back
export function Ask({ id }) {
  const { me, lang } = useStore();
  const [log, setLogs] = useState(talk), [text, setText] = useState(''), [busy, setBusy] = useState(''), [rec, setRec] = useState(null), end = useRef(), now = useRef();
  const [about, setAbout] = useState(null);
  const add = (m) => { talk = [...talk, m].slice(-40); setLogs(talk); };
  useEffect(() => { if (id) api(`/api/findings/${id}`).then(setAbout, () => {}); else setAbout(null); }, [id]);
  useEffect(() => { end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' }); }, [log.length, busy]);
  useEffect(() => { now.current = rec; }, [rec]);
  useEffect(() => () => now.current?.drop(), []);
  const ask = async (q, heard) => {
    q = q.trim(); if (!q || (busy && !heard)) return;
    const before = talk.slice(-6).map((m) => ({ me: !!m.me, text: m.me || (m.text ?? '') })).filter((m) => m.text);
    setText(''); add({ me: q }); setBusy('write');
    try { const a = await api('/api/ask', { method: 'POST', json: { text: q, lang, before, finding: about ? about.id : null } }); add(a); if (me.prefs.read) speak(spoken(a)); } catch (e) { add({ error: e.message }); }
    setBusy('');
  };
  const listen = async () => {
    if (rec) return rec.stop();
    if (!navigator.mediaDevices?.getUserMedia) return say(t('The microphone works only on this computer or on a secure (https) address.'));
    hush();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true }), r = new MediaRecorder(stream), parts = [], ear = new AudioContext(), look = ear.createAnalyser();
      ear.createMediaStreamSource(stream).connect(look);
      let keep = true, spoke = 0, quiet = Date.now();
      const wave = new Float32Array(look.fftSize), start = Date.now();
      // Stops by itself when you finish speaking.
      const timer = setInterval(() => { look.getFloatTimeDomainData(wave); const loud = Math.sqrt(wave.reduce((s, v) => s + v * v, 0) / wave.length); if (loud > .015) { spoke++; quiet = Date.now(); } if ((spoke > 2 && Date.now() - quiet > 1800) || Date.now() - start > 30000) r.state === 'recording' && r.stop(); }, 100);
      r.ondataavailable = (e) => parts.push(e.data);
      r.onstop = async () => {
        clearInterval(timer); stream.getTracks().forEach((x) => x.stop()); ear.close(); setRec(null);
        if (!keep) return;
        setBusy('hear'); const form = new FormData(); form.append('sound', new File(parts, 'said.webm', { type: r.mimeType })); form.append('lang', lang);
        let said = ''; try { said = (await api('/api/listen', { method: 'POST', body: form })).text; } catch (e) { setBusy(''); return say(e.message); }
        if (said) live.current(said, true); else { setBusy(''); say(t('I could not hear that. Please try again.')); }
      };
      r.start(); setRec({ stop: () => r.state === 'recording' && r.stop(), drop: () => { keep = false; if (r.state === 'recording') r.stop(); } });
    } catch { say(t('Allow the microphone in your browser, then try again.')); }
  };
  const live = useRef(); live.current = ask;
  const chips = about ? ['Why did you give this answer?', 'What should I do next?'] : [FIRST, 'What should I check first?'];
  return html`<${Screen} at="ask" title=${t('Ask Kurinji')}><div class="chat">
    ${about && html`<${Note} icon="doc">${t('About')} <b>${name(about)}</b>, ${placeTime(about)} <${A} to="ask" class="link">${t('Ask about everything')}<//><//>`}
    ${!log.length && html`<div class="says"><h2>${t('Ask me about your findings')}</h2><p class="soft" style="margin-top:8px">${t('You can type or speak, in English, Tamil or Hindi.')}</p></div>`}
    ${log.map((m) => m.me ? html`<div class="me-says">${m.me}</div>` : m.error ? html`<${Note} bad>${m.error}<//>` : m.type === 'answer' ? html`<${Told} a=${m}/>` : html`<${Answer} a=${m}/>`)}${busy && html`<div class="row soft" role="status"><span class="spin"></span>${t(busy === 'hear' ? 'Listening to your words' : 'Reading the findings and the library')}</div>`}<div ref=${end} style="scroll-margin-bottom:240px"></div></div>
    <div class="composer"><div class="chips">${chips.map((q) => html`<button type="button" class="chip edge" onClick=${() => ask(t(q))}>${t(q)}</button>`)}</div>
      <form class="ask" onSubmit=${(e) => { e.preventDefault(); ask(text); }}><input aria-label=${t('Your question')} placeholder=${t(rec ? 'Listening' : 'Ask in any language')} maxlength="1000" value=${text} onInput=${(e) => setText(e.target.value)}/>${text && !rec ? html`<button class="mic" aria-label=${t('Send')}><${Icon} name="up" size=${26} w=${2.2}/></button>` : html`<button type="button" class=${`mic ${rec ? 'on' : ''}`} aria-label=${t(rec ? 'Stop listening' : 'Speak your question')} disabled=${!!busy} onClick=${listen}><${Icon} name="mic" size=${28} w=${2}/></button>`}</form></div><//>`;
}
const LINES = [['new', 'with no name yet'], ['known', 'known animals'], ['unsure', 'not sure, because the clue is too poor'], ['noise', 'only noise, like rain or wind'], ['waiting', 'waiting for the animal AI']];
const title = (a) => t(a.counts.new ? '{n} findings may be new' : 'Nothing new was found', { n: a.counts.new });
const spoken = (a) => a.type === 'answer' ? a.text : [title(a), ...LINES.filter(([k]) => a.counts[k]).map(([k, w]) => `${a.counts[k]} ${t(w)}`)].join('. ');
const Aloud = ({ a }) => html`<button type="button" class="round" style="width:44px;height:44px;background:#eef4eb;color:#1d6b45" aria-label=${t('Read this answer aloud')} onClick=${() => speak(spoken(a))}><${Icon} name="say"/></button>`;
// An answer in words, with the places it came from.
const Told = ({ a }) => html`<div class="says"><p class="words">${a.text}</p>${a.top && (a.text.includes(a.top.title) || a.text.includes(t(a.top.title))) && html`<${Btn} kind="hot" class="self" to=${`finding/${a.top.id}`}>${t('Open')} ${t(a.top.title)}<//>`}
  <div class="row between" style="margin-top:12px;align-items:flex-end"><div class="soft from">${a.sources.map((s) => html`<span class="row tight"><${Icon} name="doc" size=${18}/>${t(s.title)}, ${s.where.startsWith('Page ') ? `${t('Page')} ${s.where.slice(5)}` : t(s.where)}</span>`)}<span>${t('Written by {n}, from your findings', { n: t(a.by) })}</span></div><${Aloud} a=${a}/></div></div>`;
const Answer = ({ a }) => html`<div class="says"><div class="row"><h2 class="grow">${title(a)}</h2><${Aloud} a=${a}/></div>
  <ul>${LINES.filter(([k]) => a.counts[k]).map(([k, w]) => html`<li><b>${a.counts[k]}</b><span>${t(w)}</span></li>`)}</ul>${a.top && html`<${Btn} kind="hot" class="self" to=${`finding/${a.top.id}`}>${t('Open')} ${t(a.top.title)}<//>`}
  <p class="soft row" style="margin-top:14px;font-size:15px"><${Icon} name="doc" size=${20}/>${t('Counted from {n} findings. The writer cannot be reached now, so this is only a count.', { n: a.total })}</p></div>`;

// ---------- alerts and proof
export function Alerts() {
  const [list, error, again] = useLoad('/api/alerts');
  useEffect(() => { if (list?.length) { try { localStorage.setItem('kurinji-alert', list[0].id); } catch { /* private window */ } set({ fresh: false }); } }, [list]);
  const words = (s) => { const i = [' needs a scientist', ' is kept as unknown', ' is only noise', ' can now log in'].find((e) => s.endsWith(e)); return i ? `${t(s.slice(0, -i.length))}${t(i)}` : s.startsWith('Sent by ') ? `${t('Sent by')} ${s.slice(8)}` : t(s); };
  return html`<${Screen} title=${t('Alerts')} back="home">${!list ? html`<${Wait} error=${error} again=${again}/>` : html`<${Panel} tone="list">${list.length ? html`<div class="rows">${list.map((a) => html`<${A} to=${a.href} class="item" style="align-items:flex-start"><span class="round" style=${`background:${a.icon === 'spark' ? '#5e51c9;color:#fff' : '#d9e3d6'}`}><${Icon} name=${a.icon} size=${24} w=${2}/></span><span class="text"><b>${words(a.title)}</b><small>${words(a.body)}</small><small>${when(a.created)}</small></span><//>`)}</div>` : html`<div class="empty">${t('No alerts yet.')}</div>`}<//>`}<//>`;
}
const CHAIN = { same: 'Polygon has the same code', different: 'Polygon has a different code', none: 'Not locked yet' };
export function Proof({ id }) {
  const { me } = useStore(), [on, setOn] = useState(null), [busy, setBusy] = useState(false);
  const ask = async (what) => { setBusy(true); try { if (what === 'lock') { const r = await api(`/api/proof/${id}/lock`, { method: 'POST' }); if (!r.locked) say(t('Polygon is still working on it. Look again in a minute.')); await again(); } setOn((await api(`/api/proof/${id}/chain`)).record); } catch (e) { say(e.message); } setBusy(false); };
  const [p, error, again] = useLoad(`/api/proof/${id}`), short = (s) => s.slice(0, 16).replace(/(.{4})(?=.)/g, '$1 ');
  if (!p) return html`<${Screen} at="findings" title=${t('Proof record')} back=${`finding/${id}`}><${Wait} error=${error} again=${again}/><//>`;
  return html`<${Screen} at="findings" title=${t('Proof record')} back=${`finding/${id}`} sub=${t('Shows when this was added, and that it is still the same.')}><div class="cols"><div>
    <${Panel} tone="night"><div class="row"><span class="round" style=${`width:60px;height:60px;${p.same ? '' : 'background:#ff9d86'}`}><${Icon} name=${p.same ? 'shield' : 'x'} size=${34}/></span><div><h2>${t(p.same ? 'Nobody has changed this' : 'This record was changed')}</h2><p class="soft">${t(p.same ? 'The files and facts match their fingerprint.' : 'The files or facts no longer match their fingerprint.')}</p></div></div><//>
    <${Panel} tone="list"><div class="rows"><${Pair} name=${t('Finding')}>${t(p.title)}<//><${Pair} name=${t('Added on')}>${when(p.created)}<//><${Pair} name=${t('Fingerprint 1 (SHA-256)')}><span title=${p.sha256}>${short(p.sha256)}</span><//><${Pair} name=${t('Fingerprint 2 (SHA3-256)')}><span title=${p.sha3}>${short(p.sha3)}</span><//><${Pair} name=${t('Polygon record')}>${p.tx ? html`<a href=${`https://amoy.polygonscan.com/tx/${p.tx}`} target="_blank" rel="noopener">${p.tx.slice(0, 6)}…${p.tx.slice(-4)}</a>` : t('Not locked yet')}<//>${p.locked_at && html`<${Pair} name=${t('Locked on')}>${when(p.locked_at)}<//>`}${on && p.tx && html`<${Pair} name=${t('Checked on Polygon now')}>${t(CHAIN[on])}<//>`}</div><//>
      ${p.tx ? html`<${Btn} kind="line" icon="shield" onClick=${() => ask('check')} disabled=${busy}>${t(busy ? 'Asking Polygon' : 'Check it on Polygon')}<//>` : me.role !== 'officer' && html`<${Btn} icon="shield" onClick=${() => ask('lock')} disabled=${busy}>${t(busy ? 'Asking Polygon' : 'Lock it on Polygon now')}<//>`}</div>
    <div><${Panel} title=${t('How the lock works')}><div class="facts"><${Fact} icon="doc" title=${t('Each finding gets a fingerprint')} text=${t('A short code made from the file, place and time')}/><${Fact} icon="shield" title=${t('Only the code goes to Polygon')} text=${t('The photo, sound and place stay private')}/><${Fact} icon="search" title=${t('Any change shows')} text=${t('If one letter changes, the code no longer matches')}/></div><//></div></div><//>`;
}
