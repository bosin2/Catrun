import unreal as u, json, time, os, traceback
from pathlib import Path
OUT=Path(os.environ['CATRUN_LF_OUT']);OUT.mkdir(parents=True,exist_ok=True)
ED=u.get_editor_subsystem(u.UnrealEditorSubsystem);LE=u.get_editor_subsystem(u.LevelEditorSubsystem);GS=u.GameplayStatics
S={'phase':'startup','t0':time.monotonic(),'log':[]}
def adv(p):S['phase']=p;S['at']=time.monotonic()
def cmd(w,c):u.SystemLibrary.execute_console_command(w,c,GS.get_player_controller(w,0))
STEPS=os.environ.get('CATRUN_LF_STEPS','cur_a,cur_b,cur_c,orig_a,orig_b,cur_d').split(',')
WAIT={'cur_a':1.5,'cur_b':4,'cur_c':8,'orig_a':1.5,'orig_b':6,'cur_d':4,'parent':4,'parent_long':45,'const':4,'cur_long':45,'test':6,'test2':6,'hide':4,'t3':8,'w2':8,'t4':8}
def tick(dt):
    try:
        if S['phase']=='done':
            if not ED.get_game_world() and time.monotonic()-S['at']>1:
                u.unregister_slate_post_tick_callback(S['handle']);(OUT/'report.json').write_text(json.dumps({k:v for k,v in S.items() if k!='handle'},indent=1))
                u.SystemLibrary.execute_console_command(ED.get_editor_world(),'QUIT_EDITOR')
            return
        assert time.monotonic()-S['t0']<400
        w=ED.get_game_world()
        if not w:return
        cat=GS.get_player_character(w,0)
        if not cat:return
        el=time.monotonic()-S.get('at',S['t0'])
        if S['phase']=='startup':
            if GS.get_time_seconds(w)<6:return
            cat.set_actor_location(u.Vector(1618.18,3680.12,26.15),False,True)
            WN=os.environ.get('CATRUN_LF_WALLS','StaticMeshActor_493').split(',');S['walls']=[a for a in GS.get_all_actors_of_class(w,u.StaticMeshActor) if a.get_name() in WN];S['wall']=S['walls'][0]
            S['cur']=S['wall'].static_mesh_component.get_material(0);S['i']=0;adv('apply');return
        if S['phase']=='apply':
            if S['i']>=len(STEPS):
                (OUT/'report.json').write_text(json.dumps({k:v for k,v in S.items() if k not in('handle','wall','cur','walls')},indent=1,default=str));u.SystemLibrary.execute_console_command(ED.get_editor_world(),'QUIT_EDITOR');adv('x');return
            st=STEPS[S['i']]
            for wa in S['walls']:
              c=wa.static_mesh_component
              if st.startswith('cur'):c.set_material(0,S['cur'])
              if st.startswith('parent'):c.set_material(0,u.load_asset('/Game/Systems/Camera/Occlusion/DitherMasked/M_Stage2_Walls_Occlusion_DitherMasked'))
              if st.startswith('orig'):c.set_material(0,u.load_asset('/Game/Environment/Stage2/Architecture/Layout/Materials/MI_Stage2_LayoutWalls'))
              if st.startswith('test'):c.set_material(0,u.load_asset('/Game/Systems/Camera/Occlusion/DitherMasked/M_Stage2_Walls_Occlusion_DitherMasked_T'+('2' if st=='test2' else '')))
              if st in('t3','w2','t4'):c.set_material(0,u.load_asset('/Game/Systems/Camera/Occlusion/DitherMasked/'+{'t4':'M_Stage2_Walls_Occlusion_DitherMasked_T4','t3':'M_Stage2_Walls_Occlusion_DitherMasked_T3','w2':'M_WallSilhouette_DitherMasked_W2'}[st]))
              if st.startswith('k'):cmd(w,'catrun.LevelFix.WallFadeStrength '+st[1:])
              if st=='hide':c.set_visibility(False)
              if st=='const':c.set_material(0,u.load_asset('/Game/Systems/Camera/Occlusion/DitherMasked/M_WallSilhouette_DitherMasked'))
            S['log'].append([st,c.get_material(0).get_name()]);adv('shoot');return
        if S['phase']=='shoot':
            if el<WAIT.get(STEPS[S['i']],3):return
            S['log'].append([STEPS[S['i']],cat.get_editor_property('WallOcclusionBlend'),cat.get_editor_property('WallOcclusionEnabled'),list(cat.get_actor_location().to_tuple())])
            cmd(w,'HighResShot 1920x1080 filename="'+(OUT/('v_%d_%s.png'%(S['i'],STEPS[S['i']]))).as_posix()+'"');S['i']+=1;adv('apply');return
    except Exception:S['err']=traceback.format_exc();adv('done');LE.editor_request_end_play()
LE.load_level('/Game/Maps/Stage2')
S['handle']=u.register_slate_post_tick_callback(tick);LE.editor_request_begin_play()
