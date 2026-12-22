# Kurinji

Kurinji names the forest animals it knows, and is honest about the ones it does not know.
Built for Ooty Hacks 2026, Mission 02: Beyond the Canopy.

## Start

**Online:** https://kurinji-india.web.app. Everything runs on the internet, day and night.

**Demo logins for the judges.** On the login screen, pick a role. The ID and password are filled in, so just press Log in.

| Role | User ID | Password | What it shows |
|---|---|---|---|
| Forest officer | `officer` | `kurinji123` | Add findings with photos and sounds, see results and the Ghost population, chat, voice |
| Scientist | `scientist` | `kurinji123` | Everything above, plus review unknown findings, lock proofs on Polygon, run the Ghost population again |
| Admin | `admin` | `kurinji123` | Everything above, plus people, data and model test, alerts |

Demo logins can open every screen and use every feature, but they cannot change people or delete data.

**On a laptop, also without internet:** double-click `start.bat`. It opens http://localhost:8000
On the login screen, pick Forest officer, Scientist or Admin, then press Log in.

## How it works on the internet

The animal AI needs a stronger computer than Firebase gives. So Kurinji has two parts:

| Part | Where | What it does |
|---|---|---|
| The station | A Google Cloud computer (`cloud` folder) | Runs all the AI: the photo and sound models, the library search (RAG), the chat and the voice. Keeps the full photos and sounds |
| The website | Firebase: https://kurinji-india.web.app | The same screens for everybody, on any phone or computer |

- **Firebase Authentication** does the logins of the website. Only an admin can make a login that has a role.
- **Cloud Firestore** is the database of the website. The station sends each change there within seconds, with light copies of photos and sounds.
- **Firebase Hosting** shows the website.
- What people do on the website (add a finding, review, ask) goes to Firestore as a request. The station does it with the same checks as on its own screen, and sends the answer back.
- When the station is off, people can still see everything, and new findings wait in Firestore until it starts again.
- The station has no open door to the internet. It only talks to Firestore, so nobody can attack it directly.
- The same code also runs on a laptop in the forest without internet, because it needs only Python and one small database file.
- `firestore.rules` decides who may read what. Officers never get the exact places of rare animals, because those are in other documents that their role cannot open.

## Bonus mission: The Ghost Population

Screen **Ghost population** (menu, and a card on Home). It answers: which animals are really disappearing, and which are only no longer being detected?

- **Data:** the organisers' six files are in `bonus/data`. `ai/ghost.py` cleans them first (spaces, capitals, repeated rows, true/false, numbers outside their range, gaps). The screen lists every fix.
- **How detectors miss:** learned from the 60 CAL sites, for an animal that is there and one that is not: working minutes, noise, rain, blockage, firmware, time of day and the animal.
- **How the forest changes:** learned from the CAL sites: tree cover, damage, water, height and region decide if an animal stays, leaves or arrives.
- **The truth:** for every site and animal, all 16 histories over W0 to W3 are scored. This gives the chance it is there in each wave, and the exact chance of a real loss or gain.
- **Labels:** real loss, ghost (looks lost, still there), false increase, real gain, not sure, steady.
- **How sure:** everything is learned again 30 times on resampled CAL sites. Every chance has a 90% range.
- **Test:** the CAL sites are split in 5. Each part is answered by a model that never saw its answers. Result: 91.8% right about presence (raw detections 74.3%); 81% of flagged losses are real (raw data 39%).
- **Field plan:** only BLIND sites, at most 30 units, at least 2 per region. The value of a visit is the chance our answer is wrong, times the protection weight of the animal. The best mix is worked out exactly.
- **BLIND sites stay blind:** no answer of a BLIND site is ever read. Everything runs offline, with numpy and scikit-learn.
- **Proof:** the fingerprint of the results can be locked on Polygon from the screen.
- **Chat:** Ask Kurinji knows the results, in English, Tamil and Hindi.
- **Files for the judges** (in `bonus/results`, and as downloads on the screen): `blind_occupancy.csv`, `trends.csv`, `field_plan.csv`, `regions.csv`.
- To work it out again: `python -m ai.ghost` (about 3 minutes), or the button on the screen.

## Folders

| Folder | What is inside |
|---|---|
| `backend` | The server: login, uploads, data cleaning, sound pictures, proof |
| `frontend` | All the screens, in English, Tamil and Hindi |
| `samples` | Ten sample files, shown until an admin removes them |
| `data` | Made on first start: the database and uploaded files. Never goes to GitHub |
| `ai` | The animal AI, the library search (RAG), the chat, the voice and the rules for every answer |
| `bonus` | The Ghost Population: the organisers' data and our results |

| File in `ai` | What it does |
|---|---|
| `wild_worker.py` | Runs the models: MegaDetector and SpeciesNet for photos, BirdNET for sounds |
| `signals.py` | Finds animal calls in rain and wind, without a trained model |
| `judge.py` | The rules: known, maybe new, not sure, or noise, with the reasons |
| `engine.py` | Joins the clues, groups unknown findings, learns from scientists, and scores the model test |
| `species.py` | Notes about Nilgiri animals, also used to check place and time |
| `library.py`, `chat.py`, `writer.py` | RAG: find the right pages, gather facts, and let Gemini (or the offline model) write the answer |
| `voice.py` | Speech to text and text to speech in English, Tamil and Hindi |
| `ghost.py` | The Ghost Population bonus mission: cleaning, detection and occupancy models, labels, ranges, field plan |

| File for Firebase | What it does |
|---|---|
| `backend/cloud.py` | The station side: sends changes, answers requests from the website |
| `frontend/js/cloud.js` | The website side: gives the screens the same answers from Firestore |
| `firestore.rules`, `firebase.json` | The security rules and the website settings |
| `cloud/setup.sh`, `cloud/station.sh` | Make everything online with one command: login, database, rules, website and the AI computer. Run again to update |
| `cloud/off.sh` | Stops the AI computer, so that it uses no more credit |
| `check_web.py` | Tests the real website: logins, and that nobody sees more than allowed |
| `tools/firebase-entry.js` | The source of the small Firebase file in `frontend/assets/vendor` |

## Check it

| File | What it does |
|---|---|
| `check.bat` | Tests every part with the real models, in a separate database |
| `train.bat` | Trains our own small model (animal, or only rain, wind, people and machines) on real ESC-50 recordings, and tests it on sounds it did not learn from |
| `get_data.bat` | Gets real Nilgiri photos and sounds with open licences from iNaturalist, and adds them with the true names for the model test |
| `fresh.bat` | Gets a second set with other files and other animals. It is used only for the model test, never to set the rules |
| `adaption.bat` | Tests Adaption's ready models, then trains our own small writer model there. It asks before any training starts |
| `do_all.bat` | The first three, one after the other |
| `website.bat` | Puts everything online: sends the code to GitHub, packs the findings and keys, and opens Google Cloud Shell for `cloud/setup.sh` |
| `github.bat` | Looks for passwords and keys in every file first, then sends the code to GitHub |

The model test on the Data and model screen shows three columns: the model alone, Kurinji with its checks, and Kurinji after people have named other files. A file is never compared with itself.

Credits: ESC-50 by Karol J. Piczak (CC BY-NC). iNaturalist photos and sounds keep the name of their author in the note of each finding.

## Good to know

- The demo logins are in `frontend/demo.json`, and the login screen fills them in. To turn them off after judging, write `KURINJI_DEMO=0` in the `.env` file and restart.
- The real logins (officer01, scientist01, admin01) get private passwords on first start, kept in `data/demo_login.json`. That file never goes to GitHub.
- The models take about a minute to wake up after each start. Adding findings works during that time.
- The AI looks at photos and sounds on this computer. With Firebase on, light copies without hidden details (like the GPS spot in a photo) go to the website, where only people with a login can open them.
- The online computer has its own right to write to Firebase, so there is no Firebase key file that could be lost.
- Only the words of a question, the facts for its answer and a spoken question go to the chosen writer (Adaption or Gemini). Exact places and the names of photographers are never sent.
- Only a short code goes to Polygon (Amoy test network). Photos, sounds and places never do.
- To begin again with fresh samples, stop Kurinji and delete the `data` folder.

## Credits

Sample photos and one sound are from Wikimedia Commons, cropped, darkened or shortened:
elephant by Tisha Mukherjee (CC BY-SA 4.0), spotted deer by Yathin S Krishnappa (CC BY-SA 3.0),
gaur and leopard by Charles J. Sharp (CC BY-SA 4.0), lion-tailed macaque by William Crochot (CC BY-SA 4.0),
Malabar whistling thrush sound by T. R. Shankar Raman (CC BY-SA 4.0).
The other sample sounds were made by computer. Fonts: Anek (SIL OFL). Screens: Preact (MIT), htm and the Firebase SDK (Apache 2.0).
