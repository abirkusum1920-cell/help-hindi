"""পরীক্ষা ২: টেক্সচার ঠিক করা, অ্যানিমেশন সত্যিই চলছে কি না দেখা, আর দ্রুত রেন্ডারের সেটিং মাপা।
চালানো:  blender -b -P probe.py -- <rocketbox_dir> <out_dir> <mode>
mode: CYCLES8 / EEVEE4 / WORKBENCH
"""
import bpy
import glob
import json
import math
import os
import sys
import time

from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
RB, OUT, MODE = argv[0], argv[1], argv[2]
os.makedirs(OUT, exist_ok=True)
rep = {"mode": MODE}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
AV = f"{RB}/Assets/Avatars/Adults/Male_Adult_10"


def import_fbx(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path, use_anim=True)
    return [o for o in bpy.data.objects if o not in before]


objs = import_fbx(f"{AV}/Export/Male_Adult_10.fbx")
arm = next(o for o in objs if o.type == "ARMATURE")
mesh = next(o for o in objs if o.type == "MESH")
rep["mesh_parent"] = mesh.parent.name if mesh.parent else None
rep["mesh_parent_type"] = mesh.parent_type
rep["mesh_mods"] = [f"{m.type}:{getattr(m, 'object', None) and m.object.name}" for m in mesh.modifiers]
rep["vgroups"] = len(mesh.vertex_groups)
rep["materials"] = [s.material.name if s.material else None for s in mesh.material_slots]
rep["image_paths"] = {im.name: im.filepath for im in bpy.data.images}

# ---- টেক্সচার ঠিক করা: ফাইলের নাম ধরে Textures ফোল্ডারে খোঁজা ----
tex_files = {os.path.basename(p).lower(): p for p in glob.glob(f"{AV}/Textures/*")}
rep["tex_files"] = sorted(tex_files)
fixed = []
for im in bpy.data.images:
    base = os.path.basename(im.filepath.replace("\\", "/")).lower()
    if base in tex_files:
        im.filepath = tex_files[base]
        im.reload()
        fixed.append(base)
rep["fixed_images"] = fixed

# উপকরণের নোড কী আছে
mats = {}
for s in mesh.material_slots:
    m = s.material
    if not m or not m.use_nodes:
        continue
    mats[m.name] = [f"{n.type}:{getattr(getattr(n, 'image', None), 'name', '')}" for n in m.node_tree.nodes]
    if "opacity" in m.name.lower() or any("opacity" in x for x in mats[m.name]):
        m.blend_method = "HASHED" if hasattr(m, "blend_method") else None
rep["mat_nodes"] = mats

# ---- আকার ----
bpy.context.view_layer.update()


def bbox_z():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(dg)
    zs = [(ev.matrix_world @ Vector(c)).z for c in ev.bound_box]
    return min(zs), max(zs)


lo, hi = bbox_z()
s = 1.75 / (hi - lo)
arm.scale = tuple(v * s for v in arm.scale)
bpy.context.view_layer.update()
lo, hi = bbox_z()
arm.location.z -= lo
bpy.context.view_layer.update()
rep["after_fit_z"] = [round(x, 3) for x in bbox_z()]

# ---- অ্যানিমেশন ----
aobjs = import_fbx(f"{RB}/Assets/Animations/all_animations_max_motextr_static/m_idle_nervous_01.max.fbx")
aarm = next((o for o in aobjs if o.type == "ARMATURE"), None)
act = aarm.animation_data.action
rep["fcurves"] = len(act.fcurves)
rep["fcurve_sample"] = [f.data_path for f in act.fcurves][:6]
if not arm.animation_data:
    arm.animation_data_create()
arm.animation_data.action = act
for o in aobjs:
    bpy.data.objects.remove(o, do_unlink=True)
pb = arm.pose.bones
probe_bone = "Bip01 L UpperArm" if "Bip01 L UpperArm" in pb else list(pb.keys())[20]
mv = []
for f in (1, 200, 400):
    scene.frame_set(f)
    mv.append([round(x, 3) for x in (arm.matrix_world @ pb[probe_bone].tail)])
rep["bone_moves"] = {probe_bone: mv}
scene.frame_set(1)
rep["z_after_anim"] = [round(x, 3) for x in bbox_z()]

# কোমর পর্যন্ত ডোবানো
arm.location.z -= 0.85

# ---- মাঠ ----
bpy.ops.mesh.primitive_plane_add(size=60)
g = bpy.context.object
mat = bpy.data.materials.new("sand")
mat.use_nodes = True
nt = mat.node_tree
b = nt.nodes["Principled BSDF"]
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 40
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.50, 0.37, 0.22, 1)
ramp.color_ramp.elements[1].color = (0.78, 0.64, 0.42, 1)
nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
b.inputs["Roughness"].default_value = 0.95
g.data.materials.append(mat)
bpy.ops.mesh.primitive_circle_add(vertices=64, radius=1.0, fill_type="NGON", location=(0, 0, 0.004))
w = bpy.context.object
wm = bpy.data.materials.new("wet")
wm.use_nodes = True
wm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.25, 0.18, 0.11, 1)
wm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.4
w.data.materials.append(wm)

# সস্তা আকাশ (Nishita নয়) + সূর্য
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (0.55, 0.72, 0.95, 1)
bg.inputs["Strength"].default_value = 0.9
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(30)))
bpy.context.object.data.energy = 3.0

bpy.ops.object.camera_add(location=(0.5, -3.2, 1.25))
cam = bpy.context.object
scene.camera = cam
cam.data.lens = 35
t = bpy.data.objects.new("t", None)
scene.collection.objects.link(t)
t.location = (0, 0, 0.6)
c = cam.constraints.new("TRACK_TO")
c.target = t
c.track_axis = "TRACK_NEGATIVE_Z"
c.up_axis = "UP_Y"

r = scene.render
r.resolution_x, r.resolution_y = 720, 1280
r.image_settings.file_format = "PNG"
if MODE == "CYCLES8":
    r.engine = "CYCLES"
    cy = scene.cycles
    cy.samples = 8
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    cy.max_bounces = 2
    cy.diffuse_bounces = 1
    cy.glossy_bounces = 1
    cy.transmission_bounces = 1
    cy.use_adaptive_sampling = True
    r.use_persistent_data = True
elif MODE == "EEVEE4":
    r.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = 4
    scene.eevee.use_shadows = True
    scene.eevee.shadow_ray_count = 1
    scene.eevee.shadow_step_count = 2
else:
    r.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.display.shading.show_shadows = True

times = []
for f in (1, 120, 240, 360):
    scene.frame_set(f)
    r.filepath = f"{OUT}/{MODE.lower()}_{f:03d}.png"
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    times.append(round(time.time() - t0, 2))
rep["sec_per_frame"] = times
json.dump(rep, open(f"{OUT}/report_{MODE.lower()}.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(rep, indent=1, ensure_ascii=False))
