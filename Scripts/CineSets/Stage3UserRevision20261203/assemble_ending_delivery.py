"""Offline complete review: real continuous E1/choice/outcome + labelled source epilogue composite.
No UE/assets modified. Native epilogue integration proof remains separate.
"""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def call(args):subprocess.run(args,check=True)
def ff(*args):call(['ffmpeg','-hide_banner','-loglevel','warning','-nostats','-nostdin','-n',*map(str,args)])

def main(run):
 run=Path(run).resolve();root=Path(__file__).resolve().parents[3]
 report=json.loads((run/'ending_preview.json').read_text());assert report['ok'] and report['protected_unchanged']
 if not (run/'preview_movie.json').exists():call([sys.executable,str(root/'Scripts/CineSets/Stage3UserRevision20261203/film_ending_review.py'),'--assemble',str(run)])
 native=json.loads((run/'preview_movie.json').read_text());assert sha(native['movie'])==native['sha256']
 frames=next(row['index'] for row in report['frames'] if 'EPILOGUE' in row['phase']);assert frames>0
 ep=json.loads((root/'Saved/CineSets20261202/ending_epilogue03/epilogue_candidate.json').read_text());assert ep['ok'] and sha(ep['movie'])==ep['movie_sha256']
 authored=json.loads((root/'Saved/CineSets20261202/ending_epilogue01/epilogue_candidate.json').read_text())
 outputdir=run/'complete_review';outputdir.mkdir(exist_ok=False)
 common=['-c:v','libx264','-threads','4','-preset','fast','-crf','18','-pix_fmt','yuv420p','-r','30','-c:a','aac','-b:a','192k','-ar','48000','-ac','2']
 first=outputdir/'01_native.mp4'
 ff('-i',native['movie'],'-vf',f'trim=end_frame={frames},setpts=PTS-STARTPTS','-af',f'atrim=end={frames/30:.9f},asetpts=PTS-STARTPTS','-t',f'{frames/30:.9f}',*common,first)
 segments=[{'path':str(first),'frames':frames,'kind':'actual_native_continuous_E1_choice_outcome'}]
 bars='drawbox=x=0:y=0:w=iw:h=73:color=black:t=fill,drawbox=x=0:y=ih-73:w=iw:h=73:color=black:t=fill'
 if report['ending']=='a':
  day=outputdir/'02_day_source.mp4';ff('-i',ep['movie'],'-vf','scale=1280:720,'+bars,'-t','2.5',*common,day)
  segments.append({'path':str(day),'frames':75,'kind':'offline_source_day_movie_composite','source':ep['movie'],'source_sha256':ep['movie_sha256']})
 names=['EP_A1_Field','EP_A2_Meet','EP_A3_Kittens','EP_A4_Hill'] if report['ending']=='a' else ['EP_B1_Hug','EP_B2_BellOff','EP_B3_Lap']
 for index,name in enumerate(names):
  source=root/'SourceArt/Cutscene/Production/20261203_Redraw_v2/Epilogue'/(name+'.png');assert sha(source)==authored['source_images'][name]
  out=outputdir/f'picture_{index}.mp4'
  vf="scale=1280:720,zoompan=z='1+0.025*on/119':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=120:s=1280x720:fps=30,"+bars
  ff('-i',source,'-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-vf',vf,'-t','4','-map','0:v:0','-map','1:a:0',*common,out)
  segments.append({'path':str(out),'frames':120,'kind':'offline_authored_picture_hold_4s','source':str(source),'source_sha256':sha(source)})
 listing=outputdir/'segments.ffconcat';listing.write_text('ffconcat version 1.0\n'+''.join("file '"+Path(x['path']).as_posix().replace("'","'\\''")+"'\n" for x in segments))
 total=sum(x['frames'] for x in segments);movie=run/('ending_'+report['ending']+'_complete_review.mp4')
 ff('-f','concat','-safe','0','-i',listing,'-c:v','copy','-c:a','aac','-b:a','192k','-t',f'{total/30:.9f}','-movflags','+faststart',movie)
 probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_streams','-show_format','-of','json',str(movie)],text=True));video=next(x for x in probe['streams'] if x['codec_type']=='video');audio=next(x for x in probe['streams'] if x['codec_type']=='audio')
 assert int(video['nb_read_frames'])==total,(video['nb_read_frames'],total)
 assert (video['width'],video['height'])==(1280,720)
 receipt={'ok':True,'movie':str(movie),'sha256':sha(movie),'frames':total,'fps':30,'duration_seconds':total/30,'native_frame_count':frames,'segments':segments,'scope':'Continuous actual native E1/choice/outcome; offline composited source epilogue movie/pictures. Picture changes are review cuts; native watercolor transitions/menu return are verified separately, not recreated here.','audio':'Separately timed selected cues in native segment; original day movie AAC for A; picture holds silent. Not recorded live audio or listening approval.','native_capture_receipt':str(run/'ending_preview.json'),'native_runtime_unchanged':True,'epilogue_consumer_receipt':str(root/'Saved/CineSets20261202/ending_epilogue03/epilogue_candidate.json'),'native_full_epilogue_runtime_evidence':str(root/'Saved/CineSets20261202'/('ending_revision_ui_a02' if report['ending']=='a' else 'ending_revision_ui_b02')/'native_flow.json'),'review_picture_hold_seconds':4,'native_watercolor_transition_included':False,'menu_return_included_in_review_movie':False,'probe':probe}
 (run/'complete_review_movie.json').write_text(json.dumps(receipt,indent=2));print(json.dumps({k:receipt[k] for k in ('ok','movie','sha256','frames','duration_seconds')},indent=2))
if __name__=='__main__':main(sys.argv[1])
