# Guide format

Each guide lives in `guides/<id>/` and has two files. The engine reads them and never names a country.

| File | Holds |
| --- | --- |
| `guide.md` | All content, in Markdown with the markers below |
| `guide.json` | Title, versions, years, the screens in Home order, and trackers |

Build one guide: `python3 engine/build.py guides/<id>`. The build stops and lists every problem it finds.

## guide.md

| Marker | Example | Rule |
| --- | --- | --- |
| Section | `## Navy Plan: When to Start {#navy}` | Every `##` heading needs an id, and every section must be listed in guide.json |
| Phase section | `## Phase 2: Sep 1936–Sep 1938 — The Purge Chain {#phase2}` | `Phase N: <dates> — <name>`; the dates drive the Now card |
| Tracked step | `- [ ] Focus **Heavy Industry** {#hi-1936}` | Needs an id. Never change an id once released: saved progress is keyed by it. In the app each one cycles not started → started → done, and both changes are stamped with the in-game date |
| Tracked table row | `\| 5 {#f-zinovyevite} \| **The Zinovyevite Terrorist Center** \| 35 \| Sep 1936 \|` | First cell ends in an id: the row gets a checkbox. Its label is the second cell; its planned date is the first cell's date (the Done column for the focus table) |
| Branch | `::: branch latewar allies` … `:::` | Content for one choice of a branch defined in guide.json. Once the player picks, other choices fold away |
| Step group | `### 1937: Purges 2–3` under the steps section | Starts with a date or date range |
| Decision | `### Heavy Industry before the purge {#heavy-industry-before-the-purge}` under the decisions section, then `- Why?` and indented reasoning lines | The id becomes the route `#/decisions/<id>` |
| Link inside the guide | `[Navy Plan](#navy)`, `[why](#heavy-industry-before-the-purge)` | The target id must exist |
| Outside link | `[HOI4 Wiki](https://hoi4.paradoxwikis.com/...)` | Opens in a new tab |
| Must-do | `**bold**` | |
| Timing-critical | `⚠️` in the first two cells of a phase `Date` table row | Shown on the Now card in its window |
| Unverified | a table cell that is only `?` or says "not yet checked" | Shown as an Unverified badge; the build prints the count |

Dates the parser understands: `14 Jun 1938` (the day is shown as written; plans work by month), `~Sep 1936`, `1938`, `Late 1940`, `Early 1945`, `Mid 1943`, `Aug–Sep 1939`, `Jun 1941 – 1943`. Every date must fall inside the guide's years.

## guide.json

| Key | Meaning |
| --- | --- |
| `id`, `title`, `shortTitle`, `subtitle` | Names shown in the app and the browser tab |
| `version`, `patch`, `built` | Guide version (`v1.x.y`: fixes bump the last number, new content the middle), game patch, build date |
| `years` | First and last in-game year the guide covers |
| `output` | Where the built file goes |
| `screens` | Home order. Each has `id` (a `##` section id), `title`, `short`, and optionally `role` |
| `library` | Situation labels and template names for the Template Library |
| `meters` | Numbers read off the game mapped to advice by zone (`lt` = below, `lte` = up to and including, none = everything above) |
| `branches` | `{ "latewar": { "title": "Late-war order", "options": { "allies": "Allies first", "asia": "Asia first" } } }` |
| `trackers` | `cooldown` (`days`: usable again after) or `counter` (`target`), each with `title`, `note` and optional `from` / `until` dates that set when it shows |
| `pause` | Short lines for the "Every pause" checklist on Home. It clears when the in-game month changes |
| `legacy` | Old storage key and old-to-new item ids, so progress from an older build carries over |

Screens with `"group": "play"` sit in the Play group on Home; the rest go under Reference.

Roles: `steps` (the checklist), `achievements` (shortcut `a`), `focus` (first table must have Focus, Days and Done columns), `decisions`, `phases` (lists its phase section ids in `phases`), `library`, `setup` (shown in Settings). A screen with `"keyDates": true` feeds its `When` table to the Now card.

## Archived versions

Building a guide to its default output also saves a copy in `versions/<id>/<output>-<version>.html` and keeps only the newest 5 there. An archived copy saves progress under its own key (`hoi4guides/<id>@<version>`), so opening it never changes the current run.

## tracker.json (the app's main screen)

The tracker shows four ordered lists. Focus is built from the guide's Focus Order table: each chain (`A → B → C`, days `35+70+35`) becomes one card per focus. The other three come from `tracker.json`:

| Key | Meaning |
| --- | --- |
| `title`, `version`, `built`, `output`, `guide` | Name, tracker version, build date, output file, and the full guide's file for the Full guide button |
| `researchSlots` | Research slots at the start of the game |
| `slotFocuses` | Focus names that each add a research slot when ticked |
| `notes` | One line under each column |
| `pp`, `research`, `objectives` | Items in game order: `id` (never change it once released), `t` title, `d` when, `n` optional note, `q` the words from guide.md this item is based on (defaults to `t`). The build fails if `q` isn't found in guide.md |
