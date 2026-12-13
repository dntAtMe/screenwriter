<p align="center"><img src="screenwriter/resources/icon.png" width="112" alt=""></p>

<h1 align="center">Screenwriter</h1>

<p align="center">A writing app for screenplays, books, notes and ideas — for macOS, Windows and Linux.</p>

<p align="center">
  <a href="https://dntatme.github.io/screenwriter/"><b>Website</b></a> ·
  <a href="https://github.com/dntAtMe/screenwriter/releases/latest"><b>Download</b></a> ·
  <a href="https://dntatme.itch.io/screenwriter"><b>itch.io</b></a> ·
  <a href="docs/user-guide.md">User guide</a> ·
  <a href="docs/installing.md">Installing</a> ·
  <a href="CHANGELOG.md">What's new</a>
</p>

![A screenplay in Screenwriter, with the scene outline on the right](docs/images/screenplay.png)

## What it does

- **Screenplays that format themselves.** Type plain [Fountain](https://fountain.io) and it's laid out like a script page: `int` becomes `INT.`, a name in caps becomes a character cue, `cut to` becomes a transition. Character names, locations and times of day are suggested as you type.
- **No markup to memorise.** A formatting toolbar above the page adds screenplay elements, bold, italic, headings and notes for you; hold `Ctrl` or `Alt` to see every shortcut that starts with those keys.
- **Books and chapters.** A calm, centred writing column with Markdown, word counts, and chapters you can reorder in the binder.
- **A Story Bible.** Character and location sheets that know where they appear: scenes where a character speaks, how much they say, and every mention in your chapters. Names are softly highlighted wherever you write them; alternative forms (nicknames, *Kacprowi* for Kacper, or `Kacpr*` for every ending) are recognised too.
- **Mind maps and corkboards.** Brainstorm on a canvas of cards, or see a folder of chapters as index cards with synopses and drag them into order.
- **Ideas, search, outline.** Capture an idea from anywhere, search the whole project, and jump through scenes or headings from the outline. Press `Shift` twice to jump to any document or card by name, and split the view to write with your notes beside you.
- **Find your way back.** Bookmark a line and jump back with `F2`; link documents with `[[Chapter 3]]`; every document reopens where you left it; switch between recent projects from the header; and run any command by name from the command palette (`Ctrl+Shift+P`).
- **Calm writing.** Light and dark themes, focus mode, typewriter scrolling that keeps your line in the middle of the screen, and a choice of typewriter fonts with Polish letters.
- **Export.** Industry-format screenplay PDF, Final Draft (`.fdx`), manuscript PDF and Word (`.docx`), Markdown, and board images.
- **Nothing gets lost.** Autosave, a full project history with named versions, word-by-word comparison with any earlier version, and restore — of one document or everything.
- **Sync and share.** Sign in with Google to keep projects in Google Drive, or use any cloud folder (Dropbox, iCloud, OneDrive); work on several computers, with changes merged and nothing overwritten. Send someone a copy as a single file.
- **Your files stay yours.** A project is an ordinary folder of Markdown and Fountain text files — readable without the app, easy to back up or keep in git.

| | |
|---|---|
| ![Prose with Story Bible names highlighted, the Cast panel and bookmarks](docs/images/prose.png) | ![A Story Bible character entry and where she appears](docs/images/story-bible.png) |
| ![A mind map board](docs/images/board.png) | ![A folder of chapters as a corkboard](docs/images/corkboard.png) |

## Install

Download the file for your system from the [latest release](https://github.com/dntAtMe/screenwriter/releases/latest)
(also on [itch.io](https://dntatme.itch.io/screenwriter), where you can leave an optional tip):

| System | File | |
|---|---|---|
| macOS (Apple Silicon) | `Screenwriter-…-macos-arm64.dmg` | open it and drag Screenwriter to Applications |
| macOS (Intel) | `Screenwriter-…-macos-intel.dmg` | when available for that release |
| Windows 10/11 | `Screenwriter-…-windows-x64-setup.exe` | or the portable `.zip` |
| Linux (x86-64) | `Screenwriter-…-linux-x86_64.AppImage` | `chmod +x` it and run; or the `.tar.gz` |

The app isn't code-signed yet, so macOS and Windows warn the first time you open it —
[Installing](docs/installing.md) shows how to get past that, step by step.

## Getting started

1. **File → New Project…**, give it a name and pick where the project folder goes.
2. Add a screenplay (`Ctrl+Alt+N`), a chapter (`Ctrl+N`), a board (`Ctrl+Alt+B`) or a character (`Ctrl+Alt+C`) — or right-click in the binder on the left.
3. Start writing. Everything saves automatically.

Want to look around first? Open the sample project, *The Lighthouse* — download the source (or clone the repo) and open the `examples/The Lighthouse` folder with **File → Open Project…** (copy it somewhere first if you'll edit it).

The [user guide](docs/user-guide.md) covers every feature and shortcut. On macOS, `Ctrl` in shortcuts means `⌘`.

## Contributing and building from source

Screenwriter is written in Python with Qt (PySide6). To run it from source you need [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/dntAtMe/screenwriter && cd screenwriter
uv run python -m screenwriter
```

See [Development](docs/development.md) for tests, packaging and how releases are made. Bug reports and ideas are welcome in [Issues](https://github.com/dntAtMe/screenwriter/issues).

## License

Screenwriter is free and open source under the [MIT License](LICENSE). The app bundles Qt and PySide6,
which are available under the LGPLv3. The spelling dictionaries come from
[LibreOffice](https://github.com/LibreOffice/dictionaries) (Polish: sjp.pl, under GPL / LGPL / MPL / Apache /
CC SA; English: SCOWL, under a BSD-style licence); their notices are inside each dictionary's zip. The bundled fonts are under the SIL Open Font License (Courier Prime,
iA Writer, IBM Plex Mono, Cutive Mono, Sometype Mono, Anonymous Pro, Xanh Mono), the Apache License (Special Elite)
and the GUST Font License (TeX Gyre Cursor); the licences are in `screenwriter/resources/fonts/licenses`.
