"""পুরো ভিডিও তৈরির ধাপ (GitHub Actions-এ তিন ভাগে চলে):

  plan      বিষয় → গবেষণা → স্ক্রিপ্ট → নিরাপত্তা যাচাই → কণ্ঠ → প্রতিটা 3D দৃশ্যের নির্দেশ + রেন্ডারের ভাগ
  (render)  প্রতিটা ভাগ আলাদা মেশিনে Blender দিয়ে (workflow নিজে চালায়)
  assemble  3D ফ্রেম + কার্ড + লেখা + কণ্ঠ + মিউজিক জুড়ে ভিডিও, থাম্বনেইল, info.json

python -m studio.make plan --kind short --job job [--topic "..."]
python -m studio.make assemble --job job --frames frames --out out
"""
import argparse
import json
import math
import random
import shutil
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, match, writer

IST = ZoneInfo("Asia/Kolkata")
PAD = 0.18           # দৃশ্যের শেষে বিরতি (compose.py-র সঙ্গে মিল রাখতে হবে)
CHUNK = {"short": 72, "long": 110}  # একটা রেন্ডার-মেশিন সর্বোচ্চ কত ফ্রেম করবে
HERO = "Male_Adult_10"
RENDER_RES = {"short": [720, 1280], "long": [1280, 720]}


def log(*a):
    print(*a, flush=True)


def dump(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ plan
def end_scene(script, kind):
    line = (script.get("end_line") or "").strip()
    if not line:
        line = "ऐसी ही जान बचाने वाली बातों के लिए फॉलो करें HELP Hindi!"
    return {"narration": line, "on_screen": "फॉलो करें HELP Hindi", "mark": "", "visual": "3d", "mood": "epic",
            "shot": {"set": "studio", "anim": "wave" if kind == "short" else "explain", "sink": [0, 0], "lean": [0, 0],
                     "camera": {"shot": "medium", "move": "push_in", "side": 10}, "props": [], "effects": [],
                     "extra": [], "labels": []}, "is_end": True}


def shot_spec(sc, i, kind, frames):
    s = sc["shot"]
    return {
        "res": RENDER_RES[kind], "fps": config.FPS, "frames": frames, "seed": 1000 + i * 17,
        "set": s["set"], "samples": 6,
        "hero": {"char": HERO, "anim": s["anim"], "sink": s["sink"], "lean": s["lean"], "pos": [0, 0], "turn": 0},
        "extra": [{"char": e["char"], "anim": e.get("anim", "idle") if e.get("anim") in writer.ANIMS else "idle",
                   "pos": e.get("pos", [1.2, 1.0]) if isinstance(e.get("pos"), list) else [1.2, 1.0],
                   "turn": e.get("turn", -30)} for e in s.get("extra", [])],
        "props": s.get("props", []), "effects": s.get("effects", []), "camera": s["camera"],
        "labels": [{"bone": lb["bone"]} for lb in s.get("labels", [])],
        "water_level": 0.0 if s["set"] in ("flood", "river", "beach") else None,
    }


def plan(args):
    from . import tts
    job = Path(args.job)
    if job.exists():
        shutil.rmtree(job)
    (job / "voice").mkdir(parents=True)
    (job / "shots").mkdir()
    kind = args.kind
    fmt = config.FORMATS[kind]

    topic, cat = writer.pick_topic(kind, args.topic or "", args.category or "")
    log(f"বিষয়: {topic}  ({cat})")
    match_notes = []
    if args.topic_from != "user":
        # আগের পর্বে কথা দেওয়া বা এজেন্টের বাছা বিষয় — 3D-তে দেখানো না গেলে অন্য বিষয়
        for attempt in range(3):
            ok, why = match.showable(topic, writer.made_so_far())
            log(f"  [দেখানো যাবে?] {'হ্যাঁ' if ok else 'না'} — {why}")
            if ok:
                break
            match_notes.append(f"বিষয় বাদ: \"{topic}\" — {why}")
            writer.remember_topic(topic)  # আবার যাতে না আসে
            topic, cat = writer.pick_topic(kind)
            log(f"নতুন বিষয়: {topic}  ({cat})")
    notes, sources = writer.research(topic)
    log(f"গবেষণা: {len(notes)} অক্ষর, {len(sources)}টা সূত্র")
    script = writer.write_script(topic, cat, kind, notes)
    script, problems = writer.safety_check(script, notes, kind)
    for p in problems:
        log("  [যাচাই]", p)
    script = writer.clean(script, kind)
    script, note = match.fix_next(script, writer.made_so_far() + [topic])
    if note:
        log("  [পরের পর্ব]", note)
        match_notes.append(note)
    script, changes = match.plan_check(script, writer.vocab())
    script = writer.clean(script, kind)
    match_notes += changes
    for c in changes:
        log("  [কথা-ছবি মিল]", c)
    if not any("112" in s.get("narration", "") for s in script["scenes"]):
        # ১১২ নম্বর না থাকলে শেষ তথ্য-দৃশ্যের সঙ্গে জোড়া
        script["scenes"][-1]["narration"] += " " + config.EMERGENCY_LINE
    script["scenes"].append(end_scene(script, kind))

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
    meta = {"kind": kind, "topic": topic, "category": cat, "sources": sources, "problems": problems,
            "match_notes": match_notes,
            "voice": tts.LAST_VOICE, "total_sec": round(total, 1), "made": datetime.now(IST).isoformat(timespec="minutes"),
            "seed": random.randint(0, 10 ** 6)}
    dump(job / "meta.json", meta)
    build_shots(job, script, kind)
    log(json.dumps(script, ensure_ascii=False)[:3000])


def build_shots(job, script, kind):
    """প্রতিটা 3D দৃশ্যের নির্দেশ আর রেন্ডারের ভাগ (matrix)"""
    shutil.rmtree(job / "shots", ignore_errors=True)
    (job / "shots").mkdir()
    matrix = []
    for i, sc in enumerate(script["scenes"]):
        durs_i = sc["dur"]
        if sc["visual"] != "3d":
            continue
        frames = math.ceil((durs_i + PAD) * config.FPS) + 2
        dump(job / "shots" / f"{i:02d}.json", shot_spec(sc, i, kind, frames))
        n = math.ceil(frames / CHUNK[kind])          # সমান ভাগ — শেষে ১-২ ফ্রেমের ছোট ভাগ যাতে না হয়
        size = math.ceil(frames / n)
        for f0 in range(1, frames + 1, size):
            matrix.append({"scene": f"{i:02d}", "f0": f0, "f1": min(frames, f0 + size - 1)})

    dump(job / "script.json", script)
    dump(job / "matrix.json", matrix)
    log(f"দৃশ্য {len(script['scenes'])}টা, 3D রেন্ডার-ভাগ {len(matrix)}টা")


def reshot(args):
    """আগের স্ক্রিপ্ট আর কণ্ঠ রেখে শুধু 3D নির্দেশ নতুন করে (রেন্ডারার/নিয়ম বদলালে)"""
    job = Path(args.job)
    script = json.loads((job / "script.json").read_text(encoding="utf-8"))
    kind = json.loads((job / "meta.json").read_text(encoding="utf-8"))["kind"]
    keep = [{k: sc.get(k) for k in ("audio", "dur", "is_end")} for sc in script["scenes"]]
    script = writer.clean(script, kind)
    for sc, k in zip(script["scenes"], keep):
        sc.update({a: b for a, b in k.items() if b is not None})
    build_shots(job, script, kind)


# ------------------------------------------------------------------ assemble
def chapters_for(script, starts):
    """YouTube-এর নিয়ম: প্রথমটা 00:00, অন্তত ৩টা, প্রতিটা অন্তত ১০ সেকেন্ড"""
    marks = []
    for sc, st in zip(script["scenes"], starts):
        name = (sc.get("chapter") or "").strip()
        if name and not sc.get("is_end"):
            if marks and st - marks[-1][0] < 12:
                continue
            marks.append([st, name])
    if not marks:
        return []
    marks[0][0] = 0
    out = [f"{int(t // 60)}:{int(t % 60):02d} {n}" for t, n in marks]
    return out if len(out) >= 3 else []


def description(script, meta, music_names, chapters):
    from . import music_library
    seo = script.get("seo", {})
    lines = [seo.get("description", "").strip(), ""]
    if chapters:
        lines += ["⏱️ अध्याय:"] + chapters + [""]
    lines += ["⚠️ " + config.EMERGENCY_LINE,
              "यह वीडियो सामान्य जानकारी के लिए है। असली आपात स्थिति में तुरंत 112 / नज़दीकी अस्पताल से मदद लें।", ""]
    src = [x for x in meta.get("sources", []) if writer.good_source(x[0])][:6]
    if src:
        lines += ["📚 स्रोत:"] + [f"• {t} — {u}" for t, u in src] + [""]
    lines += ["🎬 दृश्य 3D एनिमेशन से बनाए गए हैं (असली घटना नहीं)।",
              "3D पात्र: Microsoft Rocketbox (MIT License)."]
    cr = music_library.credit_line(music_names)
    if cr:
        lines.append(cr)
    tags = " ".join(seo.get("hashtags", [])[:4])
    if tags:
        lines += ["", tags]
    return "\n".join(lines).strip()[:4900]


def assemble(args):
    from . import compose, music_library
    job, frames, out = Path(args.job), Path(args.frames), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    work.mkdir(exist_ok=True)
    script = json.loads((job / "script.json").read_text(encoding="utf-8"))
    meta = json.loads((job / "meta.json").read_text(encoding="utf-8"))
    kind = meta["kind"]
    script = writer.clean(script, kind)  # কার্ডের ফাঁকা অংশ ইত্যাদি ঠিক করা
    scenes = script["scenes"]
    audio = [(job / "voice" / sc["audio"], sc["dur"]) for sc in scenes]
    dirs = []
    for i, sc in enumerate(scenes):
        d = frames / f"{i:02d}"
        if sc["visual"] == "3d" and not any(d.glob("f*.jpg")):
            log(f"  দৃশ্য {i}: 3D ফ্রেম নেই — কার্ড দিয়ে চালানো হল")
            sc["visual"] = "card"
            sc.setdefault("card", {"style": "big_number", "number": "!", "line": sc.get("on_screen", "")})
        dirs.append(d if sc["visual"] == "3d" else None)
    moods = [sc.get("mood", "suspense") for sc in scenes]
    durs = [sc["dur"] + PAD for sc in scenes]
    music, used = music_library.build(moods, durs, work / "music.m4a", 1 if kind == "short" else 4)
    video = out / "video.mp4"
    starts, total = compose.build(script, audio, dirs, video, kind, work, music_path=music, seed=meta["seed"])
    # শেষ যাচাই: তৈরি ছবি দেখে কথার সঙ্গে মিল — না মিললে সেই দৃশ্য কার্ড করে আবার জোড়া
    n3d = sum(1 for s, d in zip(script["scenes"], dirs) if d and not s.get("is_end"))
    bad, ran, why = match.frame_check(script, dirs)
    for w in why:
        log("  [ছবি যাচাই]", w)
    visual_ok = None if not ran else (len(bad) <= max(1, n3d // 2))
    if bad:
        for i, card in bad.items():
            script["scenes"][i].update({"visual": "card", "card": card, "locked_card": True})
            dirs[i] = None
        script = writer.clean(script, kind)
        log(f"  {len(bad)}টা দৃশ্য কার্ডে বদলে আবার জোড়া হচ্ছে")
        starts, total = compose.build(script, audio, dirs, video, kind, work, music_path=music, seed=meta["seed"])
    # থাম্বনেইল: প্রথম 3D দৃশ্যের মাঝের ফ্রেম
    first3d = next((d for d in dirs if d), None)
    fr = sorted(first3d.glob("f*.jpg")) if first3d else []
    thumb = out / "thumb.jpg"
    first_mark = next((s.get("mark") for s in scenes if s.get("mark")), "warn")
    compose.thumbnail(fr[len(fr) // 2] if fr else None, script.get("thumbnail_text") or meta["topic"], thumb,
                      kind, seed=meta["seed"], mark=first_mark if first_mark in ("tip", "myth", "warn") else "warn")
    chapters = chapters_for(script, starts) if kind == "long" else []
    seo = script.get("seo", {})
    title = (seo.get("title") or meta["topic"]).replace("#", "").strip()[:95]
    if kind == "short" and "#shorts" not in title.lower():
        title = (title[:88] + " #shorts").strip()
    info = {"kind": kind, "topic": meta["topic"], "category": meta["category"], "title": title,
            "description": description(script, meta, used, chapters),
            "tags": seo.get("tags", [])[:15], "first_comment": script.get("first_comment", ""),
            "series": script.get("series", ""), "next_topic": script.get("next_topic", ""),
            "hook": scenes[0]["narration"][:80], "duration": round(total, 1), "voice": meta.get("voice"),
            "music": used, "ai_synthetic": True, "made": meta["made"], "problems": meta.get("problems", []),
            "match_notes": meta.get("match_notes", []) + why, "visual_ok": visual_ok, "cards_from_check": len(bad)}
    dump(out / "info.json", info)
    dump(out / "script.json", script)  # শেষ যাচাইয়ে বদলানো দৃশ্যসহ
    shutil.rmtree(work, ignore_errors=True)
    log(f"ভিডিও তৈরি: {video} ({total:.1f} সে.)")
    log(json.dumps(info, ensure_ascii=False, indent=1)[:2500])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["plan", "reshot", "assemble"])
    ap.add_argument("--kind", default="short", choices=["short", "long"])
    ap.add_argument("--topic", default="")
    ap.add_argument("--topic-from", default="user", choices=["user", "promise", "auto"])
    ap.add_argument("--category", default="")
    ap.add_argument("--job", default="job")
    ap.add_argument("--frames", default="frames")
    ap.add_argument("--out", default="out")
    args = ap.parse_args()
    {"plan": plan, "reshot": reshot, "assemble": assemble}[args.stage](args)


if __name__ == "__main__":
    sys.exit(main())
