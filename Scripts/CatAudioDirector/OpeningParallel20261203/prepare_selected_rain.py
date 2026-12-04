"""Local selected rain only. 0-15s with fade, silence 15-28s; no providers or gameplay edits."""
import hashlib,json,subprocess,wave
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def prepare(revision):
 out=ROOT/('Saved/CatAudioDirector/OpeningParallel20261203_'+revision);out.mkdir(exist_ok=True)
 receipt=out/'rain_mux.json'
 if receipt.exists():
  r=json.loads(receipt.read_text(encoding='utf-8-sig'));assert r['ok'] and sha(Path(r['wav']))==r['wav_sha256'];return r
 selection=ROOT/'SourceArt/Audio/Cinematic20261202/selection_final.json'
 metadata=selection.parent/'manifest.json';picked=json.loads(selection.read_text(encoding='utf-8-sig'))['pick']['rain_loop'];source=selection.parent/picked
 rows=json.loads(metadata.read_text(encoding='utf-8-sig'))['items'];item=next(i for i in rows if i['id']=='rain_loop');candidate=next(c for c in item['candidates'] if c['file']==picked)
 original=sha(source);wav=out/'OpeningRain_28s.wav'
 filt='atrim=duration=15,asetpts=PTS-STARTPTS,volume=0.45,afade=t=in:d=1,afade=t=out:st=13.5:d=1.5,apad=whole_dur=28,atrim=duration=28'
 cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n','-stream_loop','-1','-i',str(source),'-af',filt,'-ar','48000','-ac','2','-c:a','pcm_s16le',str(wav)]
 subprocess.run(cmd,check=True,capture_output=True)
 with wave.open(str(wav),'rb') as w:
  assert (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes())==(48000,2,2,28*48000)
  w.setpos(15*48000);tail=w.readframes(13*48000);assert not any(tail)
 measured=subprocess.run(['ffmpeg','-hide_banner','-nostdin','-i',str(wav),'-af','astats=metadata=0:reset=0','-f','null','-'],capture_output=True,text=True,check=True)
 (out/'ffmpeg_astats.txt').write_text(measured.stderr)
 assert sha(source)==original
 r={'ok':True,'mode':'local_selected_source_only','source':str(source),'source_sha256':original,'selection_sha256':sha(selection),'provenance':candidate,'wav':str(wav),'wav_sha256':sha(wav),'duration_seconds':28,'audible_seconds':[0,15],'fade_out':[13.5,15],'tail_15_to_28s_exact_silence':True,'gain':0.45,'no_providers':True,'source_preserved':True,'listening_review':'not performed','filter':filt}
 receipt.write_text(json.dumps(r,indent=2));return r
