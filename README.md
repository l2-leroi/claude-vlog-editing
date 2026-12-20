# Claude Vlog Editing

**English** · [Português (Brasil)](README.pt-BR.md)

A public guide to editing vlogs with [Claude Code](https://claude.com/claude-code): the workflow, the
prompts, and the small tools that make the process repeatable.

## What this repo is

- **The method, not the material.** It documents *how* the editing is done (steps, decisions, prompts
  and scripts) so anyone can reuse it on their own footage.
- **Bilingual.** Every document exists in English and in Brazilian Portuguese.
- **English-first code.** Code, identifiers, comments and commit messages are in English.

## What this repo never contains

This repository is public. It never holds:

- Raw footage, exported videos, audio, thumbnails or editor project files from real vlogs
- Transcripts, subtitles or captions of real recordings
- Personal data: names, faces, voices, locations, GPS/EXIF metadata, emails, phone numbers
- Credentials of any kind: API keys, tokens, `.env` files, local Claude settings
- Machine-specific paths (for example `/Users/<name>/...`)

Examples use placeholders such as `<footage-dir>` or synthetic sample data.

## Workflow

_The step-by-step editing workflow will be documented here as it is published._ Guides so far:

- [Mixing audio from more than one recording](docs/mixing-audio-sources.md): background sound that leaks
  the speaker's voice, and lines that get lost in the mix

## Repository layout

| Path | Contents |
| --- | --- |
| `README.md` / `README.pt-BR.md` | This overview |
| `CLAUDE.md` / `CLAUDE.pt-BR.md` | Instructions for AI assistants working on this repo |
| `LICENSE` | MIT license (English only: the legal text is not translated) |
| `docs/` | Workflow guides, each as `<name>.md` + `<name>.pt-BR.md` |
| `scripts/` | Helper scripts, English only (created with the first script) |

## Contributing

- Write each document in both languages and keep them in sync: same sections, same order.
- Check the [privacy rules](#what-this-repo-never-contains) before opening a pull request.
- Working with an AI assistant? It follows [CLAUDE.md](CLAUDE.md).

## License

[MIT](LICENSE)
