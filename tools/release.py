"""Create deterministic local ZIPs using only the named release inputs."""

import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parents[1]
component = "custom_components/radon_intelligence"
manifest = json.loads((root / component / "manifest.json").read_text())
version = manifest["version"]
name = f"radon-intelligence-{version}"
out = root / "releases"
personal = root / "private"
install = [
    p.relative_to(root).as_posix()
    for spec in (
        "*.py",
        "manifest.json",
        "strings.json",
        "translations/en.json",
        "services.yaml",
        "brand/icon.png",
        "brand/icon@2x.png",
        "brand/dark_icon.png",
        "brand/dark_icon@2x.png",
        "www/mark.svg",
        "www/radon.js",
    )
    for p in (root / component).glob(spec)
]
sources = install + [
    ".gitattributes",
    ".github/workflows/validate.yml",
    ".gitignore",
    "README.md",
    "PRODUCT_REQUIREMENTS.md",
    "ARCHITECTURE.md",
    "IMPLEMENTATION_STATUS.md",
    "CHANGELOG.md",
    "TEST_PLAN.md",
    "TEST_RESULTS.md",
    "hacs.json",
    "pyproject.toml",
    "requirements-test.txt",
    "frontend/radon.js",
    "blueprints/radon_notice.yaml",
    "blueprints/radon_report.yaml",
    "dashboards/radon.yaml",
    "dashboards/assist-sentences.yaml",
    "docs/CONTROL.md",
    "docs/HANDBOOK.md",
    "docs/DATA.md",
    "docs/RELEASE.md",
    "docs/overview.png",
    "docs/mobile.png",
    "tools/strings.py",
    "tools/release.py",
    "tests/test_engine.py",
    "tests/test_extended.py",
    "tests/volume.py",
    "tests/browser.py",
    "tests/core_smoke.py",
]
household = ["SETUP.md", "HISTORY.md", "validation.txt", "dashboard.yaml", "routine_reports.yaml"]


def package(folder, base, kind, files):
    dest = folder / f"{name}-{kind}.zip"
    with ZipFile(dest, "w", compression=ZIP_DEFLATED) as z:
        for f in sorted(files):
            path = base / f
            if (
                not path.is_file()
                or path.is_symlink()
                or not path.resolve().is_relative_to(base)
                or not path.stat().st_size
            ):
                raise ValueError(f"Missing or unsafe release input {f}")
            item = ZipInfo(f, (2026, 1, 1, 0, 0, 0))
            item.external_attr = 0o100644 << 16
            z.writestr(item, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(dest) as z:
        assert z.testzip() is None and sorted(z.namelist()) == sorted(set(files))
        for f in files:
            assert z.read(f) == (base / f).read_bytes()
        if kind != "private":
            assert json.loads(z.read(component + "/manifest.json")) == manifest
            assert all(
                not f.startswith(("/", ".dev/", "private/"))
                and ".." not in f
                and "__pycache__" not in f
                for f in files
            )
            assert z.read(component + "/www/radon.js") == (root / "frontend/radon.js").read_bytes()
        if kind == "install":
            assert all(f.startswith(component + "/") for f in files)
    print(dest.name, len(files), "files", dest.stat().st_size, "bytes")
    return hashlib.sha256(dest.read_bytes()).hexdigest() + "  " + dest.name + "\n"


if __name__ == "__main__":
    out.mkdir(exist_ok=True)
    sums = package(out, root, "install", install) + package(out, root, "source", sources)
    (out / "SHA256SUMS").write_text(sums)
    if (personal / "SETUP.md").exists():
        (personal / "SHA256SUMS").write_text(package(personal, personal, "private", household))
