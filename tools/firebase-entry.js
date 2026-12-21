// The parts of the Firebase SDK that Kurinji needs, joined into one file: frontend/assets/vendor/firebase.js
// Build: npx esbuild tools/firebase-entry.js --bundle --minify --format=esm --target=es2022 --legal-comments=linked --outfile=frontend/assets/vendor/firebase.js
import { initializeApp } from 'firebase/app';
import { initializeAuth, indexedDBLocalPersistence, browserLocalPersistence, inMemoryPersistence, signInWithEmailAndPassword, signOut } from 'firebase/auth';
import { initializeFirestore, persistentLocalCache, persistentMultipleTabManager, doc, collection, getDoc, getDocFromCache, setDoc, onSnapshot, serverTimestamp, Bytes, terminate, clearIndexedDbPersistence } from 'firebase/firestore';

let auth, base;
export async function open() {
  if (auth) return;
  const app = initializeApp(await (await fetch('/__/firebase/init.json')).json());        // Firebase Hosting gives the settings itself
  base = initializeFirestore(app, { localCache: persistentLocalCache({ tabManager: persistentMultipleTabManager() }) });
  auth = initializeAuth(app, { persistence: [indexedDBLocalPersistence, browserLocalPersistence, inMemoryPersistence] });
  await auth.authStateReady();
}
export const who = () => auth?.currentUser?.uid || null;
export const role = async () => (await auth.currentUser.getIdTokenResult()).claims.role || null;
export const signIn = async (mail, password) => { await signInWithEmailAndPassword(auth, mail, password); };
export const leave = () => signOut(auth);
// Logging out also removes the copies on this device, because the next person may have another role.
export async function forget() { await signOut(auth); await terminate(base); await clearIndexedDbPersistence(base).catch(() => {}); location.reload(); }

const open1 = (snap) => snap.exists() ? Object.fromEntries(Object.entries(snap.data()).map(([k, v]) => [k, v instanceof Bytes ? v.toUint8Array() : typeof v?.toMillis === 'function' ? v.toMillis() : v])) : null;
// keep: files never change, so the copy on this device is used when there is one
export async function read(path, keep) {
  const ref = doc(base, path);
  if (keep) try { const had = open1(await getDocFromCache(ref)); if (had) return had; } catch { /* not on this device yet */ }
  return open1(await getDoc(ref));
}
export const newId = () => doc(collection(base, 'requests')).id;
export const write = (path, facts) => setDoc(doc(base, path), Object.fromEntries(Object.entries(facts).map(([k, v]) => [k, v instanceof Uint8Array ? Bytes.fromUint8Array(v) : v === 'NOW' ? serverTimestamp() : v])));
export const watch = (path, call, wrong) => onSnapshot(doc(base, path), (s) => call(open1(s)), wrong);
