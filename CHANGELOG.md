# Changelog

Changes that matter to people who use the studio. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-25

See what a question is about without leaving the panel, see which game is still busy on your machine, and find the leftovers that take up
disk space.

### Added

- A question to the owner can show what it is about: images, audio, video and pages listed under `Onde ver:` in the card open in
  the panel.
- A game stays lit in the panel while one of its tests runs or waits for its turn on the machine, even after the person who started
  it has finished. This works for tests that take the studio's lock (`bin/estudio trava`). It has its own count, apart from the
  people at work.
- A Cleaning sector and `bin/estudio limpeza`: it lists what the studio's work left behind and nobody uses any more, with the size, the
  age and the reason. **Without your word it only lists.** Deleting also needs a second person to have checked the list, checks every item
  again, and is refused where the system does not say which files are open. That is always the case on Windows, where it only lists.

### Changed

- The manager session (`/estudio operar`) now only delegates: a hook refuses file changes in the studio and in the games, and programs
  that produce or measure something, and says which routine to open.
- The automatic checks on macOS run on Intel machines: GitHub often had no Apple silicon machine free and cancelled the job before it
  started. Apple silicon is no longer part of the automatic checks.

### Updating from 0.1.0

- With your setup committed and the public repository named `upstream`, as in step 4 of the setup: run
  `git pull --no-rebase --no-edit upstream main`, then `bin/estudio painel stop` and `bin/estudio painel start`. Claude Code sessions that were
  already open pick up the new hook when you open them again.
- If you installed on another port, put the same `EMPRESA_PORTA` before `bin/estudio painel start`, for example
  `EMPRESA_PORTA=8766 bin/estudio painel start`.

### Known limits

- The same as in 0.1.0, listed below. On macOS, the automatic checks cover Intel machines only.
- `bin/estudio limpeza` sees only the files that your own user's programs have open, and deletes only when it can read your Trello boards.
  Your word and the second person's name are typed by whoever runs the command: it records them, and cannot prove who said them.
- The Cleaning sector has no room in the building: its people show in the lists and in the league.

## [0.1.0] - 2026-12-22

First public version.

### Added

- The studio: sectors with charters, people with a model and an effort level, and the routines they run.
- The path of a card, from brief to main, with machine checks and a blind critic for what the player sees.
- The live panel in pixel art, local and in Brazilian Portuguese.
- `bin/estudio exemplo`: a demo with an invented studio, with no account needed.
- `bin/estudio instalar`: sets up a studio with five questions.

### Known limits

- The automatic checks pass on Linux, macOS and Windows, with Python 3.11 and 3.15. On Windows they cover installing, the panel, the
  hooks, the demo and the operating system layer, not the full test suite.
- `bin/estudio captura` exists only on macOS.
- Work with Claude Code has been tested only on macOS, and no other agent program has been tested.
