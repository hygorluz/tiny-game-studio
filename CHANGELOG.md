# Changelog

Changes that matter to people who use the studio. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- A question to the owner can show what it is about: images, audio, video and pages listed under `Onde ver:` in the card open in
  the panel.
- A game stays lit in the panel while one of its tests runs or waits for its turn on the machine, even after the person who started
  it has finished. It has its own count, apart from the people at work.

### Changed

- The manager session (`/estudio operar`) now only delegates: a hook refuses file changes in the studio and in the games, and programs
  that produce or measure something, and says which routine to open.
- The automatic checks on macOS run on Intel machines: GitHub often had no Apple silicon machine free and cancelled the job before it
  started. Apple silicon is no longer part of the automatic checks.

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
