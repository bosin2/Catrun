# 오프닝 영상 조립

`assemble_opening.py`는 1920×1080, 30fps, 720프레임의 H.264 MP4 한 개를 만든다. 메뉴로 돌아갈 때 MainMenu 위에서 그림을 걷는 2초는 런타임 연출이다. 문서에 남은 I3의 선택적 1초 단축은 이 편집에 적용하지 않았다. 로고와 팀명은 별도 스타트업 무비다.

## 입력 준비

PowerShell에서 프로젝트 루트로 이동한 뒤 계획을 조회한다. 계획 모드는 확인된 모션 6편과 원본 PNG의 SHA-256을 실제로 대조한다. 추가 입력이 빠지면 항목별 사유와 종료 코드 2를 반환한다. 인코더와 에디터는 실행하지 않는다.

```powershell
Set-Location C:/Users/whghk/Catrun
$script = 'Scripts/CineSets/CutsceneMedia20261203/assemble_opening.py'
python -B $script
```

새 입력 명세 파일을 만든다. 아래 명령의 `-NoClobber`는 작성한 명세의 덮어쓰기를 막는다.

```powershell
$spec = 'D:/CatrunCandidates/CutsceneMedia/opening-inputs.json'
python -B $script --template | Out-File -LiteralPath $spec -Encoding utf8 -NoClobber
```

명세의 파일마다 절대 경로와 실제 SHA-256을 채운다. PowerShell에서 `(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash`로 구한다. 입력 미디어는 메인 프로젝트의 `SourceArt`, `Saved`, 또는 `D:/CatrunCandidates/CutsceneMedia` 아래에 둔다. 각 `review`에 실제 컷·레퍼런스 검수 기록을 적는다. 검수 여부는 작업자가 보증하며 도구가 시각적으로 판정하지 않는다.

| 입력 키 | 납품 사양 |
|---|---|
| `lead` | 1920×1080, 30fps 고정, 정확히 330프레임의 MP4/MOV/MKV. 최종 풀밭과 홀 영상 10초 및 C06 캡처와 정렬한 OP_00 수채화 전환 1초가 들어 있어야 한다. |
| `i6` | 최종 마왕·방울을 단 고양이가 잠든 MainMenu 카메라에서 캡처한 3840×2160 원본 PNG를 `menu_capture`에, 그 위에 덧그린 동일 크기 PNG를 `path`에 지정한다. 조립 시 전체 화면을 비율 그대로 축소한다. |
| `watercolor` | 실제 공유 UI 머티리얼의 흰색 불투명 이미지에서 얻은 outgoing Cover. 1920×1080, 30fps, 9프레임. 시작 255, 가운데는 위치에 따라 변하고 끝은 0이다. `channel`은 실제 알파면 `alpha`, 알파를 단일 회색 평면에 손실 없이 담은 경우 `gray`다. RGBA 알파를 보존하는 MOV나 MKV 등을 사용한다. |
| `audio` | 전체 컷과 정렬된 정확히 24초의 WAV 또는 FLAC. 영상의 내장 오디오는 사용하지 않는다. OP_04b가 시작하는 19.2초(576프레임)에 방울과 화면 전환이 맞아야 한다. |

마스크의 `material_sha256`에는 실제 추출에 사용한 아래 파일의 SHA-256을 적는다. `export_reference`에는 캡처 런 식별자와 실제 머티리얼 경로, export 방식·파라미터를 적고, `movie`에는 그 런에서 뽑은 파일 경로와 SHA-256을 넣는다.

```text
C:/Users/whghk/Catrun/Content/UI/Transitions/CodexClaude_20261202/Run_20261202_220745_cd552ed1/M_UI_WatercolorWipe.uasset
```

영화 파일 대신 PNG 시퀀스를 받으면 `movie` 키를 삭제하고 `frames` 배열에 각각의 `{"path": "...", "sha256": "..."}`를 순서대로 넣는다. 한 폴더의 `cover_00.png`부터 `cover_08.png`까지 정확히 9장이다. 이 시퀀스의 각 프레임은 30분의 1초다. 필터는 이 마스크를 그대로 사용한다. 모션 클립의 전달본은 `D:/CatrunCandidates/CutsceneMedia/Run_motion_20261203_0125/manifest.json`에 고정되어 있다.

## 조립과 결과 확인

```powershell
python -B $script --inputs $spec
python -B $script --inputs $spec --render
```

계획 모드에서 모든 해시가 일치하면 `hashes_verified_media_probes_pending`을 출력한다. 실제 조립은 공유 잠금과 대용량 프로세스 검사를 통과한 뒤 입력의 프레임 수·표시 시각·해상도와 믹스 길이를 검사한다. 작동 중인 에디터나 렌더러가 있으면 그 작업이 끝난 뒤 실행한다.

11초 리드, 12초 모션, 마지막 1초 I6의 타임라인을 유지한다. OP_04a에서 OP_04b로 갈 때는 하드컷이다. 나머지 여섯 경계에서는 직전 컷의 마지막 프레임을 정지시킨 뒤, 다음 컷의 첫 9프레임 위에서 수채화 마스크로 걷는다. I6은 마지막 30프레임 내내 고정 구도이고 처음 9프레임에 앞 컷이 걷힌다.

실행마다 새 `D:/CatrunCandidates/CutsceneMedia/Run_opening_<고유값>` 폴더를 만든다. 영상과 오디오의 출력 검사, 원본 해시 재검사까지 통과하면 `Opening.mp4`와 `assembly.json`을 남긴다. 실패한 폴더의 `incomplete.mp4`는 납품물이 아니다. 완성 영상은 실제 재생으로 컷 연결과 소리, I6에서 실시간 메뉴로 이어지는 구도를 별도로 확인한다.
