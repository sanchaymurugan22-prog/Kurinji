"""The language model that writes the answers. Adaption, Gemini, or a model on this computer. If one fails, the next one answers."""
import json
import logging
import os
import re
import queue
import threading
import time

from pydantic import BaseModel

log = logging.getLogger("kurinji")
OFFLINE = "qwen3.5:4b"
OURS = "kurinji-writer"                                          # the model that we trained on Adaption, if it is installed in Ollama
# Models that run at Adaption. SEA-LION knows the languages of Asia, so it comes first.
HOSTED = ["nemotron-SEA-LION-v4.8-120b-a12b", "gemma-4-31b-it", "gemma-4-26b-a4b-it"]
AS_JSON = 'Answer only with JSON in this form: {"answer": "your full answer, in 2 to 5 short sentences, written in LANGUAGE", "sources": [numbers]}'
SCRIPT = {"Tamil": r"[\u0B80-\u0BFF]", "Hindi": r"[\u0900-\u097F]"}   # an answer in these languages must use their letters
LANG = {"en": "English", "ta": "Tamil", "hi": "Hindi"}


class NoWriter(RuntimeError):
    """No language model can answer right now."""


class Reply(BaseModel):
    answer: str
    sources: list[int]


class Gemini:
    name = "Gemini"

    def __init__(self):
        self.client, self.models, self.rest, self.good = None, [], {}, None

    def open(self):
        if self.client:
            return
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not key:
            raise NoWriter("GEMINI_API_KEY is empty in the .env file")
        from google import genai
        client = genai.Client(api_key=key, http_options={"timeout": 40000})
        names = [m.name.replace("models/", "") for m in client.models.list()]
        plain_flash = [n for n in names if re.fullmatch(r"gemini-\d+(\.\d+)?-flash(-lite)?", n)]
        newest = sorted(plain_flash, key=lambda n: ("lite" in n, -float(n.split("-")[1])))
        self.models = [n for n in ("gemini-flash-latest",) if n in names] + newest[:3] + [n for n in newest[3:] if "lite" in n][:1]
        if not self.models:
            raise NoWriter("This Gemini key has no Flash model")
        self.client = client

    def ask(self, parts, system=None, shape=None, budget=45):
        """Never waits longer than `budget` seconds. Google's models are often busy for a few seconds, so:
        the model that answered last time goes first (else the light, fast one); a model with no answer
        after 12 seconds gets a helper; a busy model rests 15 seconds and is then tried again."""
        if self.rest.get("internet", 0) > time.time():
            raise NoWriter("Gemini could not be reached a moment ago")
        self.open()
        from google.genai import errors
        box, began, end, last, running = queue.Queue(), time.time(), time.time() + budget, None, set()

        def one(model):
            try:
                box.put((model, self._one(model, parts, system, shape), None))
            except Exception as e:
                box.put((model, None, e))

        def start():
            free = [m for m in self.models if m not in running and self.rest.get(m, 0) <= time.time()]
            if not free:
                return False
            model = min(free, key=lambda m: (m != self.good, "lite" not in m, self.models.index(m)))
            running.add(model)
            threading.Thread(target=one, args=(model,), daemon=True).start()
            return True

        while time.time() < end:
            if not running and not start():
                wake = min([self.rest.get(m, 0) for m in self.models] + [end])
                time.sleep(max(.5, min(wake, end) - time.time()))  # every model is busy: wait for the first one to rest
                continue
            try:
                model, text, error = box.get(timeout=max(.1, min(12, end - time.time())))
            except queue.Empty:
                start()                                          # this model is slow, so another one helps
                continue
            running.discard(model)
            if text:
                self.good = model if time.time() - began < 12 else self.good   # remember only a fast model
                return text
            last = error
            if isinstance(error, errors.APIError):
                self.rest[model] = time.time() + {503: 15, 500: 15, 504: 60, 429: 600}.get(error.code, 600)
            start()
        if last is not None and not isinstance(last, (errors.APIError, NoWriter)) and "Timeout" not in type(last).__name__:
            self.rest["internet"] = time.time() + 60             # no connection at all: the spare model answers for one minute
        why = getattr(last, "code", None) or (type(last).__name__ if last else "too slow")
        raise NoWriter(f"Gemini cannot answer now: {why}")

    def _one(self, model, parts, system, shape):
        """One Gemini model. Short thinking is faster; older models do not know it, so they get a second try without it."""
        from google.genai import errors, types
        more = {"response_mime_type": "application/json", "response_schema": shape} if shape else {}
        for think in ({"thinking_config": types.ThinkingConfig(thinking_level="low")}, {}):
            try:
                return self.client.models.generate_content(model=model, contents=parts, config=types.GenerateContentConfig(
                    system_instruction=system, temperature=.2, **more, **think)).text
            except errors.APIError as e:
                if e.code == 400 and think:
                    continue
                raise


class Adaption:
    name = "Adaption"

    def __init__(self):
        self.client, self.rest = None, {}

    def ask(self, parts, system=None, shape=None):
        key = os.environ.get("ADAPTION_API_KEY", "").strip()
        if not key:
            raise NoWriter("ADAPTION_API_KEY is empty in the .env file")
        if self.rest.get("internet", 0) > time.time():
            raise NoWriter("Adaption could not be reached a moment ago")
        try:
            import adaption
        except ImportError as e:
            raise NoWriter("The adaption package is not installed") from e
        self.client = self.client or adaption.Adaption(api_key=key, timeout=30, max_retries=0)
        talk = [{"role": "system", "content": system or ""}, {"role": "user", "content": "\n\n".join(parts + ([as_json(system)] if shape else []))}]
        last = None
        start = time.time()
        for model in HOSTED:
            if self.rest.get(model, 0) > time.time() or time.time() - start > 35:
                continue
            for more in ({"response_format": {"type": "json_object"}, "reasoning_effort": "none"} if shape else {"reasoning_effort": "none"}, {}):
                try:                                             # some models do not know these two settings, so the second try is without them
                    text = self.client.chat.completions.create(model=model, messages=talk, temperature=.2, max_tokens=1500, **more).choices[0].message.content
                    if text:
                        return text
                    break
                except adaption.APIStatusError as e:
                    last = e.status_code
                    if last == 400 and more:
                        continue
                    if last in (401, 402, 403):
                        raise NoWriter(f"Adaption refused the key or has no credits left ({last})") from None
                    self.rest[model] = time.time() + (60 if last in (429, 500, 502, 503) else 600)
                    break
                except adaption.APIConnectionError as e:
                    self.rest["internet"] = time.time() + 60
                    raise NoWriter("Adaption cannot be reached") from e
        raise NoWriter(f"Adaption is busy: {last or 'no answer'}")


class Offline:
    name = "Offline model"
    patience = 150                                               # seconds. The first answer is slow, because the model has to be loaded

    def ask(self, parts, system=None, shape=None):
        try:
            import ollama
            client = ollama.Client(timeout=self.patience)
            ours = any((m.model or "").startswith(OURS) for m in client.list().models)
            self.name = "Our own model" if ours else "Offline model"
            talk = [{"role": "user", "content": one_text(parts + ([as_json(system)] if shape else []), system)[-12000:]}] if ours else \
                   [{"role": "system", "content": system or ""}, {"role": "user", "content": "\n\n".join(parts)[-9000:]}]
            reply = client.chat(model=OURS if ours else OFFLINE, think=None if ours else False, messages=talk, format=shape.model_json_schema() if shape else None,
                                options={"temperature": .2, "num_ctx": 6144, "num_predict": 500}, keep_alive="30m")
            return reply.message.content
        except Exception as e:
            raise NoWriter(f"The offline model is not running: {type(e).__name__}") from e


gemini, offline, adaption = Gemini(), Offline(), Adaption()


def language(system):
    """The language that the rules ask for."""
    found = re.search(r"Answer in (\w+)", system or "")
    return found[1] if found and found[1] in LANG.values() else "English"


def as_json(system):
    return AS_JSON.replace("LANGUAGE", language(system))


def weak(answer, system):
    """A reply that is too short to help, or in the wrong language. Then the next model may do better."""
    rule = SCRIPT.get(language(system))
    return len(answer.strip()) < 25 or bool(rule and not re.search(rule, answer))


def one_text(parts, system):
    """The rules and the facts as one text. Our own model was trained with exactly this form."""
    return "\n\n".join([system or "", *parts]).strip()


def order(choice):
    return {"offline": [offline, gemini, adaption], "adaption": [adaption, gemini, offline]}.get(choice, [gemini, adaption, offline])


def write(parts, system, choice="gemini", shape=None):
    """Asks the chosen model, and the other one if it fails. Returns the answer and who wrote it."""
    why = []
    offline.patience = 150 if choice == "offline" else 30        # as a spare, it must not keep people waiting
    spare = None                                                 # a weak answer is kept, in case no model does better
    for who in order(choice):
        try:
            text = who.ask(parts, system, shape)
            if not shape:
                answer, reply = plain(text), None
            else:
                found = re.search(r"\{.*\}", text, re.S)
                reply = shape.model_validate(json.loads(found[0] if found else text))
                answer = reply.answer = plain(reply.answer)
            result = (reply if shape else answer), who.name
            if not weak(answer, system):
                return result
            why.append(f"{who.name} gave a short answer or used the wrong language")
            spare = spare or (result if answer.strip() else None)
        except NoWriter as e:
            why.append(str(e))
        except ValueError:
            why.append(f"{who.name} gave a broken answer")
    if spare:
        return spare
    log.warning("No language model answered: %s", "; ".join(why))
    raise NoWriter("; ".join(why))


def plain(text):
    """Removes stars and hash signs, because the screen shows plain words."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"^\s*#+\s*", "", text, flags=re.M)
    return re.sub(r"^\s*[*-]\s+", "• ", text, flags=re.M).strip()
