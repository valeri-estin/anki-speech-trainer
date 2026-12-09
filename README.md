# Anki Speech Trainer

Anki Speech Trainer is a local Anki Desktop add-on for active speaking
practice. On a configured review card, the learner can click **Speak** to
record an answer. A native local worker transcribes it with whisper.cpp
and compares the transcript conservatively with the configured answer. Speaking
templates also include a native typed-answer fallback for quiet situations and
mobile review.

After updating from an earlier release, choose **Tools → Anki Speech Trainer →
Update Speaking templates…**, review the affected templates, and confirm the
one-time update. It changes only mapped `Speaking` templates and then syncs to
mobile clients.

The add-on does not grade cards, change FSRS or scheduling, persist recordings
or transcripts, send data to a cloud service, or provide pronunciation scoring.
Anki's normal **Again**, **Hard**, **Good**, and **Easy** controls remain the
only scheduling controls.

## Install and use

1. Install an Anki Speech Trainer package with a verified catalog for your
   platform in Anki Desktop 26.09 or later, then restart Anki.
2. Open **Tools → Anki Speech Trainer → Speech setup…**, review the download
   details and confirm. Inference runs locally after setup.
3. Create a language deck or use **Speech settings…** to map an existing note
   type and template. Review a mapped card and click **Speak**.
4. Use **Speech diagnostics…** for runtime repair and microphone testing.

See [native runtime development](docs/native-runtime-build.md) for the current
release-candidate build and verification status.

### Create a separate language deck

1. In Anki, choose **Tools → Anki Speech Trainer → Set up language deck…**.
2. Select a language such as **Italian (it)** or **Russian (ru)**. A custom
   language uses its display name and a supported Whisper code.
3. Review the preview and confirm it.

The assistant creates, for example, `Russian Practice` and the four decks
`Russian::Recognition`, `Russian::Speaking`, `Russian::Writing`, and
`Russian::Listening`. It also adds the fixed `ru` speech mapping for that note
type. It never changes an existing deck, note, card, scheduler setting, or
mapping. See [`docs/18-LANGUAGE-PRACTICE.md`](docs/18-LANGUAGE-PRACTICE.md)
for the field schema and existing-Italian migration guidance.

For a direct generator creating a Russian deck, use the companion
`templates/russian-practice/Russian Practice.apkg` foundation package. It
already contains the `Russian Practice` note type; the learner must still add
its separate `Speaking` mapping with language code `ru`. See
[`docs/17-RUSSIAN-PRACTICE.md`](docs/17-RUSSIAN-PRACTICE.md).

Always test first with a backed-up disposable collection. The add-on and its
configuration are global to Anki, not isolated per collection profile.

## Development

```bash
just check
just build-addon
```

`just check` runs Ruff, the deterministic tests, and the package build. The
release archive deliberately excludes `.venv`, model weights, caches, tests,
and Anki-generated `meta.json`, and includes the project `LICENSE`.

Before a public release, install the development requirements and run
`just audit-deps`. See the
[privacy, security, and release guide](docs/privacy-security-and-release.md)
for model provenance and the complete publication checklist.

## Documentation

Read [docs/README.md](docs/README.md) for the documentation index. The most
useful operational guides are:

- `docs/setup-and-use.md` — worker and development setup
- `docs/15-ITALIAN-PRACTICE.md` — optional note-type package
- `docs/18-LANGUAGE-PRACTICE.md` — create separate language decks
- `docs/16-DISTRIBUTION.md` — archive build, installation, and configuration

## Limits

The microphone widget has no AnkiDroid or iOS support in V1. The synchronized
Speaking card template does provide its native typed-answer fallback on those
clients. There is no automatic rating, cloud STT, or stored audio.

## License

Licensed under the GNU Affero General Public License, version 3 or later
(AGPL-3.0-or-later). See [LICENSE](LICENSE).
