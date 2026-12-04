"""Read the pinned E1 staging basis; author branch cameras without changing the map."""
import hashlib,json,os
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def basis():
    folder=ROOT/'Saved/CineSets20261202'/os.environ.get('CATRUN_BRANCH_E1_AUTHOR','ending_e1_author03')
    p=folder/'ending_e1_staging.json';r=json.loads(p.read_text());receipt=json.loads((folder/'production_sequence.json').read_text())
    assert r['ok'] and receipt['ok'] and sha(ROOT/'Content'/(receipt['asset'][6:]+'.uasset'))==receipt['asset_sha256']
    pinned=json.loads((folder/'guard.json').read_text())['staging_evidence'];assert sha(p)==pinned['sha256']
    a=r['maou'];t=u.Transform(u.Vector(*a['t']),u.Quat(*a['q']).rotator(),u.Vector(*a['s']))
    return t,{'path':str(p),'sha256':sha(p)}
def row(frame,t):
    r=t.rotation.rotator();return [frame,*t.translation.to_tuple(),r.roll,r.pitch,r.yaw]
def shot(src,dst):return u.Transform(u.Vector(*src),u.MathLibrary.find_look_at_rotation(u.Vector(*src),u.Vector(*dst)),u.Vector(1,1,1))
def mapped_camera(src,dst,maou):
    old=u.Transform(u.Vector(-250,-3500,0),u.Rotator(roll=0,pitch=0,yaw=180),u.Vector(1,1,1))
    origin=old.inverse()*maou
    return shot(src,dst)*origin
