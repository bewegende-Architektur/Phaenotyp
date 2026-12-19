"""Build the separate extension candidate from the current project sources.

Run from any directory: python3 Extension/build.py
Requires Blender 5.3 or later on PATH (or set BLENDER).
See PRUEFUNG.txt for outstanding submission blockers.
"""

import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
import zipfile
from pynite_wheel import VERSION, WHEEL, build_solver


def main():
    output = Path(__file__).resolve().parent
    root = output.parent
    manifest_path = output / "blender_manifest.toml"
    manifest = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    info = ast.literal_eval(ast.parse((root / "__init__.py").read_text()).body[0].value)
    assert manifest["id"] == info["id"]
    assert manifest["name"] == info["name"]
    assert manifest["version"] == ".".join(map(str, info["version"]))
    assert manifest["blender_version_min"] == ".".join(map(str, info["blender"]))
    blender = os.environ.get("BLENDER", "blender")
    targets = json.loads((output / "wheel-targets.json").read_text())["platforms"]
    assert set(manifest["platforms"]) == set(targets)
    archives = {platform: output / f'{manifest["id"]}-{manifest["version"]}-{platform.replace("-", "_")}.zip'
                for platform in manifest["platforms"]}

    with tempfile.TemporaryDirectory(prefix="phaenotyp-extension-") as temporary:
        stage = Path(temporary) / "source"
        stage.mkdir()
        # Explicit runtime inputs: no Git data, caches, testing ZIPs or build scripts.
        for source in sorted(root.glob("*.py")):
            code = source.read_text(encoding="utf-8")
            removed_symbols = {
                "run_fea_fd", "prepare_fea_fd", "interweave_results_fd",
                "approximate_sectional", "optimize_approximate", "forces_fd",
                "optimization_fd", "selection_key_fd", "report_combined",
                "WM_OT_optimize_approximate", "WM_OT_report_combined",
            }
            for node in ast.walk(ast.parse(code)):
                identifier = (node.id if isinstance(node, ast.Name) else
                              node.attr if isinstance(node, ast.Attribute) else
                              node.name if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else None)
                if identifier in removed_symbols:
                    raise ValueError(f"Removed solver symbol in {source.name}: {identifier}")
            if "Oliver Natt" in code or "pyph.de" in code:
                raise ValueError(f"Removed solver source reference in {source.name}")
            code = code.replace("from phaenotyp import ", "from . import ")
            if source.name == "__init__.py":
                # The manifest supplies extension metadata. Keep internal version uses.
                code = code.replace("bl_info", "_legacy_info")
            ast.parse(code, filename=source.name)
            (stage / source.name).write_text(code, encoding="utf-8")
        for name in ("sorttable",):
            shutil.copytree(root / name, stage / name,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
        shutil.copytree(root / "LICENSES", stage / "LICENSES")
        build_solver(stage)
        assert (stage / WHEEL).read_bytes() == (output / "wheels" / WHEEL).read_bytes()
        (stage / WHEEL).unlink()
        wheels = manifest["wheels"]
        expected_hashes = dict(line.split(maxsplit=1)[::-1] for line in
                               (output / "WHEELS-SHA256SUMS").read_text().splitlines())
        for wheel in wheels:
            relative = wheel.removeprefix("./")
            source = output / relative
            if hashlib.sha256(source.read_bytes()).hexdigest() != expected_hashes[relative]:
                raise ValueError(f"Wheel checksum mismatch: {source}")
            (stage / relative).parent.mkdir(exist_ok=True)
            shutil.copy2(source, stage / relative)
        for name in ("setup.blend", "LICENCE.md", "README.md", "ASSET-LICENSE.txt",
                     "THIRD-PARTY-NOTICES.txt"):
            shutil.copy2(root / name, stage / name)
        shutil.copy2(manifest_path, stage / "blender_manifest.toml")
        for source in stage.rglob("*.py"):
            ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        subprocess.run([blender, "--factory-startup", "--command", "extension", "build",
                        "--source-dir", str(stage), "--output-dir", str(output),
                        "--split-platforms"], check=True)
    checksums = []
    requirements = dict(line.strip().lower().replace("_", "-").split("==") for line in
                        (output / "requirements-wheels.txt").read_text().splitlines()
                        if line.strip() and not line.startswith("#"))
    requirements.pop("numpy")  # Keep Blender's bundled NumPy.
    requirements["pynitefea"] = VERSION
    for platform, archive in archives.items():
        subprocess.run([blender, "--factory-startup", "--command", "extension", "validate",
                        str(archive)], check=True)
        with zipfile.ZipFile(archive) as package:
            assert package.testzip() is None
            names = set(package.namelist())
            assert not any(name.startswith("Pynite/") for name in names)
            assert {"blender_manifest.toml", "__init__.py", "setup.blend",
                    "sorttable/sorttable.js", "ASSET-LICENSE.txt",
                    "LICENSES/CC0-1.0.txt", "THIRD-PARTY-NOTICES.txt",
                    "LICENSES/wheel-inventory.json", "LICENSES/Sorttable.txt",
                    "LICENSES/Sorttable-Dean-Edwards-MIT.txt"} <= names
            assert not any("__pycache__" in name or name.endswith((".pyc", ".zip"))
                           for name in names)
            built = tomllib.loads(package.read("blender_manifest.toml").decode())
            generated = built["build"]["generated"]
            assert generated["platforms"] == [platform]
            actual_wheels = {name for name in names if name.startswith("wheels/") and name.endswith(".whl")}
            assert actual_wheels == {p.removeprefix("./") for p in generated["wheels"]}
            distributions = {}
            for wheel_path in actual_wheels:
                distribution, version, *_ = Path(wheel_path).name.split("-")
                distribution = distribution.replace("_", "-").lower()
                assert distribution not in distributions, f"Duplicate {distribution} for {platform}"
                distributions[distribution] = version
                assert package.read(wheel_path) == (output / wheel_path).read_bytes()
                wheel_tag = Path(wheel_path).stem.rsplit("-", 1)[-1]
                if wheel_tag != "any":
                    if platform == "linux-x64":
                        assert "manylinux" in wheel_tag and "x86_64" in wheel_tag
                    elif platform == "windows-x64":
                        assert wheel_tag == "win_amd64"
                    elif platform == "macos-arm64":
                        assert "macosx" in wheel_tag and ("arm64" in wheel_tag or "universal2" in wheel_tag)
            assert distributions == requirements, (platform, distributions, requirements)
        checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
        checksums.append(f"{checksum}  {archive.name}\n")
        print(f"Built and validated: {archive} ({len(actual_wheels)} wheels)")
    (output / "SHA256SUMS").write_text("".join(checksums), encoding="ascii")
    # Remove the obsolete Linux-only candidate once all platform packages passed.
    old = output / f'{manifest["id"]}-{manifest["version"]}.zip'
    if old.exists():
        old.unlink()
    print("Submission blockers remain; see Extension/PRUEFUNG.txt")


if __name__ == "__main__":
    main()
