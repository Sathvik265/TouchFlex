"""AI builder: describe a button, widget or a whole Touch Bar for an app, and a
Groq-hosted model writes it as TouchFlex button JSON.

Key: the GROQ_API_KEY environment variable, a GROQ_API_KEY=... line in
~/.touchflex/.env, or one saved from the editor (~/.touchflex/secrets.json,
readable only by you). The key is sent only to api.groq.com and never back to
the editor (it sees the last 4 characters).

What the model returns is never trusted: every button goes through the same
validation as profiles.json (schema.normalize_button), invalid ones are
dropped with the reason, and anything that runs code (shell / AppleScript) is
flagged so the editor shows the code before you add it. Nothing is added to a
profile until you click Add.
"""
import json
import os
import re
import ssl
import urllib.error
import urllib.request

from . import keys, palettes, schema
from .paths import home_dir

API = "https://api.groq.com/openai/v1"
# first one the key can use wins (the list from /models decides)
PREFERRED_MODELS = ("openai/gpt-oss-120b", "llama-3.3-70b-versatile", "moonshotai/kimi-k2-instruct",
                    "openai/gpt-oss-20b", "llama-3.1-8b-instant")
MAX_PROMPT = 2000
MAX_BUTTONS = 24
TIMEOUT_S = 90
KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{20,200}$")
# never offered, even for review: destructive / privilege / download-and-run
BLOCKED_CODE = re.compile(
    r"\brm\s+-[a-z]*[rf]|\bsudo\b|\bmkfs\b|\bdd\s+if=|\bdiskutil\s+(erase|partition)|"
    r"(curl|wget)[^|;&]*\|\s*(ba|z)?sh\b|with administrator privileges|\blaunchctl\s+(load|bootstrap)|"
    r"\bcsrutil\b|\bspctl\s+--master-disable|\bchmod\s+-R\s+777|>\s*/dev/disk|:\(\)\s*\{", re.I)


class AIError(RuntimeError):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


# ------------------------------------------------------------------ key / settings
def _secrets_path():
    return os.path.join(home_dir(), "secrets.json")


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _dotenv_key():
    try:
        with open(os.path.join(home_dir(), ".env"), encoding="utf-8") as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                if k.strip().removeprefix("export ").strip() == "GROQ_API_KEY":
                    return v.strip().strip("'\"") or None
    except OSError:
        pass
    return None


def get_key():
    """(key, source) - source: 'env', 'dotenv', 'app' or None."""
    k = os.environ.get("GROQ_API_KEY", "").strip()
    if k:
        return k, "env"
    k = _dotenv_key()
    if k:
        return k, "dotenv"
    k = _read_json(_secrets_path()).get("groqApiKey")
    if isinstance(k, str) and k:
        return k, "app"
    return None, None


def _write_secrets(d):
    os.makedirs(home_dir(), mode=0o700, exist_ok=True)
    path = _secrets_path()
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, path)


def set_key(key):
    """Save (or with None / "" remove) the key stored by the app."""
    d = _read_json(_secrets_path())
    if key:
        key = key.strip()
        if not KEY_RE.match(key):
            raise AIError("that does not look like a Groq API key", 400)
        d["groqApiKey"] = key
    else:
        d.pop("groqApiKey", None)
    _write_secrets(d)


def get_model():
    m = _read_json(_secrets_path()).get("groqModel")
    return m if isinstance(m, str) and m else None


def set_model(model):
    if model is not None and (not isinstance(model, str) or not re.match(r"^[A-Za-z0-9._/:\-]{1,100}$", model)):
        raise AIError("invalid model id", 400)
    d = _read_json(_secrets_path())
    if model:
        d["groqModel"] = model
    else:
        d.pop("groqModel", None)
    _write_secrets(d)


def status():
    key, source = get_key()
    return {"hasKey": bool(key), "source": source, "hint": ("…" + key[-4:]) if key else None,
            "model": get_model(), "preferred": list(PREFERRED_MODELS)}


# ------------------------------------------------------------------ HTTP
def _ctx():
    try:
        import certifi  # noqa: F401  (python.org builds have no system CA bundle)
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _request(path, body=None, key=None, timeout=TIMEOUT_S, opener=None):
    key = key or get_key()[0]
    if not key:
        raise AIError("no Groq API key: add one in the AI builder or set GROQ_API_KEY", 400)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method="POST" if data else "GET", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "TouchFlex"})
    try:
        if opener:
            raw = opener(req, timeout)
        else:
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
                raw = r.read()
        return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error", {}).get("message") or str(e)
        except (ValueError, AttributeError):
            msg = str(e)
        if e.code == 401:
            raise AIError("Groq rejected the API key (401)", 401)
        raise AIError(f"Groq error {e.code}: {msg}", 502 if e.code >= 500 else 400)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise AIError(f"could not reach Groq: {getattr(e, 'reason', e)}", 502)


def list_models(opener=None):
    d = _request("/models", opener=opener, timeout=20)
    ids = sorted(m["id"] for m in d.get("data", []) if isinstance(m, dict) and m.get("id")
                 and not re.search(r"whisper|tts|guard|playai|orpheus|prompt-guard", m["id"], re.I))
    return ids


def pick_model(available):
    m = get_model()
    if m:
        return m
    for p in PREFERRED_MODELS:
        if p in available:
            return p
    return available[0] if available else PREFERRED_MODELS[0]


# ------------------------------------------------------------------ the system prompt
def _widget_lines():
    out = []
    for w, desc in schema.WIDGETS.items():
        spec = schema.WIDGET_PARAMS.get(w, {})
        ps = []
        for k, v in spec.items():
            kind = v[0]
            ps.append(f"{k}: {'|'.join(map(str, v[1])) if kind == 'enum' else kind if kind in ('bool', 'regex') else f'{kind}({v[1]}..{v[2]})' if kind == 'num' else f'string<= {v[1]}'}")
        out.append(f"  - {w}: {desc}" + (f"  params {{{', '.join(ps)}}}" if ps else ""))
    return "\n".join(out)


def _examples():
    apps = palettes.apps()
    picks = [apps["Mail"]["items"][0], apps["Notion"]["items"][2], apps["Photos"]["items"][7],
             apps["System Settings"]["items"][3], apps["Spotify"]["items"][1], palettes.categories()["Text"][2]]
    return "\n".join(json.dumps(b, ensure_ascii=False) for _, b in picks)


def system_prompt():
    return f"""You are TouchFlex's Touch Bar designer. TouchFlex is a macOS app that gives every app its own \
Touch Bar (compiled into MTMR, "My TouchBar My Rules"). The user describes buttons, live widgets or a whole \
Touch Bar for an app; you design them and reply with ONE JSON object and nothing else.

## Output (exact shape)
{{
  "summary": "one sentence: what you built",
  "profile": {{"name": "App name", "matchBundleIds": ["com.example.app"], "matchUrlPatterns": []}} or null,
  "buttons": [ ...button objects, in left-to-right order... ],
  "notes": ["permissions or setup the user must know, e.g. Automation access to Mail"]
}}
Set "profile" when the request is about a specific app (give its real macOS bundle id) or a website \
(matchUrlPatterns like "youtube.com/watch", matchBundleIds []); otherwise null. At most {MAX_BUTTONS} buttons.

## Button objects
Common fields: "type", "label" (<= 12 chars; may be "" when there is an icon), "icon" ({{"kind":"sf","value":"<SF Symbol name>"}} \
or {{"kind":"emoji","value":"🎬"}} or null), "width" (points, 36-60 for one icon, more for text/live titles), \
"align" ("left"|"center"|"right"), "bordered" (true), "color" (null or "#RRGGBB" background), \
"longAction" (an action for long press, or {{"kind":"none"}}).
Types:
1. "button": a tap button. "action" is one of:
   - {{"kind":"keyCombo","combo":"cmd+shift+n"}} - modifiers: {', '.join(keys.MODIFIERS)}; keys: {', '.join(sorted(keys.KEYCODES))}
   - {{"kind":"media","key":"<one of {', '.join(sorted(keys.MEDIA_KEYS))}>"}}
   - {{"kind":"openUrl","url":"https://... or app-scheme:..."}} (System Settings panes: "x-apple.systempreferences:com.apple.wifi-settings-extension", \
"x-apple.systempreferences:com.apple.BluetoothSettings", "x-apple.systempreferences:com.apple.Displays-Settings.extension", \
"x-apple.systempreferences:com.apple.Sound-Settings.extension")
   - {{"kind":"appleScript","script":"..."}} - only for apps with an AppleScript dictionary
   - {{"kind":"shell","command":"..."}} - /bin/sh, no sudo
   - {{"kind":"typeText","text":"..."}} - types up to {schema.MAX_TYPE_TEXT} characters (emoji, snippets)
2. "scriptTitle": a LIVE title refreshed every "refreshInterval" seconds (>= 2; 10-60 for anything slow). Fields: \
"lang" ("appleScript"|"shell"), "source" (returns the text to show; return "" to hide), "refreshInterval", optional "action".
   AppleScript sources MUST start with `if application id "<bundle id>" is not running then return ""` before any \
`tell` (a tell would launch the app every refresh) and should wrap risky parts in try / on error return " ".
3. "widget": a built-in live widget: {{"type":"widget","widget":"<name>","params":{{...}}}}. Widgets:
{_widget_lines()}
4. "volume" / "brightness": sliders ({{"type":"volume","width":150,"align":"right"}}).

## Design rules
- The Touch Bar is ~1085 x 30 points; a typical app bar is 8-14 elements. Put Esc-like / navigation left, \
the app's most frequent actions centre, sliders right.
- Prefer keyCombo with the app's REAL, documented macOS shortcuts. Never invent a shortcut; if unsure, prefer the \
app's AppleScript dictionary, a URL scheme, or leave it out and say so in notes.
- Use real SF Symbol names (e.g. play.fill, square.and.pencil, trash, magnifyingglass, sidebar.left, \
arrowshape.turn.up.left). Prefer icons over text; use short text labels when no symbol fits.
- Live data (counts, status, now playing) = scriptTitle or a widget. Keep refreshInterval as large as the data allows.
- Never write destructive or privileged code (rm -rf, sudo, disk tools, downloading and running scripts, \
"with administrator privileges"), never send data over the network unless the user asked for that service.
- Colours only to highlight one or two key actions. Keep labels short.
- Reply with the JSON object only: no markdown fences, no comments.

## Examples of valid buttons
{_examples()}
"""


# ------------------------------------------------------------------ generate
def _context(profile):
    if not profile:
        return ""
    labels = []
    for b in profile.get("buttons", [])[:40]:
        a = b.get("action") or {}
        labels.append(b.get("label") or (b.get("icon") or {}).get("value") or b.get("widget") or b.get("type")
                      + (f" ({a.get('combo')})" if a.get("combo") else ""))
    return (f"\n\nThe user is editing the profile '{profile.get('name')}' for apps {profile.get('matchBundleIds')} "
            f"{profile.get('matchUrlPatterns') or ''}. It already has: {', '.join(map(str, labels)) or 'nothing'}. "
            "Do not repeat those; return only new elements, and set \"profile\" to null unless asked for a new profile.")


def _parse_json(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except ValueError:
                pass
    raise AIError("the model did not return valid JSON; try again or rephrase")


def _code_of(b):
    """The code a button would run (for review), or None."""
    out = []
    for key in ("action", "longAction"):
        a = b.get(key) or {}
        if a.get("kind") == "shell":
            out.append(("shell", a.get("command", "")))
        elif a.get("kind") == "appleScript":
            out.append(("AppleScript", a.get("script", "")))
    if b.get("type") == "scriptTitle":
        out.append(("live " + b.get("lang", "appleScript"), b.get("source", "")))
    return out


def clean(raw):
    """Validate the model's object -> {summary, profile, buttons:[{button, code, problems}], dropped, notes}."""
    if not isinstance(raw, dict):
        raise AIError("the model's reply was not a JSON object")
    items = raw.get("buttons") or []
    if not isinstance(items, list):
        items = []
    buttons, dropped = [], []
    for i, b in enumerate(items[:MAX_BUTTONS]):
        if not isinstance(b, dict):
            dropped.append({"index": i, "problems": ["not an object"]})
            continue
        b = {k: v for k, v in b.items() if k != "id"}
        if b.get("type", "button") == "mtmr":
            dropped.append({"index": i, "label": b.get("label"), "problems": ["raw MTMR items are not accepted from AI"]})
            continue
        if isinstance(b.get("label"), str):
            b["label"] = b["label"][:schema.MAX_LABEL]
        probs = []
        nb = schema.normalize_button(b, f"button {i + 1}", probs)
        code = _code_of(nb or {})
        if any(BLOCKED_CODE.search(c) for _, c in code):
            probs.append("blocked: the code looks destructive or privileged")
        if nb is None or probs:
            dropped.append({"index": i, "label": b.get("label"), "problems": probs or ["invalid"]})
            continue
        buttons.append({"button": nb, "code": [{"lang": l, "source": c} for l, c in code]})
    prof = raw.get("profile")
    profile = None
    if isinstance(prof, dict):
        bids = [x for x in prof.get("matchBundleIds") or [] if isinstance(x, str) and schema.BUNDLE_ID_RE.match(x)][:10]
        urls = [x for x in prof.get("matchUrlPatterns") or [] if isinstance(x, str) and 0 < len(x) <= 200][:10]
        name = prof.get("name") if isinstance(prof.get("name"), str) else ""
        if bids or urls:
            profile = {"name": (name.strip() or "AI profile")[:schema.MAX_NAME], "matchBundleIds": bids, "matchUrlPatterns": urls}
    notes = [n[:300] for n in raw.get("notes") or [] if isinstance(n, str)][:8]
    summary = raw.get("summary") if isinstance(raw.get("summary"), str) else ""
    return {"summary": summary[:300], "profile": profile, "buttons": buttons, "dropped": dropped, "notes": notes}


def generate(prompt, profile=None, model=None, opener=None):
    if not isinstance(prompt, str) or not prompt.strip():
        raise AIError("describe what to build", 400)
    if len(prompt) > MAX_PROMPT:
        raise AIError(f"keep the request under {MAX_PROMPT} characters", 400)
    model = model or get_model() or PREFERRED_MODELS[0]
    body = {"model": model, "temperature": 0.3, "max_completion_tokens": 6000,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system_prompt()},
                         {"role": "user", "content": prompt.strip() + _context(profile)}]}
    try:
        d = _request("/chat/completions", body, opener=opener)
    except AIError as e:
        if "response_format" not in str(e) and "json" not in str(e).lower():
            raise
        body.pop("response_format")  # a model without JSON mode: ask anyway
        d = _request("/chat/completions", body, opener=opener)
    try:
        text = d["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise AIError("unexpected reply from Groq")
    out = clean(_parse_json(text))
    out["model"] = d.get("model", model)
    return out
