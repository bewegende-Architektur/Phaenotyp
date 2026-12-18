"""Run: blender --background --factory-startup --python-exit-code 1 --python Extension/check_blender.py"""

import importlib.util
import pathlib
import platform
import tomllib
import sys
import tempfile
import types
import zipfile
import bpy

folder = pathlib.Path(__file__).resolve().parent
manifest = tomllib.loads((folder / 'blender_manifest.toml').read_text())
host = {'Linux': 'linux_x64', 'Windows': 'windows_x64', 'Darwin': 'macos_arm64'}[platform.system()]
archive = folder / f'{manifest["id"]}-{manifest["version"]}-{host}.zip' 
with tempfile.TemporaryDirectory(prefix='phaenotyp-smoke-') as tmp:
    directory = pathlib.Path(tmp)
    source = directory / manifest['id']
    with zipfile.ZipFile(archive) as package:
        package.extractall(source)
    parent = types.ModuleType('extension_test_repository')
    parent.__path__ = [tmp]
    sys.modules[parent.__name__] = parent
    name = f'{parent.__name__}.{manifest["id"]}'
    spec = importlib.util.spec_from_file_location(name, source / '__init__.py', submodule_search_locations=[str(source)])
    addon = importlib.util.module_from_spec(spec)
    sys.modules[name] = addon
    spec.loader.exec_module(addon)
    addon.register()
    assert hasattr(bpy.types.Scene, 'phaenotyp')
    model = addon.calculation.FEModel3D()
    model.add_material('Steel', 200e9, 80e9, 0.3, 7850)
    model.add_section('Beam', 0.01, 1e-5, 1e-5, 2e-5)
    model.add_node('N1', 0, 0, 0)
    model.add_node('N2', 1, 0, 0)
    model.add_member('M1', 'N1', 'N2', 'Steel', 'Beam')
    model.def_support('N1', True, True, True, True, True, True)
    model.add_node_load('N2', 'FY', -1000)
    model.analyze_linear(check_statics=False, sparse=False)
    result = model
    assert abs(result.nodes['N2'].DY['Combo 1'] - (-1000 / (3 * 200e9 * 1e-5))) < 1e-10
    with bpy.data.libraries.load(str(source / 'setup.blend')) as (available, loaded):
        assert '<Phaenotyp>' in available.node_groups
        loaded.node_groups = ['<Phaenotyp>']
    assert loaded.node_groups[0] is not None
    addon.report.copy_sorttable(tmp + '/')
    assert (directory / 'sorttable.js').is_file()
    addon.unregister()
    assert not hasattr(bpy.types.Scene, 'phaenotyp')
    print('PASS: dotted package import, register/unregister, dense cantilever in process, setup node asset, report JS copy')
