"""Cine_Field background (mid/far depth) layout — pure geometry, no editor side effects (2026-12-02, Claude).

Why: every principal camera (C03/C04/C05/C05b/EA/Overview) looks into the azimuth sector ~90..165 deg from the cat
spot and sees one flat grass carpet running to a straight horizon. Fog cannot create silhouettes; the scene needs
layers that differ in height, shape and distance:
  L1 meadow transition (6-15 m): tall uneven tufts + a few shrubs, breaking the 'mown lawn' height    (grass material)
  L2 woodland edge (19-30 m): discontinuous broadleaf/conifer clusters with shrubs at their feet       (vertex-lit)
  L3 rolling ridges (29-60 m): low-poly terrain bands whose crests break the horizon line             (vertex-lit)
  L4 far forest line (on the first ridge crest, 36-48 m): small conifer silhouettes for a treeline    (vertex-lit)
Constraint: OpeningEnding.md:36 — not outside the castle gate, no castle exterior. Natural landscape only.
Acting area 0-3 m and every camera's foreground sector (az -120..20 deg, where the cameras stand) stay clear.

Import with the `meshlib` Mesh helper. Never imports author_field.py (its import runs main()).
Coordinates cm, azimuth deg = atan2(y, x) from the cat spot (origin).
"""
import math
import random

import meshlib as ml

# ---------------------------------------------------------------- copied pure formulas from author_field.py
def vnoise(x, y, seed=0):
    def h(i, j):
        n = (i * 374761393 + j * 668265263 + seed * 1442695041) & 0xffffffff
        n = (n ^ (n >> 13)) * 1274126177 & 0xffffffff
        return ((n ^ (n >> 16)) & 0xffff) / 65535.
    xi, yi = math.floor(x), math.floor(y); xf, yf = x - xi, y - yi
    sx, sy = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    a, b, c, d = h(xi, yi), h(xi + 1, yi), h(xi, yi + 1), h(xi + 1, yi + 1)
    return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy


def fbm(x, y, seed=0, octaves=3):
    s, amp, f, tot = 0., 1., 1., 0.
    for o in range(octaves):
        s += vnoise(x * f, y * f, seed + o * 17) * amp; tot += amp; amp *= .5; f *= 2
    return s / tot


def ground_z(x, y):
    """Identical to author_field.ground_z (ground mesh radius 3200)."""
    r = math.hypot(x, y)
    base = (fbm(x / 600., y / 600., 3) - .5) * 22.
    near = min(1., max(0., (r - 150.) / 600.))
    swell = (fbm(x / 1500., y / 1500., 9) - .35) * 140. * min(1., max(0., (r - 900.) / 1200.))
    return base * near + swell


# ---------------------------------------------------------------- sector helpers
EXISTING_TREES = [(-620., 230.), (-470., -560.)]   # keep clear of the original two trees
ROCK = (38., 34.)


def az_of(x, y):
    return math.degrees(math.atan2(y, x)) % 360.


def in_sector(az, lo, hi):
    az %= 360.; lo %= 360.; hi %= 360.
    return lo <= az <= hi if lo <= hi else (az >= lo or az <= hi)


def polar(r, az):
    a = math.radians(az)
    return r * math.cos(a), r * math.sin(a)


def background_weight(az):
    """1 in the camera-facing sector (~95..165 deg), easing to ~.25 behind the cameras."""
    d = abs(((az - 130.) + 180.) % 360. - 180.)          # angular distance to 130 deg
    return .25 + .75 * max(0., min(1., (115. - d) / 55.))


# ---------------------------------------------------------------- props
LEAF = [(.028, .052, .020, 1), (.035, .060, .022, 1), (.024, .044, .024, 1), (.040, .056, .020, 1)]
CONIFER = (.016, .034, .020, 1)
BARK = (.035, .030, .026, 1)
SHRUB = (.026, .046, .018, 1)


def broadleaf(m, base, h, rng):
    top = ml.add(base, (rng.uniform(-.04, .04) * h, rng.uniform(-.04, .04) * h, h * .58))
    ml.segment(m, ml.add(base, (0, 0, -25)), top, h * .042, h * .026, BARK, sides=6, rng=rng, cj=.15)
    leaf = rng.choice(LEAF)
    clusters = [(top, h * rng.uniform(.22, .3))]
    for k in range(rng.randint(3, 5)):
        a = rng.uniform(0, 360); z = h * rng.uniform(.4, .62)
        s = ml.add(base, (0, 0, z))
        e = ml.add(s, ml.add(ml.rot_z((h * rng.uniform(.14, .26), 0, 0), a), (0, 0, h * rng.uniform(.1, .22))))
        ml.segment(m, s, e, h * .014, h * .006, BARK, sides=4, rng=rng, cj=.15, cap=False)
        clusters.append((e, h * rng.uniform(.13, .2)))
    for c, r in clusters:
        ml.ico(m, ml.add(c, (0, 0, r * .25)), r, leaf, scale=(1, 1, rng.uniform(.7, .9)), sub_div=1, rng=rng, noise=.22, cj=.22,
               yaw=rng.uniform(0, 360))


def conifer(m, base, h, rng, sides=6, tiers=3):
    ml.segment(m, ml.add(base, (0, 0, -20)), ml.add(base, (0, 0, h * .3)), h * .03, h * .022, BARK, sides=5, rng=rng, cj=.1)
    for t in range(tiers):
        f0 = .18 + t * (.7 / tiers)
        r = h * (.3 - t * .07) * rng.uniform(.9, 1.1)
        ml.segment(m, ml.add(base, (0, 0, h * f0)), ml.add(base, (0, 0, h * (f0 + .42))), r, .01, CONIFER, sides=sides, rng=rng, cj=.18)


def shrub(m, base, s, rng, col=SHRUB):
    for k in range(rng.randint(2, 3)):
        off = (rng.uniform(-.5, .5) * s, rng.uniform(-.5, .5) * s, s * rng.uniform(.25, .45))
        ml.ico(m, ml.add(base, off), s * rng.uniform(.45, .7), col, scale=(1.2, 1.1, .7), sub_div=0, rng=rng, noise=.25, cj=.25,
               yaw=rng.uniform(0, 360))


def clear_of_existing(x, y, d):
    return all(math.hypot(x - tx, y - ty) > d for tx, ty in EXISTING_TREES) and math.hypot(x - ROCK[0], y - ROCK[1]) > 300


# ---------------------------------------------------------------- L2 woodland edge
def build_woodland(seed=2012):
    """Clusters of 2-6 trees along r 1300-2400 with real gaps between clusters. Denser/closer in the camera sector."""
    rng = random.Random(seed); m = ml.Mesh(); placed = []
    # Gaps are deliberate windows on the main lines of sight: C05 (~93 deg) and EA/C04/Overview (~145 deg)
    # look through to the ridges; clusters frame them from the sides.
    centers = [(48, 2500), (72, 2150), (118, 2300), (128, 2750), (162, 2200), (176, 2650),
               (198, 2400), (222, 2700), (250, 2800), (18, 2800), (-15, 2850)]
    for az, r in centers:
        n = rng.randint(2, 6) if background_weight(az) > .6 else rng.randint(1, 3)
        cx, cy = polar(r, az)
        for k in range(n):
            x, y = cx + rng.uniform(-330, 330), cy + rng.uniform(-330, 330)
            if not clear_of_existing(x, y, 350) or not 1900 < math.hypot(x, y) < 3050:
                continue
            base = (x, y, ground_z(x, y))
            if rng.random() < .3:
                h = rng.uniform(650, 1100); conifer(m, base, h, rng); kind = 'conifer'
            else:
                h = rng.uniform(480, 900); broadleaf(m, base, h, rng); kind = 'broadleaf'
            placed.append({'kind': kind, 'x': round(x), 'y': round(y), 'h': round(h)})
        for k in range(rng.randint(2, 4)):
            x, y = cx + rng.uniform(-500, 500), cy + rng.uniform(-500, 500)
            if clear_of_existing(x, y, 200) and 1700 < math.hypot(x, y) < 3100:
                shrub(m, (x, y, ground_z(x, y)), rng.uniform(80, 170), rng); placed.append({'kind': 'shrub', 'x': round(x), 'y': round(y)})
    return m, placed


# ---------------------------------------------------------------- L1 meadow transition
def build_meadow_tufts(seed=707):
    """Tall uneven tufts (50-110 cm) r 550-1500 in the background sector only. Vertex colours follow the grass
    material contract: R = height along blade, G = variation, B = dryness (more dry seed heads than the lawn)."""
    rng = random.Random(seed); m = ml.Mesh(); count = 0
    for i in range(260):
        az = rng.uniform(35, 225)
        if rng.random() > background_weight(az):
            continue
        r = rng.uniform(550, 1500); x, y = polar(r, az)
        if not clear_of_existing(x, y, 120):
            continue
        z = ground_z(x, y) - 1; dry = max(0., rng.random() - .45) * 1.6; var = rng.random()
        hh = rng.uniform(50, 110)
        for b in range(rng.randint(9, 15)):
            bx, by = x + rng.gauss(0, 9), y + rng.gauss(0, 9)
            h = hh * rng.uniform(.6, 1.1); yaw = rng.uniform(0, 360); w = rng.uniform(.8, 1.4)
            d = ml.rot_z((1, 0, 0), yaw); side = ml.rot_z((0, 1, 0), yaw); bend = rng.uniform(.15, .5) * h
            ids = []
            for f in (0., .5, .85):
                off = ml.add((bx, by, z), ml.add(ml.mul(d, bend * f * f), (0, 0, h * f)))
                ww = w * (1 - f) + .05
                ids.append((m.add_v(ml.add(off, ml.mul(side, -ww)), (f, var, dry, 1)), m.add_v(ml.add(off, ml.mul(side, ww)), (f, var, dry, 1))))
            tip = m.add_v(ml.add((bx, by, z), ml.add(ml.mul(d, bend), (0, 0, h))), (1., var, dry, 1))
            for k in range(len(ids) - 1):
                (a, b2), (c, dd) = ids[k], ids[k + 1]
                m.tri(a, b2, dd); m.tri(a, dd, c)
            m.tri(ids[-1][0], ids[-1][1], tip)
        count += 1
    return m, count


def build_transition_shrubs(seed=88):
    rng = random.Random(seed); m = ml.Mesh(); n = 0
    for az, r in ((70, 820), (96, 1050), (122, 760), (141, 1180), (160, 900), (186, 1120), (205, 840), (110, 1350)):
        x, y = polar(r + rng.uniform(-80, 80), az + rng.uniform(-4, 4))
        if clear_of_existing(x, y, 200):
            shrub(m, (x, y, ground_z(x, y)), rng.uniform(55, 110), rng); n += 1
    for az, r in ((88, 1250), (150, 1400), (178, 980), (60, 1450)):
        x, y = polar(r, az)
        ml.ico(m, (x, y, ground_z(x, y) + 4), rng.uniform(22, 45), (.10, .097, .09, 1), scale=(1.2, .9, .6), sub_div=1, rng=rng, noise=.2, cj=.18,
               yaw=rng.uniform(0, 360)); n += 1
    return m, n


# ---------------------------------------------------------------- L3 ridges
def ridge_height(r, az):
    """Raw ridge profile (two crests). NOT zero at r 2950: ridge_vertex multiplies it by ridge_ramp(). Higher in the camera sector."""
    w = background_weight(az)
    t = max(0., r - 2950.)
    a = math.radians(az)
    n1 = fbm(math.cos(a) * 3.2 + 10, math.sin(a) * 3.2 + 10, 51)
    n2 = fbm(math.cos(a) * 7.0 + 30, math.sin(a) * 7.0 + 30, 77)
    crest1 = (350 + 650 * n1) * w * math.exp(-((r - 3900.) / 650.) ** 2)
    crest2 = (900 + 1500 * n2) * (.45 + .55 * w) * min(1., max(0., (r - 3900.) / 1700.))
    rise = min(1., t / 700.) * (60 + 140 * n2)
    return crest1 + crest2 + rise


RIDGE_RADII = [2950, 3100, 3300, 3550, 3800, 4050, 4350, 4700, 5100, 5550, 6000, 6500]
RIDGE_STEPS = 120
RIDGE_SINK = 20.          # inner ring sits exactly this far under the existing ground
RIDGE_RAMP = (2950., 3550.)


def ridge_ramp(r):
    """0 at the inner ring, 1 from 3550 cm on (smoothstep). Multiplies ridge height and fades the sink out."""
    t = min(1., max(0., (r - RIDGE_RAMP[0]) / (RIDGE_RAMP[1] - RIDGE_RAMP[0])))
    return t * t * (3 - 2 * t)


def ridge_vertex(i, j):
    """Vertex (ring i, step j) of the ridge band. Ring 0 == ground_z(x, y) - RIDGE_SINK exactly, then a smooth ramp:
    z = ground_z(x, y) - SINK * (1 - ramp) + ramp * ridge_height. ground_z is the same analytic surface the existing
    ground mesh samples, so the joint follows the existing terrain; the outer silhouette (ramp = 1) is unchanged."""
    r = RIDGE_RADII[i]; az = j * 360. / RIDGE_STEPS
    x, y = polar(r, az)
    if i == 0:
        return (x, y, ground_z(x, y) - RIDGE_SINK)
    k = ridge_ramp(r)
    return (x, y, ground_z(x, y) - RIDGE_SINK * (1 - k) + k * ridge_height(r, az))


def ridge_grid():
    return [[ridge_vertex(i, j) for j in range(RIDGE_STEPS)] for i in range(len(RIDGE_RADII))]


def ridge_cells(grid):
    """Yield the exact triangles of the ridge mesh (same split as build_ridges)."""
    for i in range(len(RIDGE_RADII) - 1):
        for j in range(RIDGE_STEPS):
            j2 = (j + 1) % RIDGE_STEPS
            p00, p01, p10, p11 = grid[i][j], grid[i][j2], grid[i + 1][j], grid[i + 1][j2]
            yield i, j, (p00, p11, p10), (p00, p01, p11)


def build_ridges(grid=None):
    """Polar low-poly band r 2950..6500, full 360 deg, faceted."""
    grid = grid or ridge_grid(); m = ml.Mesh()
    for i, j, t0, t1 in ridge_cells(grid):
        f = i / (len(RIDGE_RADII) - 2)
        col = (.030 - .012 * f, .040 - .012 * f, .020 - .006 * f, 1)
        m.flat_tri(*t0, col); m.flat_tri(*t1, col)
    return m


def _bary_z(p, tri):
    (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = tri
    d = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    if abs(d) < 1e-9:
        return None
    a = ((y2 - y3) * (p[0] - x3) + (x3 - x2) * (p[1] - y3)) / d
    b = ((y3 - y1) * (p[0] - x3) + (x1 - x3) * (p[1] - y3)) / d
    c = 1 - a - b
    if min(a, b, c) < -1e-6:
        return None
    return a * z1 + b * z2 + c * z3


def ridge_surface_z(grid, x, y):
    """Height of the ACTUAL triangulated ridge mesh at (x, y) (barycentric on the generated triangles)."""
    r = math.hypot(x, y); az = az_of(x, y)
    i0 = max(0, min(len(RIDGE_RADII) - 2, max(k for k in range(len(RIDGE_RADII) - 1) if RIDGE_RADII[k] <= max(r, RIDGE_RADII[0]))))
    j0 = int(az / (360. / RIDGE_STEPS))
    for i in (i0, i0 - 1, i0 + 1):
        if not 0 <= i < len(RIDGE_RADII) - 1:
            continue
        for j in (j0, j0 - 1, j0 + 1):
            j %= RIDGE_STEPS; j2 = (j + 1) % RIDGE_STEPS
            p00, p01, p10, p11 = grid[i][j], grid[i][j2], grid[i + 1][j], grid[i + 1][j2]
            for tri in ((p00, p11, p10), (p00, p01, p11)):
                z = _bary_z((x, y), tri)
                if z is not None:
                    return z
    return None


FAR_TRUNK_SINK = 20.      # conifer() trunks start 20 cm under their base point (same as every other tree)


def build_far_forest(seed=4242, grid=None):
    """Small conifer silhouettes riding the first crest (r 3650-4400) in the camera sector, seated on the actual
    generated ridge triangles. Returns (mesh, count, seats) where seats lists every tree's grounding check."""
    grid = grid or ridge_grid()
    rng = random.Random(seed); m = ml.Mesh(); seats = []
    az = 40.
    while az < 230.:
        w = background_weight(az)
        if rng.random() < .25 + .7 * w and vnoise(az / 14., 3.1, 5) > .38:    # gaps: grouped stands, not a wall
            for k in range(rng.randint(2, 5)):
                r = rng.uniform(3650, 4400); a2 = az + rng.uniform(-1.2, 1.2)
                x, y = polar(r, a2)
                h = rng.uniform(600, 1300)
                z = ridge_surface_z(grid, x, y)
                assert z is not None, (x, y)
                # seat on the lowest surface point under the trunk footprint so no side of the trunk bottom floats
                tr = h * .03
                foot = [ridge_surface_z(grid, x + tr * math.cos(t), y + tr * math.sin(t)) for t in (0, 1.257, 2.513, 3.77, 5.027)]
                base_z = min([z] + [f for f in foot if f is not None])
                conifer(m, (x, y, base_z), h, rng, sides=5, tiers=2)
                worst = max((base_z - FAR_TRUNK_SINK) - f for f in [z] + [f for f in foot if f is not None])
                seats.append({'x': round(x, 1), 'y': round(y, 1), 'az': round(a2, 2), 'h': round(h), 'trunk_bottom_gap_max': worst})
        az += rng.uniform(1.6, 3.2)
    return m, len(seats), seats


def geometry_checks(grid=None, seats=None):
    """Invariants requested by the independent geometry review.
    inner: all 120 inner-ring vertices == ground_z - 20 cm (no floating edge over the existing terrain).
    edge:  at the existing ground's edge (r 3200) the ridge surface between vertices vs ground_z (overlap/lip size).
    seats: every far conifer trunk bottom is at or under the actual ridge surface (gap <= 0)."""
    grid = grid or ridge_grid()
    inner = [grid[0][j][2] - ground_z(grid[0][j][0], grid[0][j][1]) for j in range(RIDGE_STEPS)]
    edge = []
    for j in range(RIDGE_STEPS * 2):
        x, y = polar(3200., j * 180. / RIDGE_STEPS)
        z = ridge_surface_z(grid, x, y)
        edge.append(z - ground_z(x, y))
    out = {'inner_samples': len(inner), 'inner_min': min(inner), 'inner_max': max(inner),
           'inner_all_exact_minus20': all(abs(d + RIDGE_SINK) < 1e-6 for d in inner),
           'edge3200_min': min(edge), 'edge3200_max': max(edge)}
    if seats is not None:
        gaps = [s['trunk_bottom_gap_max'] for s in seats]
        out.update({'far_trees': len(gaps), 'far_trunk_gap_max': max(gaps), 'far_floating': sum(1 for g in gaps if g > 1e-6)})
    return out


def build_all():
    out = {}
    grid = ridge_grid()
    out['woodland'], placed = build_woodland()
    out['tufts'], tufts = build_meadow_tufts()
    out['shrubs'], shrubs = build_transition_shrubs()
    out['ridges'] = build_ridges(grid)
    out['farforest'], far, seats = build_far_forest(grid=grid)
    stats = {k: {'verts': len(v.v), 'tris': len(v.t)} for k, v in out.items()}
    stats['counts'] = {'woodland_items': len(placed), 'woodland_trees': sum(1 for p in placed if p['kind'] != 'shrub'),
                       'tufts': tufts, 'transition_shrubs_rocks': shrubs, 'far_conifers': far}
    stats['total_tris'] = sum(len(v.t) for v in out.values())
    stats['geometry_checks'] = geometry_checks(grid, seats)
    return out, placed, stats
