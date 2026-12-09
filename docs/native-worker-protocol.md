# Native worker protocol

The verified worker returns `{"build":"speech-worker-0.2.0","protocol":2}`
from `--self-test`. Passing two model paths to that command validates that
both load. Anki starts a verified executable with `--run MODEL VAD` and sends
one UTF-8 JSON object per line. Each line is limited to 16,384 bytes including
the newline. The envelope contains `v` (2), `type`, `request_id`,
`session_id` and an object `payload`. Only one worker job runs at a time.

| Request | Payload | Normal response |
| --- | --- | --- |
| `configure` | `language`, `microphone`, `auto_stop_silence_ms`, `max_record_seconds` | `status:initializing`, then `status:model_ready` with `model_load_ms` |
| `record_start` | Empty | `status:recording`, `status:transcribing`, then `transcript` with text, language and timings |
| `record_cancel` or `record_stop` | `record_request_id` in the same session | A terminal response for the targeted recording |
| `shutdown` | Empty | Child process exits |

Terminals use the original job identity. The controller discards messages from
unrelated requests and sessions and terminates an unresponsive child. The
worker bounds transcript text to 4,096 UTF-8 bytes. Diagnostics use separate
bounded invocations of `--devices` (enumeration only) and `--microphone-test
MODEL VAD` (explicit capture, with no text returned).
