"""Prepare the director's opening audition cue sheet, optionally render offline."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import wave

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Scripts/CatAudioDirector"))
sys.path.insert(0, str(ROOT / "Scripts/CineSets/CutsceneMedia20261203"))
import cat_audio as cad
from prepare_illustrations import ROOT as LOCK_ROOT, heavy_slot

ART = ROOT / "SourceArt/Audio/Cinematic20261202"
OUT = ROOT / "Saved/CatAudioDirector/OpeningMix20261203_Prep"
RATE = 48000
TOTAL = 24 * RATE
ASSET = "Opening_Rain_SFX_Audition"
# id, selected key, timeline start, source trim, duration, gain dB, fades in/out (seconds)
CUES = [
    ("rain_field", "rain_loop", 0, 0, 10.5, -1, 1, 1.5),
    ("thunder_far", "thunder_distant", 1.2, 0, 2.8, -6, .02, .65),
    ("kitten_call", "cat_meow_small", 2.1, 0, 2.1, 0, .005, .09),
    ("lightning_flash", "lightning", 4.2, 0, 1.6, 0, .003, .45),
    ("grass_approach", "footsteps_grass", 5, .6, 1, 0, .015, .09),
    ("cat_warning", "cat_hiss", 6.4, 0, .67, -2, .005, .03),
    ("cloak_lift", "cloak_swish", 7.63, 0, 1.35, -1, .01, .06),
    ("gate_shut", "door_close_thud", 10, 0, 1, -5, .005, .25),
    ("armor_return", "armor_clank", 13.7, 0, .52, -2, .003, .025),
    ("window_cat", "wildcat_meow_distant", 20.8, 0, 2.2, 0, .02, .32),
    ("rain_sleep", "rain_loop", 23, 12, 1, -9, .3, .04),
]
MARKERS = {"lead": 0, "I1": 11, "I2": 13.4, "I3": 15.6, "I4a": 18, "I4b": 19.2,
           "I5": 20.6, "I6": 23, "end_exclusive": 24}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def samples(seconds):
    n = Decimal(str(seconds)) * RATE
    if n != int(n):
        raise ValueError(f"Not an exact 48 kHz sample boundary: {seconds}s")
    return int(n)


def header(path):
    with wave.open(str(path), "rb") as wav:
        if (wav.getframerate(), wav.getsampwidth(), wav.getcomptype()) != (RATE, 2, "NONE"):
            raise ValueError(f"Expected 48 kHz PCM16: {path}")
        return {"channels": wav.getnchannels(), "frames": wav.getnframes(), "rate": RATE, "bits": 16}


def cue_sheet():
    selection = ART / "selection_final.json"
    manifest = ART / "manifest.json"
    selected = read(selection)["pick"]
    candidates = {(i["id"], c["file"]): c for i in read(manifest)["items"] for c in i["candidates"]}
    sources = {}
    cues = []
    for cue, key, start, trim, duration, gain, fade_in, fade_out in CUES:
        if key not in sources:
            rel = selected[key]
            candidate = candidates[key, rel]
            path = (ART / rel).resolve(strict=True)
            if not path.is_relative_to(ART.resolve()) or path.suffix.lower() != ".wav":
                raise ValueError(f"{cue}: invalid selected path {path}")
            digest = cad.sha256(path)
            measured = header(path)
            if digest != candidate["sha256"] or measured["channels"] not in (1, 2):
                raise ValueError(f"{cue}: source hash or channel mismatch {path}")
            sources[key] = {"path": str(path), "sha256": digest, **measured,
                            "provenance": candidate["sources"], "manifest_candidate": candidate}
        start_n, trim_n, count, fi, fo = map(samples, (start, trim, duration, fade_in, fade_out))
        if (min(start_n, trim_n, fi, fo) < 0 or count <= 0 or start_n + count > TOTAL
                or trim_n + count > sources[key]["frames"] or fi + fo > count):
            raise ValueError(f"{cue}: invalid placement/selected source length")
        cues.append({"id": cue, "key": key, "loop": False, "gain_db": gain, "start_seconds": start,
                     "trim_seconds": trim, "duration_seconds": duration, "start_sample": start_n,
                     "source_start_sample": trim_n, "sample_count": count, "fade_in_samples": fi,
                     "fade_out_samples": fo, "end_sample_exclusive": start_n + count})
    return {"placements": cues, "sources": sources, "control_files":
            {str(p): cad.sha256(p) for p in (selection, manifest)},
            "markers": {k: {"seconds": s, "frame": samples(s)//1600, "sample": samples(s)}
                        for k, s in MARKERS.items()}}


def raw_command(sheet, path):
    cmd = [cad.find_tool("ffmpeg"), "-nostdin", "-hide_banner", "-loglevel", "error",
           "-filter_threads", "1", "-filter_complex_threads", "1", "-y"]
    filters, labels = [], []
    for i, c in enumerate(sheet["placements"]):
        source = sheet["sources"][c["key"]]
        cmd.extend(["-protocol_whitelist", "file,pipe", "-threads", "1", "-i", source["path"]])
        a, n = c["source_start_sample"], c["sample_count"]
        channel = ("pan=stereo|c0=0.70710678*c0|c1=0.70710678*c0," if source["channels"] == 1 else "")
        filters.append(f"[{i}:a]atrim=start_sample={a}:end_sample={a+n},asetpts=PTS-STARTPTS,"
                       f"aformat=sample_fmts=fltp,{channel}volume={c['gain_db']}dB,"
                       f"afade=t=in:ss=0:ns={c['fade_in_samples']},"
                       f"afade=t=out:ss={n-c['fade_out_samples']}:ns={c['fade_out_samples']},"
                       f"adelay={c['start_sample']}S:all=1[c{i}]")
        labels.append(f"[c{i}]")
    # Three simultaneous signals at most. Common attenuation protects the integer premix.
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:duration=longest:normalize=0,"
                   f"volume=-10dB,atrim=end_sample={TOTAL}[mix]")
    return cmd + ["-filter_complex", ";".join(filters), "-map", "[mix]", "-threads", "1",
                  "-ar", str(RATE), "-ac", "2", "-c:a", "pcm_s16le", "-bitexact", str(path)]


class OneThreadRunner(cad.Runner):
    """Keep the stock pipeline's logging/retries, limit every native child in this invocation."""
    def call(self, args, label, timeout=180):
        cmd = list(args)
        if Path(cmd[0]).stem.lower() == "ffmpeg":
            cmd[1:1] = ["-filter_threads", "1", "-filter_complex_threads", "1", "-threads", "1"]
            cmd[-1:-1] = ["-threads", "1"]
        else:
            cmd[1:1] = ["-threads", "1"]
        return super().call(cmd, label, timeout)


def check_processes():
    # Exact process names and UBT hosted by dotnet, following the opening assembly.
    script = """$ErrorActionPreference='Stop'
    $active=@(Get-CimInstance Win32_Process | Where-Object {
      $_.Name -in @('ffmpeg.exe','ffprobe.exe','UnrealEditor.exe','UnrealEditor-Cmd.exe',
      'UnrealBuildTool.exe','Build.exe','blender.exe','ShaderCompileWorker.exe') -or
      ($_.Name -eq 'dotnet.exe' -and $_.CommandLine -match 'UnrealBuildTool') })
    if ($active.Count) { throw (($active | ForEach-Object { "$($_.Name) $($_.ProcessId)" }) -join ', ') }"""
    subprocess.run(["pwsh", "-NoProfile", "-Command", script], check=True, timeout=25)


def render(out, sheet, brief, report):
    if ROOT.resolve() != LOCK_ROOT.resolve():
        raise ValueError("Render must run in the main Catrun checkout that owns the shared editor lock")
    raw = Path(brief["assets"][0]["source_path"])
    check_processes()
    with heavy_slot():
        check_processes()
        base = cad.Runner
        try:
            cmd = raw_command(sheet, raw)
            cad.save_json(out / "mix_command.json", cmd)
            base(out / "mix_logs.jsonl").call(cmd, ASSET + ":mix")
            expected = {"channels": 2, "frames": TOTAL, "rate": RATE, "bits": 16}
            if header(raw) != expected:
                raise ValueError("Premix has unexpected format or sample count")
            report["raw_mix"] = {"path": str(raw), "sha256": cad.sha256(raw), **expected}
            cad.Runner = OneThreadRunner
            run, manifest = cad.run_pipeline(out / "brief.json", "local", out, workers=1)
            report["pipeline_run"] = str(run)
            qa = cad.qa_run(run)
            if manifest["status"] != "ready_for_import" or not qa["passed"]:
                raise ValueError(f"Local finishing or independent QA failed; inspect {run}")
            asset, = manifest["assets"]
            if asset["id"] != ASSET or header(Path(asset["path"])) != expected:
                raise ValueError("Finished mix has unexpected ID, format or sample count")
            for data in sheet["sources"].values():
                if cad.sha256(data["path"]) != data["sha256"]:
                    raise ValueError(f"Selected source changed during assembly: {data['path']}")
            for path, digest in sheet["control_files"].items():
                if cad.sha256(path) != digest:
                    raise ValueError(f"Source metadata changed during assembly: {path}")
            report.update(final_path=asset["path"], final_sha256=asset["sha256"],
                          final_header=expected, qa=qa, selected_sources_preserved=True)
        finally:
            cad.Runner = base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true", help="Encode under the shared slot after grant")
    args = parser.parse_args()
    out = OUT / (("Render_" if args.render else "Plan_") +
                 datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ_") + uuid4().hex[:8])
    out.mkdir(parents=True, exist_ok=False)
    print(str(out), flush=True)
    report = {"status": "failed", "failed_ids": [ASSET], "mode": "local", "loop": False,
              "music": "unselected", "bell": {"key": "bell_small", "status": "deferred",
              "seconds": 19.2, "frame": 576, "sample": 921600}, "final_picture_sync": "pending",
              "listening_review": "pending", "final_cinematic_audio": False}
    try:
        sheet = cue_sheet()
        cad.save_json(out / "cue_sheet.json", sheet)
        cad.save_json(out / "director_brief.json", {
            "source": "Director assignment, merged from BGM/SFX planning",
            "request": "Prepare a 24-second opening audition mix from approved local rain and effects.",
            "bgm_proposal": "Omit music until selected. No replacement or generation.",
            "sfx_proposal": "Use the eleven director-specified placements recorded in cue_sheet.json. "
                            "Keep the unselected I4b bell pending. Omit purring.",
            "lead": "First eleven seconds are provisional until final field/hall picture sync."})
        brief = {"assets": [{"id": ASSET, "kind": "bgm", "loop": False, "duration_seconds": 24,
                 "prompt": "Opening audition soundscape. Selected local rain and effects only. "
                           "Stereo -18 LUFS profile. Bell, final picture sync and listening pending.",
                 "source_path": str(out / "Opening_Rain_SFX_Raw.wav")}]}
        cad.save_json(out / "brief.json", brief)
        if args.render:
            render(out, sheet, brief, report)
        report.update(status="audition_rendered" if args.render else "plan_only", failed_ids=[])
    except Exception as error:
        report["error"] = str(error)
        raise
    finally:
        cad.save_json(out / "report.json", report)


if __name__ == "__main__":
    main()
