# Contributing

Thank you for helping. You can write in English or Portuguese, in issues and in pull requests.
*Pode escrever em português: issues e pull requests são lidos nas duas línguas.*

## Before you start

- **A defect:** open an issue with the bug form. Say what you ran, what you expected and what appeared.
- **A small fix:** send the pull request directly.
- **A new feature or a change in how the studio works:** open an issue first, so nobody builds something that will not go in.
- **A security problem:** do not open an issue. Follow [SECURITY.md](SECURITY.md).

## Set up

You need Python 3.11 or newer and Git. There is nothing to install: the code uses only Python's standard library, and the
page is plain HTML and JavaScript. Fork, clone, and check that the demo opens:

```bash
bin/estudio exemplo
```

The demo runs in a temporary folder, so you can work on the panel without setting up a studio.

## Where things are

| You want to change | Look at |
|---|---|
| the commands | `bin/estudio`, `painel/empresa.py` |
| the panel's server and state | `painel/servidor.py`, `painel/motor.py` |
| the page | `painel/dashboard/index.html` |
| the studio's look | [estudio/tema/LEIA-ME.md](estudio/tema/LEIA-ME.md) |
| the events agents send | [painel/CONTRATO-DE-EVENTOS.md](painel/CONTRATO-DE-EVENTOS.md) |
| the way of working | `skills/`, [estudio/fluxo.md](estudio/fluxo.md), [REGRAS.md](REGRAS.md) |
| sectors and people | `estudio/organograma.toml`, `estudio/setores/` |

If you use a coding agent, point it to [AGENTS.md](AGENTS.md).

## Rules for a change

- **No new dependencies.** Python's standard library and plain JavaScript only.
- **The studio stays in Portuguese.** Text on the panel, command output, documents and code comments are in Brazilian
  Portuguese. Not fluent? Write it in English and say so in the pull request; someone will help with the text.
- **Both READMEs change together.** `README.md` and `README.pt-BR.md` keep the same commands and the same facts.
- **Nothing personal.** No names, e-mails, keys, board addresses or paths from your machine, also not in screenshots.
- **Card keys in examples** are written `ABC-nn`. The panel reads a key with a number as a real card.
- **Art and fonts** need a known origin. Add the piece to `estudio/tema/arte/origem.toml` with who made it, how, and its license.
  Say if you used an image generator. Nothing taken from, or made to look like, a character from an existing game.

## Tests

From the project folder, with Python 3.11 or newer (on macOS and Linux the command may be `python3`):

```bash
python painel/tests/fumaca.py
python -m unittest discover -s painel/tests -p "test_*.py"
```

The first one installs a copy in a temporary folder, starts and stops the panel, and opens and closes the demo. Run it in a
clean clone, not in a folder where you already ran `bin/estudio instalar`. On Windows, the
second one is not supported yet: use `-p "test_sistema.py"`, as the CI does.

A fix comes with a test that failed before it. In the pull request, say which tests you ran and on which system. "Not run" is a
fine answer; a guess is not.

## Pull requests

Keep each one about a single thing. Fill in the template, and add before and after screenshots if the screen changes.

By contributing, you agree that your work is released under the project's [license](LICENSE).
