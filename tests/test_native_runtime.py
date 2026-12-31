from __future__ import annotations

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from anki_speech_trainer import native_runtime as runtime


def entry(data: bytes) -> dict:
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def test_install_activation_and_failed_repair(monkeypatch, tmp_path):
    payload = b"worker"
    archive = tmp_path / "bundle.zip"
    with ZipFile(archive, "w") as output:
        output.writestr("worker", payload)
    model = b"model"
    bundle = {
        "archive": entry(archive.read_bytes()),
        "files": {"worker": entry(payload)},
        "models": {"model": entry(model), "vad": entry(model)},
        "executable": "worker",
        "whisper": "model",
        "vad": "vad",
    }

    def download(expected, target, cancelled, progress):
        data = archive.read_bytes() if target.suffix == ".zip" else model
        target.write_bytes(data)
        runtime._verify(target, expected)

    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    monkeypatch.setattr(runtime, "_compatible_bundles", lambda _path: [bundle])
    monkeypatch.setattr(runtime, "_download", download)
    monkeypatch.setattr(
        runtime.subprocess,
        "run",
        lambda *args, **kwargs: type(
            "Result",
            (),
            {"stdout": b'{"build":"speech-worker-0.2.0","protocol":2}'},
        )(),
    )
    runtime.install_runtime(bundle, lambda: False, lambda _size: None)
    executable, model_path, vad = runtime.installed_runtime()
    assert executable.read_bytes() == payload
    assert model_path.read_bytes() == vad.read_bytes() == model

    with ZipFile(archive, "w") as output:
        output.writestr("../worker", payload)
    with pytest.raises(runtime.RuntimeUnavailable, match="integrity"):
        runtime.install_runtime(bundle, lambda: False, lambda _size: None)
    assert runtime.installed_runtime()[0] == executable
    executable.write_bytes(b"tampered")
    with pytest.raises(runtime.RuntimeUnavailable, match="integrity"):
        runtime.installed_runtime()


def test_unpack_rejects_unexpected_path(tmp_path: Path):
    archive = tmp_path / "unsafe.zip"
    with ZipFile(archive, "w") as output:
        output.writestr("../worker", b"data")
    with pytest.raises(runtime.RuntimeUnavailable, match="integrity"):
        runtime._unpack(archive, tmp_path, {"worker": entry(b"data")})


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/x",
        "https://github.com.evil.example/x",
        "https://a@github.com/x",
        "https://us.aws.cdn.hf.co.evil.example/model.bin",
    ],
)
def test_url_policy(url):
    with pytest.raises(runtime.RuntimeUnavailable, match="download"):
        runtime._checked_url(url)



def test_pinned_model_download_accepts_the_hugging_face_cdn():
    url = "https://us.aws.cdn.hf.co/download/model.bin"
    assert runtime._checked_url(url) == url


@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        ("sse4_2 avx avx2 fma f16c bmi2", True),
        ("sse4_2 avx fma f16c bmi2", False),
        ("sse4_2 avx avx2 fma f16c bmi2\nflags : sse4_2", False),
    ],
)
def test_linux_runtime_checks_required_features_on_each_cpu(monkeypatch, flags, expected):
    monkeypatch.setattr(runtime, "supported_target", lambda: "linux-x86_64")
    monkeypatch.setattr(runtime.platform, "libc_ver", lambda: ("glibc", "2.41"))
    monkeypatch.setattr(Path, "read_text", lambda _path: f"flags : {flags}")
    bundle = {
        "protocol": 2,
        "build": runtime.BUILD,
        "glibc": [2, 35],
        "cpu_features": ["avx", "avx2", "fma", "f16c", "bmi2"],
    }
    assert runtime.compatible(bundle) is expected


@pytest.mark.parametrize(
    ("features", "expected"),
    [
        ("sse4_2 avx avx2 fma f16c bmi2", "optimized"),
        ("sse4_2", "portable"),
    ],
)
def test_catalog_prefers_avx2_and_falls_back_to_portable(monkeypatch, tmp_path, features, expected):
    target = "linux-x86_64"
    common = {"protocol": 2, "build": runtime.BUILD, "glibc": [2, 35]}
    catalog = tmp_path / "catalog.json"
    catalog.write_text(
        json.dumps(
            {
                target: [
                    dict(common, executable="portable"),
                    dict(
                        common,
                        executable="optimized",
                        cpu_features=["avx", "avx2", "fma", "f16c", "bmi2"],
                    ),
                ]
            }
        )
    )
    monkeypatch.setattr(runtime, "CATALOG", catalog)
    monkeypatch.setattr(runtime, "supported_target", lambda: target)
    monkeypatch.setattr(runtime.platform, "libc_ver", lambda: ("glibc", "2.41"))
    read = Path.read_text
    monkeypatch.setattr(
        Path,
        "read_text",
        lambda path, *args, **kwargs: (
            f"flags : {features}" if path == Path("/proc/cpuinfo") else read(path, *args, **kwargs)
        ),
    )
    assert runtime.bundle_for_host()["executable"] == expected


@pytest.mark.parametrize("code", [5, 577, 1260, 4551, 2, 193])
def test_worker_start_distinguishes_policy_from_other_errors(monkeypatch, code):
    def denied(*args, **kwargs):
        error = OSError()
        error.winerror = code
        raise error

    monkeypatch.setattr(runtime.subprocess, "run", denied)
    with pytest.raises(runtime.RuntimeUnavailable) as failure:
        runtime.run_worker(["speech-worker.exe", "--self-test"])
    assert str(failure.value) == ("windows_block" if code in {5, 577, 1260, 4551} else "start")
