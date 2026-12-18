"""Check every platform ZIP's dependency metadata without importing native code.

Run: python3 Extension/verify_packages.py
This is not a substitute for running Blender on Windows and macOS.
"""
import email
import io
from pathlib import Path
import tomllib
import zipfile

try:
    from packaging.markers import default_environment
    from packaging.requirements import Requirement
    from packaging.specifiers import SpecifierSet
    from packaging.utils import canonicalize_name
except ImportError:
    from pip._vendor.packaging.markers import default_environment
    from pip._vendor.packaging.requirements import Requirement
    from pip._vendor.packaging.specifiers import SpecifierSet
    from pip._vendor.packaging.utils import canonicalize_name

folder = Path(__file__).resolve().parent
manifest = tomllib.loads((folder / 'blender_manifest.toml').read_text())
environments = {
    'linux-x64': {'sys_platform': 'linux', 'os_name': 'posix', 'platform_system': 'Linux',
                  'platform_machine': 'x86_64'},
    'windows-x64': {'sys_platform': 'win32', 'os_name': 'nt', 'platform_system': 'Windows',
                    'platform_machine': 'AMD64'},
    'macos-arm64': {'sys_platform': 'darwin', 'os_name': 'posix', 'platform_system': 'Darwin',
                    'platform_machine': 'arm64'},
}
for platform in manifest['platforms']:
    archive = folder / f'{manifest["id"]}-{manifest["version"]}-{platform.replace("-", "_")}.zip'
    metadata = {}
    with zipfile.ZipFile(archive) as package:
        built = tomllib.loads(package.read('blender_manifest.toml').decode())
        assert built['id'] == manifest['id']
        assert built['name'] == manifest['name']
        assert built['version'] == manifest['version']
        generated = built['build']['generated']
        assert generated['platforms'] == [platform]
        for path in generated['wheels']:
            with zipfile.ZipFile(io.BytesIO(package.read(path.removeprefix('./')))) as wheel:
                info = email.message_from_bytes(wheel.read(next(
                    name for name in wheel.namelist() if name.endswith('.dist-info/METADATA'))))
                name = canonicalize_name(str(info['Name']))
                assert name not in metadata
                metadata[name] = info
    versions = {name: str(info['Version']) for name, info in metadata.items()}
    assert 'numpy' not in versions
    versions['numpy'] = '2.3.4'  # The version provided by the target Blender 5.3 build.
    environment = default_environment()
    environment.update(environments[platform])
    environment.update(python_version='3.13', python_full_version='3.13.13',
                       implementation_name='cpython', implementation_version='3.13.13',
                       platform_python_implementation='CPython', extra='')
    for name, info in metadata.items():
        python_specifier = str(info.get('Requires-Python') or '')
        assert SpecifierSet(python_specifier).contains('3.13.13'), (name, python_specifier)
        for text in info.get_all('Requires-Dist', []):
            dependency = Requirement(text)
            if dependency.marker is not None and not dependency.marker.evaluate(environment):
                continue
            target = canonicalize_name(dependency.name)
            assert target in versions, (platform, name, 'missing dependency', text)
            assert dependency.specifier.contains(versions[target]), (platform, name, text, versions[target])
    print(f'PASS {platform}: Python 3.13 and all dependency version constraints, including target OS markers ({len(metadata)} wheels)')
