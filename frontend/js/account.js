// People, data and model, profile and settings.
import { A, Avatar, Btn, Fact, Icon, Note, Pair, Panel, Pick, Switch, Wait, api, go, html, say, set, store, t, useLang, useLoad, useStore, when } from './core.js';
import { useRef, useState } from '/assets/vendor/preact-htm.js';
import { Screen } from './frame.js';

const ROLE = { officer: 'Forest officer', scientist: 'Scientist', admin: 'Admin' };
async function out() { await api('/api/logout', { method: 'POST' }).catch(() => {}); set({ me: null }); go('login'); }
const LogOut = () => html`<${Btn} kind="line" icon="logout" onClick=${out}>${t('Log out')}<//>`;
const Go = ({ icon, to, children }) => html`<${A} to=${to} class="item"><${Icon} name=${icon} size=${24}/><span class="text"><b style="font-weight:500">${children}</b></span><${Icon} name="next" w=${2}/><//>`;
const onlyAdmin = (at, title) => html`<${Screen} at=${at} title=${title} back="home"><${Note}>${t('Only an admin can open this page.')}<//><//>`;

export function People() {
  const { me } = useStore();
  const [list, error, again] = useLoad('/api/people'), [edit, setEdit] = useState(null), [made, setMade] = useState(null), box = useRef();
  if (me.role !== 'admin') return onlyAdmin('people', t('People'));
  const open = (p) => { setMade(null); setEdit(p); setTimeout(() => box.current?.showModal()); };
  const status = (p) => html`<span style=${`font-weight:600;${p.active ? '' : 'color:#5a6e61'}`}>${t(p.active ? 'Can log in' : 'Switched off')}</span>`;
  return html`<${Screen} at="people" title=${t('People')} sub=${t('Only an admin can give someone a login.')} back="profile" side=${html`<${Btn} icon="plus" onClick=${() => open({ uid: '', name: '', role: 'officer', area: '' })}>${t('Add a person')}<//>`}>
    ${!list ? html`<${Wait} error=${error} again=${again}/>` : html`<div class="narrow"><${Panel} tone="list"><div class="rows">${list.map((p) => html`<button type="button" class="item" onClick=${() => open(p)}><${Avatar} who=${p.name}/><span class="text"><b>${p.name}</b><small>${t(ROLE[p.role])}, ${t(p.area)}</small>${status(p)}</span><span class="link">${t('Edit')}</span></button>`)}</div><//></div>
    <div class="wide panel scroll" style="padding:0"><table><thead><tr>${['Name', 'Role', 'Area', 'Last seen', 'Access', 'Change'].map((h) => html`<th scope="col">${t(h)}</th>`)}</tr></thead><tbody>${list.map((p) => html`<tr><th scope="row"><div class="row"><${Avatar} who=${p.name}/><b style="font-size:20px;font-weight:600">${p.name}</b></div></th><td>${t(ROLE[p.role])}</td><td>${t(p.area)}</td><td>${p.last_seen ? when(p.last_seen) : t('Never')}</td><td>${status(p)}</td><td><button type="button" class="link" aria-label=${`${t('Edit')} ${p.name}`} onClick=${() => open(p)}>${t('Edit')}</button></td></tr>`)}</tbody></table></div>`}
    <dialog ref=${box} onClose=${() => { setEdit(null); setMade(null); }}>${edit && (made ? html`<div class="stack"><h2>${t('Login for {n}', { n: made.uid })}</h2><p>${t('Write this down now. It is shown only once.')}</p><div class="panel warm"><${Pair} name=${t('User ID')}>${made.uid}<//><${Pair} name=${t('Password')}>${made.password}<//></div><${Btn} onClick=${() => box.current.close()}>${t('Done')}<//></div>` : html`<${Person} p=${edit} me=${me} done=${(r) => { again(); r ? setMade(r) : box.current.close(); }} close=${() => box.current.close()}/>`)}</dialog><//>`;
}
function Person({ p, me, done, close }) {
  const [v, setV] = useState({ uid: p.uid, name: p.name, role: p.role, area: p.area }), [wrong, setWrong] = useState(''), fresh = !p.id;
  const put = (k) => (e) => setV({ ...v, [k]: e.target.value });
  const send = async (more = {}) => { setWrong(''); try { const { uid, ...rest } = v; const r = fresh ? await api('/api/people', { method: 'POST', json: { ...rest, uid: uid.trim().toLowerCase(), area: rest.area || 'All areas' } }) : await api(`/api/people/${p.id}`, { method: 'PATCH', json: { ...rest, ...more } }); done(r.password ? { uid: r.uid || p.uid, password: r.password } : null); } catch (e) { setWrong(e.message); } };
  return html`<form class="stack" onSubmit=${(e) => { e.preventDefault(); send(); }}><h2>${t(fresh ? 'Add a person' : 'Edit person')}</h2>
    <div><label for="p1">${t('User ID')}</label><input id="p1" required disabled=${!fresh} pattern="[A-Za-z0-9._\\-]{3,30}" title=${t('3 to 30 letters or numbers, no spaces')} value=${v.uid} onInput=${put('uid')}/></div><div><label for="p2">${t('Name')}</label><input id="p2" required maxlength="80" value=${v.name} onInput=${put('name')}/></div>
    <div><label for="p3">${t('Role')}</label><select id="p3" disabled=${p.id === me.id} value=${v.role} onChange=${put('role')}>${Object.entries(ROLE).map(([k, n]) => html`<option value=${k}>${t(n)}</option>`)}</select></div><div><label for="p4">${t('Area')}</label><input id="p4" maxlength="80" placeholder=${t('All areas')} value=${v.area} onInput=${put('area')}/></div>
    ${wrong && html`<${Note} bad>${wrong}<//>`}<button class="btn pri">${t('Save')}</button>${!fresh && html`<div class="row between wrap"><button type="button" class="link" onClick=${() => send({ new_password: true })}>${t('Make a new password')}</button>${p.id !== me.id && html`<button type="button" class="link" onClick=${() => send({ active: !p.active })}>${t(p.active ? 'Switch off login' : 'Switch on login')}</button>`}</div>`}<button type="button" class="link" style="align-self:center" onClick=${close}>${t('Close')}</button></form>`;
}

const CLEAN = [['copy', 'Same file saved twice'], ['name', 'Two names for one animal'], ['missing', 'Place or time missing'], ['broken', 'Broken files set aside']];
const WRITERS = [['gemini', 'Gemini', 'Best answers. Needs internet'], ['adaption', 'Adaption', 'Uses your Adaption credits. If it is busy, Gemini answers'], ['offline', 'Offline model', 'Works without internet']];
export function Data() {
  const { me } = useStore();
  const [d, error, again] = useLoad('/api/data'), [busy, setBusy] = useState(false), [done, setDone] = useState(null), pick = useRef();
  if (me.role !== 'admin') return onlyAdmin('data', t('Data and model'));
  if (!d) return html`<${Screen} at="data" title=${t('Data and model')} back="profile"><${Wait} error=${error} again=${again}/><//>`;
  const send = async (files) => { if (!files.length) return; setBusy(true); setDone(null); const form = new FormData(); [...files].forEach((f) => form.append('files', f)); try { setDone(await api('/api/data', { method: 'POST', body: form })); again(); } catch (e) { say(e.message); } setBusy(false); };
  const choose = async (writer) => { try { await api('/api/data', { method: 'PATCH', json: { writer } }); again(); } catch (e) { say(e.message); } };
  const tests = [['known', 'Known animals named right'], ['unknown', 'Unknown animals caught'], ['noise', 'Noise ignored'], ['wrong', 'Wrong names given']];
  return html`<${Screen} at="data" title=${t('Data and model')} back="profile"><div class="cols"><div>
    <${Panel} title=${t('Files in Kurinji')}><div class="row wrap" style="gap:10px 34px">${[['sounds', d.sounds], ['photos', d.photos], ['with a place', d.places], ['with a name to test', d.labels]].map(([n, v]) => html`<div><div style="font-size:36px;line-height:1.15;font-weight:600">${v}</div><span class="soft">${t(n)}</span></div>`)}</div>
      <p class="soft" style="margin:16px 0">${t('Choose photos, sounds, a CSV with their details, or one zip file with everything.')}</p><${Btn} icon="plus" class="self" onClick=${() => pick.current.click()} disabled=${busy}>${t(busy ? 'Cleaning the files' : 'Add a dataset')}<//><input ref=${pick} type="file" multiple hidden accept=".jpg,.jpeg,.png,.webp,.wav,.mp3,.ogg,.oga,.opus,.flac,.m4a,.webm,.csv,.tsv,.zip" onChange=${(e) => { send(e.target.files); e.target.value = ''; }}/>
      ${done && html`<div style="margin-top:16px"><${Note} icon="check">${t('{a} added, {c} copies removed, {b} broken files set aside.', { a: done.added, c: done.copy, b: done.broken })}<//></div>`}<//>
    <${Panel} title=${t('Model test')}><div class="scroll"><table><thead><tr>${['Test', 'Model alone', 'Kurinji', 'After people teach it'].map((h) => html`<th scope="col" style="padding-left:0">${t(h)}</th>`)}</tr></thead><tbody>${tests.map(([k, n]) => html`<tr><th scope="row" style="padding-left:0">${t(n)}</th><td style="padding-left:0">${d.test?.before?.[k] ?? '–'}</td><td style="padding-left:0">${d.test?.after?.[k] ?? '–'}</td><td style="padding-left:0">${d.test?.taught?.[k] ?? '–'}</td></tr>`)}</tbody></table></div><p class="soft" style="margin-top:8px">${d.test && t('Tested on {k} known, {u} unknown and {n} noise files. Unknown means that the models never learned this animal.', { k: d.test.n.known, u: d.test.n.unknown, n: d.test.n.noise })} ${d.test?.fresh ? t('These files were not used to set the rules.') : ''}${d.test ? '' : t('Scores appear here after you add files with a name to test.')}</p><//></div>
    <div><${Panel} title=${t('What was cleaned')}><div class="rows">${CLEAN.map(([k, n]) => html`<div class="row between" style="padding:11px 0"><span>${t(n)}</span><b style="font-weight:600">${d.cleaned[k] || 0}</b></div>`)}</div><//>
      <${Panel} title=${t('The animal AI')}><${Fact} icon=${d.ai === 'ready' ? 'check' : 'clock'} title=${t({ ready: 'Ready', loading: 'Waking up', photo: 'Waking up' }[d.ai] || 'Not running')} text=${t(d.ai === 'ready' ? 'SpeciesNet looks at photos, BirdNET listens to sounds' : d.ai === 'off' ? 'Close Kurinji and start it again' : 'This takes about a minute')}/><//>
      <${Panel} title=${t('Who writes the answers')}><div class="stack tight">${WRITERS.map(([k, a, b]) => html`<${Pick} on=${d.writer === k} title=${t(a)} text=${t(b)} onClick=${() => choose(k)}/>`)}</div><//></div></div><//>`;
}

export function Profile() {
  const { me: old } = useStore(), [fresh] = useLoad('/api/me'), me = fresh || old, n = me.added, sum = Object.values(n).reduce((a, b) => a + b, 0);
  return html`<${Screen} at="profile" plain up><div class="row" style="gap:20px;padding-top:24px"><${Avatar} who=${me.name} size=${88}/><div><h1>${me.name}</h1><p style="font-size:18px;color:#23402f">${t(ROLE[me.role])}</p></div></div>
    <div class="cols"><div><${Panel} title=${t('Your work')}><div class="facts"><${Fact} icon="list" title=${t('{n} findings added', { n: sum })} text=${sum ? t('{a} known, {b} maybe new, {c} others', { a: n.known || 0, b: n.new || 0, c: sum - (n.known || 0) - (n.new || 0) }) : t('Add your first one today')}/><${Fact} icon="flag" title=${t('{n} findings checked', { n: me.checked })} text=${me.last_check ? when(me.last_check) : t('Nothing checked yet')}/></div><//>
      <${Panel} tone="list"><div class="rows"><${Go} icon="gear" to="settings">${t('Settings')}<//>${me.role === 'admin' && html`<${Go} icon="people" to="people">${t('People')}<//><${Go} icon="db" to="data">${t('Data and model')}<//>`}<${Go} icon="flag" to="review">${t('Check first')}<//><${Go} icon="map" to="map">${t('Map and trends')}<//></div><//></div>
    <div><${Panel} tone="list"><div class="rows"><${Pair} name=${t('User ID')}>${me.uid}<//><${Pair} name=${t('Area')}>${t(me.area)}<//><${Pair} name=${t('Language')}>${{ en: 'English', ta: 'தமிழ்', hi: 'हिन्दी' }[store.lang]}<//></div><//><${LogOut}/></div></div><//>`;
}

const CREDIT = [['Elephant', 'Tisha Mukherjee', 'CC BY-SA 4.0'], ['Spotted deer', 'Yathin S Krishnappa', 'CC BY-SA 3.0'], ['Gaur, leopard', 'Charles J. Sharp', 'CC BY-SA 4.0'], ['Lion-tailed macaque', 'William Crochot', 'CC BY-SA 4.0'], ['Whistling thrush sound', 'T. R. Shankar Raman', 'CC BY-SA 4.0']];
export function Settings() {
  const { me, lang } = useStore();
  const flip = (k) => async () => { try { set({ me: { ...store.me, prefs: await api('/api/me', { method: 'PATCH', json: { [k]: !me.prefs[k] } }) } }); } catch (e) { say(e.message); } };
  const hide = async () => { try { await api('/api/data', { method: 'PATCH', json: { hide_places: !me.hide_places } }); set({ me: { ...store.me, hide_places: !me.hide_places } }); } catch (e) { say(e.message); } };
  return html`<${Screen} at="settings" title=${t('Settings')} back="profile"><div class="cols even"><div>
    <${Panel} title=${t('Language and voice')}><div class="tabs ink" role="group" aria-label=${t('Language')}>${[['en', 'English'], ['ta', 'தமிழ்'], ['hi', 'हिन्दी']].map(([k, n]) => html`<button type="button" lang=${k} class=${k === lang ? 'on' : ''} aria-pressed=${k === lang} onClick=${() => useLang(k)}>${n}</button>`)}</div>
      <${Switch} on=${me.prefs.read} title=${t('Read answers aloud')} text=${t('In the language you choose')} onClick=${flip('read')}/><${Switch} on=${me.prefs.big} title=${t('Bigger text')} text=${t('Easier to read outdoors')} onClick=${flip('big')}/><//>
    <${Panel} title=${t('Alerts')}><${Switch} on=${me.prefs.alerts ?? true} title=${t('Show a dot for new alerts')} text=${t('On the bell at the top')} onClick=${async () => { try { set({ me: { ...store.me, prefs: await api('/api/me', { method: 'PATCH', json: { alerts: !(me.prefs.alerts ?? true) } }) } }); } catch (e) { say(e.message); } }}/><//>
    ${me.role === 'admin' && html`<${Panel} title=${t('Safety')}><${Switch} on=${me.hide_places} title=${t('Hide exact places of rare animals')} text=${t('Officers see only the rough area')} onClick=${hide}/><//>`}</div>
    <div><${Panel} title=${t('Photo and sound credits')}><p class="soft">${t('Sample files are from Wikimedia Commons. They were cropped, darkened or shortened.')}</p><div class="rows" style="margin-top:8px">${CREDIT.map(([a, b, c]) => html`<div style="padding:8px 0">${t(a)}: ${b}, ${c}</div>`)}</div><//><${LogOut}/></div></div><//>`;
}
