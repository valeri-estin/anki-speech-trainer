"""Namespaced reviewer HTML and a constrained JavaScript bridge."""
# ruff: noqa: E501

from __future__ import annotations

import json
from html import escape
from typing import Any

from .localization import COPY


class ReviewUi:
    PREFIX = "anki_speech_trainer:"

    def __init__(self, controller: Any) -> None:
        self.controller = controller

    def card_will_show(self, text: str, card: Any, kind: str) -> str:
        if kind != "reviewQuestion" or self.controller.mapping_for_card(card) is None:
            return text
        language = self.controller.ui_language()
        return text + widget(language)

    def receive_js_message(
        self, handled: tuple[bool, Any], message: str, context: Any
    ) -> tuple[bool, Any]:
        if handled[0] or not message.startswith(self.PREFIX):
            return handled
        if context is not getattr(self.controller.mw, "reviewer", None):
            return handled
        action = message.removeprefix(self.PREFIX)
        if self.controller.handle_action(action):
            return (True, None)
        return handled


def widget(language: str = "en") -> str:
    labels = COPY.get(language, COPY["en"])
    copy = escape(
        json.dumps(
            {key: value for key, value in labels.items() if key.startswith(("widget.", "state."))},
            ensure_ascii=False,
        )
    )
    return (
        """
<section id="ast-widget" class="ast-widget" aria-live="polite" data-ast-copy="%COPY%">
  <div id="ast-status" class="ast-status">%READY%</div>
  <div id="ast-transcript" class="ast-transcript" hidden></div>
  <button id="ast-start" type="button">%START%</button>
  <button id="ast-stop" type="button" hidden>%STOP%</button>
  <button id="ast-cancel" type="button" hidden>%CANCEL%</button>
</section>
<style>
.ast-widget { margin: 1em auto; max-width: 32rem; padding: .8em; border: 1px solid var(--border, #888); border-radius: .5em; }
.ast-widget button { margin: .25em; min-height: 2.4em; padding: .4em .8em; }
.ast-status, .ast-transcript { margin: .3em 0; }
</style>
<script>
window.AnkiSpeechTrainer = window.AnkiSpeechTrainer || (() => {
  const send = action => pycmd('anki_speech_trainer:' + action);
  const byId = id => document.getElementById(id);
  const update = ({state, message, transcript}) => {
    const widget = byId('ast-widget'); if (!widget) return;
    const copy = JSON.parse(widget.dataset.astCopy);
    const status = byId('ast-status');
    status.textContent = message || copy['state.' + state] || copy['widget.title'];
    const result = byId('ast-transcript');
    result.textContent = transcript ? copy['widget.transcript'].replace('{transcript}', transcript) : '';
    result.hidden = !transcript;
    byId('ast-start').hidden = ['recording', 'transcribing', 'worker_starting'].includes(state);
    byId('ast-start').textContent = ['match', 'mismatch', 'uncertain', 'error'].includes(state) ? copy['widget.retry'] : copy['widget.start'];
    byId('ast-stop').textContent = copy['widget.stop'];
    byId('ast-cancel').textContent = copy['widget.cancel'];
    byId('ast-stop').hidden = state !== 'recording';
    byId('ast-cancel').hidden = !['recording', 'transcribing', 'worker_starting'].includes(state);
  };
  document.addEventListener('click', event => {
    if (event.target.id === 'ast-start') send('start');
    if (event.target.id === 'ast-stop') send('stop');
    if (event.target.id === 'ast-cancel') send('cancel');
  });
  return {update};
})();
</script>""".replace("%COPY%", copy)
        .replace(
            "%READY%",
            escape(labels["state.ready"]),
        )
        .replace("%START%", escape(labels["widget.start"]))
        .replace(
            "%STOP%",
            escape(labels["widget.stop"]),
        )
        .replace("%CANCEL%", escape(labels["widget.cancel"]))
    )


_WIDGET = widget()
