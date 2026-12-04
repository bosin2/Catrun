"""Adopt final open13 pickup and explicit user-requested new illustration segments."""
import copy,hashlib,json,os
from pathlib import Path
ROOT=Path('D:/Catrun');BASE=ROOT/'Saved/CatAudioDirector/ClaudeOpening20261203'
OUT=BASE/'adopted_frames05';ART=ROOT/'SourceArt/Cutscene/Production/20261204_Opening_v3'
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def main():
    assert not OUT.exists(),'Fresh adoption only'
    prior=BASE/'adopted_frames04/delivery.json';base=read(prior)
    film=ROOT/'Saved/CineSets20261202/claude_open13_still/film.json';f=read(film)
    art=ROOT/'Saved/CineSets20261202/opening_art_v3_01/illustrations.json';illustrations=read(art)
    assert f['ok'] and [r['frame'] for r in f['rows']]==list(range(878,1163))
    assert illustrations['ok'] and illustrations['frames']==420 and len(illustrations['illustrations'])==8
    assert base['lead']['count']==1163 and base['fps']==30
    inputs={str(prior):sha(prior),str(film):sha(film),str(art):sha(art)}
    rows=[]
    for i,old in enumerate(base['lead']['frames']):
        assert old['index']==i and sha(old['path'])==old['sha256']
        inputs[old['path']]=old['sha256']
        row=old if i<878 else f['rows'][i-878]
        p=Path(row['path']);digest=sha(p)
        if 'sha256' in row:assert digest==row['sha256']
        inputs[str(p)]=digest;rows.append((i,p,digest))
    for row in illustrations['illustrations']:
        assert sha(row['path'])==row['sha256'] and sha(row['source'])==row['source_sha256']
        inputs[row['source']]=row['source_sha256'];inputs[row['path']]=row['sha256']
    OUT.mkdir();frames=OUT/'frames';frames.mkdir()
    spec=copy.deepcopy(base);new=[]
    for i,p,h in rows:
        dst=frames/f'f{i:04d}.png';os.link(p,dst);new.append({'index':i,'path':str(dst),'sha256':h})
    spec['lead'].update(directory=str(frames),frames=new)
    spec['delivery_reference']='CCCC eea72fa2b88b4daf993de02aad4c49fa: open13 adopted; user2b12dbae opening redraw'
    spec['illustrations']=illustrations['illustrations'];spec['illustration_owner']='codex_review under user2b12dbae'
    spec['anchors'].update(cloth_hug_start=944,cloth_hug_end=984)
    spec['technical_decisions']=[s for s in spec.get('technical_decisions',[]) if not s.startswith('Illustrations and watercolor')]
    spec['technical_decisions'] += ['New eight black-ink/papyrus opening illustrations; OP00 from final open13/f1162, OP06 from actual MainMenu camera. Original motion clip durations and actual watercolor masks unchanged.',
        'Selected cloak one-shot moved878..918 to944..984 to match new lift start. Same source/gain/trim; no new sound or loop. Meow remains1100 after completed embrace1028.']
    spec['pickup_references']=['https://www.cats.org.uk/cats-blog/how-to-pick-up-a-cat','https://www.petmd.com/cat/general-health/how-to-pick-up-cat','https://www.catster.com/cat-health-care/how-to-pick-up-a-cat-the-right-way/']
    spec['source_film_receipt']=[*base.get('source_film_receipt',[]),str(film)]
    assert all(sha(p)==h for p,h in inputs.items())
    (OUT/'delivery.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'adoption.json').write_text(json.dumps({'ok':True,'input_hashes':inputs,'sources_preserved':True,'replaced_frames':[878,1163],'audio_anchor_change':[878,944],'illustrations':str(art)},indent=2),encoding='utf-8')
    manifest={'ok':True,'generated_by':'image_gen.imagegen built-in','user_event':'2b12dbae3a294a8e94af7e73b2ec0067',
       'dimensions':[1672,941],'style':'Black ink on aged papyrus, no cat mouths',
       'bell_continuity':'Absent OP00..03; first fitted OP04a; present thereafter',
       'images':[{'id':r['id'],'path':r['source'],'sha256':r['source_sha256']} for r in illustrations['illustrations']],
       'OP00_camera_reference':str(ROOT/'Saved/CineSets20261202/claude_open13_still/f1162.png'),
       'OP06_camera_reference':str(ROOT/'Saved/CineSets20261202/claude_opening_runtime02/placed_menu_replay_control.png'),
       'visual_review':'All eight generated outputs viewed by Codex; camera composition matched broadly, not pixel-identity.',
       'runtime_verified':False}
    (ART/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(str(OUT/'delivery.json'))
if __name__=='__main__':main()
