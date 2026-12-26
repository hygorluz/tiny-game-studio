# Changelog

Changes that matter to people who use the studio. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `bin/estudio limpeza mostrar` records which items the page for the owner shows, before the owner sees it.
- The two people of the Cleaning sector have their own figures and portraits.

### Changed

- With the owner's yes, `bin/estudio limpeza apagar` deletes only what that page showed, and refuses if the page was changed or removed
  afterwards.
- When an item is still open, the refusal names the program and its process number. It never shows the command line, which could hold
  a password.
- Scratch files go in a folder named after the card (`<CARD-KEY>/`), the critic's included. The cleaning goes by that name to know whose
  they are: scratch without a card in its name is never deleted.
- A card you put on hold (its wait or next step starts with "em pausa") now stays out of the stalled cards, the blockers and the report
  in any list, and the Cards tab shows it under "Em pausa". It counts again when it moves to a list where work happens, or when someone
  writes a blocker on it.
- With the disk low, a cleaning list from which nothing has been deleted yet waits 12 hours, not 4, before the next round is due.
- What has to last is copied out of the session's temporary folder the same day, to git or to `estudio/dados/guardado-do-<assunto>/`:
  macOS deletes files there after 4 days without use. The rule is in `REGRAS.md` and in the `tarefa` skill.

### Fixed

- The cleaning no longer counts its own lists and notes as a use of the items they mention: those items now wait for
  the owner's word.
- An item whose name looks like a password or a key is now listed among the ones that stay, with its size. Its files are never opened.
- An item that the second person took out of a list stays out of the next ones until it changes.
- The cleaning reminder comes back the next time a round is due. Marking it as done once used to silence it for 45 days.
- A list of files under a bold heading after a report's lessons no longer enters `bin/estudio licoes` as lessons.
- A subagent's lessons are no longer lost when Claude Code cancels the hook that saves them for taking too long: `bin/estudio licoes`
  finds them in the transcripts and adds them. The first listing after the update reads every transcript of the studio and may take a
  minute.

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
