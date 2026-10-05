"""Canon EOS R8 + RF 24-50mm STM kit zoom, v2. Modelled in cm from reference/canon-r8/views.jpg
(132.5 x 86.1 x 70.0 mm body). Builds the scene, bakes an 80-frame assembly for the
website, and renders transparent square frames.

    Blender -b --python blender/create_r8_v2.py -- build
    Blender -b --python blender/create_r8_v2.py -- preview [frame ...]   (0-based, half size)
    Blender -b --python blender/create_r8_v2.py -- full                  (r8v2-frames/r8_0000.png ...)

R8_RESUME=1 skips frames that already exist; R8_CPU=1 forces CPU rendering.
"""
import bpy, bmesh, math, os, sys
from math import pi, sin, cos, radians, atan, tan
from mathutils import Vector, Matrix

ROOT = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['build']
MODE = argv[0]
PREVIEW_FRAMES = [int(a) for a in argv[1:]] or [0, 22, 36, 62, 79]
FRAMES = 80
FONTS = '/System/Library/Fonts/Supplemental/'

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ------------------------------------------------------------------ materials
def material(name, base, rough=.4, metal=0., coat=0., coat_rough=.08, film=0., trans=0.,
             ior=1.5, bump=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    def put(key, value):
        if key in p.inputs:
            p.inputs[key].default_value = value
    put('Base Color', (*base, 1)); put('Roughness', rough); put('Metallic', metal)
    put('Coat Weight', coat); put('Coat Roughness', coat_rough)
    put('Transmission Weight', trans); put('IOR', ior)
    if film:
        put('Thin Film Thickness', film); put('Thin Film IOR', 1.38)
    if bump:
        kind, strength, scale = bump
        tc = nt.nodes.new('ShaderNodeTexCoord')
        if kind == 'pebble':          # leatherette: domed Voronoi cells
            tex = nt.nodes.new('ShaderNodeTexVoronoi')
            tex.inputs['Randomness'].default_value = .85
            height = tex.outputs['Distance']
        else:                         # satin grain
            tex = nt.nodes.new('ShaderNodeTexNoise')
            tex.inputs['Detail'].default_value = 8
            height = tex.outputs['Fac']
        tex.inputs['Scale'].default_value = scale
        nt.links.new(tc.outputs['Object'], tex.inputs['Vector'])
        b = nt.nodes.new('ShaderNodeBump')
        b.invert = kind == 'pebble'
        b.inputs['Strength'].default_value = strength
        b.inputs['Distance'].default_value = .01
        nt.links.new(height, b.inputs['Height'])
        nt.links.new(b.outputs['Normal'], p.inputs['Normal'])
    return m

M = {
    'body':    material('Body | satin polycarbonate', (.016, .016, .018), .36, coat=.12, coat_rough=.3, bump=('grain', .12, 260)),
    'leather': material('Leatherette | pebbled', (.013, .013, .014), .58, bump=('pebble', .55, 22)),
    'rubber':  material('Rubber | eyecup and rings', (.011, .011, .012), .62, bump=('grain', .2, 140)),
    'lens':    material('Lens barrel | matte plastic', (.014, .014, .016), .42, bump=('grain', .08, 300)),
    'gloss':   material('Buttons | gloss black', (.01, .01, .011), .16, coat=.5),
    'black':   material('Recess | deep black', (.003, .003, .003), .7),
    'silver':  material('Mount | machined steel', (.72, .72, .74), .2, metal=1),
    'dark_metal': material('Metal | gunmetal', (.18, .18, .19), .28, metal=1),
    'gold':    material('Contacts | gold', (.95, .66, .28), .18, metal=1),
    'white':   material('Print | white', (.85, .85, .83), .45),
    'grey':    material('Print | grey', (.32, .32, .33), .45),
    'red':     material('Accent | Canon red', (.62, .012, .015), .3, coat=.3),
    'glass':   material('Optics | coated front element', (.95, .97, .97), 0, trans=1, ior=1.6, film=380),
    'glass_in': material('Optics | inner elements', (.9, .95, .93), 0, trans=1, ior=1.7, film=520),
    'evf':     material('Optics | EVF eyepiece', (.01, .012, .015), .05, coat=1, film=450),
    'sensor':  material('Sensor | IR cut filter', (.32, .03, .05), .12, metal=.55, film=560),
    'battery': material('Battery | LP-E17 grey', (.05, .05, .055), .5),
    'sd':      material('SD card | blue', (.02, .06, .2), .35),
}

def screen_material():
    """Rear LCD: black glass showing one of the photographer's own pictures."""
    m = material('LCD | live view', (.004, .005, .006), .04, coat=1, coat_rough=.02)
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    img = bpy.data.images.load(os.path.join(ROOT, '..', 'assets', 'portfolio', '01.jpg'))
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = img
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); comb = nt.nodes.new('ShaderNodeCombineXYZ')
    flip = nt.nodes.new('ShaderNodeMath'); flip.operation = 'SUBTRACT'; flip.inputs[0].default_value = 1
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['X'], flip.inputs[1])
    nt.links.new(flip.outputs[0], comb.inputs['X'])
    nt.links.new(sep.outputs['Z'], comb.inputs['Y'])
    nt.links.new(comb.outputs[0], tex.inputs['Vector'])
    nt.links.new(tex.outputs['Color'], p.inputs['Emission Color'])
    p.inputs['Emission Strength'].default_value = 1.1
    return m
M['lcd'] = screen_material()

# --------------------------------------------------------------------- meshes
def link(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    me.materials.append(M[mat] if isinstance(mat, str) else mat)
    return ob

def bevel(ob, width, segs=5):
    mod = ob.modifiers.new('Soft edges', 'BEVEL')
    mod.width, mod.segments, mod.harden_normals = width, segs, True
    mod.use_clamp_overlap = False
    return ob

def rounded(points, seg=10):
    """Fillet a closed 2D outline; points are (x, z, radius)."""
    out, n = [], len(points)
    for i, (x, z, r) in enumerate(points):
        p = Vector((x, z))
        if r <= 0:
            out.append((x, z)); continue
        a, b = Vector(points[i - 1][:2]), Vector(points[(i + 1) % n][:2])
        d1, d2 = (a - p).normalized(), (b - p).normalized()
        ang = d1.angle(d2)
        t = min(r / tan(ang / 2), (a - p).length * .49, (b - p).length * .49)
        rr = t * tan(ang / 2)
        c = p + (d1 + d2).normalized() * (rr / sin(ang / 2))
        p1, p2 = p + d1 * t, p + d2 * t
        a1, a2 = math.atan2(*(p1 - c).yx), math.atan2(*(p2 - c).yx)
        da = (a2 - a1 + pi) % (2 * pi) - pi
        for k in range(seg + 1):
            aa = a1 + da * k / seg
            out.append((c.x + rr * cos(aa), c.y + rr * sin(aa)))
    return out

def extrude(name, outline, y0, y1, mat, bev=.3, segs=6, shape=None):
    """Front-view outline (x, z) extruded from y0 (front) to y1 (back)."""
    bm = bmesh.new()
    front = [bm.verts.new((x, y0, z)) for x, z in outline]
    back = [bm.verts.new((x, y1, z)) for x, z in outline]
    bm.faces.new(front); bm.faces.new(back)
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        bm.faces.new((front[i], front[j], back[j], back[i]))
    if shape:
        for v in bm.verts:
            shape(v.co)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = link(name, bm, mat)
    return bevel(ob, bev, segs) if bev else ob

def rbox(name, size, center, mat, bev=.05, segs=4):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    ob = link(name, bm, mat)
    ob.location = center
    return bevel(ob, bev, segs) if bev else ob

def _axis(axis, u, v, d):
    return {'-Y': (u, -d, v), '+Y': (u, d, v), '+Z': (u, v, d)}[axis]

def lathe(name, prof, center, mat, axis='-Y', segs=128, closed=False, ribs=None):
    """Revolve (radius, distance) around an axis through center. ribs = (indices, depth, width)."""
    bm = bmesh.new()
    rings = []
    for i, (r, d) in enumerate(prof):
        if r < 1e-6:
            rings.append([bm.verts.new(Vector(_axis(axis, 0, 0, d)) + Vector(center))]); continue
        ring = []
        for k in range(segs):
            th = 2 * pi * k / segs
            rr = r - ribs[1] if ribs and i in ribs[0] and (k // ribs[2]) % 2 else r
            ring.append(bm.verts.new(Vector(_axis(axis, rr * cos(th), rr * sin(th), d)) + Vector(center)))
        rings.append(ring)
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for a, b in pairs:
        if len(a) == 1 and len(b) == 1: continue
        for k in range(segs):
            k2 = (k + 1) % segs
            if len(a) == 1: bm.faces.new((a[0], b[k2], b[k]))
            elif len(b) == 1: bm.faces.new((a[k], a[k2], b[0]))
            else: bm.faces.new((a[k], a[k2], b[k2], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = link(name, bm, mat)
    ob.data.set_sharp_from_angle(angle=radians(32))
    return ob

def ring(r_in, r_out, d0, d1, ch=.02):
    return [(r_in, d0), (r_out - ch, d0), (r_out, d0 + ch), (r_out, d1 - ch), (r_out - ch, d1), (r_in, d1)]

def disc(r, h, ch=.02):
    return [(0, 0), (r - ch, 0), (r, ch), (r, h - ch), (r - ch, h), (0, h)]

def dome(r, h, bulge, ch=.015, n=14):
    """Button / lens element: flat back, spherical cap front."""
    return [(0, 0), (r - ch, 0), (r, ch), (r, h)] + \
           [(r * (1 - i / n), h + bulge * (1 - (1 - i / n) ** 2)) for i in range(1, n + 1)]

def lens_element(r, d, thick, bulge_f, bulge_b):
    """Biconvex element centred at distance d, as a closed lathe profile."""
    back = [(r * (1 - i / 12), d - thick / 2 - bulge_b * (1 - (1 - i / 12) ** 2)) for i in range(12, -1, -1)]
    front = [(r * (1 - i / 12), d + thick / 2 + bulge_f * (1 - (1 - i / 12) ** 2)) for i in range(13)]
    return back + front

def sector(name, r0, r1, a0, a1, y0, y1, center, mat, segs=24):
    """Ring segment in the XZ plane (angles in degrees), extruded along Y."""
    bm = bmesh.new()
    pts = [(r0, a0 + (a1 - a0) * k / segs) for k in range(segs + 1)] + \
          [(r1, a1 - (a1 - a0) * k / segs) for k in range(segs + 1)]
    outline = [(center[0] + r * cos(radians(a)), center[2] + r * sin(radians(a))) for r, a in pts]
    front = [bm.verts.new((x, y0, z)) for x, z in outline]
    back = [bm.verts.new((x, y1, z)) for x, z in outline]
    bm.faces.new(front); bm.faces.new(back)
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        bm.faces.new((front[i], front[j], back[j], back[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm, mat)

_fonts = {}
def font(fname):
    if fname not in _fonts:
        _fonts[fname] = bpy.data.fonts.load(FONTS + fname)
    return _fonts[fname]

def text(name, body, fname, mat, size=1., width=None, extrude=.004):
    cu = bpy.data.curves.new(name, 'FONT')
    cu.body, cu.font, cu.size, cu.extrude = body, font(fname), size, extrude
    cu.align_x, cu.align_y = 'CENTER', 'CENTER'
    ob = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(ob)
    ob.data.materials.append(M[mat])
    if width:
        bpy.context.view_layer.update()
        cu.size = size * width / ob.dimensions.x
    bpy.context.view_layer.update()
    return ob

def place(ob, loc, x_axis, y_axis):
    """Orient an object so its local X/Y point along the given world directions."""
    x = Vector(x_axis).normalized(); y = Vector(y_axis).normalized(); z = x.cross(y)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = loc
    ob.matrix_world = m
    return ob

def front_text(name, body, fname, mat, loc, width=None, size=1., tilt=0.):
    """Text on a face pointing -Y, optionally tilted back (radians) to sit on a slope."""
    ob = text(name, body, fname, mat, size, width)
    return place(ob, loc, (1, 0, 0), (0, sin(tilt), cos(tilt)))

def ring_text(name, body, fname, mat, center, radius, cap, top=True, spacing=.035):
    """Characters around a circle on a face pointing -Y (lens front rim)."""
    cx, yf, cz = center
    glyphs = []
    for i, ch in enumerate(body):
        if ch == ' ':
            glyphs.append((None, cap * .45)); continue
        ob = text(f'{name} {i}', ch, fname, mat, cap * 1.38, extrude=.002)
        glyphs.append((ob, ob.dimensions.x))
    arc = (sum(w for _, w in glyphs) + spacing * (len(glyphs) - 1)) / radius
    a = pi / 2 + arc / 2 if top else -pi / 2 - arc / 2
    out = []
    for ob, w in glyphs:
        half = w / 2 / radius
        ac = a - half if top else a + half
        if ob:
            up = Vector((cos(ac), 0, sin(ac))) * (1 if top else -1)
            place(ob, (cx + radius * cos(ac), yf, cz + radius * sin(ac)), (up.z, 0, -up.x), up)
            out.append(ob)
        a = ac - half - spacing / radius if top else ac + half + spacing / radius
    return out

# ======================================================================= BODY
# Coordinates: X across (grip at -X), Y depth (front is -Y), Z up. 1 unit = 1 cm.
MCX, MCZ = 1.6, 3.6          # lens axis
FY = -2.0                    # front face of the body shell
FL = -2.55                   # RF flange plane (lens seats here)

parts = {}                   # group name -> [objects]
def add(group, *obs):
    parts.setdefault(group, []).extend(obs)
    return obs[0] if len(obs) == 1 else obs

# main shell, shoulder slightly lower on the non-grip side
shell = extrude('Body shell', rounded([(-6.62, 0, .45), (6.62, 0, .45), (6.62, 6.95, .7), (4.6, 7.3, 1.4),
                                       (-2.55, 7.3, .35), (-3.15, 7.65, .35), (-6.62, 7.65, .6)]), FY, 1.30, 'body', .32)
throat = lathe('Throat cutter', [(0, 0), (2.72, 0), (2.72, 3.2), (0, 3.2)], (MCX, -.3, MCZ), 'black', segs=96)
throat.hide_render = throat.hide_viewport = True
boo = shell.modifiers.new('RF throat', 'BOOLEAN'); boo.object = throat
add('core', shell)

# deep hand grip: lofted superellipse, rubberised up to the shoulder
def grip_mesh():
    cx, cy, rx, ry, p, N = -4.8, -2.3, 1.82, 1.8, 2.35, 64
    levels = [(0, .9, .86), (.25, .97, .93), (.7, 1, .95), (3.0, 1, .97), (5.2, 1, 1.03), (6.2, .99, 1.04),
              (6.95, .95, .97), (7.4, .86, .84), (7.68, .7, .64), (7.78, .45, .4)]
    bm = bmesh.new(); rings = []
    for z, sx, sy in levels:
        ring_ = []
        for i in range(N):
            t = 2 * pi * i / N
            x = cx + rx * sx * math.copysign(abs(cos(t)) ** (2 / p), cos(t))
            y = cy + ry * sy * math.copysign(abs(sin(t)) ** (2 / p), sin(t))
            ring_.append(bm.verts.new((x, y, z)))
        rings.append(ring_)
    for a, b in zip(rings, rings[1:]):
        for i in range(N):
            j = (i + 1) % N
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = link('Hand grip', bm, 'leather')
    ob.data.materials.append(M['body'])
    for poly in ob.data.polygons:
        poly.material_index = 1 if poly.center.z > 6.6 else 0
    ob.modifiers.new('Smooth', 'SUBSURF').levels = 2
    ob.modifiers['Smooth'].render_levels = 2
    return ob
add('core', grip_mesh())

add('core', extrude('Front leatherette', rounded([(5.25, .45, .3), (6.45, .45, .3), (6.45, 4.95, .3), (5.25, 4.95, .3)]),
                    FY - .09, FY + .02, 'leather', .04, 3))
add('core', rbox('Thumb rest', (3.62, .16, 6.1), (-4.8, 1.36, 3.55), 'leather', .3, 5))
for s, z in [(1, 6.35), (-1, 6.55)]:
    bpy.ops.mesh.primitive_torus_add(major_radius=.3, minor_radius=.07, location=(s * 6.72, -.3, z),
                                     rotation=(0, pi / 2, 0), major_segments=48, minor_segments=12)
    lug = bpy.context.object; lug.name = 'Strap lug'
    lug.data.materials.append(M['dark_metal']); lug.data.shade_smooth()
    add('core', lug)

# front details
add('core', front_text('EOS', 'EOS', 'Arial Bold.ttf', 'white', (5.85, FY - .015, 6.3), width=1.2))
add('core', rbox('R8 badge rim', (1.08, .04, .7), (5.85, FY - .01, 5.45), 'grey', .12, 4))
add('core', rbox('R8 badge', (.98, .05, .6), (5.85, FY - .02, 5.45), 'gloss', .1, 4))
add('core', front_text('R8', 'R8', 'Arial Bold.ttf', 'white', (5.85, FY - .052, 5.45), width=.55))
add('core', lathe('Lens release button', dome(.42, .14, .06), (MCX + 3.85, FY - .02, 2.25), 'body', segs=64))
add('core', lathe('AF assist lamp', dome(.17, .03, .02), (-2.55, FY, 6.55), 'evf', segs=48))

# RF mount: raised bezel on the body, then the steel flange, screws, contacts and red index
add('core', lathe('Mount bezel', ring(2.72, 3.55, 0, .28, .08), (MCX, FY, MCZ), 'body'))
add('core', lathe('Mount red index', disc(.085, .02), (MCX, FY - .28, MCZ + 3.36), 'red', segs=32))
mount = [lathe('RF mount flange', ring(2.72, 3.22, .28, .55, .03), (MCX, FY, MCZ), 'silver')]
for k in range(4):
    a = radians(45 + 90 * k); x, z = MCX + 2.97 * cos(a), MCZ + 2.97 * sin(a)
    mount.append(lathe('Mount screw', dome(.12, .02, .02), (x, FL, z), 'dark_metal', segs=32))
    slot = rbox('Screw slot', (.17, .02, .03), (x, FL - .045, z), 'black', 0)
    slot.rotation_euler.y = -a; mount.append(slot)
mount.append(sector('Contact ledge', 2.2, 2.72, 232, 308, FY - .02, FY + .25, (MCX, 0, MCZ), 'black'))
for k in range(12):
    a = radians(240 + 60 * k / 11)
    c = rbox('Mount contact', (.13, .02, .2), (MCX + 2.43 * cos(a), FY - .03, MCZ + 2.43 * sin(a)), 'gold', .01, 2)
    c.rotation_euler.y = -(a - pi / 2); mount.append(c)
add('mount', *mount)
add('sensor', rbox('Sensor', (3.6, .06, 2.4), (MCX, -.33, MCZ), 'sensor', .02, 2),
    rbox('Sensor frame', (4.3, .04, 3.1), (MCX, -.29, MCZ), 'dark_metal', .05, 2))

# viewfinder hump with sloped front, Canon wordmark and multi-function shoe
SLOPE = .45
hump = extrude('Viewfinder housing', rounded([(MCX - 2.95, 6.9, 0), (MCX + 2.95, 6.9, 0),
                                              (MCX + 2.0, 8.45, .55), (MCX - 2.0, 8.45, .55)]),
               -1.95, 1.55, 'body', .28,
               shape=lambda co: setattr(co, 'y', co.y + max(0, co.z - 7.3) * SLOPE) if co.y < 0 else None)
zl = 7.86
logo = front_text('Canon wordmark', 'Canon', 'Georgia Bold.ttf', 'white',
                  (MCX, -1.95 + (zl - 7.3) * SLOPE - .012, zl), width=3.0, tilt=atan(SLOPE))
shoe = [rbox('Shoe plate', (2.1, 1.95, .1), (MCX, .05, 8.5), 'silver', .03, 2)]
for s in (-1, 1):
    shoe.append(rbox('Shoe rail', (.2, 1.95, .16), (MCX + s * .95, .05, 8.58), 'silver', .04, 2))
for k in range(10):
    shoe.append(rbox('Shoe contact', (.07, .2, .02), (MCX - .54 + k * .12, -.72, 8.56), 'gold', 0))
shoe.append(lathe('Shoe centre pin', disc(.08, .05), (MCX, .3, 8.55), 'gold', axis='+Z', segs=24))
eyecup = rbox('Eyecup', (4.6, 1.15, 2.3), (MCX, 2.05, 7.15), 'rubber', .45, 6)
evf_win = rbox('EVF window', (2.7, .06, 1.4), (MCX, 2.62, 7.2), 'gloss', .2, 4)
evf_glass = rbox('EVF eyepiece', (2.2, .03, 1.0), (MCX, 2.655, 7.2), 'evf', .15, 3)
add('hump', hump, logo, *shoe, eyecup, evf_win, evf_glass)

# top controls (each flies in on its own)
add('mode dial', lathe('Mode dial', disc(.9, .44, .05), (-1.95, .35, 7.3), 'body', axis='+Z', segs=240,
                       ribs=({2, 3}, .03, 2)))
for k, label in enumerate(['M', 'Av', 'Tv', 'P', 'A+', 'SCN', 'C1', 'C2', 'B', 'Fv']):
    th = radians(100 - 36 * k)
    ob = text('Mode label', label, 'Arial Bold.ttf', 'white', .17, extrude=.002)
    place(ob, (-1.95 + .64 * cos(th), .35 + .64 * sin(th), 7.745), (sin(th), -cos(th), 0), (cos(th), sin(th), 0))
    add('mode dial', ob)
add('main dial', lathe('Main dial', disc(.85, .32, .04), (-4.95, -2.0, 7.55), 'body', axis='+Z', segs=240,
                       ribs=({2, 3}, .035, 2)))
shutter = [lathe('Shutter collar', ring(.5, .64, 0, .16, .03), (0, 0, 0), 'dark_metal', axis='+Z'),
           lathe('Shutter button', dome(.5, .1, .1), (0, 0, .02), 'body', axis='+Z', segs=96)]
for ob in shutter:
    ob.matrix_world = Matrix.Translation((-4.6, -3.3, 7.6)) @ Matrix.Rotation(radians(-14), 4, 'X') @ ob.matrix_world
add('shutter', *shutter)
add('m-fn', lathe('M-Fn button', dome(.25, .1, .04), (-3.95, -2.95, 7.68), 'gloss', axis='+Z', segs=48))
add('record', lathe('Record button', dome(.25, .1, .04), (-3.2, -1.1, 7.68), 'gloss', axis='+Z', segs=48),
    lathe('Record dot', disc(.1, .02), (-3.2, -1.1, 7.82), 'red', axis='+Z', segs=32))
add('power', lathe('Power switch', disc(.6, .26, .04), (-4.6, .75, 7.68), 'body', axis='+Z', segs=160, ribs=({2, 3}, .02, 2)),
    rbox('Power lever', (.28, .5, .12), (-4.6, 1.3, 7.8), 'body', .05, 3))
add('photo-video', lathe('Photo video switch', disc(.5, .22, .03), (4.95, .45, 7.0), 'body', axis='+Z', segs=128, ribs=({2, 3}, .02, 2)),
    rbox('Photo video lever', (.24, .45, .1), (4.95, .95, 7.1), 'body', .04, 3))

# back: buttons and quick-control ring on the thumb rest, MENU top-left
back = []
for name, x, z, r in [('MENU', 5.07, 6.32, .27), ('AF-ON', -4.68, 6.1, .3), ('Star', -5.73, 6.1, .27),
                      ('Magnify', -5.73, 5.26, .27), ('INFO', -3.4, 3.82, .26), ('Play', -3.4, .97, .26),
                      ('Delete', -4.73, .97, .26)]:
    back.append(lathe(f'{name} button', dome(r, .1, .04), (x, 1.3 if name == 'MENU' else 1.44, z), 'gloss', axis='+Y', segs=48))
back.append(lathe('Quick control ring', ring(.5, .95, 0, .14, .03), (-4.12, 1.44, 2.49), 'body', axis='+Y', segs=200, ribs=({2, 3}, .015, 2)))
back.append(lathe('SET button', dome(.42, .12, .05), (-4.12, 1.44, 2.49), 'gloss', axis='+Y', segs=64))
add('back buttons', *back)

# vari-angle screen, hinged on the +X side
HINGE = (5.95, 1.55, 2.85)
add('screen', lathe('Screen hinge', disc(.22, 4.4), (HINGE[0], HINGE[1], .65), 'body', axis='+Z', segs=48),
    rbox('Screen housing', (8.4, .44, 5.3), (MCX, 1.55, 2.85), 'body', .14, 5),
    rbox('Screen glass', (7.0, .02, 4.67), (1.4, 1.775, 2.95), 'lcd', .02, 2))

# battery and card live inside the grip; they drop out in the exploded view
bat = rbox('LP-E17 battery', (1.3, 2.8, 4.3), (-4.85, -2.25, 2.55), 'battery', .1, 3)
bat_txt = text('Battery label', 'LP-E17', 'Arial Bold.ttf', 'white', width=1.8)
place(bat_txt, (-5.505, -2.25, 2.8), (0, -1, 0), (0, 0, 1))
bat_brand = text('Battery brand', 'Canon', 'Georgia Bold.ttf', 'white', width=1.4)
place(bat_brand, (-5.505, -2.25, 3.75), (0, -1, 0), (0, 0, 1))
add('battery', bat, bat_txt, bat_brand)
sd = rbox('SD card', (.21, 2.4, 3.2), (-5.85, -2.25, 2.3), 'sd', .03, 2)
sd_txt = text('SD label', 'SD', 'Arial Bold.ttf', 'white', width=.9)
place(sd_txt, (-5.96, -2.25, 2.6), (0, -1, 0), (0, 0, 1))
add('sd', sd, sd_txt)

# ======================================================================= LENS
# RF 24-50mm F4.5-6.3 IS STM, the R8 kit zoom: 69.2 mm across, 58 mm filter.
# d = distance in front of the RF flange.
LC = (MCX, FL, MCZ)
add('L bayonet', lathe('Lens bayonet', ring(2.55, 2.98, -.02, .2, .02), LC, 'silver'))
for k in range(12):
    a = radians(240 + 60 * k / 11)
    c = rbox('Lens contact', (.12, .02, .18), (MCX + 2.72 * cos(a), FL + .03, MCZ + 2.72 * sin(a)), 'gold', .01, 2)
    c.rotation_euler.y = -(a - pi / 2); add('L bayonet', c)
add('L rear', lathe('Rear barrel', [(2.55, .2), (3.2, .2), (3.42, .45), (3.46, 1.1), (2.55, 1.1)], LC, 'lens', closed=True),
    lathe('Lens red index', disc(.085, .03), (MCX, FL - .62, MCZ + 3.36), 'red', axis='+Z', segs=32),
    lathe('Inner tube', ring(2.1, 2.16, .2, 4.05, .005), LC, 'black'),
    lathe('Rear element', lens_element(1.5, .55, .22, .2, .12), LC, 'glass_in', segs=96))
zoom = [lathe('Zoom ring', ring(3.1, 3.46, 1.1, 2.75, .04), LC, 'rubber', segs=384, ribs=({2, 3}, .05, 2)),
        lathe('Zoom scale band', ring(3.1, 3.44, 2.75, 3.1, .02), LC, 'lens')]
for k, label in enumerate(['24', '28', '35', '50']):
    ph = radians(66 + 16 * k)
    ob = text('Zoom scale', label, 'Arial.ttf', 'white', .2, extrude=.002)
    place(ob, (MCX + 3.445 * cos(ph), FL - 2.925, MCZ + 3.445 * sin(ph)), (-sin(ph), 0, cos(ph)), (0, -1, 0))
    zoom.append(ob)
add('L zoom', *zoom)
add('L element 2', lathe('Element 2', lens_element(1.6, 1.9, .25, .22, .25), LC, 'glass_in', segs=96),
    lathe('Iris', ring(.7, 2.1, 2.45, 2.5, .002), LC, 'black', segs=9))
add('L index', lathe('Index band', ring(3.0, 3.38, 3.1, 3.25, .02), LC, 'lens'),
    rbox('Zoom index line', (.03, .12, .02), (MCX + 3.38 * cos(radians(66)), FL - 3.175, MCZ + 3.38 * sin(radians(66))), 'white', 0))
add('L control', lathe('Control ring', ring(2.95, 3.4, 3.25, 3.95, .03), LC, 'lens', segs=480, ribs=({2, 3}, .022, 1)))
add('L element 1', lathe('Element 1', lens_element(1.95, 3.45, .28, .25, .18), LC, 'glass_in', segs=96))
front = [lathe('Front barrel', [(2.9, 3.95), (3.35, 3.95), (3.35, 4.5), (3.25, 4.65), (2.95, 4.65), (2.95, 4.4),
                                (2.15, 4.4), (2.15, 4.05), (2.9, 4.05)], LC, 'lens', closed=True)]
front += ring_text('Rim text', 'ZOOM LENS RF 24-50mm 1:4.5-6.3 IS STM', 'Arial.ttf', 'white',
                   (MCX, FL - 4.405, MCZ), 2.56, .1, top=True, spacing=.025)
front += ring_text('Rim brand', 'Canon', 'Georgia Bold.ttf', 'white', (MCX, FL - 4.405, MCZ), 2.56, .12, top=False)
add('L front', *front)
add('L glass', lathe('Front element', dome(2.15, .15, .32), (MCX, FL - 4.05, MCZ), 'glass', segs=160))

# ================================================================== ASSEMBLY
root = bpy.data.objects.new('R8 v2 | rotate me', None)
scene.collection.objects.link(root)
throat.parent = root

def centre(obs):
    pts = [o.matrix_world @ Vector(c) for o in obs if o.type in {'MESH', 'FONT'} for c in o.bound_box]
    return sum(pts, Vector()) / len(pts)

groups = {}
bpy.context.view_layer.update()
for name, obs in parts.items():     # nothing is parented or rotated yet, so a plain offset is exact
    g = bpy.data.objects.new(f'Group | {name}', None)
    scene.collection.objects.link(g)
    g.parent = root
    g.location = Vector(HINGE) if name == 'screen' else centre(obs)
    for o in obs:
        o.parent = g
        o.location -= g.location
    groups[name] = g

L = Vector((0, -1, 0))              # lens axis
# group: (offset, rotation offset, start frame, duration)
PLAN = {
    'core':         ((0, 0, 0), (0, 0, 0), 0, 1),
    'screen':       ((1.5, 7.5, -.5), (0, 0, -.6), 0, 20),
    'hump':         ((0, 1.0, 5.5), (.35, 0, 0), 2, 20),
    'battery':      ((0, 0, -7.5), (0, 0, .5), 3, 19),
    'back buttons': ((-1.5, 5.0, 1.0), (0, 0, 0), 4, 18),
    'sd':           ((-1.0, 0, -10.5), (0, 0, -.6), 5, 17),
    'sensor':       (L * 3.0, (0, 0, 0), 6, 18),
    'mode dial':    ((0, 0, 4.0), (0, 0, 2.5), 6, 20),
    'main dial':    ((0, -.5, 3.6), (0, 0, -2.5), 7, 19),
    'shutter':      ((0, -.8, 4.6), (0, 0, 1.5), 8, 18),
    'm-fn':         ((0, -.4, 3.2), (0, 0, 0), 9, 17),
    'record':       ((0, 0, 3.0), (0, 0, 0), 9, 17),
    'power':        ((0, .5, 3.4), (0, 0, 2.0), 10, 18),
    'photo-video':  ((0, .3, 3.2), (0, 0, -2.0), 10, 18),
    'mount':        (L * 3.6, (0, 1.2, 0), 8, 18),
    'L bayonet':    (L * 5.0, (0, 1.0, 0), 10, 16),
    'L rear':       (L * 6.4, (0, -.6, 0), 12, 16),
    'L zoom':       (L * 8.0, (0, -1.4, 0), 14, 16),
    'L element 2':  (L * 9.6, (0, 0, 0), 16, 16),
    'L index':      (L * 10.8, (0, .8, 0), 18, 16),
    'L control':    (L * 12.0, (0, 1.6, 0), 20, 16),
    'L element 1':  (L * 13.4, (0, 0, 0), 22, 16),
    'L front':      (L * 14.8, (0, -1.0, 0), 24, 16),
    'L glass':      (L * 16.4, (0, 0, 0), 26, 16),
}

def ease(t):
    t = max(0., min(1., t))
    return 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2

def smooth(t):
    t = max(0., min(1., t))
    return t * t * (3 - 2 * t)

def hinge_angle(f):                # flip the screen out while the "flip screen" caption shows
    return -pi * (ease((f - 28) / 8) - ease((f - 42) / 8))

def yaw(f):                        # side-on exploded view -> classic three-quarter front
    keys = [(0, 48), (14, 42), (30, 2), (39, -24), (48, -20), (62, -6), (79, -14)]
    for (f0, a0), (f1, a1) in zip(keys, keys[1:]):
        if f <= f1:
            return radians(a0 + (a1 - a0) * smooth((f - f0) / (f1 - f0)))
    return radians(keys[-1][1])

rests = {n: (g.location.copy(), Vector(g.rotation_euler)) for n, g in groups.items()}
for f in range(FRAMES):
    for name, g in groups.items():
        off, rot, start, dur = PLAN[name]
        k = 1 - ease((f - start) / dur)
        loc0, rot0 = rests[name]
        g.location = loc0 + Vector(off) * k
        r = rot0 + Vector(rot) * k
        if name == 'screen':
            r.z += hinge_angle(f)
        g.rotation_euler = r
        g.keyframe_insert('location', frame=f + 1)
        g.keyframe_insert('rotation_euler', frame=f + 1)
    root.rotation_euler = (radians(14) * (1 - smooth(f / 40)), 0, yaw(f))
    root.location = (0, 0, 7.0 * (1 - smooth(f / 40)))    # parts float above the floor while apart
    root.keyframe_insert('rotation_euler', frame=f + 1)
    root.keyframe_insert('location', frame=f + 1)

# ======================================================= CAMERA, LIGHT, FLOOR
cam = bpy.data.objects.new('Camera | auto-framed', bpy.data.cameras.new('Camera'))
scene.collection.objects.link(cam); scene.camera = cam
cam.data.lens, cam.data.sensor_width = 100, 36
target = bpy.data.objects.new('Camera target', None); scene.collection.objects.link(target)
tr = cam.constraints.new('TRACK_TO'); tr.target, tr.track_axis, tr.up_axis = target, 'TRACK_NEGATIVE_Z', 'UP_Y'

TO_CAM = Vector((-.38, -.92, .34)).normalized()     # front-left, slightly above (like the reference)
view = -TO_CAM
right = view.cross(Vector((0, 0, 1))).normalized()
up = right.cross(view)
tan_half = 18 / 100
visible = [o for o in scene.objects if o.type in {'MESH', 'FONT'} and not o.hide_render]

fits = []
for f in range(FRAMES):
    scene.frame_set(f + 1)
    pts = [o.matrix_world @ Vector(c) for o in visible for c in o.bound_box]
    rs, us = [p.dot(right) for p in pts], [p.dot(up) for p in pts]
    t = right * (min(rs) + max(rs)) / 2 + up * (min(us) + max(us)) / 2 + view * sum(p.dot(view) for p in pts) / len(pts)
    margin = .8
    dist = max(max(abs((p - t).dot(right)), abs((p - t).dot(up))) / (tan_half * margin) - (p - t).dot(view) for p in pts)
    fits.append((t, dist))
for f in range(FRAMES):                              # light smoothing so the framing glides
    win = fits[max(0, f - 4): f + 5]
    t = sum((w[0] for w in win), Vector()) / len(win)
    d = sum(w[1] for w in win) / len(win)
    target.location = t; cam.location = t + TO_CAM * d
    target.keyframe_insert('location', frame=f + 1); cam.keyframe_insert('location', frame=f + 1)

floor = bpy.data.objects.new('Shadow catcher', bpy.data.meshes.new('floor'))
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=300); bm.to_mesh(floor.data); bm.free()
floor.location.z = 0                 # the body sits on its base plate; the 24-50 clears the floor
floor.is_shadow_catcher = True
scene.collection.objects.link(floor)

def area(name, loc, look, energy, size, size_y=None, color=(1, 1, 1)):
    lt = bpy.data.lights.new(name, 'AREA'); lt.energy, lt.color = energy, color
    if size_y: lt.shape, lt.size, lt.size_y = 'RECTANGLE', size, size_y
    else: lt.shape, lt.size = 'DISK', size
    ob = bpy.data.objects.new(name, lt); scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    if name.startswith('Rim'):
        lt.use_shadow = False

area('Key | big softbox', (-55, -45, 70), (0, 0, 3), 26000, 60, 40, (1, .96, .9))
area('Top | overhead scrim', (0, 5, 90), (0, 0, 3), 16000, 90, 70)
area('Rim | right strip', (60, 35, 28), (0, 0, 4), 11000, 8, 70, (.92, .96, 1))
area('Rim | left strip', (-62, 40, 25), (0, 0, 4), 8000, 8, 70)
area('Front | lens catchlight', (12, -85, 12), (0, 0, 3), 3500, 28)

world = bpy.data.worlds.new('Studio'); scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs[0].default_value = (.66, .64, .6, 1); bg.inputs[1].default_value = .32

# ===================================================================== RENDER
r = scene.render
r.engine = 'CYCLES'
r.resolution_x = r.resolution_y = 1100
r.resolution_percentage = 50 if MODE == 'preview' else 100
r.film_transparent = True
r.image_settings.file_format, r.image_settings.color_mode = 'PNG', 'RGBA'
r.use_persistent_data = True
c = scene.cycles
c.samples = 40 if MODE == 'preview' else 160
c.use_adaptive_sampling, c.adaptive_threshold = True, .02
c.use_denoising = True
c.max_bounces, c.transmission_bounces, c.glossy_bounces, c.transparent_max_bounces = 16, 14, 8, 16
c.caustics_reflective = c.caustics_refractive = False
if os.getenv('R8_CPU') != '1':
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'; prefs.get_devices()
        for dev in prefs.devices: dev.use = dev.type == 'METAL'
        c.device = 'GPU'
    except Exception as e:
        print('GPU unavailable, using CPU:', e)
scene.view_settings.view_transform = 'AgX'
try:
    scene.view_settings.look = 'AgX - Medium High Contrast'
except TypeError:
    pass
scene.frame_start, scene.frame_end = 1, FRAMES
scene.frame_set(63)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, 'canon-r8-v2.blend'))
if MODE in {'preview', 'full'}:
    out = os.path.join(ROOT, 'r8v2-preview' if MODE == 'preview' else 'r8v2-frames')
    os.makedirs(out, exist_ok=True)
    for i in (PREVIEW_FRAMES if MODE == 'preview' else range(FRAMES)):
        dest = os.path.join(out, f'r8_{i:04}.png')
        if os.getenv('R8_RESUME') == '1' and os.path.exists(dest): continue
        scene.frame_set(i + 1)
        r.filepath = dest
        bpy.ops.render.render(write_still=True)
        print(f'R8 V2 FRAME {i + 1}/{FRAMES}', flush=True)
