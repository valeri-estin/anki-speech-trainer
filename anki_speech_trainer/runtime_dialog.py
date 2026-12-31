"""Anki dialogs for native setup, installation and settings."""

from __future__ import annotations

import json
import subprocess
import threading

from aqt.qt import (
    QComboBox,
    QDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSpinBox,
)

from .localization import language_from_config, text
from .native_runtime import (
    RuntimeUnavailable,
    bundle_for_host,
    install_runtime,
    installed_runtime,
    process_environment,
    run_worker,
)


def _show_launch_error(mw, language, exc):
    if not isinstance(exc, RuntimeUnavailable) or str(exc) not in {"windows_block", "start"}:
        return False
    title = text("error.worker_start", language)
    if str(exc) == "start":
        QMessageBox.warning(mw, text("runtime.setup", language), title)
        return True
    box = QMessageBox(mw)
    box.setWindowTitle(title)
    box.setText(text("runtime.windows_block", language))
    more = box.addButton(text("runtime.more", language), QMessageBox.ButtonRole.HelpRole)
    box.addButton(QMessageBox.StandardButton.Close)
    box.exec()
    if box.clickedButton() is more:
        from aqt.utils import openLink

        openLink("https://github.com/valeri-estin/anki-speech-trainer#windows")
    return True


def show_setup(mw, *, repair=False):
    language = language_from_config(mw.addonManager.getConfig(__package__) or {})

    def copy(key, **values):
        return text(f"runtime.{key}", language, **values)

    title = copy("setup")
    if getattr(mw, "_speech_installing", False):
        return
    try:
        bundle = bundle_for_host()
    except RuntimeUnavailable:
        QMessageBox.information(mw, title, copy("unavailable"))
        return
    if not repair:
        try:
            installed_runtime()
        except (RuntimeUnavailable, OSError):
            pass
        else:
            QMessageBox.information(mw, title, copy("ready"))
            return
    total = bundle["archive"]["size"] + sum(item["size"] for item in bundle["models"].values())
    disk = total + sum(item["size"] for item in bundle["files"].values())
    if QMessageBox.question(mw, title, copy("consent", total=total, disk=disk)) != (
        QMessageBox.StandardButton.Yes
    ):
        return
    cancelled = threading.Event()
    progress = QProgressDialog(copy("downloading"), copy("cancel"), 0, total, mw)
    progress.setWindowTitle(title)
    progress.setAutoClose(False)
    progress.canceled.connect(cancelled.set)
    mw._speech_installing = True
    progress.show()
    received = 0

    def advance(size):
        nonlocal received
        received += size
        value = received
        mw.taskman.run_on_main(lambda: progress.setValue(value) if not cancelled.is_set() else None)

    def done(future):
        mw._speech_installing = False
        progress.canceled.disconnect(cancelled.set)
        progress.close()
        try:
            future.result()
        except Exception as exc:
            if not cancelled.is_set() and not _show_launch_error(mw, language, exc):
                reason = str(exc) if isinstance(exc, RuntimeUnavailable) else "download"
                key = reason if reason in {"disk", "integrity", "busy"} else "download"
                QMessageBox.warning(mw, title, copy(key))
        else:
            QMessageBox.information(mw, title, copy("ready"))

    mw.taskman.run_in_background(
        lambda: install_runtime(bundle, cancelled.is_set, advance),
        done,
    )


def _device_command(action):
    executable, model, vad = installed_runtime()
    args = [str(executable), action]
    if action == "--microphone-test":
        args += [str(model), str(vad)]
    return run_worker(
        args,
        cwd=executable.parent,
        env=process_environment(),
        timeout=45,
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ).stdout


def invite_setup(mw):
    if getattr(mw, "_speech_invited", False):
        return
    config = mw.addonManager.getConfig(__package__) or {}
    if config.get("native_config_version") != 1:
        for key in ("worker_python", "model", "device", "compute_type", "microphone_device_id"):
            config.pop(key, None)
        config["native_config_version"] = 1
        mw.addonManager.writeConfig(__package__, config)
    if config.get("setup_invited"):
        return
    try:
        bundle_for_host()
    except RuntimeUnavailable:
        return
    mw._speech_invited = True

    def checked(future):
        try:
            future.result()
        except (RuntimeUnavailable, OSError):
            if mw.col is None:
                mw._speech_invited = False
                return
            current = mw.addonManager.getConfig(__package__) or {}
            current["setup_invited"] = True
            mw.addonManager.writeConfig(__package__, current)
            language = language_from_config(current)
            if (
                QMessageBox.question(
                    mw,
                    text("runtime.setup", language),
                    text("runtime.invite", language),
                )
                == QMessageBox.StandardButton.Yes
            ):
                show_setup(mw)

    mw.taskman.run_in_background(installed_runtime, checked)


def show_settings(mw):
    manager = mw.addonManager
    config = manager.getConfig(__package__) or {}
    language = language_from_config(config)
    dialog = QDialog(mw)
    dialog.setWindowTitle(text("runtime.settings", language))
    layout = QFormLayout(dialog)
    fields = {
        "auto_stop_silence_ms": (20, 3000, 800, "runtime.silence"),
        "max_record_seconds": (1, 60, 12, "runtime.duration"),
    }
    inputs = {}
    for key, (minimum, maximum, default, label) in fields.items():
        widget = QSpinBox(dialog)
        widget.setRange(minimum, maximum)
        value = config.get(key, default)
        widget.setValue(value if type(value) is int else default)
        inputs[key] = widget
        layout.addRow(QLabel(text(label, language), dialog), widget)
    microphone = QComboBox(dialog)
    microphone.addItem(text("runtime.default_device", language), "")
    selected = config.get("microphone", "")
    if selected:
        microphone.addItem(selected, selected)
        microphone.setCurrentIndex(1)
    layout.addRow(text("runtime.microphone", language), microphone)

    def devices_ready(future):
        if not dialog.isVisible():
            return
        try:
            devices = json.loads(future.result())
        except (RuntimeUnavailable, ValueError, OSError, subprocess.SubprocessError):
            return
        for device in devices:
            if microphone.findData(device) == -1:
                microphone.addItem(device, device)

    mw.taskman.run_in_background(lambda: _device_command("--devices"), devices_ready)
    ui_language = QComboBox(dialog)
    ui_language.addItem("English", "en")
    ui_language.addItem("Deutsch", "de")
    ui_language.setCurrentIndex(1 if language == "de" else 0)
    layout.addRow(text("runtime.interface_language", language), ui_language)

    collection = getattr(mw, "col", None)
    model = QComboBox(dialog)
    template = QComboBox(dialog)
    target = QComboBox(dialog)
    alternatives = QComboBox(dialog)
    code = QLineEdit(dialog)
    code.setMaxLength(3)
    if collection is not None:
        model.addItem(text("runtime.mapping_skip", language), None)
        for notetype in collection.models.all_names_and_ids():
            model.addItem(notetype.name, notetype.id)

        def select_model():
            for field in (template, target, alternatives):
                field.clear()
            alternatives.addItem("")
            identifier = model.currentData()
            if identifier is None:
                return
            schema = collection.models.get(identifier)
            if schema is not None and schema.get("type") == 0:
                template.addItems([value["name"] for value in schema["tmpls"]])
                names = [value["name"] for value in schema["flds"]]
                target.addItems(names)
                alternatives.addItems(names)

        model.currentIndexChanged.connect(select_model)
        code.setText(config.get("language", "it"))
        for key, field in (
            ("note_type", model),
            ("template", template),
            ("answer", target),
            ("alternatives", alternatives),
            ("language", code),
        ):
            layout.addRow(text(f"runtime.{key}", language), field)
    save = QPushButton(text("runtime.save", language), dialog)
    save.clicked.connect(dialog.accept)
    layout.addRow(save)
    if dialog.exec():
        current = manager.getConfig(__package__) or {}
        current.update({key: widget.value() for key, widget in inputs.items()})
        current.update(microphone=microphone.currentData(), ui_language=ui_language.currentData())
        if model.currentData() is not None:
            from .language_setup import _LANGUAGE_CODES

            language_code = code.text().strip().lower()
            if (
                getattr(mw, "col", None) is not collection
                or not template.currentText()
                or not target.currentText()
                or language_code not in _LANGUAGE_CODES
            ):
                QMessageBox.warning(
                    mw, dialog.windowTitle(), text("runtime.mapping_error", language)
                )
                return
            mapping = {
                "notetype_name": model.currentText(),
                "card_template_name": template.currentText(),
                "answer_field": target.currentText(),
                "alternatives_field": alternatives.currentText(),
                "language": language_code,
            }
            mappings = current.get("notetype_mappings", [])
            current["notetype_mappings"] = [
                mapping,
                *(
                    entry
                    for entry in mappings
                    if not isinstance(entry, dict)
                    or (entry.get("notetype_name"), entry.get("card_template_name"))
                    != (mapping["notetype_name"], mapping["card_template_name"])
                ),
            ]
        manager.writeConfig(__package__, current)


def show_diagnostics(mw):
    language = language_from_config(mw.addonManager.getConfig(__package__) or {})
    box = QMessageBox(mw)
    box.setWindowTitle(text("runtime.diagnostics", language))
    try:
        installed_runtime()
    except (RuntimeUnavailable, OSError):
        box.setText(text("runtime.setup_required", language))
    else:
        box.setText(text("runtime.ready", language))
    repair = box.addButton(text("runtime.repair", language), QMessageBox.ButtonRole.ActionRole)
    microphone = box.addButton(
        text("runtime.test_microphone", language), QMessageBox.ButtonRole.ActionRole
    )
    box.addButton(QMessageBox.StandardButton.Close)
    box.exec()
    if box.clickedButton() is repair:
        show_setup(mw, repair=True)
    elif box.clickedButton() is microphone:

        def done(future):
            try:
                future.result()
            except (RuntimeUnavailable, OSError, subprocess.SubprocessError) as exc:
                if _show_launch_error(mw, language, exc):
                    return
                key = "test_failed"
            else:
                key = "test_passed"
            QMessageBox.information(mw, box.windowTitle(), text(f"runtime.{key}", language))

        if (
            QMessageBox.question(
                mw,
                box.windowTitle(),
                text("runtime.test_prompt", language),
            )
            == QMessageBox.StandardButton.Yes
        ):
            mw.taskman.run_in_background(lambda: _device_command("--microphone-test"), done)
