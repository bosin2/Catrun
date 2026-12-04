"""shortlist의 Freesound HQ 미리듣기를 받고, 소리 페이지에서 CC0 여부를 재확인한다.
사용: python -I fs_fetch.py <shortlist.json> <search1.json> <search2.json> <out_dir>"""
import sys, json, os, re, hashlib, urllib.request, urllib.parse, time
sl = json.load(open(sys.argv[1], encoding='utf-8'))
meta = {}
for f in sys.argv[2:-1]:
    for item, d in json.load(open(f, encoding='utf-8')).items():
        for q, lst in d.items():
            if isinstance(lst, list):
                for r in lst: meta[r['id']] = r
meta.setdefault('523745', {'id':'523745','user':'LilMati','title':'Armor 02.wav','dur':0,'mp3':''})
out = sys.argv[-1]; os.makedirs(out, exist_ok=True)
prov = json.load(open(os.path.join(out,'provenance.json'),encoding='utf-8')) if os.path.exists(os.path.join(out,'provenance.json')) else {}
UA = {'User-Agent': 'Mozilla/5.0'}
for item, ids in sl.items():
    for i in ids:
        r = meta[i]
        page = f"https://freesound.org/people/{urllib.parse.quote(r['user'])}/sounds/{i}/"
        try:
            html = urllib.request.urlopen(urllib.request.Request(page, headers=UA), timeout=30).read().decode('utf-8', 'replace')
            cc0 = 'publicdomain/zero' in html
        except Exception as e:
            cc0 = None; print('page fail', i, e)
        m = re.search(r'https://cdn\.freesound\.org/previews/[^"\s]+-hq\.mp3', html) if cc0 is not None else None
        url = m.group(0) if m else r['mp3']
        assert url.startswith('https://cdn.freesound.org/'), url
        dst = os.path.join(out, f'{i}.mp3')
        if not os.path.exists(dst):
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
            open(dst, 'wb').write(data)
        data = open(dst, 'rb').read()
        prov[i] = {'item': item, 'title': r['title'], 'author': r['user'], 'page': page, 'preview_url': url,
                   'license': 'CC0 1.0' if cc0 else ('UNVERIFIED' if cc0 is None else 'NOT_CC0'),
                   'duration': r['dur'], 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                   'note': 'Freesound HQ preview mp3 (원본 무손실은 로그인 다운로드 필요)'}
        print(item, i, prov[i]['license'], len(data))
        time.sleep(0.5)
json.dump(prov, open(os.path.join(out, 'provenance.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
