# 엔딩 선택 효과음 — 2026-12-03

기존 선택 파일만 사용합니다. 오프닝 제작·BGM·제공자 생성·게임 AI 청각/소리 이벤트는 범위 밖입니다. 현재 결과는 **로컬 편집·수치 QA·신규 UE SoundWave/시퀀스 저장 완료**이며 실제 runtime 청취는 아직 확인하지 않았습니다.

실제 저장 증거: `Saved/CineSets20261202/ending_audio01/ending_audio_sequences.json` (`ok:true`, native exit 0, `protected_unchanged:true`, `source_sequences_unchanged:true`). SoundWave 9개는 `/Game/Audio/CatAudioDirector/ending_audio01`, 새 시퀀스 3개는 `/Game/Cinematics/OpeningEnding/EndingAudio20261203/Run_ending_audio01`의 `LS_Ending_MaouArrive_Audio`, `LS_Ending_A_Leave_Audio`, `LS_Ending_B_Stay_Audio`입니다. 오디오 섹션은 E1 5개/A 1개/B 2개이고 범위·SoundWave·volume을 읽어 확인했습니다. 이 실행은 맵·director를 변경하지 않았습니다. Root가 이후 연결과 audio-enabled runtime을 담당합니다.

최신 UE 입력 계획: `Saved/CatAudioDirector/Ending20261203_Prep03/cue_plan_ue.json`. 원본은 `SourceArt/Audio/Cinematic20261202/selection_final.json`이 선택한 6개 파일입니다. 각 원본 SHA256은 원래 manifest와 일치하며 출처/라이선스도 큐 계획에 복사했습니다. Freesound 원본이 HQ MP3 preview였다는 한계는 유지됩니다. 새 원본 다운로드나 생성은 하지 않았습니다.

`.codex/agents/cat_audio_edit.toml`과 `cat_audio_unreal.toml`을 읽은 일반 worker 역할 대체를 기록했습니다. 공식 MCP `unreal_bridge.py inspect`는 localhost:8000 연결 거부로 실패했으므로 live MCP 상태를 확인했다고 주장하지 않습니다. Root가 지정한 격리 commandlet에서 설치된 bridge의 import plan 검증과 SoundFactory 방식으로 신규 패키지에만 적용합니다.

설치된 `cat_audio.py run --mode local`의 첫 QA는 그르릉 DC 편향으로 실패했습니다. 원본을 보존한 Prep03 새 파일에만 20Hz highpass를 적용했고, `Ending20261203_Pipeline/CAD_20261203_130540_16eb94fc`의 전체 9개가 통과했습니다. `cat_audio.py qa` 재검사와 독립 검사도 9/9 통과했습니다. UE의 section volume은 정규화 전후 LUFS 차이를 보정하여 원래 혼합 레벨을 유지합니다. 독립 합산 peak는 E1 -6.71/A -20.60/B -18.00/day -22.75 dBTP, clipped samples=0입니다. 독립 보고서는 `Saved/CatAudioDirector/Ending20261203_IndependentQA01/independent_qa.json`입니다.

| 구간 | 프레임 / 시간 | 큐 |
|---|---|---|
| E1 | 0–60 / 0–2초 | 문 열림, 끝 0.4초 페이드 |
| E1 | 0–120 / 0–4초 | 문 바람, 끝 0.8초 페이드 |
| E1 | 165–255 / 5.5–8.5초 | 마왕 돌바닥 달리기·급정지 (현재 실제 Run 165–213, SuddenStop 213–255에 맞춤) |
| E1 | 165–255 / 5.5–8.5초 | 드레스 스침 |
| E1 | 255–345 / 8.5–11.5초 | 선택된 여성 숨 고르기 T 버전 |
| A | 120–225 / 4–7.5초 | 고양이가 떠나는 문 바람 |
| B | 30–120 / 1–4초 | 들어 안는 옷 스침 |
| B | 120–210 / 4–7초 | 그르릉 |
| A 낮 풀밭 영상 | 0–75 / 0–2.5초 | 같은 선택 바람을 낮은 볼륨으로 사용 |

기준은 현재 `ending_runtime_sequences01`의 E1 600/A 225/B 210프레임과 실제 컷 경계입니다. E1 14.5–16.5초 표정의 정적은 유지합니다. 발소리는 컷에 맞춘 연속 소스이며 발바닥 접촉별 동기화 검사는 아직 없습니다. E1 문 효과는 native 성문 연출→E1 시작과의 정확한 관계를 런타임에서 확인해야 합니다.

방울은 사용자 기록상 `미선택 보류`라 **새 선택 방울을 추가하지 않았습니다**. 기존 상태를 읽기 전용으로 확인했습니다: 현재 `BP_CatActions` 패키지는 `/Game/Audio/Player/BlackCat/S_CatBell_Test`를 참조하며, 과거 실제 UE CDO/그래프 probe에서는 `BellSound`가 이 자산이고 `TryBell → PlaySoundAtLocation`에 연결됐습니다. 다만 과거 probe에 BP 패키지 해시가 없어 현재 CDO/컴파일 그래프까지 동일하다고 단정하지 않습니다. 현재 native 코드는 명시적인 방울 행동/키에 반응하며 cinematic/input-ignore 상태에서는 방울 행동을 막습니다. 걷기는 gameplay `Footstep` 이벤트만 발생시키며 방울 재생을 호출하지 않습니다. Walk 패키지의 이름/참조 검사에서도 방울 notify는 찾지 못했습니다. 따라서 **기존 수동 방울을 시네마틱 자동 걷기 방울의 대체물로 계산하지 않습니다**. `e1` 63–111프레임과 `a` 0–30프레임에는 새 방울 트랙이 없습니다. 증거: `Saved/CatAudioDirector/Ending20261203_BellAudit01/bell_source_audit.json`. 추가 실제 runtime 읽기(`ending_audio_runtime_a02/native_flow_progress.json`의 `audio.existing_bell_readback`)에서 현재 CDO와 빙의된 플레이어의 CatActions 모두 같은 `S_CatBell_Test`를 바인딩한 것을 확인했습니다. 방울 행동을 호출하거나 연결을 바꾸지 않았고 방울 청취는 하지 않았습니다.

`author_audio_sequences.py`는 새 SoundWave 9개를 `/Game/Audio/CatAudioDirector/<run>`에 임포트하고, 현재 시퀀스 3개를 `/Game/Cinematics/OpeningEnding/EndingAudio20261203/Run_<run>`에 복제해 오디오 트랙만 더하는 준비 스크립트입니다. 맵·director·기존 에셋은 저장하지 않습니다. 낮 풀밭 바람은 신규 SoundWave만 준비하며 MP4 오디오 합성과 consumer 교체는 별도 단계입니다. 모든 효과는 프레젠테이션용 트랙이고 gameplay SoundEvent를 호출하지 않습니다.

실행 전 root가 병렬 UE/맵 저장 소유권을 조정해야 합니다. `CATRUN_ENDING_AUDIO_PLAN`에 실제 `cue_plan.json` 절대경로를 전달합니다. 기존 파일 전체 해시와 dirty package 범위를 검사하고 신규 패키지만 저장합니다. 기존 소스 시퀀스에 이미 오디오 트랙이 있으면 중복 재생을 막기 위해 중단합니다.

설치된 UE 5.8 소스에서 확인한 API:

- `MovieSceneAudioSection.h`: BlueprintCallable `SetSound`, `SetStartOffset`, `SetLooping`, `SetRepeating`, `SetPlayUntilFinished`, `SetSuppressSubtitles`.
- `MovieSceneAudioSection.cpp`: 기본 float channel 0=Volume, 1=Pitch. volume에는 `cue_plan_ue.json`의 실측 보정 gain을, pitch에는 1.0을 적용합니다.
- SequencerScripting `MovieSceneSequenceExtensions.h`의 `AddTrack`, `MovieSceneTrackExtensions.h`의 `AddSection`, `MovieSceneSectionExtensions.h`의 `SetRange`.
- 프로젝트 기존 `unreal_bridge.py`의 `SoundFactory`/`AssetImportTask` 및 SoundWave duration 확인 방식.

수치: 9개 모두 요청 길이의 48kHz PCM16 WAV이며 pipeline 최종본은 -20 LUFS 목표를 통과했습니다. 원본은 보존됐습니다. 청취하지 않았고 `-NoSound` 임포트 실행은 청감 증거로 인정하지 않습니다. 완전한 엔딩 오디오 완료에는 방울 기존 연결 확인, 새 트랙의 실제 재생, 낮 풀밭 오디오 consumer 연결 및 청취가 남습니다.
