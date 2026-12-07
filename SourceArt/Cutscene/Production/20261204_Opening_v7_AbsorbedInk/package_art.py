import pathlib,json,hashlib,struct
root=pathlib.Path(r"D:/Catrun/SourceArt/Cutscene/Production/20261204_Opening_v7_AbsorbedInk")
files=sorted((root/"Opening").glob("*.png"));assert len(files)==8
rows=[]
for p in files:
 b=p.read_bytes();assert b[:8]==b'\x89PNG\r\n\x1a\n'
 w,h=struct.unpack(">II",b[16:24])
 rows.append(dict(file="Opening/"+p.name,width=w,height=h,sha256=hashlib.sha256(b).hexdigest()))
data=dict(status="Generated art revision; visually inspected; game integration not performed",tool="Built-in image_gen.imagegen",direction="Fine absorbed warm-brown ink, reduced outline weight, shared parchment, original game cat reference",cat_reference="GameCat_reference.png",identity_validation="Qualitative comparison to same actual model reference. Not an exact geometry render; generated pose-dependent deviations may remain.",images=rows)
(root/"manifest.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
cards="".join('<figure><a href="'+r["file"]+'"><img src="'+r["file"]+'"></a><figcaption>'+pathlib.Path(r["file"]).stem+'</figcaption></figure>' for r in rows)
(root/"index.html").write_text('<!doctype html><meta charset="utf-8"><title>Opening v7 Absorbed Ink</title><style>body{background:#e9dcc4;color:#62482f;font:16px system-ui;margin:24px}main{display:grid;grid-template-columns:1fr 1fr;gap:20px}figure{margin:0}img{width:100%;display:block}figcaption{padding:8px}.reference{width:240px}</style><h1>양피지 갈색 잉크 수정본</h1><p>가는 선·종이에 스며든 질감 / 게임 미반영</p><p>공통 참조: 원래 게임 고양이</p><img class="reference" src="GameCat_reference.png"><p><a href="prompts.json">내장 이미지 생성 도구 사용 · 프롬프트</a></p><main>'+cards+'</main>',encoding="utf-8")
(root/"HANDOFF.md").write_text("""# Opening artwork v7: fine absorbed brown ink
Latest user rejects thick/crisp v6 linework and changing cat design. v7 contains eight revised PNGs, shared game-model reference, exact prompts and SHA256/dimensions. Previous candidates preserved.
Thin feathered warm-brown pen strokes and transparent wash replace bold woodcut outlines. Every scene uses the original game-model image as identity reference. OP01 received an additional targeted eye/paw correction. This is generative reference matching, not a geometry-locked render: do not claim pixel-exact model identity.
Claude owns integration. Update eight illustration inputs together in the newest pipeline; OP06 final frame and MenuMatchedImage together. Preserve newer 3D/motion/audio. Game integration and final transition alignment not performed. This is a file handoff, not confirmed CCCC message delivery.
""",encoding="utf-8")
old=root.parent/"20261204_Opening_v6_Medieval"/"HANDOFF.md"
old.write_text("SUPERSEDED: See ../20261204_Opening_v7_AbsorbedInk/HANDOFF.md for latest correction.\n\n"+old.read_text(encoding="utf-8"),encoding="utf-8")
print(json.dumps([{"file":r["file"],"size":[r["width"],r["height"]]} for r in rows]))

