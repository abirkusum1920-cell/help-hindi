"""সাপ্তাহিক শিক্ষা আর শিরোনাম বদল।

python -m studio.insights weekly   (রবিবার সকালে)
  - গত ১৪ দিনের প্রতিটা ভিডিওর ভিউ, গড়ে কত শতাংশ দেখা হয়েছে, নতুন ফলোয়ার → state/insights.json
    (বড় ভিডিওর বিষয় বাছাইয়ে লাগে: সপ্তাহের সেরা Short-এর "पूरी कहानी")
  - Gemini সেই সংখ্যা দেখে ৩–৫টা শিক্ষা লেখে → knowledge/lessons.md-এর "সাপ্তাহিক শিক্ষা" অংশ (শেষ ১২টা থাকে)
python -m studio.insights titles   (রোজ সকালে)
  - ২–৭ দিন বয়সী যে ভিডিও বাকিদের অর্ধেকও ভিউ পায়নি, তার শিরোনাম একবার বদলায় (সৎ শিরোনাম), ফল মনে রাখে
"""
import json
import os
import re
import statistics
import sys
from datetime import date, datetime, timedelta

from . import config, gemini, writer, youtube
from .make import IST

INS = config.STATE / "insights.json"
LESSONS = config.ROOT / "knowledge" / "lessons.md"
WEEKLY_HEAD = "## ১০. সাপ্তাহিক শিক্ষা (এজেন্ট নিজে লেখে)"


def load(p, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return d


def summary(msg):
    print(msg, flush=True)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(msg + "\n")


def stats_for(vid, since):
    """একটা ভিডিওর সংখ্যা (প্রকাশের দিন থেকে আজ পর্যন্ত)"""
    try:
        a = youtube.analytics(since, date.today().isoformat(),
                              metrics="views,averageViewPercentage,averageViewDuration,subscribersGained,likes",
                              filters=f"video=={vid}")
        row = (a.get("rows") or [[0, 0, 0, 0, 0]])[0]
        return {"views": int(row[0] or 0), "retention": round(float(row[1] or 0), 1),
                "avg_sec": int(row[2] or 0), "subs": int(row[3] or 0), "likes": int(row[4] or 0)}
    except youtube.YTError as e:
        print("  [অ্যানালিটিক্স]", vid, str(e)[:150])
        return None


def collect(days=14):
    vids = load(config.STATE / "videos.json", [])
    cut = (date.today() - timedelta(days=days)).isoformat()
    rows = []
    for v in vids:
        if not v.get("video_id") or (v.get("date") or "") < cut or v.get("privacy") == "private":
            continue
        st = stats_for(v["video_id"], v["date"])
        if st:
            rows.append({**{k: v.get(k) for k in ("date", "kind", "topic", "category", "title", "hook", "video_id",
                                                     "series")}, **st})
    return rows


def weekly():
    rows = collect(14)
    week = (date.today() - timedelta(days=7)).isoformat()
    ins = load(INS, {})
    ins.update({"updated": datetime.now(IST).isoformat(timespec="minutes"), "videos": rows,
                "shorts_week": [r for r in rows if r["kind"] == "short" and r["date"] >= week]})
    INS.write_text(json.dumps(ins, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"- {r['date']} {('Short' if r['kind'] == 'short' else 'বড়')}: {r['title'][:60]} — "
             f"ভিউ {r['views']}, দেখা {r['retention']}%, নতুন ফলোয়ার {r['subs']}" for r in rows]
    summary("### 📊 গত ১৪ দিনের ভিডিও\n" + ("\n".join(lines) or "এখনো কোনো প্রকাশিত ভিডিওর সংখ্যা নেই"))
    if len(rows) < 3:
        summary("শিক্ষা লেখার মতো যথেষ্ট ভিডিও এখনো নেই — পরের সপ্তাহে।")
        return
    prompt = f"""You are the growth analyst of "HELP Hindi", a Hindi survival-tips YouTube channel (3D animation).
Here are the numbers for its recent videos (views, averageViewPercentage = how much of the video people watched,
subs = followers gained, hook = first line):
{json.dumps(rows, ensure_ascii=False)}
Current rules the writer follows:
{writer.lessons('long')[:5000]}
Find 3-5 SPECIFIC, data-backed lessons for the next videos (which kind of topic/opening/title/length works better or
worse here). Only claims the numbers support; if the data is too small to be sure, say "প্রাথমিক ইঙ্গিত".
Never suggest anything unsafe, fear-mongering or dishonest titles.
Return JSON only: {{"lessons": ["one lesson per line, in simple Bengali"]}}"""
    try:
        out, _ = gemini.generate(prompt, json_mode=True, temperature=0.3)
        new = [str(x).strip() for x in gemini.parse_json(out).get("lessons", []) if str(x).strip()][:5]
    except Exception as e:
        summary(f"⚠️ শিক্ষা লেখা গেল না: {str(e)[:150]}")
        return
    text = LESSONS.read_text(encoding="utf-8")
    old = []
    if WEEKLY_HEAD in text:
        text, tail = text.split(WEEKLY_HEAD, 1)
        old = [ln for ln in tail.splitlines() if ln.startswith("- ")]
    stamp = date.today().isoformat()
    keep = (old + [f"- ({stamp}) {x}" for x in new])[-12:]
    LESSONS.write_text(text.rstrip() + "\n\n" + WEEKLY_HEAD + "\n" + "\n".join(keep) + "\n", encoding="utf-8")
    summary("### 🧠 এই সপ্তাহের শিক্ষা\n" + "\n".join(f"- {x}" for x in new))


def titles():
    vids = load(config.STATE / "videos.json", [])
    done = load(config.STATE / "title_changes.json", {})
    today = date.today()
    recent = [v for v in vids if v.get("video_id") and v.get("privacy") != "private"
              and 2 <= (today - date.fromisoformat(v["date"])).days <= 7]
    if len(recent) < 3:
        summary("শিরোনাম বদলের মতো যথেষ্ট ভিডিও নেই।")
    else:
        st = {v["video_id"]: stats_for(v["video_id"], v["date"]) for v in recent}
        for kind in ("short", "long"):
            same = [v for v in recent if v["kind"] == kind and st.get(v["video_id"])]
            if len(same) < 2:
                continue
            med = statistics.median(st[v["video_id"]]["views"] for v in same)
            for v in same:
                vid = v["video_id"]
                if vid in done or st[vid]["views"] >= med * 0.5:
                    continue
                prompt = f"""This Hindi YouTube {'Short' if kind == 'short' else 'video'} about "{v['topic']}" got few
clicks. Old title: "{v['title']}". Its first spoken line: "{v.get('hook', '')}".
Write ONE better Hindi title: main search words first, curious but 100% honest (only what the video says), <= 70
characters{', end with " #shorts"' if kind == 'short' else ''}, no clickbait lies, no ALL CAPS.
JSON only: {{"title": "..."}}"""
                try:
                    out, _ = gemini.generate(prompt, json_mode=True, temperature=0.7)
                    new = writer.plain(gemini.parse_json(out).get("title", ""))
                    if not new or new == v["title"]:
                        continue
                    youtube.update_title(vid, new)
                    done[vid] = {"old": v["title"], "new": new, "date": today.isoformat(),
                                 "views_before": st[vid]["views"]}
                    summary(f"✏️ শিরোনাম বদল: \"{v['title']}\" → \"{new}\" (ভিউ ছিল {st[vid]['views']})")
                except Exception as e:
                    summary(f"⚠️ শিরোনাম বদল হয়নি ({vid}): {str(e)[:150]}")
    # আগে বদলানো শিরোনামের ফল (৭ দিন পরে একবার মাপা)
    for vid, c in done.items():
        if "views_after" not in c and (today - date.fromisoformat(c["date"])).days >= 7:
            s = stats_for(vid, c["date"])
            if s:
                c["views_after"] = s["views"]
                summary(f"📏 শিরোনাম বদলের ফল: \"{c['new']}\" — বদলের পরের ৭ দিনে ভিউ {s['views']} (আগে মোট {c['views_before']})")
    (config.STATE / "title_changes.json").write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    {"weekly": weekly, "titles": titles}[sys.argv[1]]()
