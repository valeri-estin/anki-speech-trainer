"""Non-blocking reviewer controller backed by Anki's QProcess."""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aqt.qt import QProcess, QProcessEnvironment, QTimer

from .localization import language_from_config, text
from .matching import Comparison, compare
from .native_runtime import PROTOCOL, RuntimeUnavailable, installed_runtime, process_environment
from .review_state import ReviewSession, ReviewState
from .worker.protocol import RESPONSE_TYPES, LineBuffer, ProtocolError, decode_line, encode

_SOUND_TAG = re.compile(r"\[sound:[^\]]+\]", re.IGNORECASE)
_LANGUAGE_CODE = re.compile(r"[a-z]{2,3}")


@dataclass(frozen=True)
class CardMapping:
    expected: str
    alternatives: tuple[str, ...]
    language: str = "it"


class ReviewController:
    """The sole owner of visible widget state and worker requests."""

    MODEL_READY_TIMEOUT_MS = 120_000
    RECORDING_RESULT_TIMEOUT_MS = 90_000

    def __init__(self, mw: Any) -> None:
        self.mw = mw
        self.session = ReviewSession()
        self.mapping: CardMapping | None = None
        self.process: QProcess | None = None
        self._buffer = LineBuffer()
        self._cancel_wait = None
        self._launch_token = None
        self._request_counter = 0
        self._pending_start = False
        self._configure_request_id: str | None = None
        self._active_record_request_id: str | None = None
        self._timed_out_process: QProcess | None = None
        self._shutting_down = False

    def config(self) -> dict[str, Any]:
        config = self.mw.addonManager.getConfig(__package__) or {}
        return config if isinstance(config, dict) else {}

    def ui_language(self) -> str:
        return language_from_config(self.config()) if hasattr(self, "mw") else "en"

    def copy(self, key: str, **values: Any) -> str:
        return text(key, self.ui_language(), **values)

    def mapping_for_card(self, card: Any) -> CardMapping | None:
        config = self.config()
        if not config.get("enabled", True):
            return None
        note = card.note()
        note_type = note.note_type()
        if note_type.get("type") == 1:  # Cloze target extraction is intentionally unsupported.
            return None
        note_type_name = note_type.get("name")
        default_language = config.get("language", "it")
        if not self._is_language_code(default_language):
            return None
        for raw_mapping in config.get("notetype_mappings", []):
            if (
                not isinstance(raw_mapping, dict)
                or raw_mapping.get("notetype_name") != note_type_name
            ):
                continue
            configured_template = raw_mapping.get("card_template_name")
            if configured_template is not None:
                if not isinstance(configured_template, str) or not configured_template:
                    continue
                if self._card_template_name(card) != configured_template:
                    continue
            language = raw_mapping.get("language", default_language)
            if not self._is_language_code(language):
                continue
            answer_field = raw_mapping.get("answer_field")
            alternatives_field = raw_mapping.get("alternatives_field")
            if not isinstance(answer_field, str) or answer_field not in note:
                return None
            expected = self._plaintext(note[answer_field])
            alternatives: tuple[str, ...] = ()
            if isinstance(alternatives_field, str) and alternatives_field in note:
                alternatives = tuple(
                    value
                    for value in (
                        self._plaintext(line) for line in note[alternatives_field].splitlines()
                    )
                    if value
                )
            return (
                CardMapping(expected=expected, alternatives=alternatives, language=language)
                if expected
                else None
            )
        return None

    @staticmethod
    def _card_template_name(card: Any) -> str | None:
        """Return the stable template name instead of relying on its ordinal."""
        try:
            template = card.template()
        except (AttributeError, TypeError):
            return None
        name = template.get("name") if isinstance(template, dict) else None
        return name if isinstance(name, str) else None

    @staticmethod
    def _is_language_code(value: object) -> bool:
        return isinstance(value, str) and _LANGUAGE_CODE.fullmatch(value) is not None

    @staticmethod
    def _plaintext(value: str) -> str:
        from anki.utils import strip_html

        return _SOUND_TAG.sub("", strip_html(value)).strip()

    def did_show_question(self, card: Any) -> None:
        self.cancel_current()
        self.mapping = self.mapping_for_card(card)
        self.session.begin_card(card.id, self.mapping is not None)
        self._pending_start = False

    def did_show_answer(self, _card: Any) -> None:
        self.cancel_current()

    def handle_action(self, action: str) -> bool:
        if not self.session.mapped:
            return False
        if action == "start":
            self.start()
            return True
        if action in {"stop", "cancel"}:
            self.cancel_current()
            return True
        return False

    def start(self) -> None:
        if self.session.state in {
            ReviewState.WORKER_STARTING,
            ReviewState.RECORDING,
            ReviewState.TRANSCRIBING,
        }:
            return
        if self._cancel_wait is not None:
            self._render_status("error", self.copy("error.worker_stopping"))
            return
        if self.process is not None and self.process is self._timed_out_process:
            self._render_status("error", self.copy("error.worker_stopping"))
            return
        self._pending_start = True
        self.session.start_worker()
        self._render_status("worker_starting")
        if self.process is None or self.process.state() == QProcess.ProcessState.NotRunning:
            self._start_process()
            return
        if self.process.state() == QProcess.ProcessState.Running:
            self._configure_worker()

    def _configure_worker(self) -> None:
        """Configure only after Qt has confirmed that stdin is writable."""
        if not self.session.mapped or not self._pending_start:
            return
        self._configure_request_id = self._send("configure", self._worker_payload())
        if self._configure_request_id is not None and self.process is not None:
            self._schedule_timeout(
                self.process, self._configure_request_id, self.MODEL_READY_TIMEOUT_MS
            )

    def _start_process(self) -> None:
        token = object()
        self._launch_token = token
        self.mw.taskman.run_in_background(
            installed_runtime, lambda future: self._runtime_checked(future, token)
        )

    def _runtime_checked(self, future, token: object) -> None:
        if self._shutting_down or not self._pending_start or token is not self._launch_token:
            return
        self._launch_token = None
        try:
            executable, model, vad = future.result()
        except (RuntimeUnavailable, OSError):
            from .runtime_dialog import show_setup

            self._pending_start = False
            self.session.error()
            self._render_status("error", self.copy("runtime.setup_required"))
            show_setup(self.mw)
            return
        process = QProcess(self.mw)
        environment = QProcessEnvironment()
        for key, value in process_environment().items():
            environment.insert(key, value)
        process.setProcessEnvironment(environment)
        process.setWorkingDirectory(str(executable.parent))
        self._buffer = LineBuffer()
        process.readyReadStandardOutput.connect(lambda: self._read_stdout(process))
        process.readyReadStandardError.connect(lambda: self._read_stderr(process))
        process.started.connect(lambda: self._process_started(process))
        process.errorOccurred.connect(lambda error: self._process_error(process, error))
        process.finished.connect(
            lambda exit_code, status: self._process_finished(process, exit_code, status)
        )
        self.process = process
        process.start(str(executable), ["--run", str(model), str(vad)])

    def _process_started(self, process: QProcess) -> None:
        """Send configuration after QProcess leaves Starting, never optimistically before."""
        if process is self.process:
            self._configure_worker()

    def _worker_payload(self) -> dict[str, Any]:
        config = self.config()
        language = (
            self.mapping.language if self.mapping is not None else config.get("language", "it")
        )
        return {
            "language": language,
            "microphone": config.get("microphone", ""),
            "auto_stop_silence_ms": config.get("auto_stop_silence_ms", 800),
            "max_record_seconds": config.get("max_record_seconds", 12),
        }

    def _send(
        self,
        message_type: str,
        payload: dict[str, Any],
        session_id: str | None = None,
    ) -> str | None:
        if self.process is None or self.process.state() != QProcess.ProcessState.Running:
            self.session.error()
            self._render_status("error", self.copy("error.worker_unavailable"))
            return None
        self._request_counter += 1
        request_id = f"request-{self._request_counter}"
        self.process.write(
            encode(
                message_type,
                request_id,
                session_id or self.session.session_id,
                payload,
                version=PROTOCOL,
            )
        )
        return request_id

    def _schedule_timeout(self, process: QProcess, request_id: str, timeout_ms: int) -> None:
        session_id = self.session.session_id
        QTimer.singleShot(
            timeout_ms,
            lambda: self._request_timed_out(process, session_id, request_id),
        )

    def _request_timed_out(self, process: QProcess, session_id: str, request_id: str) -> None:
        """Fail a single unresponsive worker request without touching a newer session/process."""
        if process is not self.process or not self.session.accepts(session_id):
            return
        if request_id not in {self._configure_request_id, self._active_record_request_id}:
            return
        self._pending_start = False
        self._configure_request_id = None
        self._active_record_request_id = None
        self._timed_out_process = process
        self.session.error()
        self._render_status("error", self.copy("error.worker_timeout"))
        self._terminate_if_running(process)

    def _read_stdout(self, process: QProcess) -> None:
        if process is not self.process:
            process.readAllStandardOutput()
            return
        try:
            lines = self._buffer.feed(bytes(process.readAllStandardOutput()))
            for line in lines:
                self._handle_message(
                    decode_line(line, allowed_types=RESPONSE_TYPES, version=PROTOCOL)
                )
        except ProtocolError:
            self.session.error()
            self._render_status("error", self.copy("error.worker_response"))

    def _read_stderr(self, process: QProcess) -> None:
        if process is not self.process:
            process.readAllStandardError()
            return
        # Diagnostics are not displayed or persisted because they may contain device details.
        process.readAllStandardError()

    def _handle_message(self, message: Any) -> None:
        if getattr(self, "_cancel_wait", None) == (
            self.process,
            message.session_id,
            message.request_id,
        ) and message.type in {"cancelled", "transcript", "error"}:
            self._cancel_wait = None
        if not self.session.accepts(message.session_id):
            return
        if message.type == "status":
            state = message.payload.get("state")
            if state == "model_ready":
                if message.request_id != self._configure_request_id:
                    return
                self._configure_request_id = None
                self.session.worker_ready()
                if self._pending_start:
                    self._pending_start = False
                    self._active_record_request_id = self._send("record_start", {})
                    if self._active_record_request_id is not None and self.process is not None:
                        self._schedule_timeout(
                            self.process,
                            self._active_record_request_id,
                            self.RECORDING_RESULT_TIMEOUT_MS,
                        )
                return
            if message.request_id != self._active_record_request_id:
                return
            if state == "recording":
                self.session.recording()
                self._render_status("recording")
            elif state == "transcribing":
                self.session.transcribing()
                self._render_status("transcribing")
            return
        if message.type == "transcript":
            if message.request_id != self._active_record_request_id:
                return
            self._active_record_request_id = None
            self._handle_transcript(message.payload)
            return
        if message.type == "cancelled":
            if message.request_id != self._active_record_request_id:
                return
            self._active_record_request_id = None
            self.session.cancel()
            self._render_status("ready")
            return
        if message.type == "error":
            if message.request_id not in {
                self._configure_request_id,
                self._active_record_request_id,
            }:
                return
            self._configure_request_id = None
            self._active_record_request_id = None
            self.session.error()
            self._render_status("error", self._error_text(message.payload.get("code")))

    def _handle_transcript(self, payload: dict[str, Any]) -> None:
        if self.mapping is None:
            return
        text = payload.get("text")
        comparison: Comparison = compare(
            text if isinstance(text, str) else "", self.mapping.expected, self.mapping.alternatives
        )
        if comparison.status == "uncertain":
            self.session.result()
            self._render_status("uncertain")
            return
        self.session.result()
        self._render_status(comparison.status, transcript=text if isinstance(text, str) else "")

    def _error_text(self, code: object) -> str:
        key = {
            "microphone_unavailable": "error.microphone_unavailable",
            "no_speech": "error.no_speech",
            "model_unavailable": "error.model_unavailable",
            "busy": "error.busy",
        }.get(code, "error.recognition_unavailable")
        return self.copy(key)

    def cancel_current(self) -> None:
        self._launch_token = None
        active = self._active_record_request_id
        if (
            active is not None
            and self.process is not None
            and self.process.state() == QProcess.ProcessState.Running
        ):
            process = self.process
            self._send("record_cancel", {"record_request_id": active}, self.session.session_id)
            self._cancel_wait = (process, self.session.session_id, active)
            QTimer.singleShot(1500, lambda: self._cancel_timeout(process, active))
        elif self._configure_request_id is not None and self.process is not None:
            self._timed_out_process = self.process
            self._terminate_if_running(self.process)
        self._pending_start = False
        self._configure_request_id = None
        self._active_record_request_id = None
        self.session.cancel()
        if self.session.mapped:
            self._render_status("ready")

    def _cancel_timeout(self, process: QProcess, request_id: str) -> None:
        pending = self._cancel_wait
        if pending and pending[0] is process and pending[2] == request_id:
            self._cancel_wait = None
            self._terminate_if_running(process)

    def _process_error(self, process: QProcess, error: Any) -> None:
        if (
            process is self.process
            and not self._shutting_down
            and process is not self._timed_out_process
            and self.session.mapped
        ):
            self.session.error()
            key = "error.worker_start"
            if error == QProcess.ProcessError.FailedToStart:
                self._pending_start = False
                # Qt does not expose a portable native policy error code.
                if sys.platform == "win32" and Path(process.program()).is_file():
                    key = "error.windows_start"
            self._render_status("error", self.copy(key))

    def _process_finished(self, process: QProcess, _exit_code: int, _status: Any) -> None:
        if process is not self.process:
            return
        timed_out = process is self._timed_out_process
        self.process = None
        self._cancel_wait = None
        self._configure_request_id = None
        self._active_record_request_id = None
        self._timed_out_process = None
        if (
            not self._shutting_down
            and not timed_out
            and self.session.mapped
            and self.session.state not in {ReviewState.IDLE, ReviewState.READY}
        ):
            self.session.error()
            self._render_status("error", self.copy("error.worker_finished"))

    def _render_status(
        self, state: str, message: str | None = None, transcript: str | None = None
    ) -> None:
        payload = json.dumps(
            {"state": state, "message": message, "transcript": transcript}, ensure_ascii=False
        )
        reviewer = getattr(self.mw, "reviewer", None)
        if reviewer is not None:
            reviewer.web.eval(
                f"window.AnkiSpeechTrainer && window.AnkiSpeechTrainer.update({payload});"
            )

    def shutdown(self) -> None:
        self._shutting_down = True
        self.cancel_current()
        if self.process is not None:
            process = self.process
            if process.state() == QProcess.ProcessState.Running:
                self._send("shutdown", {})
            QTimer.singleShot(2_000, lambda: self._terminate_if_running(process))

    @staticmethod
    def _terminate_if_running(process: QProcess) -> None:
        if process.state() != QProcess.ProcessState.NotRunning:
            process.terminate()
            QTimer.singleShot(1000, lambda: ReviewController._kill_if_running(process))

    @staticmethod
    def _kill_if_running(process: QProcess) -> None:
        if process.state() != QProcess.ProcessState.NotRunning:
            process.kill()

    def profile_opened(self) -> None:
        self._shutting_down = False
        self.process = None
        self.mapping = None
        self.session = ReviewSession()
        self._configure_request_id = None
        self._active_record_request_id = None
        self._timed_out_process = None
