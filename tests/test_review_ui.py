from __future__ import annotations

from anki_speech_trainer.review_ui import _WIDGET, widget


def test_widget_renders_transcript_with_textcontent_not_html() -> None:
    assert "result.textContent" in _WIDGET
    assert "result.innerHTML" not in _WIDGET
    assert "anki_speech_trainer:" in _WIDGET


def test_widget_does_not_expose_expected_answer() -> None:
    assert "Erwartet:" not in _WIDGET


def test_widget_defaults_to_english_and_can_render_german() -> None:
    assert "Practice speaking" in _WIDGET
    assert "Sprechen üben" in widget("de")


def test_new_question_has_visible_button_and_status_before_javascript_runs() -> None:
    for language, button, status in (("en", "Speak", "Ready"), ("de", "Sprechen", "Bereit")):
        markup = widget(language).split("<script>", 1)[0]
        assert f'<button id="ast-start" type="button">{button}</button>' in markup
        assert f'<div id="ast-status" class="ast-status">{status}</div>' in markup
