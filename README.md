# HOI4 Guides

## USSR 1936 Campaign Companion — v1.3.0 (Hearts of Iron IV patch 1.20.1)

An offline, single-file reference app for a Soviet Union 1936 → world-conquest campaign: Stalin, historical focus path, Mass Assault, Regular difficulty, Ironman.

**Open it:** `index.html` is the hub page that lists every guide; the USSR guide is `ussr.html`. Download both into one folder and open `index.html` in any browser, or host it (GitHub Pages, Netlify Drop) and open the link on your phone. It needs no internet once loaded.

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
| `index.html` | The hub page: every guide, its version and your saved progress |
| `ussr.html` | The built USSR guide (single self-contained file) |
| `versions/ussr/` | The last 5 builds of the USSR guide. Each keeps its progress apart from the current one |
| `guides/hub.json` | Hub title and the list of planned guides |
| `guides/ussr/guide.md` | The USSR guide content, edited directly in the repo |
| `guides/ussr/guide.json` | Title, versions, years, screens in Home order, trackers such as the paranoia helper |
| `engine/build.py` | Builds one guide and checks every id, link and date (stdlib only) |
| `engine/app.html`, `app.css`, `app.js` | The app shell, inlined into each built file |
| `engine/FORMAT.md` | How to write a guide: section ids, tracked steps, decisions, links, dates |
| `tests/test_build.py` | Fast build checks (under a second) |
| `tests/targeted.py` | Quick UI checks: Back, deep links, scroll restore, carrying over old saved progress |
| `tests/clickthrough.py` | Full automated click-through at desktop and mobile sizes |

### Rebuild after changing the guide

```bash
python3 engine/build.py --all          # every guide plus the hub page
python3 engine/build.py guides/ussr    # just the USSR guide
```

Bump `version` in `guides/ussr/guide.json` for each release: `v1.1.x` for fixes, `v1.2.0` for new guide content. Every tracked step needs a `{#id}`; never change an id once released, because saved progress is keyed by it.

### Run the tests

```bash
python3 -m unittest discover tests   # build checks, under a second
pip install playwright && playwright install chromium
python3 tests/targeted.py            # about 10 seconds
python3 tests/clickthrough.py        # about 10 minutes: clicks every link on every screen
```

To use a Chromium that is already installed instead of `playwright install`, set `PW_CHROMIUM` to its path, for example `PW_CHROMIUM=/opt/pw-browsers/chromium python3 tests/targeted.py`. Both UI tests take an optional path to a built guide; the default is `ussr.html`.

### Known gaps

Not yet verified in game: the length of The Comintern focus, whether Approach Germany can be taken while at war with Germany, the Soviet Atomic Bomb Project requirements, and the Expand the Agitprop branch. Ship ratios and convoy counts in the Navy Plan are estimates.
