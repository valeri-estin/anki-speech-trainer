"""Create a native ZIP and pinned catalog fragment for a release build."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

PLATFORMS = {
    "linux-x86_64": {"glibc": [2, 35]},
    "windows-x86_64": {"minimum_build": 19044},
    "darwin-arm64": {"minimum_os": [13, 0]},
    "darwin-x86_64": {"minimum_os": [13, 0]},
}
WHISPER = "ggml-base-q5_1.bin"
VAD = "ggml-silero-v6.2.0.bin"
MODELS = {
    WHISPER: {
        "url": "https://huggingface.co/ggerganov/whisper.cpp/resolve/"
        "c521a4b02f422512d734391fdf08bb08c0862f68/" + WHISPER,
        "size": 59707625,
        "sha256": "422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898",
    },
    VAD: {
        "url": "https://huggingface.co/ggml-org/whisper-vad/resolve/"
        "9ffd54a1e1ee413ddf265af9913beaf518d1639b/" + VAD,
        "size": 885098,
        "sha256": "2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987",
    },
}


def describe(path: Path) -> dict:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return {"sha256": digest.hexdigest(), "size": path.stat().st_size}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=PLATFORMS)
    parser.add_argument("worker", type=Path)
    parser.add_argument("dependencies", type=Path, help="CMake _deps directory")
    parser.add_argument("output", type=Path)
    parser.add_argument("--avx2", action="store_true", help="Package a Linux AVX2 build")
    args = parser.parse_args()
    if args.avx2 and args.target != "linux-x86_64":
        parser.error("--avx2 currently requires the linux-x86_64 target")
    args.output.mkdir(parents=True, exist_ok=True)
    variant = "-avx2" if args.avx2 else ""
    package = args.output / f"speech-worker-0.2.0-{args.target}{variant}.zip"
    executable = "speech-worker.exe" if args.target.startswith("windows") else "speech-worker"
    licenses = {
        f"LICENSE-{name}.txt": args.dependencies / f"{name}-src" / filename
        for name, filename in (
            ("whisper", "LICENSE"),
            ("miniaudio", "LICENSE"),
            ("json", "LICENSE.MIT"),
        )
    }
    licenses["LICENSE-project.txt"] = Path(__file__).resolve().parents[1] / "LICENSE"
    payload = {executable: args.worker, **licenses}
    with ZipFile(package, "w", compression=ZIP_DEFLATED) as archive:
        for name, path in payload.items():
            archive.write(path, name)
    bundle = {
        args.target: {
            **PLATFORMS[args.target],
            "cpu_features": ["avx", "avx2", "fma", "f16c", "bmi2"] if args.avx2 else [],
            "protocol": 2,
            "build": "speech-worker-0.2.0",
            "executable": executable,
            "archive": {
                **describe(package),
                "url": "https://github.com/valeri-estin/anki-speech-trainer/"
                f"releases/download/v0.2.0/{package.name}",
            },
            "files": {name: describe(path) for name, path in payload.items()},
            "models": MODELS,
            "whisper": WHISPER,
            "vad": VAD,
        },
    }
    fragment = args.output / f"catalog-{args.target}{variant}.json"
    fragment.write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
