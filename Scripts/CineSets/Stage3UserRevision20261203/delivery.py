"""Receipt-driven delivery. --check reads readiness without rewriting outputs."""
import argparse, datetime, hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'Saved/CineSets20261202/UserRevision20261203'
BASE='Saved/CineSets20261202/'
CURRENT={
 'stage3_layout':BASE+'stage3_user_apply01/layout_applied.json',
 'stage3_final':BASE+'stage3_user_connect06/layout_applied.json',
 'wall_materials':BASE+'wall_opacity01/wall_opacity.json',
 'wall_runtime':BASE+'gameplay_wall_temporal03/final_wall_diagnosis.json',
 'tab_runtime':BASE+'gameplay_rhi_client01/visual_review.json',
 'f1_runtime':BASE+'f1_runtime01/f1_runtime.json',
 'f1_investigation':BASE+'UserRevision20261203/f1_investigation.json',
 'routes':BASE+'stage3_routes02/runtime_routes.json',
 'native_tests':'Saved/AgentCollaboration/20261202/gameplay_revision_tests01/verified_summary.json',
 'gameplay_runtime':BASE+'gameplay_polish03/runtime_polish.json',
 'opening_assembly':'Saved/CatAudioDirector/ClaudeOpening20261203/export03/assembly.json',
 'opening_consumer':BASE+'claude_opening_consumer03/opening_consumer.json',
 'opening_connection':BASE+'claude_opening_connect02/opening_director_update.json',
 'opening_runtime':BASE+'claude_opening_runtime03/opening_consumer_runtime.json',
 'ending_author':BASE+'claude_end10/claude_ending.json',
 'ending_fill_abort':BASE+'ending_fill_abort10/run_fill_abort.json',
 'ending_build':'Saved/AgentCollaboration/20261202/gameplay_revision_build03/build_result.json',
}
for branch in ('a','b'):
 for suffix,name in {'runtime':'native_flow.json','capture':'ending_preview.json','review':'complete_review_movie.json','review_audio':'complete_review_audio_qa.json','review_visual':'complete_review_visual_observation.json'}.items():
  CURRENT['ending_'+branch+'_'+suffix]=BASE+'ending_final_'+branch+'10/'+name
LEGACY={
 'stage3_connection_run09':BASE+'stage3_user_connect04/layout_applied.json',
 'ending_run09_author':BASE+'claude_end09/claude_ending.json',
 'ending_run09_a_native_full_ui':BASE+'ending_revision_ui_a02/native_flow.json',
 'ending_run09_b_native_full_ui':BASE+'ending_revision_ui_b02/native_flow.json',
 'ending_run09_a_pixels':BASE+'ending_revision_ui_a02/viewport_pixel_audit.json',
 'movie_overlay_differential':BASE+'ending_movie_wipe_probe01/movie_texture_probe.json',
 'day_via_opening_differential':BASE+'day_opening_probe02/visual_review.json',
 'opening_export02':'Saved/CatAudioDirector/ClaudeOpening20261203/export02/assembly.json',
 'opening_consumer02':BASE+'claude_opening_consumer02/opening_consumer.json',
 'opening_connection01':BASE+'claude_opening_connect01/opening_director_update.json',
 'opening_runtime02':BASE+'claude_opening_runtime02/opening_consumer_runtime.json',
}
REQUIRED=('stage3_layout','stage3_final','ending_author','ending_fill_abort','opening_assembly','opening_consumer','opening_connection','opening_runtime','ending_build','native_tests','wall_materials','routes','gameplay_runtime','tab_runtime')+tuple('ending_'+b+'_'+k for b in ('a','b') for k in ('runtime','capture','review','review_audio','review_visual'))
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(rel):
 p=ROOT/rel;row={'path':str(p),'ok':None,'status':'pending_missing'}
 if not p.is_file():return row,{}
 row['sha256']=sha(p)
 try:d=json.loads(p.read_text(encoding='utf-8-sig'))
 except (ValueError,OSError) as error:
  row.update(status='pending_unreadable',error=str(error));return row,{}
 ok=d.get('ok',d.get('passed',d.get('success')))
 row.update(ok=ok if isinstance(ok,bool) else None,status='passed' if ok is True else 'failed' if ok is False else 'recorded_without_pass_flag')
 return row,d

def build():
 r={'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'request_event':'6b2e3b57edf94dfc8239cbfb29ae4938','all_complete':False,'all_reproduced_changes_complete':False,'receipts':{},'legacy_receipts':{},'pending':[],'integrity_checks':[],
 'unreproduced':['F1 door label: debug-enabled actual five-door capture found none; Docs/CCCC_Backlog.md entry1863fd829478 remains unresolved.'],
 'scope_notes':[
 'Run10 connection06 is current. Its fixture simulates puzzle completion, stages the pawn once, then captures continuous E1/choice/outcome with no post-arm teleports or sequence scrubbing.',
 'Run10 complete review appends source epilogue movie/pictures offline. Pictures use hard cuts. Native watercolor transitions and menu return are not in those review movies.',
 'Review audio is separately timed selected cues; A includes original day AAC, picture holds silent. Not live runtime recording or listening approval.',
 'Run09 actual A/B native epilogue/watercolor/menu/pixel proof stays separate legacy evidence; not promoted to Run10 full native flow proof.',
 'H3 routes02 uses actual movement/key input with frozen NPCs; no full manual puzzle playthrough.',
 'Wall shader coverage0.1; upper-wall single-frame residual12.45%, whole-mesh24.73% includes preserved24cm opaque foot. Exact10% pixels not claimed.',
 'F1 remains unreproduced. No blanket hiding valid F prompts or user artistic approval.']}
 d={}
 for k,p in CURRENT.items():r['receipts'][k],d[k]=read(p)
 for k,p in LEGACY.items():r['legacy_receipts'][k],_=read(p)
 def integrity(name,passed):
  r['integrity_checks'].append({'name':name,'passed':bool(passed)})
  if not passed:r['pending'].append('Evidence integrity: '+name)
 for k in REQUIRED:
  if r['receipts'][k]['ok'] is not True:r['pending'].append(k+': '+r['receipts'][k]['status'])
 c=d['stage3_final'];author=d['ending_author']
 if c:
  integrity('Saved Stage3 matches connection06',c.get('map_sha256_after')==sha(ROOT/'Content/Maps/Stage3.umap'))
  integrity('Connection06 binds all three Run10 sequences',author and all(c.get('sequences',{}).get(k,{}).get('new')==author.get('sequences',{}).get(k,{}).get('sequence') and '/Run_claude_end10/' in c.get('sequences',{}).get(k,{}).get('new','') for k in ('e1','a','b')))
 for b in ('a','b'):
  capture=d['ending_'+b+'_capture'];review=d['ending_'+b+'_review']
  if capture:integrity('Run10 '+b+' capture uses connection06',capture.get('connection_sha256')==r['receipts']['stage3_final'].get('sha256'))
  if review:
   movie=Path(review.get('movie',''));integrity('Review '+b+' movie hash',movie.is_file() and sha(movie)==review.get('sha256'))
   r.setdefault('review_videos',{})[b]={k:review.get(k) for k in ('movie','sha256','frames','fps','duration_seconds','native_frame_count','scope','audio','native_watercolor_transition_included','menu_return_included_in_review_movie')}
 a,consumer,connection,runtime=(d[k] for k in ('opening_assembly','opening_consumer','opening_connection','opening_runtime'))
 if consumer:
  movie=Path(consumer.get('movie_path',consumer.get('movie','')))
  integrity('Opening consumer03 movie hash',movie.is_file() and sha(movie)==consumer.get('movie_sha256'))
  integrity('Opening consumer03 binds export03 receipt',consumer.get('assembly_receipt_sha256')==r['receipts']['opening_assembly'].get('sha256'))
 if connection:
  integrity('MainMenu matches connect02',connection.get('map_sha256_after')==sha(ROOT/'Content/Maps/MainMenu.umap'))
  integrity('Opening connect02 binds consumer03 receipt',consumer and connection.get('opening_receipt_sha256')==r['receipts']['opening_consumer'].get('sha256') and connection.get('widget_class')==consumer.get('widget_class') and connection.get('movie_sha256')==consumer.get('movie_sha256'))
 if runtime:integrity('Runtime03 observes consumer03 movie/class',consumer and runtime.get('widget_class')==consumer.get('widget_class') and runtime.get('movie_sha256')==consumer.get('movie_sha256'))
 r['current_targets']={'stage3_map':'/Game/Maps/Stage3','ending_run':'Run_claude_end10','ending_connection':CURRENT['stage3_final'],'opening_target':'export03 / consumer03 / connect02 / runtime03','opening_connection_status':r['receipts']['opening_connection']['status'],'opening_class_if_connected':connection.get('widget_class'),'opening_movie_if_authored':consumer.get('movie_path'),'opening_duration_if_assembled':a.get('duration_seconds')}
 r['all_reproduced_changes_complete']=not r['pending'];r['all_complete']=r['all_reproduced_changes_complete'] and not r['unreproduced']
 return r,d

def readme(r,d):
 labels={'passed':'기록상 통과','failed':'실패 기록 있음','pending_missing':'결과 대기','pending_unreadable':'기록 작성 중/읽기 대기','recorded_without_pass_flag':'판정 플래그 없는 참고 기록'}
 lines=['# 2026-12-03~04 사용자 수정 반영','','실제 결과 파일에서 생성했습니다. 없는 결과는 완료로 표시하지 않습니다. [manifest.json](manifest.json)에 경로·해시·연결 일치 검사와 남은 항목이 있습니다.','','Stage3 저장 대상은 ClaudeEnding Run10 / connection06입니다. MainMenu 새 목표는 Claude opening export03·consumer03·connect02이며 현재 연결·실행 상태는 아래 표를 따릅니다.','','| 항목 | 현재 기록 |','|---|---|']
 pairs=(('Stage3 Run10 연결','stage3_final'),('오프닝 export03 조립','opening_assembly'),('오프닝 consumer03','opening_consumer'),('MainMenu connect02','opening_connection'),('오프닝 runtime03','opening_runtime'),('엔딩 A Run10 연속 캡처','ending_a_capture'),('엔딩 B Run10 연속 캡처','ending_b_capture'),('엔딩 A 전체 검토 영상','ending_a_review'),('엔딩 B 전체 검토 영상','ending_b_review'),('Run10 중단 시 보조광·입력 복구','ending_fill_abort'))
 lines+=['| '+label+' | '+labels[r['receipts'][key]['status']]+' |' for label,key in pairs]
 lines+=['','Stage3는 두 번째 고리 장치 X−190cm 이동과 H3 복귀 길, 촛불 시야 엄폐 배치, 작업대·바구니 뒤 틈을 수정했습니다. 바구니 근처 F 진입과 지도 범례를 유지하며 상시 이동 안내를 제거했습니다. 가림 벽은 10% temporal coverage이고 기존 하단24cm 벽은 보존했습니다. GateLight0/1/2 숨김, 엔딩 상하10.2% 검은 띠와 흔들림 억제를 적용했습니다.','','Run10 연결은 달리기 보조광3개(각25cd)를 포함합니다. 연속 영상의 E1→선택→A/B는 실제 저장 시퀀스의 게임 실행 캡처입니다. 단, 테스트가 퍼즐 완료 조건을 설정하고 시작 전에 고양이를 한 번 배치합니다. 전체 스테이지 수동 해결 영상은 아닙니다.','','전체 검토 영상은 연속 캡처 뒤에 원본 후일담 영상·그림을 오프라인으로 붙였습니다. 그림은 각4초와 단순 컷 전환이며 네이티브 수채화 전환·메뉴 복귀는 포함하지 않습니다. 음향은 선택된 효과음의 별도 믹스와 A 낮 영상의 기존 AAC이며 실시간 녹음이나 청취 승인이 아닙니다.','']
 for b,v in r.get('review_videos',{}).items():lines.append('- 엔딩 '+b.upper()+': ['+Path(v['movie']).name+']('+Path(v['movie']).as_posix()+') — '+str(v['duration_seconds'])+'초. 영상 SHA256은 manifest에 기록했습니다.')
 if d['opening_assembly']:
  a=d['opening_assembly'];lines+=['','새 오프닝 조립 기록: '+str(a.get('frames'))+'프레임 / '+str(a.get('fps'))+'fps / '+str(a.get('duration_seconds'))+'초. consumer·연결·runtime03 통과는 각각 별도로 판정합니다.']
 lines+=['','기존 증거는 보존했습니다. Run09는 실제 A 낮 영상→그림4장→메뉴, B 그림3장→메뉴와 수채화 전환·검은 띠를 확인한 별도 네이티브 결과입니다. 이전 consumer02/runtime02의 자동 재생·다시 재생·건너뛰기 결과는 새 consumer03 실행 증거가 아닙니다. 기존 게임플레이47건, H3 이동·고리 입력16검사, 바구니 F 및 Tab 범례·벽 GPU 결과는 manifest에서 확인할 수 있습니다.','','F1 문구는 디버그 메시지가 실제 보이는 상태로 문5곳을 확인했지만 재현되지 않았습니다. [조사 기록](f1_investigation.json)과 Docs/CCCC_Backlog.md의1863fd829478 항목을 유지했습니다. 정상 F 안내를 추정 삭제하지 않았습니다. 이 예외 때문에 all_complete는 false이며, 재현된 요청의 기록 준비 상태는 all_reproduced_changes_complete로 구분합니다.','','남은 항목:']
 lines+=['- '+p for p in r['pending']] or ['- 현재 요구된 결과 파일과 연결 검사가 모두 갖춰졌습니다. 사용자 미술 승인·전체 수동 플레이 완료를 뜻하지 않습니다.']
 return '\n'.join(lines)+'\n'

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true');args=parser.parse_args();r,d=build()
 if not args.check:
  OUT.mkdir(parents=True,exist_ok=True)
  (OUT/'manifest.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
  (OUT/'README.md').write_text(readme(r,d),encoding='utf8')
 print(json.dumps({'output':str(OUT),'written':not args.check,'all_reproduced_changes_complete':r['all_reproduced_changes_complete'],'pending':r['pending']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
