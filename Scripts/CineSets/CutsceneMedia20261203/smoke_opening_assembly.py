"""Exercise the production opening graph with synthetic colors. No production assets are read."""
import argparse
from fractions import Fraction
import json
import struct
import sys
from uuid import uuid4
import zlib

import assemble_opening as opening
from prepare_illustrations import OUTPUT, heavy_slot, run, sha


# Independent editorial expectations: starts, end-exclusive, incoming transition.
CUTS = [0, 330, 402, 468, 540, 576, 618, 690, 720]
WIPES = {330, 402, 468, 540, 618, 690}
COLORS = [(196, 32, 40), (36, 164, 76), (42, 64, 200), (220, 180, 44),
          (168, 42, 164), (36, 180, 196), (218, 100, 40), (96, 80, 150)]
FFMPEG = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-xerror", "-n",
          "-cpucount", "1", "-filter_threads", "1", "-filter_complex_threads", "1"]


def mask_frames(folder):
    """Write synthetic RGBA8 covering masks that retreat from right to left."""
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data)))

    width, height = 1920, 1080
    header = chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 6, 0, 0, 0))
    for i in range(9):
        covered = width * (8 - i) // 8
        row = b"\x00" + b"\xff\xff\xff\xff" * covered + b"\xff\xff\xff\x00" * (width - covered)
        pixels = chunk(b"IDAT", zlib.compress(row * height, level=1))
        with (folder / f"cover_{i:02}.png").open("xb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + header + pixels + chunk(b"IEND", b""))


def render(folder, movie):
    command = FFMPEG.copy()
    for i, color in enumerate(COLORS):
        # I6 is a single UHD image; graph() performs its scale and 30-frame hold.
        count = 1 if i == 7 else CUTS[i + 1] - CUTS[i]
        size = "3840x2160" if i == 7 else "1920x1080"
        command += ["-f", "lavfi", "-i", f"color=c=0x{bytes(color).hex()}:s={size}:r=30,trim=end_frame={count}"]
    command += ["-f", "image2", "-threads", "1", "-framerate", "30", "-start_number", "0",
                "-i", str(folder / "cover_%02d.png"), "-f", "lavfi", "-i",
                "anullsrc=r=48000:cl=stereo:d=24", "-filter_complex", opening.graph("alpha"),
                "-map", "[v]", "-map", "9:a:0", "-c:v", "libx264", "-threads:v", "1",
                "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p", "-fps_mode", "passthrough",
                "-video_track_timescale", "30000", "-c:a", "aac", "-threads:a", "1", "-ar", "48000",
                "-movflags", "+faststart", str(movie)]
    run(command)


def sample_frames(folder, movie):
    # Two 2x2 patches are decoded from the encoded movie. Chroma-aligned coordinates
    # sample the left and right quarters well away from the moving mask edge.
    raw = folder / "sampled_4x2.rgb"
    patches = ("[0:v]split[l][r];[l]crop=2:2:480:540[a];[r]crop=2:2:1440:540[b];"
               "[a][b]hstack,format=rgb24[p]")
    run([*FFMPEG, "-threads", "1", "-i", str(movie), "-filter_complex", patches, "-map", "[p]",
         "-an", "-c:v", "rawvideo", "-threads:v", "1", "-fps_mode", "passthrough", "-f", "rawvideo", str(raw)])
    data = raw.read_bytes()
    if len(data) != 720 * 24:
        raise ValueError(f"Expected 720 RGB frames of 4x2 pixels, got {len(data)} bytes")
    return [(tuple(data[n:n + 3]), tuple(data[n + 6:n + 9])) for n in range(0, len(data), 24)]


def check_pixels(samples):
    checks = []
    for i, incoming in enumerate(COLORS):
        start, end = CUTS[i:i + 2]
        outgoing = COLORS[i - 1]
        landmarks = {start, end - 1}
        if start in WIPES:
            landmarks.update([start + 4, start + 8])
        for frame in range(start, end):
            offset = frame - start
            # Wipe edge equals a sample point at offsets 2 and 6; omit these two
            # frames from the spatial assertion to avoid chroma siting ambiguity.
            if start in WIPES and offset in (2, 6):
                continue
            expected = (incoming, incoming)
            if start in WIPES and offset < 9:
                expected = (outgoing if offset < 6 else incoming, outgoing if offset < 2 else incoming)
            actual = samples[frame]
            if any(abs(a - b) > 12 for patch, ref in zip(actual, expected)
                   for a, b in zip(patch, ref)):
                raise ValueError(f"Frame {frame} RGB samples {actual}, expected {expected} (tolerance 12)")
            if frame in landmarks:
                checks.append({"frame": frame, "actual_left_right": actual, "expected_left_right": expected})
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Acquire the shared heavy slot and execute diagnostic")
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return
    with heavy_slot():
        run(["pwsh", "-NoProfile", "-Command",
             "$p=@(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { "
             "$_.Name -in @('ffmpeg.exe','ffprobe.exe','UnrealEditor.exe','UnrealEditor-Cmd.exe',"
             "'UnrealBuildTool.exe','Build.exe','blender.exe') -or ($_.Name -eq 'dotnet.exe' "
             "-and $_.CommandLine -match 'UnrealBuildTool') }); if ($p.Count) { throw "
             "('Shared process active: ' + ($p.Name -join ', ')) }"])
        folder = OUTPUT / ("Run_opening_smoke_" + uuid4().hex)
        folder.mkdir(exist_ok=False)
        print(f"Synthetic diagnostic run: {folder}", flush=True)
        movie = folder / "SYNTHETIC_diagnostic.mp4"
        report = {"purpose": "synthetic_graph_diagnostic_only", "production_media": False,
                  "status": "interrupted", "graph": opening.graph("alpha")}
        try:
            mask_frames(folder)
            render(folder, movie)
            actual = opening.video(["-i", str(movie)], 720)
            if (actual["codec_name"] != "h264" or actual["pix_fmt"] != "yuv420p"
                    or int(actual["duration_ts"]) * Fraction(actual["time_base"]) != 24):
                raise ValueError(f"Unexpected output video: {actual}")
            report["video"] = actual
            report["audio"] = opening.audio(movie, encoded=True)
            report["landmarks"] = check_pixels(sample_frames(folder, movie))
            report.update(status="passed", movie_sha256=sha(movie))
        except Exception as exc:
            report.update(status="failed", error=str(exc))
            raise
        finally:
            with (folder / "smoke.json").open("x", encoding="utf-8") as f:
                json.dump(report, f, indent=2)
        print(f"Synthetic diagnostic passed: {folder / 'smoke.json'}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, IndexError, OSError, RuntimeError) as exc:
        sys.exit(f"Synthetic diagnostic failed: {exc}")
