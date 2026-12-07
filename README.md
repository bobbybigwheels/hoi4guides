# HOI4 Guides

## USSR 1936 Tracker — v2.0.0 (Hearts of Iron IV patch 1.20.1)

A one-screen checklist for a Soviet Union 1936 → world-conquest campaign (Stalin, historical focus path, Mass Assault, Regular, Ironman). A glance tells you your current focus, what to save political power for, what to research, and the next objective, with the next few of each lined up behind it.

**Open it:** `index.html` (or `ussr.html`). Download the files into one folder and open it in any browser, or use the GitHub Pages link. It works offline.

### The tracker (`ussr.html`)

- **Focus | PP | Research** columns across the top, **Objectives** in a long row underneath. Everything is in game order from 1 Jan 1936 to 1948.
- Each column shows the current item highlighted and the next few in line. Tick the current item: it's crossed out and the next one moves up. Tick a crossed-out item to undo.
- **Research** highlights one item per research slot: 3 at the start, +1 when you tick The USSR Academy of Sciences and +1 for Leningrad Polytechnical Institute.
- **Show all** opens a column's whole list, to tick ahead or fix a mistake. **Reset** asks before it clears.
- Every item comes from the guide: the Focus column is built from its Focus Order, and the build refuses any PP, research or objective item whose wording isn't found in `guide.md`.
- **Full guide** opens the complete reference guide (`ussr-guide.html`).

## Full guide (`ussr-guide.html`) — v1.3.1

### What's inside

- **Home** with a *Now* card: set the in-game date and see the active phase, the next focus to queue, what you have in progress, your next steps and timing-critical warnings for the next 3 months.
- **Step-by-Step** checklist from 1936 to 1948, with Undo and a *Recently done* list.
- **Focus Order** with focus lengths and dates through 1948, a **Research Plan**, and **Key Decisions** with a *Why?* explanation for each choice.
- **Phases 1–6**, **Spanish Civil War**, **Templates**, a drill-down **Template Library** (situation → template → detail), **Construction & Production**, **Officer Corps**, **Defensive Line**, **Air & Intel**, **Navy Plan**, **Mass Assault**, **Soviet Game Knowledge**, **Achievements**, **Warnings** and **Sources**.
- Paranoia helper, full-text search, and two layouts: desktop half-screen (about 1440 × 1280, half of a 27" portrait monitor) and mobile.
- **Start, then done:** every step, focus and tracked row has a box that cycles not started → started → done. Starting stamps the in-game date (day, month, year) and highlights the item as a current objective; the Now card lists everything in progress first. On Step-by-Step a sticky banner shows the category you're reading and what you've started in it.
- **Notes** on any tracked item (✎), shown under it and in the Campaign Log, and an **Every pause** checklist on Home that clears when the month changes.
- **Campaign tracking:** track focuses, phase actions, achievements and navy milestones as well as steps. The Now card then shows the next focus not yet done and how far you are ahead of or behind the plan, plus any timing-critical item you missed. Pick Allies first or Asia first once and the other plan folds away. Trackers count down the Forge Reports cooldown and count propaganda campaigns. The **Campaign Log** lists everything you started or finished, with dates and notes, against the planned date.
- Progress, in-game date and view mode are saved in the browser's local storage on each device.

**Keyboard:** `/` search · `h` home · `n` now · `s` step-by-step · `f` focus order · `d` decisions · `p` current phase · `a` achievements · `l` campaign log · `[` `]` previous / next month · `Esc` back.

### Repository layout

One shared engine builds each guide on its own into a single offline HTML file. The engine contains no country-specific code.

| Path | What it is |
| --- | --- |
| `index.html` | Opens the tracker (old `index.html#/…` links open the full guide) |
| `ussr.html` | The tracker: the app's main screen |
| `ussr-guide.html` | The full USSR guide (single self-contained file) |
| `versions/ussr/` | The last 5 builds of the app. Each keeps its progress apart from the current one |
| `guides/hub.json` | Where index.html sends you |
| `guides/ussr/tracker.json` | The tracker's PP, research and objective lists, each with a quote from the guide |
| `engine/tracker.html` | The tracker page, filled in by the build |
| `guides/ussr/guide.md` | The USSR guide content, edited directly in the repo |
| `guides/ussr/guide.json` | Title, versions, years, screens in Home order, trackers such as the paranoia helper |
| `engine/build.py` | Builds one guide and checks every id, link and date (stdlib only) |
| `engine/app.html`, `app.css`, `app.js` | The app shell, inlined into each built file |
| `engine/FORMAT.md` | How to write a guide: section ids, tracked steps, decisions, links, dates |
| `tests/test_build.py` | Fast build checks (under a second) |
| `tests/targeted.py` | Quick UI checks: Back, deep links, scroll restore, carrying over old saved progress |
| `tests/tracker.py` | Tracker checks: ticking, undo, research slots, reload, keyboard, reset, at three screen sizes |
| `tests/clickthrough.py` | Full automated click-through at desktop and mobile sizes |

### Rebuild after changing the guide

```bash
python3 engine/build.py --all          # the guide, the tracker and index.html
python3 engine/build.py guides/ussr    # just the USSR guide
```

Bump `version` in `guides/ussr/guide.json` for each release: `v1.1.x` for fixes, `v1.2.0` for new guide content. Every tracked step needs a `{#id}`; never change an id once released, because saved progress is keyed by it.

### Run the tests

```bash
python3 -m unittest discover tests   # build checks, under a second
pip install playwright && playwright install chromium
python3 tests/tracker.py             # about 20 seconds
python3 tests/targeted.py            # about 10 seconds
python3 tests/clickthrough.py        # about 10 minutes: clicks every link on every screen
```

To use a Chromium that is already installed instead of `playwright install`, set `PW_CHROMIUM` to its path, for example `PW_CHROMIUM=/opt/pw-browsers/chromium python3 tests/targeted.py`. The guide UI tests take an optional path to a built guide; the default is `ussr-guide.html`.

### Known gaps

Not yet verified in game: the length of The Comintern focus, whether Approach Germany can be taken while at war with Germany, the Soviet Atomic Bomb Project requirements, and the Expand the Agitprop branch. Ship ratios and convoy counts in the Navy Plan are estimates.
