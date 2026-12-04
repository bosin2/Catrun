import json,os
from pathlib import Path
import unreal as u
r={}
for cls in [u.Actor,u.CatrunEndingSequenceComponent,u.CatrunStage3Objectives,u.MulticastDelegateBase,u.BoxComponent]:
    r[cls.__name__]=[n for n in dir(cls) if any(s in n for s in ('component','broadcast','callable','call','gate','release','register','spawn'))]
for cls,name in [(u.Actor,'add_component_by_class'),(u.GameplayStatics,'begin_deferred_actor_spawn_from_class')]:
    r[cls.__name__+'.'+name]=getattr(cls,name,None).__doc__
(Path(os.environ['CINESET_RUN'])/'bridge_api.json').write_text(json.dumps(r,indent=2))
