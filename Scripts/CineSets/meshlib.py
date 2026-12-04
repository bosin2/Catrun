"""Tiny procedural mesh builder -> UE StaticMesh via GeometryScript (2026-12-02 cine sets).
Geometry is built in plain Python lists (verts, tris, colors) and pushed in bulk."""
import math
import random

import unreal as u


class Mesh:
    def __init__(self):
        self.v, self.t, self.c = [], [], []

    def add_v(self, p, col):
        self.v.append(p); self.c.append(col)
        return len(self.v) - 1

    def tri(self, a, b, c):
        self.t.append((a, b, c))

    def flat_tri(self, pa, pb, pc, col):
        """Unshared verts -> faceted low-poly shading."""
        i = len(self.v)
        self.v += [pa, pb, pc]; self.c += [col, col, col]
        self.t.append((i, i + 1, i + 2))

    def flat_quad(self, pa, pb, pc, pd, col):
        self.flat_tri(pa, pb, pc, col); self.flat_tri(pa, pc, pd, col)

    def extend(self, other):
        o = len(self.v)
        self.v += other.v; self.c += other.c
        self.t += [(a + o, b + o, c + o) for a, b, c in other.t]


def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)


def rot_z(p, yaw_deg):
    r = math.radians(yaw_deg); c, s = math.cos(r), math.sin(r)
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2])


def rot_axis(p, axis, deg):
    """Rodrigues rotation of p around unit axis."""
    r = math.radians(deg); c, s = math.cos(r), math.sin(r)
    kx, ky, kz = axis; x, y, z = p
    d = kx * x + ky * y + kz * z
    cx, cy, cz = ky * z - kz * y, kz * x - kx * z, kx * y - ky * x
    return (x * c + cx * s + kx * d * (1 - c), y * c + cy * s + ky * d * (1 - c), z * c + cz * s + kz * d * (1 - c))


def jitter_col(col, rng, amt):
    f = 1 + rng.uniform(-amt, amt)
    return (col[0] * f, col[1] * f, col[2] * f, col[3] if len(col) > 3 else 1)


def flat_box(m, center, size, col, yaw=0.0, rng=None, cj=0.0):
    hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
    corners = [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz), (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]
    P = [add(rot_z(c, yaw), center) for c in corners]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    for f in faces:
        cc = jitter_col(col, rng, cj) if rng else col
        m.flat_quad(P[f[0]], P[f[1]], P[f[2]], P[f[3]], cc)


def segment(m, a, b, ra, rb, col, sides=6, rng=None, cj=0.0, cap=True):
    """Faceted tapered cylinder from point a to point b."""
    ax = sub(b, a); L = math.sqrt(ax[0] ** 2 + ax[1] ** 2 + ax[2] ** 2) or 1
    w = mul(ax, 1 / L)
    tmp = (1, 0, 0) if abs(w[0]) < .9 else (0, 1, 0)
    uvec = (w[1] * tmp[2] - w[2] * tmp[1], w[2] * tmp[0] - w[0] * tmp[2], w[0] * tmp[1] - w[1] * tmp[0])
    ul = math.sqrt(sum(x * x for x in uvec)); uvec = mul(uvec, 1 / ul)
    vvec = (w[1] * uvec[2] - w[2] * uvec[1], w[2] * uvec[0] - w[0] * uvec[2], w[0] * uvec[1] - w[1] * uvec[0])
    ring = lambda c, r, k: add(c, add(mul(uvec, r * math.cos(2 * math.pi * k / sides)), mul(vvec, r * math.sin(2 * math.pi * k / sides))))
    for k in range(sides):
        cc = jitter_col(col, rng, cj) if rng else col
        p0, p1, p2, p3 = ring(a, ra, k), ring(a, ra, k + 1), ring(b, rb, k + 1), ring(b, rb, k)
        m.flat_quad(p0, p1, p2, p3, cc)
        if cap:
            m.flat_tri(a, ring(a, ra, k + 1), ring(a, ra, k), cc)
            if rb > .01:
                m.flat_tri(b, ring(b, rb, k), ring(b, rb, k + 1), cc)


def ico(m, center, radius, col, scale=(1, 1, 1), sub_div=1, rng=None, noise=0.0, cj=0.0, yaw=0.0):
    """Faceted (optionally lumpy) icosphere."""
    t = (1 + 5 ** .5) / 2
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    V = [mul(p, 1 / math.sqrt(sum(x * x for x in p))) for p in V]
    for _ in range(sub_div):
        cache = {}
        def mid(i, j):
            k = (min(i, j), max(i, j))
            if k not in cache:
                p = mul(add(V[i], V[j]), .5); p = mul(p, 1 / math.sqrt(sum(x * x for x in p)))
                V.append(p); cache[k] = len(V) - 1
            return cache[k]
        nf = []
        for a, b, c in F:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        F = nf
    if rng and noise:
        V = [mul(p, 1 + rng.uniform(-noise, noise)) for p in V]
    P = [add(rot_z((p[0] * radius * scale[0], p[1] * radius * scale[1], p[2] * radius * scale[2]), yaw), center) for p in V]
    for a, b, c in F:
        cc = jitter_col(col, rng, cj) if rng else col
        m.flat_tri(P[a], P[c], P[b], cc)   # UE is left-handed: flip winding


# ---------------------------------------------------------------- push to UE
GL = u.GeometryScript_List


def to_dynamic(m):
    dm = u.DynamicMesh()
    pos = GL.convert_array_to_vector_list([u.Vector(*p) for p in m.v])
    u.GeometryScript_MeshEdits.add_vertices_to_mesh(dm, pos)
    tris = GL.convert_array_to_triangle_list([u.IntVector(a, b, c) for a, b, c in m.t])
    u.GeometryScript_MeshEdits.add_triangles_to_mesh(dm, tris)
    cols = GL.convert_array_to_color_list([u.LinearColor(c[0], c[1], c[2], c[3] if len(c) > 3 else 1.) for c in m.c])
    u.GeometryScript_VertexColors.set_mesh_per_vertex_colors(dm, cols)
    try:
        u.GeometryScript_UVs.set_mesh_u_vs_from_planar_projection(dm, 0, u.Transform(u.Vector(0, 0, 0), u.Rotator(0, 0, 0), u.Vector(100, 100, 100)),
                                                                    u.GeometryScriptMeshSelection())
    except Exception as ex:
        print('CINESET_UV_WARN', ex)
    u.GeometryScript_Normals.recompute_normals(dm, u.GeometryScriptCalculateNormalsOptions())
    return dm


def save_static_mesh(m, asset_path, material, report):
    EAL = u.EditorAssetLibrary
    if EAL.does_asset_exist(asset_path):
        assert EAL.delete_asset(asset_path), asset_path
    dm = to_dynamic(m)
    opt = u.GeometryScriptCreateNewStaticMeshAssetOptions()
    for k, v in (('enable_recompute_normals', False), ('enable_recompute_tangents', True), ('enable_nanite', False), ('enable_collision', False)):
        try:
            opt.set_editor_property(k, v)
        except Exception as ex:
            print('CINESET_OPT_WARN', k, ex)
    res = u.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(dm, asset_path, opt)
    sm = None
    for r in (res if isinstance(res, tuple) else (res,)):
        if isinstance(r, u.StaticMesh):
            sm = r
    if sm is None:
        sm = u.load_asset(asset_path)
    assert sm, ('mesh create failed', asset_path, res)
    sm.set_material(0, material)
    EAL.save_loaded_asset(sm, False)
    report.setdefault('meshes', {})[asset_path] = {'verts': len(m.v), 'tris': len(m.t)}
    return sm
