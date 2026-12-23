# Kurinji (குறிஞ்சி)

**Multimodal open-set AI for biodiversity discovery and unknown species recognition in the Nilgiris.**

Kurinji listens to forest sounds and looks at camera-trap photos. It names the animals it knows, says **"maybe new"** instead of forcing a wrong name, recognises rain, wind and machines as noise, and sends the most unusual findings to scientists first.

Built during Ooty Hacks 2026 (The Summit Expedition) for **Mission 02: Beyond the Canopy**, with the mid-mission bonus **The Ghost Population** built in.

| | |
|---|---|
| **Live app** | https://kurinji-india.web.app |
| **Demo logins** | Pick a role on the login screen. The ID and password fill in by themselves, so just press **Log in**. |
| **Code** | https://github.com/sanchaymurugan22-prog/Kurinji |

| Role | User ID | Password | What it can do |
|---|---|---|---|
| Forest officer | `officer` | `kurinji123` | Add photos and sounds, see results, maps and the Ghost population, chat and voice |
| Scientist | `scientist` | `kurinji123` | All of the above, plus review unknown findings, name them, lock proofs on Polygon, re-run the Ghost model |
| Admin | `admin` | `kurinji123` | All of the above, plus people, datasets, the model test and alerts |

Demo logins can open every screen and use every feature. They cannot change people or delete data.

---

## The problem

Forest teams in the Nilgiris collect thousands of camera-trap photos and acoustic recordings. Conventional monitoring tools break in the field in three ways:

- **Forced wrong names.** Every input is pushed into a known species, so unfamiliar animals are mislabelled and real discoveries are lost.
- **Noise logged as wildlife.** Rain, wind, people and machines are reported as animals, and overlapping calls confuse the models.
- **Missing or conflicting evidence.** A photo without a sound, or a photo and a sound that disagree, gives no reliable answer. Missed detections can also make a population look like it is disappearing when it is not.

## Existing solutions and their gaps

| Tool | What it does well | Gap for our forest teams |
|---|---|---|
| [Wildlife Insights](https://github.com/google/cameratrapai) | Sorts and names camera-trap photos with SpeciesNet | Photos only, no sounds |
| [Merlin Bird ID](https://merlin.allaboutbirds.org/) | Names birds from a photo or a sound | Birds only |
| [Arbimon](https://rfcx.org/ecoacoustics) | Analyses recordings at scale, and can cluster unknown sounds | Sounds only, no photos |
| [iNaturalist](https://help.inaturalist.org/) | Community identification with AI photo suggestions | The AI reads one photo, and does not join sound evidence |

**How Kurinji goes further:** it joins photo, sound, place and time into one answer, says "maybe new" with its reasons, groups unknown photos and sounds, separates real loss from missed detection, and answers by voice in Tamil, Hindi and English. Kurinji builds on open models such as SpeciesNet and BirdNET, and adds the judgement around them. This comparison uses the tools' public pages, read on 22 December 2026.

## Our solution

Kurinji is a live biodiversity intelligence platform for forest officers, scientists and admins, in English, Tamil and Hindi. It fuses camera-trap images, acoustic recordings and ecological context (place, season, habitat) and gives every observation one of four answers:

| Answer | Meaning |
|---|---|
| **Known** | The evidence is strong enough and fits the place and time, so a species name is given |
| **Maybe new** | Clearly a biological signal, but no known species fits. No name is forced. |
| **Not sure** | The evidence is too weak, too blurred, or the clues conflict closely |
| **Noise** | Only rain, wind, people, machines or an empty frame |

Every answer comes with a confidence score and plain-language reasons.

## How it works

```mermaid
flowchart LR
  A[Camera-trap photo] --> B[MegaDetector + SpeciesNet]
  S[Acoustic recording] --> C[BirdNET + signal processing + noise model]
  P[Place, time, habitat] --> D[BirdNET geo model + Nilgiri species notes]
  B --> J{Open-set judge}
  C --> J
  D --> J
  J -->|strong, fits place| K[Known]
  J -->|clear animal, no name| N[Maybe new]
  J -->|weak or clues disagree| U[Not sure]
  J -->|rain, wind, machines| Z[Noise]
  N --> G[Clustering into unknown groups]
  G --> R[Scientist review: Check first]
  R -->|names it| L[Kurinji learns the name]
```

### 1. Data preprocessing and integration
Kurinji accepts photos, sounds, and CSV or ZIP datasets. It finds and fixes duplicate files (SHA-256), two names for one animal, missing place or time, and broken files, and lists every fix on the **Data and model** screen. GPS is removed from shared copies of photos.

### 2. Acoustic and visual recognition
- **Photos:** MegaDetector finds every animal and boxes it, and SpeciesNet names each one. Dark, blurred and too-far photos are flagged.
- **Sounds:** BirdNET 3.0 listens in overlapping windows and lists every call heard, so overlapping calls from several animals are kept apart. Every sound gets a spectrogram.
- A name is given only above a set confidence (60% for photos, 50% for sounds).

### 3. Multimodal evidence fusion, even with missing modalities
- When photo and sound point to the same species, their evidence is combined and confidence goes up.
- When they name similar animals with close scores, the answer becomes **Not sure** and the conflict is shown. When one clue is clearly stronger, it wins with lower confidence. When they are different kinds of animals, both are listed.
- When a photo, sound, place or time is missing, it is skipped and shown as "not given". Nothing is guessed.

### 4. Noise resilience and uncertainty
- Signal processing finds animal calls inside rain and wind.
- Our own noise model, trained on ESC-50, separates rain, wind, people and machines from animals.
- Each answer carries a confidence score, and weak evidence leads to **Not sure** instead of a guess.

### 5. Open-set novelty and unsupervised pattern discovery
- A clear biological signal with no confident name becomes **Maybe new**.
- Unknown findings are grouped without any names. The photo and sound models' embeddings are centred on the unlabelled field data, then clustered with cosine agglomerative clustering. The groups appear on a 2-D map.
- If the quiet parts of the recordings are as alike as the calls, Kurinji warns that a group may be "the same rain", not "the same animal".
- When a scientist names one finding, similar findings learn that name.

### 6. Ecological plausibility and explainable evidence
- BirdNET's geo model and the Nilgiri species notes check whether the animal lives in that place in that week, and whether it is active at that hour. A species that is unusual for the place is sent to a person to check.
- Every finding shows its evidence: each clue's score, agreement or conflict, place fit, time fit and quality.
- **Explain** and **Ask Kurinji** (RAG) explain a finding in English, Tamil or Hindi, with sources.

### 7. Prioritised scientific investigation
Unusual findings get a priority score (how clear the signal is, how often it is heard, how unusual it is), and the **Check first** list puts the most important ones on top for scientists.

### 8. Interactive dashboard
Home summary, findings with photos and boxes, spectrograms, unknown clusters, map and trends, confidence, the **Check first** review list, the Ghost population, chat and voice. It works on phones and laptops.

---

## Results

All numbers below were measured. You can see them live in the app, or work them out again with the code in this repo.

**Model test on 132 held-out files** (73 known animals, 25 animals the models never learned, 34 noise). These files were never used to set Kurinji's rules. Screen: **Data and model**.

| Test | Model alone | Kurinji | After scientists teach it |
|---|---|---|---|
| Known animals named right | 64% | 64% | **73%** |
| Unknown animals caught as "Maybe new" | 0% | **68%** | **76%** |
| Noise ignored | 32% | **94%** | **94%** |
| Wrong names given (lower is better) | 55% | **5%** | 8% |

Kurinji keeps the model's accuracy on known animals, and cuts wrong names from 55% to 5%, because it refuses to name what it is not sure about.

**Our own noise model** (`train.py`, ESC-50, tested on sounds it never learned from): 97.7% right on 433 sounds. With it, noise wrongly called an animal fell from 47 of 200 to **14 of 200**, while animals lost as noise stayed at 1 of 233.

---

## Mid-mission challenge: The Ghost Population

**Question:** which animals are really disappearing, and which are only no longer being detected? Screen: **Ghost population**. Code: `ai/ghost.py`, `backend/bonus.py`.

- **Data cleaning:** 67,523 rows read and 14 kinds of fixes made, all listed on screen. For example, 1,037 repeated detection rows were removed, 497 gaps filled, and 211 true/false values turned into 1/0.
- **Detector error:** learned from the 60 labelled CAL sites. The model learns how often each detector misses a present animal, or reports an absent one, from working minutes, noise, rain, blockage, firmware and time of day.
- **Habitat change:** tree cover, damage, water, height and region decide whether an animal stays, leaves or arrives.
- **Presence in every wave:** all 16 presence histories over W0–W3 are scored for each site and species.
- **Labels:** real loss, **ghost** (looks lost, still there), false increase, real gain, still there, not there, or not sure.
- **Uncertainty:** 30 bootstrap rounds give a 90% range for every chance. Regions are ranked by loss risk and doubt.
- **Field plan:** an exact knapsack optimiser over BLIND sites only, within 30 resource units and with at least 2 sites per region. It picks 19 sites. The value of a visit is the chance our answer is wrong × the conservation weight of the species.

| 5-fold test on CAL sites (2,400 cells) | Raw detections | Kurinji |
|---|---|---|
| Presence right | 74.3% | **91.8%** (AUC 0.978, Brier 0.058) |
| Flagged losses that are real (precision) | 39% | **81%** |
| Real losses found (recall) | 47% | **74%** |

The predicted chances are well calibrated. When Kurinji says 80–100%, the animal is there 98% of the time.

**Rules followed:** BLIND sites are never compared with hidden answers. Core processing runs offline (numpy and scikit-learn). The results' fingerprint is locked on Polygon Amoy.

**Results files** (`bonus/results`, also downloadable on the screen): `blind_occupancy.csv`, `trends.csv`, `field_plan.csv`, `regions.csv`, `ghost_results.json`. To work them out again: `python -m ai.ghost` (about 3 minutes), or the button on the screen.

---

## Features

| Feature | How it is built |
|---|---|
| **Machine learning** | MegaDetector, SpeciesNet, BirdNET 3.0 (acoustic and geo), our own noise model (scikit-learn), clustering, and the Ghost occupancy and detection models |
| **LLM** | **Adaption AI is the main writer** (Gemma 4 and SEA-LION models through Adaption). If one Adaption model is busy, the next one takes over. A weak answer (too short, or in the wrong script) is caught and retried. |
| **AI chatbot with RAG** | "Ask Kurinji" searches 1,945 pages of public reports (Project Elephant, Nilgiri elephants, forest fire management) and the Nilgiri species notes, using multilingual-e5 embeddings + BM25. It also knows the live findings and the Ghost results. |
| **Multilingual voice assistant** | Speak a question in English, Tamil or Hindi or type it. Speech becomes text (Whisper works offline), and answers are read aloud with Edge TTS in Indian English, Tamil and Hindi voices. |
| **Multilingual app** | Every screen in English, Tamil and Hindi |
| **Blockchain** | Each finding gets a SHA-256 and SHA3-256 fingerprint. Fingerprints are joined in a Merkle tree and locked on Polygon Amoy. Only the fingerprint goes on-chain, never photos, sounds or places. |
| **Roles and security** | Firebase Auth with role claims and no sign-up. Firestore rules hide the exact places of rare animals from officers. The AI computer has no open port: it only talks to Firestore. |

## Architecture

```mermaid
flowchart TB
  U[Officer / Scientist / Admin<br>phone or laptop] --> W[Firebase Hosting<br>kurinji-india.web.app]
  W <--> F[(Cloud Firestore<br>+ Firebase Auth)]
  F <--> V[Google Cloud VM: the station<br>FastAPI + SQLite]
  V --> M[Photo and sound AI<br>MegaDetector, SpeciesNet, BirdNET, noise model]
  V --> R[RAG library<br>multilingual-e5 + BM25]
  V --> G[Ghost model<br>numpy + scikit-learn]
  V --> L[Adaption AI<br>main writer]
  V --> P[Polygon Amoy<br>fingerprints only]
```

**Tech stack:** HTML, CSS, JavaScript, Preact + htm (PWA) · Firebase Hosting, Auth, Firestore · Google Cloud Compute Engine (Debian 12) · Python 3.13, FastAPI, Uvicorn, SQLite · PyTorch, ONNX Runtime, scikit-learn, numpy · MegaDetector, SpeciesNet, BirdNET 3.0 · sentence-transformers, BM25 · Adaption AI (SEA-LION, Gemma 4) · Hugging Face models (multilingual-e5, Whisper) · faster-whisper, Edge TTS · web3.py, Polygon Amoy.

The same code also runs on one laptop without internet: double-click `start.bat` and open http://localhost:8000.

## Impact

- Scientists review the most unusual observations first, instead of scrolling through thousands of files.
- Officers stop chasing noise: 94% of noise is set aside automatically.
- Possible new species are kept, not hidden under a wrong name.
- Managers can see which declines are real before spending field budget, and where to send the next survey.

---

## Check it yourself

| Command | What it does |
|---|---|
| `check.bat` / `python check.py` | Tests every part with the real models, in a separate database |
| `python check_web.py` | Tests the live website: logins, roles, and that nobody sees more than allowed (32 checks) |
| `train.bat` / `python train.py` | Trains and tests our own noise model on ESC-50 |
| `get_data.bat`, `fresh.bat` | Get real Nilgiri photos and sounds with open licences from iNaturalist. The second set is used only for the model test, never to set the rules. |
| `python -m ai.ghost` | Works out the Ghost Population results again |
| `github.bat` | Scans every file for keys and passwords before pushing |

## Folders

| Folder | What is inside |
|---|---|
| `ai` | `judge.py` (open-set rules and reasons), `engine.py` (fusion, clustering, learning, model test), `wild_worker.py` (models), `signals.py` (finding calls in noise), `ghost.py` (bonus), `library.py` + `chat.py` + `writer.py` (RAG chat), `voice.py` |
| `backend` | FastAPI server: logins, uploads, data cleaning, spectrograms, Firebase sync, Polygon proofs |
| `frontend` | All screens, in English, Tamil and Hindi |
| `bonus` | The organisers' Ghost data and our results |
| `cloud` | One-command setup and shutdown of the Google Cloud station |
| `samples` | Ten sample files |
| `trainer` | Data and script for an optional fine-tuned writer on Adaption |

## Limits and next steps

- Known-species accuracy (64–73%) is limited by the public photo and sound models on Nilgiri species. Teaching by scientists raises it, and a larger local dataset would raise it more.
- Pattern discovery reuses the embeddings of pretrained models, centred on field data. A next step is training a self-supervised encoder on a large unlabelled Nilgiri archive.
- The model test uses 132 open-licence iNaturalist files, because no official test set was given for Mission 02.
- Polygon proofs use the Amoy test network.
- The models need about a minute to wake up after the station restarts. Uploads still work during that time.

## Privacy

Only the words of a question and the facts for its answer go to the online AI services. Exact places and photographers' names are never sent. Shared photo copies have GPS removed. Keys stay in `.env`, which never goes to GitHub.

Other AI service used: Gemini, as backup writer and for speech-to-text.

## Credits

ESC-50 by Karol J. Piczak (CC BY-NC). iNaturalist photos and sounds keep their author's name in each finding's note. Sample photos from Wikimedia Commons: elephant by Tisha Mukherjee (CC BY-SA 4.0), spotted deer by Yathin S Krishnappa (CC BY-SA 3.0), gaur and leopard by Charles J. Sharp (CC BY-SA 4.0), lion-tailed macaque by William Crochot (CC BY-SA 4.0), Malabar whistling thrush sound by T. R. Shankar Raman (CC BY-SA 4.0). Other sample sounds were made by computer. Models: MegaDetector, SpeciesNet (Google), BirdNET (Cornell Lab of Ornithology and Chemnitz University of Technology). Fonts: Anek (SIL OFL). Screens: Preact (MIT), htm, Firebase SDK (Apache 2.0).

Built by Sanchay Murugan, solo, at Ooty Hacks 2026.
