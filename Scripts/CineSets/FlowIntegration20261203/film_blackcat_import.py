"""Four bounded D3D12 views of actual imported clips at saved Stage3 bases; no package writes."""
import hashlib,json,math,os,struct,sys,time,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN'])
sys.path.insert(0,str(ROOT/'Scripts/CineSets/BlackCatEndingImport20261202'))
from pose_checks import mat,inv,record
BASE='/Game/Cinematics/BlackCatEnding/Run_20261203_Author04UE01/Animations/'
VERIFY=ROOT/'Saved/CineSets20261202/blackcat_ending_verify01/blackcat_verify_report.json'
v=json.loads(VERIFY.read_text());assert v['status']=='passed_requires_runtime_visual_review'
paths=list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Config').glob('*.ini'))+[Path(p) for p in v['saved_files']]
before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
rest_inv=inv(mat(v['reference']['bones']['head']['component']))
head_local_forward=[rest_inv[i][1] for i in range(3)] # source anatomical -Y -> UE reference +Y
queue=[('CAM_E1_03_CatFaceCU','EarPerkLookBack',0),('CAM_E1_03_CatFaceCU','EarPerkLookBack',22),
       ('CAM_E1_08_CatReverseCU','HeldGazeTail',0),('CAM_E1_04_HallWide','HeldGazeTail',0)]
S={'start':time.monotonic(),'phase':'boot','last':None,'rows':[]};R={'packages_saved':0,'production_scene_binding':False}

def finish(error=None):
    if S.get('done'):return
    S['done']=True
    R.update(error=error,rows=S['rows'],protected_unchanged=all(Path(p).is_file() and hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in before.items()))
    R['ok']=error is None and R['protected_unchanged'] and len(S['rows'])==len(queue)
    (RUN/'blackcat_runtime_views.json').write_text(json.dumps(R,indent=2))
    print('CINESET_BLACKCAT_RUNTIME',R['ok']);u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()

def tick(dt):
    try:
        assert time.monotonic()-S['start']<180,'timeout'
        w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
        if not w:return
        pc=u.GameplayStatics.get_player_controller(w,0)
        if not pc:return
        g=u.GameplayStatics.get_time_seconds(w)
        if g==S['last']:return
        S['last']=g
        if S['phase']=='boot':
            if g<4:return
            assert w.get_name()=='Stage3'
            assert (ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt').read_text().startswith('cine-sets film '+RUN.name+' pid=')
            actors={a.get_actor_label():a for a in u.GameplayStatics.get_all_actors_of_class(w,u.Actor)}
            cat=actors['CINE_MQ_Cat_Spot'];c=cat.skeletal_mesh_component
            assert c.get_skinned_asset().get_path_name().startswith('/Game/Characters/BlackCat/Final/Meshes/SK_BlackCat_Final.')
            assert abs(actors['CAM_E1_04_HallWide'].get_actor_rotation().pitch+10)<1e-4
            R['actor_transform']=cat.get_actor_transform().export_text()
            cat.set_actor_hidden_in_game(False);c.set_visibility(True,False)
            c.set_editor_property('visibility_based_anim_tick_option',u.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
            u.SystemLibrary.execute_console_command(w,'r.SetRes 1920x1080w',pc)
            S.update(actors=actors,cat=cat,c=c,index=0,phase='set')
        if S['phase']=='set':
            cam,clip,frame=queue[S['index']];a=S['actors'][cam]
            asset=u.load_asset(BASE+'AN_BlackCat_Ending_'+clip);assert isinstance(asset,u.AnimSequence)
            S['c'].play_animation(asset,False);S['c'].set_play_rate(0.);S['c'].set_position(frame/30.,False)
            pc.set_view_target_with_blend(a,0.)
            S.update(phase='settle',since=g,camera=a)
            S['rows'].append({'camera':cam,'clip':asset.get_path_name(),'frame_zero_based':frame,'seconds':frame/30.})
            return
        if S['phase']=='settle' and g-S['since']>=1:
            assert pc.get_view_target()==S['camera']
            t=S['c'].get_socket_transform('head',u.RelativeTransformSpace.RTS_WORLD);m=mat(record(t))
            f=[sum(m[i][j]*head_local_forward[j] for j in range(3)) for i in range(3)]
            norm=math.sqrt(sum(x*x for x in f));f=[x/norm for x in f]
            row=S['rows'][-1];row.update(head_world=record(t),anatomical_forward_world=f,head_world_yaw_deg=math.degrees(math.atan2(f[1],f[0])))
            if 'HeldGaze' in row['clip']:assert abs(row['head_world_yaw_deg']-(-168.0000222023))<.1,'Runtime anatomical heading differs from source projection'
            p=RUN/('view_%02d.png'%S['index']);assert not p.exists();row['path']=str(p)
            u.SystemLibrary.execute_console_command(w,'HighResShot 1 filename="'+str(p).replace('\\','/')+'"',pc)
            S.update(phase='capture',since=g)
        elif S['phase']=='capture' and g-S['since']>=.4:
            p=Path(S['rows'][-1]['path']);raw=p.read_bytes() if p.is_file() else b''
            if not(raw.startswith(b'\x89PNG\r\n\x1a\n') and raw.endswith(b'IEND\xaeB`\x82')):return
            size=struct.unpack('>II',raw[16:24]);S['rows'][-1].update(size=size,sha256=hashlib.sha256(raw).hexdigest())
            assert size==(1920,1080),'Delivery-resolution framing requires actual1920x1080'
            S['index']+=1
            if S['index']==len(queue):finish();return
            S['phase']='set'
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
