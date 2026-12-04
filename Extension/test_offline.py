"""Install the ZIP and run checks in a disposable, offline Blender profile.

Run: python3 Extension/test_offline.py
Requires local socket access for HTTP and multiprocessing tests.
"""
import os
import platform
import tomllib
from pathlib import Path
import subprocess
import tempfile

folder = Path(__file__).resolve().parent
manifest = tomllib.loads((folder / 'blender_manifest.toml').read_text())
architecture = platform.machine().lower()
host = {('Linux', 'x86_64'): 'linux-x64', ('Windows', 'amd64'): 'windows-x64',
        ('Windows', 'x86_64'): 'windows-x64', ('Darwin', 'arm64'): 'macos-arm64'}.get(
            (platform.system(), architecture))
if host is None:
    raise SystemExit(f'No packaged target for {platform.system()} {architecture}')
archive = folder / f'{manifest["id"]}-{manifest["version"]}-{host.replace("-", "_")}.zip'
blender = os.environ.get('BLENDER', 'blender')
with tempfile.TemporaryDirectory(prefix='phaenotyp-offline-profile-') as tmp:
    profile = Path(tmp)
    env = os.environ.copy()
    for key, name in (('BLENDER_USER_CONFIG', 'config'),
                      ('BLENDER_USER_EXTENSIONS', 'extensions'),
                      ('MPLCONFIGDIR', 'matplotlib')):
        location = profile / name
        location.mkdir()
        env[key] = str(location)
    repository = profile / 'repository'
    repository.mkdir()
    env['PYTHONNOUSERSITE'] = '1'
    env['OPENBLAS_NUM_THREADS'] = '1'
    commands = [
        ['--factory-startup', '--command', 'extension', 'repo-add', 'phaenotyp_test',
         '--name', 'Phaenotyp Wheel Test', '--directory', str(repository), '--clear-all'],
        ['--command', 'extension', 'install-file', '--repo', 'phaenotyp_test',
         '--enable', str(archive)],
        ['--python-exit-code', '1', '--python', str(folder / 'check_installed.py')],
    ]
    for command in commands:
        subprocess.run([blender, '--background', '--offline-mode', *command],
                       env=env, check=True, timeout=180)
