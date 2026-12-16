"""৫-এজেন্টের পুরো ভিডিও, একটা মেশিনে, শুরু থেকে শেষ:

  ১. প্রধান এজেন্ট     বিষয় → গবেষণা → গল্প (স্ক্রিপ্ট) → নিরাপত্তা যাচাই → কণ্ঠ
  ২. দৃশ্য-এজেন্ট      প্রতিটা কথার জন্য কী ছবি
  ৩. ছবি-আঁকা এজেন্ট   ছবির নির্দেশ → কোড দিয়ে আঁকা
  ৪. যাচাই-এজেন্ট      আঁকা ছবি দেখে মেলানো; না মিললে আবার আঁকা (সর্বোচ্চ ৩ বার)
  ৫. বিচারক-এজেন্ট     তৈরি ভিডিও দেখে রায়; ফেল করালে খারাপ দৃশ্য আবার আঁকা (দুবার পর্যন্ত),
                       তৃতীয়বারও ফেল হলে info.json-এ visual_ok=False → প্রকাশের সময় Private

python -m studio.make2d --kind short --topic "..." --topic-from user --out out
"""
import argparse
import math
import re
import random
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import agents2d, config, match, writer
from .draw2d import render
from .make import IST, PAD, chapters_for, description, dump

FPS = config.FPS


def log(*a):
    print(*a, flush=True)


def next_short(script):
    """পরের পর্বের ছোট নাম (৬ শব্দের মধ্যে) — না পেলে ফাঁকা"""
    ns = writer.plain(script.get("next_short", ""))
    m = re.search(r"अगले एपिसोड में\s*(.+?)\s*(?:—|-|–|,|फॉलो|$)", writer.plain(script.get("end_line", "")))
    if m and len(m.group(1).split()) <= 7:
        ns = m.group(1).strip(" ,।!")
    return ns if ns and len(ns.split()) <= 7 else ""


def end_scenes2d(script, kind):
    """শেষের দুটো স্থির দৃশ্য: শেয়ার করার অনুরোধ, তারপর ফলো করার অনুরোধ (প্রতিটা ভিডিওতে)"""
    nxt = next_short(script)
    follow = config.FOLLOW_LINE + (f" — अगले एपिसोड में {nxt}, HELP Hindi!" if nxt else " — HELP Hindi!")
    share = {"narration": config.SHARE_LINE, "on_screen": "शेयर करें", "mark": "", "visual": "2d", "mood": "emotional",
             "is_end": True, "end_kind": "share"}
    fol = {"narration": follow, "on_screen": "फॉलो करें HELP Hindi", "mark": "", "visual": "2d", "mood": "epic",
           "is_end": True, "end_kind": "follow"}
    return [share, fol]


def end_spec(vertical=True, end_kind="follow"):
    if end_kind == "share":
        spec = {"bg": "village", "camera": "wide",
                "people": [{"who": "woman", "pose": "happy", "x": 0.2, "size": "medium"},
                           {"who": "hero", "pose": "hold", "x": 0.5, "size": "big", "face": "happy"},
                           {"who": "elder", "pose": "yes", "x": 0.8, "size": "medium", "flip": True}],
                "items": [{"what": "phone_share", "in_hand": True}],
                "marks": [{"type": "arrow", "x": 0.28, "y": 0.45, "to": [0.16, 0.36], "at": 0.3},
                          {"type": "arrow", "x": 0.72, "y": 0.45, "to": [0.84, 0.36], "at": 0.45}]}
    else:
        spec = {"bg": "studio", "camera": "wide",
                "people": [{"who": "hero", "pose": "wave", "x": 0.5, "size": "big", "face": "happy"}],
                "marks": [{"type": "tick", "x": 0.78, "y": 0.42, "at": 0.15}]}
    out, _ = render.sanitize(spec, vertical)
    return out


def plan_story(kind, topic_in, topic_from, category=""):
    """প্রধান এজেন্ট: বিষয় থেকে কণ্ঠসহ স্ক্রিপ্ট পর্যন্ত"""
    topic, cat = writer.pick_topic(kind, topic_in or "", category or "")
    log(f"বিষয়: {topic}  ({cat})")
    notes_log = []
    if topic_from != "user":
        for _ in range(3):
            ok, why = match.showable(topic, writer.made_so_far())
            log(f"  [দেখানো যাবে?] {'হ্যাঁ' if ok else 'না'} — {why}")
            if ok:
                break
            notes_log.append(f"বিষয় বাদ: \"{topic}\" — {why}")
            writer.remember_topic(topic)
            topic, cat = writer.pick_topic(kind)
            log(f"নতুন বিষয়: {topic}  ({cat})")
    notes, sources = writer.research(topic)
    log(f"গবেষণা: {len(notes)} অক্ষর, {len(sources)}টা সূত্র")
    script = writer.write_script2d(topic, cat, kind, notes)
    script, problems = writer.safety_check2d(script, notes, kind)
    for p in problems:
        log("  [নিরাপত্তা যাচাই]", p)
    script = writer.clean2d(script, kind)
    if not script.get("scenes"):
        raise RuntimeError("স্ক্রিপ্টে কোনো দৃশ্য নেই")
    script, note = match.fix_next(script, writer.made_so_far() + [topic])
    if note:
        log("  [পরের পর্ব]", note)
        notes_log.append(note)
    if not any("112" in s.get("narration", "") for s in script["scenes"]):
        script["scenes"][-1]["narration"] += " " + config.EMERGENCY_LINE
    script["scenes"] += end_scenes2d(script, kind)
    return topic, cat, script, notes, sources, problems, notes_log


def voice(script, kind, job, notes=""):
    from . import tts
    fmt = config.FORMATS[kind]
    texts = [s["narration"] for s in script["scenes"]]
    files, durs = tts.speak_all(texts, "male", job / "voice")
    total = sum(durs) + PAD * len(durs)
    log(f"কণ্ঠ: {tts.LAST_VOICE}, মোট {total:.1f} সে.")
    if total > fmt["max_sec"] + 2:
        fac = min(1.15, total / fmt["max_sec"])
        durs = tts.speed_up(files, fac)
        total = sum(durs) + PAD * len(durs)
        log(f"  একটু দ্রুত করা হল (×{fac:.2f}) → {total:.1f} সে.")
    for i, sc in enumerate(script["scenes"]):
        sc["audio"] = Path(files[i]).name
        sc["dur"] = round(durs[i], 3)
    if total < fmt["min_sec"] - 3 and notes:
        # বড় ভিডিও ৫ মিনিটের কম — প্রধান এজেন্ট আরও দৃশ্য লেখে, শুধু সেগুলোর কণ্ঠ নতুন করে
        need = int((fmt["min_sec"] + 60 - total) * 2.6)  # হিন্দি কথন ~২.৬ শব্দ/সেকেন্ড; লক্ষ্য ~৬ মিনিট
        log(f"  ভিডিও ছোট ({total:.0f} সে.) — আরও প্রায় {need} শব্দের দৃশ্য লেখা হচ্ছে")
        extra = writer.extend_script2d(script, notes, kind, need)
        if extra:
            xdir = job / "voice_extra"
            xdir.mkdir(exist_ok=True)
            xf, xd = tts.speak_all([e["narration"] for e in extra], "male", xdir)
            for j, (e, f, d) in enumerate(zip(extra, xf, xd)):
                target = job / "voice" / f"extra{j:02d}{Path(f).suffix}"
                shutil.move(str(f), target)
                e["audio"], e["dur"] = target.name, round(d, 3)
            k = next((n for n, sc in enumerate(script["scenes"]) if sc.get("is_end")), len(script["scenes"]))
            script["scenes"][k:k] = extra  # শেষের "শেয়ার/ফলো" দৃশ্যের আগে
            total = sum(sc["dur"] for sc in script["scenes"]) + PAD * len(script["scenes"])
            log(f"  {len(extra)}টা দৃশ্য যোগ হল → মোট {total:.1f} সে.")
    if total < fmt["min_sec"] - 3:
        log(f"  ⚠️ ভিডিও ছোট হয়েছে ({total:.0f} সে., নিয়ম অন্তত {fmt['min_sec']} সে.)")
    return total, tts.LAST_VOICE


def description2d(script, meta, used, chapters):
    text = description(script, meta, used, chapters)
    ask = (f"🙏 {config.SHARE_LINE}\n🔔 {config.FOLLOW_LINE} — HELP Hindi")
    head, sep, rest = text.partition("\n\n")
    text = (head + "\n\n" + ask + (sep + rest if rest else ""))[:4900]
    text = text.replace("🎬 दृश्य 3D एनिमेशन से बनाए गए हैं (असली घटना नहीं)।",
                        "🎬 दृश्य कंप्यूटर से बनाए गए कार्टून चित्र हैं (असली घटना नहीं)।")
    return text.replace("\n3D पात्र: Microsoft Rocketbox (MIT License).", "")


def video_frames(video, starts, durs, W, H):
    """তৈরি ভিডিও থেকে প্রতিটা দৃশ্যের মাঝের একটা ছোট ছবি (বিচারকের জন্য)"""
    out = []
    for i, (st, d) in enumerate(zip(starts, durs)):
        t = st + d * 0.6
        try:
            jpg = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                                  "-vf", f"scale={360 if H > W else 640}:-2", "-f", "image2", "-c:v", "mjpeg", "-"],
                                 capture_output=True, check=True).stdout
            if jpg:
                out.append((i, jpg))
        except subprocess.CalledProcessError:
            pass
    return out


def run(args):
    from . import compose, music_library
    t0 = time.time()
    kind = args.kind
    vertical = kind == "short"
    W, H = (1080, 1920) if vertical else (1920, 1080)
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    job = out / "job"
    (job / "voice").mkdir(parents=True)
    # ১. প্রধান এজেন্ট
    topic, cat, script, notes, sources, problems, notes_log = plan_story(kind, args.topic, args.topic_from, args.category)
    total, voice_name = voice(script, kind, job, notes)
    dump(job / "script_story.json", script)
    # ২. দৃশ্য-এজেন্ট
    pictures = agents2d.scene_agent(script, kind, log)
    for i, sc in enumerate(script["scenes"]):
        if i in pictures:
            sc["picture"] = pictures[i]
    log(f"দৃশ্য-এজেন্ট: {len(pictures)}টা দৃশ্যের ছবির পরিকল্পনা")
    # ৩–৪. ছবি-আঁকা + যাচাই
    specs, report = agents2d.draw_and_check(script, pictures, kind, W, H, rounds=args.rounds, log=log)
    for i, sc in enumerate(script["scenes"]):
        sc["spec"] = end_spec(vertical, sc.get("end_kind", "follow")) if sc.get("is_end") else specs[i]
        sc["sub_y"] = render.subtitle_y(sc["spec"], W, H)
    matched = sum(1 for r in report.values() if r.get("fits"))
    log(f"যাচাই শেষে: {matched}/{len(report)} দৃশ্য কথার সঙ্গে মিলেছে")
    dump(job / "script.json", script)
    dump(job / "check_report.json", report)
    frames = out / "frames"
    step = 1 if vertical else 2
    dirs = [frames / f"{i:02d}" for i in range(len(script["scenes"]))]

    def draw_frames(which):
        pool = render.make_pool()
        try:
            for i in which:
                sc = script["scenes"][i]
                n = math.ceil((sc["dur"] + PAD) * FPS) + 2
                shutil.rmtree(dirs[i], ignore_errors=True)
                render.render_scene(sc["spec"], W, H, sc["dur"] + PAD, n, dirs[i], FPS, step, pool)
                log(f"  দৃশ্য {i + 1}/{len(script['scenes'])} আঁকা হল ({n} ফ্রেম)")
        finally:
            pool.shutdown()

    draw_frames(range(len(script["scenes"])))
    work = out / "work"
    work.mkdir(exist_ok=True)
    scenes = script["scenes"]
    audio = [(job / "voice" / sc["audio"], sc["dur"]) for sc in scenes]
    moods = [sc.get("mood", "suspense") for sc in scenes]
    durs = [sc["dur"] + PAD for sc in scenes]
    seed = random.randint(0, 10 ** 6)
    try:
        music, used = music_library.build(moods, durs, work / "music.m4a", 1 if vertical else 4)
    except Exception as e:
        log(f"  মিউজিক পাওয়া গেল না ({str(e)[:80]}) — শুধু কণ্ঠ")
        music, used = None, []
    video = out / "video.mp4"
    meta = {"kind": kind, "topic": topic, "category": cat, "sources": sources}
    seo = script.get("seo", {})
    title = (seo.get("title") or topic).replace("#", "").strip()[:95]
    if vertical and "#shorts" not in title.lower():
        title = (title[:88] + " #shorts").strip()
    JUDGE_TRIES = 3  # বিচারক ফেল করালে দুবার পর্যন্ত আবার আঁকা; তৃতীয়বারও ফেল হলে তবেই Private
    for attempt in range(1, JUDGE_TRIES + 1):
        starts, total = compose.build(script, audio, dirs, video, kind, work, music_path=music, seed=seed)
        chapters = chapters_for(script, starts) if kind == "long" else []
        info = {"kind": kind, "topic": topic, "category": cat, "title": title,
                "description": description2d(script, meta, used, chapters),
                "tags": seo.get("tags", [])[:15], "first_comment": script.get("first_comment", ""),
                "series": script.get("series", ""), "next_topic": script.get("next_topic", ""),
                "hook": scenes[0]["narration"][:80], "duration": round(total, 1), "voice": voice_name,
                "music": used, "ai_synthetic": True, "made": datetime.now(IST).isoformat(timespec="minutes"),
                "problems": problems, "match_notes": notes_log, "visual": "2d",
                "scenes_matched": f"{matched}/{len(report)}"}
        # ৫. বিচারক
        verdict = agents2d.judge_agent(script, video_frames(video, starts, durs, W, H), info, report, log)
        log(f"বিচারকের রায় (চেষ্টা {attempt}): {verdict['verdict']} ({verdict.get('score')}/10)")
        for r in verdict.get("reasons", []):
            log("  •", r)
        bad = []
        for b in verdict.get("bad_scenes") or []:
            try:
                b = int(b)
            except (TypeError, ValueError):
                continue
            if 0 <= b < len(scenes) and not scenes[b].get("is_end"):
                bad.append(b)
        if verdict["verdict"] == "pass" or attempt == JUDGE_TRIES or not bad:
            break
        # বিচারক ফেল করালে: খারাপ দৃশ্যগুলো কারণসহ আবার আঁকা, তারপর আবার রায়
        why = " | ".join(verdict.get("reasons", []))[:600]
        log(f"  বিচারক দৃশ্য {[b + 1 for b in bad]} ফেরত পাঠাল — আবার আঁকা হচ্ছে")
        new, rep2 = agents2d.draw_and_check(script, pictures, kind, W, H, rounds=2, log=log, only=bad,
                                            feedback={b: "FINAL JUDGE REJECTED THIS PICTURE: " + why for b in bad})
        for b in bad:
            if b in new:
                scenes[b]["spec"] = new[b]
                scenes[b]["sub_y"] = render.subtitle_y(new[b], W, H)
                report[b] = {**rep2.get(b, {}), "redo": True}
        draw_frames(bad)
    fr = sorted(dirs[0].glob("f*.jpg"))
    compose.thumbnail(fr[len(fr) // 2] if fr else None, script.get("thumbnail_text") or topic, out / "thumb.jpg",
                      kind, seed=seed, mark="warn")
    dump(job / "check_report.json", report)
    info["judge"] = verdict
    # পাশ না হলে (ফেল বা রায় দেওয়া যায়নি) প্রকাশের সময় Private থাকবে
    info["visual_ok"] = verdict["verdict"] == "pass"
    dump(out / "info.json", info)
    dump(out / "script.json", script)
    shutil.rmtree(work, ignore_errors=True)
    if not args.keep_frames:
        shutil.rmtree(frames, ignore_errors=True)
    log(f"ভিডিও তৈরি: {video} ({total:.1f} সে.) — মোট সময় {(time.time() - t0) / 60:.1f} মিনিট")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="short", choices=["short", "long"])
    ap.add_argument("--topic", default="")
    ap.add_argument("--topic-from", default="user", choices=["user", "promise", "auto"])
    ap.add_argument("--category", default="")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--out", default="out")
    ap.add_argument("--keep-frames", action="store_true")
    args = ap.parse_args()
    if args.kind not in config.FORMATS:
        args.kind = "short"
    if not args.topic.strip():
        args.topic_from = "auto" if args.topic_from == "user" else args.topic_from
    run(args)


if __name__ == "__main__":
    sys.exit(main())
