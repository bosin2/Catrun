"""Synthetic contracts and pose regressions; no bpy/unreal or application launch.

python -B test_fixtures.py --report <fresh report.json>
Fixtures exercise rejection as well as acceptance; they are NOT asset evidence.
"""
import argparse
import ast
from copy import deepcopy
import io
import importlib
import json
import math
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import contract as c
import pose_checks as p
import natural78 as n78


def natural_fixture():
    schema = c.read(Path(__file__).parent/'fixtures/natural78_schema.json')
    rows = []
    for i in range(1,92):
        row = dict(frame=i, seconds=(i-1)/30, in_turn=i<=46, in_hold=i>=46,
                   head_heading_deg=78., head_vs_chest_twist_deg=72., chest_local_yaw_deg=4.,
                   neck_armature_yaw_deg=28., head_relative_yaw_deg=50., new_intersections_foreleg=14)
        for side,verts in [('L',473),('R',443)]:
            row['leg_drag_cm_'+side] = dict(verts=verts,max=.98,mean=.08,over_0p5=18,over_1p0=0)
        rows.append(row)
    return dict(schema, schema=n78.SCHEMA, per_frame=rows, all_pass=True, failed=[],
                checks={'synthetic_only':{'pass':True}})


def independent_fixture(q, work_sha):
    meta=c.read(Path(__file__).parent/'fixtures/natural78_independent_schema.json')
    frames={c.MASTER:deepcopy(q['per_frame']),c.CLIPS[0]:deepcopy(q['per_frame'][:46]),
            c.CLIPS[1]:deepcopy(q['per_frame'][45:])}
    for rows in frames.values():
        for i,row in enumerate(rows,1):
            row['frame']=i
            for key in ('seconds','in_turn','in_hold'):row.pop(key)
    return dict(meta,schema=n78.SCHEMA,contract={k:q['contract'][k] for k in ('path','sha256')},
                work_blend_sha256=work_sha,per_frame=frames,all_pass=True,failed=[],checks=deepcopy(q['checks']))


class Natural78Fixtures(unittest.TestCase):
    def test_independent_all_actions_and_raw_limits(self):
        q=natural_fixture(); r=independent_fixture(q,'work')
        self.assertEqual(len(n78.independent(r,q['contract'],'work',c.MASTER,c.CLIPS)),91)
        r['per_frame'][c.CLIPS[1]][-1]['neck_armature_yaw_deg']=30.0001
        with self.assertRaises(RuntimeError):n78.independent(r,q['contract'],'work',c.MASTER,c.CLIPS)
        with self.assertRaises((RuntimeError,KeyError)):n78.independent(q,q['contract'],'work',c.MASTER,c.CLIPS)
    def test_complete_numeric_rows_and_explicit_binding(self):
        q = natural_fixture()
        self.assertTrue(n78.measurement(q,q['contract'])['passed'])

    def test_contract_sha_and_limits_cannot_be_relaxed(self):
        for key,value in [('sha256','0'*64),('target_heading_deg',100.)]:
            q=natural_fixture(); q['contract'][key]=value
            with self.subTest(key=key),self.assertRaises(RuntimeError): n78.measurement(q,q['contract'])
        q=natural_fixture(); q['contract']['limits']['hold_drag_max_cm']=1.01
        with self.assertRaises(RuntimeError): n78.measurement(q,q['contract'])

    def test_failure_hidden_behind_true_flags_is_rejected(self):
        changes=[(45,'head_heading_deg',80.01),(22,'head_heading_deg',84.001),
                 (22,'neck_armature_yaw_deg',30.001),(45,'new_intersections_foreleg',21)]
        for frame,key,value in changes:
            q=natural_fixture(); q['per_frame'][frame][key]=value
            with self.subTest(key=key),self.assertRaises(RuntimeError): n78.measurement(q,q['contract'])

    def test_per_side_drag_and_shared_frame_limits(self):
        for frame,side,key,value in [(45,'L','over_1p0',1),(90,'R','max',1.00001),
                                     (21,'R','max',1.10001),(22,'L','over_1p0',4)]:
            q=natural_fixture();q['per_frame'][frame]['leg_drag_cm_'+side][key]=value
            with self.subTest(frame=frame,side=side,key=key),self.assertRaises(RuntimeError):
                n78.measurement(q,q['contract'])

    def test_missing_nonfinite_and_changed_region_rejected(self):
        q=natural_fixture();q['per_frame'].pop()
        with self.assertRaises(RuntimeError): n78.measurement(q,q['contract'])
        q=natural_fixture();q['per_frame'][0]['head_relative_yaw_deg']=float('nan')
        with self.assertRaises(RuntimeError): n78.measurement(q,q['contract'])
        q=natural_fixture();q['per_frame'][0]['leg_drag_cm_R']['verts']=442
        with self.assertRaises(RuntimeError): n78.measurement(q,q['contract'])

    def test_definitions_and_phase_flags_bound(self):
        q=natural_fixture();q['definitions']['game_cm']='invented scale'
        with self.assertRaises(RuntimeError): n78.measurement(q,q['contract'])
        q=natural_fixture();q['per_frame'][45]['in_hold']=False
        with self.assertRaises(RuntimeError): n78.measurement(q,q['contract'])

    def test_heading_side_peak_and_hold_variation(self):
        n78.heading([78.]*46,[78.]*46)
        for look,hold in [([78.]*45+[83.],[78.]*46),([84.01]+[78.]*45,[78.]*46),
                          ([78.]*46,[-78.]*46),([78.]*46,[80.01]*46)]:
            with self.assertRaises(RuntimeError): n78.heading(look,hold)


def identity():
    return [[float(i == j) for j in range(4)] for i in range(4)]


def transform(angle=0., scale=1.):
    a = math.radians(angle) / 2
    return {'t': [0., 0., 0.], 'q': [0., 0., math.sin(a), math.cos(a)], 's': [scale] * 3}


def names():
    base = ['root', 'head'] + list(c.PAWS) + sorted(c.BLINK_BONES)
    return base + ['fixture_bone_%02d' % i for i in range(78-len(base))]


class DeliveryFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='blackcat_import_fixture_')
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name).resolve()
        base = root / 'SourceArt/Cinematics/BlackCatEnding'
        self.folder = base / 'Run_Synthetic'
        (self.folder / 'QA').mkdir(parents=True)
        (self.folder / 'FBX').mkdir()
        source = root / 'Original.blend'
        source.write_bytes(b'SYNTHETIC SOURCE, NOT AN ASSET')
        work = self.folder / 'SK_BlackCat_EndingE1.blend'
        work.write_bytes(b'SYNTHETIC WORK, NOT AN ASSET')
        witnesses = {}
        for asset in c.WITNESSES:
            path = root / 'Content' / (asset[6:] + '.uasset')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('SYNTHETIC ' + asset)
            witnesses[asset] = c.sha(path)
        patcher = patch.multiple(c, ROOT=root, BASE=base, SOURCE=source, SOURCE_SHA=c.sha(source), WITNESSES=witnesses)
        patcher.start(); self.addCleanup(patcher.stop)
        sig = 'fixture-signature'
        ue = {'ue_mesh': witnesses[c.MESH], 'ue_skeleton': witnesses[c.SKELETON]}
        manifest = {'fps': 30, 'native_to_game_scale': 2, 'work_blend': str(work),
                    'clips': [{'action': n, 'frames': [1, count], 'seconds': (count-1)/30} for n, count in c.COUNTS.items()]}
        self.write('manifest.json', manifest)
        snapshot = {'signature': sig, 'bones': 78, 'vertices': 7485, 'triangles': 14910, 'material_slots': 7,
                    'actions': sorted(c.ORIGINAL_ACTIONS)}
        reload = {'checks': dict.fromkeys(c.RELOAD_KEYS, True), 'source_sha256': c.SOURCE_SHA,
                  'source': snapshot, 'work': {**snapshot, 'actions': sorted(c.ORIGINAL_ACTIONS | set(c.COUNTS))},
                  'work_blend_sha256': c.sha(work), 'ue_hashes': ue}
        self.write('QA/preservation_reload.json', reload)
        self.write('QA/preservation_author.json', {'source_sha256_before': c.SOURCE_SHA, 'source_sha256_after': c.SOURCE_SHA,
            'signature_before': sig, 'signature_after': sig, 'geometry_or_rig_changed': False, 'bones': 78,
            'new_actions': list(c.COUNTS), 'original_actions': sorted(c.ORIGINAL_ACTIONS), 'work_blend_sha256': c.sha(work),
            'ue_hashes_before': ue, 'ue_hashes_after': ue})
        self.write('QA/source_bones.json', {n: {'parent': None if n == 'root' else 'root', 'matrix': identity()} for n in names()})
        matrices = {n: [{b: identity() for b in names()} for _ in range(count)] for n, count in c.COUNTS.items()}
        self.write('QA/source_animation_matrices.json', matrices)
        self.write('QA/frame_samples.json', {n: [{'frame': i, 'seconds': (i-1)/30, 'head_heading_deg': 120.,
            'original_blink_weight': c.BLINK_WEIGHTS.get(str(i), 0.) if n != c.CLIPS[1] else 0.,
            'root_game_cm': [0., 0., 0.], 'paws_world_game_cm': {paw: [0., 0., 0.] for paw in c.PAWS}}
            for i in range(1, count+1)] for n, count in c.COUNTS.items()})
        self.write('QA/seams.json', {'synthetic': True})
        exports = {}
        rt = []
        for name, count in c.COUNTS.items():
            path = self.folder / 'FBX' / (name + '.fbx')
            path.write_bytes(b'SYNTHETIC NOT FBX ' * 100)
            exports[name] = {'file': str(path), 'frames': [1, count], 'bytes': path.stat().st_size, 'sha256': c.sha(path)}
            rt.append({'file': path.name, 'pass': True, 'hierarchy_equal': True, 'bones': 78, 'actions': 1,
                'frame_range': [1, count], 'expected_range': [1, count], 'fps': 30, 'fps_base': 1., 'nonfinite': 0,
                'compared_frames': count, 'compared_bone_samples': count * 78, 'armature_scale': [1., 1., 1.],
                'max_joint_position_error_game_cm': 0., 'max_rest_joint_error_game_cm': 0., 'max_skinning_matrix_component_error': 0.})
        self.write('QA/reimport.json', {'failed': [], 'results': rt})
        self.write('QA/numeric_qa.json', {'checks': dict.fromkeys(c.NUMERIC_KEYS, True), 'failed': [], 'manifest': manifest,
            'seams': {'synthetic': True}, 'exported': exports,
            'report': {n: {'frames': count, 'finite': True, 'scales_positive_finite': True, 'scale_expected_error': {'value': 0.}}
                       for n, count in c.COUNTS.items()},
            'source_blink_scale_contract': {'source_signature': sig, 'work_blend_sha256': c.sha(work),
                'reference_actions': {'idle': ['AN_BlackCat_Idle', 1], 'sleep': ['AN_BlackCat_Sleep', 1]},
                'allowed_actions': [c.MASTER, c.CLIPS[0]], 'blink_frame_weights': c.BLINK_WEIGHTS, 'component_tolerance': 1e-4,
                'original_eyelid_scale_envelope': {n: {'idle': [1.,1.,1.], 'sleep': [1.,.1,1.],
                    'min': [1.,.1,1.], 'max': [1.,1.,1.]} for n in c.BLINK_BONES}}})

    def write(self, path, data):
        (self.folder / path).write_text(json.dumps(data), encoding='utf8')

    def mutate(self, path, callback):
        data = c.read(self.folder / path); callback(data); self.write(path, data)

    def reject(self):
        with self.assertRaises((RuntimeError, KeyError)):
            c.load_delivery(self.folder)

    def test_complete_synthetic_delivery(self):
        docs = c.load_delivery(self.folder)
        self.assertEqual(len(docs['fingerprints']), 14)

    def test_natural78_delivery_requires_independent_measurement_binding(self):
        q = natural_fixture()
        recorded = c.ROOT/'Saved/AgentCollaboration/20261202/cccc/BLACKCAT_NATURAL78_CONTRACT_v1.md'
        recorded.parent.mkdir(parents=True)
        recorded.write_text('SYNTHETIC CONTRACT BYTES, NOT AUTHORIZATION')
        decision = c.ROOT/'synthetic_opus.md'; decision.write_text('SYNTHETIC STATIC DECISION')
        q['contract'].update(path=str(recorded),sha256=c.sha(recorded),
                             opus_decision=dict(path=str(decision),sha256=c.sha(decision)))
        self.write('QA/author_measure.json',{'kind':'synthetic author report, not fresh QA'})
        independent=independent_fixture(q,c.sha(self.folder/'SK_BlackCat_EndingE1.blend'))
        self.write('QA/independent_measure.json',independent)
        manifest=c.read(self.folder/'manifest.json')
        manifest.update(contract=q['contract'],measured_qa=dict(report='QA/author_measure.json',
                        report_sha256=c.sha(self.folder/'QA/author_measure.json')))
        self.write('manifest.json',manifest)
        numeric=c.read(self.folder/'QA/numeric_qa.json')
        numeric['manifest']=manifest
        numeric['checks'].pop('reads_as_looking_back'); numeric['checks']['natural78_contract']=True
        ref=dict(report='QA/independent_measure.json',report_sha256=c.sha(self.folder/'QA/independent_measure.json'),
                 schema=n78.SCHEMA,work_blend_sha256=c.sha(self.folder/'SK_BlackCat_EndingE1.blend'))
        numeric['contract_measure']=ref
        self.write('QA/numeric_qa.json',numeric)
        samples=c.read(self.folder/'QA/frame_samples.json')
        for rows in samples.values():
            for row in rows: row['head_heading_deg']=78.
        self.write('QA/frame_samples.json',samples)
        with patch.multiple(n78,SHA=c.sha(recorded),OPUS_SHA=c.sha(decision)):
            self.assertEqual(len(c.load_delivery(self.folder)['fingerprints']),18)
            for key,value in [('work_blend_sha256','stale'),('report','QA/author_measure.json'),
                               ('report_sha256','0'*64)]:
                numeric['contract_measure']={**ref,key:value}; self.write('QA/numeric_qa.json',numeric)
                with self.subTest(key=key): self.reject()
            independent['per_frame'][c.MASTER][45]['leg_drag_cm_R']['max']=1.00001
            self.write('QA/independent_measure.json',independent)
            numeric['contract_measure']={**ref,'report_sha256':c.sha(self.folder/'QA/independent_measure.json')}
            self.write('QA/numeric_qa.json',numeric)
            self.reject()

    def test_explicit_external_candidate_root_retains_all_delivery_gates(self):
        with patch.multiple(c, BASE=self.folder.parent / 'unrelated', CANDIDATE_BASE=self.folder.parent):
            self.assertEqual(len(c.load_delivery(self.folder)['fingerprints']), 14)
            self.mutate('QA/numeric_qa.json', lambda d: d['checks'].update(finite=False))
            self.reject()

    def test_external_root_does_not_admit_sibling_or_nested_folder(self):
        for candidate in (self.folder.parent / 'sibling', self.folder.parent.parent):
            with patch.multiple(c, BASE=self.folder.parent / 'unrelated', CANDIDATE_BASE=candidate):
                self.reject()

    def test_candidate_root_cannot_bypass_run_name(self):
        wrong = self.folder.with_name('UnapprovedName')
        self.folder.rename(wrong)
        with patch.object(c, 'CANDIDATE_BASE', self.folder.parent):
            with self.assertRaisesRegex(RuntimeError, 'immediate BlackCatEnding Run'):
                c.load_delivery(wrong)

    def test_generic_blink_name_cannot_replace_exact_gate(self):
        def change(d):
            d['checks'].pop(c.BLINK_GATE); d['checks']['scale_blink_whatever'] = True
        self.mutate('QA/numeric_qa.json', change); self.reject()

    def test_blink_cannot_extend_to_hold(self):
        self.mutate('QA/numeric_qa.json', lambda d: d['source_blink_scale_contract']['allowed_actions'].append(c.CLIPS[1])); self.reject()

    def test_blink_cannot_expand_bone_set(self):
        self.mutate('QA/numeric_qa.json', lambda d: d['source_blink_scale_contract']['original_eyelid_scale_envelope'].update(head={'idle':[1]*3})); self.reject()

    def test_blink_cannot_change_schedule(self):
        self.mutate('QA/numeric_qa.json', lambda d: d['source_blink_scale_contract']['blink_frame_weights'].update({'19': 1.})); self.reject()

    def test_stale_blink_evidence_rejected(self):
        self.mutate('QA/numeric_qa.json', lambda d: d['source_blink_scale_contract'].update(work_blend_sha256='stale')); self.reject()

    def test_failed_scale_measurement_despite_pass_flag(self):
        self.mutate('QA/numeric_qa.json', lambda d: d['report'][c.CLIPS[0]]['scale_expected_error'].update(value=.01)); self.reject()

    def test_roundtrip_zero_samples_rejected(self):
        self.mutate('QA/reimport.json', lambda d: d['results'][0].update(compared_frames=0, compared_bone_samples=0)); self.reject()

    def test_roundtrip_fps_base_rejected(self):
        self.mutate('QA/reimport.json', lambda d: d['results'][0].update(fps_base=1.25)); self.reject()

    def test_missing_leaf_in_last_frame_rejected(self):
        self.mutate('QA/source_animation_matrices.json', lambda d: d[c.CLIPS[1]][-1].pop('fixture_bone_00')); self.reject()

    def test_nonfinite_matrix_rejected(self):
        self.mutate('QA/source_animation_matrices.json', lambda d: d[c.CLIPS[0]][17]['head'][0].__setitem__(0, float('nan'))); self.reject()

    def test_changed_fbx_bytes_rejected(self):
        with (self.folder / 'FBX' / (c.CLIPS[0] + '.fbx')).open('ab') as f: f.write(b'changed')
        self.reject()

    def test_missing_visual_or_failed_process_cannot_accept(self):
        docs = c.load_delivery(self.folder)
        acceptance = {'reviewer': 'codex_review', 'visual_reviewer': 'claude_blender', 'status': 'accepted_for_isolated_import',
            'source_fingerprints': docs['fingerprints'], 'process_exit_codes': dict.fromkeys(('reload','qa','reimport','review'),0),
            'full_motion_reviewed': True, 'unresolved_blockers': [], 'review_method': 'all_temporal_samples',
            'evidence_fingerprints': {str(self.folder / 'QA/reimport.json'): c.sha(self.folder / 'QA/reimport.json')}}
        c.verify_acceptance(acceptance, docs)
        for key, value in [('full_motion_reviewed', False), ('unresolved_blockers', ['foot sliding']), ('evidence_fingerprints', {})]:
            changed = deepcopy(acceptance); changed[key] = value
            with self.subTest(key=key), self.assertRaises(RuntimeError): c.verify_acceptance(changed, docs)
        acceptance['process_exit_codes']['review'] = 1
        with self.assertRaises(RuntimeError): c.verify_acceptance(acceptance, docs)

    def test_empty_importer_fingerprints_cannot_load_seal(self):
        docs = c.load_delivery(self.folder)
        seal = {'schema':2, 'run':'Run_Synthetic', 'destination':'/Game/Cinematics/BlackCatEnding/Run_Synthetic/Animations',
                'source_folder':str(self.folder),'source_fingerprints':docs['fingerprints'],'importer_fingerprints':{}}
        path = self.folder / 'synthetic_seal.json'; path.write_text(json.dumps(seal))
        with self.assertRaisesRegex(RuntimeError,'Empty fingerprint'):
            c.load_seal(path,c.sha(path))


class PoseFixture(unittest.TestCase):
    def setUp(self):
        self.bones = names()
        self.skeleton = object()
        data_model = NS(get_frame_rate=lambda: NS(numerator=30,denominator=1), get_number_of_frames=lambda:45, get_number_of_keys=lambda:46)
        props = {'skeleton':self.skeleton, 'rate_scale':1., 'enable_root_motion':False, 'force_root_lock':False,
                 'data_model_interface':data_model, 'additive_anim_type':'none'}
        self.clip = NS(get_name=lambda:c.CLIPS[0], get_path_name=lambda:'/synthetic', get_play_length=lambda:1.5,
                       get_editor_property=lambda k:props[k])
        self.u = NS(AnimationLibrary=NS(get_animation_track_names=lambda _:self.bones,get_num_keys=lambda _:46),
                    AdditiveAnimationType=NS(AAT_NONE='none'))
        self.frames = [{n: {'local': transform(scale=100 if n=='root' else 1), 'component': transform(-120 if n=='head' else 0,100)}
                        for n in self.bones} for _ in range(46)]
        source = [{n:p.mat(transform(120 if n=='head' else 0)) for n in self.bones} for _ in range(46)]
        self.docs = {'source_animation_matrices':{c.CLIPS[0]:source}, 'source_bones':{n:{'matrix':identity()} for n in self.bones},
            'frame_samples':{c.CLIPS[0]:[{'paws_world_game_cm':{n:[0.,0.,0.] for n in c.PAWS},'head_heading_deg':120.} for _ in range(46)]}}
        self.ref = {'bones':{n:{'component':transform(scale=100)} for n in self.bones},
            'idle_root':transform(scale=100), 'idle_pose':deepcopy(self.frames[0])}

    def audit(self, factor=1):
        with patch.object(p, 'evaluated', side_effect=lambda u,clip,mesh,names,frame,kind:deepcopy(self.frames[frame])):
            return p.audit_clip(self.u,self.clip,None,self.skeleton,self.docs,self.ref,'synthetic',factor)

    def test_exact_all_frames_reflection_and_100_scale(self):
        result = self.audit()
        self.assertTrue(result['passed'], result['metrics'])
        self.assertEqual(len(result['frames']),46)
        self.assertTrue(all(len(f['bones'])==78 for f in result['frames']))

    def test_single_last_leaf_rotation_fails(self):
        self.frames[-1]['fixture_bone_00']['component'] = transform(2,100)
        result = self.audit(); self.assertFalse(result['passed'])
        self.assertEqual(result['metrics']['skin_linear_component_error']['bone'],'fixture_bone_00')
        self.assertEqual(result['metrics']['skin_linear_component_error']['frame'],46)

    def test_lid_local_scale_outside_blink_rejected(self):
        lid = sorted(c.BLINK_BONES)[0]
        self.frames[0][lid]['local']['s'][1] = .8
        self.assertFalse(self.audit()['checks']['non_blink_local_scale_error'])

    def test_blink_scale_still_requires_complete_skin_matrix(self):
        lid = sorted(c.BLINK_BONES)[0]
        self.frames[17][lid]['local']['s'][1] = .1
        self.frames[17][lid]['component']['s'][1] = 10
        result = self.audit()
        self.assertTrue(result['checks']['non_blink_local_scale_error'])
        self.assertFalse(result['checks']['skin_linear_component_error'])
        self.docs['source_animation_matrices'][c.CLIPS[0]][17][lid][1][1] = .1
        self.assertTrue(self.audit()['passed'])

    def test_unit_root_requires_exact100_hypothesis(self):
        for f in self.frames:
            for row in f.values(): row['component']['s'] = [1.]*3
            f['root']['local']['s'] = [1.]*3
        self.assertFalse(self.audit()['passed'])
        self.assertTrue(self.audit(100)['passed'])
        with self.assertRaises(RuntimeError): self.audit(10)

    def test_bad_child_cannot_be_hidden_by_root_hypothesis(self):
        for f in self.frames:
            for row in f.values(): row['component']['s'] = [1.]*3
            f['root']['local']['s'] = [1.]*3
        self.frames[20]['fixture_bone_00']['component']['t'][0] = .01
        self.assertFalse(self.audit(100)['passed'])

    def test_constant_and_quadratic_velocity_pass(self):
        self.assertTrue(p.boundary_metric([[1,0,0]]*3,[[1,0,0]]*3,1e-4,.05)['passed'])
        self.assertTrue(p.boundary_metric([[-5,0,0],[-3,0,0],[-1,0,0]],[[1,0,0],[3,0,0],[5,0,0]],1e-4,.05)['passed'])

    def test_natural78_seams_require_explicit_contract(self):
        rows=[dict(bones=deepcopy(self.frames[0]),head_heading_deg=78.) for _ in range(46)]
        look=dict(frames=rows); hold=deepcopy(look)
        self.assertFalse(p.seam_audit(look,hold)['passed'])
        self.assertTrue(p.seam_audit(look,hold,natural_fixture()['contract'])['passed'])
        hold['frames'][-1]['head_heading_deg']=83.
        self.assertFalse(p.seam_audit(look,hold,natural_fixture()['contract'])['passed'])

    def test_fast_unrelated_bone_cannot_hide_leaf_angular_jump(self):
        incoming = [{'bones':deepcopy(self.frames[0])} for _ in range(4)]
        outgoing = deepcopy(incoming)
        for i, f in enumerate(outgoing):
            f['bones']['fixture_bone_00']['component'] = transform(i,100)
            f['bones']['fixture_bone_01']['component']['t'][0] = 1000*i*i*i
        result = p.velocity_seam(incoming,outgoing)
        self.assertFalse(result['passed'])
        self.assertFalse(result['bones']['fixture_bone_00']['angular_deg_per_frame']['passed'])
        self.assertAlmostEqual(result['bones']['fixture_bone_00']['angular_deg_per_frame']['tolerance'],.002,places=12)

    def test_quaternion_sign_equivalence(self):
        q = transform(120)['q']
        self.assertAlmostEqual(p.qangle(q,[-v for v in q]),0.)
        self.assertEqual(p.angular_step(q,[-v for v in q]),[0.,0.,0.])

    def test_inverse_and_skinning_retain_anisotropic_stretch(self):
        rest = p.mat(transform(37)); rest[0][3] = .2
        stretch = identity(); stretch[1][1] = .1
        pose = p.mul(p.mul(p.mat(transform(19)),stretch),rest)
        delta = p.mul(p.mul(p.mul(p.C,pose),p.inv(rest)),p.CI)
        product = p.mul(delta,p.inv(delta))
        self.assertLess(max(abs(product[i][j]-identity()[i][j]) for i in range(4) for j in range(4)),1e-10)
        self.assertGreater(abs(delta[1][1]-1),.5)


class GuardFixture(unittest.TestCase):
    def test_package_path_traversal_and_object_paths_rejected(self):
        for path in ('/Game/../Elsewhere','/Engine/A','/Game/A.A','/Game/A\\B'):
            with self.subTest(path=path), self.assertRaises(RuntimeError): c.asset_file(path)

    def test_empty_preservation_inventory_rejected(self):
        with self.assertRaises(RuntimeError): c.verify_fingerprints({})

    def test_all_python_syntax_without_bytecode(self):
        for file in Path(__file__).parent.glob('*.py'):
            ast.parse(file.read_text(encoding='utf8'), filename=str(file))

    def test_failed_pose_never_reaches_save_and_cvar_restored(self):
        """Exercise actual import entrypoint orchestration with explicit UE test doubles."""
        with tempfile.TemporaryDirectory(prefix='blackcat_failure_fixture_') as directory:
            output = Path(directory); source = output/'source'; source.write_text('fixture')
            calls = []
            cvar = [1]
            fake_u = NS(UnrealEditorSubsystem=object,
                get_editor_subsystem=lambda _:NS(get_editor_world=lambda:object()),
                SystemLibrary=NS(get_console_variable_int_value=lambda _:cvar[0],
                    execute_console_command=lambda world,command:cvar.__setitem__(0,int(command.rsplit(' ',1)[1]))),
                EditorAssetLibrary=NS(save_loaded_asset=lambda *a,**k:calls.append('SAVE')))
            with patch.dict(sys.modules,{'unreal':fake_u}):
                # The real helper definitions are loaded, but no Unreal app runs.
                sys.modules.pop('ue_common',None); sys.modules.pop('import_candidate',None)
                module = importlib.import_module('import_candidate')
                seal = {'source_fingerprints':{str(source):c.sha(source)},
                    'destination':'/Game/Cinematics/BlackCatEnding/Run_Synthetic/Animations'}
                replacements = dict(context=lambda:output, load_seal=lambda *a:(seal,{'folder':output}),
                    asset_file=lambda _:output/'nonexistent.uasset',registry=lambda _:[],
                    protected_files=lambda:{str(source):c.sha(source)},load_reference=lambda _:(None,None,None,{}),
                    import_one=lambda *a:object(),normalize_if_proven=lambda *a:None,
                    unchanged_reference=lambda *a:None,all_poses=lambda *a:{'passed':False})
                with patch.multiple(module,**replacements), patch.dict('os.environ',{'BLACKCAT_ENDING_SEAL':'synthetic','BLACKCAT_ENDING_SEAL_SHA256':'0'*64}):
                    with self.assertRaises(RuntimeError): module.main()
                report = c.read(output/'blackcat_import_report.json')
                self.assertEqual(calls,[]); self.assertEqual(report['saved_packages'],[])
                self.assertEqual(report['status'],'failed'); self.assertEqual(cvar[0],1)
                self.assertTrue(report['source_files_unchanged'] and report['protected_files_unchanged'])
            sys.modules.pop('ue_common',None); sys.modules.pop('import_candidate',None)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--report', required=True)
    args = parser.parse_args()
    output = Path(args.report)
    if output.exists(): raise RuntimeError('Do not overwrite fixture evidence')
    buffer = io.StringIO()
    result = unittest.TextTestRunner(stream=buffer,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    report = {'kind':'synthetic_python_fixtures_not_asset_validation', 'tests':result.testsRun,
        'failures':len(result.failures),'errors':len(result.errors),'passed':result.wasSuccessful(),
        'python':sys.version, 'output':buffer.getvalue(),
        'importer_fingerprints':{str(f.resolve()):c.sha(f) for f in sorted(Path(__file__).parent.glob('*.py'))}}
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf8') as stream: json.dump(report,stream,indent=2)
    print(buffer.getvalue()); print(json.dumps({k:report[k] for k in ('tests','failures','errors','passed')}))
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__': main()
