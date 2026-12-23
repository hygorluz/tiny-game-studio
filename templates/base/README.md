# The knowledge base: how it is organised

What earlier game-development sessions learned, so the next one starts from it. It starts empty and grows with every session's `save`.

## How to use it

- Start of a game session: `lookup process <task keywords>` (skill `base-de-conhecimento`). The `process-*` entries are the user's standing rules: they always come back.
- Before touching an area, read its entry whole: rules first, then fails (what was tried and refused), then works.
- During the work, look up again whenever the task reaches a new area, and before choosing an approach, generating art or sound, setting numbers, debugging (search the symptom words), writing a test or measurement, or briefing a subagent.
- End of every game session: `save <topic>` for each ruling, recipe, failure or measured number it learned; always add the session's row to `sessions.md`.
- The project's AGENTS.md wins over an entry it contradicts; then correct the entry.

## Files

| file | holds |
|---|---|
| `index.md` | one line per entry: area, topic, summary, keywords (English and the user's language), file, updated. What `lookup` greps. |
| `sessions.md` | one row per session (date, id, worktree, what it did, outcome, entries it fed). |
| `<area>-<topic>.md` | the entries (schema in the skill's "entry schema"). |

## Areas

| area | what goes there |
|---|---|
| process | the user's rulings, how a session runs, the brief and the critic, the studio itself |
| godot | the engine: language, physics, camera, rendering, saves |
| testing | tests, probes, captures, CI |
| perf | frame time, draw calls, crowds |
| art | key art, pixel art, perspective, palette, scenery, UI art |
| anim | characters and their animation |
| vfx | effects, hit feedback |
| map | maps, roads, water, ground |
| ui | screens, menus, HUD, controller |
| audio | sounds, music, voice, mix |
| i18n | text, translation, fonts' glyphs |
| design | mechanics, enemies, progression, onboarding, testers' feedback |
| balance | numbers, prices, income, curves |
| narrative | lore, dialogue, quests, intro story |
| tooling | the bot, builds and exports, store page media, moving between engines |

## Which entry for which task

The names below are the ones the sectors' charters cite. They are reserved: an entry exists once a session has saved a lesson on its topic, and is created with this name. A named entry that is not in the folder yet means nothing was learned there so far: go on without it. A topic with no name here gets its own `<area>-<topic>` and a line in this table.

| task | read |
|---|---|
| any task (always) | process-user-rules, process-session-workflow, process-requests-critic |
| the studio itself: sectors, people, panel, boards | process-studio-company |
| running tests, probes, captures, CI | testing-headless-probes, testing-ci-github-actions |
| measuring balance or performance, the bot | tooling-playtest-bot-measurement |
| builds, exports, sending a version to testers | tooling-export-builds |
| a store page, its captures and gifs | tooling-store-page-media |
| a GDScript or Godot engine bug, porting | godot-gdscript-gotchas, godot-physics-camera-interpolation |
| saving and loading a game, a world streamed in pieces | godot-saved-game-streamed-world |
| a 3D game, realistic lighting | godot-3d-realistic-forward-plus |
| rebuilding a scene in another engine, comparing engines on the same content | tooling-godot-scene-to-unreal |
| frame time, draw calls, big crowds | perf-rendering-draw-calls, perf-crowds-simulation |
| any world art (buildings, props, terrain) | art-isometric-perspective, art-codex-key-art, art-palette-build-pipeline, art-scenery-cohesion |
| characters and their animation | art-pixellab, anim-characters-sprites |
| UI art, fonts, icons, portraits | art-ui-kit-fonts-icons |
| scenes that live (title, hub, intro) | art-living-scenes |
| weapon effects, hit feedback, drops | vfx-weapon-effects |
| maps, roads, bridges, water | map-authoring-compiler, map-water-and-ground-shaders |
| menus, HUD, controller, screens | ui-screens-controller-hud |
| cards to choose from, a large skill tree | ui-level-up-cards, ui-large-skill-tree |
| sounds, music, voice | audio-pipeline-and-mix |
| text, translation, fonts' glyphs | i18n-localization |
| weapons, combat mechanics | design-combat-weapons |
| enemies, waves, elites | design-enemies-spawning |
| enemies stuck on walls, pathfinding | design-enemy-navigation |
| hub, equipment, achievements, death | design-meta-progression |
| tutorial, first minutes, quests | design-onboarding-quests |
| what testers said and what became of it | design-alpha-tester-feedback |
| ideas and creative reviews waiting their turn | design-creative-review-backlog |
| numbers, prices, income, curves | balance-numbers-and-economy |
| lore, dialogue, intro story, voice scripts | narrative-lore-intro-dialogue |
