# 오프닝 효과음 청취본

메인 Catrun 체크아웃에서 실행한다. 첫 명령은 WAV 헤더와 선택본 해시를 대조하고 24초 큐시트를 작성한다. 두 번째 명령은 총괄이 공유 실행 슬롯을 배정한 뒤에만 실행한다.

```powershell
Set-Location C:/Users/whghk/Catrun
python -B Scripts/CatAudioDirector/OpeningMix20261203/prepare_mix.py
python -B Scripts/CatAudioDirector/OpeningMix20261203/prepare_mix.py --render
```

매 실행마다 `Saved/CatAudioDirector/OpeningMix20261203_Prep` 아래 새 폴더 경로를 출력한다. `director_brief.json`은 BGM과 효과음 담당의 결정을 담고, `cue_sheet.json`은 11개 배치의 시작 샘플·길이·트림·게인·페이드와 10개 선택 원본의 경로·해시·출처를 기록한다. 첫 실행의 `brief.json`은 믹스 후처리에 필요한 입력 경로를 예약한다. 실제 WAV는 렌더 실행 폴더에 생성된다.

렌더는 공유 잠금을 획득하고 실행 중인 에디터·빌드·인코더를 검사한다. 원본 스테레오 폭을 유지하고 모노 효과음은 양쪽에 동일한 등전력 게인으로 배치한다. 믹스 전체에 10 dB의 헤드룸을 두고 PCM16 프리믹스를 보관한 뒤, 기존 `cat_audio.py` 로컬 파이프라인에서 전체 믹스 한 건을 후처리한다. `kind=bgm`은 스테레오 −18 LUFS 프로파일을 지정한다. 수록 내용은 비와 효과음이다.

결과 폴더의 `report.json`에서 프리믹스·완성 WAV·파이프라인 경로를 확인한다. 하위 `CAD_*` 폴더에 `manifest.json`, `logs.jsonl`, `qa_report.json`과 수치 검사를 통과하면 `import_plan.json`이 생긴다. 48 kHz, 2채널, 16비트, 1,152,000프레임을 정확히 검사한다. 믹스와 모든 배치는 원샷이다.

19.2초(30 fps의 576프레임, 921,600번째 샘플)에 들어갈 방울은 선택 보류 상태다. BGM도 미선택이다. 실제 리드 영상과의 싱크, 각 효과음의 밸런스와 화면 전환을 함께 듣는 검수가 남는다.
