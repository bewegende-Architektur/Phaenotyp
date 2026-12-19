"""Reproducibly package the local MIT-licensed solver without PDF reporting."""
import base64
import hashlib
from pathlib import Path
import zipfile

VERSION = "3.2.0+phaenotyp.1"
STEM = f"pynitefea-{VERSION}"
WHEEL = f"{STEM}-py3-none-any.whl"


def build_solver(destination):
    source = Path(__file__).resolve().parents[1] / "Pynite"
    files = {f"Pynite/{p.name}": p.read_bytes() for p in sorted(source.glob("*.py"))
             if p.name != "Reporting.py"}
    info = STEM + ".dist-info"
    files[f"{info}/LICENSE"] = (source / "LICENSE").read_bytes()
    files[f"{info}/METADATA"] = f"""Metadata-Version: 2.1
Name: PyNiteFEA
Version: {VERSION}
Author: D. Craig Brinck
License: MIT
Requires-Python: >=3.11
Requires-Dist: numpy
Requires-Dist: scipy
Requires-Dist: matplotlib

Phänotyp solver build from PyNiteFEA 3.2.0. Relative imports, lazy optional
dependencies and compatibility tested with Blender's NumPy 2.3.4.
Upstream HTML/PDF reporting and templates omitted.
""".encode()
    files[f"{info}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: phaenotyp\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    record = ""
    for path, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        record += f"{path},sha256={digest},{len(data)}\n"
    files[f"{info}/RECORD"] = (record + f"{info}/RECORD,,\n").encode()
    destination.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(destination / WHEEL, "w") as archive:
        for path, data in files.items():
            if b"wkhtmltopdf" in data.lower():
                raise ValueError(path)
            archive.writestr(zipfile.ZipInfo(path), data)


if __name__ == "__main__":
    build_solver(Path(__file__).parent / "wheels")
