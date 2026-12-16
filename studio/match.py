"""কথা আর ছবি মেলানো — তিন স্তরে:

1. showable(topic)   বিষয়ের মূল দৃশ্যগুলো আমাদের ছবিতে দেখানো যায় কি না (না গেলে বিষয় বাদ)
2. plan_check(script) স্ক্রিপ্টের প্রতিটা 3D দৃশ্য তার কথাটা সত্যিই দেখায় কি না — না দেখালে দৃশ্য বদল বা তথ্য-কার্ড
3. frame_check(...)  তৈরি হওয়া ছবি দেখে শেষ যাচাই — না মিললে সেই দৃশ্য কার্ড; তবু না মিললে ভিডিও Private
"""
import io
import json
from pathlib import Path

from PIL import Image

from . import config
from .gemini import generate, parse_json

CAN_SHOW = """WHAT THE 3D WORLD CAN SHOW (nothing else):
- People: one young Indian man in a red track jacket (the hero); optionally 1-2 extra people (a woman, a man, a man in
  a blue uniform) standing nearby doing simple actions.
- Places: quicksand/mud pit, sandy beach with sea far behind, flood water (knee to chest deep, houses behind), river
  water, forest, open grass field, stormy field (rain, lightning flashes), city road with simple box-shaped cars, dark
  night road with street lights, living room (sofa), kitchen (counter, stove, red gas cylinder, small flames), plain
  blue studio (for explaining).
- What the hero can do: stand scared/nervous, look around, walk, run, crouch low on toes (lightning crouch), sit,
  cough, talk on a phone held to the ear, wave, point left/right, explain with hands, shake head no / nod yes, think,
  stretch arms out, lie back with arms spread in water or mud (floating), slowly sink into mud/water.
- Camera: wide / medium / close-up / low / high, moving in, out or around.
- Body-part arrows with 1-2 word labels.
IT CANNOT SHOW: the inside of any vehicle, opening doors, windows or glass breaking, seat belts, animals of any kind
(snakes, dogs, bees…), any object in the hands except a phone, ropes being thrown, injuries, blood, burns, CPR or
first aid done on a body, bandages, swimming strokes, climbing, jumping, falling, fire spreading through a building,
smoke filling a room, electric sparks or wires, trains, lifts, boats, ladders, buildings collapsing.
Anything it cannot show must be told with an info card (big text: steps / do-don't / number / compare)."""
if config.VISUAL == "2d":
    from .agents2d import CAN_DRAW as CAN_SHOW  # noqa: E402,F811  (আঁকা ছবির জগৎ)


def showable(topic, done=None):
    """(ঠিক আছে কি না, কারণ)। দুটো জিনিস দেখে: ছবিতে দেখানো যায় কি না, আর আগের কোনো ভিডিওর
    একই বিষয় (অন্য নামে হলেও) কি না। ঠিকমতো জানা না গেলে True (তখন পরের ধাপগুলো সামলায়)।"""
    prompt = f"""{CAN_SHOW}

A survival-tips video is planned on: "{topic}".
1) Can the MAIN danger situation AND most of the main correct actions be shown with this picture world (details may go on
cards)? Be VERY strict. The answer is ALWAYS no for these kinds of topics (for now):
   - anything about vehicles: driving, cars, bikes, buses, tyres, breakdowns, road accidents, being inside a car;
   - any medical emergency or first aid: heart attack, stroke, choking, CPR, bleeding, burns, fractures, fainting,
     poisoning, snake/dog/insect bites, drowning rescue of another person;
   - anything needing animals, tools or objects in hands (except a phone), ropes, boats, lifts, trains, ladders.
   Good fits are dangers of PLACES and WEATHER the hero can stand in and react to: flood water, river current,
   lightning storm, quicksand/mud, heat wave in a field, kitchen gas leak or small kitchen fire, beach/sea waves,
   lost in a forest or at night, earthquake indoors (take cover), dust storm.
2) Is it a REPEAT of any video the channel already made? Same danger + same advice counts as a repeat even if worded
differently (e.g. "LPG गैस लीक" and "सिलेंडर लीक होने पर क्या करें" are the same). A clearly different danger is not
a repeat (e.g. "तेल की कड़ाही में आग" vs "गैस लीक").
Already made: {json.dumps((done or [])[-80:], ensure_ascii=False)}
JSON only: {{"showable": true or false, "repeat": true or false, "reason": "short reason in Bengali"}}"""
    try:
        out, _ = generate(prompt, json_mode=True, temperature=0.1)
        j = parse_json(out)
        ok = bool(j.get("showable", True)) and not bool(j.get("repeat", False))
        tag = "আগের ভিডিওর পুনরাবৃত্তি — " if j.get("repeat") else ""
        return ok, tag + str(j.get("reason", ""))
    except Exception as e:
        return True, f"যাচাই হয়নি: {str(e)[:80]}"


CARD_SPEC = """card = {"style": "do_dont | big_number | compare | steps", "title": "<= 5 Hindi words",
  "do": [..], "dont": [..], "number": "short, e.g. 112 or 30 सेकंड", "line": "one short Hindi line",
  "left": "..", "left_label": "..", "right": "..", "right_label": "..", "steps": ["2-5 very short Hindi steps"]}"""


def plan_check(script, vocab):
    """প্রতিটা 3D দৃশ্য বিচার: ok / নতুন shot / card। ফেরত: (script, বদলের তালিকা)"""
    scenes = [{"i": i, "narration": s.get("narration", ""), "on_screen": s.get("on_screen", ""),
               "visual": s.get("visual"), "shot": s.get("shot") if s.get("visual") == "3d" else None}
              for i, s in enumerate(script.get("scenes", [])) if not s.get("is_end")]
    prompt = f"""{CAN_SHOW}

Allowed shot values: {vocab}

You are a careful video editor. For EVERY scene with visual "3d", check: does the picture described by its "shot"
fit what the narration of that scene is talking about — the same PLACE and SITUATION, and the person doing something
that suits it? A viewer must never hear about X while seeing an unrelated place or situation.
Small actions that the 3D world cannot show (turning a knob, pressing a switch) are acceptable in a 3d scene IF the place
and situation are right — the big on-screen text names the action. Prefer keeping 3d scenes; at most 2 cards in a Short.
- If it fits: verdict "ok".
- If a different allowed shot would fit better: verdict "reshot" and give a corrected full "shot" (same keys, allowed values only).
- Only if the MAIN object/place of the narration cannot be shown at all (inside a car, an animal, a rope rescue, first
  aid on a body…): verdict "card" and give a "card" with the narration's key point in big Hindi text ({CARD_SPEC}).
Do not touch narration. Scenes:
{json.dumps(scenes, ensure_ascii=False)}
JSON only: {{"scenes": [{{"i": 0, "verdict": "ok|reshot|card", "why": "short Bengali", "shot": {{}}, "card": {{}}}}]}}"""
    changes = []
    try:
        out, _ = generate(prompt, json_mode=True, temperature=0.2)
        res = parse_json(out).get("scenes", [])
    except Exception as e:
        return script, [f"মিল যাচাই হয়নি: {str(e)[:100]}"]
    sc = script["scenes"]
    for r in res:
        try:
            i = int(r.get("i"))
        except (TypeError, ValueError):
            continue
        if not (0 <= i < len(sc)) or sc[i].get("visual") != "3d" or sc[i].get("is_end"):
            continue
        v = r.get("verdict")
        if v == "reshot" and isinstance(r.get("shot"), dict):
            sc[i]["shot"] = {**sc[i].get("shot", {}), **r["shot"]}
            changes.append(f"দৃশ্য {i + 1}: ছবি বদল — {r.get('why', '')}")
        elif v == "card" and isinstance(r.get("card"), dict) and r["card"].get("style"):
            sc[i]["visual"] = "card"
            sc[i]["card"] = r["card"]
            sc[i]["locked_card"] = True
            changes.append(f"দৃশ্য {i + 1}: ছবিতে দেখানো যায় না, তাই কার্ড — {r.get('why', '')}")
    if script["scenes"] and script["scenes"][0].get("visual") == "card":
        changes.append("প্রথম দৃশ্য কার্ড হয়ে গেছে — বিষয়টা ছবিতে দেখানো কঠিন")
    return script, changes


def _small(jpg, w=384):
    im = Image.open(jpg).convert("RGB")
    im.thumbnail((w, w))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return b.getvalue()


def frame_check(script, dirs):
    """রেন্ডার হওয়া ছবি দেখে বিচার। ফেরত: (মেলেনি এমন দৃশ্যের তালিকা {i: কার্ড}, যাচাই হয়েছে কি না, কারণগুলো)"""
    items, imgs = [], []
    for i, (s, d) in enumerate(zip(script["scenes"], dirs)):
        if not d or s.get("visual") != "3d" or s.get("is_end"):
            continue
        fr = sorted(Path(d).glob("f*.jpg"))
        if not fr:
            continue
        imgs.append(_small(fr[len(fr) // 2]))
        items.append({"image": len(imgs), "scene": i, "narration": s.get("narration", ""),
                      "on_screen": s.get("on_screen", "")})
    if not items:
        return {}, True, []
    prompt = f"""These {len(imgs)} images are frames from a Hindi survival-tips video, in order. For each image, the Hindi
narration heard at that moment is given. Judge whether the picture fits what is being said: the same kind of place and
situation, and nothing contradicting the words. Simple 3D graphics are fine, and small actions (a knob, a switch) need not
be visible when the place and situation are right — the on-screen text names them.
A frame FAILS only if the narration's MAIN subject is clearly absent (e.g. talks about being in a car, a snake, a boat,
first aid on a person, but none is shown), the place is wrong (talks about a kitchen, picture is a road), or the picture
shows the opposite of the advice.
For every failed frame, also give an info card that shows the narration's key point in big Hindi text ({CARD_SPEC}).
Items: {json.dumps(items, ensure_ascii=False)}
JSON only: {{"frames": [{{"image": 1, "fits": true or false, "why": "short Bengali", "card": {{}}}}]}}"""
    try:
        out, _ = generate(prompt, json_mode=True, temperature=0.1, images=imgs)
        res = parse_json(out).get("frames", [])
    except Exception as e:
        return {}, False, [f"ছবি যাচাই হয়নি: {str(e)[:100]}"]
    bad, why = {}, []
    by_img = {it["image"]: it["scene"] for it in items}
    for r in res:
        try:
            k = int(r.get("image"))
        except (TypeError, ValueError):
            continue
        if k in by_img and r.get("fits") is False:
            card = r.get("card") if isinstance(r.get("card"), dict) and r["card"].get("style") else {
                "style": "big_number", "number": "!", "line": script["scenes"][by_img[k]].get("on_screen", "")}
            bad[by_img[k]] = card
            why.append(f"দৃশ্য {by_img[k] + 1}: {r.get('why', '')}")
    return bad, True, why


def fix_next(script, done):
    """ভিডিওর শেষে কথা দেওয়া পরের পর্ব দেখানো যায় কি না — না গেলে দেখানো যায় এমন নতুন পর্ব আর শেষের লাইন"""
    nt = (script.get("next_topic") or "").strip()
    if nt:
        ok, why = showable(nt, done)
        if ok:
            return script, None
    else:
        why = "পরের পর্ব নেই"
    prompt = f"""{CAN_SHOW}

A Hindi survival-tips video ends by announcing the next episode. The planned next episode "{nt}" cannot be made
({why}). Pick a NEW next episode in the same spirit that this picture world CAN show (a danger of a place or the weather
the hero can stand in: flood, river current, lightning, quicksand, heat wave, kitchen gas/fire, sea waves, lost in a
forest, earthquake indoors, dust storm…) and that is not one of these already-made videos: {json.dumps(done[-60:], ensure_ascii=False)}
Old closing line: "{script.get('end_line', '')}"
Write a new closing line in the same style (Hindi, mentions the new next episode, ends asking to follow HELP Hindi).
JSON only: {{"next_topic": "one Hindi line", "end_line": "one Hindi line"}}"""
    try:
        out, _ = generate(prompt, json_mode=True, temperature=0.7)
        j = parse_json(out)
        if j.get("next_topic") and j.get("end_line"):
            script["next_topic"], script["end_line"] = j["next_topic"].strip(), j["end_line"].strip()
            return script, f"পরের পর্ব বদল: \"{nt}\" → \"{script['next_topic']}\" ({why})"
    except Exception as e:
        return script, f"পরের পর্ব যাচাই হয়নি: {str(e)[:80]}"
    return script, None
