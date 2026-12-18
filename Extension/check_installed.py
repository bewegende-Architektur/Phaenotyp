"""Check the installed test extension in an isolated Blender profile, offline.

Set BLENDER_USER_CONFIG and BLENDER_USER_EXTENSIONS to the test profile.
Run blender --background --offline-mode --python-exit-code 1 --python this_file.
The local HTTP and multiprocessing tests need permission to open local sockets.
"""
import importlib
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import tomllib

import addon_utils
import bpy
import numpy as np

manifest = tomllib.loads(Path(__file__).with_name('blender_manifest.toml').read_text(encoding='utf-8'))
name = f'bl_ext.phaenotyp_test.{manifest["id"]}'
addon = importlib.import_module(name)
assert addon_utils.check(name)[1]
assert not bpy.app.online_access
assert 'Pynite' not in sys.modules
assert not any(key.startswith('Pynite.') for key in sys.modules)
assert str(Path(addon.__file__).parent) not in sys.path
addon.basics.check_external_libs()
assert addon.basics.external_libs_loaded

import bayes_opt
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import scipy
import sklearn
from bayes_opt import BayesianOptimization, acquisition

# Libraries must originate in the isolated profile, NumPy stays Blender's own.
profile = Path(bpy.utils.user_resource('EXTENSIONS')).resolve()
for module in (bayes_opt, matplotlib, scipy, sklearn):
    assert Path(module.__file__).resolve().is_relative_to(profile), module.__file__
assert np.__version__ == '2.3.4'
assert not Path(np.__file__).resolve().is_relative_to(profile)

with tempfile.TemporaryDirectory(prefix='phaenotyp-installed-check-') as tmp:
    directory = Path(tmp)
    for acq_type in ("UpperConfidenceBound", "ProbabilityOfImprovement",
                     "ExpectedImprovement", "ConstantLiar"):
        acq = addon.bm.make_acquisition(acq_type, 50)
        optimizer = BayesianOptimization(f=None, pbounds={'x': (0, 1)},
                                        acquisition_function=acq, random_state=1, verbose=0)
        for _ in range(5):
            point = optimizer.suggest()
            optimizer.register(point, -(point['x'] - 0.3) ** 2)
        assert len(optimizer.res) == 5
        assert np.isfinite(optimizer.max['target'])
    fig, axis = plt.subplots()
    axis.plot([0, 1], [0, 1])
    fig.savefig(directory / 'bayes.png')
    plt.close(fig)
    assert (directory / 'bayes.png').stat().st_size > 100
    print('PASS: offline Bayes suggest/register (four acquisitions), wheel imports, PNG output, original NumPy')

    model = addon.calculation.FEModel3D()
    model.add_material('Steel', 200e9, 80e9, 0.3, 7850)
    model.add_section('Beam', 0.01, 1e-5, 1e-5, 2e-5)
    model.add_node('N1', 0, 0, 0)
    model.add_node('N2', 1, 0, 0)
    model.add_member('M1', 'N1', 'N2', 'Steel', 'Beam')
    model.def_support('N1', True, True, True, True, True, True)
    model.add_node_load('N2', 'FY', -1000)
    bpy.ops.wm.save_as_mainfile(filepath=str(directory / 'worker.blend'))
    bpy.context.scene['<Phaenotyp>'] = {'scipy_available': True,
        'individuals': {'0': {'chromosome': [0.5], 'fitness': {'weighted': 0.04}}}}
    addon.basics.chromosome_current = [0.5]
    optimizer = BayesianOptimization(f=None, pbounds={'0': (0, 1)},
        acquisition_function=addon.bm.make_acquisition('ExpectedImprovement', 50),
        random_state=1, verbose=0)
    for _ in range(3):
        addon.bm.suggest_next(optimizer)
        point = addon.basics.chromosome_current[0]
        addon.basics.target = point
        addon.basics.fitness = (point - 0.3) ** 2
        addon.bm.register_target(optimizer)
    assert len(optimizer.res) >= 3
    addon.bm.draw_line_png(optimizer)
    assert (directory / 'bm_frames' / 'line_001.png').stat().st_size > 100
    print('PASS: Phänotyp Bayesian suggest/register integration and line PNG')
    bpy.context.scene.phaenotyp.calculation_type = 'first_order_linear'
    for solver, sparse in ((solver, sparse) for solver in
                           ('first_order', 'first_order_linear', 'second_order')
                           for sparse in (False, True)):
        bpy.context.scene.phaenotyp.calculation_type = solver
        bpy.context.scene.phaenotyp.use_scipy = sparse
        addon.calculation.run_mp({'1': model})
        assert set(addon.basics.feas) == {'1'}
        solved = addon.basics.feas['1']
        assert type(solved).__module__.startswith(name + '.Pynite.')
        assert abs(solved.nodes['N2'].DY['Combo 1'] + 1000 / (3 * 200e9 * 1e-5)) < 1e-10
    print('PASS: namespaced PyNite pickle roundtrip through multiprocessing, dense and sparse solvers')

    scene = bpy.context.scene
    enum_items = scene.phaenotyp.bl_rna.properties['calculation_type'].enum_items
    assert {item.identifier for item in enum_items} == {
        '-', 'geometrical', 'first_order', 'first_order_linear', 'second_order'}
    for key in ('forces_fd', 'optimization_fd', 'selection_key_fd'):
        assert key not in scene.phaenotyp.bl_rna.properties
    result = subprocess.run([sys.executable, str(Path(addon.__file__).parent / 'mp.py'),
                             tmp, 'False', 'unsupported'], capture_output=True, text=True)
    assert result.returncode != 0 and 'Unsupported calculation type' in result.stderr
    scene.phaenotyp.calculation_type = 'first_order_linear'

    # Exercise the actual Phänotyp setup/preparation/results path after branch removal.
    scene.phaenotyp.type_of_joints = 'fixed_joints'
    scene.phaenotyp.member_orientation = 'z_up'
    scene.phaenotyp.psf_loads = 1.0
    addon.basics.create_data()
    data = scene['<Phaenotyp>']
    data['scipy_available'] = True
    collection = bpy.data.collections.new('<Phaenotyp>' + data['scene_id'])
    scene.collection.children.link(collection)
    mesh = bpy.data.meshes.new('IntegrationBeam')
    mesh.from_pydata([(0, 0, 0), (1, 0, 0)], [(0, 1)], [])
    structure = bpy.data.objects.new('IntegrationBeam', mesh)
    scene.collection.objects.link(structure)
    bpy.ops.object.select_all(action='DESELECT')
    structure.select_set(True)
    bpy.context.view_layer.objects.active = structure
    mesh.edges[0].select = True
    data['structure'] = structure
    data['supports']['0'] = [True] * 6
    data['loads_v']['1'] = [0.0, 0.0, -1.0, 0.0, 0.0, 0.0]
    addon.operators.set_member()
    bpy.ops.object.mode_set(mode='OBJECT')
    addon.geometry.create_quads(structure, data['quads'])
    bpy.context.view_layer.objects.active = structure
    addon.basics.models = {}
    addon.basics.jobs = []
    addon.calculation.calculate_frames(1, 2)
    while addon.basics.jobs:
        entry = addon.basics.jobs.pop(0)
        entry[0](*entry[1:])
    assert data['done']['1']
    member = data['members']['0']
    solved = addon.basics.feas['1']
    stiffness = member['E'] * member['Iy']['1']
    uniform_load = member['weight_A']['1'] * -0.0000981 * scene.phaenotyp.psf_members
    expected = -100 ** 3 / (3 * stiffness) + uniform_load * 100 ** 4 / (8 * stiffness)
    assert abs(solved.nodes['1'].DY['Combo 1'] - expected) < 1e-8
    assert len(member['axial']['1']) == 11
    assert len(member['deflection']['1']) == 11
    addon.geometry.update_geometry_post()
    report_dir = directory / 'beam-report'
    report_dir.mkdir()
    addon.report.copy_sorttable(str(report_dir) + '/')
    addon.report.report_members(str(report_dir) + '/', 1)
    addon.report.report_frames(str(report_dir) + '/', 1, 1)
    assert (report_dir / 'max_sigma.html').stat().st_size > 100
    print('PASS: Phänotyp member setup, frame queue, preparation, solver, results, visualization and HTML reports')

    scene.phaenotyp.calculation_type = 'geometrical'
    addon.basics.feas = {}
    addon.calculation.calculate_frames(2, 3)
    assert len(addon.basics.jobs) == 1
    task, frame = addon.basics.jobs.pop()
    task(frame)
    assert not addon.basics.models and not addon.basics.feas
    assert data['frames']['2']['length'] == 1 and data['frames']['2']['weight'] > 0
    assert addon.basics.frame_done(data, 2) and not addon.basics.frame_done(data, 1)
    assert '2' not in member['deflection']
    print('PASS: geometrical measurements without a solver or structural results')

    http = addon.progress.http
    assert http.setup()
    assert http.server.getsockname() == ('127.0.0.1', 8888)
    http.hosting()  # No waiting browser: must not log an exception.
    replies = []
    def request():
        with socket.create_connection(('127.0.0.1', 8888), timeout=3) as client:
            client.sendall(b'GET / HTTP/1.0\r\n\r\n')
            chunks = []
            while block := client.recv(4096):
                chunks.append(block)
            replies.append(b''.join(chunks))
    thread = threading.Thread(target=request)
    thread.start()
    import time
    deadline = time.monotonic() + 4
    while thread.is_alive() and time.monotonic() < deadline:
        http.hosting()
        thread.join(0.01)
    assert not thread.is_alive()
    assert replies and replies[0].startswith(b'HTTP/1.0 200 OK\r\n')
    assert b'127.0.0.1:8888' in replies[0]
    addon_utils._extensions_warnings_get._is_first = True
    warnings = addon_utils._extensions_warnings_get().get(name, [])
    assert not warnings, warnings
    addon_utils.disable(name, default_set=False)
    assert http.server is None and not http.active
    assert addon._terminal_draw_handle is None
    addon_utils.enable(name, default_set=False)
    assert http.setup()  # Socket must be reusable after disabling.
    http.close()
    print('PASS: localhost HTTP while offline, socket cleanup/restart, no Blender policy warnings')
print('ALL INSTALLED EXTENSION CHECKS PASSED')
