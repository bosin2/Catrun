# 출시 품질 검증 — 2026-12-02

대상: `C:\Users\whghk\Catrun` main `6455f54b` + 미커밋 작업 트리(Stage1/Stage2/SoundTest_Stage1 맵, 오늘의 포털 시네마틱·FX 에셋 포함).
증거 폴더: `Saved/ReleaseQA20261202/`.

## 판정: **출시 불가 (NO-SHIP)** — 코드는 출시 수준, 패키지·실플레이 검증이 끝나지 않음

## 1. 실제로 실행한 검사

| 검사 | 결과 | 증거 |
|---|---|---|
| CatrunEditor Win64 Development 빌드 | 성공 (최신 상태) | `build_editor.log` |
| 게임 타깃 **Shipping** 컴파일 | 성공, 경고 0 | `build_game_shipping.log`, `Binaries/Win64/Catrun-Win64-Shipping.exe` |
| 게임 타깃 Development 컴파일 | 성공, 경고 0 | `build_game_dev.log` |
| 전체 자동화 `Automation RunTests Catrun` | **184개 / 실패 0** (일반 173 + 경고 11, 11/28과 동일). 판정 기준은 `index.json` | `AutoReport/index.json` |
| 쿠킹 (Development, Win64) | 1976개 패키지를 끝까지 처리. **실패 1종**: 아래 B1 | `uat_cook.log` |
| 소스 정적 감사 (Shipping 위험) | 컴파일 차단 요소 없음. 치트·개발 기능은 Shipping에서 차단됨 | 본 문서 3절 |
| 크래시 기록 | 최근 기록은 11/25가 마지막. 모두 에디터·커맨드렛 도구 경로이며 게임 런타임 원인은 없음 | `Saved/Crashes` |

첫 패키지 시도는 코드가 아니라 메모리 부족 때문에 실패했다. 2GB PCH를 읽다가 "시스템 리소스 부족"이 났다(RAM 15GB, 다른 세션의 에디터와 동시에 실행). 그래서 `-NoUBA -MaxParallelActions=2`로 다시 컴파일해 통과했다.

## 2. 출시 차단 (Blocker)

- **B1. 패키지가 아직 한 번도 끝까지 만들어지지 않았다.** 쿠킹은 오늘 포털 FX 에셋 9종이 쿠킹 불가로 잡혀 실패했다.
  - 대상: `/Game/Cinematics/Stage1/Portal/PortalFX20261202/*`
  - 참조하는 쪽: `BP_Stage1PortalPresentation`, 포털 재질 4종
  - 원인은 경합이다. 쿠킹은 16:54:48에 시작했고, 다른 세션이 해당 에셋을 16:54:54에 저장했다. 에셋 목록을 만든 뒤에 파일이 생겼다.
  - 포털 작업이 끝난 뒤 다시 쿠킹하고, 패키지 실행 스모크 테스트를 해야 한다.
- **B2. 무적·순간이동 없이 튜토리얼부터 Stage3까지 연속 손플레이한 기록이 아직 없다.** AI_WorkGuide·TeamAgenda 3절의 남은 항목이다.
- **B3. 미결정 기획이 남아 있다.** M01(달리기 134 < 순찰 150), M02(Stage2 900초 한 번에 완주), M03(촛불 45cm 접촉 감지 표시), M07(B 퍼즐 생략 탈출), M11(감지 즉시 포획). 그리고 M09: 전용 엔딩 연출이 없고 Stage3에 바구니가 없다. 제한시간 600/900/1200초는 아직 임시값이다.
- **B4. 목표 사양 성능을 측정하지 않았다.** 렌더 설정은 Lumen·VSM·Ray Tracing·Substrate·DX12 SM6이다. 최소 사양이 정해지지 않았고 프레임·메모리 측정도 없다.

## 3. 결함·위험 (우선순위순)

| # | 등급 | 내용 | 근거 | 제안 |
|---|---|---|---|---|
| R1 | High | **손상되었거나 미래 버전인 세이브가 있으면 이후 저장이 영구히 실패한다.** 로드 실패 시 `EnsureProgressLoaded`가 false를 반환하고, 체크포인트 payload가 `if (!Existing) return false`로 끝난다. 플레이어는 "진행을 저장하지 못했습니다"만 계속 보고, 메뉴에 진행 초기화가 없다. | `CatrunLevelFlow.cpp:1009-1016, 1152-1155` | 현행 기획(GameDesign 254행: 손상 시 덮어쓰지 않음)의 의도는 유지한다. 대신 원본을 `.corrupt`로 보관한 뒤 새로 시작하거나, 메뉴에 "진행 초기화"를 둔다. **사용자 결정 필요** |
| R2 | Medium | **Stage1의 SoundGridManager에 `bDebugShowArmorDetection`(기본값 false)이 저장되어 있다.** 기본값과 다른 값만 저장되므로 켜져 있을 가능성이 높다. 켜져 있으면 갑옷이 가리는 곳에서도 감지 원이 보인다. 커밋본 `6455f54b`에도 있다. | `Content/Maps/Stage1.umap`, `CatrunArmor.cpp:833` | 의도한 값이 아니면 끈다. Stage1은 다른 세션이 수정 중이라 이번에는 손대지 않았다 |
| R3 | Medium | 생성자(`ConstructorHelpers`)에서만 참조하는 에셋이 패키지에 포함되는지 확인되지 않았다. 대상: `M_BasketExitArc`, `M_ArmorDetectionRing`, `AN_HideBasket_Cloth_*`, `AN_Cat_BasketExit` | 정적 감사 | 패키지 스모크 테스트 때 갑옷 감지 원과 바구니 연출을 육안으로 확인한다 |
| R4 | Low | 출시 메타데이터가 비어 있다. `ProjectName`, `CompanyName`, `ProjectVersion`, `CopyrightNotice`가 없다 | `Config/DefaultGame.ini` | 값은 사용자가 정한다 |
| R5 | Low | 설정 화면에 해상도 선택이 없고, BGM과 효과음 음량이 분리되어 있지 않다. 현재 있는 것은 품질·창 모드·VSync·마스터 음량·키 재설정이다 | `WBP_Setting` | 출시 범위 결정 |
| R6 | Low | Experimental `ModelContextProtocol`의 런타임 모듈이 Shipping exe에 포함된다. 서버는 에디터 모듈에서만 시작되므로 게임에서 포트가 열리지는 않는다 | 엔진 플러그인 소스 | 배포 전 플러그인을 에디터 전용으로 분리할지 검토 |
| R7 | Low | 테스트 전용 UCLASS 3개가 Shipping에 포함된다. `catrun.DebugArmorArea`/`DebugArmorPaths` CVar에는 Shipping 가드가 없다. 그리는 코드는 `ENABLE_DRAW_DEBUG`로 막혀 있다 | 정적 감사 | 정리 권장 |
| R8 | Info | 테스트 맵 SoundTest_*와 정식 맵의 NoBellZone 차이(M10)가 남아 있다. 출시 검증은 정식 맵 기준이다 | 이전 감사 | — |

Shipping에서 차단되는 것을 확인한 항목:
- `catrun.NoArmorCapture`, `catrun.InfiniteStamina`, `catrun.DebugGuidance`
- `IsDeveloperModeAvailable()` — Shipping에서 false
- `catrun.DebugRestart` — `WITH_EDITOR`
- 테스트 41개 파일 — 모두 `WITH_DEV_AUTOMATION_TESTS`로 감쌈
- 에디터 헤더 — `WITH_EDITOR` 가드 안에 있음

## 4. 이번에 고친 것

- `Config/DefaultGame.ini`: `DirectoriesToAlwaysCook`에 `/Game/UI/Settings`를 추가했다.
  - `WBP_Setting`은 C++가 경로 문자열로 로드한다(`CatrunSettingsSubsystem.cpp:327`). 지금은 MainMenu 참조로만 쿠킹에 들어간다.

## 5. 남은 순서

1. 포털 시네마틱·FX 작업을 마무리하고 저장한다.
2. 아래 명령으로 다시 쿠킹하고 `BUILD SUCCESSFUL`을 확인한다.
   - `RunUAT BuildCookRun -project=... -platform=Win64 -clientconfig=Development -skipbuild -cook -stage -pak -archive -archivedirectory=Saved/ReleaseQA20261202/Package`
3. 패키지 스모크 테스트를 한다.
   - 명령: `Package/Windows/Catrun.exe -log -windowed -ResX=1280 -ResY=720 -abslog=...`
   - 확인: MainMenu가 로드되는지, 각 스테이지 진입·설정창, R3의 연출
4. R1·R2를 결정하고 반영한다.
5. 연속 손플레이(B2)를 하고, 기획 안건(B3)을 결정한다.
6. 목표 사양에서 성능을 측정한다(B4).
7. Shipping 패키지를 만들어 사용자가 실행을 확인한다.
