# AnkiWeb description

**Add-on ID** 717309562

Use the text below for the 0.2.0 native release only. Keep the existing
description while the published archive still requires a Python worker.

---

Anki Speech Trainer adds local speaking practice to Anki Desktop. Click Speak on a configured card, say your answer and pause. Compare the transcript with your target answer, then reveal and rate the card yourself. The add-on does not grade pronunciation or change scheduling.

Compatibility

• Requires Anki Desktop 26.09 or later and a microphone for speech practice.
• Linux x86-64 tested on Debian 13.
• macOS 13 or later tested on Apple Silicon. Intel Macs are untested.
• Windows x86-64 has limited support. See below.
• AnkiDroid and AnkiMobile support typed answers on synced Speaking templates. Speech recognition runs on desktop only.

Windows

Windows security features such as Smart App Control may block the unsigned speech recognition program (speech-worker.exe), even after a successful download. Keep Windows security features enabled. If speech recognition cannot start, you can still review and rate cards normally. On current Speaking cards, choose “I can't speak right now” to type your answer.

Getting started

1. Install the add-on and restart Anki.
2. Open Tools → Anki Speech Trainer → Speech setup… and confirm the download of the local speech program and models. No separate Python installation is required.
3. Choose Set up language deck… to create a deck, or Speech settings… to configure existing cards.
4. Use Speech diagnostics… to test your microphone.

Upgrading from an older template? Choose Tools → Anki Speech Trainer → Update Speaking templates… and review the preview before confirming. Sync your collection to use the typed fallback on mobile.

Privacy

After setup, speaking practice works offline. Audio and transcripts are processed locally and are not saved. There is no telemetry or cloud transcription.

Source code and support

https://github.com/valeri-estin/anki-speech-trainer

License: AGPL-3.0-or-later
