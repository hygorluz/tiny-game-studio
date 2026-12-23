---
name: base-de-conhecimento
description: Use at the start and end of any game-development task (engine code, shaders, pixel art, key art, maps, VFX, game audio, localization, game design and balance, testing, builds, store pages) to load the lessons and the user's rulings of earlier sessions and to record new ones. `lookup <keywords>` before choosing an approach, generating art or sound, setting numbers, debugging, or writing a test or a measurement; `save <topic> [keywords]` when the work ends or a ruling, a recipe, a failure or a measured number appears.
---

# base-de-conhecimento

The studio's knowledge base: what earlier game sessions learned, so the next one starts from it.

BASE = `estudio/base/` of the studio's folder, two levels above the folder that holds this file (absolute; never the cwd,
never the copy inside a worktree). In Claude Code, that folder is the skill's base directory, given when it loads; in any
other harness, it is `skills/base-de-conhecimento` of the studio's folder. `-P` follows the shortcut to the real folder:

    BASE="$(cd -P "<folder of this file>/../../estudio/base" && pwd)"

`BASE/index.md` = 1 line per entry: `| <area> | <topic> | <summary> | <keywords> | <file> | <YYYY-MM-DD> |`. Keywords: engine and API names, tool and file names, class names, symptom words in English AND the user's own words in his language (in pt-BR: "flutuando", "perspectiva", "cortado", "destoa"...), so a lookup in either language hits. In the `entry` column only the file name counts: the entry is `BASE/<file name>`, whatever folder a line brought from another base has before it.
`BASE/<area>-<topic>.md` = the entries. An entry is a topic's lessons from every session, not a card. area ∈ {process, godot, testing, perf, art, anim, vfx, map, ui, audio, i18n, design, balance, narrative, tooling}.
`BASE/sessions.md` = 1 row per game session: date | session id8 | worktree/branch | what it worked on | outcome | entries it fed.
`BASE/README.md` = how the base is organised and which entry to read for which task.
Reader: an agent about to work on a game task. Rules: rows not prose; every row cites a commit / path / measure; every `rules`/`works`/`fails` row has a date; paths in output are absolute.

**When.** Start of every game session: `lookup process` plus the task's keywords. During the work, look up again with the new area's keywords whenever the task reaches an area the first lookup did not cover, and before choosing an approach, generating art or sound, setting numbers, debugging (search the symptom words), writing a test or measurement, or briefing a subagent (put its relevant rows in the brief). Follow `rules`, start from `works`, do not repeat `fails`, reuse `numbers`; name the entry when a row shapes a decision. End of EVERY game session, in any game project: `save` for each user ruling, recipe that worked, attempt that failed or was refused, measured number, and the session's row in `sessions.md` even when nothing new was learned.

**Who writes.** Parallel sessions write these files: re-read an entry right before editing it, append or correct rows, never rewrite a whole entry. Subagents hand their lessons to the session that started them, which saves them. Never a secret, a key or personal data.

**The base starts empty.** A charter, a rule or the README may name an entry that does not exist yet: the name is reserved for that topic. A missing entry is not an error: say `No entry yet: <name>.` and go on; the first lesson on the topic creates it, with that name.

## lookup <keyword ...>

1. tokens = each keyword literal + its `_`/`-`/space-split parts (len ≥ 3), plus `process` (the user's standing rules always come back).
2. `grep -i` each token in `BASE/index.md`; rank entries by tokens matched. No hit → output `No prior knowledge for <keywords>.` → stop.
3. One brief per entry, top 6 by rank:

        KB: <abs path> | updated <date>
        WHEN: <applies-when>
        RULES: <rules rows that touch the task; every row of process-* entries>
        APPLY: <works rows: goal -> recipe (evidence, date)>
        SKIP: <fails rows: tried -> result (evidence, date)>
        NUMBERS: <numbers rows the task needs>
        WHERE: <paths>
        OPEN: <open items>

4. Brief = what earlier sessions knew, not the code: check a named file, function or flag still exists before relying on it. The project's own AGENTS.md wins over an entry it contradicts; then correct the entry (`save`).

## save <topic> [keyword ...]

1. Source: this session's chat, diff and commits. Never guess dates, commit hashes or who decided: write `unknown`.
2. `grep -i` the topic and keywords in `BASE/index.md`. An entry covers it → append rows, correct contradicted rows (the old claim moves to `fails` when it was tried), bump `updated`. Else create `BASE/<area>-<topic>.md`, with the name the README's table reserves for the topic when it has one.
3. Fill the schema exactly. A user ruling goes to `rules` with his words (in his language, short) in `why` and the date he gave it.
4. Add or update the session's row in `BASE/sessions.md`; index line add or replace.
5. Output: `<abs path> (created|updated)`.

## entry schema

    ---
    area: <area>
    topic: <topic>
    projects: [<repo names>]
    engine: <engine and version>
    keywords: [<terms, in English and in the user's language>]
    updated: <YYYY-MM-DD>
    sources: [<AGENTS.md section | memory file | doc path | commit | session id8>]
    ---
    ## applies-when   1-3 lines: the task shapes this entry answers
    ## transfer       bullets: the lesson for any game or engine, without project names
    ## rules          | rule | why (user's words when he ruled) | source | date |
    ## works          | goal | recipe (command, file, number) | evidence (commit, path, measure) | date |
    ## fails          | tried | result | evidence | date |
    ## numbers        | quantity | value | how measured | date |
    ## pitfalls       bullets: tooling and measurement traps
    ## where          | thing | abs path |
    ## open           bullets: unapproved, unmeasured, unbuilt

Empty section → `none`. Paths absolute.

## anti-patterns

- narrative instead of rows
- copying the project's AGENTS.md wholesale: keep the lesson and its numbers, point to the section
- a second entry for a topic that has one
- a rule without the date it was given; a works/fails row without evidence
- dropping a failed attempt because a later one worked
- a session that ends without its `save`
