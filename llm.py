import os, re, json, hashlib, urllib.request, urllib.error

CACHE = ".llm_cache.json"
MAX_CALLS = int(os.environ.get("LLM_MAX_CALLS", "3"))
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
STATS = {"calls": 0, "cache_hits": 0, "source": "template", "reason": "not tried"}

def template(j):
    r, g = j["route"], j.get("gate")
    if g is None:
        return (f"Route {r}: we're still checking your gate. Dispatch has not cleared "
                f"this route yet, so please ask the transport desk.")
    return f"Route {r}: go to Gate {g}. Dispatch has confirmed this gate for your route."

def _valid(j, text):
    """Reject any text that could mislead: wrong or extra numbers, missing route, no desk hint."""
    r, g = j["route"], j.get("gate")
    if not text or len(text) > 300 or r not in text:
        return False
    allowed = set(re.findall(r"\d+", r))
    if g is None:
        return "transport desk" in text.lower() and set(re.findall(r"\d+", text)) <= allowed
    allowed.add(str(g))
    nums = set(re.findall(r"\d+", text))
    return str(g) in nums and nums <= allowed

def _load():
    try:
        with open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def brief(j, force=False):
    """j needs only 'route' and 'gate'. Nothing else is ever read or sent."""
    base = template(j)
    key = os.environ.get("GEMINI_API_KEY")
    if os.environ.get("USE_LLM") != "1":
        STATS.update(source="template", reason="USE_LLM is not 1"); return base
    if not key:
        STATS.update(source="template", reason="GEMINI_API_KEY not set"); return base
    facts = (f"Route {j['route']}, gate unknown, dispatch has not cleared it, ask the transport desk."
             if j.get("gate") is None else
             f"Route {j['route']}, Gate {j['gate']}, confirmed by dispatch.")
    prompt = ("Write a one or two sentence shuttle update for a rider. Use only these facts, "
              "add no other numbers, times or names, and keep the route code exactly as written. "
              "Facts: " + facts)
    h = hashlib.sha256((MODEL + prompt).encode()).hexdigest()
    cache = _load()
    if not force and h in cache and _valid(j, cache[h]):
        STATS["cache_hits"] += 1
        STATS.update(source="cache", reason="served from cache"); return cache[h]
    if STATS["calls"] >= MAX_CALLS:
        STATS.update(source="template", reason="call limit reached"); return base
    STATS["calls"] += 1
    try:
        req = urllib.request.Request(
            URL.format(MODEL),
            data=json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                             "generationConfig": {"temperature": 0, "maxOutputTokens": 256}}).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": key})
        data = json.load(urllib.request.urlopen(req, timeout=15))
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except urllib.error.HTTPError as e:
        STATS.update(source="template", reason=f"HTTP {e.code}: {e.read()[:500].decode('utf-8', 'replace')}")
        return base
    except Exception as e:
        STATS.update(source="template", reason=f"{type(e).__name__}: {str(e)[:120]}"); return base
    if not _valid(j, text):
        STATS.update(source="template", reason="model text failed validation"); return base
    cache[h] = text
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(cache, f)
    STATS.update(source="model", reason="ok")
    return text

if __name__ == "__main__":      # python llm.py --check   (2 calls at most, cache ignored)
    for j in ({"route": "R017", "gate": 7}, {"route": "R017", "gate": None}):
        print(brief(j, force=True)); print("  ", STATS)