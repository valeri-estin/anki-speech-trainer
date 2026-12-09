"""Local speech-practice integration for Anki's reviewer.

This package intentionally imports only Anki's bundled runtime. Audio and ML
dependencies live in the separately started worker process.
"""

from __future__ import annotations


class AnkiSpeechTrainer:
    """Wire public Anki hooks to the isolated speech-practice controller."""

    def __init__(self) -> None:
        from aqt import gui_hooks, mw

        from .controller import ReviewController
        from .language_setup_dialog import install_language_setup_menu
        from .review_ui import ReviewUi
        from .runtime_dialog import invite_setup, show_settings

        self.controller = ReviewController(mw)
        self.ui = ReviewUi(self.controller)
        def register_menu() -> None:
            install_language_setup_menu(mw, __package__)

        gui_hooks.main_window_did_init.append(register_menu)
        gui_hooks.profile_did_open.append(register_menu)
        gui_hooks.card_will_show.append(self.ui.card_will_show)
        gui_hooks.reviewer_did_show_question.append(self.controller.did_show_question)
        gui_hooks.reviewer_did_show_answer.append(self.controller.did_show_answer)
        gui_hooks.webview_did_receive_js_message.append(self.ui.receive_js_message)
        gui_hooks.profile_did_open.append(self.controller.profile_opened)
        gui_hooks.profile_did_open.append(lambda: invite_setup(mw))
        mw.addonManager.setConfigAction(__package__, lambda: show_settings(mw))
        gui_hooks.profile_will_close.append(self.controller.shutdown)


try:
    import aqt as _aqt  # The external worker must be able to import its subpackage without Anki.
except ImportError:  # pragma: no cover - exercised by worker's isolated interpreter
    pass
else:
    del _aqt
    from aqt import mw as _main_window

    if _main_window is not None:
        addon = AnkiSpeechTrainer()
