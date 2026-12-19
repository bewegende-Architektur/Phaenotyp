"""Index bundled wheel licenses without modifying any wheel.

Run after changing the wheel set: python3 Extension/collect_notices.py
The copied license files and metadata retain their exact upstream bytes.
This inventory is documentation, not an automatic legal clearance.
"""
import email
import hashlib
import json
from pathlib import Path
import zipfile

folder = Path(__file__).resolve().parent
root = folder.parent
summaries = {
 'pynitefea': 'MIT',
 'bayesian-optimization': 'MIT', 'cloudpickle': 'BSD-3-Clause', 'colorama': 'BSD-3-Clause',
 'contourpy': 'BSD-3-Clause', 'cycler': 'BSD-3-Clause',
 'fonttools': 'MIT; additional embedded component licenses in LICENSE.external',
 'joblib': 'BSD-3-Clause', 'kiwisolver': 'BSD-3-Clause',
 'matplotlib': 'Matplotlib license; additional font, style and native-library licenses',
 'narwhals': 'MIT', 'packaging': 'Apache-2.0 OR BSD-2-Clause',
 'pillow': 'MIT-CMU; additional bundled native-library licenses',
 'pyparsing': 'MIT', 'python-dateutil': 'BSD-3-Clause',
 'scikit-learn': 'BSD-3-Clause; additional bundled component licenses',
 'scipy': 'BSD-3-Clause; bundled libraries include GCC Runtime Library Exception',
 'threadpoolctl': 'BSD-3-Clause', 'tzdata': 'Apache-2.0; IANA time-zone data notices',
}
lines = [
 'Phänotyp - Third-party notices and component inventory',
 'Inventory date: 2026-12-19', '',
 'Phänotyp Python code: GPL-3.0-or-later; full text in LICENCE.md.',
 'Project authors: bewegende Architektur e.U. and Karl Deix.',
 'Original setup.blend: CC0-1.0; see ASSET-LICENSE.txt.',
 'Third-party components retain their own licenses. They are NOT relicensed as CC0.', '',
 'Local PyNiteFEA solver wheel based on 3.2.0',
 'Copyright (c) 2018 D. Craig Brinck; MIT license included in the wheel.',
 'Integration changes in wheel METADATA. Optional PDF reporting omitted.',
 'Upstream: https://github.com/JWock82/Pynite', '',
 'Sorttable 2 (2007), Stuart Langridge',
 'Upstream license: LICENSES/Sorttable.txt (original HTML also retained).',
 'Embedded forEach helper: Copyright 2006 Dean Edwards; MIT license in',
 'LICENSES/Sorttable-Dean-Edwards-MIT.txt. Original JS notices are retained.',
 'Upstream: https://www.kryogenix.org/code/browser/sorttable/', '',
 'The README also acknowledges algorithm and material-reference sources.', '',
 'Bundled Python wheels',
 '================================',
 'Each entry identifies the version, original metadata and full license files.',
 'License summaries do not replace the original notices, including exceptions',
 'and notices for components embedded by an upstream wheel author.', '',
]
records = []
for wheel in sorted((folder / 'wheels').glob('*.whl')):
    with zipfile.ZipFile(wheel) as package:
        names = package.namelist()
        metadata_path = next(n for n in names if n.endswith('.dist-info/METADATA'))
        raw_metadata = package.read(metadata_path)
        metadata = email.message_from_bytes(raw_metadata)
        name = str(metadata['Name'])
        version = str(metadata['Version'])
        wheel_platform = wheel.stem.rsplit('-', 1)[-1]
        if wheel_platform == 'any':
            platform = 'any'
        elif wheel_platform.startswith('win_'):
            platform = 'windows-x64'
        elif wheel_platform.startswith('macosx_'):
            platform = 'macos-universal2' if 'universal2' in wheel_platform else 'macos-arm64'
        elif 'manylinux' in wheel_platform:
            platform = 'linux-x64'
        else:
            raise ValueError(f'Unrecognized wheel platform: {wheel_platform}')
        destination = root / 'LICENSES' / 'wheels' / f'{name}-{version}' / platform
        destination.mkdir(parents=True, exist_ok=True)
        (destination / 'METADATA').write_bytes(raw_metadata)
        notices = [n for n in names if not n.endswith('/') and
                   any(term in n.rsplit('/', 1)[-1].lower()
                       for term in ('license', 'licence', 'copying', 'notice', 'copyright', 'authors'))]
        if not notices:
            raise ValueError(f'No license notice in {wheel.name}')
        copies = []
        for path in notices:
            target = destination / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(package.read(path))
            copies.append(target.relative_to(root).as_posix())
        assets = [n for n in names if n.lower().endswith(
                  ('.ttf', '.otf', '.pfb', '.woff', '.woff2', '.png', '.jpg', '.jpeg', '.svg'))]
        author = str(metadata.get('Author') or metadata.get('Author-email') or
                     'See original license notices for copyright holders')
        record = {
            'name': name, 'version': version, 'wheel': wheel.name, 'platform': platform,
            'sha256': hashlib.sha256(wheel.read_bytes()).hexdigest(),
            'license_summary': summaries[name.lower()], 'metadata_author': author,
            'metadata_file': (destination / 'METADATA').relative_to(root).as_posix(),
            'upstream': 'https://pypi.org/project/PyNiteFEA/3.2.0/' if name.lower() == 'pynitefea' else f'https://pypi.org/project/{name}/{version}/',
            'original_notice_paths': notices, 'copied_notice_paths': copies,
            'bundled_asset_paths': assets,
        }
        records.append(record)
        lines += [f'{name} {version}', f'  License summary: {record["license_summary"]}',
                  f'  Upstream author metadata: {author}', f'  Source: {record["upstream"]}',
                  f'  Wheel: {wheel.name}', f'  SHA256: {record["sha256"]}',
                  f'  Original metadata: {record["metadata_file"]}', '  Full original notices:']
        lines += ['    ' + path for path in copies]
        if assets:
            lines += [f'  Embedded font/image assets: {len(assets)}; exact paths in LICENSES/wheel-inventory.json']
        lines += ['']
lines += ['Platform review note', '====================',
          'Matplotlib contains DejaVu, STIX and other fonts with their upstream',
          'licenses (including Bitstream-Vera and OFL-1.1), not CC0.',
          'These files are part of unchanged PyPI wheels; no rights are asserted',
          'to relicense them. Blender platform acceptance of these bundled assets',
          'still needs clarification before calling this package submission-ready.',
          'Other upstream wheels also contain test assets; see the inventory.', '']
(root / 'THIRD-PARTY-NOTICES.txt').write_text('\n'.join(lines), encoding='utf-8')
(root / 'LICENSES' / 'wheel-inventory.json').write_text(
    json.dumps(records, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(f'Indexed {len(records)} wheels and {sum(len(r["copied_notice_paths"]) for r in records)} original notice files')
