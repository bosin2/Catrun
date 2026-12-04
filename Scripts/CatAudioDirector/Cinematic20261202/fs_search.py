"""Freesound 웹 검색(CC0 필터)으로 후보 목록을 만든다. 로그인/API키 불필요."""
import sys, re, json, urllib.parse, urllib.request, html, time
def search(q, dmin=0.1, dmax=10, n=10):
    f = f'license:"Creative Commons 0" duration:[{dmin} TO {dmax}]'
    u = 'https://freesound.org/search/?' + urllib.parse.urlencode({'q': q, 'f': f, 's': 'Downloads (most first)'})
    s = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read().decode('utf-8')
    out = []
    for m in re.finditer(r'<div\s+class="bw-player"(.*?)>', s, re.S):
        a = dict(re.findall(r'data-([a-z-]+)="([^"]*)"', m.group(1)))
        if 'sound-id' not in a: continue
        rest = s[m.end():m.end()+6000]; r = re.search(r'Average rating of ([\d.]+)', rest)
        out.append({'id': a['sound-id'], 'user': a.get('username'), 'title': html.unescape(a.get('title', '')),
                    'dur': round(float(a.get('duration', 0)), 2), 'dl': int(a.get('num-downloads', 0)),
                    'rating': float(r.group(1)) if r else 0, 'mp3': a.get('mp3', '').replace('-lq', '-hq')})
    return out[:n]
if __name__ == '__main__':
    Q = json.load(open(sys.argv[1], encoding='utf-8')); res = {}
    for item, qs in Q.items():
        res[item] = {}
        for q, dmin, dmax in qs:
            try: res[item][q] = search(q, dmin, dmax)
            except Exception as e: res[item][q] = str(e)
            time.sleep(0.7)
    json.dump(res, open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for item, d in res.items():
        print('##', item)
        for q, l in d.items():
            print('  [' + q + ']')
            for r in (l if isinstance(l, list) else []):
                print(f"    {r['id']:>7} {r['dur']:>6}s dl{r['dl']:>6} ★{r['rating']} {r['title'][:48]} ({r['user']})")
