# Privacy, security, and release

## Privacy

Microphone capture starts only after a visible learner click. Audio PCM and the
transcript remain in memory for the current attempt; they are not written to
Anki notes, the collection, logs, analytics, or cloud services. The worker runs
no HTTP server and makes no network request while reviewing a cached model.

## Trusted dependencies and model provisioning

The native worker uses pinned sources in `native-worker/CMakeLists.txt`.
The reviewed `anki_speech_trainer/runtime_catalog.json` records worker URLs,
model revisions, sizes and SHA-256 digests. Compare each archive to its
GitHub release asset before shipping. Keep the existing worker URLs available
for installed versions. Never package model files or a Python environment.

The old Python worker is excluded from distribution. Run `just audit-deps`
in an isolated environment with both requirements files installed for legacy
coverage. If the host lacks ensurepip, run pip check and pip-audit --local
in that environment. This audit does not cover C++ dependencies.

## Archive and publication checklist

1. Verify no local paths, personal configuration, credentials, model caches,
   `.venv`, or `meta.json` are tracked or archived.
2. Run `just check`, then the dependency commands above.
3. Run `just build-addon` and confirm the archive has root
   `__init__.py`, `manifest.json`, `config.json`, runtime files, and the
   full `LICENSE` only.
4. Install the archive into a backed-up disposable Anki profile and perform a
   microphone, mapping, cancellation, and offline-cache smoke test.
5. Publish corresponding source with its complete AGPL-3.0-or-later text and
   link the public repository and issue tracker as AnkiWeb's Support Page.

Setup downloads the verified native worker and models after confirmation.
