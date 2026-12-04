"""Pin one E3-A shot candidate from the saved real cast. Offline, no Content writes."""
import json, sys
from pathlib import Path
from author import ROOT, template, sha, package_path, check_inputs

label = sys.argv[1] if len(sys.argv)>1 else "ending_a_author01"
out = ROOT / "Saved/AgentCollaboration/20261202/cccc" / (label + "_inputs")
out.mkdir(exist_ok=False)
preview = ROOT / "Saved/CineSets20261202/maou_preview_reload01/stage3_maou_preview_readback.json"
readback = json.loads(preview.read_text(encoding="utf-8"))
assert readback["ok"]
scene = ROOT/'Saved/CineSets20261202/ending_a_scene01/ending_a_scene.json'
expected_map = json.loads(scene.read_text())['map_after_sha256'] if scene.is_file() else readback['map_sha256']
materials = ROOT/'Saved/CineSets20261202/ending_maou_materials01/ending_maou_materials.json'
if materials.is_file(): expected_map = json.loads(materials.read_text())['map_after_sha256']
scene2=ROOT/'Saved/CineSets20261202/ending_a_scene02/ending_a_scene.json'
if scene2.is_file(): expected_map=json.loads(scene2.read_text())['map_after_sha256']
scene3=ROOT/'Saved/CineSets20261202/ending_a_scene03/ending_a_scene.json'
if scene3.is_file(): expected_map=json.loads(scene3.read_text())['map_after_sha256']
for label2,filename in [('ending_morph_materials01','ending_morph_materials.json'),('ending_a_scene04','ending_a_scene.json'),('ending_a_scene05','ending_a_scene.json'),('ending_b_scene06','ending_a_scene.json'),('ending_b_scene07','ending_a_scene.json')]:
    receipt=ROOT/'Saved/CineSets20261202'/label2/filename
    if receipt.is_file():
        data=json.loads(receipt.read_text());assert data['ok'];expected_map=data['map_after_sha256']
assert sha(package_path("/Game/Maps/Stage3", ".umap")) == expected_map
evidence = {
    "kind": "ending_a_authored_shot_candidate_pending_runtime_review",
    "saved_cast_readback": {"path": str(preview), "sha256": sha(preview)},
    "maou_facing": "Imported face eyes point +Y in component coordinates. World yaw 180 faces the gate at -Y.",
    "maou_world_cm": [-250, -3500, 0],
    "player_motion": "World parent-axis displacement from actual outcome entry, neutral at first frame; 50 cm threshold stride, hold during face cut, continue toward gate light.",
    "runtime_preview_entry_cm": [-250, -4500, 26.2],
    "runtime_preview_heading_degrees": -90,
    "limits": ["Candidate staging only, no E2 branch integration or art acceptance yet.",
               "Check actual face framing, kneel continuity, paw contact and relative-track evaluation in fresh runtime.",
               "A media continuation and epilogue remain separate dependencies."]
}
evidence_path = out / "staging.json"
evidence_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
guard = template("a")
cast_review=ROOT/'Saved/CineSets20261202/ending_common_reload01/ending_common_cast.json'
cast=json.loads(cast_review.read_text());assert cast['ok'] and cast['nonvacuous_pose_evaluation']
for key in ('ReachIdleA','EndingWithdrawNod','WatchLeave'):
    row=next(r for r in cast['clips'] if r['action']==key)
    guard['clip_inputs'][key]={'asset':row['asset'],'sha256':row['sha256'],
        'review':{'path':str(cast_review),'sha256':sha(cast_review)}}
guard['visible_actors']=['CINE_HallLight_20261202_214230_8578587f72bb','CINE_Ending_GateFill_20261203']
guard['visible_actors'] += ['CINE_Ending_ExitFloor_20261203','CINE_Ending_ExitBacklight_20261203']
guard.update(runner_label=label, maou_actor="CINE_MQ_Maou_Actor",
             maou_mesh={"asset": readback["maou_mesh_path"].split(".")[0], "sha256": readback["maou_mesh_sha256"]},
             staging_evidence={"path": str(evidence_path), "sha256": sha(evidence_path)})
guard["paths"] = {
    "maou": [[0, -250, -3500, 0, 0, 0, 180], [224, -250, -3500, 0, 0, 0, 180]],
    "player_delta": [[0, 0, 0, 0, 0, 0, 0], [30, 0, -50, 0, 0, 0, 0],
                     [120, 0, -50, 0, 0, 0, 0], [194, 0, -430, 0, 0, 0, 0],
                     [224, 0, -500, 0, 0, 0, 0]]
}
assert not check_inputs(guard), check_inputs(guard)
target = out / "guard.json"
target.write_text(json.dumps(guard, indent=2), encoding="utf-8")
print(json.dumps({"guard": str(target), "sha256": sha(target), "label": label}))
