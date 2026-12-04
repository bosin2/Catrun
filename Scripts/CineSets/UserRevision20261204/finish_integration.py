"""Finish independent menu/testmap saves after portal contract rejection."""
import ast,json,os,runpy
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
BASE=ROOT/'Scripts/CineSets'
runpy.run_path(str(BASE/'ClaudeOpening20261203/connect_consumer.py'),run_name='__main__')
runpy.run_path(str(BASE/'UserRevision20261204/World/author_ending_test_map.py'),run_name='__main__')
source=BASE/'UserRevision20261204/connect_portal_sequences.py'
tree=ast.parse(source.read_text(encoding='utf-8'))
function=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='sequence_contract')
ns={'u':u};exec(compile(ast.Module(body=[function],type_ignores=[]),str(source),'exec'),ns)
original=u.load_asset('/Game/Cinematics/Stage2/Arrival/LS_Stage2_PortalArrival')
candidate=u.load_asset('/Game/Cinematics/OpeningEnding/ClaudePortal20261203/Run_claude_portal01/LS_Stage2_PortalArrival')
(RUN/'portal_contracts.json').write_text(json.dumps({k:ns['sequence_contract'](v) for k,v in [('original',original),('candidate',candidate)]},indent=2),encoding='utf-8')
