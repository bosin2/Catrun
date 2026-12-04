"""HLSL bodies and geometry for the 2026-12-02 Stage1 portal FX pass (grander portal).

One master knob: MPC_PortalFX.PortalEnergy (scalar, default 1.0). Every layer reads it as input `FX`.
  0   = dim idle portal, 1 = gameplay look (default), 2 = cinematic surge, 2.5 = practical max.
Shared pulse: 2.1 rad/s (period ~3.0 s), used by rim, halo, runes, stone glow, floor pool and rays.
"""
import math

MARK = '// PortalFX20261202'

# ---------------------------------------------------------------- shared materials (in place)
SURFACE_COLOR = MARK + """
// contact ripple (MPC PortalTouch 0..1, PortalTouchUV.xy); zero effect when PortalTouch == 0
float Tch = saturate(PortalTouch);
float Live = step(0.0001, Tch);
float2 TP = UV - PortalTouchUV.xy;
float2 TA = TP * float2(1.05 / 1.8, 1.0);
float TD = length(TA);
float Rad = Tch * 0.6;
float TFade = pow(max(1.0 - Tch, 0.0), 0.6) * Live;
float Wv = TD - Rad;
float Ring1 = exp(-pow(Wv / 0.011, 2.0));
float Ring2 = 0.75 * exp(-pow((Wv + 0.055) / 0.009, 2.0)) * smoothstep(0.045, 0.075, Rad);
float Ring3 = 0.50 * exp(-pow((Wv + 0.110) / 0.008, 2.0)) * smoothstep(0.100, 0.130, Rad);
float Rings = (Ring1 + Ring2 + Ring3) * TFade;
float Trough = (exp(-pow((Wv + 0.026) / 0.016, 2.0)) + 0.8 * exp(-pow((Wv + 0.082) / 0.013, 2.0)) * smoothstep(0.045, 0.075, Rad))
             * (1.0 - smoothstep(-0.004, 0.004, Wv + 0.0));
float Dim = 1.0 - 0.65 * saturate(Trough) * TFade;
float2 TDir = TP / max(length(TP), 0.0001);
float Wobble = 0.022 * TFade * exp(-pow((Wv + 0.03) / 0.05, 2.0)) * sin(Wv * 95.0);
float2 UVw = UV - TDir * Wobble;
float3 TouchRing = float3(0.72, 0.90, 1.0) * 14.0 * Rings;
float2 P = (UVw - 0.5) * 2.0;
float R = length(P);
float A = atan2(P.y, P.x + 0.00001);
float Boost = max(FX, 0.0);
float Drive = 0.45 + 0.55 * Boost;
float Motion = T * PortalFlowSpeed;
float Spin = Motion * (0.8 + 0.35 * Boost);
float Turbulence = 0.46 * sin(5.0 * A + 10.0 * R - 0.7 * Spin)
                 + 0.23 * sin(8.0 * A - 18.0 * R + 0.53 * Spin);
float LR = log(max(R, 0.045));
float Phase = 2.0 * A + 4.4 * LR - Spin + Turbulence;
float Phase2 = -3.0 * A + 6.2 * LR - 1.6 * Spin + 0.6 * Turbulence;
float Phase3 = 5.0 * A + 9.0 * LR - 2.7 * Spin;
float Ribbon = pow(saturate(0.5 + 0.5 * cos(Phase)), 2.2);
float Ribbon2 = pow(saturate(0.5 + 0.5 * cos(Phase2)), 3.0);
float Ribbon3 = pow(saturate(0.5 + 0.5 * cos(Phase3)), 4.0) * (1.0 - smoothstep(0.12, 0.55, R));
float Fiber = pow(saturate(0.5 + 0.5 * sin(5.0 * Phase + 10.0 * R)), 10.0);
float Suck = frac(3.2 * LR + T * (0.55 + 0.55 * Boost) + 0.15 * sin(7.0 * A));
float SuckBand = pow(1.0 - Suck, 7.0) * smoothstep(0.10, 0.45, R) * (0.55 + 0.45 * sin(11.0 * A + 3.0 * LR));
float Interior = 1.0 - smoothstep(0.78, 0.95, R);
float Spiral = smoothstep(0.06, 0.23, R) * Interior;
float Edge = R - (0.901 + 0.008 * sin(8.0 * A - Motion) + 0.005 * sin(15.0 * A + Motion));
float Rim = exp(-pow(Edge / 0.021, 2.0));
float Haze = exp(-26.0 * abs(Edge));
float Pulse = 0.5 + 0.5 * sin(T * 2.1);
float Chase = pow(0.5 + 0.5 * sin(6.0 * A - T * 3.3), 3.0);
float Mix = saturate(0.40 + 0.28 * cos(A - 3.0 * R - Motion * 0.33) + 0.20 * Ribbon - 0.12 * Ribbon2);
float3 FlowColor = lerp(PortalViolet.rgb, PortalCyan.rgb, Mix);
float Depth = smoothstep(0.05, 0.80, R);
float3 Body = PortalBlue.rgb * (0.22 + 0.62 * Depth) * Interior;
float3 Stream = FlowColor * (0.30 + 1.15 * Ribbon + 0.24 * Fiber) * Spiral * (0.55 + 0.45 * Depth)
              + PortalViolet.rgb * 0.70 * Ribbon2 * Spiral
              + PortalCyan.rgb * 1.10 * SuckBand * Interior;
float3 Eye = lerp(PortalCyan.rgb, float3(0.80, 0.93, 1.0), 0.55)
           * (1.3 * exp(-R * R / 0.0035) + 0.9 * Ribbon3) * (0.75 + 0.35 * Pulse);
float3 RimColor = lerp(PortalCyan.rgb, PortalViolet.rgb, 0.12 + 0.11 * sin(3.0 * A + Motion));
float RimPattern = 0.80 + 0.20 * sin(12.0 * A + R * 32.0 - Motion * 2.0);
float RimPulse = 0.70 + 0.50 * Pulse + 0.35 * Chase;
return (Drive * PortalEnergy * (Body + Stream + Eye)
     + PortalRimIntensity * RimColor * (Rim * RimPattern * RimPulse * (0.55 + 0.45 * Boost)
                                        + (0.10 + 0.10 * Pulse) * Haze * Drive)) * Dim + TouchRing;
"""

CORE_COLOR = MARK + """
float2 P = (UV - 0.5) * 2.0;
float R = length(P);
float A = atan2(P.y, P.x + 0.00001);
float Boost = max(FX, 0.0);
float Drive = 0.45 + 0.55 * Boost;
float Motion = T * PortalFlowSpeed;
float LR = log(max(R, 0.045));
float Phase = 2.0 * A + 4.4 * LR - Motion;
float Ribbon = pow(saturate(0.5 + 0.5 * cos(Phase)), 2.2);
float Tunnel = 1.0 / max(R, 0.06);
float Rings = pow(saturate(0.5 + 0.5 * cos(6.2831853 * (0.32 * Tunnel - T * (0.35 + 0.35 * Boost)) + 0.6 * sin(3.0 * A))), 7.0)
            * smoothstep(0.06, 0.28, R) * (1.0 - smoothstep(0.80, 0.92, R));
float Fog = smoothstep(0.0, 0.75, R);
float3 InteriorColor = lerp(PortalBlue.rgb, PortalViolet.rgb, 0.27 + 0.15 * Ribbon);
float3 RingColor = lerp(PortalBlue.rgb * 2.2, PortalViolet.rgb, 0.35);
return Drive * PortalEnergy * (InteriorColor * (0.12 + 0.30 * Fog + 0.22 * Ribbon * Fog) + RingColor * 0.45 * Rings);
"""

HALO_COLOR = MARK + """
float2 P = (UV - 0.5) * 2.0;
float R = length(P);
float A = atan2(P.y, P.x + 0.00001);
float Boost = max(FX, 0.0);
float Motion = T * PortalFlowSpeed;
float Pulse = 0.5 + 0.5 * sin(T * 2.1);
float Band = exp(-pow((R - 0.87) / (0.040 + 0.018 * Pulse), 2.0));
float Breath = 0.66 + 0.34 * sin(12.0 * A + R * 39.0 - Motion * 2.4);
float Flare = pow(0.5 + 0.5 * sin(4.0 * A - T * 1.7), 6.0) + pow(0.5 + 0.5 * sin(7.0 * A + T * 1.1), 10.0);
float3 Tint = lerp(PortalCyan.rgb, PortalViolet.rgb, 0.29 + 0.23 * sin(3.0 * A + Motion));
return Tint * PortalEnergy * Band * (0.54 + 0.84 * Breath + 0.9 * Flare) * (0.35 + 0.65 * Boost) * (0.75 + 0.45 * Pulse);
"""

SPARK_COLOR = MARK + """
float2 Packed = UV * float2(12.0, 8.0);
float2 Cell = floor(Packed);
float I = Cell.x + 12.0 * Cell.y;
float Tint = fmod(I * 29.0 + 11.0, 96.0);
float3 Color = Tint < 67.0 ? SparkCyan.rgb : (Tint < 88.0 ? SparkViolet.rgb : float3(0.40, 0.84, 1.0));
return SparkIntensity * Color * (Tint >= 88.0 ? 1.38 : 1.0) * (0.30 + 0.70 * max(FX, 0.0));
"""

# ---------------------------------------------------------------- new materials
# Runes: opaque lit; emissive travels up the arch in sync with the rim pulse.
RUNE_EMISSIVE = MARK + """
float Boost = max(FX, 0.0);
float Wave = 0.5 + 0.5 * sin(T * 2.1 - LP.z * 0.022);
float Pulse = 0.5 + 0.5 * sin(T * 2.1);
return RuneColor.rgb * (EmissionStrength + RuneGlow) * (0.35 + 0.65 * Wave) * (0.25 + 0.75 * Boost) * (0.85 + 0.3 * Pulse);
"""

# Stone: duplicate of M_PortalFrame_Stone + emissive spill from the opening (mesh space; opening ellipse
# half 70 x 120 centred z=120 in SM_PortalFrame_Stone space), front side (-Y) weighted.
STONE_EMISSIVE = MARK + """
float Boost = max(FX, 0.0);
float2 E = float2(LP.x / 70.0, (LP.z - 120.0) / 120.0);
float D = length(E);
float Spill = exp(-max(D - 0.97, 0.0) * 5.5) * smoothstep(0.86, 0.99, D);
float Front = saturate((6.0 - LP.y) / 18.0);
float Pulse = 0.5 + 0.5 * sin(T * 2.1);
float Ang = atan2(E.y, E.x);
float Crawl = 0.75 + 0.25 * sin(5.0 * Ang - T * 1.4);
float3 Tint = lerp(GlowCyan.rgb, GlowViolet.rgb, 0.25 + 0.2 * sin(Ang * 2.0 + T * 0.5));
return Tint * StoneGlow * Spill * (0.35 + 0.65 * Front) * Crawl * (0.7 + 0.45 * Pulse) * Boost;
"""

# Floor pool: horizontal plane in front of the portal; plane-local (+-50), portal base at local y=+50.
FLOOR_COLOR = MARK + """
float Boost = max(FX, 0.0);
float2 Q = LP.xy / 50.0;
float2 Dd = float2(Q.x / 0.95, (Q.y - 1.0) / 1.75);
float Rr = length(Dd);
float Pool = exp(-3.0 * Rr * Rr);
float Core = exp(-pow(Q.x / 0.42, 2.0)) * exp(-pow((Q.y - 1.0) / 0.55, 2.0));
float Reflect = exp(-pow(Q.x / 0.26, 2.0)) * smoothstep(-0.5, 0.9, Q.y);
float Pulse = 0.5 + 0.5 * sin(T * 2.1);
float Ripple = 0.78 + 0.22 * sin(26.0 * Rr - T * 2.6) * (0.6 + 0.4 * sin(8.0 * Q.x + T * 1.2));
float Shimmer = 0.80 + 0.20 * sin(T * 2.1 + Q.y * 5.0) * sin(31.0 * Q.x - T * 0.9);
float Fade = (1.0 - smoothstep(0.80, 1.0, abs(Q.x))) * smoothstep(-1.0, -0.55, Q.y) * (1.0 - smoothstep(0.96, 1.0, Q.y));
float3 C = FXCyan.rgb * (Pool * Ripple + 0.9 * Core) + lerp(FXCyan.rgb, FXViolet.rgb, 0.35) * Reflect * Shimmer * 0.55;
return C * Fade * FloorIntensity * (0.75 + 0.35 * Pulse) * Boost;
"""

# Rays: vertical card just in front of the frame, centred on the opening; plane-local (+-50) x (+-50) scaled
# by component scale (RX, RY) -> BP units; opening ellipse half 52.5 x 90.
RAY_COLOR = MARK + """
float Boost = max(FX, 0.0);
float2 Q = float2(LP.x * RX / 52.5, LP.y * RY / 90.0);
float E = length(Q);
float Ang = atan2(Q.y, Q.x);
float Rays = 0.6 * pow(0.5 + 0.5 * sin(13.0 * Ang + 1.7 * sin(5.0 * Ang + T * 0.4) + T * 0.25), 4.0)
           + 0.4 * pow(0.5 + 0.5 * sin(29.0 * Ang - T * 0.35), 8.0);
float Fall = exp(-max(E - 1.0, 0.0) * 3.6) * smoothstep(0.92, 1.08, E);
float Veil = 0.18 * exp(-max(E - 1.0, 0.0) * 2.2) * smoothstep(0.90, 1.08, E);
float2 L = LP.xy / 50.0;
float Clip = 1.0 - smoothstep(0.55, 0.97, length(L));
float Pulse = 0.5 + 0.5 * sin(T * 2.1);
float3 Tint = lerp(FXCyan.rgb, FXViolet.rgb, 0.30 + 0.20 * sin(Ang * 3.0 + T * 0.3));
return Tint * (Rays * Fall + Veil) * Clip * RayIntensity * (0.70 + 0.45 * Pulse) * Boost * Boost;
"""

# Motes: N particles, two crossed cards each, drift up then get pulled into the portal centre.
MOTE_N = 48
MOTE_COLS, MOTE_ROWS = 8, 6
MOTE_INDEX = """float2 Packed = UV * float2(8.0, 6.0);
float2 Cell = floor(Packed);
float I = Cell.x + 8.0 * Cell.y;
float Hx = fmod(I * 37.0 + 11.0, 97.0) / 97.0;
float Hy = fmod(I * 61.0 + 29.0, 97.0) / 97.0;
float Hz = fmod(I * 43.0 + 5.0, 97.0) / 97.0;
float Hl = fmod(I * 71.0 + 3.0, 97.0) / 97.0;
float3 Start = float3((Hx - 0.5) * 150.0, -35.0 - 150.0 * Hy, 10.0 + 185.0 * Hz);
float3 EndP = float3(0.0, 4.0, 90.0);
float Boost = max(FX, 0.0);
float Life = 3.5 + 3.0 * Hl;
float Age = frac(T * MoteSpeed * (0.6 + 0.4 * Boost) / Life + Hx * 0.73 + Hz * 0.31);
float K = pow(Age, 1.8);
"""
MOTE_OFFSET = MARK + "\n" + MOTE_INDEX + """float3 Pos = lerp(Start, EndP, K);
float3 Dd = Pos - EndP;
float Sw = 2.2 * K;
float Cs = cos(Sw), Sn = sin(Sw);
Dd = float3(Dd.x * Cs - Dd.z * Sn, Dd.y, Dd.x * Sn + Dd.z * Cs);
Pos = EndP + Dd;
Pos.z += 18.0 * sin(3.14159 * Age) * (1.0 - K);
Pos.z = max(Pos.z, 4.0);
float S = 1.0 - 0.75 * K;
return (Pos - Start) + (S - 1.0) * (LP - Start);
"""
MOTE_OPACITY = MARK + "\n" + MOTE_INDEX + """float2 Pq = (frac(Packed) - 0.5) / 0.35;
float Dot = 1.0 - smoothstep(0.05, 0.95, length(Pq));
float Gate = smoothstep(0.0, 0.12, Age) * (1.0 - smoothstep(0.86, 1.0, Age));
float Tw = 0.7 + 0.3 * sin(T * (4.0 + 3.0 * Hl) + I * 1.9);
return Dot * Dot * Gate * Tw;
"""
MOTE_COLOR = MARK + """
float2 Cell = floor(UV * float2(8.0, 6.0));
float I = Cell.x + 8.0 * Cell.y;
float Tint = fmod(I * 29.0 + 11.0, 48.0);
float3 C = Tint < 34.0 ? FXCyan.rgb : (Tint < 43.0 ? FXViolet.rgb : float3(0.75, 0.92, 1.0));
return C * MoteIntensity * (0.25 + 0.75 * max(FX, 0.0));
"""


def mote_start(i):
    hx = ((i * 37 + 11) % 97) / 97
    hy = ((i * 61 + 29) % 97) / 97
    hz = ((i * 43 + 5) % 97) / 97
    return ((hx - 0.5) * 150.0, -35.0 - 150.0 * hy, 10.0 + 185.0 * hz)


def mote_cards():
    """Per particle two crossed quads (XZ facing Y, YZ facing X); yields [(xyz, uv)]*4."""
    for i in range(MOTE_N):
        cx, cy, cz = mote_start(i)
        half = 1.4 + 1.6 * ((i * 31 + 7) % 97) / 97
        col, row = i % MOTE_COLS, i // MOTE_COLS
        for plane in ('xz', 'yz'):
            corners = []
            for x, z in ((0, 0), (1, 0), (1, 1), (0, 1)):
                a, b = (2 * x - 1) * half, (2 * z - 1) * half
                xyz = (cx + a, cy, cz + b) if plane == 'xz' else (cx, cy + a, cz + b)
                uv = ((col + 0.15 + 0.7 * x) / MOTE_COLS, (row + 0.15 + 0.7 * z) / MOTE_ROWS)
                corners.append((xyz, uv))
            yield corners
