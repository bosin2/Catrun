import sys, os, glob, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audiolib import load
bad = 0
for f in sorted(glob.glob(os.path.join(sys.argv[1], '*', '*.wav'))):
    if '_raw' in f: continue
    x = load(f, ch=2); pk = 20*np.log10(np.abs(x).max()+1e-12); rms = 20*np.log10(np.sqrt((x**2).mean())+1e-12)
    flag = 'CLIP' if pk > -0.5 else ('SILENT' if pk < -50 else '')
    bad += bool(flag)
    print(os.path.basename(f)[:42].ljust(42), f'{len(x)/48000:6.2f}s pk{pk:6.1f} rms{rms:6.1f}', flag)
print('problems:', bad)
