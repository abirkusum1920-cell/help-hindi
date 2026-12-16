"""তৈরি ভিডিও YouTube-এ তোলা, তারপর থাম্বনেইল, প্লেলিস্ট, প্রথম কমেন্ট, আর চ্যানেলের খাতায় লেখা।

ব্যবহার: python -m studio.publish out
  YT_PRIVACY   = private / unlisted / public (ডিফল্ট private)
  YT_PUBLISH_AT = '2026-12-10T19:00:00+05:30' দিলে ভিডিও Private থাকবে আর ঠিক ওই সময়ে নিজে Public হবে
ফলাফল: out/youtube.json, state/videos.json, state/used_topics.json
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, writer, youtube

IST = ZoneInfo("Asia/Kolkata")
BASE_TAGS = ["HELP Hindi", "survival tips hindi", "safety tips hindi", "क्या करें", "जान कैसे बचाएं"]


def summary(text):
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text, flush=True)


def record(info, result):
    """চ্যানেলের খাতা — পরের বিষয় বাছাই, শুরুর ধাঁচ বদল আর সাপ্তাহিক শিক্ষার জন্য"""
    p = config.STATE / "videos.json"
    try:
        vids = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        vids = []
    vids.append({"date": datetime.now(IST).strftime("%Y-%m-%d"), "kind": info.get("kind"), "topic": info.get("topic"),
                 "category": info.get("category"), "series": info.get("series"), "title": info.get("title"),
                 "hook": info.get("hook"), "duration": info.get("duration"), "video_id": result.get("video_id"),
                 "privacy": result.get("asked_privacy"), "publish_at": result.get("publish_at"),
                 "next_topic": info.get("next_topic")})
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(vids[-500:], ensure_ascii=False, indent=1), encoding="utf-8")
    writer.remember_topic(info.get("topic", ""))


PENDING = config.STATE / "pending_comments.json"


def queue_comment(video_id, text):
    try:
        q = json.loads(PENDING.read_text(encoding="utf-8"))
    except Exception:
        q = []
    q = [x for x in q if x.get("video_id") != video_id] + [{"video_id": video_id, "text": text}]
    PENDING.parent.mkdir(exist_ok=True)
    PENDING.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")


def post_pending():
    """অপেক্ষায় থাকা প্রথম কমেন্ট — ভিডিও Public হয়ে গেলে পোস্ট করা। ফেরত: কতগুলো পোস্ট হল"""
    try:
        q = json.loads(PENDING.read_text(encoding="utf-8"))
    except Exception:
        return 0
    left, done = [], 0
    for x in q:
        st = ((youtube.video_status(x["video_id"]) or {}).get("status") or {})
        if not st:  # ভিডিও মুছে ফেলা হয়েছে
            continue
        if st.get("privacyStatus") != "public":
            left.append(x)
            continue
        try:
            youtube.post_comment(x["video_id"], x["text"])
            done += 1
        except youtube.YTError as e:
            print("  [প্রথম কমেন্ট] হয়নি:", str(e)[:200])
            left.append(x)
    PENDING.write_text(json.dumps(left, ensure_ascii=False, indent=1), encoding="utf-8")
    return done


def main(folder):
    d = Path(folder)
    info = json.loads((d / "info.json").read_text(encoding="utf-8"))
    privacy = (os.environ.get("YT_PRIVACY") or "private").strip().lower()
    if privacy not in ("public", "unlisted", "private"):
        privacy = "private"
    publish_at = (os.environ.get("YT_PUBLISH_AT") or "").strip() or None
    if publish_at:
        try:  # তৈরি হতে দেরি হয়ে প্রকাশের সময় পেরিয়ে গেলে — এখনই Public
            if datetime.fromisoformat(publish_at) <= datetime.now(IST) + timedelta(minutes=10):
                publish_at, privacy = None, "public"
        except ValueError:
            publish_at = None
    held = False
    if info.get("visual_ok") is False:
        # শেষ যাচাইয়ে অনেক দৃশ্যে কথা আর ছবি মেলেনি — প্রকাশ নয়, Private রেখে মালিককে জানানো
        privacy, publish_at, held = "private", None, True
        j = info.get("judge") or {}
        head = (f"### ⚠️ বিচারক-এজেন্টের রায়: {j.get('verdict')} ({j.get('score')}/10) — ভিডিও Private রাখা হল, প্রকাশ হবে না\n"
                if j else "### ⚠️ কথা আর ছবি অনেক দৃশ্যে মেলেনি — ভিডিও Private রাখা হল, প্রকাশ হবে না\n")
        summary(head + "\n".join(f"- {x}" for x in (j.get("reasons") or []) + info.get("match_notes", [])))
    title, desc = info["title"], info.get("description") or ""
    tags = list(info.get("tags") or [])
    if info.get("kind") == "short":
        if "#shorts" not in (title + desc).lower():
            desc = desc.rstrip() + "\n#Shorts"
        tags = ["Shorts"] + tags
    tags = BASE_TAGS + tags

    # আগের (ভুল থাকা) সংস্করণ বদলানো: তার প্রকাশ বাতিল করে Private, খাতা থেকে বাদ
    old = (os.environ.get("YT_REPLACE") or "").strip()
    if old:
        youtube.make_private(old)
        p = config.STATE / "videos.json"
        try:
            vids = [x for x in json.loads(p.read_text(encoding="utf-8")) if x.get("video_id") != old]
            p.write_text(json.dumps(vids, ensure_ascii=False, indent=1), encoding="utf-8")
            q = [x for x in json.loads(PENDING.read_text(encoding="utf-8")) if x.get("video_id") != old]
            PENDING.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass
        summary(f"↩️ পুরনো সংস্করণ {old}: প্রকাশ বাতিল, Private রাখা হল")

    # ১) ভিডিও (AI দিয়ে তৈরি দৃশ্য — YouTube-কে জানানো হয়)
    v = youtube.upload(d / "video.mp4", title, desc, tags, privacy=privacy, ai_synthetic=True,
                       publish_at=publish_at, category_id="27")
    result = {"video_id": v["id"], "url": v["url"], "asked_privacy": privacy, "publish_at": publish_at, "held": held}
    (d / "youtube.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    # ২) থাম্বনেইল (Short-এ YouTube নিজে ফ্রেম বেছে নেয়, তবু চেষ্টা)
    try:
        youtube.set_thumbnail(v["id"], d / "thumb.jpg")
        result["thumbnail"] = "ok"
    except youtube.YTError as e:
        result["thumbnail"] = f"হয়নি: {e}"[:300]

    # ৩) সিরিজের প্লেলিস্ট
    pl_url = ""
    if info.get("series"):
        try:
            pid = youtube.series_playlist(info["series"])
            youtube.add_to_playlist(pid, v["id"])
            pl_url = f"https://www.youtube.com/playlist?list={pid}"
            result["playlist"] = pl_url
        except youtube.YTError as e:
            result["playlist"] = f"হয়নি: {e}"[:200]

    # ৪) প্রথম কমেন্ট: দর্শকের জন্য প্রশ্ন + পরের পর্ব + প্লেলিস্ট
    first = (info.get("first_comment") or "").strip()
    if pl_url:
        first += f"\n\n📚 \"{info['series']}\" के सभी वीडियो: {pl_url}"
    first += "\n\n🔔 मुसीबत में जान बचाने वाली ऐसी ही बातों के लिए HELP Hindi को फ़ॉलो करें!"
    if privacy == "public" and not publish_at:
        try:
            youtube.post_comment(v["id"], first.strip())
            result["first_comment"] = "ok"
        except youtube.YTError as e:
            result["first_comment"] = f"হয়নি: {e}"[:300]
            queue_comment(v["id"], first.strip())
    else:
        # Private ভিডিওতে কমেন্ট করা যায় না — Public হলে কমেন্টের কাজ নিজে থেকে পোস্ট করবে
        queue_comment(v["id"], first.strip())
        result["first_comment"] = "অপেক্ষায় (ভিডিও Public হলে পোস্ট হবে)"

    time.sleep(20)
    st = (youtube.video_status(v["id"]) or {}).get("status", {})
    result.update({"actual_privacy": st.get("privacyStatus"), "upload_status": st.get("uploadStatus"),
                   "reject_reason": st.get("rejectionReason") or st.get("failureReason")})
    (d / "youtube.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    record(info, result)

    kind_bn = "Short" if info.get("kind") == "short" else "বড় ভিডিও"
    lines = [f"### 📺 YouTube-এ উঠেছে ({kind_bn}): {title}", f"লিংক: {v['url']}",
             f"অবস্থা: চাওয়া হয়েছিল **{privacy}**{' (প্রকাশ: ' + publish_at + ')' if publish_at else ''}, "
             f"এখন আছে **{result['actual_privacy']}** · আপলোড: {result['upload_status']}"]
    if privacy != "private" and not publish_at and result["actual_privacy"] == "private":
        lines.append("⚠️ YouTube ভিডিওটা Private-এ আটকে রেখেছে (অ্যাপ যাচাই বাকি থাকতে পারে)।")
    lines.append(f"থাম্বনেইল: {result['thumbnail']} · প্রথম কমেন্ট: {result.get('first_comment')} · "
                 f"প্লেলিস্ট: {result.get('playlist', '—')}")
    summary("\n\n".join(lines))
    return result


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "out")
    except youtube.YTError as e:
        summary(f"### ❌ YouTube-এ তোলা যায়নি\n{e}")
        sys.exit(1)
