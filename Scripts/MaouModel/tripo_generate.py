# 파츠별 Tripo 멀티뷰(정면/측면/후면) → 3D 생성 후 GLB 다운로드 (Reddit 워크플로: 파츠 분리 + Tripo P 시리즈 로우폴리)
# 준비: 환경변수 TRIPO_API_KEY (tsk_... — 사용자가 직접 설정). 키 값은 출력/저장하지 않음.
# 사용: python tripo_generate.py hair dress sleeve shoes collar veil   (인자 없으면 전부)
import asyncio, os, sys, json
from tripo3d import TripoClient

ROOT = r"C:\Users\whghk\Catrun\SourceArt\Maou\Tripo"
INP = os.path.join(ROOT, "inputs")
ALL = ["hair", "dress", "sleeve", "shoes", "collar", "veil"]
MODEL = os.environ.get("TRIPO_MODEL", "P-v3.0-20260909")      # P 시리즈(깨끗한 로우폴리). 거부되면 v3.1 + smart_low_poly
FALLBACK = "v3.1-20260211"


async def gen(client, part):
    views = [os.path.join(INP, f"{part}_{v}.png") for v in ("front", "left", "back")]
    images = [p if os.path.exists(p) else None for p in views] + [None]
    common = dict(texture=False, pbr=False, quad=True, export_uv=True)
    try:
        tid = await client.multiview_to_model(images, model_version=MODEL, **common)
        used = MODEL
    except Exception as e:  # P 시리즈가 멀티뷰에서 거부되면 일반 모델 + 스마트 로우폴리
        print(part, "P-series rejected:", type(e).__name__, str(e)[:160])
        tid = await client.multiview_to_model(images, model_version=FALLBACK, smart_low_poly=True, **common)
        used = FALLBACK + "+smart_low_poly"
    print(part, "task", tid, used, flush=True)
    task = await client.wait_for_task(tid, verbose=False)
    out = os.path.join(ROOT, part); os.makedirs(out, exist_ok=True)
    files = await client.download_task_models(task, out)
    info = {"part": part, "task_id": tid, "model": used, "status": str(task.status), "files": files}
    with open(os.path.join(out, "task.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=1, default=str)
    print(part, "done", task.status, files, flush=True)
    return info


async def main(parts):
    async with TripoClient() as client:
        bal = await client.get_balance()
        print("balance", bal)
        res = await asyncio.gather(*(gen(client, p) for p in parts), return_exceptions=True)
        for p, r in zip(parts, res):
            if isinstance(r, Exception):
                print(p, "FAILED", type(r).__name__, str(r)[:300])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or ALL))
