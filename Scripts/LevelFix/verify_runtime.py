"""Offscreen PIE: wall screenshots + frame-time samples + ProfileGPU dump for one map.
Env: CATRUN_LF_MAP (/Game/Maps/Stage2), CATRUN_LF_OUT (output dir). No packages are saved."""
import unreal as u, json, time, os, traceback, statistics
from pathlib import Path
OUT=Path(os.environ['CATRUN_LF_OUT']);OUT.mkdir(parents=True,exist_ok=True)
MAP=os.environ.get('CATRUN_LF_MAP','/Game/Maps/Stage2')
ED=u.get_editor_subsystem(u.UnrealEditorSubsystem);LE=u.get_editor_subsystem(u.LevelEditorSubsystem);GS=u.GameplayStatics
S={'phase':'startup','t0':time.monotonic(),'shots':[],'dt':[],'error':None,'spots':[]}
def persist():(OUT/'report.json').write_text(json.dumps({k:v for k,v in S.items() if k!='handle'},indent=1),encoding='utf8')
def adv(p):S['phase']=p;S['at']=time.monotonic();persist()
def cmd(w,c):u.SystemLibrary.execute_console_command(w,c,GS.get_player_controller(w,0))
def finish(err=None):
    S['error']=err;adv('shutdown')
    if ED.get_game_world():LE.editor_request_end_play()
def tick(dt):
    try:
        if S['phase']=='shutdown':
            if not ED.get_game_world() and time.monotonic()-S['at']>1:
                u.unregister_slate_post_tick_callback(S['handle']);persist()
                u.SystemLibrary.execute_console_command(ED.get_editor_world(),'QUIT_EDITOR')
            return
        assert time.monotonic()-S['t0']<420,'timeout'
        w=ED.get_game_world()
        if not w:return
        cat=GS.get_player_character(w,0)
        if not cat:return
        el=time.monotonic()-S.get('at',S['t0'])
        if S['phase']=='startup':
            if GS.get_time_seconds(w)<6:return
            start=cat.get_actor_location();S['start']=list(start.to_tuple())
            spots=[('start',start)]
            f=GS.get_player_camera_manager(w,0).get_camera_rotation().get_forward_vector();f.z=0;f=f.normal()
            for k in ():spots.append(('toward_cam_%d'%k,u.Vector(start.x-f.x*k,start.y-f.y*k,start.z)))
            keys=('Silhouette','LayoutWalls','WallOcclusion','MI_Opaque_','MI_Uniform_')
            walls=[]
            for a in GS.get_all_actors_of_class(w,u.StaticMeshActor):
                c=a.static_mesh_component
                names=' '.join(c.get_material(i).get_name() for i in range(c.get_num_materials()) if c.get_material(i))
                if not any(k in names for k in keys):continue
                o,e,_=u.SystemLibrary.get_component_bounds(c)
                if e.z<60:continue
                d=(o.x-start.x)**2+(o.y-start.y)**2
                walls.append((d,a.get_name(),o,e))
            walls.sort(key=lambda t:t[0])
            for d,n,o,e in walls[:4]:
                k=abs(f.x)*e.x+abs(f.y)*e.y+45
                spots.append(('behind_'+n,u.Vector(o.x+f.x*k,o.y+f.y*k,start.z)))
            if 'Stage2' in MAP:
                for c in GS.get_all_actors_of_class(w,u.CatrunCandle):
                    l=c.get_actor_location();spots.append((c.get_name(),u.Vector(l.x-120,l.y-120,start.z)))
            S['spots']=[(n,list(v.to_tuple())) for n,v in spots];S['i']=0;cmd(w,'t.MaxFPS 0');cmd(w,'r.VSync 0');adv('place');return
        if S['phase']=='place':
            if S['i']>=len(S['spots']):
                n,p=S['spots'][0];cat.set_actor_location(u.Vector(*p),False,True);adv('settle');return
            n,p=S['spots'][S['i']];cat.character_movement.stop_movement_immediately();cat.set_actor_location(u.Vector(*p),False,True);adv('shoot');return
        if S['phase']=='shoot':
            if el<1.5:return
            n=S['spots'][S['i']][0];name='%02d_%s'%(S['i'],n);S['shots'].append(name)
            diag={'cat':list(cat.get_actor_location().to_tuple())}
            try:
                mpc=u.load_object(None,'/Game/Characters/BlackCat/Materials/MPC_CatOcclusion.MPC_CatOcclusion')
                diag['mpc']=str(u.KismetMaterialLibrary.get_vector_parameter_value(w,mpc,'CatPosition'))
            except Exception as ex:diag['mpc_err']=str(ex)
            if n.startswith('behind_'):
                an=n[len('behind_'):]
                for a in GS.get_all_actors_of_class(w,u.StaticMeshActor):
                    if a.get_name()!=an:continue
                    c=a.static_mesh_component;mats=[]
                    for i in range(c.get_num_materials()):
                        m=c.get_material(i);par=m.get_editor_property('parent') if hasattr(m,'parent') or isinstance(m,u.MaterialInstance) else None
                        mats.append([m.get_name(),m.get_class().get_name(),par.get_name() if par else None])
                    diag['mats']=mats;diag['cpd']=[round(x,1) for x in c.get_editor_property('custom_primitive_data').get_editor_property('data')]
            S.setdefault('diag',{})[name]=diag
            cmd(w,'HighResShot 1920x1080 filename="'+(OUT/(name+'.png')).as_posix()+'"');S['i']+=1;adv('place');return
        if S['phase']=='settle':
            if el<3:return
            adv('sample');return
        if S['phase']=='sample':
            S['dt'].append(dt)
            if len(S['dt'])<400:return
            d=sorted(S['dt']);S['frame_ms']={'avg':1000*statistics.mean(d),'median':1000*d[len(d)//2],'p95':1000*d[int(len(d)*.95)]}
            cmd(w,'ProfileGPU');adv('profile');return
        if S['phase']=='profile':
            if el<3:return
            finish();return
    except Exception:finish(traceback.format_exc())
if not LE.load_level(MAP):
    S['error']='load_level failed: '+MAP;persist();u.SystemLibrary.execute_console_command(ED.get_editor_world(),'QUIT_EDITOR');raise SystemExit
u.SystemLibrary.execute_console_command(ED.get_editor_world(),'Editor.AsyncAssetCompilationFinishAll')
S['handle']=u.register_slate_post_tick_callback(tick);LE.editor_request_begin_play()
