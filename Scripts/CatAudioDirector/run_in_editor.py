"""Run a Python file inside the open Unreal editor (loopback remote execution via unreal_bridge).

The file must print "CAT_AUDIO_REPORT:" + json. Usage: python run_in_editor.py <script.py> [out.json]
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import unreal_bridge as ub  # noqa: E402

src = Path(sys.argv[1]).read_text(encoding="utf-8")
client = ub.UnrealMCP()
state = ub.inspect_editor(client)
report = ub.run_remote(client, str(ub.DEFAULT_ENGINE), str(ub.PROJECT), src, state)
text = json.dumps(report, indent=1, ensure_ascii=False)
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(text, encoding="utf-8")
print(text[:6000])
