# HOI4 Guides

## USSR 1936 Campaign Companion — v1.1.1 (Hearts of Iron IV patch 1.20.1)

An offline, single-file reference app for a Soviet Union 1936 → world-conquest campaign: Stalin, historical focus path, Mass Assault, Regular difficulty, Ironman.

**Open it:** download `index.html` and open it in any browser, or host it (GitHub Pages, Netlify Drop) and open the link on your phone. It needs no internet once loaded.

### What's inside

- **Home** with a *Now* card: set the in-game date and see the active phase, the next focus to queue, your next unticked steps and timing-critical warnings for the next 3 months.
- **Step-by-Step** checklist from 1936 to 1948, with Undo and a *Recently done* list.
- **Focus Order** with focus lengths and dates through 1948, a **Research Plan**, and **Key Decisions** with a *Why?* explanation for each choice.
- **Phases 1–6**, **Spanish Civil War**, **Templates**, a drill-down **Template Library** (situation → template → detail), **Construction & Production**, **Officer Corps**, **Defensive Line**, **Air & Intel**, **Navy Plan**, **Mass Assault**, **Soviet Game Knowledge**, **Achievements**, **Warnings** and **Sources**.
- Paranoia helper, full-text search, and two layouts: desktop half-screen (about 1440 × 1280, half of a 27" portrait monitor) and mobile.
- Progress, in-game date and view mode are saved in the browser's local storage on each device.

**Keyboard:** `/` search · `h` home · `n` now · `s` step-by-step · `f` focus order · `[` `]` previous / next month · `Esc` back.

### Repository layout

| Path | What it is |
| --- | --- |
| `index.html` | The built app (single self-contained file) |
| `source/guide.md` | The guide content, exported as Markdown |
| `source/app_template.html` | The app shell: layout, styles and all app logic |
| `source/build.py` | Turns the guide into the app's data object and writes the app |
| `tests/clickthrough.py` | Full automated click-through at desktop and mobile sizes |
| `tests/targeted.py` | Quick checks for Back, deep links and scroll restore |

### Rebuild after changing the guide

```bash
python3 source/build.py source/guide.md source/app_template.html index.html
```

Bump `VERSION` in `source/build.py` for each release: `v1.1.1` for fixes, `v1.2.0` for new guide content.

### Run the tests

```bash
pip install playwright && playwright install chromium
python3 tests/targeted.py        # about 1 minute
python3 tests/clickthrough.py    # 15+ minutes: clicks every link on every screen
```

To use a Chromium that is already installed instead of `playwright install`, set `PW_CHROMIUM` to its path, for example `PW_CHROMIUM=/opt/pw-browsers/chromium python3 tests/targeted.py`.

### Known gaps

Not yet verified in game: the length of The Comintern focus, whether Approach Germany can be taken while at war with Germany, the Soviet Atomic Bomb Project requirements, and the Expand the Agitprop branch. Ship ratios and convoy counts in the Navy Plan are estimates.
