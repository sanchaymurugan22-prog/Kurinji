"""Sends the first data to Firebase, then tests the real website: logins, and that nobody sees more than allowed."""
import json
import logging
import sys

import httpx

SITE = "https://kurinji-india.web.app"
HELP = {
    "INVALID_LOGIN": "The logins were not copied in the right way.",
    "does not exist": "Make the database first: Firebase, Databases and storage, Firestore, Create database.",
    "SERVICE_DISABLED": "Make the database first: Firebase, Databases and storage, Firestore, Create database.",
    "CONFIGURATION_NOT_FOUND": "Switch on the login first: Firebase, Security, Authentication, Get started, Email/Password.",
    "No auth provider found": "Switch on the login first: Firebase, Security, Authentication, Get started, Email/Password.",
    "PASSWORD_LOGIN_DISABLED": "Switch on Email/Password: Firebase, Security, Authentication, Sign-in method.",
    "OPERATION_NOT_ALLOWED": "Switch on Email/Password: Firebase, Security, Authentication, Sign-in method.",
}
count = [0, 0]


def test(name, good, more=""):
    count[0 if good else 1] += 1
    print(f"  {'OK   ' if good else 'WRONG'}  {name} {'' if good else more}")


def main():
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s  %(message)s")
    from backend import app, cloud, db, seed
    db.start()
    seed.start()
    key = cloud.key_file()
    if not key:
        sys.exit("  There is no Firebase key in the Keys folder.")
    fire = cloud.Firebase(key)
    station = cloud.Station(fire, app.app, {"show": app.show, "findings": app.findings, "map": app.on_map, "groups": app.groups,
                                            "alerts": app.alerts, "people": app.people, "data": app.data, "me": app.my_page})
    print("  Sending the findings and logins. This takes a minute the first time.")
    station.publish()
    print("  Photos and sounds are sent later, while Kurinji is open.")

    web = httpx.Client(timeout=40)
    settings = web.get(f"{SITE}/__/firebase/init.json")
    test("the website is open", web.get(SITE).status_code == 200 and settings.status_code == 200, settings.status_code)
    api = settings.json()["apiKey"]
    docs = f"https://firestore.googleapis.com/v1/projects/{fire.project}/databases/(default)/documents"
    words = json.loads(seed.LOGIN_FILE.read_text(encoding="utf-8")) if seed.LOGIN_FILE.exists() else {}

    def login(uid, word):
        r = web.post(f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={api}",
                     json={"email": f"{uid}@{cloud.MAIL}", "password": word, "returnSecureToken": True}).json()
        if "error" in r:
            raise RuntimeError(r["error"]["message"])
        return {"Authorization": f"Bearer {r['idToken']}"}

    see = lambda who, path: web.get(f"{docs}/{path}", headers=who).status_code
    test("without a login, nothing can be read", see({}, "pages/all-alerts") == 403 and see({}, "pages/officer-findings") == 403)
    for uid in ("officer01", "scientist01", "admin01"):
        if uid not in words:
            print(f"         {uid} has a new password, so this test is left out")
            continue
        who, role = login(uid, words[uid]), {"officer01": 0, "scientist01": 1, "admin01": 2}[uid]
        test(f"{uid} can log in", True)
        test(f"{uid} sees the findings", see(who, "pages/officer-findings" if role == 0 else "pages/staff-findings") == 200)
        test(f"{uid} and exact places: {'hidden' if role == 0 else 'allowed'}", (see(who, "exact/1") == 403) == (role == 0))
        test(f"{uid} and the People page: {'allowed' if role == 2 else 'hidden'}", (see(who, "pages/admin-people") == 200) == (role == 2))
        other = "admin01" if role < 2 else "officer01"
        test(f"{uid} cannot open the page of {other}", see(who, f"people/{other}") == 403)
        made = web.patch(f"{docs}/findings/1", headers=who, json={"fields": {"title": {"stringValue": "changed"}}}).status_code
        test(f"{uid} cannot change a finding directly", made == 403, made)
        made = web.post(f"{docs}/requests", headers=who, json={"fields": {"by": {"stringValue": other}, "state": {"stringValue": "new"}}}).status_code
        test(f"{uid} cannot ask in the name of {other}", made == 403, made)
    from backend.config import demo_logins
    for d in demo_logins():                               # the public demo logins for the judges
        who = login(d["uid"], d["password"])
        test(f"demo {d['role']} ({d['uid']}) can log in", True)
        test(f"demo {d['role']} sees the findings and the Ghost population",
             see(who, "pages/officer-findings" if d["role"] == "officer" else "pages/staff-findings") == 200 and see(who, "pages/all-ghost") == 200)
        test(f"demo {d['role']} and the People page: {'allowed' if d['role'] == 'admin' else 'hidden'}",
             (see(who, "pages/admin-people") == 200) == (d["role"] == "admin"))
    print(f"\n  {count[0]} of {sum(count)} tests are right.")
    if not count[1]:
        print(f"  The website is ready: {SITE}\n  Photos and sounds arrive there during the next minutes.")


try:
    main()
except Exception as e:
    text = f"{type(e).__name__}: {e}"
    print("\n  It stopped here:", text.split("\n")[0][:300])
    print("  " + next((h for sign, h in HELP.items() if sign in text), "Send a photo of this window to Claude."))
    sys.exit(1)
