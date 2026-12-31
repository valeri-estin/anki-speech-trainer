# Setup and use

## Install and first use

1. Install the candidate package that includes a runtime catalog for your
   platform through **Tools → Add-ons**, then restart Anki.
2. Open **Tools → Anki Speech Trainer → Speech setup…** and approve the
   download. The installer verifies the executable and models before use.
3. Create a language deck or map an existing note type in **Speech settings…**.
4. Review a mapped card, click **Speak**, and choose the normal Anki rating.

On every current Speaking template, **Ich kann gerade nicht sprechen** expands a
native Anki typed-answer input on that same card. This does not invoke the
speech worker and synchronizes to AnkiDroid and AnkiMobile with the card
template. The target is compared with Anki's normal single-line typed-answer
comparison; `SpokenAlternatives` apply only to speech matching.

Existing note types retain their current card templates when only the add-on is
upgraded. Choose **Tools → Anki Speech Trainer → Update Speaking templates…**,
inspect the preview, and confirm the one-time update to receive the fallback.
The action updates only configured mappings scoped to a `Speaking` template; it
does not change notes, cards, answers, scheduling, or unmapped templates. Sync
afterwards to make the static fallback available on mobile clients. The add-on
never changes a collection during review or installation.

Once setup has completed, normal review can operate offline. Test
installation and configuration first in a backed-up disposable collection.

For a legacy Italian Practice deck, import its optional package and map the
exact `Speaking` template to `Target` and `SpokenAlternatives`. Other cards and
the normal review flow remain unchanged.

## Create a separate language deck

1. Choose **Tools → Anki Speech Trainer → Set up language deck…**.
2. Select a language or enter a custom display name and supported Whisper code.
3. Review the note type, four skill decks and language in the preview, then confirm.

The action never moves cards or changes existing decks, mappings, options, or
scheduling. It does not create learning notes. Each created note type has
neutral fields such as `TargetLanguageText` and `Translation`; it does not need
a `LanguageCode` field because its language is fixed by the add-on mapping.
See `18-LANGUAGE-PRACTICE.md` for details.

## Windows startup errors

Setup and the microphone test show a specific warning when Windows denies
execution. **More information** opens the [Windows guidance](../README.md#windows).
During review, Qt reports only a failed launch. If the executable is still
present on Windows, the card mentions a possible block without opening a dialog.
A missing file or a later crash is not evidence of a security policy block.
Keep security features enabled and use the typed fallback where available.
