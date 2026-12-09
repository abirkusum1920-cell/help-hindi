"""HELP Hindi — 3D দৃশ্য রেন্ডারার (Blender 4.2, EEVEE)।

একটা "শট" (দৃশ্য) বানিয়ে তার কিছু ফ্রেম PNG হিসেবে রেন্ডার করে, আর প্রতিটা ফ্রেমে
শরীরের অংশগুলো পর্দার কোথায় আছে (লেবেলের তীর আঁকার জন্য) JSON-এ লিখে রাখে।

চালানো:
  blender -b -P scene.py -- <rocketbox_dir> <shot.json> <out_dir> <first_frame> <last_frame>

shot.json:
{
 "res": [720, 1280], "fps": 24, "frames": 96, "seed": 3,
 "set": "quicksand" | "beach" | "flood" | "river" | "room" | "kitchen" | "road" | "forest" | "field" |
        "city" | "studio" | "night_road" | "storm_field",
 "hero": {"char": "Male_Adult_10", "anim": "nervous", "sink": [0.85, 0.85], "lean": [0, 0],
          "pos": [0, 0], "turn": 0, "walk": false},
 "extra": [{"char": "Female_Adult_05", "anim": "phone", "pos": [1.2, 1.5], "turn": -30}],
 "props": ["rope", "stick", "car", "gas_cylinder", "fire", "rocks", "tree", "sign_danger", "phone_hand"],
 "effects": ["rain", "lightning", "smoke", "fire_glow", "night", "water_rise"],
 "camera": {"shot": "medium", "move": "push_in", "side": 0},
 "labels": [{"bone": "waist"}]
}
"""
import bpy
import numpy as np
import json
import math
import os
import random
import sys

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
RB, SHOT_PATH, OUT = argv[0], argv[1], argv[2]
F0, F1 = int(argv[3]), int(argv[4])
STEP = int(argv[5]) if len(argv) > 5 else 1
SHOT = json.load(open(SHOT_PATH, encoding="utf-8"))
os.makedirs(OUT, exist_ok=True)
random.seed(SHOT.get("seed", 1))

ANIM_DIRS = ["all_animations_max_motextr_static", "all_animations_max_motextr_xy", "all_animations_max_motextr_xyz"]
# সহজ নাম → Rocketbox অ্যানিমেশন (পুরুষ m_, নারী f_)
ANIMS = {
    "idle": "idle_neutral_01", "nervous": "idle_nervous_01", "scared": "idle_nervous_02",
    "look_around": "idle_look_around_01", "talk": "gestic_talk_neutral_01", "talk_excited": "gestic_talk_excited_01",
    "explain": "gestic_talk_neutral_02", "point_left": "gestic_presentation_left_01",
    "point_right": "gestic_presentation_right_01", "phone": "cell_phone_talk_01", "crouch": "crouch_idle",
    "crouch_down": "crouch_in", "walk": "walk_neutral_01", "walk_slow": "walk_slow_01", "run": "run_neutral_01",
    "run_fast": "run_fast_01", "limp": "walk_injured", "cough": "idle_cough_01", "cheer": "cheer_01",
    "wave": "wave_01", "shrug": "gestic_shrug_01", "no": "gestic_listen_deny_01", "yes": "gestic_listen_accept_01",
    "think": "gestic_thoughtful_01", "scratch_head": "idle_scratch_head_01", "arms_out": "idle_stretch_arms_01",
    "shake_arms": "idle_shake_arms_01", "angry": "idle_angry_01", "sit": "sit_chair_idle_neutral_01",
    "sit_nervous": "sit_chair_idle_nervous_01", "drink": "drink_drinking", "yawn": "idle_yawn_01",
    "breathe": "idle_breathe_01", "knock": "knock_door", "listen": "gestic_listen_neutral_01",
}
BONES = {
    "head": "Bip01 Head", "neck": "Bip01 Neck", "chest": "Bip01 Spine2", "waist": "Bip01 Pelvis",
    "hip": "Bip01 Pelvis", "stomach": "Bip01 Spine", "back": "Bip01 Spine1", "left_hand": "Bip01 L Hand",
    "right_hand": "Bip01 R Hand", "hand": "Bip01 R Hand", "left_arm": "Bip01 L UpperArm",
    "right_arm": "Bip01 R UpperArm", "arm": "Bip01 R Forearm", "left_knee": "Bip01 L Calf",
    "right_knee": "Bip01 R Calf", "knee": "Bip01 L Calf", "leg": "Bip01 L Thigh", "left_foot": "Bip01 L Foot",
    "right_foot": "Bip01 R Foot", "foot": "Bip01 R Foot", "shoulder": "Bip01 R UpperArm",
}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
FPS = SHOT.get("fps", 24)
NF = SHOT.get("frames", 96)
scene.frame_start, scene.frame_end = 1, NF


# ------------------------------------------------------------------ সাধারণ সাহায্য
def mat(name, color, rough=0.8, metal=0.0, emit=None, emit_strength=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        m.blend_method = "BLEND"
    return m


def noise_mat(name, c1, c2, scale=30, rough=0.9, bump=0.25):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = 6
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].color = (*c1, 1)
    r.color_ramp.elements[1].color = (*c2, 1)
    nt.links.new(n.outputs["Fac"], r.inputs["Fac"])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    if bump:
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        nt.links.new(n.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def add(prim, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), material=None, **kw):
    getattr(bpy.ops.mesh, f"primitive_{prim}_add")(location=loc, rotation=rot, **kw)
    o = bpy.context.object
    o.scale = scale
    if material:
        o.data.materials.append(material)
    return o


def ground(material, size=200):
    return add("plane", (0, 0, 0), material=material, size=size)


def sky(top=None, bottom=None, strength=0.38, elev=40, dust=0.4, mixf=0.75):
    """বাস্তবের মতো আকাশ (Nishita)। ঝড়ের দিনে কম আলো।"""
    w = bpy.data.worlds.new("sky")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    sk = nt.nodes.new("ShaderNodeTexSky")
    sk.sky_type = "NISHITA"
    sk.sun_elevation = math.radians(elev)
    sk.sun_rotation = math.radians(200)
    sk.dust_density = dust
    sk.air_density = 1.0
    nt.links.new(sk.outputs["Color"], nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value = strength
    if top is not None:  # রং মেশানো (ঝড়/রাত)
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["Factor"].default_value = 1 - mixf  # ০ = শুধু নিজের রং (A), ১ = শুধু আসল আকাশ (B)
        mix.inputs[6].default_value = (*top, 1)
        nt.links.new(sk.outputs["Color"], mix.inputs[7])
        nt.links.new(mix.outputs[2], nt.nodes["Background"].inputs["Color"])
    return w


def sun(energy=3.0, elev=50, az=30, color=(1, 0.97, 0.9)):
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(90 - elev), 0, math.radians(az)))
    L = bpy.context.object
    L.data.energy = energy
    L.data.color = color
    L.data.angle = math.radians(3)
    return L


def point(loc, energy=500, color=(1, 1, 1), radius=0.3):
    bpy.ops.object.light_add(type="POINT", location=loc)
    L = bpy.context.object
    L.data.energy = energy
    L.data.color = color
    L.data.shadow_soft_size = radius
    return L


def tree(x, y, h=None):
    h = h or random.uniform(3.5, 6)
    add("cylinder", (x, y, h / 2), (0.15, 0.15, h / 2), material=mat("bark", (0.25, 0.16, 0.08)), vertices=8)
    add("ico_sphere", (x, y, h + 0.5), (1.6, 1.6, 1.8),
        material=mat("leaf", (0.12 + random.uniform(-0.03, 0.03), 0.32, 0.1)), subdivisions=2)


def house(x, y, w=4, d=4, h=3, color=(0.8, 0.7, 0.55)):
    add("cube", (x, y, h / 2), (w / 2, d / 2, h / 2), material=mat("wall", color))
    add("cube", (x, y, h + 0.25), (w / 2 + 0.2, d / 2 + 0.2, 0.25), material=mat("roof", (0.5, 0.2, 0.15)))


def water(z, color=(0.03, 0.12, 0.16), size=200, muddy=False):
    c = (0.16, 0.11, 0.05) if muddy else color
    m = bpy.data.materials.new("water")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value = 0.18
    b.inputs["Specular IOR Level"].default_value = 0.25
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 6
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.15
    nt.links.new(n.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return add("plane", (0, 0, z), material=m, size=size)


# ------------------------------------------------------------------ সেট (জায়গা)
SET = SHOT.get("set", "studio")
EFFECTS = set(SHOT.get("effects", []))
PROPS = SHOT.get("props", [])
water_obj = None


def build_set():
    global water_obj
    s = SET
    if s == "quicksand":
        ground(noise_mat("sand", (0.3, 0.2, 0.1), (0.5, 0.36, 0.2), 35))
        add("circle", (0, 0, 0.004), material=noise_mat("wet", (0.13, 0.07, 0.025), (0.27, 0.15, 0.06), 6,
                                                        rough=0.55, bump=0.12), vertices=64, radius=2.4, fill_type="NGON")
        for i in range(10):  # কাদার ছোট ছোট গোল দাগ
            a = random.uniform(0, 6.28)
            r = random.uniform(1.0, 2.2)
            add("circle", (math.cos(a) * r, math.sin(a) * r, 0.006), material=mat("mudspot", (0.08, 0.04, 0.015), rough=0.4),
                vertices=16, radius=random.uniform(0.08, 0.25), fill_type="NGON")
        for i in range(14):
            a = random.uniform(0, 6.28)
            r = random.uniform(4, 14)
            add("ico_sphere", (math.cos(a) * r, math.sin(a) * r, 0.1), (random.uniform(.2, .6),) * 3,
                material=noise_mat("rock", (0.06, 0.05, 0.04), (0.15, 0.12, 0.09), 12, bump=0.3), subdivisions=2)
        for i in range(9):
            add("uv_sphere", (random.uniform(-70, 70), random.uniform(45, 90), -9), (random.uniform(18, 30), 12, 11),
                material=noise_mat("dune", (0.42, 0.29, 0.15), (0.58, 0.42, 0.24), 4, bump=0))
        sky()
        sun(2.6, 40, 25)
    elif s in ("beach", "sea"):
        ground(noise_mat("sand", (0.33, 0.24, 0.13), (0.5, 0.39, 0.23), 30))
        water_obj = water(0.0)
        water_obj.location = (0, 112, 0.02)  # সমুদ্র শুরু হয় চরিত্রের ১২ মিটার পেছনে
        sky()
        sun(3.5, 50, 20)
    elif s in ("flood", "river"):
        ground(noise_mat("mud", (0.25, 0.2, 0.13), (0.4, 0.32, 0.2), 20))
        water_obj = water(0.0, muddy=(s == "flood"))
        for x in (-8, 7, 14):
            house(x, random.uniform(8, 14), color=(0.85, 0.78, 0.6))
        for x in (-14, 18):
            tree(x, 6)
        sky((0.45, 0.5, 0.58), (0.7, 0.72, 0.75), 0.35) if s == "flood" else sky()
        sun(2.2 if s == "flood" else 3.2, 45, 25)
    elif s in ("forest", "field", "storm_field"):
        ground(noise_mat("grass", (0.13, 0.3, 0.08), (0.3, 0.45, 0.15), 25))
        if s == "forest":
            for i in range(26):
                a = random.uniform(0, 6.28)
                r = random.uniform(4, 20)
                tree(math.cos(a) * r, math.sin(a) * r + 4)
        else:
            for i in range(6):
                tree(random.uniform(-25, 25), random.uniform(12, 30))
        if s == "storm_field":
            sky((0.16, 0.18, 0.24), (0.3, 0.32, 0.38), 0.55, mixf=0.85)
            sun(2.2, 40, 20, (0.75, 0.8, 0.95))
            sun(0.9, 25, 200, (0.6, 0.65, 0.8))  # পেছন থেকে হালকা আলো — মেঘলা দিনেও মুখ দেখা যায়
        else:
            sky()
            sun(3.2, 50, 25)
    elif s in ("road", "night_road", "city"):
        ground(noise_mat("asphalt", (0.08, 0.08, 0.09), (0.18, 0.18, 0.2), 60, bump=0.1))
        for y in range(-30, 60, 4):
            add("plane", (0, y, 0.005), (0.08, 1.2, 1), material=mat("lane", (0.9, 0.9, 0.85), emit=None), size=1)
        add("cube", (-6.5, 10, 0.1), (1.5, 50, 0.1), material=mat("footpath", (0.55, 0.53, 0.5)))
        add("cube", (6.5, 10, 0.1), (1.5, 50, 0.1), material=mat("footpath", (0.55, 0.53, 0.5)))
        for i in range(8):
            for side in (-1, 1):
                h = random.uniform(6, 18)
                add("cube", (side * random.uniform(11, 14), i * 9 - 10, h / 2), (3, 3.5, h / 2),
                    material=mat("bldg", (random.uniform(.5, .8), random.uniform(.45, .7), random.uniform(.4, .65))))
        if s == "night_road":
            sky((0.01, 0.015, 0.04), (0.05, 0.06, 0.12), 0.25, mixf=1.0)
            point((0, -3, 3), 120, (0.6, 0.7, 1.0), 2.0)  # চাঁদের মতো হালকা আলো, চরিত্র যাতে দেখা যায়
            for y in range(-10, 50, 12):
                point((-5, y, 5), 800, (1, 0.8, 0.5), 0.2)
        else:
            sky()
            sun(3.0, 50, 30)
    elif s in ("room", "kitchen"):
        floor = noise_mat("floor", (0.45, 0.3, 0.18), (0.6, 0.42, 0.25), 8, rough=0.5, bump=0.05)
        ground(floor, 14)
        wall = mat("wall", (0.86, 0.82, 0.74))
        add("cube", (0, 4, 1.5), (5, 0.08, 1.5), material=wall)
        add("cube", (-5, 0, 1.5), (0.08, 4, 1.5), material=wall)
        add("cube", (5, 0, 1.5), (0.08, 4, 1.5), material=wall)
        add("cube", (2.5, 3.93, 1.6), (0.9, 0.02, 0.6), material=mat("window", (0.7, 0.85, 1.0),
                                                                          emit=(0.7, 0.85, 1.0), emit_strength=2.0))
        if s == "kitchen":
            add("cube", (-1.5, 3.4, 0.45), (2.2, 0.45, 0.45), material=mat("counter", (0.35, 0.3, 0.28), rough=0.4))
            add("cube", (-1.6, 3.4, 0.95), (0.45, 0.3, 0.05), material=mat("stove", (0.1, 0.1, 0.1), rough=0.3, metal=0.6))
        else:
            add("cube", (-3, 3, 0.4), (1.2, 0.5, 0.4), material=mat("sofa", (0.25, 0.35, 0.55)))
            add("cube", (-3, 3.4, 0.8), (1.2, 0.12, 0.4), material=mat("sofa", (0.25, 0.35, 0.55)))
        w = bpy.data.worlds.new("in")
        scene.world = w
        w.use_nodes = True
        w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.9, 0.88, 0.8, 1)
        w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.5
        point((0, 0.5, 2.8), 600, (1, 0.95, 0.85), 1.0)
        point((2.5, 3.2, 1.8), 250, (0.8, 0.9, 1.0), 0.8)
    else:  # studio — হালকা নীল পটভূমি, ব্যাখ্যার জন্য
        add("plane", (0, 0, 0), material=mat("floor", (0.1, 0.17, 0.3), rough=0.5), size=40)
        add("plane", (0, 6, 5), rot=(math.radians(90), 0, 0), material=mat("bg", (0.1, 0.2, 0.37), rough=1), size=40)
        w = bpy.data.worlds.new("st")
        scene.world = w
        w.use_nodes = True
        w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.2, 0.3, 0.45, 1)
        w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
        sun(2.5, 55, 20)
        point((-2, -2, 3), 400, (1, 0.85, 0.6), 1.5)


# ------------------------------------------------------------------ চরিত্র
def import_fbx(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path, use_anim=True)
    return [o for o in bpy.data.objects if o not in before]


def find_char_dir(name):
    for grp in ("Adults", "Professions", "Children"):
        d = f"{RB}/Assets/Avatars/{grp}/{name}"
        if os.path.isdir(d):
            return d
    raise FileNotFoundError(name)


def fix_textures(av_dir):
    files = {}
    for root, _, fs in os.walk(f"{av_dir}/Textures"):
        for f in fs:
            files[f.lower()] = os.path.join(root, f)
    for im in bpy.data.images:
        base = os.path.basename(im.filepath.replace("\\", "/")).lower()
        if base in files and not os.path.exists(bpy.path.abspath(im.filepath)):
            im.filepath = files[base]
            im.reload()
    for m in bpy.data.materials:
        if "opacity" in m.name.lower():
            m.blend_method = "HASHED"


def skin_tint(meshes, rgb=(0.8, 0.64, 0.52)):
    """ভারতীয় গায়ের রঙের কাছাকাছি করতে মুখ/শরীরের ছবিতে হালকা বাদামি গুণ"""
    done = set()
    for o in meshes:
        for m in o.data.materials:
            if not m or m.name in done or not m.use_nodes or "opacity" in m.name.lower():
                continue
            done.add(m.name)
            nt = m.node_tree
            b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not b or not b.inputs["Base Color"].links:
                continue
            src = b.inputs["Base Color"].links[0].from_socket
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            nt.links.new(src, mix.inputs[6])
            # মুখে পুরো, শরীরের ছবিতে (জামা-সহ) হালকা — জামার লাল রং যাতে না মরে
            k = 1.0 if "head" in m.name.lower() else 0.45
            mix.inputs[7].default_value = (*(1 - k * (1 - c) for c in rgb), 1)
            nt.links.new(mix.outputs[2], b.inputs["Base Color"])


def attach_phone(arm):
    pb = arm.pose.bones.get("Bip01 R Hand")
    if not pb:
        return
    bpy.context.view_layer.update()
    wpos = arm.matrix_world @ pb.tail
    ph = add("cube", (0, 0, 0), material=mat("phone", (0.02, 0.02, 0.025), rough=0.25, metal=0.3), size=1)
    ph.parent = arm
    ph.parent_type = "BONE"
    ph.parent_bone = pb.name
    ph.matrix_world = Matrix.Translation(wpos) @ Matrix.Diagonal((0.075, 0.012, 0.15, 1))


def find_anim(prefix, key):
    base = ANIMS.get(key, key)
    for d in ANIM_DIRS:
        p = f"{RB}/Assets/Animations/{d}/{prefix}_{base}.max.fbx"
        if os.path.exists(p):
            return p
    # নারী অ্যানিমেশন না থাকলে পুরুষেরটা
    if prefix == "f":
        return find_anim("m", key)
    return None


def load_anim_rig(key, female=False):
    """অ্যানিমেশনের নিজের কঙ্কাল আনা (লুকোনো থাকবে) — দৃশ্যমান চরিত্র এর হাড় নকল করবে।"""
    path = find_anim("f" if female else "m", key) or find_anim("m", "idle")
    aobjs = import_fbx(path)
    aarm = next((o for o in aobjs if o.type == "ARMATURE"), None)
    for o in aobjs:
        if o is not aarm:
            bpy.data.objects.remove(o, do_unlink=True)
    act = aarm.animation_data.action if aarm and aarm.animation_data else None
    if act:
        for fc in list(act.fcurves):
            if not fc.data_path.startswith("pose.bones"):
                act.fcurves.remove(fc)  # বস্তুর নিজের সরে যাওয়া বাদ — জায়গা আমরা ঠিক করি
            elif fc.data_path == 'pose.bones["Bip01 Pelvis"].location' and fc.array_index in (0, 1):
                # হাঁটা/দৌড়ে সামনে এগোনো বন্ধ — শুধু ওঠা-নামা থাকে
                kp = fc.keyframe_points
                if len(kp) > 1:
                    v0 = kp[0].co[1]
                    for k in kp:
                        k.co[1] = v0
                        k.handle_left[1] = v0
                        k.handle_right[1] = v0
        # ছোট অ্যানিমেশন ঘুরে ঘুরে চলবে
        aarm.animation_data.action = None
        tr = aarm.animation_data.nla_tracks.new()
        st = tr.strips.new("a", int(act.frame_range[0]), act)
        st.repeat = max(1.0, (NF + 60) / max(1.0, act.frame_range[1] - act.frame_range[0]))
        st.frame_start = act.frame_range[0] - random.randint(0, 20)
    aarm.hide_render = True
    aarm.hide_viewport = False
    return aarm


def drive_from(arm, aarm):
    """প্রতিটা হাড়কে অ্যানিমেশন-কঙ্কালের একই নামের হাড়ের মতো ঘোরানো (বিশ্ব-স্থানে)।
    এতে দুই ফাইলের বিশ্রাম-ভঙ্গি (T/A) আলাদা হলেও নড়াচড়া ঠিক থাকে।"""
    n = 0
    for pb in arm.pose.bones:
        if pb.name not in aarm.pose.bones:
            continue
        c = pb.constraints.new("COPY_ROTATION")
        c.target = aarm
        c.subtarget = pb.name
        c.target_space = "WORLD"
        c.owner_space = "WORLD"
        n += 1
        if pb.name == "Bip01 Pelvis":
            c2 = pb.constraints.new("COPY_LOCATION")
            c2.target = aarm
            c2.subtarget = pb.name
            c2.target_space = "WORLD"
            c2.owner_space = "WORLD"
    return n


def add_character(spec, hero=False):
    name = spec.get("char", "Male_Adult_10")
    female = name.startswith("Female") or "_Female_" in name
    d = find_char_dir(name)
    rig = bpy.data.objects.new(f"rig_{name}", None)
    scene.collection.objects.link(rig)
    objs = import_fbx(f"{d}/Export/{name}.fbx")
    arm = next(o for o in objs if o.type == "ARMATURE")
    meshes = [o for o in objs if o.type == "MESH"]
    for o in objs:
        if o.type == "EMPTY":
            o.hide_render = True
    fix_textures(d)
    if hero and SHOT.get("skin_tint", True):
        skin_tint(meshes)
    aarm = load_anim_rig(spec.get("anim", "idle"), female)
    # দুটো কঙ্কালই একই মাপে, একই জায়গায়
    aarm.scale = arm.scale
    aarm.location = arm.location
    aarm.rotation_euler = arm.rotation_euler
    drive_from(arm, aarm)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()

    def zrange():
        dg2 = bpy.context.evaluated_depsgraph_get()
        zs = []
        for m in meshes:
            me = m.evaluated_get(dg2)
            mesh = me.to_mesh()
            n = len(mesh.vertices)
            co = np.empty(n * 3, dtype=np.float32)
            mesh.vertices.foreach_get("co", co)
            me.to_mesh_clear()
            co = co.reshape(-1, 3)[::7]
            mw = np.array(m.matrix_world)
            z = co @ mw[2, :3] + mw[2, 3]
            zs += [float(z.min()), float(z.max())]
        return min(zs), max(zs)

    # উচ্চতা ঠিক করা (দাঁড়ানো ভঙ্গিতে মাপা যায় না, তাই বিশ্রাম-ভঙ্গির মাপ)
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    lo, hi = zrange()
    arm.data.pose_position = "POSE"
    sc = spec.get("height", 1.6 if female else 1.72) / max(0.1, hi - lo)
    for o in (arm, aarm):
        o.scale = tuple(v * sc for v in o.scale)
        o.location = tuple(v * sc for v in o.location)
        o.parent = rig
    bpy.context.view_layer.update()
    # পা মাটিতে: প্রথম ফ্রেমে সবচেয়ে নিচের বিন্দু ০-তে (বসা/হামাগুড়ি হলেও)
    lo, hi = zrange()
    for o in (arm, aarm):
        o.location.z -= lo
    x, y = spec.get("pos", [0, 0])
    turn = math.radians(spec.get("turn", 0))
    sink = spec.get("sink", [0, 0])
    lean = spec.get("lean", [0, 0])  # ০ = সোজা, ১ = পুরো চিত হয়ে শোয়া
    hp = 0.95 * (spec.get("height", 1.6 if female else 1.72) / 1.72)  # কোমরের উচ্চতা
    for f, sv, lv in ((1, sink[0], lean[0]), (NF, sink[1], lean[1])):
        if lv > 0.25 and SET in ("quicksand", "flood", "river", "beach"):
            # হেলে শুয়ে থাকলে কোমর কাদা/জলের ওপরে ভাসতে পারে না — কোমর থাকে প্রায় সমতলে
            sv = max(sv, hp + 0.05)  # কোমর সামান্য নিচে, পা পুরো কাদার তলায়; বুক-মাথা-হাত ওপরে
        th = math.radians(80 * lv)
        # কোমরকে কেন্দ্র করে পেছনে হেলানো (পা থেকে নয়), যাতে কোমর একই জায়গায় থাকে
        dy, dz = -hp * math.sin(th), (hp - sv) - hp * math.cos(th)
        rig.location = (x + math.sin(turn) * dy * -1, y + math.cos(turn) * dy, dz)
        rig.rotation_euler = (-th, 0, turn)
        rig.keyframe_insert("location", frame=f)
        rig.keyframe_insert("rotation_euler", frame=f)
    for fc in rig.animation_data.action.fcurves:
        for k in fc.keyframe_points:
            k.interpolation = "SINE"
            k.easing = "EASE_IN_OUT"
    if spec.get("anim") == "phone":
        scene.frame_set(1)
        attach_phone(arm)
    return rig, arm


# ------------------------------------------------------------------ জিনিসপত্র ও প্রভাব
def build_props(hero_rig):
    hx, hy = hero_rig.location.x, hero_rig.location.y
    for p in PROPS:
        if p == "rope":
            add("cylinder", (hx + 1.2, hy - 0.6, 0.03), (0.025, 0.025, 1.2), rot=(0, math.radians(90), math.radians(30)),
                material=mat("rope", (0.75, 0.62, 0.35)), vertices=8)
        elif p == "stick":
            add("cylinder", (hx + 0.9, hy - 0.3, 0.05), (0.03, 0.03, 0.9), rot=(0, math.radians(88), math.radians(-20)),
                material=mat("stick", (0.38, 0.25, 0.12)), vertices=8)
        elif p == "car":
            add("cube", (hx + 3, hy + 4, 0.6), (0.9, 2.0, 0.45), material=mat("car", (0.7, 0.08, 0.06), rough=0.3, metal=0.4))
            add("cube", (hx + 3, hy + 4.1, 1.25), (0.8, 1.0, 0.35), material=mat("glass", (0.1, 0.15, 0.2), rough=0.1))
        elif p == "gas_cylinder":
            add("cylinder", (hx - 1.2, hy + 1.0, 0.45), (0.2, 0.2, 0.45), material=mat("gas", (0.75, 0.05, 0.05), rough=0.35))
        elif p == "rocks":
            for i in range(6):
                add("ico_sphere", (hx + random.uniform(-3, 3), hy + random.uniform(1, 4), 0.15), (0.3,) * 3,
                    material=noise_mat("rock", (0.06, 0.05, 0.04), (0.15, 0.12, 0.09), 12, bump=0.3), subdivisions=2)
        elif p == "tree":
            tree(hx + 2.5, hy + 2.0, 5)
        elif p == "sign_danger":
            add("cylinder", (hx - 2, hy + 1.5, 0.9), (0.04, 0.04, 0.9), material=mat("pole", (0.3, 0.2, 0.1)), vertices=8)
            add("cube", (hx - 2, hy + 1.45, 1.75), (0.5, 0.03, 0.35), material=mat("sign", (0.9, 0.1, 0.08),
                                                                                     emit=(0.9, 0.1, 0.08), emit_strength=0.3))
    if "fire" in PROPS or "fire_glow" in EFFECTS:
        L = point((hx - 1.5, hy + 1.5, 0.8), 900, (1.0, 0.45, 0.1), 0.5)
        for f in range(1, NF + 1, 3):
            L.data.energy = random.uniform(500, 1300)
            L.data.keyframe_insert("energy", frame=f)
        if "fire" in PROPS:
            for i in range(5):
                add("cone", (hx - 1.5 + random.uniform(-.3, .3), hy + 1.5 + random.uniform(-.3, .3), 0.4),
                    (0.25, 0.25, random.uniform(0.4, 0.8)),
                    material=mat("flame", (1, 0.25, 0.0), emit=(1, 0.22, 0.0), emit_strength=1.2), vertices=8)
    if "lightning" in EFFECTS:
        L = sun(0, 70, 10, (0.85, 0.9, 1.0))
        for f, e in ((1, 0), (int(NF * .3), 0), (int(NF * .3) + 1, 25), (int(NF * .3) + 3, 0),
                     (int(NF * .3) + 5, 18), (int(NF * .3) + 7, 0)):
            L.data.energy = e
            L.data.keyframe_insert("energy", frame=f)
    if "water_rise" in EFFECTS and water_obj:
        water_obj.location.z = 0.05
        water_obj.keyframe_insert("location", frame=1)
        water_obj.location.z = SHOT.get("water_to", 0.9)
        water_obj.keyframe_insert("location", frame=NF)
    elif water_obj is not None and SHOT.get("water_level") is not None:
        water_obj.location.z = SHOT["water_level"]
    if "rain" in EFFECTS:
        # বৃষ্টি: পাতলা লম্বা স্বচ্ছ রেখা — হালকা, সস্তা
        rm = mat("rain", (0.8, 0.85, 0.95), rough=0.1, alpha=0.35)
        for i in range(260):
            o = add("cylinder", (hx + random.uniform(-6, 6), hy + random.uniform(-4, 8), random.uniform(0.3, 6)),
                    (0.006, 0.006, 0.25), material=rm, vertices=4)
            z0 = o.location.z
            o.location.z = z0 + 6
            o.keyframe_insert("location", frame=1)
            o.location.z = z0 - 6 * 6
            o.keyframe_insert("location", frame=NF)
            for fc in o.animation_data.action.fcurves:
                for k in fc.keyframe_points:
                    k.interpolation = "LINEAR"
                fc.modifiers.new("CYCLES")


# ------------------------------------------------------------------ ক্যামেরা
def build_camera(hero_rig, hero_arm):
    cs = SHOT.get("camera", {})
    shot = cs.get("shot", "medium")
    move = cs.get("move", "static")
    side = math.radians(cs.get("side", 0))
    vertical = SHOT["res"][1] > SHOT["res"][0]
    scene.frame_set(1)
    bpy.context.view_layer.update()
    pel = hero_arm.matrix_world @ hero_arm.pose.bones["Bip01 Pelvis"].head
    head = hero_arm.matrix_world @ hero_arm.pose.bones["Bip01 Head"].head
    vis_top = max(head.z + 0.15, 0.3)
    vis_bot = max(0.0, min(pel.z - 0.9, vis_top - 0.2))
    look_z = {"wide": (vis_top + vis_bot) / 2, "medium": (vis_top + max(vis_bot, pel.z - 0.1)) / 2,
              "closeup": head.z - 0.05, "low": (vis_top + vis_bot) / 2, "high": (vis_top + vis_bot) / 2,
              "top": max(pel.z, 0)}.get(shot, (vis_top + vis_bot) / 2)
    span = {"wide": (vis_top - vis_bot) * 2.6 + 1.5, "medium": max(1.1, (vis_top - pel.z + 0.2) * 1.7),
            "closeup": 0.7, "low": (vis_top - vis_bot) * 1.8, "high": (vis_top - vis_bot) * 2.0,
            "top": 3.0}.get(shot, 2.0)
    lens = 35 if vertical else 40
    sensor = 36
    # উল্লম্ব ফ্রেমে উচ্চতা = sensor (খাড়া ছবি), তাই দূরত্ব = span * lens / sensor
    dist = span * lens / sensor * (1.0 if vertical else 1.15)
    hgt = {"low": 0.35, "high": look_z + dist * 0.6, "top": look_z + dist * 1.0}.get(shot, look_z + 0.15)
    tgt = bpy.data.objects.new("cam_target", None)
    scene.collection.objects.link(tgt)
    tgt.location = (pel.x, pel.y, look_z)
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    scene.camera = cam
    cam.data.lens = lens
    cam.data.sensor_fit = "AUTO"
    con = cam.constraints.new("TRACK_TO")
    con.target = tgt
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"

    def place(d, ang, z, f):
        z = max(z, 0.5)  # ক্যামেরা কখনো মাটি/জলের নিচে নয়
        cam.location = (pel.x + math.sin(ang) * d, pel.y - math.cos(ang) * d, z)
        cam.keyframe_insert("location", frame=f)

    if move == "push_in":
        place(dist * 1.25, side, hgt, 1)
        place(dist * 0.85, side, hgt, NF)
    elif move == "pull_out":
        place(dist * 0.8, side, hgt, 1)
        place(dist * 1.3, side, hgt, NF)
    elif move == "orbit":
        for i, f in enumerate(range(1, NF + 1, max(1, NF // 8))):
            place(dist, side + math.radians(-25 + 50 * f / NF), hgt, f)
        place(dist, side + math.radians(25), hgt, NF)
    elif move == "rise":
        place(dist, side, max(0.4, hgt - 0.8), 1)
        place(dist * 1.1, side, hgt + 0.9, NF)
    else:
        place(dist, side, hgt, 1)
        place(dist * 0.97, side + math.radians(3), hgt, NF)  # একদম স্থির নয়, হালকা নড়াচড়া
    if cam.animation_data and cam.animation_data.action:
        for fc in cam.animation_data.action.fcurves:
            for k in fc.keyframe_points:
                k.interpolation = "SINE"
                k.easing = "EASE_IN_OUT"
    return cam


# ------------------------------------------------------------------ চালানো
build_set()
hero_rig, hero_arm = add_character(SHOT.get("hero", {}), hero=True)
for e in SHOT.get("extra", []):
    add_character(e)
build_props(hero_rig)
cam = build_camera(hero_rig, hero_arm)

r = scene.render
r.resolution_x, r.resolution_y = SHOT.get("res", [720, 1280])
r.fps = FPS
r.engine = "BLENDER_EEVEE_NEXT"
ee = scene.eevee
ee.taa_render_samples = SHOT.get("samples", 6)
ee.shadow_ray_count = 1
ee.shadow_step_count = 2
r.image_settings.file_format = "JPEG"
r.image_settings.quality = 92
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"
if "night" in EFFECTS or SET == "night_road":
    scene.view_settings.exposure = 0.2
elif SET == "storm_field":
    scene.view_settings.exposure = 0.0
elif SET not in ("room", "kitchen", "studio"):
    scene.view_settings.exposure = -0.35  # খোলা আকাশে রং যাতে ফ্যাকাশে না হয়

labels = SHOT.get("labels", [])
track = {}
for f in range(F0, F1 + 1, STEP):
    scene.frame_set(f)
    r.filepath = f"{OUT}/f{f:05d}.jpg"
    bpy.ops.render.render(write_still=True)
    pts = {}
    for lb in labels:
        bn = BONES.get(lb.get("bone", "waist"), "Bip01 Pelvis")
        pb = hero_arm.pose.bones.get(bn)
        if not pb:
            continue
        co = world_to_camera_view(scene, cam, hero_arm.matrix_world @ ((pb.head + pb.tail) / 2))
        pts[lb.get("bone", "waist")] = [round(co.x, 4), round(1 - co.y, 4), round(co.z, 3)]
    track[f] = pts
json.dump(track, open(f"{OUT}/track_{F0:05d}.json", "w"))
print(f"DONE frames {F0}-{F1}")
