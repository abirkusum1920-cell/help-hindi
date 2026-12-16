"""HELP Hindi — সাধারণ সেটিংস।
চ্যানেলের সব কন্টেন্ট হিন্দিতে; মালিকের জন্য লগ/বার্তা বাংলায়।"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
OUT = ROOT / "out"
STATE = ROOT / "state"

CHANNEL_NAME = "HELP Hindi"
CHANNEL_HANDLE = "@HelpHindiTips"
CHANNEL_ID = "UC_zbWrnEpF9cg_PUX7F2Sgw"
LANG = "hi"
# ছবির ধরন: "2d" = কোড দিয়ে আঁকা কার্টুন (৫-এজেন্ট), "3d" = পুরোনো Blender ব্যবস্থা
VISUAL = os.environ.get("VISUAL", "2d").strip() or "2d"

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
# দ্রুত মডেল আগে (পরীক্ষায় flash-latest কখনো খুব ধীর ছিল)
GEMINI_MODELS = [m.strip() for m in os.environ.get(
    "GEMINI_MODELS", "gemini-3.5-flash,gemini-flash-latest,gemini-3.5-flash-lite,gemini-flash-lite-latest").split(",")
    if m.strip()]

MALE_VOICE = os.environ.get("MALE_VOICE", "Charon").strip() or "Charon"
VOICES = {
    "male": [("gemini", MALE_VOICE), ("edge", "hi-IN-MadhurNeural")],
    "female": [("gemini", "Kore"), ("edge", "hi-IN-SwaraNeural")],
}

FPS = 24
FORMATS = {
    # Short: খাড়া ৯:১৬, ৩৫–৫৫ সেকেন্ড
    "short": {"w": 1080, "h": 1920, "min_sec": 35, "max_sec": 55, "scenes": "5 से 7",
              "words": "55 से 80 (अंत में शेयर करने और फ़ॉलो करने की दो लाइनें अपने-आप जुड़ेंगी — उन्हें मत लिखो)"},
    # বড় ভিডিও: চওড়া ১৬:৯, ৫–১০ মিনিট
    "long": {"w": 1920, "h": 1080, "min_sec": 300, "max_sec": 600, "scenes": "30 से 42",
             "words": "1100 से 1500 (हिंदी कथन लगभग 3 शब्द प्रति सेकंड बोला जाता है — 5 मिनट के लिए कम से कम 1000 शब्द ज़रूरी)"},
}

# সপ্তাহের ছক (ভারতীয় সময়): দিনে একটাই ভিডিও, সন্ধ্যা ৭টায়
# Python weekday: সোম=0 … রবি=6
WEEK_PLAN = {0: "short", 1: "long", 2: "short", 3: "long", 4: "short", 5: "long", 6: "long"}

# বিষয়ের ভাগ — পালা করে আসবে
CATEGORIES = {
    "nature": "प्राकृतिक आपदा — बाढ़, भूकंप, आकाशीय बिजली, दलदल/क्विकसैंड, लू, आंधी-तूफ़ान, भूस्खलन",
    "home": "घर के खतरे — आग, गैस लीक, बिजली का करंट, प्रेशर कुकर, बंद कमरे में धुआं",
    "road": "सड़क और सफ़र — सड़क हादसा, ट्रेन/बस में खतरा, गाड़ी पानी में गिरना, ब्रेक फेल",
    "firstaid": "प्राथमिक उपचार — गले में कुछ अटकना, जलना, खून बहना, बेहोशी, हार्ट अटैक के संकेत (सिर्फ़ प्रमाणित कदम)",
    "water": "पानी के खतरे — डूबना, तेज़ बहाव, कुएं/तालाब, समुद्र की लहरें (रिप करंट)",
    "animals": "जानवरों से खतरा — सांप, कुत्ते का काटना, मधुमक्खी के झुंड, बंदर, जंगली जानवर",
    "city": "शहर के खतरे — लिफ्ट में फंसना, भगदड़, ऊंची इमारत में आग, बिजली गुल",
    "movie": "फ़िल्मी झूठ बनाम सच — फ़िल्मों में दिखाए गए गलत तरीके और असली सही तरीका",
}

TRUSTED_SOURCES = ("WHO, Indian Red Cross Society, IFRC, NDMA (भारत का राष्ट्रीय आपदा प्रबंधन प्राधिकरण), "
                   "American Red Cross, St John Ambulance, Mayo Clinic, NHS, CDC, US National Weather Service, "
                   "NOAA, USGS, Britannica, AIIMS/सरकारी स्वास्थ्य विभाग")

EMERGENCY_LINE = "असली खतरे में सबसे पहले 112 पर कॉल करें।"

# हर वीडियो के अंत में (मालिक का नियम, 16 दिसंबर 2026) — कोड खुद जोड़ता है
SHARE_LINE = ("यह जानकारी सच में बहुत ज़रूरी है — इसे अपने पड़ोसियों, दोस्तों और रिश्तेदारों के साथ ज़रूर शेयर करें, "
              "ताकि वे भी मुसीबत से सुरक्षित रह सकें।")
FOLLOW_LINE = "ऐसे ही मुसीबत से बचने के और ज़रूरी तरीके जानने के लिए हमें फॉलो करें"
