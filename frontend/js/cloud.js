// The website version (Firebase). It gives the screens the same answers as the Kurinji computer:
// reading comes from Firestore, and everything else is sent to the Kurinji computer as a request.
import * as fire from '/assets/vendor/firebase.js?v=1';

const MAIL = '@kurinji-india.web.app';
const DEEP = ['priority', 'review', 'reasons', 'names', 'boxes', 'steps', 'quality', 'proof', 'told'];   // kept as text in Firestore
const MOST = 15 * 1024 * 1024, PART = 900000;
const OFF = 'The Kurinji computer is off now. You can still see everything. Try this again later.';
let role = null, animals = null, pulse = { at: 0, on: false };

class Wrong extends Error { constructor(text, status = 500) { super(text); this.status = status; } }
const need = () => { if (!fire.who()) throw new Wrong('Please log in.', 401); };
const slow = (e) => { throw e instanceof Wrong ? e : new Wrong(e?.code === 'permission-denied' ? 'Your role cannot do this.' : e?.code === 'resource-exhausted' ? 'The free Firebase limit for today is used up. Try again tomorrow.' : 'The internet is not working. Try again.', e?.code === 'permission-denied' ? 403 : 503); };

async function page(name) {
  const first = await fire.read(`pages/${name}`);
  if (!first) throw new Wrong('The website is not ready yet. Start Kurinji on its computer first.', 503);
  const rest = await Promise.all(Array.from({ length: first.parts - 1 }, (_, i) => fire.read(`pages/${name}-${i + 2}`)));
  return JSON.parse([first, ...rest].map((p) => p?.json || '').join(''));
}
async function finding(id) {
  let f = await fire.read(`findings/${id}`);
  if (!f) throw new Wrong('This finding was not found.', 404);
  if (f.hidden && role !== 'officer') f = await fire.read(`exact/${id}`) || f;
  for (const k of DEEP) if (typeof f[k] === 'string') f[k] = JSON.parse(f[k]);
  return f;
}
async function mine() {
  need();
  role ||= await fire.role();
  if (!role) { await fire.leave(); throw new Wrong('Wrong user ID or password.', 401); }
  const [own] = await Promise.all([fire.read(`people/${fire.who()}`), animals ? 0 : page('all-animals').then((a) => { animals = a; })]);
  if (!own) throw new Wrong('The website is not ready yet. Start Kurinji on its computer first.', 503);
  return { ...JSON.parse(own.json), animals };
}
const side = () => role === 'officer' ? 'officer' : 'staff';
const READ = {
  '/api/demo': async () => ({ logins: {}, demo: await fetch('/demo.json', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : {})).then((d) => d.logins || [], () => []) }), '/api/me': mine,
  '/api/findings': () => page(`${side()}-findings`), '/api/map': () => page(`${side()}-map`), '/api/groups': () => page(`${side()}-groups`),
  '/api/alerts': () => page(`${role === 'admin' ? 'admin' : 'all'}-alerts`), '/api/people': () => page('admin-people'), '/api/data': () => page('admin-data'), '/api/ghost': () => page('all-ghost'),
};

async function login({ uid, password }) {
  await fire.open(); role = null;
  try { await fire.signIn(uid.trim().toLowerCase() + MAIL, password); } catch (e) {
    const code = e?.code || '';
    throw new Wrong(code === 'auth/too-many-requests' ? 'Too many wrong tries. Wait 5 minutes and try again.' : code === 'auth/network-request-failed' ? 'The internet is not working. Try again.' : 'Wrong user ID or password.', 401);
  }
  role = await fire.role();
  return { ok: true };
}

// Is the Kurinji computer on? It writes the time to Firestore every minute.
async function awake() {
  if (Date.now() - pulse.at > 20000) { const s = await fire.read('station/status').catch(() => null); pulse = { at: Date.now(), on: !!s?.on && Date.now() - (s.seen || 0) < 200000 }; }
  return pulse.on;
}
async function request(method, path, body) {
  need();
  const adding = method === 'POST' && path === '/api/findings', on = await awake();
  if (!on && !adding) throw new Wrong(OFF, 503);
  const id = fire.newId(), form = {}, files = [], parts = [];
  if (body instanceof FormData) for (const [field, value] of body) {
    if (!(value instanceof Blob)) { form[field] = value; continue; }
    const bytes = new Uint8Array(await value.arrayBuffer()), from = parts.length;
    for (let i = 0; i < bytes.length; i += PART) parts.push(bytes.slice(i, i + PART));
    files.push({ field, name: value.name || 'file', type: value.type || 'application/octet-stream', from, to: parts.length });
  }
  if (parts.reduce((n, p) => n + p.length, 0) > MOST) throw new Wrong('On the website, use files smaller than 15 MB. Bigger ones can be added at the Kurinji computer.', 413);
  const by = fire.who();
  for (let i = 0; i < parts.length; i += 3) await Promise.all(parts.slice(i, i + 3).map((data, n) => fire.write(`requests/${id}/parts/${i + n}`, { by, data })));
  await fire.write(`requests/${id}`, { by, at: 'NOW', state: 'new', method, path, parts: parts.length,
    json: typeof body === 'string' ? body : null, form: body instanceof FormData ? JSON.stringify(form) : null, files: files.length ? JSON.stringify(files) : null });
  if (!on) return { queued: true };
  const reply = await new Promise((yes, no) => {
    let stop = () => {};
    const late = setTimeout(() => { stop(); no(new Wrong('The Kurinji computer did not answer. Try again in a minute.', 504)); }, 100000);
    stop = fire.watch(`requests/${id}`, (r) => { if (r?.state === 'done') { clearTimeout(late); stop(); yes(r); } }, (e) => { clearTimeout(late); no(e); });
  });
  if (reply.data) { if (reply.status >= 400) throw new Wrong('The voice needs internet.', reply.status); return new Blob([reply.data], { type: reply.type }); }
  const data = JSON.parse(reply.json || '{}');
  if (reply.status >= 400) throw new Wrong(typeof data.detail === 'string' ? data.detail : 'Please check what you typed.', reply.status);
  return data;
}

export async function ask(url, { method = 'GET', body } = {}) {
  await fire.open();
  const [path, query] = url.split('?');
  try {
    if (path === '/api/login') return await login(JSON.parse(body));
    if (path === '/api/logout') { role = null; pictures.clear(); await fire.forget(); return { ok: true }; }
    if (path === '/api/data' && method === 'POST') throw new Wrong('Big datasets can be added only at the Kurinji computer.', 403);
    if (method === 'GET') {
      if (path !== '/api/demo') { need(); role ||= await fire.role(); }
      if (READ[path]) return await READ[path]();
      const [, , what, id, more] = path.split('/');
      if (what === 'findings' && !more) return await finding(id);
      if (what === 'proof' && !more) return (await finding(id)).proof;
      if (what === 'explain') { const told = (await finding(id)).told?.[new URLSearchParams(query).get('lang') || 'en']; if (told) return { ...told, text: told.text.replace(/\n*[•*-]?\s*(sources|ஆதாரங்கள்|स्रोत)\s*:\s*\[[^\]]*\]\s*$/i, '').trim() }; }
    }
    return await request(method, url, body);
  } catch (e) { return slow(e); }
}

// Photos and sounds are kept in Firestore too. Each one is read once, and then stays on this device.
const pictures = new Map();
export function picture(id, part) {
  const key = `${id}-${part}`;
  if (!pictures.has(key)) {
    const load = fire.open().then(() => fire.read(`files/${key}`, true)).then((f) => { if (!f) throw new Error(); return URL.createObjectURL(new Blob([f.data], { type: f.type })); });
    load.catch(() => pictures.delete(key));
    pictures.set(key, load);
  }
  return pictures.get(key);
}
