// Splash, language and login.
import { Btn, Icon, Logo, Note, api, go, html, set, store, t, useLang, useStore } from './core.js';
import { useEffect, useState } from '/assets/vendor/preact-htm.js';
import { Full } from './frame.js';

export const Splash = () => html`<${Full} bg=${['splash', 'splash']} class="splash">
  <div class="lock"><${Logo} size=${92} light/><h1>Kurinji</h1></div><p class="ta" lang="ta">குறிஞ்சி</p>
  <p class="tag">${t('Hear the forest. Find what has no name yet.')}</p>
  <${Btn} kind="peach" to=${store.me ? 'home' : 'language'}>${t('Get started')}<//><//>`;

const LANGS = [['en', 'English', ''], ['ta', 'தமிழ்', 'Tamil'], ['hi', 'हिन्दी', 'Hindi']];
export function Language() {
  const { lang, me } = useStore();
  return html`<${Full} bg=${['language', 'language']} class="lang"><div class="top"><${Logo} size=${56}/><h1>${t('Choose your language')}</h1></div>
    <div class="night-box">${LANGS.map(([id, own, en]) => html`<button type="button" class=${id === lang ? 'on' : ''} aria-pressed=${id === lang} onClick=${() => useLang(id)}><b lang=${id}>${own}</b><span>${en}</span><${Icon} name="check" w=${2.6}/></button>`)}</div>
    <${Btn} kind="peach" to=${me ? 'settings' : 'login'}>${t('Continue in English')}<//><//>`;
}

const ROLES = [['officer', 'officer01', 'Forest officer', 'Add sounds and photos from the forest.'], ['scientist', 'scientist01', 'Scientist', 'Check the findings that may be new.'], ['admin', 'admin01', 'Admin', 'Manage people, data and the model.']];
export function Login() {
  const [role, setRole] = useState(0), [uid, setUid] = useState('officer01'), [pw, setPw] = useState(''), [show, setShow] = useState(false);
  const [words, setWords] = useState({}), [demo, setDemo] = useState([]), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  // In demo mode the login is filled in for each role, so judges can just press Log in.
  const fill = (i, w = words, d = demo) => {
    const one = d.find((x) => x.role === ROLES[i][0]);
    setUid(one ? one.uid : ROLES[i][1]); setPw(one ? one.password : w[ROLES[i][1]] || '');
  };
  useEffect(() => { api('/api/demo').then((d) => { setWords(d.logins || {}); setDemo(d.demo || []); fill(0, d.logins || {}, d.demo || []); }, (e) => setError(e.message)); }, []);
  const pick = (i) => { setRole(i); fill(i); setError(''); };
  const enter = async (e) => {
    e.preventDefault(); setBusy(true); setError('');
    try {
      await api('/api/login', { method: 'POST', json: { uid, password: pw } });
      const me = await api('/api/me');
      set({ me });
      if (store.lang !== (me.prefs.lang || 'en')) useLang(store.lang);
      go('home');
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  };
  return html`<${Full} bg=${['login', 'login']} class="login"><div class="title"><${Logo} size=${56}/><h1>${t('Welcome back')}</h1><p>${t('For forest officers, scientists and admins only.')}</p></div>
    <div class="card"><div class="tabs" role="group" aria-label=${t('Who is logging in')}>${ROLES.map((r, i) => html`<button type="button" class=${i === role ? 'on' : ''} aria-pressed=${i === role} onClick=${() => pick(i)}>${t(r[2])}</button>`)}</div>
      <form onSubmit=${enter}><p class="soft">${t(ROLES[role][3])}</p>
        ${demo.length > 0 && html`<${Note} icon="check">${t('Demo login filled in. Just press Log in.')}<//>`}
        <div><label for="uid">${t('User ID')}</label><input id="uid" autocomplete="username" autocapitalize="none" required value=${uid} onInput=${(e) => setUid(e.target.value)}/></div>
        <div><label for="pw">${t('Password')}</label><div class="pw"><input id="pw" type=${show ? 'text' : 'password'} autocomplete="current-password" required value=${pw} onInput=${(e) => setPw(e.target.value)}/><button type="button" onClick=${() => setShow(!show)}>${t(show ? 'Hide' : 'Show')}</button></div></div>
        ${error && html`<${Note} bad>${error}<//>`}
        <button class="btn pri" disabled=${busy}>${t(busy ? 'Please wait' : 'Log in')}</button><p class="soft center">${t('Forgot it? Ask your admin for a new one.')}</p></form></div><//>`;
}
