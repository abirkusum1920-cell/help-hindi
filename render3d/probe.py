"""পরীক্ষা: Rocketbox চরিত্র Blender-এ ঢোকানো, অ্যানিমেশন বসানো, বালির মাঠে কোমর পর্যন্ত ডোবানো,
আর Cycles ও EEVEE-তে কয়েকটা ফ্রেম রেন্ডার করে সময় মাপা।

চালানো:  blender -b -P probe.py -- <rocketbox_dir> <out_dir> <engine>
"""
import bpy
import json
import math
import os
import sys
import time

from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
RB, OUT, ENGINE = argv[0], argv[1], argv[2]
os.makedirs(OUT, exist_ok=True)
report = {"engine": ENGINE}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def import_fbx(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


# ---- চরিত্র ----
char_path = f"{RB}/Assets/Avatars/Adults/Male_Adult_10/Export/Male_Adult_10.fbx"
objs = import_fbx(char_path)
arm = next(o for o in objs if o.type == "ARMATURE")
meshes = [o for o in objs if o.type == "MESH"]
report["objects"] = [f"{o.name}:{o.type}" for o in objs]
report["bones"] = len(arm.data.bones)
report["bone_sample"] = [b.name for b in arm.data.bones][:12]

# উচ্চতা মেপে ১.৭৫ মিটারে আনা
bpy.context.view_layer.update()
zs = [(m.matrix_world @ Vector(c)).z for m in meshes for c in m.bound_box]
h = max(zs) - min(zs)
report["raw_height"] = h
s = 1.75 / h if h > 0 else 1
arm.scale = (arm.scale[0] * s, arm.scale[1] * s, arm.scale[2] * s)
bpy.context.view_layer.update()
zs = [(m.matrix_world @ Vector(c)).z for m in meshes for c in m.bound_box]
arm.location.z -= min(zs)

# টেক্সচার পাওয়া গেছে কি না
imgs = []
for im in bpy.data.images:
    imgs.append(f"{im.name}:{'ok' if im.has_data or (im.filepath and os.path.exists(bpy.path.abspath(im.filepath))) else 'MISSING'}")
report["images"] = imgs

# ---- অ্যানিমেশন ----
anim_path = f"{RB}/Assets/Animations/all_animations_max_motextr_static/m_idle_nervous_01.max.fbx"
aobjs = import_fbx(anim_path)
aarm = next((o for o in aobjs if o.type == "ARMATURE"), None)
act = aarm.animation_data.action if aarm and aarm.animation_data else None
report["anim_action"] = act.name if act else None
if act:
    report["anim_frames"] = list(act.frame_range)
    if not arm.animation_data:
        arm.animation_data_create()
    arm.animation_data.action = act
for o in aobjs:
    bpy.data.objects.remove(o, do_unlink=True)

# কোমর পর্যন্ত ডোবানো (৯০ সেমি নিচে)
arm.location.z -= 0.9

# ---- বালির মাঠ ----
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
ground = bpy.context.object
mat = bpy.data.materials.new("sand")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 40
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.55, 0.42, 0.27, 1)
ramp.color_ramp.elements[1].color = (0.80, 0.68, 0.48, 1)
nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.95
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.3
nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
ground.data.materials.append(mat)

# ভেজা গোল দাগ (চোরাবালি)
bpy.ops.mesh.primitive_circle_add(vertices=64, radius=1.1, fill_type="NGON", location=(0, 0, 0.005))
wet = bpy.context.object
wm = bpy.data.materials.new("wet")
wm.use_nodes = True
wb = wm.node_tree.nodes["Principled BSDF"]
wb.inputs["Base Color"].default_value = (0.28, 0.21, 0.13, 1)
wb.inputs["Roughness"].default_value = 0.35
wet.data.materials.append(wm)

# ---- আকাশ আর আলো ----
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
sky = world.node_tree.nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_elevation = math.radians(35)
world.node_tree.links.new(sky.outputs["Color"], world.node_tree.nodes["Background"].inputs["Color"])
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(30)))
bpy.context.object.data.energy = 3.5

# ---- ক্যামেরা (খাড়া ৯:১৬) ----
bpy.ops.object.camera_add(location=(0.6, -3.6, 1.35))
cam = bpy.context.object
scene.camera = cam
cam.data.lens = 32
target = bpy.data.objects.new("target", None)
scene.collection.objects.link(target)
target.location = (0, 0, 0.55)
tc = cam.constraints.new("TRACK_TO")
tc.target = target
tc.track_axis = "TRACK_NEGATIVE_Z"
tc.up_axis = "UP_Y"

r = scene.render
r.resolution_x, r.resolution_y = 720, 1280
r.fps = 24
if ENGINE == "CYCLES":
    r.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.device = "CPU"
    scene.cycles.max_bounces = 4
else:
    r.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = 16
r.image_settings.file_format = "PNG"

times = []
for f in (1, 30, 60):
    scene.frame_set(f)
    r.filepath = f"{OUT}/{ENGINE.lower()}_{f:03d}.png"
    t = time.time()
    bpy.ops.render.render(write_still=True)
    times.append(round(time.time() - t, 2))
report["seconds_per_frame"] = times

# কোমরের হাড়ের পর্দার অবস্থান (লেবেলের জন্য দরকার হবে)
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
pb = arm.pose.bones
names = [b.name for b in pb]
pelvis = next((n for n in names if "Pelvis" in n), names[0])
co = world_to_camera_view(scene, cam, arm.matrix_world @ pb[pelvis].head)
report["pelvis_screen"] = [round(co.x, 3), round(1 - co.y, 3)]

json.dump(report, open(f"{OUT}/report_{ENGINE.lower()}.json", "w"), indent=1)
print(json.dumps(report, indent=1))
