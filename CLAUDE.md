# CLAUDE.md

**English** · [Português (Brasil)](CLAUDE.pt-BR.md)

> Claude Code loads this English file. Keep `CLAUDE.pt-BR.md` in sync with it.

## Purpose

Public repository that shares **the way vlogs are edited with Claude**: workflow guides, reusable
prompts and small helper scripts. It shares the method only, never the material.

If a parent directory has its own `CLAUDE.md`, its rules do not apply here. This file wins on any
conflict (for example, commit language).

## Rule 1: the repo is public, so nothing private goes in

Before creating, editing, staging or committing a file, check that it contains none of the items
below. If unsure, leave it out and ask the user.

- **Media:** raw footage, exported videos, audio, photos or frames from real vlogs, thumbnails,
  editor project files (`.prproj`, `.drp`, `.fcpbundle`, `.aep`, ...). Images are allowed only when
  they are diagrams or screenshots made for the docs, show no personal data, and have their
  EXIF/GPS metadata stripped.
- **Recordings as text:** transcripts, subtitles or captions of real recordings.
- **Personal data** about the owner or anyone else: names, faces, voices, addresses, locations,
  emails, phone numbers, client or company names.
- **Secrets:** API keys, tokens, passwords, `.env` files, `.claude/settings.local.json`.
- **Machine-specific paths** such as `/Users/<name>/...` or `C:\Users\...`. Use placeholders like
  `<footage-dir>` instead.
- **Content from other local projects**, including whatever a parent `CLAUDE.md` describes.

Examples use placeholders or synthetic sample data.

Before any commit:

1. Run `git status` and confirm there are no unexpected files.
2. Stage explicit paths. Never `git add -A` or `git add .`.
3. Read `git diff --staged` and check it against the list above.

## Rule 2: every document in English and Portuguese (Brazil)

- English is the main version. The Portuguese version sits next to it with a `.pt-BR.md` suffix:
  `README.md` ↔ `README.pt-BR.md`, `docs/<name>.md` ↔ `docs/<name>.pt-BR.md`.
- Each document starts with a language switch line linking to its counterpart.
- Change one, change the other in the same commit: same sections, same order, same examples.
- Use Brazilian Portuguese (pt-BR), not European Portuguese.
- Exception: `LICENSE` is the standard MIT text and stays in English only. Do not translate it.

## Rule 3: code and the main language are English

Code, file and folder names, identifiers, comments, CLI output, commit messages and pull request
descriptions are in English. Only the `.pt-BR.md` documents are in Portuguese.

## Layout

| Path | Contents |
| --- | --- |
| `README.md` / `README.pt-BR.md` | Project overview |
| `CLAUDE.md` / `CLAUDE.pt-BR.md` | These instructions |
| `LICENSE` | MIT license (English only) |
| `docs/` | Workflow guides (`<name>.md` + `<name>.pt-BR.md`) |
| `scripts/` | Helper scripts |

Create `docs/` and `scripts/` when the first file for them exists. Do not add empty placeholders.

## Git

- Commit or push only when the user asks.
- Open pull requests from a branch other than `main`.
