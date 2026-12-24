# A game studio run by agents

[![CI](https://github.com/hygorluz/tiny-game-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/hygorluz/tiny-game-studio/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](#what-you-need)

You decide where your games go. AI agents, each with a name, a role and a sector, take cards from a Trello board to your
game's main branch, and a pixel-art panel shows who is doing what, live.

For people who already make games with Claude Code and want several tasks running at once. It does not make a game by itself, it
uses your Claude plan or credits, and its agents push to your game's main branch without asking ([limits](#limits)).

[Português do Brasil](README.pt-BR.md)

![The panel: a pixel-art building in cross-section, one room per sector, with people at their desks, the card each one is working on, and a side list of what is waiting for you](docs/painel.webp)

*The demo, with an invented studio.*

See it working, with an invented studio and no account at all (Python 3.11 or newer; on Windows, type `bin\estudio`):

```bash
git clone https://github.com/hygorluz/tiny-game-studio.git studio
cd studio
bin/estudio exemplo
```

It prints an address. Open it in your browser. Ctrl-C closes the demo and deletes everything it created.

**The panel, the commands and the studio's documents are in Brazilian Portuguese.** This page is in English so you can
decide whether that works for you.

## What it is

A folder with three things in it:

- **The studio:** sectors such as Game Design, Art, Audio, QA and Release, each with a written charter, and the people who
  work in them. A person is a role: a name, a sector, a model and an effort level that an agent runs with.
- **The way of working:** skills for [Claude Code](https://claude.com/claude-code) that take one card from idea to main, with a
  written brief, tests and a blind critic.
- **The panel:** a local web page that draws the studio as a building and moves people around as real sessions work.

Your games live in their own folders and keep their own rules.

## Why it exists

One agent in one chat works for one task. With several games and many tasks at once, three things get lost: who is doing
what, what "done" means, and what is waiting for you. Here, work is a card, "done" is a list of checks, and
your questions have a place of their own.

## How it works

```mermaid
flowchart TD
    you["You: direction, releases, spending"] --> board["Trello: one board per game"]
    board --> manager["Manager session: hands out cards, writes no code"]
    manager --> worker["Agent with a name, a sector and a model"]
    worker -->|"brief, own branch"| gates{"Machine checks: tests, measurements"}
    gates -->|"fail"| worker
    gates -->|"pass"| critic{"Blind critic"}
    critic -->|"serious or medium defect"| worker
    critic -->|"clean"| main["The game's main branch"]
    main -->|"you see it afterwards"| you
    worker -.->|"events"| panel["Live panel on your machine"]
```

- **Cards.** Every task is a card. The agent writes a brief first: the goal, the scope line by line, and how each line will be
  checked.
- **Blind critic.** When a change alters what the player sees, a new agent judges the screenshots. It never sees the code or the
  reasons. Each round uses a new critic, and the builder's opinion never ends the loop.
- **What waits for you.** The direction of a game, anything public, and new spending. Passwords, keys and logins are always yours.

The full path of a card is in [estudio/fluxo.md](estudio/fluxo.md), and the house rules in [REGRAS.md](REGRAS.md) (both in
Portuguese).

## What you need

| | For what | Required? |
|---|---|---|
| Python 3.11 or newer | everything; no packages to install | yes |
| Git | getting the code and working on branches | yes |
| [Claude Code](https://claude.com/claude-code), with your account | the agents | yes for real work, no for the demo |
| Trello, with its connector in Claude | the boards the agents read and write | no for the demo and the panel; the card workflow is written around it |
| Codex, with your account | the Art sector | no; without it, Art does not run |

| System | State |
|---|---|
| macOS | used every day; the full test suite passes |
| Linux | the full test suite passes |
| Windows | installing, the panel, the hooks and the demo are checked, plus the tests of the operating system layer; the full suite does not run there. The command is `bin\estudio` |

The [automatic checks](https://github.com/hygorluz/tiny-game-studio/actions/workflows/ci.yml) run on the three systems, with Python 3.11 and 3.15. Work with Claude Code itself has been tested only on macOS,
and `bin/estudio captura`, which takes screenshots of the panel, exists only there.

## Set up your own studio

Put the folder where it will stay: shortcuts and hooks store its path, so it cannot be moved or renamed later. Then:

```bash
bin/estudio instalar
```

It says what it will change, asks five questions (studio name, your name, the studio's card prefix, first game, Trello) and opens the
panel in your browser, at <http://127.0.0.1:8765>. Outside this folder it only creates shortcuts in `~/.claude/skills`. It never asks for a
password, key or token.

The questions are in Portuguese, in that order. Enter accepts the suggestion; for the game, type `Name (KEY)`; for Trello, `yes`, or
Enter for later.

To see what is ready and what is missing on your machine:

```bash
bin/estudio instalar --conferir
```

Then:

1. **Your games** go in `estudio/estudio.toml`, one `[[jogo]]` block each. Only the key (the card prefix) and the name are required.
   Fill in `repo` (the game's full folder path) too: the hooks in step 3 need it.
2. **Trello:** connect it in the Claude app, open a Claude session in this folder and ask it to create the boards described
   in [trello.md](skills/estudio/references/trello.md) and to fill in `estudio/estudio.toml` and `estudio/trello.toml`.
3. **Hooks for each game:** in the same session, ask it to add what `bin/estudio ganchos <KEY>` prints to that game's
   `.claude/settings.json`, keeping what is already there.
4. **Commit your setup**, because agents work from what is in git. It holds your name, your games and your folders, and your clone still
   points to this public repository. So first make sure nothing can be pushed there:

   ```bash
   git remote rename origin upstream
   git remote set-url --push upstream no-push
   git add -A && git commit -m "My studio"
   ```

   If you want a backup, add a **private** repository of your own as `origin` and run `git push -u origin main`.

The Portuguese README has the [exact texts to paste](README.pt-BR.md#o-que-você-preenche).

## Everyday use

| To | Use |
|---|---|
| open or close the panel | `bin/estudio painel start`, `bin/estudio painel stop` |
| see each game's stage and progress | `bin/estudio jogos` |
| start the studio, in a Claude session in this folder | `/estudio operar` |
| take one card to the end | `/tarefa <KEY>-nn` |
| end the shift | `/estudio fechar` |
| see the leftovers that take up disk space | `bin/estudio limpeza listar --por <your name>` |

## Configuration

| File | What it holds |
|---|---|
| `estudio/estudio.toml` | your studio, your name, your games and boards (created by the installer) |
| `estudio/decisoes.md` | your decisions; they win over the general rules (created by the installer) |
| [estudio/organograma.toml](estudio/organograma.toml) | sectors, people, routines, and the model and effort of each one |
| [estudio/setores/](estudio/setores/) | the charter of each sector |

If port 8765 is taken, the installer uses the next free one and tells you. After that, put `EMPRESA_PORTA=8766` (the port it chose)
before `bin/estudio painel start` each time.

## Limits

- **Agents push without asking.** A card that passes its checks is committed, merged and pushed to that game's main branch. If you do
  not want that, change it in `estudio/decisoes.md` before you start, and protect the branch on your git host.
- **It costs what the agents cost.** The code is free. Agents use your Claude plan or credits, and several working at once use them
  quickly. Start with one game and one card.
- **One command deletes files.** Without your word, `bin/estudio limpeza` only lists. With it, `apagar` still needs a second person to
  have checked the list. On Windows it only lists.
- **The critic is an agent too.** It can miss defects. Playing the game is still your job.
- **Hooks are a safety net, not a wall.** They only act inside Claude Code sessions that load them. See [SECURITY.md](SECURITY.md).
- **Only Claude Code has been tested.** The files are plain text and an event format is documented, so other agents may work;
  [AGENTE-DE-FORA.md](AGENTE-DE-FORA.md) says what to expect.
- **One studio per machine.** Two would compete for the same port.
- **The panel has no translation.** It is in Portuguese only.

## Questions

**Does it make a game by itself?** No. It organises agents around games that you direct.

**Does the panel send my data anywhere?** No. It listens only on your own machine. Four optional commands talk to the
outside, and only when you or an agent runs them. With a key that you add yourself, `bin/estudio boards` reads Trello and
`bin/estudio instagram` works with Instagram, through Meta's official API. With your `gh` login, `bin/estudio ci` reads your games' test
results on GitHub, and `bin/estudio revisao-time` reads pull requests there. The agents themselves run on Claude, and the Art sector on
Codex, under the terms of your accounts.

**Can I use another game engine?** Yes. The engine is a text field, and each game brings its own rules and tests. The worked
examples lean towards Godot.

**Can I change the team?** Yes, in `estudio/organograma.toml`. The building has room for 15 sectors.

**How do I update?** With your setup committed and the public repository renamed to `upstream`, as in step 4 of the setup, run
`git pull --no-rebase --no-edit upstream main`. Then run `bin/estudio painel stop` and `bin/estudio painel start`. If you changed a file that also
changed here, git asks you to resolve the conflict.

**How do I remove it?** Run `bin/estudio painel stop`, delete the shortcuts in `~/.claude/skills` that point to this folder,
remove the hooks you added to your games, and delete the folder.

## Contributing

Bug reports, fixes and questions are welcome, in English or Portuguese. Start with [CONTRIBUTING.md](CONTRIBUTING.md). Everyone
follows the [code of conduct](CODE_OF_CONDUCT.md). Report security problems [privately](SECURITY.md).

## License and credits

[MIT](LICENSE), by hygorluz.

- The panel's pixel font is Pixel Operator, by Jayvee Enaguas, under CC0. Its license is in [estudio/tema/fontes/](estudio/tema/fontes/).
- The idea of pairing a written brief with a blind critic was inspired by
  [uno-com-escada](https://github.com/viktorkav/uno-com-escada), which in turn builds on
  [abyssal-garden](https://github.com/Noniv/abyssal-garden).
- Some process ideas came from [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios) (MIT).
