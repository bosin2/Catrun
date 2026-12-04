"""Technical assembly of Claude's explicit final delivery; default is plan only.

No shot design, source generation, Unreal operation, or existing output overwrite.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import re
import subprocess
import wave
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT/'Saved/CatAudioDirector/ClaudeOpening20261203'
PARTS = ROOT/'Saved/CineSets20261202/opening_assembly_parallel02'
MASKS = ROOT/'Saved/CineSets20261202/opening_mask02'
AUDIO = ROOT/'SourceArt/Audio/Cinematic20261202'
SHOTS = [('OP_00_HallPaint',30), ('OP_01_Window',72), ('OP_02_Caught',66),
         ('OP_03_Command',72), ('OP_04a_Bell',36), ('OP_04b_HeadsTurn',42),
         ('OP_05_WindowNight',72), ('OP_06_Sleep',30)]
REQUIRED = {'rain_loop','thunder_distant','cat_meow_small','lightning',
            'footsteps_grass','cat_hiss','cloak_swish','armor_clank','wildcat_meow_distant'}

def need(value, why):
    if not value:
        raise ValueError(why)

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def command(args):
    process = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    need(process.returncode == 0, process.stderr[-5000:])
    return process.stdout

def probe(path):
    return json.loads(command(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))

def template():
    return {'schema':'claude-opening-delivery/1','creative_owner':'claude_blender',
            'final_frames':False,'delivery_reference':'','fps':30,
            'lead':{'directory':'','pattern':'f%04d.png','first_index':0,'count':0,
                    'frames':[]},
            'illustrations':'reuse_current_exact',
            'anchors':{},
            'audio':{'mix_gain_db':None,'cues':[],
                     'omitted':{},'deferred':{'bell_small':'Existing selection is deferred; do not invent a bell.'}},
            'notes':'Lead frame records: index, absolute path, sha256. Cues: id, source_id, start_anchor, end_anchor, trim_seconds, gain_db, fade_in_seconds, fade_out_seconds, loop. All anchors are absolute frames in the assembled timeline. No source cue times are inferred.'}

def prepare(spec, out):
    need(spec['schema']=='claude-opening-delivery/1' and spec['creative_owner']=='claude_blender', 'Claude delivery contract required')
    need(spec.get('final_frames') is True and spec.get('delivery_reference'), 'Final Claude frames and delivery reference are required, including for a valid plan')
    need(type(spec['fps']) is int and spec['fps']==30, 'Current pipeline is exactly 30fps; no implicit retiming')
    hashes = {}
    def pin(path, expected=None):
        path = Path(path)
        need(path.is_absolute() and path.is_file(), 'Missing absolute input: '+str(path))
        digest = sha(path)
        if expected is not None:
            need(re.fullmatch('[0-9a-fA-F]{64}',expected or '') and digest==expected.lower(), 'Input SHA mismatch: '+str(path))
        hashes[str(path)] = digest
        return path
    lead = spec['lead']
    directory = Path(lead['directory'])
    need(directory.is_absolute() and directory.is_dir(), 'Lead directory missing')
    need(re.fullmatch(r'[A-Za-z0-9_-]*%0[1-9]d\.png', lead['pattern']), 'Use a safe indexed PNG pattern')
    need(type(lead['first_index']) is int and lead['first_index']>=0 and type(lead['count']) is int and lead['count']>0, 'Explicit positive lead count required')
    rows = lead['frames']
    need(len(rows)==lead['count'], 'Every lead frame must have index/path/SHA')
    for offset, row in enumerate(rows):
        index = lead['first_index']+offset
        expected = directory/(lead['pattern'] % index)
        need(row['index']==index and Path(row['path']).resolve()==expected.resolve(), 'Missing, unordered or noncontiguous frame')
        path = pin(expected, row['sha256'])
        with Image.open(path) as image:
            need(image.size==(1920,1080) and image.format=='PNG', 'Expected 1920x1080 PNG: '+str(path))
            image.verify()
    # Never import the old assembler: it creates its output directory on import.
    # Reuse its already-encoded motion segments and exact incoming wipe convention.
    illustrations = spec.get('illustrations','reuse_current_exact')
    if illustrations=='reuse_current_exact':
        illustrations = [{'id':name,'path':str(PARTS/(name+'.mp4')),'frames':n,
                          'incoming_wipe_frames':0 if name=='OP_04b_HeadsTurn' else 30 if i==0 else 9}
                         for i,(name,n) in enumerate(SHOTS)]
    else:
        need(isinstance(illustrations,list) and len(illustrations)==len(SHOTS), 'Explicit replacement segments required')
        need([r['id'] for r in illustrations]==[s[0] for s in SHOTS], 'Illustration order cannot be inferred')
        need(all('sha256' in r for r in illustrations), 'Replacement movie SHA required')
    for row in illustrations:
        path = pin(row['path'],row.get('sha256'))
        streams = probe(path)['streams']
        need(len(streams)==1 and streams[0]['codec_type']=='video','Illustration must be video only')
        video = streams[0]
        need(video['width']==1920 and video['height']==1080 and video['avg_frame_rate']=='30/1','Illustration format mismatch')
        need(type(row['frames']) is int and row['frames']>0 and int(video['nb_frames'])==row['frames'],'No implicit illustration trimming/stretching')
        need(row['incoming_wipe_frames'] in (0,9,30) and row['incoming_wipe_frames']<=row['frames'],'Only existing 9/30-frame masks supported')
    mask_report = pin(MASKS/'mask_export.json')
    need(read(mask_report)['ok'], 'Shared watercolor export missing')
    material = ROOT/'Content/UI/Transitions/CodexClaude_20261202/Run_20261202_220745_cd552ed1/M_UI_WatercolorWipe.uasset'
    pin(material)
    for n in set(r['incoming_wipe_frames'] for r in illustrations)-{0}:
        for i in range(n):
            pin(MASKS/f'cover{n}_{i:02d}.png')
    # Preserve previous draft, never map an output onto it.
    pin(ROOT/'Content/Movies/CatrunOpening20261203/Opening_parallel02.mp4')
    selection = read(pin(AUDIO/'selection_final.json'))
    manifest = read(pin(AUDIO/'manifest.json'))
    candidates = {c['file']:c for item in manifest['items'] for c in item['candidates']}
    total = lead['count']+sum(r['frames'] for r in illustrations)
    anchors = spec['anchors']
    need(isinstance(anchors,dict) and all(type(v) is int and 0<=v<=total for v in anchors.values()),'Anchors must be absolute integer frames within final movie')
    audio = spec['audio']
    gain = audio['mix_gain_db']
    need(isinstance(gain,(int,float)) and math.isfinite(gain) and gain<=0,'Explicit finite nonpositive mix gain required')
    need(isinstance(audio['cues'],list) and audio['cues'],'Explicit selected sound cues required')
    used = set()
    ids = set()
    cues=[]
    for row in audio['cues']:
        need(re.fullmatch('[A-Za-z0-9_]+',row['id']) and row['id'] not in ids,'Unique safe cue IDs required')
        ids.add(row['id'])
        key=row['source_id']
        need(key in selection['pick'], 'Missing selected audio ID (no invented touch/hug/bell): '+key)
        need(row['start_anchor'] in anchors and row['end_anchor'] in anchors,'Missing explicit cue anchor: '+row['id'])
        start,end = anchors[row['start_anchor']],anchors[row['end_anchor']]
        need(end>start,'Cue must have positive duration')
        relative=selection['pick'][key]
        path=pin(AUDIO/relative,candidates[relative]['sha256'])
        with wave.open(str(path),'rb') as wav:
            need(wav.getframerate()==48000 and wav.getsampwidth()==2,'Expected selected PCM16/48k source')
            duration=wav.getnframes()/48000
        for field in ('trim_seconds','gain_db','fade_in_seconds','fade_out_seconds'):
            need(isinstance(row[field],(int,float)) and math.isfinite(row[field]),'Explicit finite cue '+field+' required')
        length=(end-start)/30
        need(0<=row['trim_seconds']<duration and 0<=row['fade_in_seconds']<=length and 0<=row['fade_out_seconds']<=length,'Cue trim/fade outside source or cue')
        need(type(row['loop']) is bool,'Explicit loop flag required')
        need(not row['loop'] or candidates[relative].get('loop') is True,'Only a selected loop source can repeat')
        need(row['loop'] or row['trim_seconds']+length<=duration+1/48000,'One-shot cue exceeds available source; no implicit padding/repeat')
        cues.append({**row,'path':str(path),'start_frame':start,'end_frame':end,'duration_seconds':length})
        used.add(key)
    omitted=audio['omitted']
    need(all(isinstance(v,str) and v.strip() for v in omitted.values()),'Every omission needs Claude explanation')
    need(not used.intersection(omitted),'A source cannot be both used and omitted')
    need(REQUIRED<=used|set(omitted),'Missing agreed opening audio dispositions: '+str(sorted(REQUIRED-used-set(omitted))))
    need(audio.get('deferred',{}).get('bell_small'),'Keep unselected bell explicitly deferred')
    lead_movie=out/'claude_lead.mp4'
    base=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n']
    commands=[base+['-framerate','30','-start_number',str(lead['first_index']),'-i',str(directory/lead['pattern']),
                    '-frames:v',str(lead['count']),'-c:v','libx264','-threads','2','-preset','medium','-crf','18','-pix_fmt','yuv420p',str(lead_movie)]]
    audio_cmd=base.copy(); filters=[]
    for i,row in enumerate(cues):
        if row['loop']: audio_cmd+=['-stream_loop','-1']
        audio_cmd+=['-i',row['path']]
        length=row['duration_seconds']; delay=row['start_frame']*1600
        filters.append(f"[{i}:a]atrim=start={row['trim_seconds']}:duration={length},asetpts=PTS-STARTPTS,aformat=sample_rates=48000:channel_layouts=stereo,volume={row['gain_db']}dB,afade=t=in:d={row['fade_in_seconds']},afade=t=out:st={length-row['fade_out_seconds']}:d={row['fade_out_seconds']},adelay={delay}S:all=1[a{i}]")
    # A finite silent timing bed avoids FFmpeg9 apad/PTS runaway. It is not an
    # audible substitute asset; all audible inputs remain selected real WAVs.
    filters.append(f'anullsrc=r=48000:cl=stereo,atrim=end_sample={total*1600},asetpts=N/SR/TB[bed]')
    filters.append('[bed]'+''.join(f'[a{i}]' for i in range(len(cues)))+f'amix=inputs={len(cues)+1}:duration=first:normalize=0:dropout_transition=0,volume={gain}dB,atrim=end_sample={total*1600},asetpts=N/SR/TB[audio]')
    mixed=out/'selected_sfx.wav'
    audio_cmd+=['-filter_complex',';'.join(filters),'-map','[audio]','-ar','48000','-c:a','pcm_s16le',str(mixed)]
    commands.append(audio_cmd)
    paths=[lead_movie,*[Path(r['path']) for r in illustrations]]
    counts=[lead['count'],*[r['frames'] for r in illustrations]]
    wipes={i+1:r['incoming_wipe_frames'] for i,r in enumerate(illustrations) if r['incoming_wipe_frames']}
    cmd=base+['-filter_complex_threads','1']
    for path in paths: cmd+=['-threads','1','-i',str(path)]
    lines=[]; pieces=[]; index=len(paths)
    for n in sorted(set(wipes.values())):
        ids=[i for i,k in wipes.items() if k==n]
        cmd+=['-framerate','30','-i',str(MASKS/f'cover{n}_%02d.png')]
        lines.append(f'[{index}:v]extractplanes=r,settb=1/30,setpts=N,split={len(ids)}'+''.join(f'[m{i}]' for i in ids)); index+=1
    for i,n in enumerate(counts):
        chain=f'[{i}:v]trim=end_frame={n},setsar=1,format=yuv420p,settb=1/30,setpts=N'
        if i+1 in wipes:
            length=wipes[i+1]; lines.append(chain+f',split[s{i}][t{i}]')
            lines.append(f'[t{i}]trim=start_frame={n-1},setpts=N,loop=loop={length-1}:size=1:start=0,settb=1/30,setpts=N[f{i}]')
        else: lines.append(chain+f'[s{i}]')
        if i in wipes:
            length=wipes[i]; lines.append(f'[s{i}]split[h{i}][b{i}]')
            lines.append(f'[h{i}]trim=end_frame={length},setpts=N[hh{i}]')
            lines.append(f'[f{i-1}][m{i}]alphamerge[fg{i}]')
            lines.append(f'[hh{i}][fg{i}]overlay=shortest=1:format=yuv420[w{i}]'); pieces.append(f'[w{i}]')
            if n>length:
                lines.append(f'[b{i}]trim=start_frame={length},setpts=N[bb{i}]'); pieces.append(f'[bb{i}]')
            else: lines.append(f'[b{i}]nullsink')
        else: pieces.append(f'[s{i}]')
    lines.append(''.join(pieces)+f'concat=n={len(pieces)}:v=1:a=0,settb=1/30,setpts=N[v]')
    movie=out/'Opening_Claude.mp4'
    cmd+=['-i',str(mixed),'-filter_complex',';'.join(lines),'-map','[v]','-map',f'{index}:a:0',
          '-c:v','libx264','-threads','2','-preset','medium','-crf','18','-pix_fmt','yuv420p','-fps_mode','passthrough',
          '-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',str(movie)]
    commands.append(cmd)
    return {'ok':True,'mode':'plan','creative_owner':'claude_blender','frames':total,'fps':30,
            'lead_frames':lead['count'],'duration_seconds':total/30,'illustrations':illustrations,
            'anchors':anchors,'cues':cues,'omitted':omitted,'input_hashes':hashes,'commands':commands,
            'movie':str(movie),'listening_review':False,'unreal_updated':False,
            'limitations':['Existing OP00 and OP06 are not capture-matched paintovers. Reuse does not imply new artistic approval.',
                           'No camera, motion, lighting, shot duration or sound event was invented by this adapter.']}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--run')
    parser.add_argument('--template',type=Path)
    parser.add_argument('--execute',action='store_true')
    args=parser.parse_args()
    if args.template:
        need(not args.execute and not args.manifest and not args.template.exists(),'Template output must be fresh')
        args.template.parent.mkdir(parents=True,exist_ok=True)
        args.template.write_text(json.dumps(template(),ensure_ascii=False,indent=2),encoding='utf-8'); return
    need(args.manifest and args.manifest.is_absolute() and args.manifest.is_file(),'Absolute manifest required')
    need(args.run and re.fullmatch('[A-Za-z0-9_]+',args.run),'Fresh safe run name required')
    out=OUTPUT/args.run
    need(not out.exists(),'Run exists; outputs are immutable')
    spec=read(args.manifest)
    result=prepare(spec,out)  # Validate all inputs before creating output directory.
    result['input_hashes'][str(args.manifest)]=sha(args.manifest)
    out.mkdir(parents=True,exist_ok=False)
    (out/'plan.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    if args.execute:
        try:
            for index,cmd in enumerate(result['commands']):
                command(cmd)
                if index==1:
                    with wave.open(str(out/'selected_sfx.wav'),'rb') as wav:
                        need(wav.getnframes()==result['frames']*1600 and wav.getframerate()==48000 and
                             wav.getnchannels()==2 and wav.getsampwidth()==2,'Mixed WAV timing/format mismatch before video encode')
            output=probe(result['movie']); video=next(s for s in output['streams'] if s['codec_type']=='video')
            audio=next(s for s in output['streams'] if s['codec_type']=='audio')
            need(int(video['nb_frames'])==result['frames'] and video['avg_frame_rate']=='30/1','Final video frame count mismatch')
            need(abs(float(audio['duration'])-result['duration_seconds'])<=1/48000,'Final audio duration mismatch')
            need(all(sha(p)==h for p,h in result['input_hashes'].items()),'Input changed during assembly')
            result.update(mode='assembled',probe=output,movie_sha256=sha(result['movie']),sources_preserved=True)
        except Exception as error:
            result.update(ok=False,error=str(error)); raise
        finally:
            (out/'assembly.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'ok':True,'mode':result['mode'],'plan':str(out/'plan.json'),'frames':result['frames']}))

if __name__=='__main__': main()
