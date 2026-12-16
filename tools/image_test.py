"""Gemini দিয়ে 2D ছবি আঁকা যায় কি না পরীক্ষা (ফ্রি কোটায়)। ফল: img-test/*.png, img-test/result.json"""
import base64
import json
import os
from pathlib import Path

import requests

KEY = os.environ["GEMINI_API_KEY"]
API = "https://generativelanguage.googleapis.com/v1beta"
OUT = Path("img-test")
OUT.mkdir(exist_ok=True)
STYLE = ("Clean flat 2D vector illustration, educational safety-video style, soft shading, simple background. "
         "The main character: a young Indian man (about 28), short black hair, wearing a RED track jacket with white "
         "stripes on the sleeves, black trousers, white sneakers. Vertical 9:16 frame. No text, no letters, no logos.")
SCENES = {
    "1_chest_pain": "The man suddenly feels heart-attack chest pain at home: one hand pressed on the centre of his "
                    "chest, face in pain, sweating, slightly bent forward, living room behind him.",
    "2_sit_rest": "The same man now sits on the floor leaning his back against a wall with knees bent up "
                  "(half-sitting W position), resting calmly, one hand on chest; living room.",
    "3_call_112": "A worried woman in a yellow saree kneels beside the man (who sits leaning against the wall) and "
                  "talks on her mobile phone held to her ear, calling for emergency help.",
}
res = {"models": [], "tried": [], "made": []}
r = requests.get(f"{API}/models", params={"key": KEY, "pageSize": 200}, timeout=60)
models = [m["name"].split("/")[-1] for m in r.json().get("models", [])]
img_models = [m for m in models if "image" in m.lower() or "imagen" in m.lower()]
res["models"] = img_models
order = sorted(img_models, key=lambda m: (0 if "flash" in m else 1, m))
working = None
for m in order:
    if "imagen" in m:
        continue
    body = {"contents": [{"parts": [{"text": STYLE + " Scene: " + SCENES["1_chest_pain"]}]}],
            "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}}
    rr = requests.post(f"{API}/models/{m}:generateContent", params={"key": KEY}, json=body, timeout=180)
    entry = {"model": m, "status": rr.status_code}
    if rr.status_code == 200:
        parts = rr.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
        imgs = [p for p in parts if "inlineData" in p or "inline_data" in p]
        if imgs:
            d = imgs[0].get("inlineData") or imgs[0].get("inline_data")
            (OUT / f"1_chest_pain__{m}.png").write_bytes(base64.b64decode(d["data"]))
            res["made"].append(f"1_chest_pain__{m}.png")
            working = m
            res["tried"].append(entry)
            break
        entry["note"] = "ছবি আসেনি"
    else:
        entry["error"] = rr.text[:300]
    res["tried"].append(entry)
if working:
    for name in ("2_sit_rest", "3_call_112"):
        body = {"contents": [{"parts": [{"text": STYLE + " Scene: " + SCENES[name]}]}],
                "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}}
        rr = requests.post(f"{API}/models/{working}:generateContent", params={"key": KEY}, json=body, timeout=180)
        if rr.status_code == 200:
            parts = rr.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            for p in parts:
                d = p.get("inlineData") or p.get("inline_data")
                if d:
                    (OUT / f"{name}__{working}.png").write_bytes(base64.b64decode(d["data"]))
                    res["made"].append(f"{name}__{working}.png")
                    break
        else:
            res["tried"].append({"model": working, "scene": name, "status": rr.status_code, "error": rr.text[:300]})
(OUT / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1))
