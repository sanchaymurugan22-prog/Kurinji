// Shared tools: talking to the server, languages, and small building blocks used on every screen.
import { html, useState, useEffect, useRef } from '/assets/vendor/preact-htm.js';
import { ICONS } from './icons.js';
import { WORDS } from './words.js';

// ---------- one small store for the whole app
export const store = { me: null, lang: 'en', seen: 0, toast: '' };
const listeners = new Set();
export function set(change) { Object.assign(store, change); listeners.forEach((f) => f()); }
export function useStore() {
  const [, again] = useState(0);
  useEffect(() => { const f = () => again((n) => n + 1); listeners.add(f); return () => listeners.delete(f); }, []);
  return store;
}

// ---------- languages. English text is the key; words.js holds Tamil and Hindi.
export function t(text, fill) {
  const unknown = /^Unknown (\d+)$/.exec(text || '');                   // Unknown 4, Unknown 5 ... are made by the AI
  if (unknown) [text, fill] = ['Unknown {n}', { n: unknown[1] }];
  let out = (store.lang !== 'en' && (WORDS[text] || store.me?.animals?.[text])?.[store.lang === 'ta' ? 0 : 1]) || text || '';
  for (const k in fill || {}) out = out.replace(`{${k}}`, fill[k]);
  return out;
}
// A reason from the AI: its words are translated, and so are the animal names inside it.
export const why = (r, part) => t(r[part], Object.fromEntries(Object.entries(r.fill || {}).map(([k, v]) => [k, typeof v === 'string' ? t(v) : v])));
const LOCALE = { en: 'en-IN', ta: 'ta-IN', hi: 'hi-IN' };
export const locale = () => LOCALE[store.lang];
export function when(iso, style = 'both') {
  if (!iso) return t('Time not known');
  const d = new Date(iso), day = { day: 'numeric', month: 'short' }, time = { hour: 'numeric', minute: '2-digit' };
  return new Intl.DateTimeFormat(locale(), style === 'time' ? time : { ...day, ...time }).format(d);
}
export function useLang(code) {
  set({ lang: code });
  document.documentElement.lang = code;
  try { localStorage.setItem('kurinji-lang', code); } catch { /* private window */ }
  if (store.me) api('/api/me', { method: 'PATCH', json: { lang: code } }).catch(() => {});
}

// ---------- server. On the website (Firebase), cloud.js answers instead of the server.
export const CLOUD = /\.(web\.app|firebaseapp\.com)$/.test(location.hostname);
const cloud = CLOUD ? import('./cloud.js') : null;
export async function api(url, { json, ...more } = {}) {
  if (json) { more.body = JSON.stringify(json); more.headers = { 'Content-Type': 'application/json' }; }
  if (CLOUD) try { return await (await cloud).ask(url, more); } catch (e) {
    if (e.status === 401 && store.me) { set({ me: null }); go('login'); }
    throw new Error(t(e.message));
  }
  let reply;
  try { reply = await fetch(url, more); } catch { throw new Error(t('The Kurinji server is not running. Start it and try again.')); }
  const data = await reply.json().catch(() => ({}));
  if (!reply.ok) {
    if (reply.status === 401 && store.me) { set({ me: null }); go('login'); }
    const why = typeof data.detail === 'string' ? data.detail : 'Please check what you typed.';
    throw new Error(t(why));
  }
  return data;
}
export const file = (f, part) => `/api/findings/${f.id}/${part}${part === 'spectro' ? '?forest' : ''}`;
// The address of a photo or sound. On the website it is read from Firestore first, so it comes a moment later.
export function useFile(f, part, wait) {
  const [url, setUrl] = useState(CLOUD ? undefined : file(f, part));
  useEffect(() => {
    if (!CLOUD) return setUrl(file(f, part));
    if (wait) return;
    let on = true;
    cloud.then((c) => c.picture(f.id, part)).then((u) => on && setUrl(u), () => {});
    return () => { on = false; };
  }, [f.id, part, wait, f[part]]);
  return url;
}
export const Pic = ({ f, part, ...more }) => html`<img src=${useFile(f, part)} ...${more}/>`;
// Loads something when a screen opens. Returns [data, error, load again].
export function useLoad(url) {
  const [state, setState] = useState([null, '']);
  const load = () => api(url).then((d) => setState([d, '']), (e) => setState(([d]) => [d, e.message]));
  useEffect(() => { setState([null, '']); load(); }, [url]);
  return [...state, load];
}

// ---------- moving between screens
export const go = (to) => { location.hash = `#/${to}`; };
export const A = ({ to, children, ...more }) => html`<a href=${`#/${to}`} ...${more}>${children}</a>`;
let timer;
export function say(text) { set({ toast: text }); clearTimeout(timer); timer = setTimeout(() => set({ toast: '' }), 4200); }

// ---------- building blocks
export const Icon = ({ name, size = 22, w = 1.9 }) => html`<svg width=${size} height=${size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
  stroke-width=${w} stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" dangerouslySetInnerHTML=${{ __html: ICONS[name] }}></svg>`;
const PETAL = 'M50 46 C39 40 30 25 36 12 C39 5 46 5 50 10 C54 5 61 5 64 12 C70 25 61 40 50 46Z';
let logos = 0;
export function Logo({ size, light }) {
  const [id] = useState(() => `ridge${logos++}`);
  return html`<svg class="logo" width=${size} height=${size} viewBox="4 4 92 92" role="img" aria-label="Kurinji" style="flex:none">
    <defs><mask id=${id}><rect width="100" height="100" fill="#fff"/><path d="M-2 76L20 65L34 73L52 61L72 73L102 60" fill="none" stroke="#000" stroke-width="4"/></mask></defs>
    <g fill=${light ? '#c9c2ff' : '#5e51c9'} mask=${`url(#${id})`}>${[0, 72, 144, 216, 288].map((a) => html`<path d=${PETAL} transform=${`rotate(${a} 50 52)`}/>`)}</g>
    <circle cx="50" cy="52" r="5.4" fill=${light ? '#ffd873' : '#f5bd4a'}/></svg>`;
}
export const KIND = {
  known: ['Known', 'check'], new: ['Maybe new', 'spark'], unsure: ['Not sure', 'q'], noise: ['Noise', 'wave'], waiting: ['Waiting for AI', 'clock'],
};
export const Badge = ({ kind }) => html`<span class=${`badge ${kind}`}><${Icon} name=${KIND[kind][1]} size=${18} w=${2.2}/>${t(KIND[kind][0])}</span>`;
export const Btn = ({ kind = 'pri', icon, to, children, class: c = '', ...more }) => {
  const inside = html`${icon && html`<${Icon} name=${icon} w=${2}/>`}${children}`;
  return to ? html`<a class=${`btn ${kind} ${c}`} href=${`#/${to}`} ...${more}>${inside}</a>` : html`<button type="button" class=${`btn ${kind} ${c}`} ...${more}>${inside}</button>`;
};
export const Panel = ({ title, side, tone = '', children }) => html`<section class=${`panel ${tone}`}>
  ${title && (side ? html`<div class="row between"><h2>${title}</h2>${side}</div>` : html`<h2>${title}</h2>`)}${children}</section>`;
export const Fact = ({ icon, title, text, soft }) => html`<div class=${`fact ${soft ? 'dim' : ''}`}><${Icon} name=${icon} size=${23} w=${2}/><div><b>${title}</b><span>${text}</span></div></div>`;
export const Meter = ({ name, value, part, pale }) => html`<div class="meter"><div><span>${name}</span><b>${value}</b></div><div class="bar"><i class=${pale ? 'pale' : ''} style=${`width:${Math.round(part * 100)}%`}></i></div></div>`;
export const Pair = ({ name, children }) => html`<div class="pair"><small>${name}</small><b>${children}</b></div>`;
export const Pick = ({ on, title, text, ...more }) => html`<button type="button" class=${`pick ${on ? 'on' : ''}`} aria-pressed=${!!on} ...${more}><i></i><span><b>${title}</b><small>${text}</small></span></button>`;
export const Switch = ({ on, title, text, ...more }) => html`<button type="button" role="switch" class="switch" aria-checked=${on ? 'true' : 'false'} ...${more}><span class="grow"><b>${title}</b><small>${text}</small></span><i></i></button>`;
export const Note = ({ icon = 'q', bad, children }) => html`<div class=${`note ${bad ? 'bad' : ''}`} role=${bad ? 'alert' : 'status'}><${Icon} name=${icon}/><div>${children}</div></div>`;
export const Wait = ({ error, again }) => error ? html`<${Note} bad>${error} ${again && html`<button class="link" onClick=${again}>${t('Try again')}</button>`}<//>` : html`<div class="empty"><span class="spin"></span>${t('Loading')}</div>`;
export function Thumb({ f }) {
  const box = useRef(), [wait, setWait] = useState(CLOUD), src = useFile(f, CLOUD ? 'thumb' : f.photo ? 'photo' : 'spectro', wait);
  useEffect(() => {                                              // on the website, load it only when it comes near the screen
    if (!wait || !box.current) return;
    const eye = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) { setWait(false); eye.disconnect(); } }, { rootMargin: '200px' });
    eye.observe(box.current); return () => eye.disconnect();
  }, [wait]);
  return (f.photo || f.spectro) && src ? html`<img class="thumb" src=${src} alt="" loading="lazy"/>` : html`<span class="thumb" ref=${box}></span>`;
}
export const name = (f) => t(f.title);
export const placeTime = (f, style) => [f.place ? t(f.place) : t('Place not known'), when(f.taken_at, style)].join(', ');
export const percent = (n) => `${Math.round(n * 100)}%`;
export const Avatar = ({ who, size = 46 }) => html`<span class="avatar" style=${`width:${size}px;height:${size}px;font-size:${Math.round(size * 0.44)}px`}>${(who || '?').trim()[0].toUpperCase()}</span>`;
export const weight = (f) => { const p = f.priority || {}; return ((p.clear || 0) + (p.often || 0) + (p.unusual || 0)) / 3; };
export const level = (n) => t(n > 0.9 ? 'Very high' : n > 0.7 ? 'High' : n > 0.4 ? 'Medium' : 'Low');

// Reads text aloud in the chosen language. Pressing it again stops it.
let sound = null;
export function hush() { if (sound) { sound.pause(); sound = null; } if ('speechSynthesis' in window) speechSynthesis.cancel(); }
export async function speak(text) {
  if (sound || (window.speechSynthesis && speechSynthesis.speaking)) return hush();
  const mine = sound = new Audio();
  try {
    const words = { text: text.slice(0, 2500), lang: store.lang };
    const reply = CLOUD ? null : await fetch('/api/say', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(words) });
    if (reply && !reply.ok) throw new Error();
    const url = URL.createObjectURL(reply ? await reply.blob() : await api('/api/say', { method: 'POST', json: words }));
    if (sound !== mine) return URL.revokeObjectURL(url);              // stopped while it was loading
    mine.src = url; mine.onended = () => { URL.revokeObjectURL(url); if (sound === mine) sound = null; };
    await mine.play();
  } catch { if (sound === mine) { sound = null; deviceVoice(text); } }
}
// Without internet, the voice of this device is used.
function deviceVoice(text) {
  if (!('speechSynthesis' in window)) return say(t('This browser cannot read aloud.'));
  const u = new SpeechSynthesisUtterance(text);
  u.lang = locale();
  const voice = speechSynthesis.getVoices().find((v) => v.lang.replace('_', '-').startsWith(store.lang));
  if (!voice && store.lang !== 'en' && speechSynthesis.getVoices().length) return say(t('This device has no voice for this language yet.'));
  if (voice) u.voice = voice;
  speechSynthesis.speak(u);
}
export { html };
