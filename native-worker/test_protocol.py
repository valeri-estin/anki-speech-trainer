"""Exercise the native JSONL contract without loading models or using a microphone."""

import json
import subprocess
import sys


def main() -> None:
    worker = sys.argv[1]
    command = [worker, "--run", "missing-model", "missing-vad"]
    request = {
        "v": 2,
        "type": "configure",
        "request_id": "configure-1",
        "session_id": "card-1",
        "payload": {
            "language": "invalid",
            "auto_stop_silence_ms": 800,
            "max_record_seconds": 12,
        },
    }
    # Keep stdin open until the asynchronous response arrives, as Anki does.
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        assert process.stdin is not None
        assert process.stdout is not None
        try:
            process.stdin.write(b"!" * 16_384 + b"\n{bad json\n\xff\n")
            process.stdin.write(json.dumps(request).encode() + b"\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == {
                "v": 2,
                "type": "error",
                "request_id": "configure-1",
                "session_id": "card-1",
                "payload": {"code": "recognition_unavailable"},
            }
            process.stdin.close()
            assert process.wait(timeout=5) == 0
        finally:
            if process.poll() is None:
                process.kill()


if __name__ == "__main__":
    main()
