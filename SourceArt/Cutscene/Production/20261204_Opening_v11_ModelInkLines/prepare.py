from pathlib import Path
import shutil
R=Path(__file__).parent
OLD=R.parent/'20261204_Opening_v10_SimpleGrounded'
for folder in ['Backgrounds','CatRenders']:
 shutil.copytree(OLD/folder,R/folder,dirs_exist_ok=True)
s=(OLD/'render_model.py').read_text().replace(OLD.as_posix(),R.as_posix())
s=s.replace('sc.render.use_freestyle=True','sc.render.use_freestyle=False')
s=s.replace('ROOT/"CatRenders"','ROOT/"CatIDs"')
marker='specs=['
insert='''# A separate material-ID render supplies exact original feature boundaries.
for m in mesh.data.materials:
 nt=m.node_tree
 em=next(n for n in nt.nodes if n.type=='EMISSION')
 for link in list(em.inputs['Color'].links):nt.links.remove(link)
 color={'Cat_Fur':(.7,0,0,1),'Cat_Eye':(0,.7,0,1),'Cat_Pupil':(0,0,.7,1),'Cat_Nose':(.7,.7,0,1),'Collar_Red':(0,.7,.7,1),'Bell_Gold':(.7,0,.7,1),'Bell_Clapper':(.3,.3,.3,1)}.get(m.name,(.7,0,0,1))
 em.inputs['Color'].default_value=color
'''
s=s.replace(marker,insert+marker)
assert R.as_posix() in s and OLD.as_posix() not in s
(R/'render_ids.py').write_text(s)
