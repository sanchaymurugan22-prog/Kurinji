// Starts Kurinji: finds out who is logged in and shows the right screen.
import { html, render, useEffect, useState } from '/assets/vendor/preact-htm.js';
import { api, CLOUD, go, hush, set, store, useStore } from './core.js';
import { Language, Login, Splash } from './start.js';
import { Add, Check, Finding, Findings, Home } from './findings.js';
import { Alerts, Ask, MapPage, Proof, Review, Unknowns } from './explore.js';
import { Data, People, Profile, Settings } from './account.js';
import { Ghost } from './ghost.js';

const OPEN = { '': Splash, language: Language, login: Login };
const INSIDE = { home: Home, add: Add, check: Check, finding: Finding, findings: Findings, unknowns: Unknowns, review: Review, map: MapPage, ask: Ask, alerts: Alerts, proof: Proof, ghost: Ghost, people: People, data: Data, profile: Profile, settings: Settings };

function App() {
  const { me, toast } = useStore(), [path, setPath] = useState(location.hash.slice(2));
  useEffect(() => { const f = () => { setPath(location.hash.slice(2)); scrollTo(0, 0); hush(); }; addEventListener('hashchange', f); return () => removeEventListener('hashchange', f); }, []);
  useEffect(() => {                                              // a dot on the bell when something new happened
    if (!me) return;
    const look = () => api('/api/alerts').then((l) => { let seen = 0; try { seen = +localStorage.getItem('kurinji-alert') || 0; } catch { /* private window */ } set({ fresh: (store.me?.prefs.alerts ?? true) && l.length > 0 && l[0].id > seen }); }, () => {});
    look(); const i = setInterval(look, CLOUD ? 90000 : 30000); return () => clearInterval(i);
  }, [me?.id]);
  const [name, id] = path.split('/').map(decodeURIComponent);
  let Page = OPEN[name] || (me && INSIDE[name]);
  useEffect(() => { if (!Page) go(me ? 'home' : 'login'); }, [Page, me]);
  if (!Page) return null;
  return html`<${Page} key=${name + (name === 'finding' || name === 'check' || name === 'proof' ? id : '')} id=${id} kind=${name === 'findings' ? id || 'all' : undefined}/>${toast && html`<div class="toast" role="status">${toast}</div>`}`;
}

let lang = 'en';
try { lang = localStorage.getItem('kurinji-lang') || 'en'; } catch { /* private window */ }
(CLOUD ? api('/api/me') : fetch('/api/me').then((r) => r.ok ? r.json() : null)).catch(() => null).then((me) => {
  lang = me?.prefs.lang || lang;
  if (!['en', 'ta', 'hi'].includes(lang)) lang = 'en';
  set({ me, lang });
  document.documentElement.lang = lang;
  render(html`<${App}/>`, document.getElementById('app'));
});
