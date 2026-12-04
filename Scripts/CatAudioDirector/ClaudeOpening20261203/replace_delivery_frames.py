"""Replace only explicit Claude-authored frame ranges in an adopted delivery.

Default validates/plans. --execute creates immutable-by-contract hardlinks and
a fresh delivery manifest, not a movie. No audio, timing or artwork changes.
"""
import argparse,copy,hashlib,json,os,re
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'Saved/CatAudioDirector/ClaudeOpening20261203'
def need(value,why):
    if not value:raise ValueError(why)
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def template():
    return {'schema':'claude-opening-replacements/1','creative_owner':'claude_blender',
        'final_frames':False,'delivery_reference':'','fps':30,
        'base_manifest':str(BASE/'final_delivery02.json'),
        'base_manifest_sha256':sha(BASE/'final_delivery02.json'),
        'replacements':[{'start_frame':a,'end_frame_exclusive':b,'directory':'',
            'pattern':'f%04d.png','source_first_index':a,'frames':[],
            'source_receipt':'','source_receipt_sha256':''} for a,b in ((660,878),)],
        'timing_changed':False,'audio_changed':False,
        'notes':'Open09 was rejected by Claude event0318310a. Await acceptedopen10; exact interval [660,878) is218frames, source660..877. Each frames row: source_index, absolute path, sha256. No timing/cue changes; remaining945 adopted02 frames preserved.'}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest',type=Path);p.add_argument('--run');p.add_argument('--execute',action='store_true');p.add_argument('--template',type=Path)
    a=p.parse_args()
    if a.template:
        need(not a.execute and not a.manifest and not a.template.exists(),'Fresh template path required')
        a.template.parent.mkdir(parents=True,exist_ok=True);a.template.write_text(json.dumps(template(),indent=2),encoding='utf8');return
    need(a.manifest and a.manifest.is_absolute() and a.manifest.is_file(),'Absolute replacement manifest required')
    need(a.run and re.fullmatch('[A-Za-z0-9_]+',a.run),'Fresh safe run required')
    out=BASE/a.run;need(not out.exists(),'Fresh output only')
    spec=read(a.manifest)
    need(spec['schema']=='claude-opening-replacements/1' and spec['creative_owner']=='claude_blender','Claude replacement contract required')
    need(spec.get('final_frames') is True and spec.get('delivery_reference'),'Await final authored frame handoff')
    need(spec['fps']==30 and spec.get('timing_changed') is False and spec.get('audio_changed') is False,'This helper preserves all timing/audio; revised timing needs explicit separate assembly')
    prior=Path(spec['base_manifest']);need(prior.is_absolute() and sha(prior)==spec['base_manifest_sha256'],'Base manifest changed')
    base=read(prior);need(base['fps']==30 and base['lead']['first_index']==0,'Expected original30fps/index0 delivery')
    total=base['lead']['count'];need(total==1163,'Current bounded revision expects1163leadframes')
    sources={};hashes={str(prior):sha(prior),str(a.manifest):sha(a.manifest)}
    for i,row in enumerate(base['lead']['frames']):
        need(row['index']==i,'Base frame order changed')
        path=Path(row['path']);need(path.is_absolute() and sha(path)==row['sha256'],'Base frame hash mismatch: '+str(i))
        sources[i]=(path,row['sha256']);hashes[str(path)]=row['sha256']
    need(len(sources)==total,'Base frame count mismatch')
    ranges=[];replaced=set();receipts=[]
    for change in spec['replacements']:
        first,end=change['start_frame'],change['end_frame_exclusive'];need(type(first) is int and type(end) is int and 0<=first<end<=total,'Bad end-exclusive replacement range')
        last=end-1
        need(660<=first<end<=878,'Replacement subranges must stay inside end-exclusive[660,878)')
        ranges.append((first,last));rows=change['frames'];need(len(rows)==last-first+1,'Missing replacement frames')
        directory=Path(change['directory']);need(directory.is_absolute() and directory.is_dir(),'Absolute source directory required')
        need(re.fullmatch(r'[A-Za-z0-9_-]*%0[1-9]d\.png',change['pattern']),'Safe indexed PNG pattern required')
        receipt=Path(change['source_receipt']);need(receipt.is_absolute() and sha(receipt)==change['source_receipt_sha256'],'Authored receipt changed')
        need(read(receipt).get('ok') is True,'Source rendering receipt not successful')
        hashes[str(receipt)]=change['source_receipt_sha256'];receipts.append(str(receipt))
        for offset,row in enumerate(rows):
            index=first+offset;source_index=change['source_first_index']+offset
            need(index not in replaced,'Overlapping replacement ranges');replaced.add(index)
            path=directory/(change['pattern']%source_index)
            need(row['source_index']==source_index and Path(row['path']).resolve()==path.resolve(),'Replacement frame mapping mismatch')
            need(sha(path)==row['sha256'],'Replacement hash mismatch: '+str(path))
            with Image.open(path) as im:need(im.format=='PNG' and im.size==(1920,1080),'1920x1080PNG required');im.verify()
            sources[index]=(path,row['sha256']);hashes[str(path)]=row['sha256']
    need(replaced==set(range(660,878)),'Replacement sources must cover exactly660..877 inclusive without gaps')
    need(ranges==sorted(ranges),'Replacement sources must be ordered by timeline frame')
    result={'ok':True,'mode':'plan','base_manifest':str(prior),'replacement_manifest':str(a.manifest),
        'lead_frames':total,'fps':30,'total_movie_frames':1583,'ranges_inclusive':ranges,'ranges_end_exclusive':[(a,b+1) for a,b in ranges],
        'replacement_count':len(replaced),'preserved_frame_count':total-len(replaced),
        'audio_anchors_illustrations_preserved':True,'input_hashes':hashes,
        'output_manifest':str(out/'delivery.json'),'frames_directory':str(out/'frames')}
    if a.execute:
        out.mkdir(parents=True);frames=out/'frames';frames.mkdir()
        manifest=copy.deepcopy(base);newrows=[]
        for index,(src,digest) in sorted(sources.items()):
            dst=frames/f'f{index:04d}.png';os.link(src,dst)
            newrows.append({'index':index,'path':str(dst),'sha256':digest})
        manifest['lead'].update(directory=str(frames),pattern='f%04d.png',frames=newrows)
        manifest['delivery_reference']=spec['delivery_reference']
        manifest['source_film_receipt']=list(dict.fromkeys([*base.get('source_film_receipt',[]),*receipts]))
        manifest['replacement_history']=[*base.get('replacement_history',[]),base.get('replacement',{})]
        manifest['replacement']={'ranges_inclusive':ranges,'base_manifest':str(prior),'source_manifest':str(a.manifest),'rest_and_audio_unchanged':True,'links_read_only_by_contract':True}
        for key in ('audio','anchors','illustrations','peer_timing','technical_decisions'):
            need(manifest.get(key)==base.get(key),'Unrequested metadata change: '+key)
        need(all(sha(p)==digest for p,digest in hashes.items()),'Input changed during assembly prep')
        (out/'delivery.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
        result.update(mode='prepared',output_manifest_sha256=sha(out/'delivery.json'),sources_preserved=True)
        (out/'replacement.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in result.items() if k!='input_hashes'},ensure_ascii=False))
if __name__=='__main__':main()
