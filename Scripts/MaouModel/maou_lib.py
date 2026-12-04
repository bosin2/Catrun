# 마왕 모델 v3 공용 라이브러리 (Blender 5.2, 백그라운드 실행용)
# - 팔레트(BlueBlack_Modeling_Reference.pdf 1쪽), 재질, 외곽선, 몸 윤곽 조회, 치마 형태 함수, 스키닝 보조
import bpy, bmesh, math, os, random
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = r"C:\Users\whghk\Catrun"
BLEND_DIR = os.path.join(ROOT, r"SourceArt\Maou\Blender")

TEX_DIR = os.path.join(ROOT, r"SourceArt\Maou\Textures")

# PDF 1쪽 팔레트(#171B27 등)에서 출발해, 2026-12-02 사용자 요청("좀 더 블랙으로")으로 한 단계 더 어둡게 낮춤.
# 푸른 기는 아주 조금만 남긴다(보라 금지).
PAL = dict(main="#0E1016", second="#15151C", hair="#15141F", horn="#0C0E13",
           leather="#0B0C10", gold="#B5A17D", inset="#2A2054", veil="#111118")


def ground():
    """하이힐 포즈를 굽힌 뒤의 바닥 높이(최종 단계에서 0으로 올림)."""
    return -float(bpy.context.scene.get("maou_lift", 0.0))


def srgb(hexs):
    h = hexs.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)


def ss(e0, e1, x):
    if e0 == e1:
        return 0.0 if x < e0 else 1.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# ---------------------------------------------------------------- 재질
def silk_images(force=False):
    """실크 결 텍스처(타일링 512). 세로(실 방향)로 길게 흐르는 아주 가는 결.
    N = 노멀맵, M = 광택 마스크(회색). UE 재질에서도 그대로 쓸 수 있게 SourceArt/Maou/Textures 에 저장한다."""
    import numpy as np
    os.makedirs(TEX_DIR, exist_ok=True)
    paths = {k: os.path.join(TEX_DIR, f"T_Maou_Silk_{k}.png") for k in ("N", "M")}
    if force or not all(os.path.exists(p) for p in paths.values()):
        N = 512
        rng = np.random.default_rng(7)
        fy = np.fft.fftfreq(N)[:, None]
        fx = np.fft.fftfreq(N)[None, :]

        def layer(su, sv):
            F = np.fft.fft2(rng.standard_normal((N, N)))
            h = np.real(np.fft.ifft2(F * np.exp(-2 * np.pi ** 2 * ((fx * su) ** 2 + (fy * sv) ** 2))))
            return h / h.std()
        h = 0.55 * layer(1.1, 70) + 0.30 * layer(2.5, 140) + 0.30 * layer(22, 30)
        h /= h.std()
        dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
        dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
        k = 0.55
        nx, ny, nz = -dx * k, -dy * k, np.ones_like(h)
        ln = np.sqrt(nx * nx + ny * ny + nz * nz)
        one = np.ones_like(h)
        nrm = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5, one], axis=-1)
        m = np.clip(0.5 + 0.17 * h, 0, 1)
        msk = np.stack([m, m, m, one], axis=-1)
        for key, arr in (("N", nrm), ("M", msk)):
            nm = f"T_Maou_Silk_{key}"
            old = bpy.data.images.get(nm)
            if old:
                bpy.data.images.remove(old)
            img = bpy.data.images.new(nm, N, N, alpha=False)
            img.colorspace_settings.name = 'Non-Color'
            img.pixels.foreach_set(arr.astype(np.float32).ravel())
            img.filepath_raw = paths[key]
            img.file_format = 'PNG'
            img.save()
    out = []
    for key in ("N", "M"):
        nm = f"T_Maou_Silk_{key}"
        img = bpy.data.images.get(nm)
        if img is None:
            img = bpy.data.images.load(paths[key])
            img.name = nm
        img.colorspace_settings.name = 'Non-Color'
        out.append(img)
    return out


def box_uv(ob, scale=0.16):
    """면 법선의 주축으로 투영하는 박스 UV(1 UV = scale m). 타일링 결 텍스처용. V는 가능한 한 세로(Z)."""
    me = ob.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    uvl = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        n = p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if ax == 2:
                u, v = co.x, co.y
            elif ax == 0:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            uvl.data[li].uv = (u / scale, v / scale)


def soft_toon(name, hexcol, shade=0.80, light=3.0, rim=1.0, mid=None,
              spec=0.0, rough=0.45, spec_col=(0.80, 0.88, 1.10), silk=0.0, alpha=1.0, blended=False,
              shade_tint=(0.90, 0.96, 1.30), hard_spec=False, edge=(0.56, 0.66)):
    """셀 셰이딩 재질(검수 렌더용). 2026-12-02 사용자 지시("원신 캐릭터 모델링 참고")로 교체.
    공개된 원신 계열 셰이더 분석의 공통 원리만 따른다(특정 캐릭터·에셋을 베끼지 않는다):
    - 2단 음영: 그림자색/밝은색 두 톤, 경계(edge)는 좁고 또렷하게
    - 그림자는 검게 죽이지 않고 색을 틀어 준다(shade_tint)
    - 림라이트: 빛 받는 쪽 윤곽에만 얇은 밝은 테(프레넬 전체가 아니라 가장자리만)
    - spec: 넓고 약한 새틴 광택 / hard_spec=True: 금속·보석용 딱 끊기는 하이라이트
    silk>0 이면 실크 결 노멀/마스크, alpha<1 이면 비치는 천."""
    base = srgb(hexcol)
    lit = [min(1.0, c * light) for c in base]
    shd = [min(1.0, c * shade * t) for c, t in zip(base, shade_tint)]
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    d = nt.nodes.new("ShaderNodeBsdfDiffuse")
    d.inputs[0].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'LINEAR'
    e = ramp.color_ramp.elements
    e[0].position = edge[0]
    e[0].color = (*shd, 1)
    e[1].position = edge[1]
    e[1].color = (*lit, 1)
    nt.links.new(d.outputs[0], s2r.inputs[0])
    nt.links.new(s2r.outputs[0], ramp.inputs[0])
    # 빛 받는 쪽 마스크(0..1)
    bw0 = nt.nodes.new("ShaderNodeRGBToBW")
    ms = nt.nodes.new("ShaderNodeMath")
    ms.operation = 'SUBTRACT'
    ms.inputs[1].default_value = edge[0]
    mm_ = nt.nodes.new("ShaderNodeMath")
    mm_.operation = 'MULTIPLY'
    mm_.inputs[1].default_value = 1.0 / max(1e-3, edge[1] - edge[0])
    mm_.use_clamp = True
    nt.links.new(s2r.outputs[0], bw0.inputs[0])
    nt.links.new(bw0.outputs[0], ms.inputs[0])
    nt.links.new(ms.outputs[0], mm_.inputs[0])
    # 림라이트: 윤곽 가장자리만
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs[0].default_value = 0.5
    r1 = nt.nodes.new("ShaderNodeMath")
    r1.operation = 'SUBTRACT'
    r1.inputs[1].default_value = 0.60
    r2 = nt.nodes.new("ShaderNodeMath")
    r2.operation = 'MULTIPLY'
    r2.inputs[1].default_value = 1.0 / 0.12
    r2.use_clamp = True
    r3 = nt.nodes.new("ShaderNodeMath")
    r3.operation = 'MULTIPLY'
    nt.links.new(lw.outputs[1], r1.inputs[0])
    nt.links.new(r1.outputs[0], r2.inputs[0])
    nt.links.new(r2.outputs[0], r3.inputs[0])
    nt.links.new(mm_.outputs[0], r3.inputs[1])
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = 'ADD'
    mix.inputs[2].default_value = (*[min(1.0, (c * 1.4 + 0.012) * rim) for c in lit], 1)
    nt.links.new(r3.outputs[0], mix.inputs[0])
    nt.links.new(ramp.outputs[0], mix.inputs[1])
    em = nt.nodes.new("ShaderNodeEmission")
    col = mix.outputs[0]
    nrm_out = msk_out = None
    if silk > 0:
        img_n, img_m = silk_images()
        tc = nt.nodes.new("ShaderNodeTexCoord")
        t_n = nt.nodes.new("ShaderNodeTexImage")
        t_n.image = img_n
        t_m = nt.nodes.new("ShaderNodeTexImage")
        t_m.image = img_m
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs[0].default_value = silk
        nt.links.new(tc.outputs['UV'], t_n.inputs[0])
        nt.links.new(tc.outputs['UV'], t_m.inputs[0])
        nt.links.new(t_n.outputs[0], nmap.inputs['Color'])
        nrm_out, msk_out = nmap.outputs[0], t_m.outputs[0]      # 결은 광택에만 쓴다(음영 경계는 깨끗하게)
    if spec > 0:
        try:
            gl = nt.nodes.new("ShaderNodeBsdfGlossy")
        except RuntimeError:
            gl = nt.nodes.new("ShaderNodeBsdfAnisotropic")
        gl.inputs['Color'].default_value = (1, 1, 1, 1)
        gl.inputs['Roughness'].default_value = rough
        if nrm_out:
            nt.links.new(nrm_out, gl.inputs['Normal'])
        g2r = nt.nodes.new("ShaderNodeShaderToRGB")
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        sb = nt.nodes.new("ShaderNodeMath")
        sb.operation = 'SUBTRACT'
        sb.inputs[1].default_value = 0.55           # 환경광 반사분은 빼고 주광 하이라이트만
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = 'MULTIPLY'
        mul.inputs[1].default_value = 0.20
        mul.use_clamp = True
        nt.links.new(gl.outputs[0], g2r.inputs[0])
        nt.links.new(g2r.outputs[0], bw.inputs[0])
        nt.links.new(bw.outputs[0], sb.inputs[0])
        nt.links.new(sb.outputs[0], mul.inputs[0])
        fac = mul.outputs[0]
        if hard_spec:                               # 금속: 하이라이트를 딱 끊는다
            h1 = nt.nodes.new("ShaderNodeMath")
            h1.operation = 'SUBTRACT'
            h1.inputs[1].default_value = 0.22
            h2 = nt.nodes.new("ShaderNodeMath")
            h2.operation = 'MULTIPLY'
            h2.inputs[1].default_value = 12.0
            h2.use_clamp = True
            nt.links.new(fac, h1.inputs[0])
            nt.links.new(h1.outputs[0], h2.inputs[0])
            fac = h2.outputs[0]
        if msk_out:
            ma = nt.nodes.new("ShaderNodeMath")
            ma.operation = 'MULTIPLY_ADD'
            ma.inputs[1].default_value = 0.4
            ma.inputs[2].default_value = 0.8
            nt.links.new(msk_out, ma.inputs[0])
            m2 = nt.nodes.new("ShaderNodeMath")
            m2.operation = 'MULTIPLY'
            m2.use_clamp = True
            nt.links.new(fac, m2.inputs[0])
            nt.links.new(ma.outputs[0], m2.inputs[1])
            fac = m2.outputs[0]
        add = nt.nodes.new("ShaderNodeMixRGB")
        add.blend_type = 'ADD'
        add.inputs[2].default_value = (*[spec * 0.085 * c for c in spec_col], 1)
        nt.links.new(fac, add.inputs[0])
        nt.links.new(col, add.inputs[1])
        col = add.outputs[0]
    nt.links.new(col, em.inputs[0])
    if alpha < 1.0:
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mx = nt.nodes.new("ShaderNodeMixShader")
        mx.inputs[0].default_value = alpha
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(em.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], o.inputs[0])
        # blended=True: 매끈한 반투명(같은 색 천끼리 겹칠 때), False: 디더(깊이를 써서 뒤의 반투명 재질을 제대로 가림)
        for attr, val in (("surface_render_method", 'BLENDED' if blended else 'DITHERED'),
                          ("blend_method", 'BLEND' if blended else 'HASHED')):
            try:
                setattr(mat, attr, val)
            except (AttributeError, TypeError):
                pass
    else:
        nt.links.new(em.outputs[0], o.inputs[0])
    mat.use_backface_culling = False
    if alpha < 1.0 and blended:
        # 같은 천의 앞뒤 면이 겹쳐 그려지면 정렬이 안 돼 줄무늬가 생긴다 → 가장 앞의 면만 그린다
        for attr in ("use_transparency_overlap", "show_transparent_back"):
            try:
                setattr(mat, attr, False)
            except (AttributeError, TypeError):
                pass
    mat.diffuse_color = (*base, alpha)
    mat["maou_hex"] = hexcol
    mat["maou_alpha"] = alpha
    return mat


def get_mats():
    warm = (1.9, 1.5, 0.85)
    return dict(
        main=soft_toon("M_Maou_Cloth", PAL["main"], shade=0.80, light=3.2, rim=1.0, spec=0.30, rough=0.55, silk=0.10),
        second=soft_toon("M_Maou_Cloth2", PAL["second"], shade=0.80, light=3.0, rim=0.9, spec=0.25, rough=0.55, silk=0.10),
        horn=soft_toon("M_Maou_Horn3", PAL["horn"], shade=0.75, light=3.0, rim=0.7),
        leather=soft_toon("M_Maou_Leather", PAL["leather"], shade=0.8, light=3.2, rim=1.0, spec=0.5, rough=0.35),
        gold=soft_toon("M_Maou_Gold", PAL["gold"], shade=0.45, light=1.25, rim=0.25, spec=1.6, rough=0.30,
                       spec_col=warm, shade_tint=(1.0, 0.80, 0.55), hard_spec=True),
        inset=soft_toon("M_Maou_Inset", PAL["inset"], shade=0.55, light=2.6, rim=1.0, spec=1.6, rough=0.25,
                        spec_col=(1.0, 0.9, 1.5), shade_tint=(1.0, 0.9, 1.2), hard_spec=True),
        veil=soft_toon("M_Maou_Veil", PAL["veil"], shade=0.60, light=3.0, rim=1.0, spec=0.30, rough=0.55, alpha=0.90, blended=True),
        sheer=soft_toon("M_Maou_VeilSheer", PAL["veil"], shade=0.60, light=3.0, rim=1.0, spec=0.25, rough=0.55, alpha=0.82, blended=True),
        front=soft_toon("M_Maou_VeilFront", PAL["veil"], shade=0.8, light=2.0, rim=0.5, alpha=0.95),   # 디더(깊이 기록) — 눈이 가림막 위로 그려지지 않게
        line=line_material(),
    )


def line_material():
    m = bpy.data.materials.get("M_Maou_Outline3")
    if m:
        return m
    m = bpy.data.materials.new("M_Maou_Outline3")
    m.use_nodes = True
    m.use_backface_culling = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs[0].default_value = (0.0015, 0.0018, 0.004, 1)
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], o.inputs[0])
    return m


def add_outline(ob, th=0.0014):
    line = line_material()
    if line.name not in [m.name for m in ob.data.materials if m]:
        ob.data.materials.append(line)
    md = ob.modifiers.new("Outline", 'SOLIDIFY')
    md.thickness = th
    md.offset = 1.0
    md.use_flip_normals = True
    md.use_rim = False
    md.material_offset = len(ob.data.materials) - 1 - 0
    md.material_offset_rim = md.material_offset
    return md


# ---------------------------------------------------------------- 메시 보조
def new_object(name, bm, mats=(), smooth=True, coll=None):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    old = bpy.data.objects.get(name)
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    for m in mats:
        me.materials.append(m)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return ob


def grid_faces(bm, rows, closed=False, mat=0, flip=False):
    """rows: [[BMVert...], ...] 같은 길이. closed=True면 열 방향으로 닫힘."""
    faces = []
    n = len(rows[0])
    rng = n if closed else n - 1
    for i in range(len(rows) - 1):
        for k in range(rng):
            a, b = rows[i][k], rows[i][(k + 1) % n]
            c, d = rows[i + 1][(k + 1) % n], rows[i + 1][k]
            vs = [a, b, c, d]
            if flip:
                vs.reverse()
            uniq = []
            for v in vs:
                if v not in uniq:
                    uniq.append(v)
            if len(uniq) >= 3:
                try:
                    f = bm.faces.new(uniq)
                    f.material_index = mat
                    faces.append(f)
                except ValueError:
                    pass
    return faces


def orient_outward(bm, axis_y=0.0):
    """몸통 축에서 바깥을 향하도록 면 방향을 통일한다(열린 천 메시용)."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    acc = 0.0
    for f in bm.faces:
        c = f.calc_center_median()
        rad = Vector((c.x, c.y - axis_y, 0))
        if rad.length > 1e-6:
            acc += f.normal.dot(rad.normalized()) * f.calc_area()
    if acc < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        bm.normal_update()
    return acc


def body_bvh(body, exclude_arms=False):
    """레스트 포즈 몸 메시 BVH(월드 좌표)."""
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.transform(body.matrix_world)
    if exclude_arms:
        keys = ("UpperArm", "LowerArm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")
        armg = {g.index for g in body.vertex_groups if any(k in g.name for k in keys)}
        dl = bm.verts.layers.deform.verify()
        kill = [v for v in bm.verts if sum(w for g, w in v[dl].items() if g in armg) > 0.5]
        bmesh.ops.delete(bm, geom=kill, context='VERTS')
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    return tree, bm


class BodyContour:
    """몸통 축(0, yc) 기준 바깥 윤곽 반지름 r(z, th). th=0 정면(-Y), +X 쪽으로 증가."""

    def __init__(self, tree, yc=0.0, zb=0.01, ab=3.0, zmin=-0.06, zmax=1.32):
        self.tree, self.yc, self.zb, self.ab, self.zmin = tree, yc, zb, ab, zmin
        self.nz = int((zmax - zmin) / zb) + 1
        self.na = int(360 / ab)
        self.E = [[0.0] * self.na for _ in range(self.nz)]
        for iz in range(self.nz):
            z = zmin + iz * zb
            for ia in range(self.na):
                th = math.radians(ia * ab)
                d = Vector((math.sin(th), -math.cos(th), 0))
                o = Vector((0, yc, z)) + d * 2.0
                hit = tree.ray_cast(o, -d, 2.0)
                if hit[0] is not None:
                    self.E[iz][ia] = 2.0 - hit[3]
            row = self.E[iz]
            # 다리 사이처럼 빈 방향은 이웃 값으로 채움
            for _ in range(self.na):
                holes = [i for i in range(self.na) if row[i] <= 0.0]
                if not holes:
                    break
                for i in holes:
                    nb = [row[(i - 1) % self.na], row[(i + 1) % self.na]]
                    nb = [x for x in nb if x > 0]
                    if nb:
                        row[i] = sum(nb) / len(nb)
        # 각도 방향 부드럽게(최대값 유지 쪽으로)
        for iz in range(self.nz):
            row = self.E[iz]
            sm = [max(row[i], (row[(i - 1) % self.na] + row[i] * 2 + row[(i + 1) % self.na]) / 4) for i in range(self.na)]
            self.E[iz] = sm

    def r(self, z, th):
        fz = (z - self.zmin) / self.zb
        fz = max(0.0, min(self.nz - 1.001, fz))
        iz = int(fz)
        uz = fz - iz
        fa = (math.degrees(th) % 360.0) / self.ab
        ia = int(fa) % self.na
        ua = fa - int(fa)
        ib = (ia + 1) % self.na
        r0 = lerp(self.E[iz][ia], self.E[iz][ib], ua)
        r1 = lerp(self.E[iz + 1][ia], self.E[iz + 1][ib], ua)
        return lerp(r0, r1, uz)


def ellipse_r(th, a, bf, bb):
    s, c = math.sin(th), math.cos(th)
    b = bf if c > 0 else bb
    return 1.0 / math.sqrt((s / a) ** 2 + (c / b) ** 2)


class SkirtProfile:
    """치마 겉면 반지름. 허리~엉덩이는 몸 윤곽을 따르고 아래로 A라인으로 퍼짐.
    PDF 10쪽 실루엣: 밑단 옆 0.41 / 앞 0.16 / 뒤 0.34 m."""
    Z_TOP = 1.165
    Z_HEM = 0.012
    WAIST = (0.085, 0.108, 0.040)
    HEM = (0.40, 0.165, 0.34)

    def __init__(self, contour):
        self.c = contour
        self.Z_HEM = ground() + 0.012

    def t(self, z):
        return max(0.0, min(1.0, (self.Z_TOP - z) / (self.Z_TOP - self.Z_HEM)))

    def flare(self, z, th):
        t = self.t(z)
        s = 0.86 * t ** 1.12 + 0.14 * t ** 3.2
        a, bf, bb = (lerp(w, h, s) for w, h in zip(self.WAIST, self.HEM))
        return ellipse_r(th, a, bf, bb)

    def base(self, z, th, off=0.0095):
        if z < 1.32:
            zz = max(z, 0.30)
            b = self.c.r(zz, th)
            if math.cos(th) < 0.3:
                # 뒤쪽은 엉덩이 골을 따라 들어가지 않게 양옆 봉우리를 잇는 면으로
                b = max(b, max(self.c.r(zz, th + d) * math.cos(d) for d in (-0.75, -0.6, -0.45, -0.3, -0.15, 0.15, 0.3, 0.45, 0.6, 0.75)))
            b = b * ss(0.25, 0.70, z) + off
        else:
            b = 0.0
        f = self.flare(z, th)
        k = 0.012  # 부드러운 최대
        h = max(0.0, k - abs(b - f)) / k
        return max(b, f) + h * h * k * 0.25

    def fold_amp(self, z):
        t = self.t(z)
        return 0.10 * ss(0.17, 1.0, t) ** 1.25

    def envelope(self, z, th):
        return self.base(z, th) * (1.0 + self.fold_amp(z))

# ---------------------------------------------------------------- 몸 메시에서 옷 잘라내기
def cut_by_field(bm, F):
    """정점 스칼라장 F>0 인 쪽만 남기고, 0 등고선을 따라 면을 정확히 자른다(삼각형 메시 전제)."""
    newv = set()
    for e in list(bm.edges):
        a, b = e.verts
        fa, fb = F[a], F[b]
        if (fa > 0) != (fb > 0) and abs(fa - fb) > 1e-9:
            t = max(0.03, min(0.97, fa / (fa - fb)))
            _, nv = bmesh.utils.edge_split(e, a, t)
            F[nv] = 0.0
            newv.add(nv)
    for f in list(bm.faces):
        zs = [v for v in f.verts if v in newv]
        if len(zs) == 2:
            try:
                bmesh.utils.face_split(f, zs[0], zs[1])
            except Exception:
                pass
    kill = []
    for f in bm.faces:
        vals = [F[v] for v in f.verts if v not in newv]
        if not vals or sum(vals) / len(vals) <= 0:
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    return newv


def smooth_boundary(bm, iters=6, fac=0.5):
    """잘린 가장자리(경계선)만 매끈하게."""
    for _ in range(iters):
        newco = {}
        for v in bm.verts:
            be = [e for e in v.link_edges if e.is_boundary]
            if len(be) == 2:
                a = be[0].other_vert(v).co
                b = be[1].other_vert(v).co
                newco[v] = v.co.lerp((a + b) / 2, fac)
        for v, c in newco.items():
            v.co = c


def garment_from_body(body, arm, name, field, offset, mats, keep_face, center_fn,
                      sub=1, solid=0.0018, outline=0.0011, post=None):
    """몸 메시의 일부를 패턴(field>0)대로 잘라 offset만큼 띄운 옷. 가중치는 몸과 동일.
    field(co, w) / center_fn(co, w): w는 {본이름: 가중치}. center_fn은 몸 안쪽 기준점(바깥 방향 판정용)."""
    bm = bmesh.new()
    bm.from_mesh(body.data)
    dl = bm.verts.layers.deform.verify()
    gname = {g.index: g.name for g in body.vertex_groups}
    kill = [f for f in bm.faces if not keep_face(f)]
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bmesh.ops.triangulate(bm, faces=bm.faces[:])

    def wd(v):
        return {gname[g]: w for g, w in v[dl].items() if g in gname}
    F = {v: field(v.co, wd(v)) for v in bm.verts}
    cut_by_field(bm, F)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.00005)
    # 패턴 밖에 떨어져 남은 작은 조각 제거
    seen, isl = set(), []
    for f0 in bm.faces:
        if f0 in seen:
            continue
        st, comp = [f0], []
        seen.add(f0)
        while st:
            a = st.pop()
            comp.append(a)
            for e in a.edges:
                for b in e.link_faces:
                    if b not in seen:
                        seen.add(b)
                        st.append(b)
        isl.append(comp)
    big = max(len(c) for c in isl)
    junk = [f for c in isl if len(c) < 0.12 * big for f in c]
    if junk:
        bmesh.ops.delete(bm, geom=junk, context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    smooth_boundary(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    # 몸 메시는 조각마다 면 방향이 달라 법선을 그대로 믿을 수 없음 → 기준점에서 멀어지는 쪽으로 띄움
    flip = 0
    for v in bm.verts:
        n = v.normal.copy()
        if n.dot(v.co - center_fn(v.co, wd(v))) < 0:
            n.negate()
            flip += 1
        v.co += n * offset
    if flip > len(bm.verts) / 2:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    if post:
        post(bm)
    bmesh.ops.join_triangles(bm, faces=bm.faces[:], angle_face_threshold=0.7, angle_shape_threshold=0.7)
    for f in bm.faces:
        f.material_index = 0
    ob = new_object(name, bm, mats=mats)
    for g in body.vertex_groups:
        ob.vertex_groups.new(name=g.name)
    attach(ob, arm)
    if sub:
        sm = ob.modifiers.new("Sub", 'SUBSURF')
        sm.levels = sub
        sm.render_levels = sub
    if solid:
        so = ob.modifiers.new("Thick", 'SOLIDIFY')
        so.thickness = solid
        so.offset = 1.0
    if outline:
        add_outline(ob, outline)
    return ob


def fix_part(bm, faces, center=None):
    """한 부품의 면들이 부품 중심에서 바깥을 보도록 맞춘다."""
    faces = [f for f in faces if f.is_valid]
    if not faces:
        return
    bm.normal_update()
    if center is None:
        tot = sum(f.calc_area() for f in faces) or 1.0
        center = sum((f.calc_center_median() * f.calc_area() for f in faces), Vector()) / tot
    acc = 0.0
    for f in faces:
        c = center(f.calc_center_median()) if callable(center) else center
        acc += f.normal.dot(f.calc_center_median() - c) * f.calc_area()
    if acc < 0:
        bmesh.ops.reverse_faces(bm, faces=faces)


class Part:
    """with Part(bm): ... 안에서 만든 면을 모아 바깥 방향으로 정리."""

    def __init__(self, bm, center=None):
        self.bm, self.center = bm, center

    def __enter__(self):
        self.before = set(self.bm.faces)
        return self

    def __exit__(self, *a):
        fix_part(self.bm, [f for f in self.bm.faces if f not in self.before], self.center)


def ray_r(tree, c, d, far=0.3):
    """축 위의 점 c에서 d 방향 바깥 표면까지의 거리(바깥에서 안으로 쏨)."""
    h = tree.ray_cast(Vector(c) + Vector(d) * far, -Vector(d), far)
    return (far - h[3]) if h[0] is not None else None


def rect_loop(bm, center, right, up, w, h, bar=0.0018, mat=0):
    """네모 버클 고리."""
    c, right, up = Vector(center), Vector(right).normalized(), Vector(up).normalized()
    pts = []
    for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        pts.append(c + right * (sx * w / 2) + up * (sy * h / 2))
    dense = []
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        for k in range(3):
            dense.append(a.lerp(b, k / 3))
    tube_along(bm, dense, bar, seg=4, mat=mat, closed=True, up_hint=right.cross(up))


# ---------------------------------------------------------------- 스키닝
def bind_like_body(ob, body, arm, mix_bones=None):
    """몸의 가중치를 가장 가까운 면 기준으로 옮기고 아마추어에 묶는다."""
    for g in list(ob.vertex_groups):
        ob.vertex_groups.remove(g)
    dt = ob.modifiers.new("WT", 'DATA_TRANSFER')
    dt.object = body
    dt.use_vert_data = True
    dt.data_types_verts = {'VGROUP_WEIGHTS'}
    dt.vert_mapping = 'POLYINTERP_NEAREST'
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.ops.object.datalayout_transfer(modifier=dt.name)
    bpy.ops.object.modifier_apply(modifier=dt.name)
    attach(ob, arm)


def attach(ob, arm):
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()
    am = ob.modifiers.new("Armature", 'ARMATURE')
    am.object = arm
    # 아마추어를 맨 앞으로
    idx = list(ob.modifiers).index(am)
    if idx > 0:
        ob.modifiers.move(idx, 0)


def set_weights(ob, fn):
    """fn(world_co) -> {bone: weight}"""
    for g in list(ob.vertex_groups):
        ob.vertex_groups.remove(g)
    mw = ob.matrix_world
    for v in ob.data.vertices:
        ws = fn(mw @ v.co)
        tot = sum(ws.values()) or 1.0
        for b, w in ws.items():
            if w <= 0:
                continue
            g = ob.vertex_groups.get(b) or ob.vertex_groups.new(name=b)
            g.add([v.index], w / tot, 'REPLACE')


def shrinkwrap_apply(ob, target, offset=0.004, mode='OUTSIDE_SURFACE', method='NEAREST_SURFACEPOINT'):
    md = ob.modifiers.new("SW", 'SHRINKWRAP')
    md.target = target
    md.wrap_method = method
    md.wrap_mode = mode
    md.offset = offset
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.ops.object.modifier_apply(modifier=md.name)


def diamond(bm, center, right, up, normal, w, h, thick=0.004, rim=0.22, mat_gold=0, mat_in=1):
    """금테 마름모 장식. right/up/normal은 단위 벡터. w,h는 전체 폭/높이."""
    c = Vector(center)
    right, up, normal = Vector(right).normalized(), Vector(up).normalized(), Vector(normal).normalized()
    outer = [c + up * (h / 2), c + right * (w / 2), c - up * (h / 2), c - right * (w / 2)]
    k = 1 - rim * 2
    inner = [c + (p - c) * k for p in outer]
    of = [bm.verts.new(p + normal * thick) for p in outer]
    ob_ = [bm.verts.new(p) for p in outer]
    inf = [bm.verts.new(p + normal * thick) for p in inner]
    ini = [bm.verts.new(p + normal * thick * 0.45) for p in inner]
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((of[i], of[j], inf[j], inf[i])).material_index = mat_gold     # 금테 윗면
        bm.faces.new((ob_[i], ob_[j], of[j], of[i])).material_index = mat_gold     # 옆면
        bm.faces.new((inf[i], inf[j], ini[j], ini[i])).material_index = mat_gold   # 안쪽 턱
    bm.faces.new(ini).material_index = mat_in
    bm.faces.new(list(reversed(ob_))).material_index = mat_gold


def tube_along(bm, pts, radius, seg=8, mat=0, closed=False, up_hint=Vector((0, 0, 1)), flat=1.0):
    """점열을 따라가는 관(파이핑/끈). radius는 숫자 또는 함수(t). flat<1이면 납작한 단면."""
    n = len(pts)
    rows = []
    prev_n = None
    for i, p in enumerate(pts):
        a = pts[(i - 1) % n] if (closed or i > 0) else pts[0]
        b = pts[(i + 1) % n] if (closed or i < n - 1) else pts[-1]
        tan = (Vector(b) - Vector(a))
        if tan.length < 1e-9:
            tan = Vector((0, 0, 1))
        tan.normalize()
        if prev_n is None:
            nrm = up_hint - tan * up_hint.dot(tan)
            if nrm.length < 1e-6:
                nrm = Vector((1, 0, 0)) - tan * tan.x
        else:
            nrm = prev_n - tan * prev_n.dot(tan)
        nrm.normalize()
        prev_n = nrm
        bi = tan.cross(nrm)
        r = radius(i / max(1, n - 1)) if callable(radius) else radius
        row = []
        for k in range(seg):
            an = 2 * math.pi * k / seg
            row.append(bm.verts.new(Vector(p) + nrm * (math.cos(an) * r * flat) + bi * (math.sin(an) * r)))
        rows.append(row)
    if closed:
        rows.append(rows[0])
    grid_faces(bm, rows, closed=True, mat=mat)
    return rows


def pose_apose(arm, down_deg=62, elbow_deg=8):
    """렌더용 A포즈(레스트는 T포즈 유지)."""
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    rw = arm.matrix_world

    def align(name, d):
        pb = arm.pose.bones[name]
        bpy.context.view_layer.update()
        cur = rw @ pb.matrix
        y = (cur.to_3x3() @ Vector((0, 1, 0))).normalized()
        q = y.rotation_difference(d.normalized())
        pb.matrix = rw.inverted() @ (Matrix.Translation(cur.translation) @ (q.to_matrix() @ cur.to_3x3()).to_4x4())
        bpy.context.view_layer.update()
    for S in "LR":
        sx = 1 if (rw @ arm.data.bones[f"J_Bip_{S}_UpperArm"].head_local).x > 0 else -1
        a = math.radians(down_deg)
        b = math.radians(down_deg + elbow_deg)
        align(f"J_Bip_{S}_UpperArm", Vector((sx * math.cos(a), 0, -math.sin(a))))
        align(f"J_Bip_{S}_LowerArm", Vector((sx * math.cos(b), -0.08, -math.sin(b))))
        align(f"J_Bip_{S}_Hand", Vector((sx * math.cos(b), -0.08, -math.sin(b))))
    bpy.ops.object.mode_set(mode='OBJECT')
