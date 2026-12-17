"""Blender background regression checks for sectional optimization.

Run with Blender 5.3 and the extension's unpacked wheels on PYTHONPATH:
blender -b --factory-startup --disable-autoexec --python-use-system-env --python-exit-code 1 -P Testing/check_optimization.py
Append -- --corrections to run only the stress, shape and batch regressions.
Append -- --worker to smoke-test the actual multiprocessing path on a mixed deck.
Append -- --generated to use the generated truss even if the local test file exists.
"""
import importlib.util
from itertools import combinations, product
import math
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import Mock, patch

import bmesh
import bpy

if not bpy.app.background:
    raise RuntimeError("Run this script in background mode. It replaces the active scene.")

ROOT = Path(__file__).resolve().parents[1]
TRUSS = ROOT / "Testing/Test_2026_12_13/Fachwerk_klein.blend"
spec = importlib.util.spec_from_file_location("phaenotyp", ROOT / "__init__.py")
pt = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = pt
spec.loader.exec_module(pt)
pt.register()


def solve(models):
    # Run PyNite in this process, without launching a worker pool for each frame.
    pt.basics.feas = {}
    for key, model in models.items():
        model.analyze(check_statics=False, sparse=True)
        pt.basics.feas[key] = model


def drain():
    while pt.basics.jobs:
        function, *args = pt.basics.jobs.pop(0)
        function(*args)


def add_deck(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    base = sorted((v for v in bm.verts if v.co.z < 0),
                  key=lambda v: (round(v.co.x, 3), v.co.y))
    for i in range(0, len(base) - 2, 2):
        bm.faces.new([base[i], base[i+2], base[i+3], base[i+1]])
    bm.to_mesh(mesh)
    bm.free()


def select_all():
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')


def fixture(tmp):
    if TRUSS.exists() and '--generated' not in sys.argv:
        return Path(shutil.copy(TRUSS, tmp))
    # The tester's Blender file is local. Provide a small braced truss on clean checkouts.
    mesh = bpy.context.scene.objects["Cube"].data
    mesh.clear_geometry()
    vertices = list(product(range(5), (-0.5, 0.5), (-0.5, 0.5)))
    edges = [(i, j) for i, j in combinations(range(len(vertices)), 2)
             if math.dist(vertices[i], vertices[j]) <= math.sqrt(2)]
    mesh.from_pydata(vertices, edges, [])
    path = Path(tmp) / 'truss.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    return path


def setup(path, profile, members, quads, deck=False, twist=False):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    scene = bpy.context.scene
    p = scene.phaenotyp
    obj = scene.objects["Cube"]
    mesh = obj.data
    scene.frame_current = scene.frame_start = 1
    scene.frame_end = 2
    p.calculation_type = 'first_order'
    p.type_of_joints = 'fixed_joints'
    p.use_scipy = True
    p.height, p.width, p.wall_thickness = 10, 6, 1
    p.optimization_amount = 5
    p.animation_optimization_type = 'gradient'
    p.optimization_pn = members
    p.optimization_quads = quads
    if profile == 'plate':
        mesh.clear_geometry()
        mesh.from_pydata([(x, y, 0) for x in range(3) for y in range(3)], [],
                         [(i, i+3, i+4, i+1) for i in (0, 1, 3, 4)])
    elif quads != 'none' or deck:
        add_deck(mesh)
    if twist:
        from mathutils import Matrix
        for v in mesh.vertices:
            v.co = Matrix.Rotation(v.co.x * 0.04, 3, 'X') @ v.co
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    pt.operators.set_structure()
    data = scene['<Phaenotyp>']
    assert data['scipy_available']
    bpy.ops.object.mode_set(mode='OBJECT')
    xmin = min(v.co.x for v in mesh.vertices)
    xmax = max(v.co.x for v in mesh.vertices)
    for v in mesh.vertices:
        x, y, z = v.co
        if min(abs(x-xmin), abs(x-xmax)) < 0.001 and (z < 0 or (profile == 'plate' and y != 1)):
            data['supports'][str(v.index)] = [True, True, True, False, False, False]
        elif z > 0 or profile == 'plate':
            data['loads_v'][str(v.index)] = [0., 0., -50. if z > 0 else -5., 0., 0., 0.]
    assert len(data['supports']) == 4
    if profile != 'plate':
        p.profile_type = profile
        if members == 'none' and quads == 'utilization':
            p.member_orientation = 'optimize'
        select_all()
        pt.operators.set_member()
    if mesh.polygons:
        p.thickness = 10
        keys = ('E', 'G', 'nu', 'rho', 'acceptable_sigma', 'acceptable_shear',
                'acceptable_sigmav', 'knick_model')
        concrete = next(row for row in pt.material.library_quads if row[0] == 'concrete_reinf_C25/30')
        pt.material.current_quads.update(zip(keys, concrete[2:]))
        select_all()
        pt.operators.set_quad()
    bpy.ops.object.mode_set(mode='OBJECT')
    return scene, p, data


def check(path, profile, members, quads='none', *, steps=5, mode='gradient',
          deck=False, release=False, twist=False):
    print(f"TEST {profile} {members=} {quads=} {steps=} {mode=} {deck=} {release=} {twist=}", flush=True)
    scene, p, data = setup(path, profile, members, quads, deck, twist)
    if release:
        p.type_of_joints = 'release_moments'
    p.optimization_amount = steps
    p.animation_optimization_type = mode
    if profile == 'plate' and mode == 'gradient':
        scene.frame_current = scene.frame_start = 3
    start = scene.frame_start
    pt.operators.calculate_animation()
    drain()
    end = start + steps if mode == 'gradient' else 2
    assert scene.frame_end == end
    assert bool(data['quads']) == (deck or quads != 'none')
    for i in range(start, end+1):
        key = str(i)
        assert data['done'][key]
        for member in data['members'].values():
            assert math.isfinite(member['utilization'][key])
            assert member['height'][key] > 0
            if members == 'none':
                assert member['height'][key] == member['height_first']
        for quad in data['quads'].values():
            assert math.isfinite(quad['utilization'][key])
            assert quad['thickness'][key] > 0
            if mode != 'gradient' or i == start:
                continue
            prev = str(i-1)
            factor = 1
            if quads == 'utilization':
                factor = abs(quad['utilization'][prev]) ** (1/3)
                if quad['overstress'][prev] and factor <= 1:
                    factor = 1.1
            elif quads == 'approximate':
                factor = 1.1 if quad['overstress'][prev] else 0.9
            expected = max(0.01, min(100., quad['thickness'][prev] * factor))
            assert math.isclose(quad['thickness'][key], expected)
    if members != 'none':
        assert any(m['height'][str(end)] != m['height'][str(start)] for m in data['members'].values())
    print("PASS", profile, members, quads, mode, flush=True)
    return [q['thickness'][str(end)] for q in data['quads'].values()]


def fail(lines, **kwargs):
    raise AssertionError(lines)


def check_steps(path):
    gradient = check(path, 'plate', 'none', 'utilization')
    each = check(path, 'plate', 'none', 'utilization', mode='each_frame')
    _, _, data = setup(path, 'plate', 'none', 'utilization')
    pt.operators.calculate_single_frame()
    drain()
    for _ in range(5):
        pt.operators.quads_utilization_sectional()
        drain()
    manual = [q['thickness']['1'] for q in data['quads'].values()]
    assert len(manual) == 4
    for a, b, c in zip(gradient, each, manual, strict=True):
        assert math.isclose(a, b) and math.isclose(a, c)
    print("PASS matching thicknesses", manual)

    # A missing result must stop the queue before updating any other quad.
    del data['quads']['3']['utilization']['1']
    with patch.object(pt.basics, "popup") as popup:
        pt.operators.quads_utilization_sectional()
        drain()
        popup.assert_called_once()
        assert 'Quad 3' in popup.call_args.kwargs['lines'][0]
        assert manual == [q['thickness']['1'] for q in data['quads'].values()]
        pt.calculation.copy_d_t_from_prev(2)
        assert popup.call_count == 2
        assert all('2' not in q['thickness'] for q in data['quads'].values())
    print("PASS incomplete results")


def check_limits(path):
    _, p, data = setup(path, 'large_steel_hollow', 'lsh', 'none')
    choices = p.bl_rna.properties['optimization_pn'].enum_items
    for label in ('pipes', 'rect'):
        assert choices[label].name == label
        assert 'hollow and solid' in choices[label].description
    pt.operators.calculate_single_frame()
    drain()
    fields = ('height', 'width', 'wall_thickness')
    examples = [
        ((10, 6, 1), 0.125, (50, 23.6, 0.57)),
        ((60, 30, 2), 1.331, (66, 33, 2.2)),
        ((80, 40, 2), 8, (100, 50, 2.5)),
        ((60, 80, 2), 8, (75, 100, 2.5)),
    ]
    members = list(data['members'].values())[:len(examples)]
    for m, (dims, util, _) in zip(members, examples, strict=True):
        for field, value in zip(fields, dims):
            m[field]['1'] = float(value)
        m['utilization']['1'] = util
    pt.calculation.utilization_members_large_steel_hollow()
    for m, (_, _, expected) in zip(members, examples):
        assert all(math.isclose(m[f]['1'], e) for f, e in zip(fields, expected))
    print("PASS steel limits")

    # Check the two menu choices on a mixture of all four profile types.
    for member, profile in zip(members, ('round_hollow', 'round_solid', 'rect_hollow', 'rect_solid')):
        member['profile_type'] = profile
        member['height']['1'] = 10.0
        member['utilization']['1'] = 8.0
    pt.calculation.utilization_members_pipes()
    assert [m['height']['1'] for m in members] == [20, 20, 10, 10]
    # The last steel test left a 100 cm width. Neither dimension may grow.
    pt.calculation.utilization_members_rect()
    assert [m['height']['1'] for m in members] == [20, 20, 20, 10]
    assert members[-1]['width']['1'] == 100
    members[-1]['width']['1'] = 5.
    pt.calculation.utilization_members_rect()
    assert (members[-1]['height']['1'], members[-1]['width']['1']) == (20, 10)
    print("PASS mixed profile groups")


def check_bayes(path, members):
    _, p, data = setup(path, 'rect_hollow', members, 'none')
    obj = data['structure']
    obj.shape_key_add(name="Basis")
    for axis in (1, 2):
        key = obj.shape_key_add(name=f"Axis {axis}")
        for v in key.data:
            if v.co.z > 0:
                v.co[axis] *= 1.15
    p.bm_iterations = 1
    p.fitness_weight = 1
    with patch.object(pt.bm, 'draw_field_png'):
        pt.bm.start()
        drain()
    assert len(data['individuals']) == 3
    for individual in data['individuals'].values():
        assert len(individual['chromosome']) == 2
        assert math.isfinite(individual['fitness']['weighted'])
    print("PASS Bayesian optimization", members)


def check_plate_limits(path):
    scene, p, data = setup(path, 'plate', 'none', 'utilization')
    # The unscaled plate has four 1 m² faces. Isolate gravity from external loads.
    data['loads_v'].clear()
    p.psf_quads = 1.0
    pt.operators.calculate_single_frame()
    drain()
    quads = list(data['quads'].values())
    assert all(q['weight_A']['1'] == q['weight']['1'] == 250 for q in quads)
    assert data['frames']['1']['weight'] == 1000
    model = pt.basics.feas['1']
    loads = [load for node in model.nodes.values() for axis, load, _ in node.NodeLoads if axis == 'FY']
    assert math.isclose(sum(loads), -9.81)
    data['structure'].scale.x = 2
    bpy.context.view_layer.update()
    pt.calculation.prepare_fea_pn(2)
    assert math.isclose(data['frames']['2']['weight'], 2000)
    print("PASS quad mass, scaled mesh and gravity")

    scene.frame_current = 1
    for q, util in zip(quads, (0., 1e-18, 1., 8000.), strict=True):
        q['utilization']['1'] = util
    assert pt.calculation.optimize_quad_thickness("utilization", scene.frame_current)
    assert [q['thickness']['1'] for q in quads] == [0.01, 0.01, 10., 100.]
    quads[0]['overstress']['1'] = False
    quads[-1]['overstress']['1'] = True
    assert pt.calculation.optimize_quad_thickness("overstress", scene.frame_current)
    assert quads[0]['thickness']['1'] == 0.01 and quads[-1]['thickness']['1'] == 100.
    assert not data['done']['1']
    before = [q['thickness']['1'] for q in quads]
    quads[-1]['utilization']['1'] = float('nan')
    with patch.object(pt.basics, "popup") as popup:
        assert not pt.calculation.optimize_quad_thickness("utilization", scene.frame_current)
        popup.assert_called_once()
    assert before == [q['thickness']['1'] for q in quads]
    print("PASS thickness limits and invalid input")


def check_mixed_results(path):
    scene, p, data = setup(path, 'rect_hollow', 'none', 'utilization')
    pt.operators.calculate_single_frame()
    drain()
    m = data['members']['0']
    m['moment_y']['1'] = [1.] * 11
    m['moment_z']['1'] = [1.] * 11
    pt.operators.optimize_members()
    job, *args = pt.basics.jobs.pop(0)
    job(*args)
    assert not data['done']['1']
    assert math.isclose(m['angle']['1'], 45)
    drain()
    assert math.isclose(pt.basics.feas['1'].members['0'].rotation, 45)
    viz = bpy.data.objects["<Phaenotyp>members_" + data['scene_id']]
    weight = viz.vertex_groups['angle'].weight(m['mesh_vertex_ids'][0])
    # Edge 0 is vertical in the generated truss. Its unrotated curve and
    # PyNite axes differ by 90 degrees, unlike the supplied truss.
    ends = [data['structure'].data.vertices[m[f'vertex_{i}_id']].co for i in (0, 1)]
    vertical = (ends[0] - ends[1]).xy.length < 1e-8
    expected = 45 if vertical else 315
    assert math.isclose(weight * 1000, expected, abs_tol=0.0001), (ends, weight)
    print("PASS rotation in degrees in solver and Geometry Nodes")

    # Simulate interruption while overwriting an already computed frame.
    scene.frame_end = 3
    for i in (2, 3):
        scene.frame_current = i
        pt.operators.calculate_single_frame()
        drain()
    pt.calculation.copy_d_t_from_prev(2)
    assert not data['done']['2']
    for q in data['quads'].values():
        for field in ('thickness', 'utilization', 'overstress'):
            assert q[field]['2'] == q[field]['1']
    with tempfile.TemporaryDirectory() as output:
        for generate, page in [(pt.report.report_quads, 'thickness'), (pt.report.report_frames, 'height')]:
            assert generate(output)
            html = (Path(output) / (page + '.html')).read_text()
            header = html.split('</tr>', 1)[0]
            assert '>001</td>' in header and '>003</td>' in header and '>002</td>' not in header
        del data['quads']['0']['overstress']['3']
        assert pt.report.report_quads(output)
        assert '>003</td>' not in (Path(output) / 'thickness.html').read_text().split('</tr>', 1)[0]
        with patch.object(pt.basics, 'popup') as popup:
            assert not pt.report.report_quads(output, 2, 3)
            popup.assert_called_once()
        data['quads']['0']['overstress']['3'] = False
    print("PASS interrupted and non-contiguous frame reports")

    p.forces_pn = 'sigma'
    for member in data['members'].values():
        for key in ('1', '2', '3'):
            member[p.forces_pn][key] = [1.] * 11
    for q in data['quads'].values():
        for key in ('1', '2', '3'):
            q[p.forces_quads + '_1'][key] = 0.
            q[p.forces_quads + '_2'][key] = -2.
    m[p.forces_pn]['2'] = [1000.] * 11
    m[p.forces_pn]['3'] = [-30.] * 11
    q[p.forces_quads + '_1']['2'] = 1000.
    q[p.forces_quads + '_2']['3'] = -20.
    pt.operators.get_boundaries()
    assert p.viz_boundaries_members == 30 and p.viz_boundaries_quads == 20
    scene.frame_start = 3
    pt.operators.get_boundaries()
    assert p.viz_boundaries_members == 30 and p.viz_boundaries_quads == 20
    p.forces_pn = 'utilization'
    for member in data['members'].values():
        member['utilization']['3'] = 1.0
    m['utilization']['3'] = 0.
    pt.operators.get_boundaries()
    assert p.viz_boundaries_members == 1
    print("PASS color limits, both sides, last frame and single frame")

    scene.frame_current = 0
    pt.operators.calculate_single_frame()
    drain()
    mass = sum(m['weight']['0'] for m in data['members'].values())
    mass += sum(q['area']['0'] * 250 for q in data['quads'].values())
    assert math.isclose(data['frames']['0']['weight'], mass)
    data['individuals']['0'] = {'fitness': {}}
    pt.calculation.calculate_fitness(0)
    assert math.isclose(data['individuals']['0']['fitness']['weight'], mass)
    print("PASS mixed model mass and fitness")


def check_steel_warning(path):
    _, _, data = setup(path, 'large_steel_hollow', 'lsh', 'none')
    for member in data['members'].values():
        member['height']['1'] = 100.
        member['width']['1'] = 50.
        member['wall_thickness']['1'] = 2.
    for load in data['loads_v'].values():
        load[2] = -50000.
    pt.operators.calculate_single_frame()
    drain()
    flagged = set(data['frames']['1']['lsh_at_limit'])
    assert flagged
    assert flagged == {int(idx) for idx, m in data['members'].items()
                       if m['overstress']['1'] or m['utilization']['1'] > 1}
    layout = Mock()
    pt.panel.text(layout)
    warning = layout.box.return_value.column.return_value
    assert warning.alert is True
    warning.label.assert_any_call(text="Overloaded at 100 cm", icon='ERROR')
    for member in data['members'].values():
        member['height']['1'] = 90.
    pt.operators.calculate_single_frame()
    drain()
    assert 'lsh_at_limit' not in data['frames']['1']
    print("PASS warning only for overloaded steel at the size limit")


def cantilever(path, profile):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    s = bpy.context.scene
    p = s.phaenotyp
    p.calculation_type, p.type_of_joints = 'first_order', 'fixed_joints'
    p.use_scipy = True
    s.frame_current = s.frame_start = 1
    p.psf_loads = p.psf_members = 1.
    obj = s.objects['Cube']
    obj.data.clear_geometry()
    obj.data.from_pydata([(0., 0., 0.), (2., 0., 0.)], [(0, 1)], [])
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    pt.operators.set_structure()
    data = s['<Phaenotyp>']
    bpy.ops.object.mode_set(mode='OBJECT')
    data['supports']['0'] = [True] * 6
    p.profile_type = profile
    p.height, p.width, p.wall_thickness = 20, 5, 1
    p.member_orientation = 'optimize'
    p.optimization_pn = p.optimization_quads = 'none'
    select_all()
    pt.operators.set_member()
    bpy.ops.object.mode_set(mode='OBJECT')
    m = data['members']['0']
    return s, p, data, obj, m


def check_rotation(path, profile):
    import numpy as np
    s, p, data, obj, m = cantilever(path, profile)
    viz = bpy.data.objects['<Phaenotyp>members_' + data['scene_id']]

    def measure():
        bpy.context.view_layer.update()
        mesh = viz.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        # Second principal direction of the undeformed mesh is the
        # 20 cm section axis. Compare it to PyNite's local Y in Blender.
        coords = np.array([tuple(v.co) for v in mesh.vertices])
        axis = np.linalg.eigh(np.cov(coords.T))[1][:, -2]
        model = pt.basics.feas['1']
        expected = model.members['0'].T()[1, [0, 2, 1]]
        assert abs(axis @ expected) > .999999, (axis, expected)
        angle = model.members['0'].rotation
        tip = model.nodes['1']
        displacement = math.hypot(tip.DY['Combo 1'], tip.DZ['Combo 1']) * 10
        return angle, displacement

    for y, z, start in [(0, -20, 0), (0, 20, 30), (20, 0, 0), (-20, 0, 90),
                        (20, -20, 30), (-20, -20, 0), (0, -20, 90)]:
        data['loads_v']['1'] = [0., float(y), float(z), 0., 0., 0.]
        m['angle']['1'] = float(start)
        pt.operators.calculate_single_frame()
        drain()
        p.viz_deflection = 100.
        before = measure()
        pt.operators.optimize_members()
        drain()
        after = measure()
        print('BEAM', profile, y, z, start, before, after, flush=True)
        assert after[1] <= before[1] + .01
        assert after[1] < (24 if y and z else 16)
        pt.operators.optimize_members()
        drain()
        assert abs(math.remainder(measure()[0] - after[0], 180)) < 1e-5
    p.animation_optimization_type = 'gradient'
    p.optimization_amount = 2
    m['angle']['1'] = 90.
    pt.operators.calculate_animation()
    drain()
    assert abs(m['angle']['2']) < 1e-6 and abs(m['angle']['3']) < 1e-6
    s.frame_current = 1
    for end in [(-2, 0, 0), (2, 2, 2), (0, 0, 2), (0, 0, -2)]:
        obj.data.vertices[1].co = end
        obj.data.update()
        m['angle']['1'] = 33.
        pt.operators.calculate_single_frame()
        drain()
        measure()
    print('PASS cantilever rotation and deflection', profile, flush=True)


def check_materials_and_loads(path):
    scene, p, data = setup(path, 'plate', 'none', 'none')
    data['loads_v'].clear()
    p.psf_loads = 1.5
    q = data['quads']['1']
    q['E'], q['nu'], q['rho'] = 21000., .32, 7.85
    obj = data['structure']
    pt.basics.models = {}

    def prepare(load):
        data['loads_f']['0'] = load
        bpy.context.view_layer.update()
        pt.calculation.prepare_fea_pn(1)
        return pt.basics.models['1']

    def resultant(load):
        model = prepare(load)
        return [sum(v for n in model.nodes.values() for a, v, _ in n.NodeLoads if a == axis)
                for axis in ['FX', 'FY', 'FZ']]

    model = prepare([0., 0., 0.])
    assert model.quads['0'].E == model.quads['2'].E == 3100
    assert model.quads['1'].E == 21000 and math.isclose(model.quads['1'].nu, .32)
    assert q['weight_A']['1'] == 785
    for scale, angle in [(1., 0.), (2., 0.), (2., math.pi / 3)]:
        obj.scale.x = scale
        obj.rotation_euler.x = angle
        gravity = resultant([0., 0., 0.])
        c, s = math.cos(angle), math.sin(angle)
        for i, expected in enumerate([(0, c, -s), (0, c, 0), (0, 1, 0)]):
            load = [0., 0., 0.]
            load[i] = -1.
            actual = resultant(load)
            for value, base, factor in zip(actual, gravity, expected):
                assert math.isclose(value - base, -1.5 * factor * scale, abs_tol=1e-5), (actual, gravity, expected)
    print("PASS independent plate materials and transformed face loads", flush=True)

    # A loaded face without plate elements distributes its force to edge members.
    scene, p, data = setup(path, 'rect_solid', 'none', 'none', deck=True)
    data['quads'].clear()
    data['structure'].scale.x = 2.
    p.psf_loads = 1.5
    def line_sum(load):
        model = prepare(load)
        return sum(m.L() * w for m in model.members.values()
                   for axis, w, *_ in m.DistLoads if axis == 'FY')
    net = line_sum([0., 0., -1.]) - line_sum([0., 0., 0.])
    area = data['structure'].data.polygons[0].area * 2
    assert math.isclose(net, -1.5 * area, rel_tol=1e-5), (net, area)
    print("PASS face load distributed over beam edges", flush=True)


def check_load_directions(path):
    import numpy as np

    def reactions():
        pt.basics.models = {}
        bpy.context.view_layer.update()
        pt.calculation.prepare_fea_pn(1)
        model = pt.basics.models['1']
        model.analyze(check_statics=False, sparse=True)
        # Solver Y is Blender Z. Sum reactions in Blender's world coordinates.
        return np.array([sum(getattr(n, 'RxnF' + axis)['Combo 1'] for n in model.nodes.values())
                         for axis in 'XZY'])

    scene, p, data = setup(path, 'rect_solid', 'none', 'none', deck=True)
    obj = data['structure']
    obj.rotation_euler.x = math.radians(30)
    p.psf_loads = 1.
    data['loads_v'].clear()
    ends = obj.data.edges[0].vertices
    length = (obj.data.vertices[ends[0]].co - obj.data.vertices[ends[1]].co).length
    area = obj.data.polygons[0].area
    projected = area * math.cos(obj.rotation_euler.x)
    for plates in (True, False):
        if not plates:
            data['quads'].clear()
        for angle in (0., 37., 90.):
            for m in data['members'].values():
                m['angle']['1'] = angle
            data['loads_e'].clear()
            data['loads_f'].clear()
            gravity = reactions()
            data['loads_e']['0'] = [0., 0., -10., 0., 0., 0.]
            line = reactions() - gravity
            data['loads_e'].clear()
            data['loads_f']['0'] = [0., -10., 0.]
            snow = reactions() - gravity
            data['loads_f']['0'] = [0., 0., -10.]
            vertical = reactions() - gravity
            for actual, expected in [(line, length), (snow, projected), (vertical, area)]:
                np.testing.assert_allclose(actual, [0., 0., 10 * expected], atol=1e-5, rtol=1e-5)
    print("PASS global Z line and surface loads under profile rotation", flush=True)


def check_run_isolation(path):
    import random
    scene, p, data = setup(path, 'plate', 'none', 'utilization')
    obj = data['structure']
    obj.shape_key_add(name="Basis")

    def add_axis(axis):
        key = obj.shape_key_add(name=f'Axis {axis}')
        for v in key.data:
            v.co[axis] *= 1.5

    add_axis(0)
    p.fitness_weight = 1
    p.optimization_amount = 1

    def brute_force():
        pt.bf.start()
        drain()
        assert pt.basics.fitness_ready(data)
        return [data['frames'][str(i)]['weight'] for i in range(11)]

    first = brute_force()
    second = brute_force()
    assert all(math.isclose(a, b) for a, b in zip(first, second, strict=True))
    print("PASS repeatable brute-force weights", flush=True)

    add_axis(1)
    p.generation_size, p.generation_amount, p.elitism = 6, 1, 1
    random.seed(60)
    pt.ga.start()
    drain()
    assert pt.basics.fitness_ready(data)
    with tempfile.TemporaryDirectory() as output:
        page = Path(output) / 'index.html'
        pt.report.report_tree(output + '/')
        tree = page.read_text()
        assert tree.count('class="individual_bg"') == 12
        pt.report.report_tree(output + '/')
        assert page.read_text() == tree
    print("PASS repeatable generation tree export", flush=True)
    assert scene.frame_start == 0
    assert scene.frame_end == max(map(int, data['individuals'].keys())) == 10
    for frame in (0, scene.frame_end, scene.frame_end + 1):
        scene.frame_current = frame
        pt.update_post(scene)
    scene.frame_current = 1
    pt.operators.calculate_single_frame()
    drain()
    assert not pt.basics.fitness_ready(data)
    print("PASS last GA frame and missing chromosome", flush=True)


def check_saved_results(path):
    scene, p, data = setup(path, 'plate', 'none', 'utilization')
    p.optimization_amount = 5
    pt.operators.calculate_animation()
    drain()
    assert scene.frame_end == 6
    p.optimization_amount = 1
    pt.operators.calculate_animation()
    drain()
    assert scene.frame_end == 2
    with tempfile.TemporaryDirectory() as output:
        page = Path(output) / 'weight.html'
        assert pt.report.report_quads(output)
        header = page.read_text().split('</tr>', 1)[0]
        assert '>002</td>' in header and '>003</td>' not in header
        print("PASS report restricted to new timeline", flush=True)

        # Simulate the old file format in a copy and reload via the actual handler.
        del data['process']['results_version']
        data['frames']['1']['weight'] = 100.
        legacy = str(Path(output) / 'legacy.blend')
        bpy.ops.wm.save_as_mainfile(filepath=legacy)
        bpy.ops.wm.open_mainfile(filepath=legacy, use_scripts=False)
        scene = bpy.context.scene
        data = scene['<Phaenotyp>']
        assert not any(data['done'].values())
        assert data['frames']['1']['weight'] == 100.
        scene.frame_current = 2
        pt.operators.calculate_single_frame()
        drain()
        assert pt.report.report_quads(output)
        header = page.read_text().split('</tr>', 1)[0]
        assert '>001</td>' not in header and '>002</td>' in header
        bpy.ops.wm.save_as_mainfile(filepath=legacy)
        bpy.ops.wm.open_mainfile(filepath=legacy, use_scripts=False)
        scene = bpy.context.scene
        data = scene['<Phaenotyp>']
        assert data['done']['2'] and not data['done']['1']
        print("PASS incompatible results excluded across save/load", flush=True)

        pt.calculation.copy_d_t_from_prev(3)
        pt.calculation.sectional_optimization(3)
        assert not pt.basics.frame_done(data, 3)
        bpy.ops.wm.stop_jobs()
        timer = Mock()
        result = pt.phaenotyp_jobs.modal(timer, bpy.context, Mock(type='TIMER'))
        timer.cancel.assert_called_once()
        assert result == {'CANCELLED'} and not data['done']['3']
        print("PASS stop between optimization and solve", flush=True)


def check_report_colors(path):
    import re
    for palette in (pt.geometry.rainbow, pt.geometry.red_blue):
        for force, channel in ((-1., 2), (1., 0)):
            normal = palette(force, False, 1., .5)[:3]
            warning = palette(force, True, 1., .5)[:3]
            assert normal[channel] == 1. and .6 <= warning[channel] <= .75
            assert warning[2-channel] < .01
            assert pt.report._report_ink(warning) == "white"
    assert pt.report._report_ink(pt.geometry.rainbow(0., True, 1., .5)[:3]) == "black"
    scene, p, data = setup(path, 'rect_solid', 'none', 'none', deck=True)
    scene.frame_end = 3
    pt.operators.calculate_animation()
    drain()
    for elements in (data['members'], data['quads']):
        for item in elements.values():
            for i, u in enumerate((.8, 1., 1.2), start=1):
                item['utilization'][str(i)] = u
                item['overstress'][str(i)] = u > 1
    p.forces_pn = 'utilization'
    pt.operators.get_boundaries()
    viz = bpy.data.objects['<Phaenotyp>members_' + data['scene_id']]
    expected = []
    for frame in (1, 2, 3):
        scene.frame_current = frame
        pt.geometry.update_geometry_post()
        color = viz.data.attributes['force'].data[0].color
        expected.append(tuple(int(value * 255) for value in color[:3]))
    assert [rgb.index(max(rgb)) for rgb in expected] == [2, 1, 0]
    with tempfile.TemporaryDirectory() as output:
        assert pt.report.report_members(output, 1)
        for generate in (pt.report.report_frames, pt.report.report_quads):
            assert generate(output)
            html = (Path(output) / 'utilization.html').read_text()
            colors = re.findall(r'bgcolor="#([0-9a-f]{6})"', html)
            assert len(colors) >= 3
            for value, rgb in zip(colors[:3], expected, strict=True):
                assert all(abs(a - b) <= 1 for a, b in zip(bytes.fromhex(value), rgb))
    print("PASS shared viewport and report colors", flush=True)


    scene.frame_current = 1
    p.viz_boundaries_members = p.viz_boundaries_quads = 0.
    assert p.viz_boundaries_members > 0 and p.viz_boundaries_quads > 0
    assert pt.geometry.rainbow(0., False, 0., .5) == pt.geometry.rainbow(0., False, .001, .5)
    assert pt.geometry.rainbow(.1, False, -1., .5) == pt.geometry.rainbow(.1, False, 1., .5)
    for quad in data['quads'].values():
        quad['s_x_1']['1'], quad['s_x_2']['1'] = .2, -.4
        quad['overstress']['1'] = False
    for member in data['members'].values():
        member['sigma']['1'] = [.2] * 11
    p.forces_quads = 's_x'
    p.viz_boundaries_members = 2.
    p.viz_boundaries_quads = 4.
    plates = bpy.data.objects['<Phaenotyp>quads_' + data['scene_id']]

    def compare(page, mesh, attribute):
        html = (Path(output) / (page + '.html')).read_text()
        rgb = bytes.fromhex(re.search(r'bgcolor="#([0-9a-f]{6})"', html).group(1))
        color = mesh.data.attributes[attribute].data[0].color[:3]
        assert all(abs(a - int(b * 255)) <= 1 for a, b in zip(rgb, color, strict=True)), (page, rgb, color)

    with tempfile.TemporaryDirectory() as output:
        assert pt.report.report_frames(output)
        compare('utilization', viz, 'force')
        assert pt.report.report_quads(output)
        compare('s_x_1', plates, 'force_1')
        compare('s_x_2', plates, 'force_2')
        p.forces_pn = 'sigma'
        p.viz_boundaries_members = 3.
        assert pt.report.report_members(output, 1)
        compare('sigma', viz, 'force')
        pt.operators.get_boundaries()
        assert pt.report.report_quads(output)
        compare('s_x_1', plates, 'force_1')
        compare('s_x_2', plates, 'force_2')
    print("PASS manual and automatic limits for members and both plate sides", flush=True)


def solve_frame(scene, frame):
    scene.frame_current = frame
    bpy.context.view_layer.update()
    pt.operators.calculate_single_frame()
    drain()


def check_buckling(path):
    import re
    scene, p, data = setup(path, 'round_solid', 'none', 'none')
    obj = data['structure']
    obj.data.clear_geometry()
    obj.data.from_pydata([(0., 0., 0.), (4., 0., 0.)], [(0, 1)], [])
    for field in ('members', 'supports', 'loads_v', 'nodes'):
        data[field].clear()
    data['supports']['0'] = [True] * 6
    p.psf_loads = 1
    p.forces_pn = 'utilization'
    select_all()
    pt.operators.set_member()
    bpy.ops.object.mode_set(mode='OBJECT')
    m = data['members']['0']
    m['rho'] = 0.
    m['acceptable_sigma'] = 24.5
    m['knick_model'] = pt.material.kn355
    levels = []
    for frame, load in enumerate((300., 1350., -1350.), 1):
        key = str(frame)
        data['loads_v']['1'] = [-load, 0., 0., 0., 0., 0.]
        solve_frame(scene, frame)
        assert math.isclose(m['ir_y'][key], 2.5) and math.isclose(m['ir_z'][key], 2.5)
        assert m['lamda'][key] == (80. if load > 0 else None)
        assert bool(m['overstress'][key]) == (frame == 2)
        assert (m['utilization'][key] > 1.05) == (frame == 2)
        assert data['frames'][key]['cantilever'] == 4.
        viz = bpy.data.objects['<Phaenotyp>members_' + data['scene_id']]
        levels.append(max(viz.data.attributes['force'].data[0].color[:3]))
    assert all(math.isclose(x, y, abs_tol=.005) for x, y in zip(levels, (1., pt.geometry.OVERSTRESS_BRIGHTNESS, 1.)))
    with tempfile.TemporaryDirectory() as output:
        pt.report.report_frames(output, 1, 3)
        html = (Path(output) / 'utilization.html').read_text()
        colors = re.findall(r'bgcolor="#([0-9a-f]{6})"', html)
        assert [max(bytes.fromhex(c)) for c in colors] == [255, int(255 * pt.geometry.OVERSTRESS_BRIGHTNESS), 255]
        length = (Path(output) / 'length.html').read_text()
        assert 'all values in unit: m<br>' in length and '4.000' in length
    print('PASS buckling, actual warning colors, cantilever and report length', flush=True)

    for profile in ('round_hollow', 'round_solid', 'rect_hollow', 'large_steel_hollow',
                    'rect_solid', 'standard_profile'):
        p.profile_type = profile
        p.height, p.width, p.wall_thickness = 20., 12., 1.
        select_all()
        pt.operators.set_member()
        bpy.ops.object.mode_set(mode='OBJECT')
        m = data['members']['0']
        m['rho'] = 0.
        data['loads_v']['1'] = [0., 0., 0., 1., 0., 0.]
        solve_frame(scene, 1)
        if profile.startswith('round'):
            inner = 18. if profile == 'round_hollow' else 0.
            expected_j = math.pi * (20.**4 - inner**4) / 32
            expected_tau = 10 / expected_j
        elif profile == 'rect_solid':
            # Swapping the two dimensions must leave torsion invariant.
            expected_j = m['J']['1']
            expected_tau = m['max_tau_torsion']['1']
            m['height_first'], m['width_first'] = 12., 20.
            solve_frame(scene, 2)
            assert math.isclose(m['J']['2'], expected_j)
            assert math.isclose(m['max_tau_torsion']['2'], expected_tau)
        elif profile == 'standard_profile':
            row = next(item for item in pt.material.profiles if item[0] == m['profile']['1'])
            expected_j = row[10]
            expected_tau = max(row[4], row[5]) / (10 * row[10])
        else:
            web = .33 if profile == 'large_steel_hollow' else 1.
            area = 19. * (12. - web)
            expected_j = 4 * area**2 / (38 / web + 2 * (12. - web))
            expected_tau = 1. / (2 * area * web)
        assert math.isclose(m['J']['1'], expected_j)
        assert math.isclose(pt.material.current['J'], expected_j)
        assert math.isclose(m['max_tau_torsion']['1'], expected_tau)
    print('PASS torsion across all six profile groups', flush=True)

    p.profile_type = 'round_hollow'
    p.height = 10.
    obj.data.vertices[1].co.x = .2
    select_all()
    pt.operators.set_member()
    bpy.ops.object.mode_set(mode='OBJECT')
    data['loads_v']['1'] = [0., 0., -.001, 0., 0., 0.]
    p.optimization_pn = 'pipes'
    p.optimization_amount = 2
    pt.operators.calculate_animation()
    drain()
    m = data['members']['0']
    for k in ('1', '2', '3'):
        assert m['height'][k] > 2 * m['wall_thickness'][k] > 0
        assert m['A'][k] > 0 and m['weight'][k] > 0
    print('PASS lightly loaded tube remains hollow with positive mass', flush=True)


def check_membrane(path):
    scene, p, data = setup(path, 'plate', 'none', 'none')
    data['loads_v'].clear()
    p.psf_loads = 1.
    vertices = data['structure'].data.vertices
    for v in vertices:
        data['supports'][str(v.index)] = [v.co.x == 0, v.co.y == 0, True, False, False, False]
    for i, (thickness, force) in enumerate(((10., 10.), (20., 10.), (10., -50.), (10., -300.)), 1):
        k = str(i)
        for v in vertices:
            if v.co.x == 2:
                data['loads_v'][str(v.index)] = [force * (1, 2, 1)[v.index % 3], 0., 0., 0., 0., 0.]
        for q in data['quads'].values():
            q['thickness'][k] = thickness
            q['rho'] = 0.
        solve_frame(scene, i)
        for q in data['quads'].values():
            stress = 4 * force / (200 * thickness)
            assert math.isclose(q['membrane_x'][k], stress * thickness)
            assert math.isclose(q['s_x_1'][k], stress)
            assert math.isclose(q['s_x_2'][k], stress)
            assert math.isclose(q['sigmav'][k], abs(stress))
            assert bool(q['overstress'][k]) == (i == 4)
            assert (q['lamda'][k] is None) == (force > 0)
        if force < 0:
            pt.calculation.optimize_quad_thickness("overstress", scene.frame_current)
            assert q['thickness'][k] == (11. if i == 4 else 9.)
    for q in data['quads'].values():
        q['acceptable_sigmav'] = .1
    solve_frame(scene, 5)
    for q in data['quads'].values():
        assert q['overstress']['5'] and math.isclose(q['utilization']['5'], q['sigmav']['5'] / .1)
    print('PASS membrane stress, buckling and thickness direction', flush=True)


def check_shape_objectives(path):
    scene, p, data = setup(path, 'rect_solid', 'none', 'none', deck=True)
    p.fitness_average_strain_energy = 0.
    p.fitness_deflection_members = p.fitness_deflection_quads = 1.
    for i in (0, 1):
        data['structure'].location.z += i * 10
        solve_frame(scene, i)
        data['individuals'][str(i)] = {'fitness': {}}
        pt.calculation.calculate_fitness(i)
        if i == 0:
            pt.calculation.set_basis_fitness()
    a, b = [v['fitness'] for v in data['individuals'].values()]
    for field in ('rise', 'deflection_members', 'deflection_quads', 'weighted'):
        assert math.isclose(a[field], b[field], rel_tol=1e-4), (field, a[field], b[field])
    print('PASS translated truss and plate fitness', flush=True)

    scene, p, data = setup(path, 'plate', 'none', 'none')
    obj = data['structure']
    obj.shape_key_add(name='Basis')
    for axis in (0, 1):
        key = obj.shape_key_add(name=str(axis), from_mix=False)
        key.value = .4
        if not axis:
            for v in key.data:
                v.co.x *= 1.5
    p.fitness_average_strain_energy, p.fitness_weight = 1., 0.
    with patch.object(pt.basics, "popup") as popup:
        pt.gd.start()
        popup.assert_called_once()
        assert not pt.basics.jobs
    p.fitness_weight = 1.
    p.gd_abort = .1
    p.gd_delta = .1
    pt.gd.start()
    drain()
    people = data['individuals']
    assert math.isclose(people['1']['fitness']['weighted'], 1.)
    assert math.isclose(people['3']['fitness']['weighted'], 1.)
    for i, values in ((2, (.5, .4)), (3, (.4, .5))):
        assert all(math.isclose(x, y, abs_tol=1e-6) for x, y in zip(people[str(i)]['chromosome'], values))
    last = people[str(scene.frame_end)]['chromosome']
    assert last[0] < .4 and math.isclose(last[1], .4, abs_tol=1e-6)
    assert pt.basics.fitness_ready(data)
    with patch.object(pt.basics, "log_exception") as errors:
        pt.nn.start()
        errors.assert_not_called()
        assert data['results']['average_strain_energy'] == 0.
    print('PASS independent probes, combined GD step, fitness and zero targets', flush=True)

    # A finite difference on one axis must not change the other one.
    pt.basics.chromosome_current = [.5, .5]
    pt.basics.fitness = 1.
    pt.basics.abort = 0.
    pt.basics.delta = .1
    pt.basics.learning_rate = .1
    pt.gd.create_variations(4)
    people['5']['fitness']['weighted'] = .9
    people['6']['fitness']['weighted'] = .8
    pt.gd.get_next_step([5, 7])
    assert all(math.isclose(x, y) for x, y in zip(pt.basics.chromosome_current, [.6, .7]))
    pt.basics.chromosome_current = [1., .5]
    pt.gd.create_variations(6)
    assert math.isclose(people['7']['chromosome'][0], .9)
    assert list(people['8']['chromosome']) == [1., .6]
    print('PASS combined two-axis update and upper bound', flush=True)


def check_batches_and_settings(path):
    scene, p, data = setup(path, 'plate', 'none', 'utilization')
    calls = []
    def traced(models):
        calls.append(tuple(models))
        solve(models)
    with patch.object(pt.calculation, 'run_mp', traced):
        pt.operators.calculate_animation()
        drain()
    assert calls == [(str(i),) for i in range(1, 7)]
    assert all(data['done'][str(i)] for i in range(1, 7))
    assert not pt.basics.models
    assert {item.identifier: item.value for item in p.bl_rna.properties['calculation_type'].enum_items} == {
        '-': 0, 'geometrical': 1, 'first_order': 2, 'first_order_linear': 3, 'second_order': 4}
    data['panel_state']['supports'] = True
    p.material_quads = 'custom'
    pt.panel._draw_fitness(Mock(), p, data)
    pt.panel.quads(Mock())
    assert len(pt.material.current_quads['knick_model']) == 25
    print('PASS six separate batches, stable solver numbers and custom quads', flush=True)

    scene, p, data = setup(path, 'rect_solid', 'none', 'none')
    p.calculation_type = 'first_order_linear'
    bpy.ops.wm.confirm_supports()
    data['panel_state']['supports'] = True
    layout = Mock()
    pt.panel.members(layout)
    assert layout.box.return_value.row.return_value.enabled is False
    data['members']['0']['member_type'] = 'tension_only'
    with patch.object(pt.basics, "popup") as popup:
        solve_frame(scene, 1)
        popup.assert_called_once()
        assert not pt.basics.frame_done(data, 1)
    print('PASS incompatible member type blocked before linear solve', flush=True)
    data['loads_v']['1'] = [1., 2., 3.]
    data['loads_e']['0'] = [4., 5., 6.]
    pt.check_saved_results(None)
    assert list(data['loads_v']['1']) == [1., 2., 3., 0., 0., 0.]
    assert list(data['loads_e']['0']) == [4., 5., 6., 0., 0., 0.]
    assert p.calculation_type == 'first_order_linear'
    print('PASS legacy load components preserved', flush=True)


def check_member_interactions(path):
    s, p, data, obj, m = cantilever(path, 'rect_solid')
    m['rho'] = 0.
    for axis, field in enumerate(('torque', 'moment_y', 'moment_z')):
        for sign in (-1, 1):
            load = [0.] * 6
            load[axis+3] = sign * 200.
            if axis == 1:
                load[2] = -1.
            elif axis == 2:
                load[1] = 1.
            data['loads_v']['1'] = load
            solve_frame(s, 1)
            expected = (sign * 200., (1+sign)*200., -(1+sign)*200.)[axis]
            assert math.isclose(m[field]['1'][0], expected, abs_tol=1e-8), (axis, sign, list(m[field]['1']))
    print('PASS signed nodal moments and 200 cm lever arms', flush=True)

    data['loads_v']['1'] = [0., 5., 0., 0., 0., 0.]
    for mode in ('none', 'pipes', 'rect', 'all'):
        p.optimization_pn = mode
        m['angle']['1'] = 0.
        solve_frame(s, 1)
        pt.operators.optimize_members()
        s.frame_current = 2
        drain()
        assert math.isclose(m['angle']['1'], 90.) and '2' not in m['height']
    m['orientation'] = 'z_up'
    m['angle']['1'] = 17.
    solve_frame(s, 1)
    pt.operators.optimize_members()
    drain()
    assert m['angle']['1'] == 17.
    print('PASS rotation follows member assignment in all sizing modes and stays on target frame', flush=True)

    s, p, data, obj, m = cantilever(path, 'round_hollow')
    m['height']['1'] = m['width']['1'] = 4.
    m['wall_thickness']['1'] = .4
    data['loads_v']['1'] = [0., 0., 0., 200., 0., 0.]
    p.optimization_pn = 'pipes'
    p.optimization_amount = 2
    p.animation_optimization_type = 'gradient'
    pt.operators.calculate_animation()
    drain()
    assert m['overstress']['1'] and m['height']['2'] > 4.
    assert math.isclose(m['utilization']['1'], m['max_tau_torsion']['1']/m['acceptable_torsion'])
    assert not m['overstress']['3'] and math.isclose(m['utilization']['3'], 1.)
    m['acceptable_shear'] = .001
    data['loads_v']['1'] = [0., 1., 0., 0., 0., 0.]
    solve_frame(s, 1)
    assert m['overstress']['1']
    assert math.isclose(m['utilization']['1'], m['max_tau_shear_y']['1']/m['acceptable_shear'])
    print('PASS torsion and shear govern utilization and pipe growth', flush=True)


def check_plate_interactions(path):
    import numpy as np
    scene, p, data = setup(path, 'plate', 'none', 'none')
    obj = data['structure']
    obj.rotation_euler.x = math.radians(30)
    p.profile_type = 'rect_solid'
    p.member_orientation = 'normal'
    p.height, p.width = 20., 5.
    bpy.context.view_layer.update()
    for edge in obj.data.edges:
        edge.select = set(edge.vertices) == {0, 3}
    pt.operators.set_member()
    bpy.ops.object.mode_set(mode='OBJECT')
    assert len(data['members']) == 1
    viz = bpy.data.objects['<Phaenotyp>members_' + data['scene_id']]
    p.viz_deflection = 100.
    for frame, tilt in ((0, 30), (1, 30), (2, -40)):
        if frame:
            obj.rotation_euler.x = math.radians(tilt)
            solve_frame(scene, frame)
        bpy.context.view_layer.update()
        surface = [0., -math.sin(math.radians(tilt)), math.cos(math.radians(tilt))]
        mesh = viz.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        coords = np.array([tuple(v.co) for v in mesh.vertices])
        axis = np.linalg.eigh(np.cov(coords.T))[1][:, -2]
        assert abs(axis @ surface) > .99999, (frame, axis, surface)
        if frame:
            member = next(iter(pt.basics.feas[str(frame)].members.values()))
            assert member.T()[1, [0, 2, 1]] @ surface > .99999
    print('PASS surface normal in preview, solver and result mesh after rotation', flush=True)

    scene, p, data = setup(path, 'plate', 'none', 'none')
    data['loads_v']['4'] = [40., 25., -10., 0., 0., 0.]
    solve_frame(scene, 1)
    stress = bpy.data.objects['<Phaenotyp>stresslines_' + data['scene_id']].data.vertices
    for quad in data['quads'].values():
        points = [stress[i].co for i in quad['stresslines_viz']]
        for side, i in (('1', 0), ('2', 2)):
            line = points[i+1] - points[i]
            other = points[i+5] - points[i+4]
            assert line.length and other.length and abs(line.normalized().dot(other.normalized())) < 1e-5
            angle = math.radians(quad['alpha_' + side]['1'])
            c, s = math.cos(angle), math.sin(angle)
            sx, sy, tau = [quad[field + '_' + side]['1'] for field in ('s_x', 's_y', 'T_xy')]
            principal = quad['s_1_' + side]['1']
            assert math.isclose(sx*c + tau*s, principal*c, abs_tol=1e-8)
            assert math.isclose(sy*s + tau*c, principal*s, abs_tol=1e-8)
    p.selection_type, p.selection_compare = 'quad', 'Greater'
    p.selection_value = p.selection_threshold = '0'
    for field in ('s_x', 's_y', 'T_xy', 's_1', 's_2'):
        p.selection_key_quads = field
        for side in ('1', '2', 'both'):
            p.selection_quad_side = side
            pt.operators.selection()
            bpy.ops.object.mode_set(mode='OBJECT')
            for face in data['structure'].data.polygons:
                quad = data['quads'][str(face.index)]
                a, b = [quad[field + '_' + k]['1'] for k in ('1', '2')]
                expected = {'1': a, '2': b, 'both': a if abs(a) >= abs(b) else b}
                assert face.select == (expected[side] > 0), (field, side, face.index)
    for operation in (pt.operators.quads_approximate_sectional, pt.operators.quads_utilization_sectional):
        operation()
        scene.frame_current = 2
        drain()
        assert data['done']['1'] and '2' not in data['quads']['0']['thickness']
    # Pure shear with exactly equal normal stresses has diagonal principal axes.
    element = pt.basics.feas['1'].quads['0']
    for tau, expected in ((.1, 45.), (-.1, 135.), (0., 0.)):
        with patch.object(element, 'membrane', return_value=np.array([[0.], [0.], [tau]])), \
                patch.object(element, 'moment', return_value=np.zeros((3, 1))):
            pt.calculation.interweave_results_pn(1)
        for side in ('1', '2'):
            assert math.isclose(data['quads']['0']['alpha_' + side]['1'], expected)
    print('PASS plate stress directions, surface selection and queued thickness', flush=True)


def check_rejected_search(path):
    scene, p, data = setup(path, 'plate', 'none', 'none')
    obj = data['structure']
    obj.shape_key_add(name="Basis")
    key = obj.shape_key_add(name="Tilt")
    for v in key.data:
        v.co.z = .1 * v.co.x
    p.fitness_weight = 1.
    pt.bf.start()
    drain()
    assert pt.basics.fitness_ready(data)
    scene.frame_current = 4
    pt.update_post(scene)
    data['results'] = {'weight': 12.}
    fields = ('individuals', 'done', 'frames', 'environment', 'quads', 'results')
    before = {k: data[k].to_dict() for k in fields}
    p.fitness_weight, p.fitness_rise = 0., 1.
    with patch.object(pt.basics, "popup") as message:
        pt.bf.start()
        drain()
        message.assert_called_once()
    assert pt.basics.fitness_ready(data)
    for k in fields:
        assert data[k].to_dict() == before[k], k
    assert scene.frame_current == 4 and math.isclose(key.value, .4, abs_tol=1e-6)
    # Simulate a job failure after the new basis has overwritten frame zero.
    pt.bf.start()
    while pt.basics.jobs[0][0] != pt.calculation.set_basis_fitness:
        function, *args = pt.basics.jobs.pop(0)
        function(*args)
    pt.basics.jobs[0] = [Mock(side_effect=RuntimeError("test failure"))]
    timer = Mock()
    timer.cancel.side_effect = lambda ctx: pt.phaenotyp_jobs.cancel(timer, ctx)
    context = Mock(scene=scene)
    with patch.object(pt.basics, "log_exception"), patch.object(pt.basics, "popup") as message:
        result = pt.phaenotyp_jobs.modal(timer, context, Mock(type='TIMER'))
        message.assert_called_once()
    assert result == {'CANCELLED'} and not pt.basics.jobs and not pt.basics.is_running_jobs
    context.window_manager.event_timer_remove.assert_called_once()
    assert not pt.basics.models and not pt.basics.feas
    assert {k: data[k].to_dict() for k in fields} == before
    print('PASS timer failure releases solver and restores previous search', flush=True)
    with patch.object(pt.nn, 'start') as predict, patch.object(pt.basics, "popup"):
        pt.operators.precast()
        predict.assert_called_once()
        data['done']['1'] = False
        pt.operators.precast()
        predict.assert_called_once()
    data['done']['1'] = True
    obj.shape_key_add(name="Added after optimization")
    with patch.object(pt.basics, "popup") as message:
        pt.operators.precast()
        message.assert_called_once()
    assert data['results']['weight'] == 12.
    print('PASS rejected basis preserves run and prediction requires current fitness', flush=True)


def check_geometrical(path):
    import random
    # Start directly from two loose edges, without any structural setup.
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    scene = bpy.context.scene
    obj = scene.objects["Cube"]
    mesh = obj.data
    mesh.clear_geometry()
    mesh.from_pydata([(0., 0., 0.), (1., 0., 0.), (2., 0., 0.)], [(0, 1), (1, 2)], [])
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    pt.operators.set_structure()
    p = scene.phaenotyp
    p.calculation_type = 'geometrical'
    p.wool_update = True
    p.gravity_strength, p.wool_iterations = 1., 1
    scene.frame_start, scene.frame_end = 1, 3
    pt.operators.calculate_animation()
    drain()
    data = scene['<Phaenotyp>']
    assert not data['members'] and not data['quads'] and not data['supports']
    assert not pt.basics.feas and obj.mode == 'OBJECT'
    assert all(math.isclose(data['frames'][str(i)]['rise'], i*.01, abs_tol=1e-5) for i in (1, 2, 3))
    assert 'cantilever' not in data['frames']['1']
    p.wool_update = False
    pt.operators.assimilate()
    pt.operators.crown_shyness()
    print('PASS bare mesh transformations and one Wool step per frame', flush=True)

    scene, p, data = setup(path, 'plate', 'rect', 'utilization')
    obj = data['structure']
    p.calculation_type = 'geometrical'
    p.type_of_joints = '-'
    p.fitness_average_strain_energy = p.fitness_deflection_quads = 1.
    p.fitness_weight = 0.
    data['quads'].clear()
    data['supports'].clear()
    data['supports']['0'] = [True] * 6
    pt.operators.store_co()
    p.gravity_strength = 1.
    p.wool_iterations = 1
    pt.operators.wool_threads()
    assert obj.data.vertices[0].co.z == 0 and min(v.co.z for v in obj.data.vertices) < 0
    rest = list(data['process']['wool_lengths'])
    pt.operators.restore_co()
    obj.scale.x = 2.
    with patch.object(pt.calculation, 'FEModel3D', side_effect=AssertionError('unexpected model')), \
            patch.object(pt.calculation, 'run_mp', side_effect=AssertionError('unexpected solver')):
        solve_frame(scene, 0)
        assert pt.basics.frame_done(data, 0)
        frame = data['frames']['0']
        assert frame['geometrical'] and math.isclose(frame['area'], 8.)
        assert math.isclose(frame['length'], 18.) and 'weight' not in frame and 'span' not in frame
        assert list(data['process']['wool_lengths']) == rest
        assert not obj.hide_get() and not obj.hide_render
        assert not pt.basics.models and not pt.basics.feas
        assert not pt.basics.optimization_enabled(scene)
        assert pt.basics.run_ready(scene)
        for frame, x in ((1, 1.), (2, 2.)):
            obj.scale.x = x
            obj.keyframe_insert(data_path='scale', frame=frame)
        pt.operators.calculate_animation()
        drain()
        assert math.isclose(data['frames']['1']['length'], 12.)
        assert math.isclose(data['frames']['2']['length'], 18.)
        obj.animation_data_clear()
        assert scene.frame_end == 2 and pt.basics.frame_done(data, 2)
        print('PASS geometry-only Wool, single frame, world transforms and animation', flush=True)
        obj.shape_key_add(name='Basis')
        for axis in (0, 1):
            key = obj.shape_key_add(name=str(axis), from_mix=False)
            for v in key.data:
                v.co[axis] *= 1.5
        with patch.object(pt.basics, "popup") as message:
            pt.bf.start()
            message.assert_called_once()
            assert not pt.basics.jobs and pt.basics.frame_done(data, 2)
        p.fitness_length = 1.
        p.generation_size, p.generation_amount, p.elitism = 6, 1, 1
        p.gd_max_iteration, p.gd_abort = 2, .1
        p.bm_iterations = 1
        random.seed(23)
        for search in (pt.bf, pt.ga, pt.gd, pt.bm):
            with patch.object(pt.bm, 'draw_field_png'):
                search.start()
                drain()
            assert pt.basics.fitness_ready(data)
            assert not pt.basics.models and not pt.basics.feas
            for individual in data['individuals'].values():
                fitness = individual['fitness']
                assert set(fitness.keys()) == {'length', 'area', 'volume', 'rise', 'cantilever', 'weighted'}
                assert math.isclose(fitness['weighted'], fitness['length']/data['individuals']['0']['fitness']['length'])
            print('PASS geometry-only shape search', search.__name__, flush=True)
        with tempfile.TemporaryDirectory() as output:
            pt.report.report_chromosomes(output + '/')
            html = (Path(output) / 'index.html').read_text()
            assert 'length' in html and 'weighted' in html and 'deflection' not in html and 'strain_energy' not in html
        p.nn_epochs = 2
        pt.operators.precast()
        assert set(data['results'].keys()) == set(fitness.keys())
        p.diagram_fitness = 'average_strain_energy'
        pt.operators.get_boundary_diagram()
        p.diagram_fitness = 'volume'  # zero on every candidate
        pt.operators.get_boundary_diagram()
        p.diagram_fitness = 'length'
        pt.operators.get_boundary_diagram()
        for name in ('calculation_type','supports','members','quads','mode','transformation','single_frame',
                     'animation','genetic_algorithm','bruteforce','bayesian_modeling','gradient_descent',
                     'text','report','diagram','precast'):
            getattr(pt.panel, name)(Mock())
        p.calculation_type = 'first_order'
        assert not pt.basics.frame_done(data, scene.frame_current) and not pt.basics.fitness_ready(data)
        p.calculation_type = 'geometrical'
        with tempfile.TemporaryDirectory() as output:
            copy = str(Path(output) / 'geo.blend')
            bpy.ops.wm.save_as_mainfile(filepath=copy)
            bpy.ops.wm.open_mainfile(filepath=copy, use_scripts=False)
            saved = bpy.context.scene
            assert saved.phaenotyp.calculation_type == 'geometrical'
            assert pt.basics.fitness_ready(saved['<Phaenotyp>'])
        print('PASS geometry-only HTML, diagram, prediction and mode isolation', flush=True)

    scene, p, data = setup(path, 'rect_solid', 'rect', 'utilization', deck=True)
    solve_frame(scene, 1)
    reference = data['frames']['1'].to_dict()
    p.calculation_type = 'geometrical'
    assert not pt.basics.frame_done(data, 1)
    with patch.object(pt.calculation, 'run_mp', side_effect=AssertionError('unexpected solver')):
        solve_frame(scene, 1)
    for field in pt.basics.GEOMETRY_FIELDS:
        assert math.isclose(data['frames']['1'][field], reference[field])
    with patch.object(pt.basics, "popup"), tempfile.TemporaryDirectory() as output:
        assert not pt.report.report_members(output, 1)
        assert not pt.report.report_quads(output)
        assert not pt.report.report_frames(output)
        pt.operators.optimize_members()
        assert not pt.basics.jobs
    p.calculation_type = 'first_order'
    assert data['panel_state']['supports_pending']
    bpy.ops.wm.confirm_supports()
    solve_frame(scene, 1)
    assert not data['frames']['1'].get('geometrical')
    assert not bpy.data.objects['<Phaenotyp>members_' + data['scene_id']].hide_get()
    print('PASS geometrical mass matches mixed FEA model and structural exports stay isolated', flush=True)


def check_solver_switch(path):
    scene, p, data = setup(path, 'plate', 'pipes', 'none')
    p.optimization_amount = 4
    pt.operators.calculate_animation()
    drain()
    assert scene.frame_end == 2 and set(data['done'].keys()) == {'1', '2'}
    print('PASS plate-only animation ignores hidden member settings', flush=True)

    p.calculation_type = 'geometrical'
    obj = data['structure']
    obj.shape_key_add(name='Basis')
    key = obj.shape_key_add(name='Width', from_mix=False)
    for vertex in key.data:
        vertex.co.x *= 1.5
    p.fitness_weight, p.mode = 1., 'bruteforce'
    p.wool_update, p.gravity_strength, p.wool_iterations = True, 1., 1
    with patch.object(pt.operators, 'wool_threads', wraps=pt.operators.wool_threads) as wool:
        pt.bf.start()
        drain()
        assert pt.basics.fitness_ready(data)
        pt.update_post(scene)
        wool.assert_not_called()
        extra = obj.shape_key_add(name='New', from_mix=False)
        with tempfile.TemporaryDirectory() as output, patch.object(pt.basics, 'popup') as warning:
            for export in (pt.report.report_chromosomes, pt.report.report_tree):
                assert not export(output + '/')
                assert 'Shape keys' in warning.call_args.kwargs['lines'][0]
                assert not (Path(output) / 'index.html').exists()
        obj.shape_key_remove(extra)
        assert pt.basics.chromosomes_match(data)
        print('PASS changed shape key count warns before export', flush=True)
        p.mode = 'animation'
        scene.frame_start, scene.frame_end = 1, 3
        layout = Mock()
        pt.panel.animation(layout)
        layout.box.return_value.label.assert_any_call(text="Wool and other transformations are paused.")
        pt.operators.calculate_animation()
        drain()
        wool.assert_not_called()
        assert data['individuals']
        print('PASS stored candidates pause transformations with a visible hint', flush=True)
    p.wool_update = False
    p.mode = 'single_frame'
    p.calculation_type = 'first_order'
    for panel in ('structure', 'calculation_type', 'supports', 'members', 'quads', 'file'):
        getattr(pt.panel, panel)(Mock())
    assert not pt.basics.run_ready(scene)
    assert not data['panel_state']['quads']
    with patch.object(pt.basics, 'popup') as warning:
        pt.operators.calculate_single_frame()
        warning.assert_called_once()
        assert not pt.basics.jobs
    assert bpy.ops.wm.confirm_supports() == {'FINISHED'}
    for panel in ('supports', 'quads', 'file'):
        getattr(pt.panel, panel)(Mock())
    assert pt.basics.run_ready(scene)
    scene.frame_current = 1
    key.value = .8
    solve_frame(scene, 1)
    assert math.isclose(key.value, .1, rel_tol=1e-6)
    assert math.isclose(data['frames']['1']['area'], 4.2, rel_tol=1e-5)
    print('PASS explicit support confirmation and stored frame chromosome', flush=True)

    p.calculation_type = 'geometrical'
    data['supports'].clear()
    assert pt.basics.run_ready(scene)
    p.calculation_type = 'first_order'
    for panel in ('structure', 'calculation_type', 'supports', 'members', 'quads', 'file'):
        getattr(pt.panel, panel)(Mock())
    assert not pt.basics.run_ready(scene)
    assert bpy.ops.wm.confirm_supports() == {'CANCELLED'}
    with patch.object(pt.basics, 'popup') as warning:
        pt.operators.calculate_animation()
        assert 'supports' in warning.call_args.kwargs['lines'][0]
        assert not pt.basics.jobs
    select_all()
    pt.operators.set_support()
    for panel in ('supports', 'quads', 'file'):
        getattr(pt.panel, panel)(Mock())
    assert pt.basics.run_ready(scene) and len(data['supports']) == 9
    bpy.ops.object.mode_set(mode='OBJECT')
    print('PASS FEA waits for assigned supports, Geometrical allows none', flush=True)

    for kind in ('members', 'quads'):
        p.calculation_type = 'geometrical'
        select_all()
        if kind == 'members':
            p.material, p.kn_custom = 'custom', 'bad'
            pt.operators.set_member()
        else:
            p.material_quads, p.kn_custom_quads = 'custom', 'bad'
            pt.operators.set_quad()
        bpy.ops.object.mode_set(mode='OBJECT')
        assert data[kind]['0']['knick_model'] is None
        solve_frame(scene, 1)
        assert data['frames']['1']['weight'] > 0
        p.calculation_type = 'first_order'
        bpy.ops.wm.confirm_supports()
        with patch.object(pt.basics, 'popup') as warning:
            pt.operators.calculate_single_frame()
            assert 'buckling curve' in warning.call_args.kwargs['lines'][0]
            assert not pt.basics.jobs
        select_all()
        values = ','.join(['1.0'] * 25)
        if kind == 'members':
            p.kn_custom = values
            pt.operators.set_member()
        else:
            p.kn_custom_quads = values
            pt.operators.set_quad()
        bpy.ops.object.mode_set(mode='OBJECT')
        assert pt.basics.validate_run(scene)
    print('PASS custom curves optional for geometry and required for FEA', flush=True)


def check_sizing_and_assimilation(path):
    scene, p, data, obj, m = cantilever(path, 'round_solid')
    m['rho'], m['buckling_resolution'] = 0., 1
    m['height']['1'] = m['width']['1'] = 1.2
    data['loads_v']['1'] = [-.1, 0., 0., 0., 0., 0.]
    p.optimization_pn = 'pipes'
    p.optimization_amount = 2
    p.animation_optimization_type = 'gradient'
    pt.operators.calculate_animation()
    drain()
    for i in range(3):
        k = str(i+1)
        assert m['overstress'][k] and m['lamda'][k] > 250 and m['utilization'][k] < 1
        assert math.isclose(m['height'][k], 1.2 * 1.1**i)
    print('PASS slender member grows over successive gradient steps', flush=True)

    scene, p, data, obj, m = cantilever(path, 'rect_hollow')
    p.optimization_pn = 'none'
    p.optimization_quads = 'utilization'
    m['orientation'] = 'z_up'
    assert not pt.basics.optimization_enabled(scene)
    p.optimization_pn = 'pipes'
    assert not pt.basics.optimization_enabled(scene)
    m['orientation'] = 'optimize'
    assert pt.basics.optimization_enabled(scene)
    p.optimization_pn = 'rect'
    m['rho'] = 0.
    data['loads_v']['1'] = [0.] * 6
    solve_frame(scene, 1)
    pt.operators.optimize_members()
    drain()
    assert [m[f]['1'] for f in ('height','width','wall_thickness')] == [2., .5, .1]
    m['profile_type'] = 'rect_solid'
    pt.calculation.utilization_members_rect()
    assert math.isclose(m['width']['1'], .1) and math.isclose(m['height']['1'], .4)
    print('PASS rectangular minima and independent rotation switch', flush=True)

    p.calculation_type = 'geometrical'
    p.assimilate_length, p.assimilate_iterations, p.assimilate_strength = 2., 1, 1.
    for fixed in (1, 0):
        if not fixed:
            data['supports'].clear()
        for start in (2., 2.001, 1.999):
            obj.data.vertices[0].co, obj.data.vertices[1].co = (0.,0.,0.), (start,0.,0.)
            pt.operators.assimilate()
            a, b = obj.data.vertices
            assert math.isclose((b.co-a.co).length, 2., abs_tol=1e-6)
            if fixed:
                assert a.co.x == 0.
    print('PASS Assimilate holds target and stops at it from either side', flush=True)

    scene, p, data = setup(path, 'plate', 'none', 'utilization')
    data['loads_v'].clear()
    p.psf_loads = 1.
    for v in data['structure'].data.vertices:
        data['supports'][str(v.index)] = [v.co.x == 0, v.co.y == 0, True, False, False, False]
        if v.co.x == 2:
            data['loads_v'][str(v.index)] = [-.1 * (1, 2, 1)[v.index % 3], 0., 0., 0., 0., 0.]
    for q in data['quads'].values():
        q['rho'], q['thickness']['1'] = 0., .5
    solve_frame(scene, 1)
    for q in data['quads'].values():
        assert q['overstress']['1'] and q['lamda']['1'] > 250 and q['utilization']['1'] < 1
    pt.operators.quads_utilization_sectional()
    drain()
    assert all(math.isclose(q['thickness']['1'], .55) for q in data['quads'].values())
    print('PASS slender plates grow despite low utilization', flush=True)


def check_corrections(path):
    check_solver_switch(path)
    check_sizing_and_assimilation(path)
    check_geometrical(path)
    check_member_interactions(path)
    check_plate_interactions(path)
    check_rejected_search(path)
    check_buckling(path)
    check_membrane(path)
    check_shape_objectives(path)
    check_batches_and_settings(path)


def run(path):
    check_corrections(path)
    check_load_directions(path)
    check_run_isolation(path)
    check_saved_results(path)
    check_report_colors(path)
    check_materials_and_loads(path)
    check_rotation(path, 'rect_solid')
    check_rotation(path, 'rect_hollow')
    check_plate_limits(path)
    check_mixed_results(path)
    check_steel_warning(path)
    check_steps(path)
    check_limits(path)
    check_bayes(path, 'none')
    check_bayes(path, 'rect')
    check(path, 'plate', 'none', 'approximate')
    check(path, 'rect_hollow', 'rect', 'utilization')
    check(path, 'rect_hollow', 'none', 'utilization')
    check(path, 'rect_hollow', 'rect', deck=True)
    check(path, 'large_steel_hollow', 'lsh')
    check(path, 'rect_hollow', 'all')
    check(path, 'rect_solid', 'rect', steps=10)
    check(path, 'round_solid', 'pipes')
    check(path, 'round_hollow', 'pipes')
    check(path, 'standard_profile', 'profiles')
    check(path, 'standard_profile', 'profiles', steps=10, twist=True)
    check(path, 'round_hollow', 'pipes', release=True)


with tempfile.TemporaryDirectory() as tmp, patch.object(pt.basics, "popup", fail):
    path = fixture(tmp)
    if '--worker' in sys.argv:
        check(path, 'rect_hollow', 'rect', 'utilization', steps=2)
    else:
        with patch.object(pt.calculation, "run_mp", solve):
            if "--corrections" in sys.argv:
                check_corrections(path)
            else:
                run(path)
pt.unregister()
