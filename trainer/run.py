"""Uses our Adaption account: first a small test, then training our own writer model.

Start it with adaption.bat. It remembers where it stopped, so it can be started again at any time.
Nothing that costs many credits starts before you type YES.
"""
import json
import os
import sys
import time

from ai import writer
from backend.config import PROJECT

HOME = PROJECT / "ML" / "adaption"
STATE = HOME / "state.json"
BASES = ["google/gemma-3-4b-it", "Qwen/Qwen3.5-4B"]              # small enough for our 6 GB graphics card, and 1,000 rows are enough


def load():
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save(**more):
    HOME.mkdir(parents=True, exist_ok=True)
    state = {**load(), **more}
    STATE.write_text(json.dumps(state, indent=1, default=str), encoding="utf-8")
    return state


def try_chat():
    """One question in each language, through the same door as the app."""
    parts = ["FINDINGS\nTotal findings: 3. Known: Gaur 2. Maybe new: Unknown 4, place Avalanche.", "LIBRARY\n[1] Nilgiri tahr, Animal notes: Lives on high grassland and cliffs, as in Mukurthi."]
    for lang, q in (("en", "Where does the Nilgiri tahr live?"), ("ta", "நீலகிரி வரையாடு எங்கே வாழ்கிறது?"), ("hi", "नीलगिरि तहर कहाँ रहता है?")):
        from ai import chat
        start = time.time()
        text = writer.adaption.ask(parts + [f"QUESTION\n{q}"], chat.RULES.format(lang=writer.LANG[lang]), writer.Reply)
        print(f"   {lang}  {text.strip()[:300]}  ({time.time() - start:.0f} s)", flush=True)


def small_file():
    """Only the two columns that are needed for training."""
    rows = [json.loads(x) for x in (HOME / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    path = HOME / "kurinji_writer.jsonl"
    path.write_text("".join(json.dumps({"prompt": r["prompt"], "completion": r["completion"]}, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return path, len(rows)


def main():
    if not os.environ.get("ADAPTION_API_KEY", "").strip():
        raise SystemExit("ADAPTION_API_KEY is empty. Open the .env file in the Ooty Hacks folder and add it.")
    import adaption
    client = adaption.Adaption(timeout=60)
    state = load()

    print("STEP 1: ask the ready models one question in each language")
    try_chat()
    save(chat_ok=True)

    print("\nSTEP 2: send our training data")
    if not state.get("dataset"):
        path, n = small_file()
        sent = client.datasets.upload_file(path, name="Kurinji writer", processing_mode="raw", column_mapping={"prompt": "prompt", "completion": "completion"})
        state = save(dataset=sent.dataset_id, rows=n)
        print(f"   {n} rows sent")
    ready = client.datasets.wait_for_completion(state["dataset"])
    if ready.status != "succeeded":
        raise SystemExit(f"   The data was not accepted: {ready.status} {ready.error_data}")
    print(f"   The data is ready: {ready.row_count} rows")

    print("\nSTEP 3: choose the model to teach")
    offered = {m.id: m for m in client.autoscientist.list_models().models}
    base = state.get("base") or next((b for b in BASES if b in offered), None)
    if not base:
        raise SystemExit(f"   Our small models are not offered. These are: {', '.join(offered)}")
    plan = client.autoscientist.recommend_hyperparams(dataset_id=state["dataset"], model=base)
    save(base=base, plan=plan.to_dict(), offered=sorted(offered))
    print(f"   {base}, {plan.hyperparams.n_epochs} rounds through the data")

    print("\nSTEP 4: train our own model")
    if not state.get("run"):
        print("   This uses Adaption credits and can take a few hours. The cost is not shown here.")
        print("   You can see the price and your balance on adaptionlabs.ai before you say yes.")
        if input("   Type YES to start, or press Enter to stop here: ").strip() != "YES":
            return print("   Stopped. No training was started.")
        run = client.autoscientist.create(dataset_id=state["dataset"], model=base, data_format="chat", idempotency_key="kurinji-writer-1")
        state = save(run=run.id)
        print(f"   Training has started: {run.id}")
    last = None
    while True:
        try:
            run = client.autoscientist.get(state["run"])
        except adaption.APIConnectionError:
            time.sleep(60)                                       # the training goes on at Adaption without our internet
            continue
        now = f"{run.status}, round {run.iterations_completed:.0f} of {run.max_iterations:.0f}, better than before in {(run.best_win_rate or 0) * 100:.0f}% of tests"
        if now != last:
            print(f"   {time.strftime('%H:%M')}  {now}", flush=True)
            save(status=run.status, result=run.to_dict())
            last = now
        if run.status in ("succeeded", "failed", "cancelled"):
            break
        time.sleep(60)
    if run.status != "succeeded":
        raise SystemExit(f"   The training did not finish: {run.error or run.status}")

    print("\nSTEP 5: download our model")
    target = HOME / "kurinji_writer_model.tgz"
    if run.download_available and not target.exists():
        part = target.with_suffix(".part")
        with client.autoscientist.with_streaming_response.download(run.id) as answer:
            answer.stream_to_file(part)
        part.replace(target)
    print(f"   Saved: {target}" if target.exists() else "   The model cannot be downloaded yet. Start adaption.bat again later.")


if __name__ == "__main__":
    try:
        main()
    except writer.NoWriter as e:
        sys.exit(f"   {e}")
