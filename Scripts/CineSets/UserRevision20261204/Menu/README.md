# 메뉴 수정 2026-12-04

- `DefaultEngine.ini`: 에디터 시작 맵을 `/Game/Maps/MainMenu.MainMenu`로 지정.
- `DefaultEditorPerProjectUserSettings.ini`: `LoadLevelAtStartup=ProjectDefault`를 명시. 현재 Saved 사용자 설정에는 이 값의 덮어쓰기가 없음.
- `CatrunOpeningDirector.cpp`: 기존 오프닝 다시 보기 버튼을 종료 버튼 다음 키보드/게임패드 이동 순서에 연결. 새 저장 상태에서도 기존 재생 경로를 사용하며 게임 완료 조건은 없음.
- 메인 메뉴 그림 및 맵은 이 작업에서 변경하지 않음.

`chapter_thumbnails.py`는 실제 Tutorial/Stage1/Stage2 맵을 기존 구도로, Stage3는 현재 성문방의 음수 Y 좌표에서 촬영한다. 11월 Stage3 이미지의 양수 Y 카메라는 현재 맵 좌표와 맞지 않는다. 임시 보조광과 노출은 촬영 세션에만 적용하며 맵 조명을 저장하지 않는다. 기존 광원은 유지한다.

1. 별도 실행 폴더를 `CINESET_RUN`으로 지정하고 `CATRUN_THUMBNAIL_MODE=capture`로 RHI commandlet 실행 (`-AllowCommandletRendering -d3d12`, `-nullrhi` 제외). `capture.json`과 1280×720 PNG 4장을 생성한다.
2. PNG가 실제로 밝기·장소 식별을 충족하는지 확인한다. 스크립트의 성공은 이미지 예술 검수가 아니다.
3. 새 실행 폴더에서 `CATRUN_THUMBNAIL_MODE=import`, `CATRUN_THUMBNAIL_CAPTURE=<capture.json 절대경로>`로 실행한다. NullRHI 가능. 기존 이미지 4개를 백업하고 `/Game/UI/Continue/Thumbnails/T_Chapter_{Tutorial,Stage1,Stage2,Stage3}`만 갱신한다. 맵 해시가 촬영 시점과 다르면 중단한다.
4. 실제 이어하기 UI에서 이미지와 잠금 상태·버튼 동작을 확인한다. 위젯 그래프와 패키지는 수정하지 않는다.

촬영 실행기: `run_thumbnail_capture.ps1 -Label <새 실행 이름>`은 숨김 RHI commandlet과 `owner.json`을 만들고 최대 5분 후 본인 자식 프로세스만 종료한다. `-PlanOnly`는 실행하지 않고 인수만 검사한다. 네이티브 빌드 중에는 실제 시작을 차단한다.

메뉴 확인: `smoke_replay.py`를 기존 `run_parallel.ps1 -Mode film -Map /Game/Maps/MainMenu -EnableAudio`로 실행한다. 최초 자동 재생은 완료 처리 없이 취소하고, 실제 메뉴/재생 버튼의 이동 대상과 Slate 사용자 포커스를 확인한 뒤 기존 director 재생 함수를 호출하여 미디어 진행과 전체 화면을 기록한다. 물리 키 입력을 주입한 테스트로 주장하지 않는다.

현재 준비 상태: Python 구문·정적 경로 검사를 완료했으며 RHI 촬영/텍스처 임포트/새 네이티브 빌드 후 실제 UI 확인은 아직 실행 전이다. 모든 Unreal 실행은 상위 담당의 빌드/맵 저장 일정과 조율한다.
