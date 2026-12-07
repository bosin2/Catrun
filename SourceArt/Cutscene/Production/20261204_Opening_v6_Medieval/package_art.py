import pathlib,json,hashlib,struct,html
root=pathlib.Path(r"D:/Catrun/SourceArt/Cutscene/Production/20261204_Opening_v6_Medieval")
files=sorted((root/"Opening").glob("*.png"))
assert len(files)==8
rows=[]
for p in files:
 b=p.read_bytes()
 assert b[:8]==b'\x89PNG\r\n\x1a\n'
 w,h=struct.unpack(">II",b[16:24])
 rows.append(dict(file="Opening/"+p.name,width=w,height=h,sha256=hashlib.sha256(b).hexdigest()))
manifest=dict(status="Generated candidate; visually inspected; NOT game integrated or user approved",tool="image_gen.imagegen",direction="Readable warm umber ink; shared medieval European manuscript/woodcut language; shared papyrus; game-model cat reference",supersedes="v5 pale sepia and v4 black ink; older black-only/anime instructions overridden by latest user request",cat_reference="SourceArt/BlackCat/SitSleep20261125/Previews/SeatedLowPoly.png",limitations=["Generative redraw: reference-based visual consistency, not identical geometry or pixel registration","Camera landmarks retained qualitatively; final MainMenu transition needs integration check","Native generated dimensions retained without pixel editing"],images=rows)
(root/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
cards="".join('<figure><a href="'+r["file"]+'"><img src="'+r["file"]+'"></a><figcaption>'+html.escape(pathlib.Path(r["file"]).stem)+'</figcaption></figure>' for r in rows)
(root/"index.html").write_text('<!doctype html><meta charset="utf-8"><title>Opening v6 Medieval</title><style>body{background:#e8d5b5;color:#523a26;font:16px system-ui;margin:24px}main{display:grid;grid-template-columns:1fr 1fr;gap:20px}figure{margin:0}img{width:100%;display:block}figcaption{padding:8px}a{color:inherit}</style><h1>오프닝 삽화 v6</h1><p>갈색 잉크 · 중세 목판화 표현 · 공통 게임 고양이 참조 / 게임 미반영</p><main>'+cards+'</main>',encoding="utf-8")
handoff="""# Current opening artwork: v6 Medieval
Latest user rejects excessive fading, inconsistent Maou illustration style and changing cat appearance. This explicitly supersedes v5, v4 and historical black-only/anime styling.

Eight PNGs in Opening/. Readable medium warm umber ink; Maou, armor, hands and cat in shared medieval manuscript/woodcut language; matching papyrus direction. Each image uses the same actual game-cat model reference. No claim of exact pixel or geometric identity across generated drawings. All eight outputs visually inspected. Native dimensions/SHA256 in manifest.json; exact built-in imagegen prompts and original files in prompts.json.

Claude owns integration. Replace eight opening illustration inputs together in the newest pipeline. OP06 movie ending and MenuMatchedImage must update together. Preserve newer 3D/motion/audio. Game integration and transition alignment are not verified in this art-only task. Previous candidates preserved. Coordination daemon unavailable in prior attempt; this file is a handoff, NOT confirmed message delivery.
"""
(root/"HANDOFF.md").write_text(handoff,encoding="utf-8")
for name in ["20261204_Opening_v4","20261204_Opening_v5_Sepia"]:
 p=root.parent/name/"HANDOFF.md"
 if p.exists():
  old=p.read_text(encoding="utf-8-sig")
  p.write_text("SUPERSEDED: Current candidate is ../20261204_Opening_v6_Medieval/HANDOFF.md. This earlier art was rejected.\n\n"+old,encoding="utf-8")
print(json.dumps(rows,ensure_ascii=False))

