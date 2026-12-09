"""Gemini চাবি পরীক্ষা: চাবি চলে কি না, হিন্দি লেখা আর কণ্ঠের মডেল পাওয়া যায় কি না।"""
import json, os, sys, urllib.request
from datetime import datetime, timezone, timedelta

BASE = "https://generativelanguage.googleapis.com/v1beta"


def call(url, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def main():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    out = {"time": datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d %H:%M")}
    try:
        models = []
        page = ""
        while True:
            r = call(f"{BASE}/models?pageSize=200&key={key}{page}")
            models += [m["name"].split("/")[-1] for m in r.get("models", [])]
            if not r.get("nextPageToken"):
                break
            page = f"&pageToken={r['nextPageToken']}"
        out["text_models"] = sorted(m for m in models if "flash" in m and "tts" not in m and "image" not in m)[:12]
        out["tts_models"] = sorted(m for m in models if "tts" in m)
        txt = None
        for m in ["gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-flash-latest", "gemini-3.5-flash"]:
            try:
                r = call(f"{BASE}/models/{m}:generateContent?key={key}",
                         {"contents": [{"parts": [{"text": "एक छोटे वाक्य में हिंदी में बताइए: बाढ़ में सबसे पहले क्या करें?"}]}]},
                         timeout=150)
                txt = r["candidates"][0]["content"]["parts"][0]["text"].strip()
                out["text_model_used"] = m
                break
            except urllib.error.HTTPError as e:
                out.setdefault("text_errors", []).append(f"{m}: {e.code}")
            except Exception as e:  # noqa — সময় পেরোলে পরের মডেল
                out.setdefault("text_errors", []).append(f"{m}: {type(e).__name__}")
        out["sample_hindi"] = (txt or "")[:200]
        out["ok"] = bool(txt) and bool(out["tts_models"])
    except urllib.error.HTTPError as e:
        out["ok"] = False
        out["error"] = f"{e.code} {e.read().decode()[:300]}"
    except Exception as e:  # noqa
        out["ok"] = False
        out["error"] = repr(e)[:300]
    print(json.dumps(out, ensure_ascii=False, indent=1))
    os.makedirs("state", exist_ok=True)
    json.dump(out, open("state/gemini-check.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    line = ("✅ Gemini চাবি ঠিক আছে — হিন্দি লেখা ও কণ্ঠের মডেল পাওয়া যাচ্ছে।" if out["ok"]
            else f"❌ Gemini চাবিতে সমস্যা: {out.get('error') or out.get('text_errors') or 'কণ্ঠের মডেল নেই'} — Claude-কে জানান।")
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        open(summ, "a", encoding="utf-8").write("### Gemini চাবি পরীক্ষা\n" + line + "\n")
    sys.exit(0 if out["ok"] else 1)


if __name__ == "__main__":
    main()
