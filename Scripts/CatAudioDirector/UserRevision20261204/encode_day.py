"""Encode Claude's eight-second footage with the already-selected day wind."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path('D:/Catrun')
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--frames',required=True);ap.add_argument('--out',required=True);ap.add_argument('--movie',required=True)
    a=ap.parse_args();frames=Path(a.frames).resolve();out=Path(a.out).resolve();movie=Path(a.movie).resolve()
    assert frames.is_relative_to(ROOT/'Saved/CineSets20261202') and out.is_relative_to(ROOT/'Saved/CatAudioDirector')
    assert movie.is_relative_to(ROOT/'Content/Movies/CatrunEnding20261203') and not movie.exists()
    out.mkdir(parents=True,exist_ok=False)
    inputs={}
    for i in range(240):
        p=frames/f'f{i:04d}.png';assert p.is_file();inputs[str(p)]=sha(p)
    old=ROOT/'Saved/CatAudioDirector/Ending20261203_BGMPlan01/day_mux.json'
    cue=json.loads(old.read_text(encoding='utf-8-sig'))['cue'];sound=Path(cue['source_path'])
    assert sha(sound)==cue['source_sha256'];inputs[str(sound)]=sha(sound)
    # The same selected 7.7-second nonloop wind plays once, with a quiet tail.
    audio='atrim=duration=7.7,asetpts=PTS-STARTPTS,volume=0.22,afade=t=in:d=0.15,afade=t=out:st=6.2:d=1.5,apad=whole_len=384000,atrim=end_sample=384000'
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n','-framerate','30','-i',str(frames/'f%04d.png'),
         '-i',str(sound),'-map','0:v:0','-map','1:a:0','-frames:v','240','-t','8','-af',audio,
         '-c:v','libx264','-threads','2','-preset','medium','-crf','18','-pix_fmt','yuv420p',
         '-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',str(movie)]
    subprocess.run(cmd,check=True)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(movie)]))
    v=next(s for s in probe['streams'] if s['codec_type']=='video');au=next(s for s in probe['streams'] if s['codec_type']=='audio')
    assert int(v['nb_frames'])==240 and v['width']==1920 and v['height']==1080 and v['avg_frame_rate']=='30/1'
    assert abs(float(au['duration'])-8)<1/48000
    preserved=all(sha(p)==h for p,h in inputs.items());assert preserved
    r={'ok':True,'movie_path':str(movie),'movie_sha256':sha(movie),'frames':240,'duration_seconds':8,
       'source_frames':str(frames),'input_hashes':inputs,'sources_preserved':preserved,'output_probe':probe,
       'audio':'Existing selected wind_gate source once at gain0.22, 7.7sec plus0.3sec silent tail; no new generated audio.',
       'cue_source':cue,'command':cmd,'listening_review':'not_performed'}
    (out/'day_mux.json').write_text(json.dumps(r,indent=2),encoding='utf-8');print(json.dumps({'ok':True,'movie':str(movie)}))
if __name__=='__main__':main()
