"""Encode explicitly regenerated opening stills into fresh, hash-pinned segments."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from PIL import Image

ROOT=Path('D:/Catrun')
ART=ROOT/'SourceArt/Cutscene/Production/20261204_Opening_v3/Opening'
sys.path.insert(0,str(ROOT/'Scripts/CineSets/CutsceneMedia20261203'))
from prepare_illustrations import motion_filter
SHOTS=[('OP_00_HallPaint',30,'hold'),('OP_01_Window',72,'zoom_in'),
       ('OP_02_Caught',66,'pan_down'),('OP_03_Command',72,'pan_right'),
       ('OP_04a_Bell',36,'hold'),('OP_04b_HeadsTurn',42,'punch'),
       ('OP_05_WindowNight',72,'zoom_out'),('OP_06_Sleep',30,'hold')]

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);ap.add_argument('--available',action='store_true')
    args=ap.parse_args();out=Path(args.out).resolve()
    assert out.is_relative_to(ROOT/'Saved/CineSets20261202')
    out.mkdir(parents=True,exist_ok=True);rows=[]
    for i,(name,n,motion) in enumerate(SHOTS):
        src=ART/(name+'.png');movie=out/(name+'.mp4');record=out/(name+'.json')
        if args.available and not src.exists():continue
        with Image.open(src) as im:assert im.size==(1672,941) and im.format=='PNG';im.verify()
        digest=sha(src)
        if movie.exists():
            old=json.loads(record.read_text());assert old['source_sha256']==digest and old['sha256']==sha(movie)
        else:
            subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n','-filter_threads','1',
                '-loop','1','-framerate','30','-i',str(src),'-vf',motion_filter(1920,1080,n,motion),
                '-frames:v',str(n),'-c:v','libx264','-threads','2','-preset','medium','-crf','18',
                '-pix_fmt','yuv420p','-movflags','+faststart',str(movie)],check=True)
        probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(movie)]))['streams'][0]
        assert int(probe['nb_frames'])==n and probe['avg_frame_rate']=='30/1'
        row={'id':name,'path':str(movie),'frames':n,'sha256':sha(movie),'source':str(src),
             'source_sha256':digest,'motion':motion,'incoming_wipe_frames':0 if i==5 else 30 if i==0 else 9}
        assert sha(src)==digest
        record.write_text(json.dumps(row,indent=2),encoding='utf-8');rows.append(row)
    result={'ok':len(rows)==8,'source_art':str(ART),'illustrations':rows,'frames':sum(r['frames'] for r in rows)}
    (out/'illustrations.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({'ok':result['ok'],'encoded':len(rows),'frames':result['frames']}))
if __name__=='__main__':main()
