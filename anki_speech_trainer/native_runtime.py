"""Verify and install immutable native speech runtime bundles."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
CATALOG = ROOT / "runtime_catalog.json"
BUILD = "speech-worker-0.2.0"
PROTOCOL = 2
HOSTS = {
    "github.com",
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
    "huggingface.co",
    "us.aws.cdn.hf.co",
    "cdn-lfs.huggingface.co",
    "cdn-lfs-us-1.huggingface.co",
    "cas-bridge.xethub.hf.co",
}
_INSTALL_LOCK = threading.Lock()


class RuntimeUnavailable(Exception):
    """The managed runtime is missing, incompatible, invalid or interrupted."""


def run_worker(args, **options):
    """Classify only OS errors raised while launching the verified executable."""
    try:
        return subprocess.run(args, **options)
    except OSError as exc:
        # Access denied, invalid image hash, policy restriction or system integrity.
        if getattr(exc, "winerror", None) in {5, 577, 1260, 4551}:
            raise RuntimeUnavailable("windows_block") from exc
        raise RuntimeUnavailable("start") from exc


def supported_target() -> str:
    architecture = platform.machine().lower()
    architecture = {"amd64": "x86_64", "aarch64": "arm64"}.get(architecture, architecture)
    return f"{platform.system().lower()}-{architecture}"


def compatible(bundle: dict) -> bool:
    if bundle["protocol"] != PROTOCOL or bundle["build"] != BUILD:
        return False
    if supported_target() == "linux-x86_64":
        libc, version = platform.libc_ver()
        if libc != "glibc" or tuple(map(int, version.split("."))) < tuple(bundle["glibc"]):
            return False
        required = {"sse4_2", *bundle.get("cpu_features", [])}
        processors = [
            line.partition(":")[2].split()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("flags")
        ]
        return bool(processors) and all(required.issubset(flags) for flags in processors)
    if platform.system() == "Darwin":
        version = tuple(map(int, platform.mac_ver()[0].split(".")))
        return version >= tuple(bundle["minimum_os"])
    if platform.system() == "Windows":
        build = int(platform.version().split(".")[-1])
        return build >= bundle["minimum_build"]
    return False


def _compatible_bundles(catalog_path: Path) -> list[dict]:
    try:
        entries = json.loads(catalog_path.read_text(encoding="utf-8"))[supported_target()]
        if isinstance(entries, dict):
            entries = [entries]
        bundles = [entry for entry in entries if compatible(entry)]
        if bundles:
            return sorted(
                bundles, key=lambda entry: len(entry.get("cpu_features", [])), reverse=True
            )
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise RuntimeUnavailable("unsupported")


def bundle_for_host() -> dict:
    return _compatible_bundles(CATALOG)[0]


def _hash(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise RuntimeUnavailable("integrity")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _verify(path: Path, entry: dict) -> None:
    if _hash(path) != entry["sha256"] or path.stat().st_size != entry["size"]:
        raise RuntimeUnavailable("integrity")


def _checked_url(url: str) -> str:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in HOSTS
        or parsed.username
        or parsed.password
        or parsed.port not in (443, None)
    ):
        raise RuntimeUnavailable("download")
    return url


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, _checked_url(newurl))


def _download(entry: dict, target: Path, cancelled, progress) -> None:
    opener = urllib.request.build_opener(_Redirects())
    deadline = time.monotonic() + 600
    received = 0
    with opener.open(_checked_url(entry["url"]), timeout=15) as response:
        with target.open("xb") as output:
            while True:
                if cancelled() or time.monotonic() >= deadline:
                    raise RuntimeUnavailable("cancelled" if cancelled() else "download")
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > entry["size"]:
                    raise RuntimeUnavailable("integrity")
                output.write(chunk)
                progress(len(chunk))
    _verify(target, entry)


def _unpack(archive: Path, directory: Path, files: dict) -> None:
    with ZipFile(archive) as source:
        entries = source.infolist()
        if len(entries) != len(files) or {item.filename for item in entries} != set(files):
            raise RuntimeUnavailable("integrity")
        for item in entries:
            name = item.filename
            entry = files[name]
            mode = (item.external_attr >> 16) & 0xFFFF
            if (
                name in {".", ".."}
                or "/" in name
                or "\\" in name
                or ":" in name
                or item.is_dir()
                or stat.S_IFMT(mode) not in (0, stat.S_IFREG)
                or item.file_size != entry["size"]
            ):
                raise RuntimeUnavailable("integrity")
            destination = directory / name
            with source.open(item) as stream, destination.open("xb") as output:
                shutil.copyfileobj(stream, output)
            _verify(destination, entry)


def _root() -> Path:
    root = ROOT / "user_files"
    if root.is_symlink():
        raise RuntimeUnavailable("integrity")
    return root


def process_environment() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith(("LD_", "DYLD_"))}


def _installed(directory: Path, bundle: dict) -> tuple[Path, Path, Path]:
    if directory.is_symlink():
        raise RuntimeUnavailable("integrity")
    for name, entry in bundle["files"].items():
        _verify(directory / name, entry)
    for name, entry in bundle["models"].items():
        _verify(directory / name, entry)
    return (
        directory / bundle["executable"],
        directory / bundle["whisper"],
        directory / bundle["vad"],
    )


def installed_runtime() -> tuple[Path, Path, Path]:
    bundles = _compatible_bundles(CATALOG)
    root = _root()
    try:
        pointer = root / "active-runtime"
        if pointer.is_symlink() or pointer.stat().st_size > 128:
            raise RuntimeUnavailable("integrity")
        name = pointer.read_text(encoding="ascii").strip()
        if not name.startswith("native-") or not name[7:].replace("_", "").isalnum():
            raise RuntimeUnavailable("integrity")
        for bundle in bundles:
            try:
                return _installed(root / name, bundle)
            except RuntimeUnavailable:
                continue
        raise RuntimeUnavailable("integrity")
    except OSError as exc:
        raise RuntimeUnavailable("missing") from exc


def install_runtime(bundle: dict, cancelled, progress) -> None:
    """Install a catalog entry on a background thread, preserving valid cached files."""
    if not _INSTALL_LOCK.acquire(blocking=False):
        raise RuntimeUnavailable("busy")
    try:
        root = _root()
        root.mkdir(exist_ok=True)
        required = bundle["archive"]["size"] + sum(
            item["size"] for group in ("files", "models") for item in bundle[group].values()
        )
        if shutil.disk_usage(root).free < required:
            raise RuntimeUnavailable("disk")
        stage = Path(tempfile.mkdtemp(prefix="native-", dir=root))
        committed = False
        try:
            archive = stage / "download.zip"
            _download(bundle["archive"], archive, cancelled, progress)
            _unpack(archive, stage, bundle["files"])
            archive.unlink()
            for name, entry in bundle["models"].items():
                reused = False
                for directory in root.glob("native-*"):
                    if directory == stage or directory.is_symlink() or not directory.is_dir():
                        continue
                    cached = directory / name
                    try:
                        _verify(cached, entry)
                        with cached.open("rb") as source, (stage / name).open("xb") as target:
                            shutil.copyfileobj(source, target)
                    except (RuntimeUnavailable, OSError):
                        (stage / name).unlink(missing_ok=True)
                        continue
                    progress(entry["size"])
                    reused = True
                    break
                if not reused:
                    _download(entry, stage / name, cancelled, progress)
            executable, model, vad = _installed(stage, bundle)
            executable.chmod(0o700)
            for args in (["--self-test"], ["--self-test", str(model), str(vad)]):
                if cancelled():
                    raise RuntimeUnavailable("cancelled")
                result = run_worker(
                    [str(executable), *args],
                    cwd=stage,
                    env=process_environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=45,
                    check=True,
                )
                if len(args) == 1 and json.loads(result.stdout) != {
                    "build": BUILD,
                    "protocol": PROTOCOL,
                }:
                    raise RuntimeUnavailable("integrity")
            if cancelled():
                raise RuntimeUnavailable("cancelled")
            with tempfile.NamedTemporaryFile(dir=root, delete=False, mode="w") as pointer:
                pointer.write(stage.name + "\n")
            try:
                os.replace(pointer.name, root / "active-runtime")
            finally:
                Path(pointer.name).unlink(missing_ok=True)
            committed = True
        finally:
            if not committed:
                shutil.rmtree(stage, ignore_errors=True)
    finally:
        _INSTALL_LOCK.release()
