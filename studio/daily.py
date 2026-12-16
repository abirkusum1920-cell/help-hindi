"""রোজকার ঘড়ির সিদ্ধান্ত: আজ কী বানাতে হবে (Short না বড়), কোন বিষয়ে, কখন প্রকাশ — নাকি আজ বাদ।

python -m studio.daily decide   → GITHUB_OUTPUT-এ skip / kind / topic / publish_at লেখে, state/today.json রাখে
python -m studio.daily status ok|failed
"""
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from . import config
from .make import IST

TODAY = config.STATE / "today.json"
CONTROL = config.STATE / "control.json"


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def out(**kv):
    p = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{k}={v}" for k, v in kv.items()]
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def note(text):
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)


def decide():
    now = datetime.now(IST)
    day = now.strftime("%Y-%m-%d")
    ctl = load(CONTROL, {})
    forced = os.environ.get("FORCE", "").strip() == "1"  # হাতে চালালে আজকের হিসাব না দেখে বানায়
    if ctl.get("paused") and not forced:
        note("⏸️ নিয়ন্ত্রণ কেন্দ্রে এজেন্ট থামানো আছে — আজ কিছু বানানো হবে না।")
        return out(skip="true", kind="", topic="", topic_from="", publish_at="")
    t = load(TODAY, {})
    stale = False
    try:  # ৭ ঘণ্টার বেশি "চলছে" — মানে আটকে/বাতিল হয়েছিল (একটা কাজ সর্বোচ্চ ~৬ ঘণ্টা চলে)
        stale = t.get("status") == "running" and now - datetime.fromisoformat(t["started"]) > timedelta(hours=7)
    except Exception:
        pass
    if t.get("status") == "running" and not stale:
        # আগের ভিডিওর কাজ এখনো চলছে — সেটা প্রকাশ (বা শেষ) না হওয়া পর্যন্ত নতুন কাজ নয়
        note(f"⏳ আগের ভিডিওর কাজ ({t.get('date')}) এখনো চলছে — শেষ হলে তবে পরেরটা।")
        return out(skip="true", kind="", topic="", topic_from="", publish_at="")
    if t.get("date") == day and t.get("status") in ("running", "ok") and not stale and not forced:
        note(f"✅ আজকের ভিডিও আগেই শুরু/শেষ হয়েছে ({t.get('status')}) — দ্বিতীয়বার নয়।")
        return out(skip="true", kind="", topic="", topic_from="", publish_at="")
    kind = (os.environ.get("KIND") or "").strip() or ctl.get("next_kind") or config.WEEK_PLAN[now.weekday()]
    topic = (os.environ.get("TOPIC") or "").strip() or ctl.get("next_topic", "")
    topic_from = "user" if topic else "auto"
    if not topic:
        # আগের ভিডিওতে "अगले एपिसोड में …" বলে যে কথা দেওয়া হয়েছে — সেটাই আজকের বিষয়
        vids = load(config.STATE / "videos.json", [])
        used = set(load(config.STATE / "used_topics.json", []))
        if vids and vids[-1].get("next_topic") and vids[-1]["next_topic"] not in used:
            topic, topic_from = vids[-1]["next_topic"], "promise"
    # প্রকাশ ঠিক সন্ধ্যা ৭টায়; বানাতে দেরি হয়ে ৭টা পেরোলে তৈরি হওয়ামাত্র
    seven = now.replace(hour=19, minute=0, second=0, microsecond=0)
    publish_at = seven.isoformat() if now < seven - timedelta(hours=1) else ""
    TODAY.parent.mkdir(exist_ok=True)
    TODAY.write_text(json.dumps({"date": day, "kind": kind, "topic": topic, "status": "running",
                                 "run": os.environ.get("GITHUB_RUN_ID", ""), "started": now.isoformat(timespec="minutes")},
                                ensure_ascii=False, indent=1), encoding="utf-8")
    # একবার ব্যবহার হলে নিয়ন্ত্রণ কেন্দ্রের "পরের বিষয়" মুছে যায়
    if ctl.get("next_topic") or ctl.get("next_kind"):
        ctl["next_topic"], ctl["next_kind"] = "", ""
        CONTROL.write_text(json.dumps(ctl, ensure_ascii=False, indent=1), encoding="utf-8")
    note(f"🎬 আজ ({day}) বানানো হবে: **{'Short' if kind == 'short' else 'বড় ভিডিও'}**"
         + (f" — বিষয়: {topic}" if topic else " — বিষয় এজেন্ট নিজে বাছবে")
         + (f" · প্রকাশ: সন্ধ্যা ৭টা" if publish_at else " · তৈরি হলেই প্রকাশ"))
    out(skip="false", kind=kind, topic=topic.replace("\n", " "), topic_from=topic_from, publish_at=publish_at)


def status(s):
    t = load(TODAY, {})
    t["status"] = s
    t["finished"] = datetime.now(IST).isoformat(timespec="minutes")
    TODAY.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "decide":
        decide()
    else:
        status(sys.argv[2])
