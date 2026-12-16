"""বিষয় বাছাই → গবেষণা → হিন্দি স্ক্রিপ্ট (3D দৃশ্যের নির্দেশ সহ) → নিরাপত্তা ও তথ্য যাচাই।"""
import json
import random
import re
from pathlib import Path

from . import config
from .gemini import generate, parse_json
from .match import CAN_SHOW

UA = {"User-Agent": "help-hindi-studio/1.0 (https://github.com/abirkusum1920-cell/help-hindi)"}
USED = config.STATE / "used_topics.json"
VIDEOS = config.STATE / "videos.json"

# 3D রেন্ডারার যা পারে — স্ক্রিপ্ট শুধু এগুলোই চাইবে
SETS = ["quicksand", "beach", "flood", "river", "forest", "field", "storm_field", "road", "night_road", "city",
        "room", "kitchen", "studio"]
ANIMS = ["idle", "nervous", "scared", "look_around", "talk", "talk_excited", "explain", "point_left", "point_right",
         "phone", "crouch", "crouch_down", "walk", "walk_slow", "run", "run_fast", "limp", "cough", "cheer", "wave",
         "shrug", "no", "yes", "think", "scratch_head", "arms_out", "shake_arms", "sit", "sit_nervous", "breathe",
         "knock", "listen"]
PROPS = ["rope", "stick", "car", "gas_cylinder", "fire", "rocks", "tree", "sign_danger"]
EFFECTS = ["rain", "lightning", "fire_glow", "water_rise"]
BONES = ["head", "neck", "chest", "waist", "stomach", "back", "hand", "left_hand", "right_hand", "arm", "knee",
         "leg", "foot", "shoulder"]
CAMS = ["wide", "medium", "closeup", "low", "high", "top"]
MOVES = ["static", "push_in", "pull_out", "orbit", "rise"]
EXTRAS = ["Female_Adult_05", "Male_Adult_05", "Medical_Male_02"]


def vocab():
    return {"set": SETS, "anim": ANIMS, "props": PROPS, "effects": EFFECTS, "labels.bone": BONES, "camera.shot": CAMS,
            "camera.move": MOVES, "extra.char": EXTRAS, "sink": "[start, end] metres 0-1.4", "lean": "[start, end] 0-1"}


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def lessons(kind):
    t = (config.ROOT / "knowledge" / "lessons.md").read_text(encoding="utf-8")
    drop = "[বড়]" if kind == "short" else "[Short]"
    keep, skip = [], False
    for ln in t.splitlines():
        if ln.startswith("## "):  # পুরো অংশ বাদ, শুধু শিরোনাম নয়
            skip = drop in ln
        if not skip and drop not in ln:
            keep.append(ln)
    return "\n".join(keep)


# ------------------------------------------------------------------ বিষয় বাছাই
def pick_topic(kind, forced="", forced_cat=""):
    used = load(USED, [])
    if forced:
        return forced.strip(), forced_cat or "nature"
    # সপ্তাহের সেরা Short-এর পুরো গল্প (বড় ভিডিও)
    if kind == "long":
        ins = load(config.STATE / "insights.json", {})
        best = [x for x in ins.get("shorts_week", []) if (x.get("views") or 0) >= 50 and x.get("retention")]
        done = " ".join(u for u in used if "पूरी कहानी" in u)
        best = [x for x in best if x.get("topic") and x["topic"] not in done]
        if best:
            b = max(best, key=lambda x: (x["retention"], x["views"]))
            return f"{b['topic']} — पूरी कहानी", b.get("category", "nature")
    # ভাগ পালা করে — শেষ যেটা হয়েছে তার পরেরটা
    cats = list(config.CATEGORIES)
    vids = load(VIDEOS, [])
    recent = [v.get("category") for v in vids[-len(cats):] if v.get("category")]
    fresh = [c for c in cats if c not in recent] or cats
    cat = random.choice(fresh)
    prompt = f"""You choose topics for "HELP Hindi", a Hindi YouTube channel teaching people in India what to do in
dangerous situations, explained with {"2D cartoon pictures" if config.VISUAL == "2d" else "3D animation"}. Category: {config.CATEGORIES[cat]}.
Video type: {"YouTube Short (35-55 s, ONE danger, ONE key survival idea)" if kind == "short" else "long video (5-10 min)"}.
Already made (do NOT repeat the same danger, even in other words): {json.dumps(made_so_far()[-80:], ensure_ascii=False)}
Pick ONE topic that ordinary Indians actually face (village, city, travel, home), is highly clickable, and where the
correct life-saving steps are well established by WHO / Red Cross / NDMA / government health bodies.
The video is told with a simple {"2D cartoon" if config.VISUAL == "2d" else "3D"} world. The MAIN danger and most main actions MUST be showable in it:
{CAN_SHOW}
Avoid topics whose correct answer is medicine dosing or anything that needs a doctor's diagnosis.
For now NEVER pick: vehicles/driving/road accidents/tyres, medical emergencies or first aid (heart attack, CPR,
choking, bleeding, burns, bites…), animals. Pick dangers of PLACES and WEATHER the hero can stand in and react to.
Return JSON only: {{"topic_hi": "short Hindi topic line", "why": "one line"}}"""
    try:
        t, _ = generate(prompt, json_mode=True, temperature=1.0)
        topic = parse_json(t).get("topic_hi", "").strip()
    except Exception as e:
        print("  [বিষয়] Gemini দিয়ে বিষয় বাছা গেল না:", e)
        topic = ""
    if not topic:
        bank = load(config.ROOT / "topics.json", {}).get(cat, [])
        bank = [b for b in bank if b not in used] or ["चोरबालू (दलदल) में फंस जाएं तो क्या करें"]
        topic = bank[0]
    return topic, cat


def made_so_far():
    """আগে যা বানানো হয়েছে: বিষয় + শিরোনাম (পুনরাবৃত্তি ধরতে)"""
    vids = load(VIDEOS, [])
    out = list(load(USED, []))
    out += [v.get("title", "") for v in vids if v.get("title")]
    seen, res = set(), []
    for x in out:
        if x and x not in seen:
            seen.add(x)
            res.append(x)
    return res


def remember_topic(topic):
    used = load(USED, [])
    used.append(topic)
    USED.parent.mkdir(exist_ok=True)
    USED.write_text(json.dumps(used[-400:], ensure_ascii=False, indent=1), encoding="utf-8")


def recent_openings(n=10):
    vids = load(VIDEOS, [])
    return [v.get("hook", "") for v in vids[-n:] if v.get("hook")]


# ------------------------------------------------------------------ গবেষণা
BAD_SRC = re.compile(r"\b(film|song|album|character|novel|video game|band|TV series|season|episode|comics?|McQueen|Cars)\b", re.I)


def good_source(title):
    return not BAD_SRC.search(title or "")


def wikipedia(terms, per_term=2, chars=4000):
    import requests
    api = "https://en.wikipedia.org/w/api.php"
    texts, sources, seen = [], [], set()
    bad = BAD_SRC
    for term in terms:
        try:
            # আগে ঠিক ওই নামের নিবন্ধ; না পেলে খোঁজ — আর খোঁজে শব্দ মিলতে হবে (যেমন 'Lightning McQueen' বাদ)
            r = requests.get(api, headers=UA, timeout=30, params={
                "action": "query", "titles": term, "redirects": 1, "format": "json"})
            pages = r.json().get("query", {}).get("pages", {})
            titles = [pg["title"] for k, pg in pages.items() if not k.startswith("-") and pg.get("title") not in seen]
            if not titles:
                r = requests.get(api, headers=UA, timeout=30, params={
                    "action": "query", "list": "search", "srsearch": term, "srlimit": 5, "format": "json"})
                words = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", term)}
                cand = r.json().get("query", {}).get("search", [])
                titles = [x["title"] for x in cand if x["title"] not in seen and not bad.search(x["title"] + " " + x.get("snippet", ""))
                          and len(words & {w.lower() for w in re.findall(r"[A-Za-z]{4,}", x["title"])}) >= max(1, len(words) // 2)][:per_term]
            if not titles:
                continue
            r = requests.get(api, headers=UA, timeout=30, params={
                "action": "query", "prop": "extracts", "explaintext": 1, "exchars": chars,
                "titles": "|".join(titles), "format": "json"})
            for pg in r.json().get("query", {}).get("pages", {}).values():
                t, ex = pg.get("title"), (pg.get("extract") or "").strip()
                if t and ex and t not in seen:
                    seen.add(t)
                    texts.append(f"### {t}\n{ex}")
                    sources.append((f"Wikipedia — {t}", "https://en.wikipedia.org/wiki/" + t.replace(" ", "_")))
        except Exception as e:
            print(f"  [Wikipedia] '{term}' ব্যর্থ: {e}")
    return "\n\n".join(texts), sources


def research(topic):
    prompt = f"""You are a careful safety researcher. Topic: "{topic}".
Prefer these sources: {config.TRUSTED_SOURCES}.
Write concise English bullet notes:
1. What actually happens / why it is dangerous (proven science, with correct numbers).
2. The CORRECT step-by-step actions recommended by WHO / Red Cross / NDMA / health agencies (exact, in order).
3. Things people commonly do that are WRONG or harmful (myths, movie myths) and the correct alternative.
4. When to call 112 / get to hospital.
5. Anything uncertain or disputed — mark it "UNCERTAIN".
Never invent facts. Never give medicine names or doses."""
    sources = []
    try:
        notes, sources = generate(prompt, search=True, temperature=0.3)
        print(f"  [গবেষণা] Google Search থেকে {len(sources)}টা উৎস")
    except Exception as e:
        notes = ""
        print(f"  [গবেষণা] Google Search পাওয়া গেল না ({str(e)[:120]}) — Wikipedia দিয়ে")
    try:
        q, _ = generate(f'Topic: "{topic}". Give 3 exact English Wikipedia article titles that cover the science '
                        'and first aid for it. JSON only: {"terms": ["..."]}', json_mode=True, temperature=0.2)
        terms = parse_json(q).get("terms", [])[:3]
    except Exception:
        terms = []
    wtext, wsrc = wikipedia(terms or [topic])
    if wtext:
        notes, _ = generate(prompt + f"""

Merge the earlier notes and the Wikipedia text below into final notes. If something disagrees with Wikipedia or
official guidance, mark it UNCERTAIN.
--- earlier notes ---
{notes or "(none)"}
--- Wikipedia ---
{wtext[:14000]}""", temperature=0.3)
        sources += wsrc
    seen, uniq = set(), []
    for t, u in sources:
        if u not in seen:
            seen.add(u)
            uniq.append((t, u))
    return notes, uniq


# ------------------------------------------------------------------ স্ক্রিপ্ট
SCHEMA = """{
  "title": "in-video Hindi title (short)",
  "hook_style": "question | myth | number | you | direct  (which opening style you used)",
  "scenes": [
    {
      "narration": "Hindi spoken text for this scene, natural spoken Hindi (Devanagari), 1-3 short sentences",
      "on_screen": "big Hindi words on screen, 1-5 words (Devanagari)",
      "mark": "myth | tip | warn | ''   (myth = this scene shows a wrong idea, will get a red ❌; tip = a correct step, green ✅; warn = danger)",
      "visual": "3d | card",
      "shot": {                     // only when visual = 3d
        "set": "one of SETS",
        "anim": "one of ANIMS (what the main character does)",
        "sink": [start_m, end_m],   // how deep the character is in sand/water/mud at scene start/end, 0 = standing on ground, 0.85 = waist deep, 1.3 = chest deep
        "lean": [start, end],       // 0 = upright, 1 = lying on back (floating / spreading weight)
        "camera": {"shot": "one of CAMS", "move": "one of MOVES", "side": -40..40},
        "props": ["subset of PROPS"],
        "effects": ["subset of EFFECTS"],
        "extra": [{"char": "one of EXTRAS", "anim": "one of ANIMS", "pos": [x, y], "turn": deg}],
        "labels": [{"bone": "one of BONES", "text": "1-2 Hindi words pointing at that body part"}]
      },
      "card": {                     // only when visual = card
        "style": "do_dont | big_number | compare | steps",
        "title": "Hindi card title, <= 5 words",
        "do": ["for do_dont: 1-3 short Hindi do's"], "dont": ["1-3 short Hindi don'ts"],
        "number": "for big_number: e.g. '90%'", "line": "one short Hindi line under the number",
        "left": "for compare: left value", "left_label": "...", "right": "right value", "right_label": "...",
        "steps": ["for steps: 2-5 very short Hindi steps"]
      },
      "mood": "suspense | epic | calm | emotional | wonder",
      "chapter": "ONLY in long videos: short Hindi chapter name on the FIRST scene of each chapter (5-8 chapters), else ''"
    }
  ],
  "end_line": "for Shorts: 'अगले एपिसोड में <topic in <=6 words> — फॉलो करें HELP Hindi!' ; for long: closing line",
  "next_topic": "the next episode topic in this series (one Hindi line) — it MUST be showable in the 3D world described above",
  "series": "one Hindi series name for this category",
  "first_comment": "Hindi first comment: a question to viewers + next episode tease",
  "thumbnail_text": "2-4 Hindi words, the most curiosity-raising, true",
  "seo": {
    "title": "YouTube title in Hindi, main topic in the first words, curious but honest, <= 70 chars, NO hashtags",
    "description": "Hindi description; first 2 lines = true summary of what the video says; then the steps in short",
    "hashtags": ["2-4 specific hashtags, e.g. #HELPHindi"],
    "tags": ["8-15 Hindi + Hinglish + English search tags"]
  },
  "chapters": ["only for long videos: 'mm:ss Hindi chapter name' — leave empty, the system fills times"],
  "facts_used": ["each fact / step used, one English line each, with which source says it"]
}"""


def write_script(topic, category, kind, notes):
    f = config.FORMATS[kind]
    openings = recent_openings()
    vertical = kind == "short"
    prompt = f"""You are the head writer of "HELP Hindi" (YouTube @HelpHindiTips): Hindi videos that teach ordinary
Indians how to survive dangerous situations, told with a realistic 3D animated character (a young Indian man in a
red track jacket) who faces the danger while a warm, energetic Hindi narrator explains.

Topic: "{topic}"  | Category: {config.CATEGORIES.get(category, category)}
Format: {"YouTube Short, vertical 9:16" if vertical else "long video, horizontal 16:9"}; spoken length {f['min_sec']}-{f['max_sec']} s;
{f['scenes']} scenes; total narration about {f['words']} Hindi words.

RESEARCH NOTES (use ONLY these facts; never invent; skip anything marked UNCERTAIN):
{notes[:12000]}

CHANNEL RULES (lessons learned — follow every one; written in Bengali):
{lessons(kind)}

Openings used in the last videos (do NOT reuse their style or first words): {json.dumps(openings, ensure_ascii=False)}

3D SCENE VOCABULARY — the renderer can ONLY do these:
SETS = {SETS}
ANIMS = {ANIMS}
PROPS = {PROPS}; EFFECTS = {EFFECTS}; BONES = {BONES}; CAMS = {CAMS}; MOVES = {MOVES}; EXTRAS = {EXTRAS}
Tips: quicksand/flood/river/beach use "sink" (0.85 = waist deep). Floating/spreading weight = "lean": [0, 0.8] with
anim "arms_out". Calling for help = anim "phone". Explaining = set "studio" + anim "explain"/"point_left"/"point_right".
Scared = "nervous"/"scared"/"look_around". Correct steps should SHOW the character doing the step when possible.
Use labels to point at body parts when the narration mentions them (e.g. waist deep → {{"bone": "waist", "text": "कमर तक"}}).
{CAN_SHOW}
MOST IMPORTANT RULE: every 3d scene must SHOW exactly what its narration talks about (same place, same action). If the
narration talks about something the 3D world cannot show (inside a car, a snake, a rope, first aid…), that scene MUST be
visual="card" with the key point in big text. Never put an unrelated 3D picture under the words.
{"Short: first scene MUST be a 3d scene with the character already in danger. EXACTLY 1 or 2 scenes must be visual='card' (e.g. a do_dont or steps summary, or a big_number fact) — never the first or last scene." if vertical else "Long: first scene a dramatic 3d scene. Make 5-7 of the scenes visual='card' (spread out, one every 4-6 scenes) and use all four card styles at least once. Vary camera shot/move/side every scene. Show a real story: the character walks into the situation, faces the danger, then does each correct step. Give 'chapter' names (5-8 chapters, first one on scene 1)."}

Write natural spoken Hindi (Devanagari) like a caring elder brother — simple words, short sentences, no heavy Sanskrit.
Return JSON only, exactly this shape:
{SCHEMA}"""
    series = list(load(config.STATE / "playlists.json", {}).keys())
    if series:
        prompt += ("\n\nEXISTING SERIES (playlists) — for \"series\" reuse one of these EXACT names if the topic fits, "
                   "only invent a new one for a clearly different kind of danger: " + json.dumps(series, ensure_ascii=False))
    prompt += ("\n\n\"next_topic\" must be a NEW danger — not any of these already-made videos (even in other words): "
               + json.dumps(made_so_far()[-60:], ensure_ascii=False))
    text, _ = generate(prompt, json_mode=True, temperature=0.85)
    return parse_json(text)


def safety_check(script, notes, kind, mode="3d"):
    vocab_rule = ("- all 3d fields must use only the allowed vocabulary: "
                  f"SETS={SETS} ANIMS={ANIMS} PROPS={PROPS} EFFECTS={EFFECTS} BONES={BONES} CAMS={CAMS} MOVES={MOVES} EXTRAS={EXTRAS}."
                  if mode == "3d" else "- keep every scene's \"picture_idea\" consistent with its narration.\n"
                  "- on_screen + mark are shown together (mark myth = a red cross icon, tip = a green tick): a red cross must "
                  "NEVER stand next to words that state the correct action (e.g. 'ठंडा पानी लगाएं' must be tip). Use myth only "
                  "when on_screen names the WRONG idea itself (e.g. 'बर्फ लगाना गलत', 'बाथरूम में छिपना'); otherwise tip or warn.")
    prompt = f"""You are a strict safety and fact editor for a Hindi survival-tips channel. Check every scene of the
script against the research notes and official guidance (WHO / Red Cross / NDMA).
--- notes ---
{notes[:10000]}
--- script ---
{json.dumps(script, ensure_ascii=False)}
---
Fix (keep the same JSON shape, scene count and lively tone):
- any step that is wrong, unproven, dangerous, or contradicts official guidance; any medicine name or dose (remove);
- any "100% guaranteed" / fear-mongering claim (soften honestly);
- make sure "112" is mentioned at least once in narration;
- title / seo.title / thumbnail_text / first two description lines must only claim what the narration says, and the
  main topic words of the title must appear in the first two scenes' narration;
- on_screen must have no abusive or panic words; labels must match narration;
{vocab_rule}
{lessons(kind)}
Return JSON only: {{"problems": ["what you fixed, in Bengali"], "script": <the full corrected script>}}"""
    text, _ = generate(prompt, json_mode=True, temperature=0.2)
    out = parse_json(text)
    fixed = out.get("script") or script
    if not isinstance(fixed, dict) or not fixed.get("scenes"):
        fixed = script
    return fixed, out.get("problems", [])


_ODD = re.compile(r"[^\u0900-\u097F\u0020-\u007E\u00B0\u00D7\u2013\u2014\u2018\u2019\u201C\u201D\u2026\u20B9]")


def plain(t):
    """ফন্টে নেই এমন চিহ্ন (❌ ✅ ইমোজি ইত্যাদি) বাদ — ছবিতে ফাঁকা বাক্স দেখায়"""
    return re.sub(r"\s+", " ", _ODD.sub("", str(t or ""))).strip()


def _plain_all(o):
    if isinstance(o, str):
        return plain(o)
    if isinstance(o, list):
        return [_plain_all(x) for x in o]
    if isinstance(o, dict):
        return {k: _plain_all(v) for k, v in o.items()}
    return o


def clean(script, kind):
    """মডেল ভুল শব্দ দিলে নিরাপদ মানে বদলানো, যাতে রেন্ডার কখনো না আটকায়।"""
    for sc in script.get("scenes", []):
        for k in ("narration", "on_screen"):
            sc[k] = plain(sc.get(k, ""))
        if isinstance(sc.get("card"), dict):
            sc["card"] = _plain_all(sc["card"])
        if isinstance((sc.get("shot") or {}).get("labels"), list):
            sc["shot"]["labels"] = [_plain_all(lb) for lb in sc["shot"]["labels"] if isinstance(lb, dict)]
    script["thumbnail_text"] = plain(script.get("thumbnail_text", ""))
    for i, sc in enumerate(script.get("scenes", [])):
        sc["narration"] = re.sub(r"\s+", " ", str(sc.get("narration", ""))).strip()
        if sc.get("visual") not in ("3d", "card"):
            sc["visual"] = "3d" if sc.get("shot") else "card"
        if i == 0 and kind == "short" and not sc.get("locked_card"):
            sc["visual"] = "3d"
        if sc["visual"] == "3d":
            s = sc.setdefault("shot", {}) or {}
            sc["shot"] = s
            s["set"] = s.get("set") if s.get("set") in SETS else "studio"
            s["anim"] = s.get("anim") if s.get("anim") in ANIMS else "nervous"
            s["props"] = [p for p in s.get("props", []) if p in PROPS][:3]
            s["effects"] = [e for e in s.get("effects", []) if e in EFFECTS][:2]
            cam = s.get("camera") or {}
            s["camera"] = {"shot": cam.get("shot") if cam.get("shot") in CAMS else "medium",
                           "move": cam.get("move") if cam.get("move") in MOVES else "push_in",
                           "side": max(-45, min(45, int(cam.get("side", 0) or 0)))}
            s["labels"] = [lb for lb in s.get("labels", []) if isinstance(lb, dict) and lb.get("bone") in BONES][:2]
            s["extra"] = [e for e in s.get("extra", []) if isinstance(e, dict) and e.get("char") in EXTRAS][:2]
            for k in ("sink", "lean"):
                v = s.get(k) or [0, 0]
                if not isinstance(v, list) or len(v) != 2:
                    v = [0, 0]
                lim = 1.4 if k == "sink" else 1.0
                s[k] = [max(0.0, min(lim, float(x or 0))) for x in v]
            if s["set"] not in ("quicksand", "flood", "river", "beach"):
                s["sink"] = [0, 0]
            else:
                for j in (0, 1):  # শুয়ে ভাসার সময় কোমর সমতলে (নইলে শূন্যে ভাসে)
                    if s["lean"][j] > 0.25:
                        s["sink"][j] = max(s["sink"][j], 0.85)
            if s["labels"] and s["camera"]["shot"] in ("closeup", "top"):
                s["camera"]["shot"] = "medium"  # লেবেলের অংশ যাতে ছবিতে থাকে
        else:
            sc.setdefault("card", {"style": "big_number", "number": "112", "line": sc.get("on_screen", "")})
            c = sc["card"] = sc.get("card") or {}
            if c.get("style") not in ("do_dont", "big_number", "compare", "steps"):
                c["style"] = "steps" if c.get("steps") else "big_number"
            if c["style"] == "do_dont" and not (c.get("do") and c.get("dont")):
                # এক দিক ফাঁকা "করুন/করবেন না" দেখতে খারাপ — ধাপের কার্ড বানানো
                items = [x for x in (c.get("do") or []) + (c.get("dont") or []) if str(x).strip()]
                c.update({"style": "steps", "steps": items or [sc.get("on_screen", "")]})
            if c["style"] == "steps" and not [x for x in (c.get("steps") or []) if str(x).strip()]:
                c.update({"style": "big_number", "number": "!", "line": sc.get("on_screen", "")})
            if c["style"] == "big_number" and not c.get("number"):
                c.update({"number": "112", "line": c.get("line") or sc.get("on_screen", "")})
    # Short-এ অন্তত একটা কার্ড: শেষের দিকের ✅ দৃশ্যকে "ধাপের সারাংশ" কার্ড বানানো
    scenes = script.get("scenes", [])
    if kind == "short" and scenes and not any(s.get("visual") == "card" for s in scenes):
        tips = [s for s in scenes[1:] if s.get("mark") == "tip" and s.get("on_screen")]
        if len(tips) >= 2:
            last = tips[-1]
            last["visual"] = "card"
            last["card"] = {"style": "steps", "title": "बचने के कदम", "steps": [t["on_screen"] for t in tips][:5]}
    return script


# ------------------------------------------------------------------ 2D (আঁকা ছবি) — প্রধান এজেন্টের স্ক্রিপ্ট
SCHEMA_2D = """{
  "title": "in-video Hindi title (short)",
  "hook_style": "question | myth | number | you | direct  (which opening style you used)",
  "scenes": [
    {
      "narration": "Hindi spoken text for this scene, natural spoken Hindi (Devanagari), 1-2 short sentences",
      "on_screen": "big Hindi words on screen, 1-5 words (Devanagari)",
      "mark": "myth | tip | warn | ''   (myth = this scene states a wrong idea, gets a red cross; tip = a correct step, green tick; warn = danger)",
      "picture_idea": "one English line: what the picture should show for these words (the storyboard artist refines it)",
      "mood": "suspense | epic | calm | emotional | wonder",
      "chapter": "ONLY in long videos: short Hindi chapter name on the FIRST scene of each chapter (5-8 chapters), else ''"
    }
  ],
  "end_line": "'अगले एपिसोड में <next topic in <=6 words> — फॉलो करें HELP Hindi!'",
  "next_short": "the next episode topic in at most 6 Hindi words (e.g. 'बाढ़ से बचाव')",
  "next_topic": "the next episode topic in this series (one Hindi line) — it MUST be showable in the cartoon world described above",
  "series": "one Hindi series name for this category",
  "first_comment": "Hindi first comment: a question to viewers + next episode tease",
  "thumbnail_text": "2-4 Hindi words, the most curiosity-raising, true",
  "seo": {
    "title": "YouTube title in Hindi, main topic in the first words, curious but honest, <= 70 chars, NO hashtags",
    "description": "Hindi description; first 2 lines = true summary of what the video says; then the steps in short",
    "hashtags": ["2-4 specific hashtags, e.g. #HELPHindi"],
    "tags": ["8-15 Hindi + Hinglish + English search tags"]
  },
  "facts_used": ["each fact / step used, one English line each, with which source says it"]
}"""


def write_script2d(topic, category, kind, notes):
    f = config.FORMATS[kind]
    vertical = kind == "short"
    prompt = f"""You are the head writer of "HELP Hindi" (YouTube @HelpHindiTips): Hindi videos that teach ordinary
Indians how to survive dangerous situations, told with simple, colourful 2D cartoon pictures of one hero (a young
Indian man in a red track jacket) who faces the danger while a warm, energetic Hindi narrator explains.
Every sentence gets its own picture, so write short scenes — one idea per scene.

Topic: "{topic}"  | Category: {config.CATEGORIES.get(category, category)}
Format: {"YouTube Short, vertical 9:16" if vertical else "long video, horizontal 16:9"}; spoken length {f['min_sec']}-{f['max_sec']} s;
{f['scenes']} scenes; total narration about {f['words']} Hindi words.
{"" if vertical else "IMPORTANT: the long video must really be at least 5 minutes of speech — reach the word count."}

RESEARCH NOTES (use ONLY these facts; never invent; skip anything marked UNCERTAIN):
{notes[:12000]}

CHANNEL RULES (lessons learned — follow every one; written in Bengali):
{lessons(kind)}

Openings used in the last videos (do NOT reuse their style or first words): {json.dumps(recent_openings(), ensure_ascii=False)}

THE PICTURES CAN ONLY SHOW WHAT THIS CARTOON WORLD HAS:
{CAN_SHOW}
Write each scene so that its words can be pictured with this world (give the idea in "picture_idea").
Do NOT write a "share this video" or "follow us" scene — the system adds two fixed closing scenes (share with
neighbours/friends/relatives + follow for more) after your last scene. End your scenes with the last useful point.
{"Short: the first scene shows the hero already in danger." if vertical else "Long: tell a real story — the hero walks into the situation, faces the danger, then does each correct step; include a myth-vs-truth part and a recap. Give 'chapter' names (5-8 chapters, first one on scene 1)."}

Write natural spoken Hindi (Devanagari) like a caring elder brother — simple words, short sentences, no heavy Sanskrit.
Return JSON only, exactly this shape:
{SCHEMA_2D}"""
    series = list(load(config.STATE / "playlists.json", {}).keys())
    if series:
        prompt += ("\n\nEXISTING SERIES (playlists) — for \"series\" reuse one of these EXACT names if the topic fits, "
                   "only invent a new one for a clearly different kind of danger: " + json.dumps(series, ensure_ascii=False))
    prompt += ("\n\n\"next_topic\" must be a NEW danger — not any of these already-made videos (even in other words): "
               + json.dumps(made_so_far()[-60:], ensure_ascii=False))
    return _gen_json(prompt, 0.85)


def clean2d(script, kind):
    """2D স্ক্রিপ্ট পরিষ্কার: অদ্ভুত চিহ্ন বাদ, সব দৃশ্য আঁকা ছবি (কার্ড নেই)"""
    scenes = []
    for sc in script.get("scenes", []):
        if not isinstance(sc, dict):
            continue
        sc["narration"] = plain(sc.get("narration", ""))
        if not sc["narration"]:
            continue
        sc["on_screen"] = plain(sc.get("on_screen", ""))
        sc["visual"] = "2d"
        sc.pop("card", None)
        sc.pop("shot", None)
        if sc.get("mark") not in ("myth", "tip", "warn"):
            sc["mark"] = ""
        scenes.append(sc)
    script["scenes"] = scenes
    script["thumbnail_text"] = plain(script.get("thumbnail_text", ""))
    return script


def scenes_from(text):
    """মডেলের উত্তর থেকে দৃশ্যের তালিকা — {"scenes": [...]}, সরাসরি [...], বা একটাই দৃশ্য, সবই চলে"""
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        j = json.loads(t, strict=False)
    except json.JSONDecodeError:
        j = parse_json(t)
    if isinstance(j, dict):
        if isinstance(j.get("scenes"), list):
            return [x for x in j["scenes"] if isinstance(x, dict)]
        return [j] if j.get("narration") else []
    if isinstance(j, list):
        out = []
        for x in j:
            if isinstance(x, dict) and isinstance(x.get("scenes"), list):
                out += [y for y in x["scenes"] if isinstance(y, dict)]
            elif isinstance(x, dict) and x.get("narration"):
                out.append(x)
        return out
    return []


def extend_script2d(script, notes, kind, need_words):
    """বড় ভিডিও ছোট হলে: আরও কিছু দৃশ্য (আরও বিস্তারিত ধাপ, ভুল ধারণা বনাম সত্যি, মনে রাখার তালিকা)।
    ফেরত: নতুন দৃশ্যের তালিকা (শেষের "ফলো করুন" দৃশ্যের আগে বসবে)"""
    have = [s.get("narration", "") for s in script.get("scenes", []) if not s.get("is_end")]
    prompt = f"""You are the head writer of "HELP Hindi". This long Hindi survival video is too short — it needs about
{need_words} more spoken Hindi words. Write NEW scenes that add real value (do not repeat what is already said):
more detail on the correct steps, a "myth vs truth" part, real-life situations in India, and a short recap list.
Use ONLY facts from the research notes. Mention "112" once if useful. Same style: caring elder brother, simple Hindi.
RESEARCH NOTES:
{notes[:9000]}
ALREADY SAID (in order): {json.dumps(have, ensure_ascii=False)}
THE PICTURES CAN ONLY SHOW: {CAN_SHOW[:2500]}
Each scene: 1-2 short sentences. Give the first new scene a "chapter" name.
JSON only: {{"scenes": [{{"narration": "...", "on_screen": "1-5 Hindi words", "mark": "myth|tip|warn|", "picture_idea": "...", "mood": "calm", "chapter": ""}}]}}"""
    extra = []
    for _ in range(2):
        try:
            text, _ = generate(prompt, json_mode=True, temperature=0.7)
            extra = scenes_from(text)
        except Exception as e:
            print("  [লম্বা করা] ব্যর্থ:", str(e)[:120])
        if extra:
            break
        print("  [লম্বা করা] দৃশ্য পাওয়া যায়নি — আবার চাওয়া হচ্ছে")
    tmp = clean2d({"scenes": [x for x in extra if isinstance(x, dict)]}, kind)
    return tmp["scenes"]


def _gen_json(prompt, temperature, tries=2):
    """JSON উত্তর; ভাঙা এলে আরেকবার চাওয়া"""
    last = None
    for _ in range(tries):
        try:
            text, _ = generate(prompt, json_mode=True, temperature=temperature)
            return parse_json(text)
        except json.JSONDecodeError as e:
            last = e
            print("  [JSON] উত্তর ভাঙা এসেছে — আবার চাওয়া হচ্ছে")
    raise last


def safety_check2d(script, notes, kind):
    """নিরাপত্তা ও তথ্য যাচাই — পুরো স্ক্রিপ্ট ফেরত না চেয়ে শুধু বদলগুলো (বড় ভিডিওতেও উত্তর ভাঙে না)"""
    scenes = [{"i": i, "narration": sc.get("narration", ""), "on_screen": sc.get("on_screen", ""), "mark": sc.get("mark", "")}
              for i, sc in enumerate(script.get("scenes", []))]
    top = {"title": script.get("title", ""), "thumbnail_text": script.get("thumbnail_text", ""),
           "seo_title": (script.get("seo") or {}).get("title", ""),
           "seo_description": (script.get("seo") or {}).get("description", "")}
    prompt = f"""You are a strict safety and fact editor for a Hindi survival-tips channel. Check every scene against the
research notes and official guidance (WHO / Red Cross / NDMA).
--- notes ---
{notes[:10000]}
--- scenes ---
{json.dumps(scenes, ensure_ascii=False)}
--- title / seo ---
{json.dumps(top, ensure_ascii=False)}
---
Find and fix: any step that is wrong, unproven, dangerous or contradicts official guidance; any medicine name or dose;
any "100% guaranteed" / fear-mongering claim; title / seo_title / thumbnail_text / first two description lines claiming
more than the narration says; on_screen panic or abusive words.
on_screen + mark are shown together (mark myth = a red cross icon, tip = a green tick): a red cross must NEVER stand next
to words that state the correct action (e.g. 'ठंडा पानी लगाएं' must be tip). Use myth only when on_screen names the
WRONG idea itself (e.g. 'बर्फ लगाना गलत', 'बाथरूम में छिपना'); otherwise tip or warn.
Make sure "112" is said at least once. Keep the lively tone; change only what is needed.
Return ONLY the scenes you changed (with all three fields) and any changed title fields:
JSON only: {{"problems": ["what you fixed, in Bengali"], "scenes": [{{"i": 0, "narration": "...", "on_screen": "...", "mark": "tip"}}],
"title": "", "thumbnail_text": "", "seo_title": "", "seo_description": ""}}"""
    try:
        out = _gen_json(prompt, 0.2)
    except Exception as e:
        return script, [f"নিরাপত্তা যাচাই করা যায়নি: {str(e)[:100]}"]
    sc = script.get("scenes", [])
    for ch in out.get("scenes", []) or []:
        try:
            i = int(ch.get("i"))
        except (TypeError, ValueError):
            continue
        if 0 <= i < len(sc):
            for k in ("narration", "on_screen", "mark"):
                if isinstance(ch.get(k), str) and (ch[k].strip() or k == "mark"):
                    sc[i][k] = ch[k].strip()
    for k in ("title", "thumbnail_text"):
        if str(out.get(k) or "").strip():
            script[k] = out[k].strip()
    seo = script.setdefault("seo", {})
    if str(out.get("seo_title") or "").strip():
        seo["title"] = out["seo_title"].strip()
    if str(out.get("seo_description") or "").strip():
        seo["description"] = out["seo_description"].strip()
    return script, [str(x) for x in out.get("problems", []) or []]
