"""Install a candidate with Anki and exercise real assets using HTTPS or local fixtures."""

import argparse
import importlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("addon", type=Path)
    parser.add_argument("assets", type=Path, nargs="?", help="local fixture directory")
    args = parser.parse_args()
    from aqt.addons import AddonManager, InstallOk
    from aqt.qt import QAction, QApplication, QProcess

    app = QApplication([])
    with tempfile.TemporaryDirectory() as directory:

        class Manager(AddonManager):
            def addonsFolder(self, *parts):
                return str(Path(directory).joinpath(*parts))

        manager = Manager(SimpleNamespace(form=SimpleNamespace(actionAdd_ons=QAction())))
        if not isinstance(manager.install(str(args.addon.resolve())), InstallOk):
            raise RuntimeError("Anki rejected the candidate package")
        sys.path.insert(0, directory)
        runtime = importlib.import_module("anki_speech_trainer.native_runtime")
        assert runtime.ROOT.parent == Path(directory)

        def local_transport(entry, target, _cancelled, _progress):
            shutil.copyfile(args.assets / entry["url"].split("/")[-1], target)
            runtime._verify(target, entry)

        if args.assets is not None:
            runtime._download = local_transport
        runtime.install_runtime(runtime.bundle_for_host(), lambda: False, lambda _size: None)
        initial = runtime.installed_runtime()
        if not isinstance(manager.install(str(args.addon.resolve())), InstallOk):
            raise RuntimeError("Anki rejected candidate reinstallation")
        if runtime.installed_runtime() != initial:
            raise RuntimeError("Anki did not preserve the verified runtime on reinstallation")
        worker, model, vad = runtime.installed_runtime()
        process = QProcess()
        process.start(str(worker), ["--run", str(model), str(vad)])
        if not process.waitForStarted(5000):
            raise RuntimeError("Qt could not start the verified worker")
        try:
            request = {
                "v": 2,
                "type": "configure",
                "request_id": "1",
                "session_id": "1",
                "payload": {
                    "language": "it",
                    "auto_stop_silence_ms": 800,
                    "max_record_seconds": 12,
                },
            }
            process.write(json.dumps(request).encode() + b"\n")
            response = b""
            while b"model_ready" not in response:
                if not process.waitForReadyRead(5000):
                    raise RuntimeError("The verified worker did not report readiness")
                response += bytes(process.readAllStandardOutput())
            messages = [json.loads(line) for line in response.splitlines()]
            assert [message["payload"]["state"] for message in messages] == [
                "initializing",
                "model_ready",
            ]
        finally:
            process.closeWriteChannel()
            if not process.waitForFinished(3000):
                process.kill()
                process.waitForFinished(3000)
    app.processEvents()
    print("Anki candidate installation, verified activation and offline Qt startup passed.")


if __name__ == "__main__":
    main()
