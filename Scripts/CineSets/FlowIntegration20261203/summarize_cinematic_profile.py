"""Summarize captured CSV timing; never change quality settings from an estimate."""
import csv,json,hashlib,statistics,sys
from pathlib import Path
root=Path(__file__).resolve().parents[3]
run=root/'Saved/CineSets20261202'/sys.argv[1]
opening=(run/'opening_profile.json').is_file()
report=json.loads((run/('opening_profile.json' if opening else 'ending_a_film.json')).read_text())
assert report['ok'] and (opening or report['continuous_playback_profile'])
csvpath=Path(report['csv_files'][0]);rows=[]
for row in csv.DictReader(csvpath.read_text(encoding='utf-8-sig').splitlines()):
    try:
        if float(row['GPUTime'])>0:rows.append(row)
    except (KeyError,ValueError,TypeError):pass
assert len(rows)>=(440 if opening else 220)
columns=['GPUTime','GameThreadTime','RenderThreadTime','RHIThreadTime','RHI/DrawCalls','RHI/PrimitivesDrawn',
         'DrawCall/ShadowDepths','MemoryFreeMB','PhysicalUsedMB','GPUMem/LocalUsedMB','GPUMem/LocalBudgetMB']
def summary(samples):
    result={}
    for key in columns:
        vals=sorted(float(row[key]) for row in samples if row.get(key) not in (None,''))
        if vals:result[key]={'mean':statistics.mean(vals),'min':vals[0],'max':vals[-1],'p95':vals[min(len(vals)-1,int(.95*len(vals)))]}
    return result
out={'kind':('actual D3D12 continuous 450-frame saved opening candidate CSV timing' if opening else 'actual D3D12 continuous 225-frame E3-A CSV timing, staged entry; not gameplay route'),
     'source':str(csvpath),'source_sha256':hashlib.sha256(csvpath.read_bytes()).hexdigest(),
     'environment':report['environment'] if opening else report['profile_environment'],'captured_rows':len(rows),'all':summary(rows),
     'cuts':{n:summary(rows[a:b]) for n,a,b in ([('cat',10,150),('sweep',155,180),('hug',185,420)] if opening else [('paw',10,30),('face',35,120),('ots',125,195)])},
     'limits':['Fixed simulation step30, editor executable -game and Python present; not packaged target performance.',
               'Single observed run; active background processes and shader/cache state can affect measurements.',
               'No synthetic screenshots captured during this measurement. CPU/GPU columns are engine CSV timers.']}
target=run/'performance_summary.json';assert not target.exists();target.write_text(json.dumps(out,indent=2),encoding='utf-8')
print(json.dumps({'path':str(target),'frames':len(rows),'all':out['all'],'cuts':{n:r.get('GPUTime') for n,r in out['cuts'].items()}}))
