from __future__ import annotations

import hashlib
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
    monkeypatch.setattr(runtime, "bundle_for_host", lambda: bundle)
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
    ],
)
def test_url_policy(url):
    with pytest.raises(runtime.RuntimeUnavailable, match="download"):
        runtime._checked_url(url)
