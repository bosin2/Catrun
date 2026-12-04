"""Prepare reusable motion clips from the eleven actual papyrus originals.

These clips are NOT a completed opening/ending. No final assembly, replacement
capture, audio, transition, or game import is implied. Original PNGs stay intact.
Run without --render for a lightweight inventory and missing-dependency report.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from datetime import datetime, timezone

ROOT = Path("C:/Users/whghk/Catrun")
ART = ROOT / "SourceArt/Cutscene/Production/20261202_RoughPapyrus_v1"
OUTPUT = Path("D:/CatrunCandidates/CutsceneMedia")
FPS = 30
# Published duration values; the optional one-second OP_03 cut remains undecided.
SHOTS = [
    ("OP_01", 72, "zoom_in"), ("OP_02", 66, "pan_down"),
    ("OP_03", 72, "pan_right"), ("OP_04a", 36, "hold"),
    ("OP_04b", 42, "punch"), ("OP_05", 72, "zoom_out"),
    ("EP_A2", 120, "zoom_in"), ("EP_A3", 120, "zoom_in"),
    ("EP_A4", 120, "zoom_out"), ("EP_B1", 120, "zoom_in"),
    ("EP_B2", 120, "hold"),
]
MISSING = {
    "OP_00": "Final Maou C06 end-frame, capture-matched papyrus painting",
    "OP_06": "Final MainMenu camera, sleeping Maou + cat with bell; matched painting",
    "EP_A1": "Actual final daytime field shot with cat, matched painting",
    "EP_B3": "Same final MainMenu composition, bell removed; matched painting",
    "opening_3d": "Actual approved 0-10s field and hall footage",
    "ending_a_field": "Actual approved pre-rendered field footage",
    "watercolor": "Actual shared watercolor transition render/mask, not generic xfade",
    "audio": "Approved existing/generated audio aligned to the real shots",
}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(command):
    child = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        stdout, stderr = child.communicate()
    except BaseException:
        # Release the shared slot only after our exact child has stopped.
        child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        raise
    if child.returncode:
        raise RuntimeError(f"Native exit {child.returncode}: {stderr[-4000:]}")
    return stdout


def probe(path, count=False):
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0"]
    if count:
        command += ["-count_frames"]
    command += ["-show_entries", "stream=width,height,pix_fmt,avg_frame_rate,nb_read_frames,duration", "-of", "json", str(path)]
    return json.loads(run(command))["streams"][0]


def motion_filter(width, height, frames, motion):
    # Preserve the original aspect ratio before zoompan. zoompan itself scales
    # its crop to the output dimensions and would squash non-16:9 originals.
    p = f"(on/{frames - 1})"
    smooth = f"({p}*{p}*(3-2*{p}))"
    crop_p = f"(n/{frames - 1})"
    crop_smooth = f"({crop_p}*{crop_p}*(3-2*{crop_p}))"
    crop_x, crop_y = "(iw-ow)/2", "(ih-oh)/2"
    if motion == "pan_down":
        crop_y = f"(ih-oh)*{crop_smooth}"
    if motion == "pan_right":
        crop_x = f"(iw-ow)*{crop_smooth}"
    cover = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
             f"crop={width}:{height}:x='{crop_x}':y='{crop_y}'")
    zoom = "1"
    if motion == "zoom_in":
        zoom = f"1+0.04*{smooth}"
    elif motion == "zoom_out":
        zoom = f"1.04-0.04*{smooth}"
    elif motion == "punch":
        zoom = "1+0.08*min(on/5,1)"
    x = "(iw-iw/zoom)/2"
    y = "(ih-ih/zoom)/2"
    return f"{cover},zoompan=z='{zoom}':x='{x}':y='{y}':d=1:s={width}x{height}:fps={FPS},setsar=1,format=yuv420p"


@contextmanager
def heavy_slot():
    lock = ROOT / "Saved/ClaudeParallel/editor.lock"
    owner = lock / "owner.txt"
    token = f"cutscene-media pid={os.getpid()} time={datetime.now(timezone.utc).isoformat()}"
    # All cooperative runners use this same atomic directory acquisition.
    # Also reject an interactive engine or build which does not own that lock.
    check = "$p=@(Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('UnrealEditor.exe','UnrealEditor-Cmd.exe','blender.exe','UnrealBuildTool.exe') -or ($_.Name -eq 'dotnet.exe' -and $_.CommandLine -match 'UnrealBuildTool') }); if($p.Count){exit 2}"
    run(["pwsh", "-NoProfile", "-Command", check])
    lock.mkdir()
    try:
        owner.write_text(token, encoding="utf-8")
        run(["pwsh", "-NoProfile", "-Command", check])
        yield
    finally:
        if owner.is_file() and owner.read_text(encoding="utf-8") == token:
            owner.unlink()
            lock.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="New Run_* directory; never overwrites")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--ids", nargs="*", help="Optional subset of actual illustration IDs")
    parser.add_argument("--size", default="1920x1080")
    args = parser.parse_args()
    if not re.fullmatch(r"Run_[A-Za-z0-9_]+", args.run):
        parser.error("run must be one fresh Run_* directory name")
    if not re.fullmatch(r"\d+x\d+", args.size):
        parser.error("size must be WIDTHxHEIGHT")
    width, height = map(int, args.size.split("x"))
    if min(width, height) < 90 or max(width, height) > 3840 or width % 2 or height % 2 or width * 9 != height * 16:
        parser.error("use even 16:9 dimensions between 160x90 and 3840x2160")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        parser.error("ffmpeg and ffprobe must be installed")
    chosen = [shot for shot in SHOTS if args.ids is None or shot[0] in args.ids]
    if not chosen or (args.ids and set(args.ids) - {shot[0] for shot in SHOTS}):
        parser.error("unknown or empty shot selection")
    out = OUTPUT / args.run
    out.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((ART / "manifest.json").read_text(encoding="utf-8-sig"))
    sources = {item["id"]: ART / item["relative_native_path"] for item in manifest["items"]}
    report = {"purpose": "illustration_motion_parts_only_not_final_media", "complete_flow": False,
              "created_utc": datetime.now(timezone.utc).isoformat(), "fps": FPS, "size": [width, height],
              "missing_final_dependencies": MISSING, "timing_option": "OP_03 optional shortening unresolved",
              "watercolor_rendered": False, "audio_rendered": False, "shots": [], "status": "failed"}
    try:
        for shot_id, frames, motion in chosen:
            source = sources[shot_id].resolve(strict=True)
            if not source.is_relative_to(ART.resolve()) or source.suffix.lower() != ".png":
                raise ValueError(f"Unexpected source path: {source}")
            report["shots"].append({"id": shot_id, "source": str(source), "source_sha256": sha(source),
                                    "source_probe": probe(source), "frames": frames, "motion": motion,
                                    "native_4k": False, "filter": motion_filter(width, height, frames, motion)})
        if args.render:
            with heavy_slot():
                for shot in report["shots"]:
                    target = out / f'{shot["id"]}_motion.mp4'
                    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-n", "-filter_threads", "1",
                               "-loop", "1", "-framerate", str(FPS), "-i", shot["source"],
                               "-vf", shot["filter"], "-frames:v", str(shot["frames"]),
                               "-an", "-c:v", "libx264", "-threads", "2", "-preset", "medium", "-crf", "18",
                               "-movflags", "+faststart", str(target)]
                    run(command)
                    actual = probe(target, count=True)
                    if (int(actual["nb_read_frames"]) != shot["frames"] or
                        [actual["width"], actual["height"]] != [width, height] or
                        actual["avg_frame_rate"] != "30/1" or actual["pix_fmt"] != "yuv420p" or
                        abs(float(actual["duration"]) - shot["frames"] / FPS) > 1 / FPS):
                        raise ValueError(f"Encoded video contract failed: {actual}")
                    shot.update(output=str(target), output_sha256=sha(target), output_probe=actual, native_exit=0)
        for shot in report["shots"]:
            if sha(shot["source"]) != shot["source_sha256"]:
                raise ValueError(f'Source changed during processing: {shot["id"]}')
        report["source_preservation"] = True
        report["status"] = "motion_parts_encoded" if args.render else "inventory_only"
    except Exception as error:
        report["error"] = str(error)
        raise
    finally:
        (out / "manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(out / "manifest.json"), "shots": len(chosen)}))


if __name__ == "__main__":
    main()
