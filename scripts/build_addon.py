"""Build a minimal, installable Anki Speech Trainer archive."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
ADDON_ROOT = ROOT / "anki_speech_trainer"


def runtime_files() -> list[Path]:
    files = [
        *ADDON_ROOT.glob("*.py"),
        ADDON_ROOT / "worker" / "__init__.py",
        ADDON_ROOT / "worker" / "protocol.py",
        ADDON_ROOT / "config.json",
        ADDON_ROOT / "config.md",
        ADDON_ROOT / "manifest.json",
        ADDON_ROOT / "user_files" / "README.txt",
    ]
    if any(file.is_symlink() or not file.is_file() for file in files):
        raise RuntimeError("The add-on includes a missing or invalid runtime file")
    return sorted(files)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, action="append", default=[])
    parser.add_argument("--candidate", action="store_true")
    parser.add_argument("--candidate-version", default="0.2.0-rc.1")
    args = parser.parse_args()
    catalog: dict[str, list[dict]] = {}
    for path in args.catalog:
        fragment = json.loads(path.read_text(encoding="utf-8"))
        for target, entry in fragment.items():
            variants = catalog.setdefault(target, [])
            requirements = set(entry.get("cpu_features", []))
            if any(set(existing.get("cpu_features", [])) == requirements for existing in variants):
                parser.error(f"Duplicate CPU variant for {target}")
            variants.append(entry)
    manifest = json.loads((ADDON_ROOT / "manifest.json").read_text(encoding="utf-8"))
    if not args.candidate and not args.catalog:
        catalog = json.loads((ADDON_ROOT / "runtime_catalog.json").read_text(encoding="utf-8"))
        if not catalog:
            parser.error("Stable builds require a populated runtime catalog")
    if args.candidate:
        if not catalog:
            parser.error("--candidate requires at least one --catalog")
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+-rc\.[0-9]+", args.candidate_version):
            parser.error("--candidate-version must use X.Y.Z-rc.N")
        manifest["human_version"] = args.candidate_version
    version = manifest["human_version"]
    output = ROOT / "dist" / f"anki-speech-trainer-{version}.ankiaddon"
    output.parent.mkdir(exist_ok=True)

    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for file in runtime_files():
            name = file.relative_to(ADDON_ROOT).as_posix()
            if name == "manifest.json":
                archive.writestr(name, json.dumps(manifest, indent=2) + "\n")
            else:
                archive.write(file, name)
        archive.write(ROOT / "LICENSE", "LICENSE")
        archive.writestr("runtime_catalog.json", json.dumps(catalog, indent=2) + "\n")

    with ZipFile(output) as archive:
        names = set(archive.namelist())
    required = {"__init__.py", "config.json", "manifest.json", "runtime_catalog.json", "LICENSE"}
    if not required.issubset(names):
        raise RuntimeError(f"Invalid add-on archive; missing {sorted(required - names)}")
    print(output)


if __name__ == "__main__":
    main()
