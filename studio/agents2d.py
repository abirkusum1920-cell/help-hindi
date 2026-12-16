"""নতুন ৫-এজেন্টের ব্যবস্থার শেষ চারটে এজেন্ট (প্রধান এজেন্ট = writer.py)।

  দৃশ্য-এজেন্ট    scene_agent()  প্রতিটা কথার জন্য লিখে দেয় ছবিতে ঠিক কী দেখাতে হবে
  ছবি-আঁকা এজেন্ট draw_agent()   সেই লেখা থেকে আঁকার নির্দেশ (JSON) — কোড সেটা এঁকে ফেলে
  যাচাই-এজেন্ট    check_agent()  আঁকা ছবি দেখে কথার সঙ্গে মেলায়; না মিললে কারণসহ ফেরত
  বিচারক-এজেন্ট   judge_agent()  তৈরি ভিডিও দেখে রায় — পাশ হলে প্রকাশ, ফেল হলে Private
"""
import json

from .draw2d import kit, people, render
from .gemini import generate, parse_json

BGS_TXT, ITEMS_TXT = kit.catalog()

CAN_DRAW = f"""WHAT THE 2D CARTOON WORLD CAN DRAW (nothing else):
- The hero: a young Indian man in a red track jacket (always the same look). Other people: man (green shirt),
  woman (purple kurta), doctor (white coat), police (khaki), elder (white kurta, grey hair), child (small, yellow t-shirt).
- Poses: {", ".join(people.POSE_NAMES)}.
  (lie_float = lying on back with arms spread, floating; lie_hurt = lying hurt on the ground; crouch = squat low on
  toes with hands on ears (lightning safety); kneel = down on the knees ("drop"); cover_head = crouched, both hands
  over the head ("cover"); hold_on = crouched, one hand over the head, the other holding a table leg ("hold on");
  hold = stands holding a small item in the right hand; cover_mouth = holds a wet cloth over nose and mouth;
  crawl = crawling low on hands and knees (under smoke); touch = reaches out and touches something (door, switch);
  roll = lying and rolling on the ground (stop-drop-roll); walk/run show movement only with "move".)
- Faces: {", ".join(people.FACES)}. People can stand in water/mud up to knee, waist, chest or neck.
- Backgrounds:
{BGS_TXT}
- Objects: {ITEMS_TXT}.
- Signs on top of the picture: red cross over a wrong thing, green tick, arrow pointing at something, a label with 1-3
  Hindi words, a speech bubble, a big number, a red pulse on an injury spot, a yellow warning triangle.
- Simple motion: people/objects can move across the frame, flames flicker, water waves, rain falls, lightning flashes.
IT CANNOT DRAW: blood or wounds, people inside a vehicle, close-up body parts other than the hero, any object not in the
list. Anything missing is shown with the nearest objects plus a label."""

SPEC_HELP = """SPEC FORMAT (all positions are fractions 0-1 of the frame; 0,0 = top-left):
{
 "bg": "<one background name>", "night": false,
 "camera": "wide | medium | close",            // close = zoom in on "focus"
 "focus": [x, y],                              // where the camera looks when zooming (usually the hero's chest)
 "people": [{"who": "hero|man|woman|doctor|police|elder|child", "pose": "<pose>", "x": 0.5,
             "size": "big|medium|small", "flip": false, "face": "<optional face>",
             "depth": "none|knee|waist|chest|neck", "move": [dx, dy], "y": null}],
 "items":  [{"what": "<object>", "x": 0.75, "y": "ground | counter | 0.45", "size": "small|medium|big",
             "flip": false, "move": [dx, dy], "at": 0.0, "front": false, "in_hand": false}],
 "marks":  [{"type": "cross|tick|arrow|label|bubble|number|pulse|warn", "x": 0.5, "y": 0.45,
             "text": "Hindi 1-3 words (label/bubble/number only)", "to": [x2, y2], "at": 0.3}]
}
LAYOUT RULES:
- People stand on the ground automatically (leave y null). Use y only for lie_float in water (y 0.7-0.8).
- The top 26% of the frame is covered by the big headline and the bottom of the frame by subtitles:
  keep every mark between y 0.30 and 0.70. Keep people's x between 0.18 and 0.82 so nobody is cut off.
- Hero "big" when he is the subject; "medium" when there are 2-3 people or a big object (car, bus, train);
  "small" when an object is the subject. Don't let people and big objects overlap — spread them on x.
- items "y": "ground" for things on the floor/ground, "counter" for things on the kitchen counter (stove, pan),
  a number (0.3-0.6) for things in the air (sun, lightning, cloud_rain, phone, heart, number_112).
- To show the hero holding something: hero pose "hold" + the item with "in_hand": true.
- "move" = how far it travels during the scene (e.g. a car entering from the right: x 1.1, move [-0.55, 0]).
- "at" = when it appears (0 = at once, 0.5 = halfway), use it to reveal things in the order the narration says them.
- A WRONG action (myth) must show the wrong thing with a red cross on it. A correct step gets a green tick or label.
- Facing: people face the viewer; flip turns them to face left. Objects: flip mirrors them.
- Taking cover under a table: put the table and the person at the same x with pose cover_head / hold_on — the
  program makes the table big and puts the person under it.
- in_hand works only for small things (phone, torch, whistle, knife, watch, bottle, glass, cloth, wet_cloth,
  extinguisher, stick, rope, umbrella, bucket, helmet, life_ring, first_aid_box, ice, diya).
- NEVER put a mark on a person's head or face. Put a tick/cross/label next to the OBJECT or action it refers to.
- The big headline already shows the scene's key words — a label must NOT repeat it; use labels only to name an
  object the viewer might not recognise (1-2 words), or leave labels out.
- 1-6 items and at most 2 marks per scene. Fewer, bigger, clearer things are better than many tiny ones.
- When people move (walk/run) give them a "move" so they really travel across the frame."""

EXAMPLE = """EXAMPLE — narration "गैस की गंध आए तो सबसे पहले रेगुलेटर बंद करें" in a vertical Short:
{"bg": "kitchen", "camera": "medium", "focus": [0.5, 0.55],
 "people": [{"who": "hero", "pose": "point", "x": 0.32, "size": "big", "face": "serious"}],
 "items": [{"what": "stove", "x": 0.72, "y": "counter", "size": "medium"},
           {"what": "gas_cylinder", "x": 0.78, "y": "ground", "size": "medium"}],
 "marks": [{"type": "arrow", "x": 0.55, "y": 0.5, "to": [0.76, 0.66], "at": 0.2},
           {"type": "label", "x": 0.7, "y": 0.4, "text": "रेगुलेटर बंद", "at": 0.4}]}"""


def _orient(kind):
    return "vertical 9:16 (YouTube Short)" if kind == "short" else "horizontal 16:9 (long video)"


def scene_agent(script, kind, log=print):
    """প্রতিটা দৃশ্যের 'picture' লেখা। ফেরত: {i: picture}"""
    scenes = [{"i": i, "narration": s["narration"], "on_screen": s.get("on_screen", ""), "mark": s.get("mark", ""),
               "idea": s.get("picture_idea", "")} for i, s in enumerate(script["scenes"]) if not s.get("is_end")]
    out = {}
    for k in range(0, len(scenes), 14):
        part = scenes[k:k + 14]
        prompt = f"""You are the storyboard artist of "HELP Hindi", a Hindi survival-tips channel told with simple 2D cartoon pictures.
Frame: {_orient(kind)}. Topic: "{script.get('title', '')}".
{CAN_DRAW}

For EVERY scene below write "picture": ONE clear picture that shows EXACTLY what is being said at that moment, so that
a viewer who only sees the picture understands the same thing. Use only what the cartoon world can draw. Mention:
the background name, who is there and their pose, the key objects, and at most 2 signs (cross on a wrong thing, tick on
the right action, arrow, label with 1-3 Hindi words, bubble, number, pulse, warn). "mark": myth = this scene states a
wrong idea → show it with a red cross; tip = a correct step → show the hero DOING it.
The story should flow: keep the same place in neighbouring scenes unless the narration moves; vary the camera
(wide / medium / close) so it does not look the same every time. The first scene must grab attention: the hero is
already in the danger. Write in English, 1-3 sentences each.
Scenes: {json.dumps(part, ensure_ascii=False)}
JSON only: {{"scenes": [{{"i": 0, "picture": "..."}}]}}"""
        try:
            res, _ = generate(prompt, json_mode=True, temperature=0.6)
            for r in parse_json(res).get("scenes", []):
                try:
                    out[int(r["i"])] = str(r.get("picture", "")).strip()
                except (KeyError, TypeError, ValueError):
                    continue
        except Exception as e:
            log(f"  [দৃশ্য-এজেন্ট] ব্যর্থ: {str(e)[:120]}")
    for s in scenes:
        out.setdefault(s["i"], f"The hero in the studio explaining: {s['on_screen'] or s['narration'][:60]}")
    return out


def draw_agent(todo, kind, log=print):
    """todo: [{"i", "narration", "picture", "feedback"}] → {i: spec}"""
    out = {}
    for k in range(0, len(todo), 8):
        part = todo[k:k + 8]
        prompt = f"""You are the drawing artist of "HELP Hindi". You turn each storyboard picture into a drawing spec that a
program draws as a 2D cartoon. Frame: {_orient(kind)}.
{CAN_DRAW}

{SPEC_HELP}

{EXAMPLE}

Draw these scenes. Follow "picture" closely; if "feedback" is given, the checker rejected your last drawing for that
reason — fix exactly that. Use ONLY the names listed above.
Scenes: {json.dumps(part, ensure_ascii=False)}
JSON only: {{"scenes": [{{"i": 0, "spec": {{...}}}}]}}"""
        for attempt in (1, 2):  # উত্তর ভাঙা এলে আরেকবার
            try:
                res, _ = generate(prompt, json_mode=True, temperature=0.5)
                for r in parse_json(res).get("scenes", []):
                    try:
                        out[int(r["i"])] = r.get("spec") or {}
                    except (KeyError, TypeError, ValueError):
                        continue
                break
            except Exception as e:
                log(f"  [ছবি-আঁকা এজেন্ট] ব্যর্থ (চেষ্টা {attempt}): {str(e)[:120]}")
    return out


def check_agent(items, log=print):
    """items: [{"i", "narration", "picture", "image": jpeg bytes}] → {i: {"score", "fits", "problem", "fix"}}"""
    out = {}
    for k in range(0, len(items), 10):
        part = items[k:k + 10]
        meta = [{"image": n + 1, "scene": it["i"], "narration": it["narration"], "planned_picture": it["picture"]}
                for n, it in enumerate(part)]
        prompt = f"""You are the strict checker of a Hindi survival-tips video made of simple 2D cartoon pictures.
These {len(part)} images are the drawings, in order. For each one you get the Hindi narration heard while it is on
screen and the planned picture. Simple cartoon style is fine. Judge:
1. Does the drawing show what the narration says (same place, same situation, the key object/action is visible)?
   Look at the BODY POSE carefully: if the narration says kneel / sit / crouch / lie / go under / hold, that pose must
   be clearly visible; if it names an object (table, door, stairs, phone…), the object must be clearly recognisable.
   A final judge will reject the video for any such mismatch, so do not pass a drawing you are unsure about.
2. Is it safe and correct (a wrong action is crossed out, never shown as if right)?
3. Is it readable (nobody cut off, things not piled on top of each other, nothing important tiny or hidden)?
Score 1-5 (5 = perfect match). Be strict but fair: 4 or 5 means a viewer would understand the narration from the picture.
For every image with score below 4, write "problem" (short, Bengali) and "fix" (short English instruction to the
artist saying exactly what to change: which objects/poses/positions).
Items: {json.dumps(meta, ensure_ascii=False)}
JSON only: {{"images": [{{"image": 1, "score": 5, "problem": "", "fix": ""}}]}}"""
        try:
            res, _ = generate(prompt, json_mode=True, temperature=0.1, images=[it["image"] for it in part])
            for r in parse_json(res).get("images", []):
                try:
                    n = int(r["image"]) - 1
                    sc = int(r.get("score", 0))
                except (KeyError, TypeError, ValueError):
                    continue
                if 0 <= n < len(part):
                    out[part[n]["i"]] = {"score": sc, "fits": sc >= 4, "problem": str(r.get("problem", "")),
                                         "fix": str(r.get("fix", ""))}
        except Exception as e:
            log(f"  [যাচাই-এজেন্ট] ব্যর্থ: {str(e)[:120]}")
    return out


def draw_and_check(script, pictures, kind, W, H, rounds=3, log=print, only=None, feedback=None):
    """আঁকা → দেখা → না মিললে আবার আঁকা (সর্বোচ্চ rounds বার)। ফেরত: (specs {i: spec}, খাতা)
    only/feedback: শুধু এই দৃশ্যগুলো, এই কারণ জানিয়ে (বিচারক ফেরত পাঠালে)"""
    idx = [i for i, s in enumerate(script["scenes"]) if not s.get("is_end") and (only is None or i in only)]
    best, best_score, report = {}, {}, {}
    fb = feedback or {}
    todo = [{"i": i, "narration": script["scenes"][i]["narration"], "picture": pictures.get(i, ""),
             "feedback": fb.get(i, "")} for i in idx]
    for rnd in range(1, rounds + 1):
        if not todo:
            break
        drawn = draw_agent(todo, kind, log)
        items = []
        for t in todo:
            i = t["i"]
            spec, warn = render.sanitize(drawn.get(i, {}), vertical=H > W,
                                         headline=script["scenes"][i].get("on_screen", ""))
            if warn:
                log(f"  [আঁকা] দৃশ্য {i + 1}: " + "; ".join(warn))
            dur = script["scenes"][i].get("dur", 4.0)
            try:
                img = render.still(spec, W, H, dur, small=480)
            except Exception as e:
                log(f"  [আঁকা] দৃশ্য {i + 1}: ছবি তৈরি ব্যর্থ ({str(e)[:80]})")
                continue
            items.append({"i": i, "narration": t["narration"], "picture": t["picture"], "image": img, "spec": spec})
        verdicts = check_agent(items, log)
        nxt = []
        for it in items:
            i = it["i"]
            v = verdicts.get(i)
            if v is None:  # যাচাই করা যায়নি — এই আঁকাই রাখা
                v = {"score": 3, "fits": True, "problem": "যাচাই হয়নি", "fix": ""}
            if v["score"] > best_score.get(i, -1):
                best[i], best_score[i] = it["spec"], v["score"]
            report[i] = {"round": rnd, **v}
            if not v["fits"]:
                log(f"  [যাচাই] দৃশ্য {i + 1} (রাউন্ড {rnd}, {v['score']}/5): {v['problem']} → ফেরত")
                nxt.append({"i": i, "narration": it["narration"], "picture": it["picture"],
                            "feedback": f"{v['problem']} | FIX: {v['fix']}"})
        ok = len(items) - len(nxt)
        log(f"  রাউন্ড {rnd}: {ok}/{len(items)} দৃশ্য মিলেছে")
        todo = nxt
    for i in idx:  # কিছুই আঁকা না গেলে নিরাপদ ছবি
        if i not in best:
            best[i], _ = render.sanitize({"bg": "studio", "people": [{"who": "hero", "pose": "explain", "x": 0.5}]}, H > W)
            best_score[i] = 0
            report[i] = {"round": 0, "score": 0, "fits": False, "problem": "আঁকা যায়নি — বোঝানোর ছবি", "fix": ""}
    return best, report


def judge_agent(script, frames, info, check_report, log=print):
    """frames: [(scene_index, jpeg bytes)] — তৈরি ভিডিও থেকে নেওয়া (সাবটাইটেলসহ)। ফেরত: রায় dict"""
    meta = [{"image": n + 1, "scene": i, "narration": script["scenes"][i]["narration"]} for n, (i, _) in enumerate(frames)]
    low = {i: r for i, r in check_report.items() if not r.get("fits")}
    prompt = f"""You are the final judge of a Hindi survival-tips YouTube video (2D cartoon pictures + Hindi voice) before it is
published to the public. These {len(frames)} images are frames taken from the finished video, one per scene, in order,
with the subtitles burned in. Also given: the narration of each scene, the title and the description.
Title: {info.get('title', '')}
Description (start): {info.get('description', '')[:600]}
Scenes: {json.dumps(meta, ensure_ascii=False)}
Scenes the checker could not fully match: {json.dumps(low, ensure_ascii=False)}
Judge the whole video:
1. Do the pictures match the words throughout (a viewer understands the story from the pictures)?
2. Is every safety step correct and responsible (no harmful advice, wrong actions are clearly marked wrong, 112 is mentioned)?
   The red cross / green tick icon beside the headline must agree with the headline words — a red cross next to a
   correct action (or a tick next to a wrong one) is a safety problem; name that scene in bad_scenes.
3. Is it watchable (clear pictures, readable text, nothing broken or empty)?
4. Are the title and description honest about what the video says?
Give a score 0-10. Verdict "pass" only if score >= 7 AND there is no safety problem; otherwise "fail".
"bad_scenes" = the "scene" numbers of the scenes whose picture is wrong or broken.
JSON only: {{"verdict": "pass|fail", "score": 0, "reasons": ["short Bengali points"], "bad_scenes": [0]}}"""
    try:
        res, _ = generate(prompt, json_mode=True, temperature=0.1, images=[f for _, f in frames])
        j = parse_json(res)
        score = int(j.get("score", 0))
        verdict = "pass" if (str(j.get("verdict", "")).lower() == "pass" and score >= 7) else "fail"
        return {"verdict": verdict, "score": score, "reasons": [str(x) for x in j.get("reasons", [])][:8],
                "bad_scenes": j.get("bad_scenes", [])}
    except Exception as e:
        log(f"  [বিচারক] রায় দেওয়া যায়নি: {str(e)[:120]}")
        return {"verdict": "unknown", "score": None, "reasons": [f"বিচারক কাজ করেনি: {str(e)[:100]}"], "bad_scenes": []}
