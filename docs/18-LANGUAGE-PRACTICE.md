# Language Practice decks

Anki Speech Trainer generates new language decks from its built-in schema. The
optional `Language Practice.apkg` demonstrates that schema independently.

## Create a language deck

1. Choose **Tools → Anki Speech Trainer → Set up language deck…**.
2. Select a language or enter a display name and supported Whisper code.
3. Review the note type, four skill decks and language, then confirm.
4. Add notes of the new note type. Fill in the enable fields for the skills you
   want to practice. Anki routes newly generated cards to the matching decks.

Repeating a complete setup reports that the deck already exists.

## Field schema

| Field | Purpose |
| --- | --- |
| `ID` | Stable source/import identity; never change it during a CSV re-import. |
| `Prompt` | Prompt in the learner's known language or an explicit sentence gap. |
| `Target` | Exact expected answer for Speaking and Writing. |
| `TargetLanguageText` | Complete expression/sentence in the language being learned. |
| `Translation` | Meaning shown after answer reveal. |
| `SpokenAlternatives` | Explicitly accepted Speaking variants, one per line. |
| `Hint` | Optional retrieval hint that does not reveal the target. |
| `AudioTarget` | Optional local Anki `[sound:filename.ext]` tag for Listening. |
| `EnableRecognition`, `EnableSpeaking`, `EnableWriting`, `EnableListening` | Non-empty values create the matching native skill cards. |

`LanguageCode` is deliberately not a field. `Italian Practice` and `Russian
Practice` are separate note types, so their respective `it` and `ru` mapping is
unambiguous even when cards are interleaved in review.

## Quiet and mobile fallback

Speaking cards include an **Ich kann gerade nicht sprechen** control that expands
Anki's native `{{type:Target}}` input on the same card. It does not start the
desktop speech worker and therefore works after sync in AnkiDroid and AnkiMobile
as well. The typed comparison is against the single `Target` value; accepted
speech-only alternatives are not used for that comparison.

## Existing Italian Practice package

The older `Italian Practice` package is retained for compatibility and uses
`ItalianText`/`TranslationDE`. It remains usable with its existing mapping. Do
not rename those fields in an existing learning collection: Anki schema changes
can require a note-type migration. If it contains no valuable cards, remove its
example note/type manually in a backup and start fresh with `Language Practice`.
The setup assistant intentionally never performs this destructive migration.
