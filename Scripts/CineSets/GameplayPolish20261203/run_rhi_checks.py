"""Bounded isolated read-only RHI evidence; run editor or client separately."""
import argparse,hashlib,json,os,socket,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('mode',choices=['editor','client','wall']);p.add_argument('label');a=p.parse_args()
assert a.label.replace('_','').isalnum()
run=ROOT/'Saved/CineSets20261202'/a.label
run.mkdir();(run/'User').mkdir();(run/'Captures').mkdir()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
protected={str(p):sha(p) for folder in ('Content/Maps','Config','Saved/SaveGames','Content/Environment/Stage3/GothicRevision_20261125/CameraReadability') for p in (ROOT/folder).rglob('*') if p.is_file()}
reservation=socket.socket();reservation.bind(('127.0.0.1',0));port=reservation.getsockname()[1]
test='Catrun.UI.Minimap.'+('OffscreenPreview' if a.mode=='editor' else 'RoutedHoldAcrossStages')
if a.mode=='wall':test='Saved Stage3 wall GPU coverage'
exec_cmd='Automation RunTests '+test
if a.mode=='editor':exec_cmd='py '+(ROOT/'Scripts/CineSets/GameplayPolish20261203/wall_gpu_editor.py').as_posix()+','+exec_cmd
if a.mode=='wall':exec_cmd='py '+(ROOT/'Scripts/CineSets/GameplayPolish20261203/wall_gpu_editor.py').as_posix()+',QUIT_EDITOR'
args=[r'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe',str(ROOT/'Catrun.uproject'),'/Game/Maps/Stage3' if a.mode in ('editor','wall') else '/Game/Maps/MainMenu',
      '-RenderOffscreen','-d3d12','-windowed','-ResX=1280','-ResY=720','-unattended','-nop4','-nosplash','-NoSound','-NoSaveConfig','-NoCrashDialog','-NoLiveCoding','-SaveToUserDir','-Multiprocess','-ForceEnablePython',
      '-UserDir='+str(run/'User'),'-abslog='+str(run/'ue.log'),'-ExecCmds='+exec_cmd,'-TestExit=Automation Test Queue Empty','-ReportExportPath='+str(run/'Report'),'-ModelContextProtocolPort='+str(port),
      '-ini:Engine:[DevOptions.Shaders]:NumUnusedShaderCompilingThreads=14','-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False','-EnablePlugins=GeometryScripting']
if a.mode=='editor':args+=['-CatrunMinimapRender','-CatrunMinimapPreviewDir='+str(run/'Preview')]
elif a.mode=='client':args+=['-game','-onethread','-CatrunMinimapCapture='+str(run/'Captures')]
env=os.environ.copy();env['CINESET_RUN']=str(run)
reservation.close()
start=time.time();proc=subprocess.Popen(args,cwd=ROOT,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
owner={'pid':proc.pid,'test':test,'args':args,'read_only':True}
(run/'owner.json').write_text(json.dumps(owner,indent=2))
print(json.dumps({'pid':proc.pid,'run':str(run)}),flush=True)
try:code=proc.wait(timeout=900)
except subprocess.TimeoutExpired:proc.terminate();code=proc.wait(timeout=60)
changed=[p for p,h in protected.items() if not Path(p).exists() or sha(Path(p))!=h]
result={'native_exit':code,'seconds':time.time()-start,'protected_unchanged':not changed,'changed':changed,'test':test}
index=run/'Report/index.json'
if index.exists():
    report=json.loads(index.read_text(encoding='utf-8-sig'));result['summary']={k:report.get(k) for k in ('succeeded','succeededWithWarnings','failed','notRun')}
result['ok']=code==0 and not changed and result.get('summary',{}).get('succeeded')==1 and result['summary'].get('failed')==0
if a.mode=='wall':result['ok']=code==0 and not changed and json.loads((run/'wall_gpu.json').read_text())['ok']
(run/'rhi_summary.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
