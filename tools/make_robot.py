# Builds the chef robot from primitives and exports assets/robot.glb.
# Run headless: npm run model. Or in a live Blender (MCP / Text Editor): it replaces the old 'Robot'.
# Units: metres, Z up, robot faces -Y.
import bpy, bmesh, math, os
from mathutils import Vector

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'robot.glb')

# Replace only our own robot; never reset the user's file.
old = bpy.data.objects.get('Robot')
if old:
    for o in [*old.children_recursive, old]:
        bpy.data.objects.remove(o)
if bpy.app.background and bpy.data.objects.get('Cube'):  # Blender's default cube
    bpy.data.objects.remove(bpy.data.objects['Cube'])
for d in (bpy.data.meshes, bpy.data.materials):
    for x in [x for x in d if x.users == 0]:
        d.remove(x)


def mat(name, color, rough=0.5, metal=0.0, emit=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')  # node names are localized
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = coat  # glossy toy-plastic layer
    if emit:
        b.inputs['Emission Color'].default_value = (*color, 1)
        b.inputs['Emission Strength'].default_value = emit
    return m


CREAM = mat('cream', (0.62, 0.46, 0.32), 0.35, coat=0.6)
HATW = mat('hat', (0.70, 0.60, 0.46), 0.7)
GREEN = mat('apron', (0.10, 0.16, 0.04), 0.9)
GREEN_HARD = mat('green', (0.10, 0.17, 0.05), 0.4, coat=0.6)
RED = mat('kerchief', (0.50, 0.05, 0.03), 0.85)
DARK = mat('dark', (0.04, 0.04, 0.045), 0.45, 0.3)
SCREEN = mat('screen', (0.006, 0.005, 0.005), 0.06)
GLOW = mat('glow', (1.0, 0.55, 0.03), 0.4, 0, 1.6)
BLUSH = mat('blush', (1.0, 0.22, 0.08), 0.5, 0, 0.5)
RUBBER = mat('rubber', (0.025, 0.022, 0.02), 0.8)
STEEL = mat('steel', (0.6, 0.6, 0.62), 0.28, 1.0)
WOOD = mat('wood', (0.30, 0.12, 0.04), 0.55)
BRASS = mat('brass', (0.8, 0.5, 0.15), 0.3, 1.0)


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(e)
    e.location = loc
    e.parent = parent
    return e


WR = 0.115  # wheel radius; the game reads it from the Wheel node's height
ROOT = empty('Robot')
BODY = empty('Body', (0, 0, 0.03), ROOT)  # everything above the wheel; lifted to clear it


def fin(o, name, m, parent):
    o.name = name
    o.data.materials.append(m)
    for p in o.data.polygons:
        p.use_smooth = True
    o.parent = parent  # no parent-inverse: the object's location is local to the parent
    return o


def sphere(name, loc, scale, m, parent=BODY, seg=48):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, location=loc)
    o = bpy.context.object
    o.scale = scale if hasattr(scale, '__len__') else (scale,) * 3
    return fin(o, name, m, parent)


def soft_edges(o, width):
    bv = o.modifiers.new('bevel', 'BEVEL')
    bv.width, bv.segments, bv.limit_method, bv.harden_normals = width, 3, 'ANGLE', True


def cyl(name, loc, r, depth, m, rot=(0, 0, 0), parent=BODY, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=r, depth=depth, location=loc, rotation=rot)
    o = fin(bpy.context.object, name, m, parent)
    if bevel:
        soft_edges(o, bevel)
    return o


def torus(name, loc, R, r, m, rot=(0, 0, 0), parent=BODY):
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=64, minor_segments=16,
                                     location=loc, rotation=rot)
    return fin(bpy.context.object, name, m, parent)


def box(name, loc, dims, m, rot=(0, 0, 0), parent=BODY, bevel=0.004):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object
    o.scale = dims
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        soft_edges(o, bevel)
    return fin(o, name, m, parent)


def limb(name, a, b, r, m, r2=None, parent=BODY):
    """Capsule from a to b; r2 tapers it."""
    a, b, r2 = Vector(a), Vector(b), r2 or r
    d = b - a
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=r, radius2=r2, depth=d.length, end_fill_type='NOTHING',
                                    location=(a + b) / 2, rotation=d.to_track_quat('Z', 'Y').to_euler())
    o = fin(bpy.context.object, name, m, parent)
    sphere(name + '_end', a, r, m, parent, 24)
    sphere(name + '_end', b, r2, m, parent, 24)
    return o


def cut(o, keep):
    """Apply rotation and scale, then delete every vertex where keep(co) is False."""
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not keep(v.co)], context='VERTS')
    bm.to_mesh(o.data)
    bm.free()
    return o


def grid_mesh(name, rows, m, parent, closed):
    """Skin a list of vertex rows with quads."""
    bm = bmesh.new()
    rows = [[bm.verts.new(co) for co in row] for row in rows]
    for lo, hi in zip(rows, rows[1:]):
        for j in range(0 if closed else 1, len(lo)):
            bm.faces.new((lo[j - 1], lo[j], hi[j], hi[j - 1]))  # normals point out
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)  # weld the poles
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return fin(o, name, m, parent)


def lathe(name, z0, z1, radius, m, yscale=0.88, grow=1.0, rings=96, seg=96, parent=BODY, pleats=(0, 0.0)):
    """Surface of revolution around Z: radius(z) gives the profile. pleats = (count, depth)."""
    n, amp = pleats
    rows = []
    for i in range(rings + 1):
        z = z0 + (z1 - z0) * i / rings
        r = radius(z) * grow
        rows.append([(r * (1 + amp * math.cos(n * a)) * math.cos(a), yscale * r * (1 + amp * math.cos(n * a)) * math.sin(a), z)
                     for a in (j / seg * math.tau for j in range(seg))])
    return grid_mesh(name, rows, m, parent, True)


def blob(name, balls, m, parent, res=0.012):
    """Spheres that melt into each other (metaballs), turned into a mesh for export."""
    mb = bpy.data.metaballs.new(name + '_mb')
    mb.resolution = mb.render_resolution = res
    for co, r in balls:
        e = mb.elements.new()
        e.co, e.radius = co, r
    tmp = bpy.data.objects.new(name + '_mb', mb)
    bpy.context.collection.objects.link(tmp)
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp)
    bpy.data.metaballs.remove(mb)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return fin(o, name, m, parent)


def body_r(z):
    """Pear profile: belly and chest ellipses, softly merged."""
    e = lambda c, h, r: r * math.sqrt(max(0.0, 1 - ((z - c) / h) ** 2))
    return (e(0.34, 0.2, 0.2) ** 6 + e(0.47, 0.13, 0.165) ** 6) ** (1 / 6)


def arc(name, parent, R, r, upper):
    """Half ring with round ends, at the parent's origin."""
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=48, minor_segments=12,
                                     rotation=(math.pi / 2, 0, 0))
    cut(fin(bpy.context.object, name, GLOW, parent), lambda co: (co.z >= 0) == upper)
    for sx in (-1, 1):
        sphere(name + '_cap', (sx * R, 0, 0), r, GLOW, parent, 16)


# --- wheel (spins around its X axis in the game) ---
WHEEL = empty('Wheel', (0, 0, WR), ROOT)
ax = (0, math.pi / 2, 0)
torus('tire', (0, 0, 0), WR - 0.034, 0.034, RUBBER, ax, WHEEL)
cyl('hub', (0, 0, 0), 0.056, 0.06, DARK, ax, WHEEL)
for sx in (-1, 1):
    cyl('hubcap', (sx * 0.031, 0, 0), 0.05, 0.008, CREAM, ax, WHEEL, 0.003)
    torus('rim_glow', (sx * 0.03, 0, 0), 0.057, 0.005, GLOW, ax, WHEEL)
    cyl('hub_nut', (sx * 0.036, 0, 0), 0.013, 0.008, BRASS, ax, WHEEL, 0.002)
    for i in range(5):  # dark dots so the spin reads
        a = i / 5 * math.tau
        cyl('hub_hole', (sx * 0.0335, 0.03 * math.cos(a), 0.03 * math.sin(a)), 0.008, 0.005, DARK, ax, WHEEL)

# mudguard: a rounded U cross-section (x, radius) swept over the top of the wheel
FR = WR + 0.016
section = [(-0.062, FR - 0.035), (-0.058, FR - 0.008), (-0.046, FR), (0.046, FR), (0.058, FR - 0.008), (0.062, FR - 0.035)]
fender = grid_mesh('fender', [[(x, r * math.sin(a), r * math.cos(a)) for x, r in section]
                              for a in (-1.2 + 2.4 * i / 48 for i in range(49))], GREEN_HARD, ROOT, False)
fender.location = (0, 0, WR)
fender.modifiers.new('thick', 'SOLIDIFY').thickness = 0.008
for sx in (-1, 1):
    box('fork', (sx * 0.071, 0, WR + 0.05), (0.012, 0.036, 0.1), DARK, parent=ROOT, bevel=0.005)
    cyl('axle_cap', (sx * 0.079, 0, WR), 0.02, 0.008, BRASS, ax, ROOT, 0.003)

# --- body ---
lathe('body', 0.14, 0.6, body_r, CREAM)
seam = torus('seam', (0, 0, 0.235), body_r(0.235), 0.004, DARK)
seam.scale = (1, 0.88, 1)
sphere('belly_light', (0, -0.137, 0.215), (0.035, 0.012, 0.009), GLOW)

# --- apron ---
ap = lathe('apron', 0.14, 0.6, body_r, GREEN, grow=1.04)
cut(ap, lambda co: co.y < -0.04 and 0.255 < co.z < (0.545 if abs(co.x) < 0.085 else 0.47))
ap.modifiers.new('thick', 'SOLIDIFY').thickness = 0.006
pk = lathe('pocket', 0.14, 0.6, body_r, GREEN, grow=1.065)  # a patch of the same surface, so it lies flat
cut(pk, lambda co: co.y < 0 and -0.01 < co.x < 0.1 and 0.265 < co.z < 0.335)
pk.modifiers.new('thick', 'SOLIDIFY').thickness = 0.005
for sx in (-1, 1):  # straps over the shoulders
    pts = [(sx * 0.07, -0.118, 0.54), (sx * 0.085, -0.075, 0.578), (sx * 0.095, 0.0, 0.592),
           (sx * 0.09, 0.075, 0.575), (sx * 0.075, 0.12, 0.53), (sx * 0.06, 0.163, 0.415)]
    for a, b in zip(pts, pts[1:]):
        limb('strap', a, b, 0.011, GREEN)
waist = torus('waistband', (0, 0, 0.405), 0.19, 0.011, GREEN)
waist.scale = (1, 0.92, 1)
for sx in (-1, 1):
    sphere('bow', (sx * 0.028, -0.181, 0.405), (0.028, 0.012, 0.018), GREEN)
    sphere('button', (sx * 0.06, -0.135, 0.535), (0.012, 0.006, 0.012), BRASS)
box('towel', (-0.075, -0.19, 0.33), (0.055, 0.014, 0.13), HATW, bevel=0.006)
for z in (0.285, 0.298):
    box('towel_stripe', (-0.075, -0.191, z), (0.057, 0.015, 0.005), RED, bevel=0)

# --- neckerchief ---
ker = torus('kerchief', (0, 0, 0.566), 0.108, 0.03, RED)
ker.scale = (1, 0.9, 0.75)
sphere('kerchief_knot', (0, -0.128, 0.556), (0.028, 0.02, 0.024), RED)
for sx in (-1, 1):
    sphere('kerchief_tail', (sx * 0.034, -0.136, 0.508), (0.026, 0.009, 0.056), RED).rotation_euler = (0.25, sx * -0.55, 0)

# --- head ---
HZ = 0.745
HR = Vector((0.235, 0.205, 0.2))
sphere('head', (0, 0, HZ), HR, CREAM)


def face_patch(name, k, grow, m):
    """Oval patch of the head's own surface, so it sits flush. Rings of the oval give a clean edge."""
    rows = []
    for i in range(25):
        row = []
        for j in range(96):
            p = j / 96 * math.tau
            x, z = 0.165 * k * i / 24 * math.cos(p), -0.125 * k * i / 24 * math.sin(p) - 0.005
            y = -HR.y * math.sqrt(1 - (x / HR.x) ** 2 - (z / HR.z) ** 2)
            row.append((x * grow, y * grow, HZ + z * grow))
        rows.append(row)
    o = grid_mesh(name, rows, m, BODY, True)
    assert o.data.polygons[200].normal.y < 0, 'face patch must point to the front'
    o.modifiers.new('thick', 'SOLIDIFY').thickness = 0.006
    return o


face_patch('bezel', 1.09, 1.008, GREEN_HARD)
face_patch('screen', 1.0, 1.016, SCREEN)


def face_at(x, z, lift=0.005):
    """Empty on the front of the head at (x, z), turned so its -Y points out of the surface."""
    y = -HR.y * math.sqrt(1 - (x / HR.x) ** 2 - (z / HR.z) ** 2)
    nx, ny, nz = x / HR.x ** 2, y / HR.y ** 2, z / HR.z ** 2
    e = empty('face', (x, y - lift, HZ + z), BODY)
    e.rotation_euler = (-math.atan2(nz, math.hypot(nx, ny)), 0, math.atan2(nx, -ny))
    return e


for sx in (-1, 1):
    arc('eye', face_at(sx * 0.07, 0.022), 0.032, 0.009, upper=True)
    sphere('cheek', (0, 0, 0), (0.024, 0.003, 0.014), BLUSH, face_at(sx * 0.118, -0.04, 0.004), 24)
    cyl('ear', (sx * 0.225, 0, HZ), 0.078, 0.05, GREEN_HARD, ax, bevel=0.012)
    torus('ear_glow', (sx * 0.252, 0, HZ), 0.047, 0.008, GLOW, ax)
    cyl('ear_core', (sx * 0.249, 0, HZ), 0.038, 0.004, DARK, ax)
arc('smile', face_at(0, -0.04), 0.03, 0.008, upper=False)
limb('antenna', (-0.24, 0.02, HZ + 0.05), (-0.285, 0.05, HZ + 0.2), 0.005, STEEL)
sphere('antenna_tip', (-0.285, 0.05, HZ + 0.2), 0.016, GLOW, seg=24)

# --- chef hat (sits on the head centre, tilted a little) ---
HAT = empty('Hat', (0, 0, HZ), BODY)
HAT.rotation_euler = (-0.06, 0.1, 0)
lathe('hat_band', 0.1, 0.25, lambda z: 0.14 + 0.08 * (z - 0.1), HATW, yscale=1, rings=8, seg=168, parent=HAT, pleats=(28, 0.012))
blob('hat_puff', [((0.125 * math.cos(a), 0.125 * math.sin(a), 0.3), 0.135) for a in (i / 6 * math.tau for i in range(6))]
     + [((0, 0, 0.325), 0.17)], HATW, HAT)

# --- arms ---
for sx in (-1, 1):
    sphere('shoulder', (sx * 0.175, 0, 0.48), 0.055, GREEN_HARD)


def arm(side, shoulder, elbow, wrist):
    limb(f'arm_{side}_up', shoulder, elbow, 0.032, CREAM)
    sphere(f'elbow_{side}', elbow, 0.037, DARK, seg=24)
    d = (Vector(wrist) - Vector(elbow)).normalized()
    limb(f'arm_{side}_lo', Vector(elbow) + d * 0.02, wrist, 0.03, CREAM, 0.04)
    cyl(f'cuff_{side}', Vector(wrist) + d * 0.008, 0.044, 0.02, GREEN_HARD, d.to_track_quat('Z', 'Y').to_euler(), bevel=0.006)


arm('l', (-0.19, 0, 0.47), (-0.232, 0.0, 0.37), (-0.22, -0.04, 0.285))
P = Vector((-0.216, -0.054, 0.243))  # left hand hangs, fingers point down
sphere('hand_l', P, (0.034, 0.042, 0.04), DARK)
for dy in (-0.022, 0, 0.022):
    limb('finger_l', P + Vector((0, dy, -0.02)), P + Vector((0.014, dy * 1.25, -0.064)), 0.012, DARK)
limb('thumb_l', P + Vector((0.012, -0.028, 0)), P + Vector((0.03, -0.05, -0.022)), 0.012, DARK)

arm('r', (0.19, 0, 0.47), (0.228, -0.02, 0.38), (0.237, -0.128, 0.428))
sphere('hand_r', (0.237, -0.165, 0.442), (0.04, 0.036, 0.042), DARK)
for z in (0.42, 0.443, 0.466):  # fingers wrap around the handle
    limb('finger_r', (0.268, -0.178, z), (0.212, -0.2, z + 0.003), 0.012, DARK)
limb('thumb_r', (0.21, -0.16, 0.47), (0.228, -0.198, 0.49), 0.012, DARK)

# --- spatula ---
limb('spatula_handle', (0.237, -0.17, 0.40), (0.237, -0.205, 0.57), 0.012, WOOD)
limb('spatula_neck', (0.237, -0.205, 0.57), (0.237, -0.21, 0.6), 0.005, STEEL)
blade = box('spatula_blade', (0.237, -0.212, 0.645), (0.075, 0.006, 0.09), STEEL, (-0.03, 0, 0), bevel=0)
for dx in (-0.02, 0, 0.02):  # cut three slots
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0.237 + dx, -0.212, 0.655), rotation=(-0.03, 0, 0))
    cutter = bpy.context.object
    cutter.scale = (0.009, 0.05, 0.05)
    cutter.parent = BODY  # same space as the blade
    bo = blade.modifiers.new('slot', 'BOOLEAN')
    bo.operation, bo.object = 'DIFFERENCE', cutter
    bpy.context.view_layer.objects.active = blade
    bpy.ops.object.modifier_apply(modifier=bo.name)
    bpy.data.objects.remove(cutter)
soft_edges(blade, 0.002)

bpy.ops.object.select_all(action='DESELECT')
for o in [ROOT, *ROOT.children_recursive]:
    o.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUT), export_format='GLB', export_apply=True, use_selection=True)
print('wrote', os.path.abspath(OUT), len(ROOT.children_recursive), 'objects')
