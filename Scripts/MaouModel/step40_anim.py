# Step 40: 마왕 모션 — Docs/Design/OpeningEnding.md 6-2절의 목록(오프닝·엔딩 시네마틱용)
#   랜턴 들고 걷기 / 무릎 꿇고 손 내밀기(오프닝·엔딩 공용) / 망토로 감싸 안고 일어서기 / 안고 걷기 / 달리기 / 급정지 /
#   숨 고르기 / 손 내민 대기 루프(기본·다가오면 기울기·멀어지면 손 떨림) / 손 거두고 끄덕 / 번쩍 안아 올리기 / 껴안고 볼 비비기
#   + 기본 서 있기(Idle)
# 전부 제자리 모션(이동은 시퀀서/BP에서). 30fps. 치마·베일·뒷머리 흔들림 사슬까지 구워서 내보낸다.
# 사용: blender --background --python step40_anim.py
import bpy, sys, os, math, json
sys.path.insert(0, os.path.dirname(__file__))
from maou_lib import ROOT, BLEND_DIR
from maou_anim import *

bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_33_Final.blend"))
sc = bpy.context.scene
sc.render.fps = FPS
arm = bpy.data.objects["Armature"]
rig = Rig(arm)
ch = Chains(rig)
BASE = rig.base()
V = Vector
PI2 = 2 * math.pi
ANK = {S: rig.head0[f"J_Bip_{S}_Foot"].copy() for S in "LR"}


def P(src=None, **kw):
    d = dict(src or BASE)
    d.update(kw)
    return d


def foot(S, dy=0.0, dz=0.0, dx=0.0):
    a = ANK[S]
    return V((a.x + dx, a.y + dy, a.z + dz))


# ================================================================ 공용 자세
# 안고 있는 팔(서 있는 좌표 기준 — 골반을 따라 내려가므로 무릎 꿇은 자세에서도 그대로 쓴다)
CARRY_ARMS = dict(
    handL=V((-0.045, -0.200, 1.190)), elbowL=V((0.7, 0.2, -0.7)), hdirL=V((-1, -0.25, 0.2)), hpalmL=V((0, 0.45, 0.9)), curlL=0.35,
    handR=V((0.055, -0.225, 1.265)), elbowR=V((-0.7, 0.2, -0.7)), hdirR=V((1, -0.2, 0.15)), hpalmR=V((0, 0.9, 0.35)), curlR=0.35,
    handL_w=0.0, handR_w=0.0)
HUG_ARMS = dict(
    handL=V((-0.065, -0.185, 1.245)), elbowL=V((0.7, 0.2, -0.7)), hdirL=V((-1, -0.2, 0.3)), hpalmL=V((0, 0.6, 0.8)), curlL=0.45,
    handR=V((0.075, -0.205, 1.315)), elbowR=V((-0.7, 0.2, -0.7)), hdirR=V((1, -0.15, 0.25)), hpalmR=V((0, 0.95, 0.25)), curlR=0.45,
    handL_w=0.0, handR_w=0.0)
# 무릎 꿇은 하체: 오른 무릎을 땅에, 왼발을 앞으로
KZ = (0.055 + rig.L1 + 0.0408) - rig.head0["J_Bip_C_Hips"].z
KNEEL_LEGS = dict(
    hips=V((0, 0.02, KZ)),
    footL=V((0.110, -0.330, ANK["L"].z)), footL_r=(0.0, 0.0), kneeL=V((0.15, -1, 0.6)),
    footR=V((-0.085, 0.495, 0.090)), footR_r=(140.0, 0.0), kneeR=V((0, -0.25, -1)))
# 무릎 꿇고 손 내민 자세(오프닝 6.0~7.5초, 엔딩 E1 11.5~14.5초 공용의 끝 자세)
K = P(**KNEEL_LEGS, hips_r=(5, 0, 0), spine_r=(12, 0, 0), head_r=(13, 0, 0),
      handR=V((-0.060, -0.420, 0.620)), handR_w=1.0, elbowR=V((-0.5, 0.3, -0.8)), hdirR=V((0.05, -1, -0.12)), hpalmR=V((0.25, 0, 1)), curlR=0.12,
      handL=V((0.120, -0.300, 0.700)), handL_w=1.0, elbowL=V((1, 0.3, 0.1)), hdirL=V((-0.25, -1, -0.25)), hpalmL=V((0, 0, -1)), curlL=0.30)
# 두 손을 앞으로 낮게 뻗어 고양이를 잡는 순간
GRAB = P(K, spine_r=(27, 0, 0), head_r=(10, 0, 0),
         handR=V((-0.075, -0.460, 0.420)), hdirR=V((0.1, -1, -0.25)), hpalmR=V((0.9, 0, 0.3)), curlR=0.30,
         handL=V((0.075, -0.460, 0.420)), elbowL=V((0.5, 0.3, -0.8)), hdirL=V((-0.1, -1, -0.25)), hpalmL=V((-0.9, 0, 0.3)), curlL=0.30)
# 무릎 꿇은 채 껴안은 자세
KHUG = P(**KNEEL_LEGS, **HUG_ARMS, hips_r=(0, 0, 0), spine_r=(-3, 0, 0), head_r=(18, 9, 4))


# ================================================================ 서 있기
def idle(t):
    w = PI2 * t / 3.0
    b = math.sin(w)
    p = P(hips=V((0.004 * math.sin(w + 0.7), 0, -0.012 + 0.0025 * b)), spine_r=(1.0 + 0.8 * b, 0, 0),
          head_r=(-0.6 * b, 1.0 * math.sin(w + 1.0), 0))
    for S in "LR":
        p["sho" + S] = (1.0 * b, 0.0)
        p["hand" + S] = BASE["hand" + S] + V((0, 0, 0.003 * b))
    return p


# ================================================================ 걷기 계열
def walk_core(phase, stride, lift, lean=2.0, sway=0.014, yaw=5.0):
    p = P()
    for S, off in (("L", 0.0), ("R", 0.5)):
        ph = (phase + off) % 1.0
        ST = 0.60
        if ph < ST:
            u = ph / ST
            y = lerp(-stride / 2, stride / 2, u)
            z = 0.035 * ss((u - 0.72) / 0.28)
            pitch = -10 * (1 - ss(u / 0.18)) + 24 * ss((u - 0.72) / 0.28)
        else:
            u = (ph - ST) / (1 - ST)
            y = lerp(stride / 2, -stride / 2, ss(u))
            z = 0.035 * (1 - u) + lift * math.sin(math.pi * u)
            pitch = 24 * (1 - ss(u / 0.5)) - 10 * ss((u - 0.6) / 0.4)
        p["foot" + S] = foot(S, dy=y, dz=z)
        p["foot" + S + "_r"] = (pitch, 0.0)
    c = math.cos(PI2 * phase)
    s = math.sin(PI2 * (phase - 0.06))
    p["hips"] = V((sway * s, 0, -0.026 + 0.012 * math.cos(2 * PI2 * (phase - 0.31))))
    p["hips_r"] = (lean, -2.0 * s, -yaw * c)
    p["spine_r"] = (lean, 1.5 * s, (yaw + 1.0) * c)
    p["head_r"] = (0.0, 0.0, -1.0 * c)
    p["handL"] = BASE["handL"] + V((0, 0.09 * c, 0.012 * abs(c)))
    p["handR"] = BASE["handR"] + V((0, -0.09 * c, 0.012 * abs(c)))
    return p


WALK_T = 1.1          # 한 바퀴(초) — 33프레임


def lantern_walk(t):
    ph = (t / WALK_T) % 1.0
    p = walk_core(ph, stride=0.44, lift=0.06)
    b = math.cos(2 * PI2 * (ph - 0.31))
    # 왼손에 랜턴: 몸 앞 옆으로 들어 올린 채 거의 고정(걸음에 따라 아주 조금만 출렁)
    p.update(handL=V((0.220, -0.360, 1.110 + 0.006 * b)), elbowL=V((0.4, 0.3, -1.0)), hdirL=V((0.10, -1, 0.15)), hpalmL=V((-1, 0, 0)),
             curlL=0.85)
    p["head_r"] = (7.0, 0.0, -1.0 * math.cos(PI2 * ph) + 3.0)      # 풀밭을 살피며 살짝 아래를 봄
    return p


CARRY_T = 38 / FPS


def carry_walk(t):
    ph = (t / CARRY_T) % 1.0
    p = walk_core(ph, stride=0.36, lift=0.05, lean=1.0, sway=0.012, yaw=3.5)
    b = math.cos(2 * PI2 * (ph - 0.31))
    p.update(CARRY_ARMS)
    p["handL"] = CARRY_ARMS["handL"] + V((0, 0, 0.004 * b))
    p["handR"] = CARRY_ARMS["handR"] + V((0, 0, 0.004 * b))
    p["head_r"] = (14.0, 4.0, 0.0)                                   # 품 안의 고양이를 내려다봄
    return p


RUN_T = 18 / FPS


def run(t):
    ph = (t / RUN_T) % 1.0
    p = P()
    for S, off in (("L", 0.0), ("R", 0.5)):
        q = (ph + off) % 1.0
        ST = 0.36
        if q < ST:
            u = q / ST
            y = lerp(-0.26, 0.24, u)
            z = 0.05 * ss((u - 0.5) / 0.5)
            pitch = -6 * (1 - ss(u / 0.2)) + 38 * ss((u - 0.5) / 0.5)
        else:
            u = (q - ST) / (1 - ST)
            y = lerp(0.24, -0.26, ss(u)) + 0.10 * math.sin(math.pi * u) * (1 - u)
            z = 0.05 * (1 - u) + 0.22 * math.sin(math.pi * min(1.0, u * 1.2)) * (1 - 0.35 * u)      # 뒤로 높이 차올리는 종종걸음
            pitch = 38 * (1 - ss(u / 0.6)) - 6 * ss((u - 0.7) / 0.3)
        p["foot" + S] = foot(S, dy=y, dz=z)
        p["foot" + S + "_r"] = (pitch, 0.0)
    c = math.cos(PI2 * ph)
    s = math.sin(PI2 * (ph - 0.06))
    p["hips"] = V((0.010 * s, -0.02, -0.055 + 0.028 * math.cos(2 * PI2 * (ph - 0.43))))
    p["hips_r"] = (8.0, -2.5 * s, -7.0 * c)
    p["spine_r"] = (10.0, 2.0 * s, 9.0 * c)
    p["head_r"] = (-9.0, 0.0, -2.0 * c)
    for S, sx, sg in (("L", 1, 1), ("R", -1, -1)):
        p["hand" + S] = V((sx * 0.215, -0.185 + sg * 0.13 * c, 1.205 - sg * 0.05 * c))
        p["elbow" + S] = V((sx * 0.3, 1, -0.2))
        p["hdir" + S] = V((0, -0.8, 0.5))
        p["hpalm" + S] = V((-sx, 0, 0))
        p["curl" + S] = 0.7
        p["sho" + S] = (3.0, 0.0)
    return p


def _arms(p, ly, lz, ry, rz, x=0.30, curl=0.2, elbow=None):
    for S, sx, yy, zz in (("L", 1, ly, lz), ("R", -1, ry, rz)):
        p["hand" + S] = V((sx * x, yy, zz))
        p["elbow" + S] = elbow or V((sx * 0.5, 0.8, -0.3))
        p["hdir" + S] = V((sx * 0.3, -0.6, -0.5))
        p["hpalm" + S] = V((0, 0.3, -1))
        p["curl" + S] = curl
    return p


STOP_KEYS = [
    (0.00, run(0.0)),
    # 발을 앞에 박고 몸이 뒤로 젖혀지며 미끄러지듯 멈춤, 팔은 균형 잡으려 앞·위로
    (0.22, _arms(P(hips=V((0, 0.10, -0.11)), hips_r=(-6, 0, -3), spine_r=(-10, 0, 3), head_r=(4, 0, 0),
                   footL=foot("L", dy=-0.30), footL_r=(-14, 0), footR=foot("R", dy=-0.04), footR_r=(-6, 0)),
                 -0.26, 1.33, -0.30, 1.28, x=0.33, curl=0.05)),
    # 관성으로 앞으로 쏠림(휘청)
    (0.55, _arms(P(hips=V((0, -0.05, -0.07)), hips_r=(8, 0, 2), spine_r=(18, 0, -3), head_r=(-6, 0, 0),
                   footL=foot("L", dy=-0.30), footR=foot("R", dy=-0.04)),
                 0.06, 1.02, 0.10, 1.00, x=0.31, curl=0.15)),
    # 중심을 되찾음
    (0.95, P(hips=V((0, 0.0, -0.03)), spine_r=(5, 0, 0), head_r=(0, 0, 0), footL=foot("L", dy=-0.16), footR=foot("R", dy=0.02))),
    # 숨이 차서 살짝 숙인 채 멈춰 섬(숨 고르기로 이어짐)
    (1.40, P(hips=V((0, 0.01, -0.03)), spine_r=(8, 0, 0), head_r=(4, 0, 0), footL=foot("L", dy=-0.10), footR=foot("R", dy=0.02))),
]


def sudden_stop(t):
    return timeline(STOP_KEYS, t)


# 숨 고르기: 허벅지(무릎 바로 위)에 손을 짚고 어깨를 들썩임
BREATH = P(hips=V((0, 0.06, -0.14)), hips_r=(25, 0, 0), spine_r=(40, 0, 0), head_r=(-14, 0, 0),
           footL=foot("L", dx=0.035), footR=foot("R", dx=-0.035), kneeL=V((0.15, -1, 0)), kneeR=V((-0.15, -1, 0)),
           handL=V((0.115, -0.160, 0.690)), handL_w=1.0, elbowL=V((1, 0.2, 0.4)), hdirL=V((-0.1, -0.5, -0.85)), hpalmL=V((0, 0.85, -0.5)), curlL=0.35,
           handR=V((-0.115, -0.160, 0.690)), handR_w=1.0, elbowR=V((-1, 0.2, 0.4)), hdirR=V((0.1, -0.5, -0.85)), hpalmR=V((0, 0.85, -0.5)), curlR=0.35)


def catch_breath(t):
    w = PI2 * t / 1.2                     # 1.2초에 한 번(가쁜 숨), 2.4초 루프
    b = math.sin(w)
    up = max(0.0, b)
    p = P(BREATH)
    p["hips"] = BREATH["hips"] + V((0, 0, 0.006 * b))
    p["spine_r"] = (40 - 3.5 * b, 0, 0)
    p["head_r"] = (-14 + 3.0 * b, 0, 1.5 * math.sin(w / 2))
    for S in "LR":
        p["sho" + S] = (6.0 * up, 0.0)
    return p


# ================================================================ 무릎 꿇고 손 내밀기
STAND = P()
KNEEL_KEYS = [
    (0.00, STAND),
    # 왼발을 앞으로 내딛음
    (0.55, P(hips=V((0, -0.07, -0.06)), spine_r=(5, 0, 0), head_r=(8, 0, 0), footL=V((0.110, -0.330, ANK["L"].z)),
             footR=foot("R", dz=0.02), footR_r=(22, 0))),
    # 오른 무릎이 땅에 닿음, 왼손은 무릎 위로, 오른손이 나가기 시작
    (1.45, P(K, spine_r=(16, 0, 0), head_r=(16, 0, 0), handR=V((-0.130, -0.250, 0.740)), hdirR=V((0.2, -1, -0.3)), hpalmR=V((0.7, 0, 0.6)),
             curlR=0.25)),
    (2.20, K),
    (2.60, P(K, handR=K["handR"] + V((0, -0.008, -0.004)))),
]


def kneel_reach(t):
    p = timeline(KNEEL_KEYS, t)
    if t < 0.55:                           # 내딛는 왼발은 살짝 들었다 놓음
        p["footL"] = p["footL"] + V((0, 0, 0.07 * math.sin(math.pi * t / 0.55)))
    return p


def _reach_loop(t, lean=0.0, retract=0.0, tremble=0.0):
    w = PI2 * t / 3.0
    b = math.sin(w)
    p = P(K)
    p["spine_r"] = (12 + lean + 1.2 * b, 0, 0)
    p["head_r"] = (13 - 0.3 * lean, 1.5 * math.sin(w + 0.8), 0)
    p["hips"] = K["hips"] + V((0, -0.0025 * lean, 0.002 * b))
    tr = tremble * (0.6 * math.sin(PI2 * 11 * t) + 0.4 * math.sin(PI2 * 7 * t + 1.3))
    p["handR"] = K["handR"] + V((0.5 * tr, -0.006 * lean + retract, 0.005 * b - 0.004 * lean + tr))
    p["curlR"] = K["curlR"] + 6.0 * abs(tr)
    return p


def reach_idle(t):
    return _reach_loop(t)


def reach_lean(t):                         # 고양이가 다가올 때: 몸이 앞으로 기울고 손이 더 나감
    return _reach_loop(t, lean=11.0)


def reach_tremble(t):                      # 고양이가 멀어질 때: 손을 조금 거두고 떨림
    return _reach_loop(t, lean=-2.0, retract=0.03, tremble=0.0045)


# 손 거두고 끄덕(엔딩 A, 1~4초): 내밀던 손을 가슴으로 거두고, 고개를 떨궜다가 들고 작게 끄덕
CHEST_HAND = dict(handR=V((-0.030, -0.175, 1.270)), handR_w=0.0, elbowR=V((-0.8, 0.3, -0.6)), hdirR=V((0.7, -0.15, 0.7)),
                  hpalmR=V((0, 1, 0.1)), curlR=0.5)
NOD_KEYS = [
    (0.00, K),
    (1.20, P(K, **CHEST_HAND, spine_r=(8, 0, 0), head_r=(24, 0, 0))),
    (1.95, P(K, **CHEST_HAND, spine_r=(6, 0, 0), head_r=(5, 0, 0))),
    (2.30, P(K, **CHEST_HAND, spine_r=(7, 0, 0), head_r=(15, 0, 0))),
    (2.70, P(K, **CHEST_HAND, spine_r=(6, 0, 0), head_r=(6, 0, 0))),
    (3.20, P(K, **CHEST_HAND, spine_r=(6, 0, 0), head_r=(7, 0, 0))),
]


def withdraw_nod(t):
    return timeline(NOD_KEYS, t)


# 번쩍 안아 올리기(엔딩 B, 1~4초)
LIFT_HIGH = P(**KNEEL_LEGS, hips_r=(-2, 0, 0), spine_r=(-7, 0, 0), head_r=(-12, 0, 0),
              handL=V((0.085, -0.300, 1.520)), handL_w=0.0, elbowL=V((0.8, 0.3, -0.5)), hdirL=V((-0.3, -0.5, 0.8)), hpalmL=V((-1, 0, 0)), curlL=0.3,
              handR=V((-0.085, -0.300, 1.520)), handR_w=0.0, elbowR=V((-0.8, 0.3, -0.5)), hdirR=V((0.3, -0.5, 0.8)), hpalmR=V((1, 0, 0)), curlR=0.3)
LIFT_KEYS = [
    (0.00, K),
    (0.45, GRAB),
    (0.95, P(LIFT_HIGH, hips=KNEEL_LEGS["hips"] + V((0, 0, 0.02)))),
    (1.60, P(KHUG, hips=KNEEL_LEGS["hips"] + V((0, 0, 0.01)))),
    (2.10, P(KHUG, spine_r=(-5, 0, 0), head_r=(20, 11, 5))),
    (3.00, KHUG),
]


def lift_hug(t):
    return timeline(LIFT_KEYS, t)


def hug_nuzzle(t):                         # 껴안고 볼 비비기(엔딩 B, 4~7초) 3초 루프
    w = PI2 * t / 3.0
    p = P(KHUG)
    p["hips"] = KHUG["hips"] + V((0.008 * math.sin(w), 0, 0.002 * math.sin(2 * w)))
    p["spine_r"] = (-3 + 1.0 * math.sin(2 * w), 3.0 * math.sin(w), 0)
    p["head_r"] = (18 + 2.0 * math.sin(2 * w + 0.5), 9 + 6.0 * math.sin(2 * w), 4 + 4.0 * math.sin(2 * w + 1.2))
    sq = 0.006 * (0.5 + 0.5 * math.sin(2 * w))
    p["handL"] = HUG_ARMS["handL"] + V((-sq, sq, 0))
    p["handR"] = HUG_ARMS["handR"] + V((sq, sq, 0))
    return p


# 망토로 감싸 안고 일어서기(오프닝 7.5~9.0초)
CARRY_STAND = P(**CARRY_ARMS, hips=V((0, 0, -0.014)), spine_r=(2, 0, 0), head_r=(14, 4, 0),
                footL=foot("L", dy=-0.20), footR=foot("R", dy=0.10))
WRAP_KEYS = [
    (0.00, K),
    (0.40, GRAB),
    (0.95, P(**KNEEL_LEGS, **CARRY_ARMS, hips_r=(3, 0, 0), spine_r=(6, 0, 0), head_r=(16, 4, 0))),
    (1.40, P(**CARRY_ARMS, hips=V((0, -0.06, -0.30)), hips_r=(10, 0, 0), spine_r=(16, 0, 0), head_r=(12, 4, 0),
             footL=V((0.100, -0.290, ANK["L"].z)), footR=foot("R", dy=0.22, dz=0.05), footR_r=(55, 0), kneeR=V((0, -1, -0.2)))),
    (1.90, P(CARRY_STAND, spine_r=(5, 0, 0))),
    (2.20, CARRY_STAND),
]


def wrap_stand(t):
    return timeline(WRAP_KEYS, t)


# ================================================================ 자는 모습(침대)
# 기존 옛 마왕 에셋(AN_DemonKing_Sleep_Loop / TossTurn / Wake_Start)에 대응하는 세 가지.
# 원점 = 골반 바로 아래의 매트리스 윗면. 몸은 Y축을 따라 눕는다(머리 +Y, 발 -Y), 위를 보고 누움.
LIE_HIPS = V((0.0, 0.004, 0.115 - rig.head0["J_Bip_C_Hips"].z))
SLEEP = P(hips=LIE_HIPS, hips_r=(-90, 0, 0), spine_r=(4, 0, 0), head_r=(12, 0, 28),
          footL=V((0.105, -0.800, 0.075)), footL_r=(-96, 18), kneeL=V((0.25, 0, 1)),
          footR=V((-0.090, -0.930, 0.070)), footR_r=(-96, -14), kneeR=V((-0.1, 0, 1)),
          # 오른손은 배 위에, 왼팔은 옆(고양이 쪽)으로 내려놓음
          handR=V((-0.030, 0.100, 0.238)), handR_w=1.0, elbowR=V((-1, 0, -0.3)), hdirR=V((1, 0.1, -0.1)), hpalmR=V((0, 0, -1)), curlR=0.45,
          handL=V((0.420, 0.200, 0.050)), handL_w=1.0, elbowL=V((0.2, -1, 0.2)), hdirL=V((0.9, -0.3, 0)), hpalmL=V((0, 0, 1)), curlL=0.55)


def sleep_loop(t):                         # 4초 루프: 느리고 깊은 숨
    w = PI2 * t / 4.0
    b = math.sin(w)
    p = P(SLEEP)
    p["spine_r"] = (4 - 1.4 * b, 0, 0)                 # 숨 들이쉴 때 가슴이 살짝 들림
    p["hips"] = LIE_HIPS + V((0, 0, 0.0015 * b))
    p["handR"] = SLEEP["handR"] + V((0, 0, 0.007 * b))  # 배 위의 손이 숨에 따라 오르내림
    p["head_r"] = (12 + 0.4 * b, 0, 28)
    return p


TOSS_KEYS = [
    (0.0, SLEEP),
    (0.6, P(SLEEP, head_r=(10, 0, 10), spine_r=(2, 0, 0))),
    # 왼쪽으로 반쯤 돌아누우며 무릎을 끌어올리고 오른손이 가슴 쪽으로 넘어옴
    (1.7, P(SLEEP, hips=LIE_HIPS + V((0.03, 0, 0.01)), hips_r=(-90, 32, 0), spine_r=(8, 0, 10), head_r=(14, 0, 38),
            footL=V((0.150, -0.600, 0.090)), kneeL=V((0.8, 0, 0.6)), footR=V((-0.020, -0.860, 0.090)), footR_r=(-96, 20),
            handR=V((0.120, 0.230, 0.210)), elbowR=V((-0.6, -0.6, 0.4)), hdirR=V((1, 0.2, -0.3)), curlR=0.55,
            handL=V((0.400, 0.300, 0.050)))),
    (2.5, P(SLEEP, hips=LIE_HIPS + V((0.03, 0, 0.01)), hips_r=(-90, 30, 0), spine_r=(7, 0, 9), head_r=(14, 0, 36),
            footL=V((0.150, -0.610, 0.090)), kneeL=V((0.8, 0, 0.6)), footR=V((-0.020, -0.860, 0.090)), footR_r=(-96, 20),
            handR=V((0.120, 0.230, 0.210)), elbowR=V((-0.6, -0.6, 0.4)), hdirR=V((1, 0.2, -0.3)), curlR=0.55,
            handL=V((0.400, 0.300, 0.050)))),
    (3.6, SLEEP),
    (4.0, SLEEP),
]


def toss_turn(t):
    return timeline(TOSS_KEYS, t)


_BED = dict(handL_w=1.0, handR_w=1.0, hdirL=V((0.3, -1, 0)), hpalmL=V((0, 0, -1)), hdirR=V((-0.3, -1, 0)), hpalmR=V((0, 0, -1)),
            elbowL=V((1, 0.6, 0.2)), elbowR=V((-1, 0.6, 0.2)), curlL=0.15, curlR=0.15)
WAKE_KEYS = [
    (0.0, SLEEP),
    # 뒤척이며 고개를 바로 하고 두 손으로 침대를 짚음
    (0.6, P(SLEEP, **_BED, head_r=(10, 0, 4), handL=V((0.290, 0.130, 0.045)), handR=V((-0.290, 0.130, 0.045)))),
    # 상체를 반쯤 일으킴
    (1.5, P(SLEEP, **_BED, hips=LIE_HIPS + V((0, -0.015, -0.005)), hips_r=(-52, 0, 0), spine_r=(22, 0, 0), head_r=(20, 0, 0),
            handL=V((0.280, 0.110, 0.045)), handR=V((-0.280, 0.110, 0.045)))),
    # 앉음
    (2.4, P(SLEEP, **_BED, hips=LIE_HIPS + V((0, -0.025, -0.010)), hips_r=(-10, 0, 0), spine_r=(12, 0, 0), head_r=(6, 0, 0),
            handL=V((0.260, 0.100, 0.045)), handR=V((-0.260, 0.100, 0.045)))),
    # 고양이가 있던 쪽(왼쪽)을 돌아봄
    (3.0, P(SLEEP, **_BED, hips=LIE_HIPS + V((0, -0.025, -0.010)), hips_r=(-8, 0, 0), spine_r=(10, 0, 6), head_r=(8, 0, 24),
            handL=V((0.260, 0.100, 0.045)), handR=V((-0.260, 0.100, 0.045)))),
]


def wake_start(t):
    return timeline(WAKE_KEYS, t)


# ================================================================ 굽기
MOTIONS = [
    # 이름, 프레임 수, 함수, 루프, 용도
    ("Idle", 90, idle, True, "기본 서 있기"),
    ("LanternWalk", 33, lantern_walk, True, "오프닝 5~6초: 랜턴 들고 걷기(왼손)"),
    ("KneelReach", 78, kneel_reach, False, "오프닝 6.0~7.5초 / 엔딩 E1 11.5~14.5초: 무릎 꿇고 손 내밀기"),
    ("WrapStand", 66, wrap_stand, False, "오프닝 7.5~9.0초: 감싸 안고 일어서기"),
    ("CarryWalk", 38, carry_walk, True, "오프닝 9~10초: 안고 걷기"),
    ("Run", 18, run, True, "엔딩 E1 5.5~8.5초: 달리기"),
    ("SuddenStop", 42, sudden_stop, False, "엔딩 E1: 급정지(휘청)"),
    ("CatchBreath", 72, catch_breath, True, "엔딩 E1 8.5~11.5초: 숨 고르기"),
    ("ReachIdle", 90, reach_idle, True, "엔딩 E2: 손 내민 대기 루프(기본)"),
    ("ReachIdle_Lean", 90, reach_lean, True, "엔딩 E2: 고양이가 다가올 때 앞으로 기울기"),
    ("ReachIdle_Tremble", 90, reach_tremble, True, "엔딩 E2: 고양이가 멀어질 때 손 떨림"),
    ("WithdrawNod", 96, withdraw_nod, False, "엔딩 A 1~4초: 손 거두고 끄덕"),
    ("LiftHug", 90, lift_hug, False, "엔딩 B 1~4초: 번쩍 안아 올리기"),
    ("HugNuzzle", 90, hug_nuzzle, True, "엔딩 B 4~7초: 껴안고 볼 비비기"),
    ("Sleep_Loop", 120, sleep_loop, True, "메인메뉴·튜토리얼 인트로: 침대에서 자는 루프(원점 = 골반 아래 매트리스 면, 머리 +Y)"),
    ("TossTurn", 120, toss_turn, False, "각성도 연출: 뒤척임(끝나면 자는 자세로 돌아옴)"),
    ("Wake_Start", 90, wake_start, False, "기상: 일어나 앉아 왼쪽을 돌아봄"),
]
ONLY = [a for a in sys.argv[sys.argv.index("--") + 1:]] if "--" in sys.argv else []
manifest = []
for name, nfr, fn, loop, use in MOTIONS:
    if ONLY and name not in ONLY:
        continue
    act = bake(rig, ch, "A_Maou_" + name, nfr, fn, loop=loop)
    manifest.append(dict(name=act.name, frames=nfr, seconds=round(nfr / FPS, 3), loop=loop, use=use))
    print("ANIM", act.name, nfr, "frames", "loop" if loop else "once")

sc.frame_start, sc.frame_end = 0, 90
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_40_Anim.blend"))

# ---------------------------------------------------------------- UE용 FBX(뼈대 + 모션, 동작마다 파일 하나)
exp_dir = os.path.join(ROOT, r"SourceArt\Maou\Export\Anim")
os.makedirs(exp_dir, exist_ok=True)
for o in sc.objects:
    o.select_set(o is arm)
    if o.type == 'MESH':
        o.hide_viewport = True              # 내보내는 동안 메시 변형 계산을 건너뜀(저장한 .blend에는 영향 없음)
bpy.context.view_layer.objects.active = arm
for m in manifest:
    act = bpy.data.actions[m["name"]]
    rig.use_action(act)
    sc.frame_start, sc.frame_end = 0, m["frames"]
    path = os.path.join(exp_dir, m["name"] + ".fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={'ARMATURE'}, add_leaf_bones=False,
                             bake_anim=True, bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False,
                             bake_anim_use_all_actions=False, bake_anim_force_startend_keying=True,
                             bake_anim_step=1.0, bake_anim_simplify_factor=0.0, axis_forward='-Z', axis_up='Y')
    m["fbx"] = path
    print("FBX", path, os.path.getsize(path))
with open(os.path.join(exp_dir, "A_Maou_manifest.json"), "w", encoding="utf-8") as f:
    json.dump({"fps": FPS, "skeleton": "SK_Maou_v3.fbx (203본)", "in_place": True,
               "note": "전부 제자리 모션. 이동은 시퀀서/BP에서. 치마·베일·뒷머리 흔들림 사슬(J_Sec_*)까지 구워져 있다. "
                       "UE에서 물리를 따로 걸 경우 그 사슬의 구운 키는 무시하면 된다. 표정(모프)은 들어 있지 않다.",
               "motions": manifest}, f, ensure_ascii=False, indent=1)
print("STEP40_DONE")
