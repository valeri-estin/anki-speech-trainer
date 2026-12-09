# 16 — Add-on distribution

## Release archive

Run `just build-addon` from the repository root. It writes
`dist/anki-speech-trainer-<version>.ankiaddon` and validates that the archive
has `__init__.py`, `config.json`, `manifest.json`, and the worker entry point at
the required archive paths.

The archive includes only `anki_speech_trainer/` runtime files and the project
`LICENSE`. It excludes virtual environments, model caches, bytecode, test
files, and Anki-generated `meta.json`. The latter may contain a machine-specific
worker interpreter path and must never be distributed.

The project is licensed under AGPL-3.0-or-later. Keep the `LICENSE` file in
every release archive and link to the public source repository from the AnkiWeb
support page once it is available.

The bundled `LICENSE` must contain the complete AGPL-3.0 license text, not
only a notice. Before publishing, also follow the dependency-audit and trusted
model-provisioning procedure in `privacy-security-and-release.md`.

`manifest.json` owns the stable package identifier used for upgrades. Keep
`package` equal to `anki_speech_trainer`; update only `human_version` for each
release. The declared Anki minimum is 26.09 because that is the runtime version
against which this add-on has been verified.

## User installation and use

Install the artifact that includes the verified platform catalog, restart Anki,
and open **Tools → Anki Speech Trainer → Speech setup…**. See
[native runtime development](native-runtime-build.md) for packaging and gates.

For a new language-specific deck, use **Tools → Anki Speech Trainer → Set up
language deck…**. The assistant generates the note type and skill decks from
built-in templates. The companion APKG is an optional standalone export.

Install and first-run test the archive in a backed-up disposable collection.
Do not install it over an active development symlink using the same package
identifier; remove or relocate that link only after closing Anki and confirming
its target.
