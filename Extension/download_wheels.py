"""Build-time only: download pinned wheels for all supported Blender platforms.

Run: python3 Extension/download_wheels.py
NumPy participates in dependency resolution but is not shipped or installed.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from pynite_wheel import build_solver

folder = Path(__file__).resolve().parent
expected = dict(line.split(maxsplit=1)[::-1] for line in
                (folder / 'WHEELS-SHA256SUMS').read_text().splitlines())
targets = json.loads((folder / 'wheel-targets.json').read_text())
with tempfile.TemporaryDirectory(prefix='phaenotyp-wheel-download-') as tmp:
    for platform, tags in targets['platforms'].items():
        print(f'Downloading {platform}', flush=True)
        command = [sys.executable, '-m', 'pip', 'download', '--no-cache-dir',
                   '--dest', tmp, '--only-binary=:all:', '--python-version', targets['python_version'],
                   '--implementation', 'cp', '--abi', 'cp313']
        for tag in tags:
            command += ['--platform', tag]
        command += ['--requirement', str(folder / 'requirements-wheels.txt')]
        subprocess.run(command, check=True)
    build_solver(Path(tmp))
    for relative, digest in expected.items():
        source = Path(tmp) / Path(relative).name
        if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Unexpected wheel content: {source.name}')
    for relative in expected:
        destination = folder / relative
        destination.parent.mkdir(exist_ok=True)
        shutil.copy2(Path(tmp) / destination.name, destination)
print('Verified and copied pinned wheels. NumPy was not copied.')
