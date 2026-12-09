# Documentation

This directory contains the current English documentation and the English
implementation/verification records for Anki Speech Trainer.

| Document | Purpose |
| --- | --- |
| [product-and-architecture.md](product-and-architecture.md) | Scope, trust boundaries, components, and Anki integration. |
| [setup-and-use.md](setup-and-use.md) | Worker setup, first use, configuration, and normal review workflow. |
| [privacy-security-and-release.md](privacy-security-and-release.md) | Privacy, supply-chain controls, model provenance, archive rules, and release checklist. |
| [15-ITALIAN-PRACTICE.md](15-ITALIAN-PRACTICE.md) | Optional Italian Practice import package and template mapping. |
| [18-LANGUAGE-PRACTICE.md](18-LANGUAGE-PRACTICE.md) | Built-in language deck setup and optional example package. |
| [17-RUSSIAN-PRACTICE.md](17-RUSSIAN-PRACTICE.md) | Russian Practice foundation package for direct deck generation. |
| [16-DISTRIBUTION.md](16-DISTRIBUTION.md) | Archive build and user installation reference. |
| [ankiweb-description.md](ankiweb-description.md) | Current copy for the published AnkiWeb Description field. |
| [native-worker-protocol.md](native-worker-protocol.md) | Native worker JSONL contract. |
| [native-runtime-build.md](native-runtime-build.md) | Build and test the standalone whisper.cpp worker. |
| [security.md](security.md) | Security-review evidence and remaining verification limits. |
| [phase-*.md](.) | Historical, English implementation and verification records. |

The interface uses English by default. German is available through the
`ui_language` add-on configuration setting; all visible add-on copy is kept in
`anki_speech_trainer/localization.py`.
