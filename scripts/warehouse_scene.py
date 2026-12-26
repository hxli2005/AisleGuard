"""Optional art build: blender -b --factory-startup -t 3 -P scripts/warehouse_scene.py -- 0
Coordinates are metres from a recorded WareMax decision. Details and finishes are illustrative.
"""

import json
import math
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / ".cache/dispatch/render"
OUT.mkdir(exist_ok=True, parents=True)
args = sys.argv[sys.argv.index("--") + 1 :]
kind = args[0]
draft = "--draft" in args
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 6 if draft else 28
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.render.resolution_percentage = 100
scene.render.resolution_x, scene.render.resolution_y = (1120, 720) if draft else (2240, 1440)
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - High Contrast"
world = scene.world = bpy.data.worlds.new("Studio")
if not world.use_nodes:
    world.use_nodes = True
sky = world.node_tree.nodes.get("Background")
sky.inputs[0].default_value = (0.68, 0.77, 0.92, 1)
sky.inputs[1].default_value = 0.78


def item(name, data, at):
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = at
    return obj


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def lamp(at, size, power, target):
    light = bpy.data.lights.new("softbox", "AREA")
    light.energy = power
    light.shape = "DISK"
    light.size = size
    aim(item("light", light, at), target)


@lru_cache(None)
def paint(code):
    mat = bpy.data.materials.new(code)
    if not mat.use_nodes:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    color = [(x / 255) ** 2.2 for x in bytes.fromhex(code[:6])] + [1.0]
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = 0.46
    if code.endswith("m"):
        bsdf.inputs["Metallic"].default_value = 0.55
    if code.endswith("e"):
        bsdf.inputs["Emission Color"].default_value = color
        bsdf.inputs["Emission Strength"].default_value = 3.5
    return mat


@lru_cache(None)
def brick(sx, sy, sz, color, bevel):
    mesh = bpy.data.meshes.new("part")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=min(bevel, min(sx, sy, sz) * 0.39),
            segments=4 if bevel > 0.03 else 2,
            affect="EDGES",
        )
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(paint(color))
    return mesh


def box(x, y, z, w, d, h, color, b=0.008, rot=0):
    obj = item("part", brick(w, d, h, color, b), (x, y, z))
    if rot:
        obj.rotation_euler.z = rot
    return obj


def text(x, y, z, value, size, col, vertical=False):
    t = bpy.data.curves.new("label", type="FONT")
    t.body = value
    t.align_x = "CENTER"
    t.align_y = "CENTER"
    t.size = size
    t.materials.append(paint(col))
    if vertical:
        item("label", t, (x, y, z)).rotation_euler.x = math.pi / 2
    else:
        item("label", t, (x, y, z))


black = "182632"
steel = "838F9Fm"
navy = "365064m"
white = "F2F5F6"
blue = "1858DD"
amber = "F58B16"
yellow = "EBA834"


def bot(x, y, car, body, featured):
    def b(dx, dy, z, w, d, h, c, bevel=0.009):
        return box(x + dx, y + dy, z, w, d, h, c, bevel)

    b(0, 0, 0.115, 0.87, 0.65, 0.19, black, 0.068)
    for i in (-1, 1):
        for j in (-1, 1):
            b(0.407 * i, 0.224 * j, 0.083, 0.105, 0.164, 0.166, "121A22", 0.038)
            b(0.459 * i, 0.224 * j, 0.082, 0.015, 0.103, 0.105, steel, 0.006)
    b(0, 0, 0.203, 1, 0.78, 0.20, body, 0.076)
    b(0, 0, 0.29, 1.012, 0.797, 0.068, black, 0.026)
    b(0, 0, 0.38, 0.99, 0.78, 0.145, body, 0.057)
    b(0, -0.382, 0.355, 0.6, 0.027, 0.098, black, 0.009)
    b(0, -0.396, 0.36, 0.18, 0.015, 0.046, "334B5A")
    b(0, -0.405, 0.36, 0.031, 0.009, 0.022, "54DFEF" + ("e" if featured else ""))
    b(0, 0, 0.454, 0.83, 0.62, 0.047, "293D50", 0.018)
    b(0, 0, 0.484, 0.67, 0.53, 0.043, steel, 0.015)
    b(0, 0, 0.51, 0.61, 0.47, 0.028, body if featured else "B4C0C6", 0.009)
    for i in (-1, 1):
        b(i * 0.36, -0.391, 0.21, 0.12, 0.021, 0.043, "B5F3FFe" if featured else "9CAFB5")
        b(i * 0.365, 0.245, 0.452, 0.06, 0.064, 0.05, "CA4821", 0.016)
        b(i * 0.49, -0.064, 0.37, 0.015, 0.24, 0.046, "132938")
        for n in range(3):
            b(i * 0.5, -0.14 + n * 0.07, 0.37, 0.008, 0.028, 0.028, yellow, 0.001)
        b(i * 0.36, 0, 0.484, 0.038, 0.41, 0.03, black)
    text(x, y, 0.526, f"{car:02d}" if car is not None else "AG", 0.265, white if featured else "677586")
    if featured and not kind.startswith("robot"):
        for i in (-1, 1):
            b(0, i * 0.47, 0.022, 1.03, 0.046, 0.015, body)
            b(i * 0.518, 0, 0.021, 0.041, 0.93, 0.015, body)


def rack(x, y, k):
    y += 1.07
    for i in (-1, 1):
        for j in (-1, 1):
            box(x + i * 1.135, y + j * 0.32, 0.97, 0.06, 0.065, 1.94, navy)
            box(x + i * 1.135, y + j * 0.32, 0.092, 0.095, 0.10, 0.184, yellow)
        box(x + i * 1.125, y, 1.88, 0.06, 0.7, 0.055, navy)
        for angle in (-1, 1):
            bar = box(x + i * 1.125, y, 1, 0.026, 0.032, 1.8, steel, 0.004)
            bar.rotation_euler.x = angle * 0.32
    for level in range(3):
        z = 0.15 + level * 0.59
        box(x, y, z, 2.28, 0.68, 0.056, "9AA7B1m")
        for edge in (-1, 1):
            box(x, y + edge * 0.334, z, 2.26, 0.04, 0.091, "DC8032")
        for j in range(4):
            xx = x + (j - 1.5) * 0.548
            h = (0.33, 0.45, 0.37, 0.41)[(j + k + level) % 4]
            col = ("BA936A", "DDBC8D", "DAB383", "CFA576")[(k + 2 * j + level) % 4]
            box(xx, y, z + 0.029 + h / 2, 0.49, 0.57, h, col, 0.013)
            box(xx, y, z + 0.035 + h, 0.066, 0.57, 0.006, "E1CB9F", 0)
            box(xx + 0.084, y - 0.287, z + 0.084 + h * 0.4, 0.164, 0.006, 0.093, white, 0)
            box(xx + 0.084, y - 0.291, z + 0.083 + h * 0.4, 0.109, 0.003, 0.038, "575851", 0)
    box(x - 0.81, y - 0.364, 1.78, 0.46, 0.029, 0.164, navy)
    text(x - 0.81, y - 0.382, 1.78, f"N{k:02d}", 0.113, white, True)


def station(x, y, k):
    # A station is attached to the access node. Its furniture is offset to clear that node.
    y -= 1.70
    for i in (-1, 1):
        for j in (-1, 1):
            box(x + i * 0.88, y + j * 0.32, 0.463, 0.075, 0.08, 0.91, navy)
        box(x + i * 1.06, y, 0.375, 0.105, 0.10, 0.75, yellow)
        box(x + i * 1.06, y, 0.575, 0.106, 0.101, 0.113, black)
    box(x, y, 0.82, 1.89, 0.74, 0.16, "7C8E9Dm")
    box(x, y, 0.919, 1.97, 0.79, 0.077, white)
    for i in range(9):
        box(x - 0.8 + 0.1 * i, y, 0.97, 0.077, 0.63, 0.038, "8998A4m")
    box(x + 0.68, y + 0.272, 1.28, 0.054, 0.055, 0.7, black)
    box(x + 0.65, y + 0.231, 1.59, 0.54, 0.065, 0.356, black, 0.02)
    box(x + 0.65, y + 0.193, 1.59, 0.473, 0.01, 0.289, "103955")
    for i in range(3):
        box(x + 0.55, y + 0.186, 1.68 - i * 0.062, 0.2, 0.01, 0.017, "73B6E5e")
    box(x + 0.79, y + 0.188, 1.57, 0.13, 0.009, 0.161, "287A92")
    box(x - 0.18, y, 0.989, 0.51, 0.4, 0.05, "416176")
    for i in (-1, 1):
        box(x - 0.18 + i * 0.256, y, 1.096, 0.03, 0.43, 0.232, "3F7187")
        box(x - 0.18, y + i * 0.201, 1.096, 0.52, 0.029, 0.232, "477E98")
    box(x, y - 0.408, 0.813, 0.67, 0.042, 0.23, navy)
    text(x, y - 0.432, 0.823, f"S{k}", 0.15, white, True)
    box(x, y - 0.625, 0.004, 1.03, 0.32, 0.008, "A4B1B8", 0)


camera = scene.camera = item("Camera", bpy.data.cameras.new("orthographic"), (0, 0, 0))
camera.data.type = "ORTHO"


def place_camera(target, width, shift):
    camera.location = Vector(target) + Vector(shift)
    camera.data.ortho_scale = width
    aim(camera, target)
    bpy.context.view_layer.update()


def project(x, y, z):
    p = world_to_camera_view(scene, camera, Vector((x, y, z)))
    return [round(100 * p.x, 3), round(100 * (1 - p.y), 3)]


if kind.startswith("robot"):
    scene.render.film_transparent = True
    idx = int(kind[-1])
    e = json.loads((HERE / "runs/dispatch/replay/examples.json").read_bytes())["examples"][int(kind[-2])]
    rid = e["keep" if idx == 0 else "change"]["robot"]
    scene.render.resolution_x, scene.render.resolution_y = 576, 384
    bot(0, 0, rid, blue if idx == 0 else amber, True)
    place_camera((0, 0, 0.25), 1.68, (6, -12, 8))
    lamp((-3, -4, 6), 4, 760, (0, 0, 0))
    lamp((2, 3, 2), 3, 210, (0, 0, 0.2))
else:
    archive = json.loads((HERE / "runs/dispatch/replay/examples.json").read_bytes())
    ex = archive["examples"][int(kind)]
    c = ex["before"]
    nodes = {n: (x, y) for n, x, y in ex["nodes"]}
    focus = [ex["keep"]["robot"], ex["change"]["robot"]]
    station_id = int(c["station"][1:])
    # Pinned configuration: stations at 0..5, rack access at 1..10, 3 m spacing.
    box(6, 6, -0.09, 54, 54, 0.18, "D8DEE0", 0)
    for k in range(-8, 15):
        for j in (0, 1):
            box(
                k * 1.5 + 0.75 if j else 6,
                6 if j else k * 1.5 + 0.75,
                0.001,
                0.012 if j else 54,
                54 if j else 0.012,
                0.002,
                "B8C3C8",
                0,
            )
    for k, (x, y) in nodes.items():
        for s in (-1, 1):
            box(x, y + s * 0.536, 0.006, 2.86, 0.029, 0.01, "A1ADB7", 0)
            for r in (-1, 1):
                box(x + r * 1.083, y + s * 0.428, 0.008, 0.25, 0.042, 0.012, "879BA5", 0)
                box(x + r * 1.186, y + s * 0.338, 0.008, 0.041, 0.223, 0.012, "879BA5", 0)
        for r in (-1, 1):
            box(x + r * 1.34, y, 0.007, 0.228, 0.038, 0.01, "788E97", 0)
        if 1 <= k <= 10:
            rack(x, y, k)
        if k <= 5:
            station(x, y, k)
    cars = defaultdict(list)
    for car in c["candidates"]:
        cars[car["node"]].append(car["robot_id"])
    anchors = {}
    for node, group in cars.items():
        x, y = nodes[node]
        for j, rid in enumerate(group):
            # Shared-node glyphs are separated only for display, not for distance calculations.
            rx = x + (j - (len(group) - 1) / 2) * 1.06
            accent = rid in focus
            if accent:
                anchors[str(rid)] = (rx, y, 0.42)
            bot(rx, y, rid, [blue, amber][focus.index(rid)] if accent else "B6C3C9", accent)
    for s in (-1, 1):
        box(5.8, -2.76 + s * 0.04, 0.005, 16.8, 0.041, 0.006, "DEB34C", 0)
    for i in range(-1, 8):
        for k in range(6):
            box(3 * i + 0.24 * k, -3.42, 0.005, 0.136, 0.94, 0.007, "F6FAFA", 0)
    # Show one continuous local window, anchored to the actual pickup and pick station.
    if kind == "2":
        place_camera((4.5, 1.0, 0.52), 14.8, (1.75, -18, 24))
    else:
        place_camera((4.37, 0.80, 0.28), 13.05, (6, -19, 26))
    lamp((-2, -6, 14), 8, 3300, (5, 1, 0))
    lamp((15, 8, 9), 9, 1750, (4, 2, 1))
    lamp((-1, 15, 9), 5, 1550, (2, 6, 0.4))
    anchors.update(
        station=(*nodes[station_id][:1], nodes[station_id][1] - 1.70, 1.10),
        pickup=(nodes[c["pickup_node"]][0], nodes[c["pickup_node"]][1] + 1.07, 1.85),
    )
    meta = {key: project(*pt) for key, pt in anchors.items()}
    (OUT / f"{kind}.json").write_text(json.dumps(meta))
    print("Projection:", meta)
scene.render.filepath = str(OUT / f"{kind}.png")
bpy.ops.render.render(write_still=True)
