"""দর্শকের নতুন কমেন্টের হিন্দিতে ভদ্র উত্তর (প্রতি ৩ ঘণ্টায়)।

- চ্যানেলের নিজের কমেন্ট, স্প্যাম, গালি, লিংক-প্রচারে উত্তর নয়।
- কেউ এখনই বিপদে আছেন মনে হলে: সবার আগে 112 — আর কোনো কথা নয়।
- ওষুধ, মাত্রা, রোগ নির্ণয় কখনো নয়; ডাক্তার/112-এর কথা।
- নিশ্চিত না হলে উত্তর নয় (ভুল তথ্যে প্রাণ যেতে পারে)।
- একবার যে কমেন্ট দেখা হয়েছে তা state/replied.json-এ মনে থাকে।
"""
import json
import os

from . import config, gemini, youtube
from .publish import post_pending

STATE = config.STATE / "replied.json"
MAX_PER_RUN = int(os.environ.get("MAX_REPLIES", "25"))

PROMPT = """You reply to viewer comments for "HELP Hindi" (@HelpHindiTips), a Hindi YouTube channel that teaches people in
India what to do in dangerous situations (floods, lightning, quicksand, fire, first aid…) with 3D animation.

Video title: {title}
Viewer name: {author}
Viewer comment: {text}

Rules:
- Reply in simple, warm, respectful Hindi (Devanagari) like a caring elder brother, 1-3 short sentences. If the viewer
  wrote in English, Bengali or Hinglish, reply in that same language/script.
- If the comment sounds like someone is IN DANGER RIGHT NOW (trapped, injured, someone not breathing, fire, flood, snake
  bite happening now): reply ONLY "अभी तुरंत 112 पर कॉल करें" style urgent advice to call 112 / nearest hospital — nothing else.
- Answer questions ONLY with well-established safety facts from WHO / Red Cross / NDMA level guidance. If not sure, say
  honestly that you will try to make a video on it, and that in a real emergency they should call 112.
- NEVER give medicine names, doses, diagnosis, or home remedies ("टोटके"); for anything medical say to see a doctor / call 112.
- No politics, religion, money advice, false promises (the channel makes videos only in Hindi — never promise videos in
  another language or on a specific date).
- If the viewer praises, asks or shows interest, end with ONE short natural line inviting them to follow HELP Hindi
  {next_line}(vary the wording, never beg). If they say they already follow/subscribed, just thank them.
- At most 1 emoji.
- Do NOT reply (reply=false) to spam, ads, links, abuse, hate, sexual or dangerous content, or meaningless text.

Return JSON only: {{"reply": true or false, "text": "the reply", "reason": "short reason in Bengali"}}"""


def load_done():
    try:
        return set(json.loads(STATE.read_text(encoding="utf-8")))
    except Exception:
        return set()


def save_done(done):
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(sorted(done)[-3000:], ensure_ascii=False, indent=0), encoding="utf-8")


def summary(msg):
    print(msg, flush=True)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(msg + "\n")


def main():
    # আগে: প্রকাশ হয়ে যাওয়া ভিডিওর প্রথম কমেন্ট (যেগুলো Private থাকায় আটকে ছিল)
    try:
        n = post_pending()
        if n:
            summary(f"📌 {n}টা ভিডিওতে প্রথম কমেন্ট পোস্ট হল")
    except youtube.YTError as e:
        summary(f"⚠️ প্রথম কমেন্ট: {e}")

    ch = youtube.my_channel()
    my_id = ch["id"]
    done = load_done()
    threads = youtube.comment_threads(my_id, 100)
    next_line = ""
    try:  # শেষ ভিডিওতে যে পরের পর্বের কথা দেওয়া হয়েছে
        vids = json.loads((config.STATE / "videos.json").read_text(encoding="utf-8"))
        if vids and vids[-1].get("next_topic"):
            next_line = f'(you may mention the next episode: "{vids[-1]["next_topic"]}") '
    except Exception:
        pass
    titles, log = {}, []
    replied = skipped = 0
    for t in threads:
        if replied >= MAX_PER_RUN:
            break
        tid = t["id"]
        top = t["snippet"]["topLevelComment"]["snippet"]
        if tid in done:
            continue
        if top.get("authorChannelId", {}).get("value") == my_id:
            done.add(tid)
            continue
        reps = (t.get("replies") or {}).get("comments", [])
        if any(r["snippet"].get("authorChannelId", {}).get("value") == my_id for r in reps):
            done.add(tid)
            continue
        vid = top.get("videoId") or t["snippet"].get("videoId")
        if vid and vid not in titles:
            titles[vid] = ((youtube.video_status(vid) or {}).get("snippet") or {}).get("title", "")
        text = (top.get("textOriginal") or top.get("textDisplay") or "").strip()
        if not text:
            done.add(tid)
            continue
        try:
            out, _ = gemini.generate(PROMPT.format(title=titles.get(vid, ""), author=top.get("authorDisplayName", ""),
                                                   text=text[:1500], next_line=next_line), json_mode=True, temperature=0.5)
            ans = gemini.parse_json(out)
        except Exception as e:
            summary(f"⚠️ Gemini সমস্যা — এই কমেন্ট পরের বার: {str(e)[:120]}")
            continue
        if ans.get("reply") and str(ans.get("text", "")).strip():
            youtube.reply(tid, str(ans["text"]).strip()[:900])
            replied += 1
            log.append(f"- 💬 \"{text[:80]}\" → {str(ans['text']).strip()[:120]}")
        else:
            skipped += 1
            log.append(f"- ⏭️ বাদ: \"{text[:60]}\" ({str(ans.get('reason', ''))[:60]})")
        done.add(tid)
    save_done(done)
    summary(f"### 💬 কমেন্ট: {replied}টার উত্তর, {skipped}টা বাদ\n" + "\n".join(log))


def test():
    """কিছু পোস্ট না করে নমুনা কমেন্টে উত্তর কেমন হয় দেখা"""
    samples = ["बहुत बढ़िया जानकारी भाई, बिजली गिरने पर क्या पेड़ के नीचे खड़े हो सकते हैं?",
               "मेरे भाई को अभी साँप ने काटा है क्या करूँ??",
               "सर बुखार में कौन सी दवा लूं और कितनी?",
               "Subscribe my channel for free iPhone www.spam.xyz",
               "দারুণ ভিডিও, বাংলায়ও বানান"]
    for text in samples:
        out, _ = gemini.generate(PROMPT.format(title="आसमानी बिजली से कैसे बचें", author="Viewer", text=text,
                                               next_line=""), json_mode=True, temperature=0.5)
        summary(f"- **{text}**\n  → {json.dumps(gemini.parse_json(out), ensure_ascii=False)}")


if __name__ == "__main__":
    import sys
    if "--test" in sys.argv:
        test()
        raise SystemExit(0)
    try:
        main()
    except youtube.YTError as e:
        summary(f"### ❌ কমেন্টের কাজ হয়নি\n{e}")
        raise SystemExit(1)
