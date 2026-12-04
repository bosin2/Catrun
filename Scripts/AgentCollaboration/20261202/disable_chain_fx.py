"""Disable only Stage3's decorative chain sigils, beams and pulsing lights.

Run in a fresh UnrealEditor-Cmd Python commandlet while holding the shared editor
lock. This script saves one Blueprint, never a map. RUN_DIR selects the evidence
directory. A timestamped backup is made before any in-memory changes.
"""
import hashlib
import json
import os
import re
import shutil
import traceback
import uuid
from datetime import datetime
from pathlib import Path

import unreal as u


BP_PATH = '/Game/Environment/Stage3/Polish_20261126/BP_S3Polish_Presenter'
TARGETS = {f'{family}{i}' for family in ('LockSigil', 'LockBeam', 'LockLight') for i in range(3)}
FUNCTIONS = ('SetCustomPrimitiveDataFloat', 'SetIntensity', 'SetLightColor')
INPUT = u.EdGraphPinDirection.EGPD_INPUT
OUTPUT = u.EdGraphPinDirection.EGPD_OUTPUT
COMPONENT_DISCOVERY = []


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def output_dir():
    default = Path(u.Paths.project_saved_dir()) / 'AgentCollaboration/20261202/chain_fx'
    return Path(os.environ.get('RUN_DIR') or os.environ.get('CATRUN_COLLAB_RUN') or str(default)).resolve()


def component_name(component):
    return component.get_name().removesuffix('_GEN_VARIABLE')


def components(bp):
    subsystem = u.get_engine_subsystem(u.SubobjectDataSubsystem)
    library = u.SubobjectDataBlueprintFunctionLibrary
    result = {}
    COMPONENT_DISCOVERY.clear()
    for index, handle in enumerate(subsystem.k2_gather_subobject_data_for_blueprint(bp)):
        data = library.get_data(handle)
        # UE 5.8 deprecates GetObject. Resolve the template for THIS Blueprint,
        # rather than accidentally selecting an inherited instance/template.
        component = library.get_object_for_blueprint(data, bp)
        if component is not None and isinstance(component, u.SceneComponent):
            name = component_name(component)
            owner = library.get_blueprint(data)
            row = {'index': index, 'name': name, 'path': component.get_path_name(),
                   'class': component.get_class().get_path_name(),
                   'outer': component.get_outer().get_path_name(),
                   'data_blueprint': owner.get_path_name() if owner else None}
            COMPONENT_DISCOVERY.append(row)
            if name in result:
                previous = result[name]
                # GatherSubobjectData can expose multiple handles to one UObject.
                # Only identical physical object paths/classes are aliases.
                assert (previous.get_path_name() == row['path']
                        and previous.get_class().get_path_name() == row['class']), (
                    f'distinct component templates share {name}: ' + json.dumps(
                        [item for item in COMPONENT_DISCOVERY if item['name'] == name], ensure_ascii=False))
                row['alias_of_same_object'] = previous.get_path_name()
                continue
            result[name] = component
    assert TARGETS.issubset(result), f'missing components: {sorted(TARGETS - set(result))}'
    assert {'OutsideGround', 'GateLight0', 'GateLight1', 'GateLight2'}.issubset(result)
    return result


def component_state(component):
    state = {}
    for name in ('visible', 'hidden_in_game', 'relative_location', 'relative_rotation', 'relative_scale3d'):
        value = component.get_editor_property(name)
        state[name] = value if isinstance(value, (bool, int, float)) else str(value)
    if isinstance(component, u.LightComponent):
        state['intensity'] = float(component.get_editor_property('intensity'))
        state['light_color'] = str(component.get_editor_property('light_color'))
    return state


def all_component_states(bp):
    return {name: component_state(value) for name, value in sorted(components(bp).items())}


def pins(node, direction=None):
    return [p for p in node.list_all_pins() if direction is None or p.get_pin_direction() == direction]


def pin(node, name, direction=INPUT, required=True):
    found = [p for p in pins(node, direction) if str(p.get_pin_name()) == name]
    assert len(found) <= 1, f'duplicate {name} on {node.get_name()}'
    if required:
        assert found, f'no {name} on {node.get_node_title()}'
    return found[0] if found else None


def compact(value):
    return re.sub(r'\s+', '', str(value))


def graph(bp):
    result = u.BlueprintGraphEditor.get_graph_editor_by_name(bp, u.Name('PresenterTick'))
    assert result, 'PresenterTick graph missing'
    return result


def find_fx_calls(editor):
    """Identify calls by both their operation AND exact component data links."""
    result = []
    coverage = {(target, function): 0 for target in TARGETS
                for function in (('SetIntensity', 'SetLightColor') if target.startswith('LockLight')
                                 else ('SetCustomPrimitiveDataFloat',))}
    for node in editor.list_all_nodes():
        title = compact(node.get_node_title())
        functions = [function for function in FUNCTIONS if function in title]
        if not functions:
            continue
        assert len(functions) == 1
        function = functions[0]
        self_pin = pin(node, 'self', required=False)
        if not self_pin:
            continue
        sources = list(self_pin.list_connected_pins())
        names = {str(source.get_pin_name()) for source in sources}
        selected = names & TARGETS
        if not selected:
            continue
        # Never disable a shared call that also updates an unrelated component.
        assert names == selected, f'shared target call {node.get_name()}: {sorted(names)}'
        for target in selected:
            assert (target, function) in coverage, f'unexpected {function} on {target}'
            coverage[(target, function)] += 1
        pin(node, 'execute')
        pin(node, 'then', OUTPUT)
        result.append((node, function, sorted(selected)))
    assert all(count == 1 for count in coverage.values()), f'FX call coverage mismatch: {coverage}'
    assert len(result) in (9, 10, 11, 12), f'unexpected call count {len(result)}'
    return result


def reachable_exec_nodes(editor):
    nodes = list(editor.list_all_nodes())
    entries = [node for node in nodes if compact(node.get_node_title()) == 'PresenterTick'
               and pin(node, 'execute', required=False) is None
               and pin(node, 'then', OUTPUT, required=False) is not None]
    assert len(entries) == 1, f'expected one function entry, got {len(entries)}'
    pending, visited = list(entries), set()
    while pending:
        node = pending.pop()
        key = node.get_name()
        if key in visited:
            continue
        visited.add(key)
        for output in pins(node, OUTPUT):
            name = str(output.get_pin_name())
            if name in ('then', 'else') or name.startswith('then_'):
                pending.extend(p.get_owning_node() for p in output.list_connected_pins())
    return visited


def bypass(node):
    execute = pin(node, 'execute')
    then = pin(node, 'then', OUTPUT)
    previous = list(execute.list_connected_pins())
    following = list(then.list_connected_pins())
    if not previous:
        assert not following, f'partially isolated FX call {node.get_name()}'
        return False
    assert len(following) == 1, f'expected one successor on {node.get_name()}'
    for source in previous:
        source.break_single_pin_link(execute)
    for destination in following:
        then.break_single_pin_link(destination)
    for source in previous:
        for destination in following:
            assert source.try_create_connection(destination), f'cannot bypass {node.get_name()}'
    assert not execute.list_connected_pins() and not then.list_connected_pins()
    return True


def validate_disabled(bp):
    states = all_component_states(bp)
    for target in sorted(TARGETS):
        assert states[target]['visible'] is False, f'{target} remains visible'
        assert states[target]['hidden_in_game'] is True, f'{target} is not hidden in game'
        if target.startswith('LockLight'):
            assert states[target]['intensity'] == 0.0, f'{target} still emits light'
    calls = find_fx_calls(graph(bp))
    for node, _, _ in calls:
        assert not pin(node, 'execute').list_connected_pins(), f'FX still executes: {node.get_name()}'
        assert not pin(node, 'then', OUTPUT).list_connected_pins()
    return states


def main():
    out = output_dir()
    out.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8]
    report_path = out / f'patch_{run_id}.json'
    report = {'success': False, 'asset': BP_PATH, 'run_id': run_id, 'saved': False,
              'disk_reload_verified': False, 'errors': []}
    try:
        project = Path(u.Paths.project_dir()).resolve()
        source = project / 'Content/Environment/Stage3/Polish_20261126/BP_S3Polish_Presenter.uasset'
        assert source.is_file(), str(source)
        report['sha256_before'] = digest(source)
        bp = u.load_asset(BP_PATH)
        assert bp, BP_PATH
        before = all_component_states(bp)
        editor = graph(bp)
        calls = find_fx_calls(editor)
        reachable_before = reachable_exec_nodes(editor)
        active_fx = {node.get_name() for node, _, _ in calls if node.get_name() in reachable_before}
        report['components_before'] = before
        report['calls'] = [{'node': node.get_name(), 'function': function, 'targets': targets,
                            'reachable_before': node.get_name() in reachable_before}
                           for node, function, targets in calls]
        # The backup is a new unique directory; never overwrite an earlier backup.
        backup = out / 'backups' / run_id
        backup.mkdir(parents=True, exist_ok=False)
        report['backup_files'] = []
        for extension in ('.uasset', '.uexp', '.ubulk'):
            part = source.with_suffix(extension)
            if part.is_file():
                destination = backup / part.name
                shutil.copy2(part, destination)
                assert digest(part) == digest(destination)
                report['backup_files'].append(str(destination))
        # Fail if another writer changed the file before our edit began.
        assert digest(source) == report['sha256_before'], 'asset changed before mutation'
        for name, component in components(bp).items():
            if name not in TARGETS:
                continue
            component.set_editor_property('visible', False)
            component.set_editor_property('hidden_in_game', True)
            if name.startswith('LockLight'):
                component.set_editor_property('intensity', 0.0)
        report['bypassed_calls'] = [node.get_name() for node, _, _ in calls if bypass(node)]
        reachable_after = reachable_exec_nodes(editor)
        assert reachable_after == reachable_before - active_fx, {
            'lost_non_fx': sorted((reachable_before - active_fx) - reachable_after),
            'unexpected_reachable': sorted(reachable_after - (reachable_before - active_fx))}
        after = validate_disabled(bp)
        for name, state in before.items():
            if name not in TARGETS:
                assert after[name] == state, f'protected component changed: {name}'
        report['reachable_exec_before'] = len(reachable_before)
        report['reachable_exec_after'] = len(reachable_after)
        report['protected_components_unchanged'] = sorted(set(before) - TARGETS)
        u.BlueprintEditorLibrary.compile_blueprint(bp)
        status = bp.get_editor_property('status')
        report['compile_status'] = str(status)
        assert status == u.BlueprintStatus.BS_UP_TO_DATE, str(status)
        validate_disabled(bp)
        # Do not silently overwrite concurrent disk writes, even while holding a caller lock.
        assert digest(source) == report['sha256_before'], 'asset changed before save'
        assert u.EditorAssetLibrary.save_loaded_asset(bp, False), 'Blueprint save failed'
        report['saved'] = True
        report['sha256_after'] = digest(source)
        report['components_after'] = all_component_states(bp)
        report['success'] = True
    except Exception:
        report['errors'].append(traceback.format_exc())
    finally:
        report['component_discovery'] = list(COMPONENT_DISCOVERY)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
        print('CHAIN_FX_PATCH', report['success'], str(report_path))
    if not report['success']:
        raise RuntimeError(report['errors'][-1])


if __name__ == '__main__':
    main()
