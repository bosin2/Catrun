"""Authorized pitch-only HallWide candidate; original position/lens/yaw and all other state preserved."""
import copy,hashlib,json,os,shutil,sys,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN'])
sys.path.insert(0,str(ROOT/'Scripts/CineSets/FieldRefine20261203'))
import author as h
MAP='/Game/Maps/Stage3';FILE=ROOT/'Content/Maps/Stage3.umap'
R={'ok':False,'map_saved':False,'approval_event':'88c7126a42744f2bb46c53f7c50db5ff'}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
try:
    lock=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt';owner=lock.read_text()
    assert owner.startswith('cine-sets cmd '+RUN.name+' pid=')
    prior=json.loads((ROOT/'Saved/CineSets20261202/stage3_floor_save03/outside_ground_save.json').read_text())
    assert prior['ok'] and prior['map_saved'] and digest(FILE)==prior['map_sha256_after']
    sha=digest(FILE);backup=RUN/'backup/Stage3.umap';backup.parent.mkdir(exist_ok=False)
    shutil.copy2(FILE,backup);assert digest(backup)==sha==digest(FILE)
    R['backup']={'path':str(backup),'sha256':sha}
    protected={str(p):digest(p) for p in (ROOT/'Content').rglob('*.umap') if p!=FILE}
    protected.update({str(p):digest(p) for p in (ROOT/'Content/Cinematics/BlackCatEnding/Run_20261203_Author04UE01').rglob('*.uasset')})
    def preserved():return all(Path(p).is_file() and digest(Path(p))==v for p,v in protected.items())
    R['protected_before']=protected;h.check_dirty('before_load')
    assert h.LE.load_level(MAP);h.check_dirty('after_load')
    actors=list(h.ACT.get_all_level_actors());before=h.snapshot(actors)
    a,=[a for a in actors if a.get_actor_label()=='CAM_E1_04_HallWide']
    root=a.root_component;r=a.get_actor_rotation()
    assert abs(r.pitch-(-4.112364292144775))<1e-4 and abs(a.get_cine_camera_component().current_focal_length-24)<1e-5
    expected=copy.deepcopy(before)
    expected[a.get_path_name()]['rot']=(r.roll,-10.,r.yaw)
    expected[root.get_path_name()]['rot']=(r.roll,-10.,r.yaw)
    a.modify();a.set_actor_rotation(u.Rotator(roll=r.roll,pitch=-10.,yaw=r.yaw),False)
    after=h.snapshot(h.ACT.get_all_level_actors())
    # Rotator round-trip introduces harmless tiny angle roundoff; compare only the two intended rotation fields numerically.
    for key in (a.get_path_name(),root.get_path_name()):
        assert max(abs(x-y) for x,y in zip(after[key]['rot'],expected[key]['rot']))<1e-5
        expected[key]['rot']=after[key]['rot']
    R['unexpected_deltas']={k:{'expected':expected.get(k),'actual':after.get(k)} for k in set(expected)|set(after) if expected.get(k)!=after.get(k)}
    (RUN/'before.json').write_text(json.dumps(before,indent=1));(RUN/'after.json').write_text(json.dumps(after,indent=1))
    assert after==expected,'Unexpected scene delta'
    h.check_dirty('before_save',{MAP});assert digest(FILE)==sha and preserved() and lock.read_text()==owner
    assert h.LE.save_current_level()
    R.update(ok=True,map_saved=True,map_sha256_after=digest(FILE),protected_unchanged=preserved(),camera=a.get_path_name(),pitch_before=r.pitch,pitch_after=a.get_actor_rotation().pitch)
    assert R['protected_unchanged'];print('CINESET_HALL_PITCH_SAVED')
except Exception:R['error']=traceback.format_exc();print('CINESET_HALL_PITCH_FAIL',R['error']);raise
finally:(RUN/'hall_pitch_report.json').write_text(json.dumps(R,indent=1),encoding='utf8')
