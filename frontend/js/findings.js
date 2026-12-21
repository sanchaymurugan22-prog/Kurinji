// Home, adding a finding, checking it, the answer, and the list of findings.
import { A, Avatar, Badge, Btn, Fact, Icon, KIND, Logo, Meter, Note, Panel, Pair, Pic, Thumb, Wait, CLOUD, api, go, html, level, name, percent, placeTime, say, speak, store, t, useFile, useLoad, useStore, weight, why } from './core.js';
import { useEffect, useRef, useState } from '/assets/vendor/preact-htm.js';
import { Bell, Frame, Screen } from './frame.js';

export const Item = ({ f, to, right, style }) => html`<${A} to=${to || `finding/${f.id}`} class="item"><${Thumb} f=${f}/><span class="text"><b>${name(f)}</b><small>${f.about ? `${t(f.about)}. ` : ''}${placeTime(f, style)}</small></span>${right ?? html`<${Icon} name="next" w=${2}/>`}<//>`;
const tally = (list) => Object.keys(KIND).map((k) => [k, list.filter((f) => f.kind === k).length]);

export function Home() {
  const { me } = useStore();
  const [list, error, again] = useLoad('/api/findings');
  if (!list) return html`<${Screen} at="home" title=${t('Home')}><${Wait} error=${error} again=${again}/><//>`;
  const counts = tally(list).filter(([k, n]) => n || (k !== 'waiting')), fresh = list.filter((f) => f.kind === 'new');
  const first = [...fresh].filter((f) => !f.review).sort((a, b) => weight(b) - weight(a)).slice(0, 3);
  const photos = list.filter((f) => f.kind === 'known' && f.photo).slice(0, 3);
  const clear = async () => { if (confirm(t('Remove all sample findings? This cannot be undone.'))) { await api('/api/samples', { method: 'DELETE' }).catch((e) => say(e.message)); again(); } };
  return html`<${Frame} at="home" class="home">
    <div class="hero only-phone"><img src="/assets/bg/w_splash.jpg?v=3" alt=""/><div class="in"><div class="row between"><${Logo} size=${42} light/><div class="row tight"><${Bell} fill=""/><${A} to="profile" aria-label=${t('Profile')}><${Avatar} who=${me.name} size=${44}/><//></div></div><${Hero} list=${list} fresh=${fresh}/></div></div>
    <main class="main">
      <div class="hero wide"><img src="/assets/bg/w_splash.jpg?v=3" alt=""/><div class="in"><${Hero} list=${list} fresh=${fresh}/><${Btn} kind="peach" to="review">${t('Check these first')}<//></div></div>
      ${list.some((f) => f.sample) && html`<${Note} icon="doc">${list.every((f) => f.sample) ? t('These are sample findings to show how Kurinji works.') : t('{n} of these findings are only samples.', { n: list.filter((f) => f.sample).length })} ${me.role === 'admin' && html`<button class="link" onClick=${clear}>${t('Remove samples')}</button>`}<//>`}
      <div class="cols"><div class="order"><${Panel} title=${t('All findings, sorted')}>
          <div class="split" role="img" aria-label=${counts.map(([k, n]) => `${n} ${t(KIND[k][0])}`).join(', ')}>${counts.filter(([, n]) => n).map(([k, n]) => html`<i class=${k} style=${`flex:${n}`}></i>`)}</div>
          <div class="counts">${counts.map(([k, n]) => html`<${A} to=${`findings/${k}`}><${Badge} kind=${k}/>${n}<//>`)}</div><//></div>
        <div><${Panel} title=${t('Check these first')} side=${html`<${A} to="review" class="link">${t('See all')}<//>`}>
          ${first.length ? html`<div class="rows">${first.map((f) => html`<${Item} f=${f}/>`)}</div>` : html`<div class="empty">${t('Nothing is waiting for a check.')}</div>`}<//></div></div>
      <${A} to="ghost" class="panel warm gcard"><span class="round" style="background:#12261b;color:#f7e7b5"><${Icon} name="search" w=${2}/></span><span class="grow"><b>${t('Ghost population')}</b><small>${t('Which animals are really disappearing, and which are only no longer being detected.')}</small></span><${Icon} name="next" w=${2}/><//>
      ${photos.length > 0 && html`<div class="row between only-phone"><h2>${t('Animals seen')}</h2><${A} to="findings" class="link">${t('All findings')}<//></div>
      <div class="photos">${photos.map((f) => html`<${A} to=${`finding/${f.id}`}><${Pic} f=${f} part="photo" alt=""/><span>${name(f)}<small>${placeTime(f, 'time')}</small></span><//>`)}</div>`}
    </main><//>`;
}
const Hero = ({ list, fresh }) => html`<h1>${t(list.length ? 'The forest sent {n} sounds and photos' : 'Nothing from the forest yet', { n: list.length })}</h1><p>${t(fresh.length ? '{n} of them have no name yet.' : 'Add a sound or a photo to begin.', { n: fresh.length })}</p>`;

// ---------- add a finding
export function Add() {
  const { me } = useStore();
  const [photo, setPhoto] = useState(null), [sound, setSound] = useState(null), [place, setPlace] = useState(''), [at, setAt] = useState(() => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); });
  const [habitat, setHabitat] = useState(''), [note, setNote] = useState(''), [spot, setSpot] = useState(null), [rec, setRec] = useState(null), [secs, setSecs] = useState(0), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const photoIn = useRef(), soundIn = useRef();
  const [photoUrl, soundUrl] = [useUrl(photo), useUrl(sound)];
  useEffect(() => { if (!rec) return; const i = setInterval(() => setSecs((s) => s + 1), 1000); return () => clearInterval(i); }, [rec]);
  useEffect(() => () => rec?.stream.getTracks().forEach((x) => x.stop()), [rec]);
  const record = async () => {
    if (rec) return rec.stop();
    if (!navigator.mediaDevices?.getUserMedia) return setError(t('The microphone works only on this computer or on a secure (https) address.'));
    try {
      // Voice clean-up is switched off, because it would remove animal sounds.
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      const r = new MediaRecorder(stream), parts = [];
      r.ondataavailable = (e) => parts.push(e.data);
      r.onstop = () => { stream.getTracks().forEach((x) => x.stop()); const type = r.mimeType || 'audio/webm'; setSound(new File(parts, `recording.${type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm'}`, { type })); setRec(null); };
      setSecs(0); setError(''); r.start(); setRec(r);
    } catch { setError(t('Allow the microphone in your browser, then try again.')); }
  };
  const here = () => navigator.geolocation ? navigator.geolocation.getCurrentPosition((p) => { setSpot([p.coords.latitude, p.coords.longitude]); if (!place) setPlace(t('My location')); say(t('Your location was added.')); }, () => setError(t('Your location could not be read. Type the place instead.'))) : setError(t('Your location could not be read. Type the place instead.'));
  const send = async () => {
    if (!photo && !sound) return setError(t('Add a sound or a photo first.'));
    setBusy(true); setError('');
    const form = new FormData();
    if (photo) form.append('photo', photo); if (sound) form.append('sound', sound);
    form.append('place', place); form.append('taken_at', at); form.append('habitat', habitat); form.append('note', note);
    if (spot) { form.append('lat', spot[0]); form.append('lon', spot[1]); }
    try { const r = await api('/api/findings', { method: 'POST', body: form }); if (r.queued) { say(t('Saved. The Kurinji computer is off now. It will check this when it starts.')); return go('findings'); } if (r.copy) say(t('You already added this file. Here is the first one.')); go(r.copy ? `finding/${r.id}` : `check/${r.id}`); } catch (e) { setError(e.message); setBusy(false); }
  };
  return html`<${Screen} title=${t('Add a finding')} sub=${t('A sound, a photo, or both. More clues give a better answer.')} back="home"><div class="cols"><div>
    <${Panel} tone="night" title=${t('Sound')}><p class="soft">${t('Record now, or choose a file from a forest recorder.')}</p>
      <div class="row wrap" style="margin-top:16px"><button type="button" class=${`mic ${rec ? 'on' : ''}`} aria-label=${t(rec ? 'Stop recording' : 'Record a sound')} onClick=${record}><${Icon} name=${rec ? 'pause' : 'mic'} size=${36}/></button>
        ${rec ? html`<b style="font-size:24px">${t('Recording')} ${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, '0')}</b>` : html`<${Btn} kind="dark-line" class="grow" onClick=${() => soundIn.current.click()}>${t('Choose a sound file')}<//>`}</div>
      ${sound && !rec && html`<div style="margin-top:16px"><audio controls src=${soundUrl}></audio><div class="row between"><span class="soft">${sound.name}</span><button class="link" style="color:#f7e7b5" onClick=${() => setSound(null)}>${t('Remove')}</button></div></div>`}
      <input ref=${soundIn} type="file" hidden accept=".wav,.mp3,.ogg,.oga,.opus,.flac,.m4a,.webm" onChange=${(e) => { setSound(e.target.files[0] || null); e.target.value = ''; }}/><//>
    <${Panel} title=${t('Place and time')}><div class="two"><div><label for="place">${t('Place')}</label><input id="place" list="places" maxlength="80" value=${place} onInput=${(e) => { setPlace(e.target.value); setSpot(null); }} placeholder=${t('Type or choose a place')}/><datalist id="places">${Object.keys(me.places).map((p) => html`<option value=${p}/>`)}</datalist><button type="button" class="link" onClick=${here}><${Icon} name="pin" size=${20}/>${t('Use my location')}</button></div>
        <div><label for="at">${t('Time')}</label><input id="at" type="datetime-local" value=${at} onInput=${(e) => setAt(e.target.value)}/></div></div>
      <label id="hb" style="margin-top:12px">${t('What is around it?')}</label><div class="chips" role="group" aria-labelledby="hb">${me.habitats.map((h) => html`<button type="button" class=${`chip edge ${h === habitat ? 'on' : ''}`} aria-pressed=${h === habitat} onClick=${() => setHabitat(h === habitat ? '' : h)}>${t(h)}</button>`)}</div>
      <label for="note" style="margin-top:16px">${t('Anything else you noticed?')}</label><textarea id="note" maxlength="500" value=${note} onInput=${(e) => setNote(e.target.value)}></textarea><//></div>
    <div><${Panel} title=${t('Photo')}><p class="soft">${t('Blurred or half-hidden photos are fine too.')}</p><div style="margin-top:14px">${photo ? html`<div class="preview"><img src=${photoUrl} alt=${t('Photo you added')}/><button type="button" onClick=${() => setPhoto(null)}>${t('Remove')}</button></div>` : html`<button type="button" class="drop" onClick=${() => photoIn.current.click()} onDragOver=${(e) => e.preventDefault()} onDrop=${(e) => { e.preventDefault(); setPhoto(e.dataTransfer.files[0] || null); }}><${Icon} name="cam" size=${34}/>${t('Take or choose a photo')}</button>`}</div>
        <input ref=${photoIn} type="file" hidden accept="image/jpeg,image/png,image/webp" onChange=${(e) => { setPhoto(e.target.files[0] || null); e.target.value = ''; }}/><//>
      ${error && html`<${Note} bad>${error}<//>`}<${Btn} onClick=${send} disabled=${busy || !!rec}>${t(busy ? 'Please wait' : 'Find the animal')}<//></div></div><//>`;
}
function useUrl(f) { const [url, setUrl] = useState(''); useEffect(() => { if (!f) return setUrl(''); const u = URL.createObjectURL(f); setUrl(u); return () => URL.revokeObjectURL(u); }, [f]); return url; }

// ---------- checking
const STEP = { clean: 'Checking the files', picture: 'Looking at the quality', name: 'Looking for a name', place: 'Checking the place', similar: 'Looking for similar findings' };
export function Check({ id }) {
  const [f, setF] = useState(null), [error, setError] = useState('');
  useEffect(() => {
    let on = true, timer;
    const look = async () => { try { const d = await api(`/api/findings/${id}`); if (!on) return; setF(d); const s = d.steps || []; if (!s.length || s.some((x) => x.state === 'now' || x.state === 'todo')) timer = setTimeout(look, CLOUD ? 1500 : 700); } catch (e) { if (on) setError(e.message); } };
    look(); return () => { on = false; clearTimeout(timer); };
  }, [id]);
  const steps = f?.steps?.length ? f.steps : Object.keys(STEP).map((key) => ({ key, state: 'todo' })), busy = !f || steps.some((s) => s.state === 'now' || s.state === 'todo'), wait = steps.some((s) => s.state === 'wait');
  return html`<div class="full check"><picture><source media="(min-width:960px)" srcset="/assets/bg/w_splash.jpg?v=3"/><img src="/assets/bg/splash.jpg?v=3" alt=""/></picture><div class="in"><h1>${t(busy ? 'Looking closely' : wait ? 'Saved and ready' : 'Finished')}</h1>${error && html`<${Note} bad>${error}<//>`}
    <div class="duo"><div class="pic">${f && (f.spectro || f.photo) && html`<${Pic} f=${f} part=${f.spectro ? 'spectro' : 'photo'} alt=""/>`}</div><div class="steps" aria-live="polite"><ol>${steps.map((s) => html`<li class=${s.state}><span class="mark"><i>${s.state === 'done' ? html`<${Icon} name="check" size=${20} w=${2.6}/>` : s.state === 'bad' ? html`<${Icon} name="x" size=${18} w=${2.6}/>` : ''}</i></span><span style="padding-bottom:12px"><b>${t(STEP[s.key])}</b><small>${(s.note || '').split('. ').map((x) => t(x)).join('. ')}</small></span></li>`)}</ol></div></div>
    <div class="row wrap"><${Btn} kind="peach" to=${`finding/${id}`} disabled=${busy}>${t(wait ? 'Open the finding' : 'See the answer')}<//><${Btn} kind="dark-line" to="add">${t('Add another')}<//></div></div></div>`;
}

// ---------- the answer
export function Player({ f, caption }) {
  const a = useRef(), [on, setOn] = useState(false), [at, setAt] = useState(0), long = f.seconds || 0;
  useEffect(() => { if (!on) return; let id; const tick = () => { setAt(a.current ? a.current.currentTime : 0); id = requestAnimationFrame(tick); }; tick(); return () => cancelAnimationFrame(id); }, [on]);
  const flip = () => on ? a.current.pause() : a.current.play().catch(() => say(t('This sound could not be played.')));
  const jump = (e) => { const b = e.currentTarget.getBoundingClientRect(); a.current.currentTime = (e.clientX - b.left) / b.width * (long || a.current.duration); setAt(a.current.currentTime); };
  const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
  return html`<div class="player"><div class="pic" onClick=${jump}>${f.spectro && html`<${Pic} f=${f} part="spectro" alt=${t('Sound picture of the call')}/>`}${at > 0 && long > 0 && html`<i style=${`left:${Math.min(at / long * 100, 100)}%`}></i>`}</div>
    <div class="row"><button type="button" class="round" aria-label=${t(on ? 'Stop the sound' : 'Play the sound')} onClick=${flip}><${Icon} name=${on ? 'pause' : 'play'} w=${2.4}/></button><span class="grow">${caption}</span><span>${clock(on || at ? at : long)}</span></div>
    <audio ref=${a} src=${useFile(f, 'sound')} preload="none" onPlay=${() => setOn(true)} onPause=${() => setOn(false)} onEnded=${() => { setOn(false); setAt(0); }}></audio></div>`;
}
export const Shot = ({ f }) => html`<div class="shot"><${Pic} f=${f} part="photo" alt=${name(f)}/>${(f.boxes || []).map(([x, y, w, h]) => html`<i style=${`left:${x}%;top:${y}%;width:${w}%;height:${h}%`}></i>`)}</div>`;
const SUB = { new: 'Kurinji has no name for this. A scientist should check it.', unsure: 'There may be an animal here, but the clue is too poor to name it.', noise: 'There is no animal here, so it is kept out of the results.', waiting: 'This finding is saved. The animal AI has not looked at it yet.' };
const WHY = { known: 'Why this answer', new: 'Why it may be new', unsure: 'Why it is not sure', noise: 'Why it is noise' };
export function Finding({ id }) {
  const { me } = useStore();
  const [f, error, again] = useLoad(`/api/findings/${id}`);
  if (!f) return html`<${Screen} at="findings" title=${t('Finding')} back="findings"><${Wait} error=${error} again=${again}/><//>`;
  const send = async () => { try { await api(`/api/findings/${id}/send`, { method: 'POST' }); say(t('Sent. A scientist will see it in Check first.')); again(); } catch (e) { say(e.message); } };
  const remove = async () => { if (confirm(t('Delete this finding? This cannot be undone.'))) try { await api(`/api/findings/${id}`, { method: 'DELETE' }); go('findings'); } catch (e) { say(e.message); } };
  const p = f.priority || {}, science = me.role !== 'officer';
  return html`<${Screen} at="findings" plain up><${A} to="findings" class="link" style="align-self:flex-start"><${Icon} name="back" w=${2.2}/>${t('Findings')}<//>
    <div class="cols"><div>${f.photo && html`<${Shot} f=${f}/>`}${f.sound && html`<${Player} f=${f} caption=${placeTime(f)}/>`}
      <div class="titleblock narrow"><${Title} f=${f}/></div>
      ${f.reasons.length > 0 && html`<${Panel} title=${t(WHY[f.kind] || 'Why this answer')}><div class="facts">${f.reasons.map((r) => html`<${Fact} icon=${r.icon} title=${why(r, 'title')} text=${why(r, 'text')} soft=${r.soft}/>`)}</div><${Explain} key=${`${f.id}${f.kind}`} f=${f}/><//>`}
      ${f.names.length > 0 && html`<${Panel} title=${t('Names it checked')}><div class="facts">${f.names.map(([n, v], i) => html`<${Meter} name=${t(n)} value=${percent(v)} part=${v} pale=${i > 0}/>`)}</div>${f.about && f.kind === 'known' && html`<p class="soft" style="margin-top:12px">${t(f.about)}</p>`}<//>`}</div>
    <div><div class="titleblock wide" style="padding:0"><${Title} f=${f}/></div>
      ${p.clear != null && html`<${Panel} tone="warm" title=${t('Check this first')}><div class="facts"><${Meter} name=${t('How clear it is')} value=${level(p.clear)} part=${p.clear}/><${Meter} name=${t('How often it comes')} value=${level(p.often)} part=${p.often}/><${Meter} name=${t('How unusual it is')} value=${level(p.unusual)} part=${p.unusual}/></div><//>`}
      ${f.kind === 'waiting' && html`<${Btn} to=${`check/${f.id}`} kind="line" icon="clock">${t('See the steps')}<//>`}
      ${f.kind !== 'known' && (science ? html`<${Btn} kind="hot" icon="flag" to=${`review/${f.id}`}>${t('Give my answer')}<//>` : html`<${Btn} kind="hot" icon="flag" onClick=${send} disabled=${!!f.sent}>${t(f.sent ? 'Sent to scientist' : 'Send to scientist')}<//>`)}
      ${f.group_name && html`<${Btn} kind="line" icon="group" to="unknowns">${t('See similar findings')}<//>`}
      <${Btn} kind="line" icon="chat" to=${`ask/${f.id}`}>${t('Ask about this')}<//>
      <${Panel} tone="list"><div class="rows"><${Pair} name=${t('Place')}>${f.place ? t(f.place) : t('Place not known')}${f.hidden ? html`<br/><span class="soft" style="font-size:16px;font-weight:400">${t('The exact spot is hidden to keep this animal safe.')}</span>` : f.lat != null ? ` (${f.lat.toFixed(3)}, ${f.lon.toFixed(3)})` : ''}<//>${f.habitat && html`<${Pair} name=${t('What is around it?')}>${t(f.habitat)}<//>`}${f.note && html`<${Pair} name=${t('Note')}>${f.note}<//>`}${f.review && html`<${Pair} name=${t('Checked by')}>${f.review.name}<//>`}
        <${A} to=${`proof/${f.id}`} class="item"><${Icon} name="shield" size=${24}/><span class="text"><b>${t('Proof record')}</b></span><${Icon} name="next" w=${2}/><//></div><//>
      ${me.role === 'admin' && html`<button class="link" style="align-self:center" onClick=${remove}><${Icon} name="trash" size=${20}/>${t('Delete this finding')}</button>`}</div></div><//>`;
}
function Explain({ f }) {
  const { lang } = useStore(), [a, setA] = useState(null), [busy, setBusy] = useState(false);
  useEffect(() => setA(null), [lang]);
  const ask = async () => { setBusy(true); try { setA(await api(`/api/explain/${f.id}?lang=${lang}`)); } catch (e) { say(e.message); } setBusy(false); };
  return a ? html`<div class="told"><p>${a.text}</p><div class="row between"><span class="soft">${t('Written by {n}', { n: t(a.by) })}</span><button type="button" class="round" style="width:44px;height:44px;background:#eef4eb;color:#1d6b45" aria-label=${t('Read this answer aloud')} onClick=${() => speak(a.text)}><${Icon} name="say"/></button></div></div>`
    : html`<button type="button" class="link" style="margin-top:14px" onClick=${ask} disabled=${busy}><${Icon} name="chat" size=${20}/>${t(busy ? 'Writing' : 'Explain in simple words')}</button>`;
}
const Title = ({ f }) => html`<div class="row wrap"><${Badge} kind=${f.kind}/>${f.sample ? html`<span class="sample">${t('Sample')}</span>` : ''}</div><h1>${name(f)}</h1><p>${f.kind === 'known' ? (f.review?.answer === 'name' ? t('Named by a scientist.') : html`${f.sci && html`<i>${f.sci}</i>. `}${f.sure != null && t('{n} sure, using all the clues.', { n: percent(f.sure) })}`) : t(SUB[f.kind])}</p>`;

// ---------- list
export function Findings({ kind = 'all' }) {
  const [list, error, again] = useLoad('/api/findings'), [q, setQ] = useState(''), [show, setShow] = useState(40);
  const find = q.trim().toLowerCase();
  const rows = (list || []).filter((f) => (kind === 'all' || f.kind === kind) && (!find || [f.title, name(f), f.sci, f.place, f.place && t(f.place), f.habitat].some((x) => x && x.toLowerCase().includes(find))));
  return html`<${Screen} at="findings" title=${t('Findings')} sub=${list && t('{n} in total', { n: list.length })}>
    <div class="row wrap"><div class="grow" style="position:relative;flex:1 1 260px"><span class="soft" style="position:absolute;left:16px;top:16px"><${Icon} name="search"/></span><input type="search" style="border:0;border-radius:27px;padding-left:48px" aria-label=${t('Search findings')} placeholder=${t('Search an animal or a place')} value=${q} onInput=${(e) => setQ(e.target.value)}/></div>
      <div class="chips" role="group" aria-label=${t('Show')}>${['all', ...Object.keys(KIND)].filter((k) => k !== 'waiting' || kind === k || (list || []).some((f) => f.kind === 'waiting')).map((k) => html`<button type="button" class=${`chip ${k === kind ? 'on' : ''}`} aria-pressed=${k === kind} onClick=${() => go(k === 'all' ? 'findings' : `findings/${k}`)}>${t(k === 'all' ? 'All' : KIND[k][0])}</button>`)}</div></div>
    ${!list ? html`<${Wait} error=${error} again=${again}/>` : !rows.length ? html`<${Panel}><div class="empty">${t(find ? 'Nothing matches your search.' : 'Nothing here yet.')}<${Btn} kind="line" to="add" icon="plus">${t('Add a finding')}<//></div><//>` : html`
    <div class="narrow"><${Panel} tone="list"><div class="rows">${rows.slice(0, show).map((f) => html`<${A} to=${`finding/${f.id}`} class="item"><${Thumb} f=${f}/><span class="text" style="align-items:flex-start;gap:3px"><b>${name(f)}</b><small>${placeTime(f)}</small><${Badge} kind=${f.kind}/></span><//>`)}</div><//></div>
    <div class="wide panel scroll" style="padding:0"><table><thead><tr>${['Finding', 'Place', 'Time', 'Clue', 'How sure', 'Answer'].map((h) => html`<th scope="col">${t(h)}</th>`)}</tr></thead><tbody>${rows.slice(0, show).map((f) => html`<tr><th scope="row"><${A} to=${`finding/${f.id}`} class="item" style="padding:0;gap:16px"><${Thumb} f=${f}/><b>${name(f)}</b><//></th><td>${f.place ? t(f.place) : t('Not known')}</td><td>${when2(f)}</td><td>${t(f.photo && f.sound ? 'Both' : f.photo ? 'Photo' : 'Sound')}</td><td>${f.sure != null ? percent(f.sure) : '–'}</td><td><${Badge} kind=${f.kind}/></td></tr>`)}</tbody></table></div>
    ${rows.length > show && html`<${Btn} kind="line" class="self" onClick=${() => setShow(show + 60)}>${t('Show more')}<//>`}`}<//>`;
}
const when2 = (f) => placeTime({ ...f, place: null }).split(', ').slice(1).join(', ');
