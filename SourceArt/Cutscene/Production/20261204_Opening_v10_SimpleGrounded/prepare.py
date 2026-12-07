from pathlib import Path
import json
ROOT=Path(__file__).parent
OLD=ROOT.parent/'20261204_Opening_v9_ReferenceComposition'
s=(OLD/'render_model.py').read_text()
s=s.replace(OLD.as_posix(),ROOT.as_posix())
assert ROOT.as_posix() in s and OLD.as_posix() not in s
s=s.replace('if \'--single\' in sys.argv and name!=\'OP_00_HallPaint\':continue', "if name not in ['OP_03_Command','OP_04b_HeadsTurn']:continue")
s=s.replace('31,(-.7,1,.2),True','31,(-.55,-1,.25),True')
(ROOT/'render_model.py').write_text(s)
