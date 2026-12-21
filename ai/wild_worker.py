"""The animal models. This runs on its own, with the Python in Tools/wild.

Photos: MegaDetector finds the animals, SpeciesNet names them.
Sounds: BirdNET names birds, frogs, insects and mammals.
Both also give a "meaning code" (a list of numbers). Things that look or sound alike get codes that are close together.
Started by models.py. It only listens on this computer, and needs a secret word to connect.
"""
import base64
import json
import os
import sys
import traceback
from multiprocessing.connection import Client

# The photo model was saved with a part called "models". Without this line, Python would open our own models.py instead.
_HERE = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))
sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.abspath(p or ".")) != _HERE]

import numpy as np  # noqa: E402

TOP = 12


def pack(v):
    v = np.asarray(v, np.float32).reshape(-1)
    v = v / (np.linalg.norm(v) + 1e-9)
    return base64.b64encode(v.astype(np.float16).tobytes()).decode()


class Photos:
    def __init__(self, model=None):
        if model is None:
            from speciesnet import DEFAULT_MODEL, SpeciesNet
            model = SpeciesNet(DEFAULT_MODEL, geofence=False)
        self.find, self.name, fence = model.detector, model.classifier, model.ensemble.geofence_map
        self.labels = [self.name.labels[i].split(";") for i in range(len(self.name.labels))]
        # Animals that do not live in India, from SpeciesNet's own country list
        self.outside = np.zeros(len(self.labels), bool)
        for i, parts in enumerate(self.labels):
            allow = (fence.get(";".join(parts[1:6])) or {}).get("allow")
            block = (fence.get(";".join(parts[1:6])) or {}).get("block")
            self.outside[i] = bool((allow and "IND" not in allow) or (block and "IND" in block and not block["IND"]))
        self.caught = []
        for part in self.name.model.modules():               # keep what each part of the model sees, for the code
            if not list(part.children()):
                part.register_forward_hook(self._keep)

    def _keep(self, part, given, out):
        """The last long list of numbers before the names is the meaning code."""
        for x in (out, *given):
            if hasattr(x, "flatten") and x.ndim >= 2 and x.dtype.is_floating_point:
                length = max(x.shape[1:])
                if 512 <= length <= 4096 and length != len(self.labels) and x[0].numel() == length:
                    self.caught = [x.flatten(1)]
                    return

    def look(self, path):
        import torch
        from speciesnet.utils import BBox, load_rgb_image
        img = load_rgb_image(path)
        if img is None:
            return {"error": "photo"}
        found = self.find.predict(path, self.find.preprocess(img)).get("detections", [])
        boxes = [{"what": d["label"], "sure": round(float(d["conf"]), 4), "box": [round(float(b), 4) for b in d["bbox"]]}
                 for d in found if d["conf"] >= .1][:12]
        animals = [b for b in boxes if b["what"] == "animal"][:8]
        # With no animal found, look at the whole photo once. It may be too dark for the finder.
        places = [b["box"] for b in animals] or [[0, 0, 1, 1]]
        crops = self.name.preprocess(img, bboxes=[BBox(*b) for b in places])
        batch = torch.from_numpy(np.stack([c.arr for c in crops]).astype(np.float32) / 255).to(self.name.device)
        self.caught = []
        with torch.inference_mode():
            p = torch.softmax(self.name.model(batch).float(), -1).cpu().numpy()
        codes = self.caught[0].float().cpu().numpy() if self.caught else np.sqrt(p)
        out = []
        for i, scores in enumerate(p):
            best = np.argsort(-scores)[:TOP]
            family = {}
            for j, s in enumerate(scores):
                if s > .002:
                    key = self.labels[j][3] or self.labels[j][2] or self.labels[j][1]
                    family[key] = family.get(key, 0) + float(s)
            x, y, w, h = places[i]
            small = np.asarray(img.crop((int(x * img.width), int(y * img.height), int((x + w) * img.width), int((y + h) * img.height)))
                               .convert("L").resize((224, 224)), np.float32)
            edges = small[1:-1, 1:-1] * 4 - small[:-2, 1:-1] - small[2:, 1:-1] - small[1:-1, :-2] - small[1:-1, 2:]
            out.append({"names": [{"sci": f"{self.labels[j][4]} {self.labels[j][5]}".strip().capitalize(), "name": self.labels[j][6],
                                   "family": self.labels[j][3], "group": self.labels[j][1], "p": round(float(scores[j]), 4),
                                   "outside": bool(self.outside[j])} for j in best],
                        "families": {k: round(v, 4) for k, v in sorted(family.items(), key=lambda f: -f[1])[:8]},
                        "code": pack(codes[i]), "sharp": round(float(edges.var()), 1), "light": round(float(small.mean()), 1),
                        "pixels": int(min(w * img.width, h * img.height))})
        return {"boxes": boxes, "crops": out, "whole": not animals}


class Sounds:
    """Keeps BirdNET's helper processes open, so each sound takes a moment and not a minute."""
    def __enter__(self):
        import birdnet
        model = self.model = birdnet.load("acoustic", "3.0", "onnx")
        self.geo = birdnet.load("geo", "3.0", "onnx")
        self.names = model.predict_session(top_k=6, n_workers=1, batch_size=4, overlap_duration_s=1.0, default_confidence_threshold=.03)
        self.codes = model.encode_session(n_workers=1, batch_size=4)
        self.names.__enter__()
        self.codes.__enter__()
        return self

    def __exit__(self, *error):
        self.codes.__exit__(*error)
        self.names.__exit__(*error)

    def look(self, path):
        table = self.names.run(path).to_dataframe()
        heard = [{"t": round(float(r.start_time), 2), "name": str(r.species_name), "p": round(float(r.confidence), 4)}
                 for r in table.itertuples()]
        got = self.codes.run(path)
        codes = np.asarray(got.embeddings)[0].astype(np.float32)
        hidden = np.asarray(got.embeddings_masked)[0]
        codes = [c for c, m in zip(codes, hidden.reshape(len(hidden), -1)[:, 0]) if not m]
        return {"heard": heard, "codes": [pack(c) for c in codes]}

    def lives(self, lat, lon, week):
        got = self.geo.predict(lat, lon, week=week)
        return {"here": {str(n): round(float(p), 3) for n, p in zip(got.species_list, got.species_probs) if p >= .02},
                "all": sorted({str(n).split("_")[0] for n in got.species_list})}


def main():
    line = Client(("127.0.0.1", int(sys.argv[1])), authkey=bytes.fromhex(os.environ["KURINJI_LINE"]))

    def tell(**words):
        line.send_bytes(json.dumps(words).encode())
    photos = sounds = None
    ready = {}
    try:
        photos = Photos()
        ready["photo"] = str(photos.name.device)
    except Exception as e:
        traceback.print_exc()
        ready["photo_error"] = f"{type(e).__name__}: {e}"[:300]
    tell(step="photo", **ready)
    try:
        sounds = Sounds().__enter__()
        ready["sound"] = "cpu"
    except Exception as e:
        traceback.print_exc()
        sounds = None
        ready["sound_error"] = f"{type(e).__name__}: {e}"[:300]
    tell(step="ready", **ready)
    try:
        while True:
            ask = json.loads(line.recv_bytes())
            try:
                if ask["do"] == "photo":
                    tell(**(photos.look(ask["path"]) if photos else {"error": "no photo model"}))
                elif ask["do"] == "sound":
                    tell(**(sounds.look(ask["path"]) if sounds else {"error": "no sound model"}))
                elif ask["do"] == "names":                    # every animal that each model can name
                    tell(photo=sorted({f"{p[4]} {p[5]}" for p in photos.labels if p[4] and p[5]}) if photos else [],
                         sound=sorted({str(n).split("_")[0].lower() for n in sounds.model.species_list}) if sounds else [])
                elif ask["do"] == "lives":
                    tell(**(sounds.lives(ask["lat"], ask["lon"], ask["week"]) if sounds else {"error": "no sound model"}))
                else:
                    break
            except Exception as e:
                traceback.print_exc()
                tell(error=f"{type(e).__name__}: {e}"[:300])
                if ask["do"] == "sound":
                    break                                     # its helpers may be broken now, so start fresh
    except (EOFError, ConnectionError, OSError):
        pass                                                  # Kurinji was closed
    finally:
        if sounds:
            sounds.__exit__(None, None, None)


if __name__ == "__main__":
    main()
