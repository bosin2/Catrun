"""Assemble the opening MP4 from reviewed source media. Default mode is read-only."""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys
from uuid import uuid4

from prepare_illustrations import ART, OUTPUT, ROOT, SHOTS, heavy_slot, run, sha


PARTS = OUTPUT / "Run_motion_20261203_0125"
MANIFEST_HASH = "ceac4dd119a3897beafe0f29e76f948a247f8b1d3e6476204d43367e40171b14"
MATERIAL = ROOT / ("Content/UI/Transitions/CodexClaude_20261202/"
                   "Run_20261202_220745_cd552ed1/M_UI_WatercolorWipe.uasset")
SHOTS_OPEN = [(name, frames) for name, frames, _ in SHOTS if name.startswith("OP_")]
TIMELINE = [("Lead_OP_00", 330), *SHOTS_OPEN, ("OP_06", 30)]
WIPES = [i for i in range(1, len(TIMELINE)) if TIMELINE[i][0] != "OP_04b"]
FPS = 30
WIPE_FRAMES = 9
ROOTS = (ROOT / "SourceArt", ROOT / "Saved", OUTPUT)
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv"}
FF_INPUT = ["-protocol_whitelist", "file,pipe", "-threads", "1"]
REQUIRED = {
    "lead": "Reviewed 330-frame field, hall and capture-matched OP_00 lead",
    "i6": "Reviewed 3840x2160 I6 painting and the matching MainMenu camera capture",
    "watercolor": "Nine outgoing-cover mask frames exported from the shared UI material",
    "audio": "Reviewed 24-second opening mix",
}


def template():
    def asset():
        return {"path": "", "sha256": ""}

    return {
        "lead": {**asset(), "review": ""},
        "i6": {**asset(), "menu_capture": asset(), "review": ""},
        "watercolor": {"material_sha256": "", "export_reference": "", "channel": "alpha",
                       "movie": asset()},
        "audio": {**asset(), "review": ""},
    }


def timeline():
    cursor = 0
    rows = []
    for i, (name, frames) in enumerate(TIMELINE):
        rows.append({"shot": name, "start": cursor, "end_exclusive": cursor + frames,
                     "incoming_watercolor_frames": WIPE_FRAMES if i in WIPES else 0})
        cursor += frames
    if cursor != 720 or len(WIPES) != 6 or sum(n for _, n in SHOTS_OPEN) != 360:
        raise ValueError("Opening timeline differs from the documented 24-second cut")
    return rows


def bound(path, roots):
    p = Path(path)
    if not p.is_absolute():
        raise ValueError(f"Expected an absolute path: {p}")
    p = p.resolve(strict=True)
    if not p.is_file() or not any(p.is_relative_to(root.resolve()) for root in roots):
        raise ValueError(f"File outside the allowed input roots: {p}")
    return p


def track(path, digest, hashes, roots, suffixes):
    p = bound(path, roots)
    if p.suffix.lower() not in suffixes or not re.fullmatch("[a-fA-F0-9]{64}", digest or ""):
        raise ValueError(f"Invalid input type or missing SHA-256: {p}")
    if sha(p) != digest.lower():
        raise ValueError(f"SHA-256 mismatch: {p}")
    hashes[p] = digest.lower()
    return p


def motion_inputs(hashes):
    manifest = track(PARTS / "manifest.json", MANIFEST_HASH, hashes, [PARTS], {".json"})
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if data["status"] != "motion_parts_encoded" or not data["source_preservation"]:
        raise ValueError("Motion preparation was incomplete")
    indexed = {s["id"]: s for s in data["shots"]}
    paths = []
    for name, frames in SHOTS_OPEN:
        shot = indexed[name]
        if shot["frames"] != frames or shot["native_exit"] != 0:
            raise ValueError(f"Unexpected motion contract: {name}")
        track(shot["source"], shot["source_sha256"], hashes, [ART], {".png"})
        paths.append(track(shot["output"], shot["output_sha256"], hashes, [PARTS], {".mp4"}))
    return paths


def media_inputs(spec, hashes):
    paths, issues = {}, {}

    def asset(record, suffixes):
        return track(record["path"], record["sha256"], hashes, ROOTS, suffixes)

    for name, description in REQUIRED.items():
        if name not in spec:
            issues[name] = description
            continue
        try:
            record = spec[name]
            evidence = record.get("export_reference" if name == "watercolor" else "review")
            if not isinstance(evidence, str) or not evidence.strip():
                raise ValueError("Missing capture/export or review reference")
            if name == "watercolor":
                track(MATERIAL, record["material_sha256"], hashes, [ROOT / "Content"], {".uasset"})
                if record["channel"] not in ("alpha", "gray"):
                    raise ValueError("channel must be alpha or gray")
                if ("movie" in record) == ("frames" in record):
                    raise ValueError("Supply exactly one mask movie or a list of nine mask frames")
                if "movie" in record:
                    paths[name] = ["-i", str(asset(record["movie"], VIDEO_SUFFIXES))]
                else:
                    frames = [asset(f, {".png"}) for f in record["frames"]]
                    if len(frames) != WIPE_FRAMES:
                        raise ValueError("Expected nine consecutive mask PNGs")
                    folder = frames[0].parent
                    expected = [folder / f"cover_{i:02}.png" for i in range(WIPE_FRAMES)]
                    if frames != expected or (folder / "cover_09.png").exists() or "%" in str(folder):
                        raise ValueError("Use one cover_00.png through cover_08.png sequence")
                    paths[name] = ["-f", "image2", "-framerate", "30", "-start_number", "0",
                                   "-i", str(folder / "cover_%02d.png")]
            elif name == "i6":
                paths["menu_capture"] = asset(record["menu_capture"], {".png"})
                paths[name] = asset(record, {".png"})
                if hashes[paths[name]] == hashes[paths["menu_capture"]]:
                    raise ValueError("I6 painting and reference capture have identical bytes")
            else:
                paths[name] = asset(record, VIDEO_SUFFIXES if name == "lead" else {".wav", ".flac"})
        except (KeyError, TypeError, AttributeError, OSError, ValueError) as exc:
            issues[name] = str(exc)
    return paths, issues


def streams(args, selector, timestamps=False):
    fields = ("stream=codec_name,width,height,pix_fmt,avg_frame_rate,time_base,nb_read_frames,"
              "duration_ts,sample_rate,channels,sample_aspect_ratio")
    command = ["ffprobe", "-v", "error", "-select_streams", selector, *FF_INPUT]
    if timestamps:
        fields += ":frame=best_effort_timestamp"
        command += ["-count_frames", "-show_frames"]
    return json.loads(run(command + ["-show_entries", fields, "-of", "json", *args]))


def video(args, count, size=(1920, 1080)):
    data = streams(args, "v:0", timestamps=True)
    stream = data["streams"][0]
    pts = [int(f["best_effort_timestamp"]) for f in data["frames"]]
    tb = Fraction(stream["time_base"])
    if (int(stream["nb_read_frames"]) != count or len(pts) != count
            or (stream["width"], stream["height"]) != size
            or stream.get("sample_aspect_ratio", "1:1") not in {"1:1", "N/A"}
            or Fraction(stream["avg_frame_rate"]) != FPS
            or any((t - pts[0]) * tb != Fraction(i, FPS) for i, t in enumerate(pts))):
        raise ValueError(f"Expected square-pixel {size} at 30 fps, {count} regularly spaced frames: {args[-1]}")
    return stream


def still(path):
    data = streams(["-i", str(path)], "v:0", timestamps=True)["streams"][0]
    if (data["codec_name"], data["width"], data["height"], int(data["nb_read_frames"])) != ("png", 3840, 2160, 1):
        raise ValueError(f"Expected one uncropped 3840x2160 PNG: {path}")


def audio(path, encoded=False):
    data = streams(["-i", str(path)], "a:0")["streams"][0]
    duration = int(data["duration_ts"]) * Fraction(data["time_base"])
    if duration != 24 or (encoded and data["codec_name"] != "aac"):
        raise ValueError(f"Expected exact 24-second audio mix: {path}")
    return data


def cover_filter(channel):
    return "alphaextract,format=gray" if channel == "alpha" else "format=gray"


def inspect_mask(args, channel):
    fmt = video(args, WIPE_FRAMES)["pix_fmt"]
    if channel == "gray" and not fmt.startswith("gray"):
        raise ValueError(f"Expected a grayscale Cover export, got {fmt}")
    # Verify coverage on a sampled grid. Exact endpoints and spatially varying
    # intermediate values catch reversed, opaque and uniform-opacity exports.
    filt = cover_filter(channel) + ",scale=96:54:flags=area,format=gray"
    command = ["ffmpeg", "-hide_banner", "-v", "error", "-nostdin", "-filter_threads", "1",
               *FF_INPUT, *args, "-vf", filt, "-c:v", "rawvideo", "-threads", "1",
               "-f", "framemd5", "-"]
    digest_rows = [line.split(",")[-1].strip() for line in run(command).splitlines()
                   if line and not line.startswith("#")]
    uniform = [hashlib.md5(bytes([v]) * (96 * 54)).hexdigest() for v in range(256)]
    if (len(digest_rows) != WIPE_FRAMES or digest_rows[0] != uniform[255]
            or digest_rows[-1] != uniform[0] or digest_rows[4] in uniform):
        raise ValueError("Mask must hold outgoing Cover=1 first, a spatial wipe midpoint and Cover=0 last")


def graph(channel):
    lines, pieces = [], []
    lines.append(f"[8:v]{cover_filter(channel)},settb=1/30,setpts=N,split={len(WIPES)}"
                 + "".join(f"[m{i}]" for i in WIPES))
    for i, (_, frames) in enumerate(TIMELINE):
        chain = f"[{i}:v]"
        if i == 7:
            chain += f"scale=1920:1080:flags=lanczos,loop=loop={frames-1}:size=1:start=0,"
        chain += f"trim=end_frame={frames},setsar=1,format=yuv420p,settb=1/30,setpts=N"
        if i + 1 in WIPES:
            lines.append(chain + f",split[shot{i}][tail{i}]")
            # Feed exactly nine copies of the outgoing last frame to alphamerge.
            lines.append(f"[tail{i}]trim=start_frame={frames-1},setpts=N,"
                         f"loop=loop={WIPE_FRAMES-1}:size=1:start=0,settb=1/30,setpts=N[freeze{i}]")
        else:
            lines.append(chain + f"[shot{i}]")
        if i in WIPES:
            lines.append(f"[shot{i}]split[head{i}][body{i}]")
            lines.append(f"[head{i}]trim=end_frame={WIPE_FRAMES},setpts=N[h{i}]")
            lines.append(f"[body{i}]trim=start_frame={WIPE_FRAMES},setpts=N[b{i}]")
            lines.append(f"[freeze{i-1}][m{i}]alphamerge[fg{i}]")
            lines.append(f"[h{i}][fg{i}]overlay=shortest=1:format=yuv420[w{i}]")
            pieces.extend([f"[w{i}]", f"[b{i}]"])
        else:
            pieces.append(f"[shot{i}]")
    lines.append("".join(pieces) + f"concat=n={len(pieces)}:v=1:a=0,settb=1/30,setpts=N[v]")
    return ";\n".join(lines)


def encode(paths, motions, spec, out):
    # Fixed input indexes: lead, six illustration movies, I6, mask, audio.
    for p, (_, count) in zip([paths["lead"], *motions], TIMELINE[:-1], strict=True):
        video(["-i", str(p)], count)
    for key in ("i6", "menu_capture"):
        still(paths[key])
    channel = spec["watercolor"]["channel"]
    inspect_mask(paths["watercolor"], channel)
    audio(paths["audio"])

    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-xerror", "-nostdin", "-n",
            "-filter_complex_threads", "1"]
    for p in [paths["lead"], *motions]:
        args.extend([*FF_INPUT, "-i", str(p)])
    args += [*FF_INPUT, "-framerate", "30", "-i", str(paths["i6"]),
             *FF_INPUT, *paths["watercolor"], *FF_INPUT, "-i", str(paths["audio"]),
             "-filter_complex", graph(channel), "-map", "[v]", "-map", "9:a:0",
             "-c:v", "libx264", "-threads:v", "2", "-crf", "18", "-preset", "medium",
             "-pix_fmt", "yuv420p", "-fps_mode", "passthrough", "-video_track_timescale", "30000",
             "-c:a", "aac", "-threads:a", "1", "-b:a", "256k", "-ar", "48000",
             "-movflags", "+faststart", str(out)]
    run(args)
    result = video(["-i", str(out)], 720)
    if (result["codec_name"] != "h264" or result["pix_fmt"] != "yuv420p"
            or int(result["duration_ts"]) * Fraction(result["time_base"]) != 24):
        raise ValueError("Output H.264 verification failed")
    return {"video": result, "audio": audio(out, encoded=True)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, help="Completed input JSON inside the media output tree")
    parser.add_argument("--template", action="store_true", help="Print blank JSON input template")
    parser.add_argument("--render", action="store_true", help="Acquire the shared slot and assemble")
    args = parser.parse_args()
    if args.template:
        if args.render or args.inputs:
            parser.error("--template is a standalone command")
        print(json.dumps(template(), indent=2))
        return 0

    hashes = {}
    spec = {}
    if args.inputs:
        p = bound(args.inputs, [OUTPUT])
        hashes[p] = sha(p)
        spec = json.loads(p.read_text(encoding="utf-8-sig"))
    motions = motion_inputs(hashes)
    paths, issues = media_inputs(spec, hashes)
    report = {"status": "missing_inputs" if issues else "hashes_verified_media_probes_pending",
              "timeline": timeline(), "runtime_menu_reveal_frames": 60,
              "verified_motion_parts": len(motions), "issues": issues}
    if issues or not args.render:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2 if issues else 0

    with heavy_slot():
        run(["pwsh", "-NoProfile", "-Command",
             "$p=@(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { "
             "$_.Name -in @('ffmpeg.exe','ffprobe.exe','UnrealEditor.exe','UnrealEditor-Cmd.exe',"
             "'UnrealBuildTool.exe','Build.exe','blender.exe') -or ($_.Name -eq 'dotnet.exe' "
             "-and $_.CommandLine -match 'UnrealBuildTool') }); if ($p.Count) { throw "
             "('Shared process active: ' + ($p.Name -join ', ')) }"])
        out = OUTPUT / ("Run_opening_" + uuid4().hex)
        out.mkdir(exist_ok=False)
        print(f"Opening assembly run: {out}", flush=True)
        partial = out / "incomplete.mp4"
        report.update(status="interrupted", inputs=spec, input_sha256={str(p): h for p, h in hashes.items()})
        try:
            report["probe"] = encode(paths, motions, spec, partial)
            for p, digest in hashes.items():
                if sha(p) != digest:
                    raise ValueError(f"Source changed during assembly: {p}")
            report["output_sha256"] = sha(partial)
            partial.rename(out / "Opening.mp4")
            report.update(status="opening_encoded", output=str(out / "Opening.mp4"), source_preservation=True)
        except Exception as exc:
            report.update(status="failed", error=str(exc))
            raise
        finally:
            (out / "assembly.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": report["status"], "output": report["output"]}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, IndexError, OSError, RuntimeError, TypeError) as exc:
        sys.exit(f"Opening assembly failed: {exc}")
