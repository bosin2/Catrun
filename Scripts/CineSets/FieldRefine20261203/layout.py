"""Field grass and a sheltered meadow edge, in the existing Cine_Field centimetre coordinates.

Run "python -B layout.py" for a deterministic geometry check outside Unreal.
"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if __name__ == '__main__':
    # meshlib's geometry helpers use ordinary Python. Only its unused editor bridge
    # looks up this name on import; there is no fake editor/asset authoring path.
    from types import SimpleNamespace
    sys.modules.setdefault('unreal', SimpleNamespace(GeometryScript_List=None))

import meshlib as ml
from field_background_layout import EXISTING_TREES, ROCK, fbm, ground_z, vnoise


# Follows the stand and kneel marks, then releases into the clearing beside the cat.
APPROACH = ((-436, 111), (-370, 124), (-311, 120), (-252, 96), (-210, 70),
            (-171, 31), (-130, -2), (-95, -18), (-63, -20), (-34, -12))
# Guard volumes around the optical paths end at their subject planes.
SIGHTLINES = (((156, -52), (0, 0)), ((90, -60), (-40, 15)),
              ((150, -95), (5, 8)), ((-25, -330), (-45, 0)))
FRAME = (64, -79)


def smooth(lo, hi, x):
    t = max(0., min(1., (x - lo) / (hi - lo)))
    return t * t * (3. - 2. * t)


def segment_distance(x, y, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0., min(1., ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - a[0] - t * dx, y - a[1] - t * dy)


def masks(x, y):
    r = math.hypot(x, y)
    edge = 13. * (vnoise(x / 52., y / 52., 8) - .5)
    clearing = smooth(.62, 1.38, math.hypot((x + 18) / 108., (y + 3) / 75.) + edge / 94.)
    if x < 30 and x > -515 and -110 < y < 230:
        distance = min(segment_distance(x, y, a, b) for a, b in zip(APPROACH, APPROACH[1:]))
        path = smooth(9, 49, distance + edge)
    else:
        path = 1.
    if r < 400:
        sight = smooth(13, 42, min(segment_distance(x, y, a, b) for a, b in SIGHTLINES))
    else:
        sight = 1.
    return min(clearing, path, sight), smooth(250, 970, r)


def excluded(x, y):
    if math.dist((x, y), ROCK) < 33 or any(math.dist((x, y), t) < 31 for t in EXISTING_TREES):
        return True
    return any(math.dist((x, y), cam) < 17 for cam, _ in SIGHTLINES)


def blade(mesh, x, y, h, width, yaw, lean, variation, dry):
    dx, dy = math.cos(yaw), math.sin(yaw)
    z = ground_z(x, y) - .65
    ids = []
    for f, taper in ((0., 1.), (.60, .54)):
        bend = h * lean * f * f
        px, py = x + dx * bend, y + dy * bend
        col = (f, variation, dry, 1.)
        ids.extend(mesh.add_v((px - dy * side * width, py + dx * side * width, z + h * f), col)
                   for side in (-taper, taper))
    tip = mesh.add_v((x + dx * h * lean, y + dy * h * lean, z + h), (1., variation, dry, 1.))
    a, b, c, d = ids
    mesh.tri(a, b, d)
    mesh.tri(a, d, c)
    mesh.tri(c, d, tip)


def grow_meadow():
    near, mid = ml.Mesh(), ml.Mesh()
    rng = random.Random(30216)
    # One jittered lattice spanning both packages. Only the final blade root
    # determines mesh membership, so clumps can straddle the 420 cm seam.
    for i in range(-79, 80):
        for j in range(-79, 80):
            x, y = (i + rng.random() - .5) * 14, (j + rng.random() - .5) * 14
            if math.hypot(x, y) > 1112:
                continue
            open_mask, outer = masks(x, y)
            patch = smooth(.25, .76, fbm(x / 126., y / 126., 38))
            keep = (.12 + .69 * patch) * (.25 + .75 * open_mask) * (1. - .55 * outer)
            if rng.random() > keep:
                continue
            angle = rng.uniform(-math.pi, math.pi)
            height = rng.uniform(17, 35) * (.68 + .78 * patch + .15 * outer)
            variation = rng.uniform(.12, .84)
            for _ in range(rng.randint(5, 9)):
                turn = rng.uniform(-math.pi, math.pi)
                spread = math.sqrt(rng.random()) * rng.uniform(3., 11.)
                bx, by = x + spread * math.cos(turn), y + spread * math.sin(turn)
                radius = math.hypot(bx, by)
                if radius > 1100 or excluded(bx, by):
                    continue
                openness, _ = masks(bx, by)
                h = (3.4 + height * openness) * rng.uniform(.70, 1.12)
                yaw = angle + .58 * math.sin(turn - angle) + rng.uniform(-.50, .50)
                blade(near if radius < 420 else mid, bx, by, h, rng.uniform(.75, 1.65),
                      yaw, .11 + openness * rng.uniform(.20, .46),
                      variation + rng.uniform(-.11, .11), rng.uniform(0., .27) * patch)
    return near, mid


def framing_clump():
    # The ends stay outside C03/C04's central eyelines. Narrow fans leave
    # small triangular windows among the leaves at the side of the EA/C05 view.
    m, rng = ml.Mesh(), random.Random(456)
    for ox, oy, height in ((-6, 1, 22), (0, -4, 29), (5, 3, 16)):
        for _ in range(8):
            x = FRAME[0] + ox + rng.uniform(-2., 2.)
            y = FRAME[1] + oy + rng.uniform(-2., 2.)
            blade(m, x, y, height * rng.uniform(.63, 1.), rng.uniform(.9, 1.65),
                  rng.uniform(2.4, 4.85), rng.uniform(.20, .38), rng.uniform(.27, .81), rng.uniform(.02, .31))
    return m


def rock_and_log():
    m, rng = ml.Mesh(), random.Random(656)
    def seat(x, y, above):
        return x, y, ground_z(x, y) + above
    bark = (.064, .043, .029, 1)
    start, end = seat(-292, 395, 10), seat(-213, 365, 6)
    ml.segment(m, start, end, 13, 7.5, bark, sides=7, rng=rng, cj=.20)
    ml.segment(m, seat(-252, 380, 13), seat(-266, 392, 30), 4.5, 1.3, bark, sides=5)
    for x, y, size, flat in ((-305, 401, 34, .78), (-323, 388, 20, .63), (-286, 382, 12, .58)):
        ml.ico(m, seat(x, y, size * .23), size, (.101, .108, .078, 1),
               scale=(1.22, .85, flat), sub_div=1 if size >= 30 else 0, rng=rng, noise=.16, cj=.12, yaw=23.)
    return m


def original_blades(r0, r1, density, seed):
    """Replay original build_grass candidate filter and RNG advances, without building the old meshes."""
    rng = random.Random(seed)
    count = int((math.pi * (r1 * r1 - r0 * r0) / 10000.) * density)
    kept = 0
    for _ in range(count):
        r = math.sqrt(rng.uniform(r0 * r0, r1 * r1))
        a = rng.uniform(0., 2. * math.pi)
        x, y = r * math.cos(a), r * math.sin(a)
        if math.dist((x, y), ROCK) < 34 * .9 or any(math.dist((x, y), t) < 30 for t in EXISTING_TREES):
            continue
        if rng.random() > .35 + .75 * fbm(x / 90., y / 90., 77):
            continue
        rng.random()  # height
        if math.hypot(x, y) < 45 and rng.random() < .55:
            continue
        for _ in range(5):
            rng.random()  # width, yaw, bend, variation, dryness
        kept += 1
    return kept


def validate_mesh(m, grass):
    assert len(m.v) == len(m.c) and m.t
    assert all(len(p) == 3 and all(map(math.isfinite, p)) for p in m.v)
    assert all(len(c) == 4 and all(0 <= v <= 1 for v in c) for c in m.c)
    for a, b, c in m.t:
        assert min(a, b, c) >= 0 and max(a, b, c) < len(m.v)
        u, v = ml.sub(m.v[b], m.v[a]), ml.sub(m.v[c], m.v[a])
        assert sum((u[i] * v[(i+1)%3] - u[(i+1)%3] * v[i]) ** 2 for i in range(3)) > 1e-10
    if grass:
        for i in range(0, len(m.v), 5):
            colors = m.c[i:i+5]
            assert [c[0] for c in colors] == [0., 0., .6, .6, 1.]
            assert all(c[1:] == colors[0][1:] for c in colors)


def build_all():
    near, mid = grow_meadow()
    meshes = {'near': near, 'mid': mid, 'frame': framing_clump(), 'accent': rock_and_log()}
    for key, mesh in meshes.items():
        validate_mesh(mesh, key != 'accent')
    for a in range(0, 360, 3):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        left, right = masks(419.99 * ca, 419.99 * sa), masks(420.01 * ca, 420.01 * sa)
        assert max(abs(x-y) for x, y in zip(left, right)) < .005
    assert all(masks(*p)[0] < .06 for p in (*APPROACH[1:-1], (0., 0.)))
    assert masks(-240, -240)[0] == 1.
    short, tall = 0, 0
    for key in ('near', 'mid', 'frame'):
        m = meshes[key]
        for i in range(0, len(m.v), 5):
            a, b, tip = m.v[i], m.v[i+1], m.v[i+4]
            x, y = (a[0]+b[0])*.5, (a[1]+b[1])*.5
            assert not excluded(x, y)
            if key != 'frame':
                assert (math.hypot(x, y) < 420) == (key == 'near')
                if masks(x, y)[0] < .06:
                    short += 1
                    assert tip[2] - a[2] < 8
                elif tip[2] - a[2] > 34:
                    tall += 1
            else:
                assert all(segment_distance(p[0], p[1], start, end) > 18
                           for p in m.v[i:i+5] for start, end in SIGHTLINES)
    assert short and tall
    lane_heights = {}
    for name, (camera, subject) in zip(('C03', 'C04'), SIGHTLINES):
        # Absolute vertex elevation within 13 cm of the whole shot axis,
        # including blade tips leaning in from outside the guarded strip.
        heights = [z for mesh in (near, meshes['frame']) for x, y, z in mesh.v
                   if segment_distance(x, y, camera, subject) < 13]
        lane_heights[name] = max(heights)
        assert lane_heights[name] < 8
    old = {'near': 5 * original_blades(0, 420, 520, 101), 'mid': 5 * original_blades(420, 1100, 150, 202)}
    stats = {k: {'vertices': len(m.v), 'triangles': len(m.t)} for k, m in meshes.items()}
    new = len(near.t) + len(mid.t)
    assert new < .75 * sum(old.values())
    return meshes, {'meshes': stats, 'original_grass_triangles': old, 'new_grass_triangles': new,
                    'short_core_blades': short, 'tall_perimeter_blades': tall,
                    'max_grass_elevation_in_camera_lanes_cm': lane_heights,
                    'net_triangle_delta_including_accents': sum(len(m.t) for m in meshes.values()) - sum(old.values())}


if __name__ == '__main__':
    import json
    print(json.dumps(build_all()[1], indent=2))
