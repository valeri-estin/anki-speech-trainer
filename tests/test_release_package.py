import json
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile


def test_stable_package_includes_verified_desktop_catalog(tmp_path):
    root = Path(__file__).resolve().parents[1]

    for folder in ("scripts", "anki_speech_trainer"):
        shutil.copytree(
            root / folder,
            tmp_path / folder,
            ignore=shutil.ignore_patterns("__pycache__", "meta.json", "runtime", "*.bin", "*.zip"),
        )
    shutil.copyfile(root / "LICENSE", tmp_path / "LICENSE")
    subprocess.run([sys.executable, "scripts/build_addon.py"], cwd=tmp_path, check=True)
    with ZipFile(next((tmp_path / "dist").glob("*.ankiaddon"))) as archive:
        catalog = json.loads(archive.read("runtime_catalog.json"))
        assert set(catalog) == {"linux-x86_64", "windows-x86_64", "darwin-arm64", "darwin-x86_64"}
        assert len(catalog["linux-x86_64"]) == 2
        assert catalog == json.loads(
            (root / "anki_speech_trainer/runtime_catalog.json").read_text()
        )
