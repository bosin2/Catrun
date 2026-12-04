# Cine_Field 풀밭 수정

프로젝트 루트에서 공유 실행기를 사용한다. `-Label`은 새 실행마다 다른 이름을 지정한다.

```powershell
python -B .\Scripts\CineSets\FieldRefine20261203\layout.py
& .\Scripts\CineSets\run.ps1 -Mode cmd -Script 'FieldRefine20261203/author.py' -Label field_refine01
```

`Cine_Field`의 근경·중경 잔디 메시 참조 두 개를 교체하고, 전경 풀과 중경의 돌·쓰러진 통나무를 각각 액터 하나로 추가한다. 신규 메시 네 개는 실행별 고유 폴더에 저장한다. 사진 촬영 위치, 배우 이동선, 고양이 주변은 풀을 짧게 하고 밀도를 낮춘다.

**검증.** 순수 Python 검사에서 삼각형과 색상 데이터, 420cm 경계, 배우 이동선, C03·C04 시선 주변 높이를 검사했다. 기존 잔디 277,660개 삼각형 대비 두 장식물을 포함한 후보는 117,978개다. 맵 저장 시 기존 액터·컴포넌트 상태, 카메라 렌즈·필름백·조리개, 원본 패키지 해시, 변경된 패키지와 신규 액터 이름을 검사한다. 화면 품질은 저장 후 D1·N3 촬영과 Claude 검수가 필요하며, GPU 시간과 FPS는 미측정이다.

**복원.** 실행 보고서는 `Saved/CineSets20261202/<Label>/field_refine_report.json`에 생긴다. `map_saved`와 현재 맵 해시를 먼저 확인한다. 실행 뒤 추가 수정이 없고 현재 맵 SHA-256이 `map_sha256_after`와 같을 때, 에디터를 닫고 공유 잠금을 확보한 상태에서 `backup.path`의 맵을 `Content/Maps/Cinematic/Cine_Field.umap`으로 복사한다. 복원본 해시가 `backup.sha256`과 같은지 확인한다. 맵 해시가 다르면 이후 작업을 보존하기 위해 먼저 차이를 확인한다. 적용 도중 개별 저장을 마친 신규 메시 경로는 보고서의 `assets_created`에 기록된다.
