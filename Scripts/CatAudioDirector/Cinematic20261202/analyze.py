import sys, json, os, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from audiolib import load, env_db
raw = sys.argv[1]; prov = json.load(open(os.path.join(raw, 'provenance.json'), encoding='utf-8'))
chars = ' .:-=+*#%@'
for i, p in prov.items():
    x = load(os.path.join(raw, i + '.mp3'))
    e = env_db(x, win=0.1); pk = e.max()
    # 0.1s 단위, 최대 120칸
    step = max(1, len(e) // 120)
    s = ''.join(chars[int(np.clip((v - pk + 45) / 45 * 9, 0, 9))] for v in e[::step][:120])
    print(f"{p['item'][:14]:14} {i:>6} {len(x)/48000:6.2f}s pk{20*np.log10(np.abs(x).max()+1e-9):6.1f} step{step*0.1:.1f} |{s}| {p['title'][:30]}")
