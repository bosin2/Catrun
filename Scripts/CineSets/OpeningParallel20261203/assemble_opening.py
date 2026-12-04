"""Build latest-source opening movie with native-timed field lead and documented illustration timing."""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
ROOT=Path('D:/Catrun');BASE=ROOT/'Saved/CineSets20261202'
ART=ROOT/'SourceArt/Cutscene/Production/20261203_Redraw_v2/Opening'
REV=os.environ.get('OPENING_ASSEMBLY_REV','01')
OUT=BASE/('opening_assembly_parallel'+REV);OUT.mkdir(exist_ok=True)
MOV=ROOT/('Content/Movies/CatrunOpening20261203/Opening_parallel'+REV+'.mp4')
sys.path.insert(0,str(ROOT/'Scripts/CineSets/CutsceneMedia20261203'))
from prepare_illustrations import motion_filter
SHOTS=[('OP_00_HallPaint',30,'hold'),('OP_01_Window',72,'zoom_in'),('OP_02_Caught',66,'pan_down'),('OP_03_Command',72,'pan_right'),('OP_04a_Bell',36,'hold'),('OP_04b_HeadsTurn',42,'punch'),('OP_05_WindowNight',72,'zoom_out'),('OP_06_Sleep',30,'hold')]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(cmd):
 r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 if r.returncode:raise RuntimeError(r.stderr[-5000:])
 return r.stdout
def encode(args,p):
 if p.exists():return
 run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n','-filter_threads','1',*args,'-c:v','libx264','-threads','2','-preset','medium','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(p)])
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--prepare',action='store_true');args=ap.parse_args()
 for name,n,motion in SHOTS:
  encode(['-loop','1','-framerate','30','-i',str(ART/(name+'.png')),'-vf',motion_filter(1920,1080,n,motion),'-frames:v',str(n)],OUT/(name+'.mp4'))
 if args.prepare:return
 film=BASE/os.environ.get('OPENING_FILM_RUN','opening_parallel_film02');fr=json.loads((film/'film.json').read_text(encoding='utf-8-sig'));assert fr['ok'] and len(fr['rows'])==450
 mask=BASE/'opening_mask02';mr=json.loads((mask/'mask_export.json').read_text(encoding='utf-8-sig'));assert mr['ok']
 lead=OUT/'Opening_Field15sec.mp4'
 encode(['-framerate','30','-i',str(film/'f%04d.png'),'-frames:v','450'],lead)
 paths=[lead,*[OUT/(s[0]+'.mp4') for s in SHOTS]];counts=[420,*[s[1] for s in SHOTS]]
 wipes={1:30,2:9,3:9,4:9,5:9,7:9,8:9};lines=[];pieces=[]
 for n,idx in ((30,9),(9,10)):
  ids=[i for i,k in wipes.items() if k==n]
  lines.append(f'[{idx}:v]extractplanes=r,settb=1/30,setpts=N,split={len(ids)}'+''.join(f'[m{i}]' for i in ids))
 for i,n in enumerate(counts):
  ch=f'[{i}:v]trim=end_frame={n},setsar=1,format=yuv420p,settb=1/30,setpts=N'
  if i+1 in wipes:
   length=wipes[i+1];lines.append(ch+f',split[s{i}][t{i}]')
   lines.append(f'[t{i}]trim=start_frame={n-1},setpts=N,loop=loop={length-1}:size=1:start=0,settb=1/30,setpts=N[f{i}]')
  else:lines.append(ch+f'[s{i}]')
  if i in wipes:
   length=wipes[i];lines.append(f'[s{i}]split[h{i}][b{i}]')
   lines.append(f'[h{i}]trim=end_frame={length},setpts=N[hh{i}]')
   lines.append(f'[f{i-1}][m{i}]alphamerge[fg{i}]')
   lines.append(f'[hh{i}][fg{i}]overlay=shortest=1:format=yuv420[w{i}]');pieces.append(f'[w{i}]')
   if n>length:lines.append(f'[b{i}]trim=start_frame={length},setpts=N[bb{i}]');pieces.append(f'[bb{i}]')
   else:lines.append(f'[b{i}]nullsink')
  else:pieces.append(f'[s{i}]')
 lines.append(''.join(pieces)+f'concat=n={len(pieces)}:v=1:a=0,settb=1/30,setpts=N[v]')
 cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n','-filter_complex_threads','1']
 for p in paths:cmd+=['-threads','1','-i',str(p)]
 for n in (30,9):cmd+=['-framerate','30','-i',str(mask/f'cover{n}_%02d.png')]
 selection_path=ROOT/'SourceArt/Audio/Cinematic20261202/selection_final.json'
 selected=json.loads(selection_path.read_text(encoding='utf-8-sig'));rain=selection_path.parent/selected['pick']['rain_loop']
 if REV!='01':
  sys.path.insert(0,str(ROOT/'Scripts/CatAudioDirector/OpeningParallel20261203'))
  from prepare_selected_rain import prepare
  audio=prepare(REV);cmd+=['-i',audio['wav']]
 MOV.parent.mkdir(parents=True,exist_ok=True)
 cmd+=['-filter_complex',';'.join(lines),'-map','[v]']
 if REV!='01':cmd+=['-map','11:a:0','-c:a','aac','-b:a','192k','-ar','48000']
 else:cmd+=['-an']
 cmd+=['-c:v','libx264','-threads','2','-preset','medium','-crf','18','-pix_fmt','yuv420p','-fps_mode','passthrough','-movflags','+faststart',str(MOV)]
 run(cmd)
 probe=json.loads(run(['ffprobe','-v','error','-count_frames','-show_streams','-of','json',str(MOV)]))['streams'][0]
 assert probe['nb_read_frames']=='840' and probe['avg_frame_rate']=='30/1'
 r={'ok':True,'movie':str(MOV),'sha256':sha(MOV),'frames':840,'duration_seconds':28,'probe':probe,'lead_3d_frames':420,'source_lead':str(lead),'source_stills':{str(ART/(n+'.png')):sha(ART/(n+'.png')) for n,_,_ in SHOTS},'actual_watercolor_mask':str(mask/'mask_export.json'),'audio':(audio if REV!='01' else 'None; no fabricated audio mix'),'limitations':['I6 and OP00 existing illustrations are composed from scene descriptions, not pixel-matched paintovers.','3D footage is saved-sequence frame evaluation, not MRQ temporal supersampling.'],'menu_image':str(ART/'OP_06_Sleep.png')}
 (OUT/'assembly.json').write_text(json.dumps(r,indent=2));print(json.dumps({'ok':True,'movie':str(MOV),'frames':840}))
if __name__=='__main__':main()

