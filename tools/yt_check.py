"""YouTube চাবি পরীক্ষা: চাবিটা কোন চ্যানেল খোলে, Help Hindi কি না।"""
import json, os, sys, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

EXPECTED = "UC_zbWrnEpF9cg_PUX7F2Sgw"  # Help Hindi (@HelpHindiTips)


def post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode())
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    out = {"time": datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d %H:%M")}
    try:
        tok = post("https://oauth2.googleapis.com/token", {
            "client_id": os.environ["YT_CLIENT_ID"].strip(),
            "client_secret": os.environ["YT_CLIENT_SECRET"].strip(),
            "refresh_token": os.environ["YT_REFRESH_TOKEN"].strip(),
            "grant_type": "refresh_token"})
        out["scopes"] = sorted(tok.get("scope", "").split())
        ch = get("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", tok["access_token"])
        items = ch.get("items", [])
        out["channels"] = [{"id": c["id"], "title": c["snippet"]["title"],
                            "handle": c["snippet"].get("customUrl", "")} for c in items]
        out["ok"] = any(c["id"] == EXPECTED for c in items)
    except urllib.error.HTTPError as e:
        out["ok"] = False
        out["error"] = f"{e.code} {e.read().decode()[:400]}"
    except Exception as e:  # noqa
        out["ok"] = False
        out["error"] = repr(e)[:400]
    print(json.dumps(out, ensure_ascii=False, indent=1))
    os.makedirs("state", exist_ok=True)
    json.dump(out, open("state/yt-check.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    lines = ["### YouTube চাবি পরীক্ষা"]
    if out.get("ok"):
        lines.append("✅ চাবি ঠিক আছে — এটা **Help Hindi (@HelpHindiTips)** চ্যানেল খোলে।")
    elif out.get("channels"):
        names = ", ".join(c["title"] for c in out["channels"])
        lines.append(f"❌ চাবিটা ভুল চ্যানেল খুলছে: **{names}**। Help Hindi নয় — Claude-কে জানান।")
    else:
        lines.append(f"❌ চাবি কাজ করছে না: {out.get('error', 'কোনো চ্যানেল পাওয়া যায়নি')} — Claude-কে জানান।")
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        open(summ, "a", encoding="utf-8").write("\n".join(lines) + "\n")
    sys.exit(0 if out.get("ok") else 1)


if __name__ == "__main__":
    main()
