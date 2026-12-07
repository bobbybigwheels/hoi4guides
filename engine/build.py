#!/usr/bin/env python3
"""Build one HOI4 guide into a single, self-contained, offline HTML app.

Usage:
    python3 engine/build.py --all                  # every guide, its tracker (the app's main page) and index.html
    python3 engine/build.py guides/ussr            # one guide, to the output named in guide.json
    python3 engine/build.py guides/ussr -o out.html

A guide folder holds guide.md (content, see engine/FORMAT.md) and guide.json
(title, years, screens, trackers). The engine itself never names a country.
The build stops with a list of problems if any id, link or date is wrong.
"""
import argparse, copy, html, json, pathlib, re, sys

ENGINE_VERSION = "v2.1.0"
ENGINE = pathlib.Path(__file__).resolve().parent
SIZE_BUDGET = 350 * 1024
KEEP_VERSIONS = 5  # archived builds kept per guide in versions/<id>/

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
ID_TAG = re.compile(r"\s*\{#([a-z0-9][a-z0-9-]*)\}\s*$")
LINK = re.compile(r"(?<!\\)\[([^\]]+?)\]\(([^)\s]+)\)")
TOK = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b|\b(19\d\d)\b")


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48]


def strip_tags(s):
    return re.sub(r"<[^>]+>", "", s)


def take_id(text):
    """Split 'Heading {#id}' into ('Heading', 'id'); id is None when absent."""
    m = ID_TAG.search(text)
    return (text[:m.start()], m.group(1)) if m else (text, None)


def parse_range(text):
    """Month range [start, end] as year*12+month (0-11), or None. '1938' = Jan-Dec; 'Late 1940' = Sep-Dec."""
    s = text.replace("\\~", "").replace("~", "")
    points, pending = [], []
    for m in TOK.finditer(s):
        if m.group(1):
            pending.append(MONTHS[m.group(1)[:3].lower()])
        else:
            y = int(m.group(2))
            points += [(y * 12 + p, y * 12 + p) for p in pending] if pending else [(y * 12, y * 12 + 11)]
            pending = []
    if not points:
        return None
    start, end = points[0][0], points[-1][1]
    if len(points) == 1 and end - start == 11:
        low = s.lower()
        for word, a, b in (("late", 8, 11), ("early", 0, 3), ("mid", 4, 7)):
            if word in low:
                start, end = points[0][0] + a, points[0][0] + b
                break
    return [start, end]


class Guide:
    """Parses one guide folder and assembles the app's DATA object."""

    def __init__(self, folder):
        self.dir = pathlib.Path(folder)
        self.meta = json.loads((self.dir / "guide.json").read_text(encoding="utf-8"))
        self.md = (self.dir / "guide.md").read_text(encoding="utf-8")
        self.errors, self.ids, self.routes = [], {}, {}
        self.tracked = {}  # id of every tickable step or row -> {h: label html, plan: planned month or None}
        self.sections = self.split_sections()

    # ---- problems --------------------------------------------------------
    def err(self, msg):
        self.errors.append(msg)

    def claim(self, ident, where):
        if ident in self.ids:
            self.err(f"duplicate id '{ident}' ({where}; first used in {self.ids[ident]})")
        self.ids[ident] = where

    # ---- sections and routes ---------------------------------------------
    def split_sections(self):
        secs, cur = {}, None
        for no, ln in enumerate(self.md.splitlines(), 1):
            if ln.startswith("## "):
                title, sid = take_id(ln[3:].strip())
                if not sid:
                    self.err(f"guide.md:{no}: section heading has no {{#id}}: {ln}")
                    sid = slugify(title)
                self.claim(sid, f"guide.md:{no}")
                cur = secs[sid] = {"id": sid, "title": title.strip(), "lines": [], "line": no}
            elif cur is not None:
                cur["lines"].append(ln)
        return secs

    def section(self, sid):
        if sid not in self.sections:
            self.err(f"guide.json names section '{sid}' but guide.md has no '## … {{#{sid}}}'")
            return {"id": sid, "title": sid, "lines": []}
        return self.sections[sid]

    def map_routes(self):
        """Every id a link can point at -> its app route."""
        r = self.routes
        for sc in self.meta["screens"]:
            role, sid = sc.get("role"), sc["id"]
            r[sid] = {"decisions": "#/decisions", "phases": "#/phases", "library": "#/library",
                      "setup": "#/settings"}.get(role, "#/s/" + sid)
            for n, pid in enumerate(sc.get("phases", []), 1):
                r[pid] = "#/phases/%d" % n
            if role == "decisions":
                for ln in self.section(sid)["lines"]:
                    if ln.startswith("### "):
                        title, did = take_id(ln[4:].strip())
                        if not did:
                            self.err(f"decision has no {{#id}}: {ln}")
                            continue
                        self.claim(did, "decision")
                        r[did] = "#/decisions/" + did
        for ex in self.meta.get("library", {}).get("extra", []):
            self.claim(ex["heading"], "library extra")
            r[ex["heading"]] = "#/library/%s/%s" % (ex["heading"], slugify(ex["template"]))
        for sid in self.sections:
            if sid not in r:
                self.err(f"section '{sid}' is not listed in guide.json screens or phases")

    def route(self, href):
        if href.startswith("#/"):
            return href
        ident = href[1:]
        if ident not in self.routes:
            self.err(f"link to unknown id '{href}'")
            return "#/"
        return self.routes[ident]

    # ---- inline markdown -> html --------------------------------------------
    def inline(self, s):
        s = html.escape(s, quote=False)

        def link(m):
            text, href = m.group(1), m.group(2)
            if href.startswith("#"):
                return '<a href="%s" class="dl">%s</a>' % (self.route(href), text)
            if href.startswith("http"):
                return '<a href="%s" target="_blank" rel="noopener" class="ext">%s</a>' % (html.escape(href), text)
            self.err(f"unsupported link target '{href}'")
            return text
        s = LINK.sub(link, s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"(?<![\*\w])\*(?!\s)([^*]+?)\*(?!\*)", r"<i>\1</i>", s)
        s = re.sub(r"\\([~\[\]*_#()|>\-.!+])", r"\1", s)
        return s.replace("⚠️", '<span class="warn">⚠️</span>')

    def item(self, text, where):
        """A tracked line: '- [ ] text {#id}' -> {id, h}."""
        text, iid = take_id(text)
        if not iid:
            self.err(f"tracked item in '{where}' has no {{#id}}: {text[:60]}")
            iid = "missing-" + slugify(text)
        self.claim(iid, where)
        it = {"id": iid, "h": self.inline(text.strip())}
        self.tracked[iid] = {"h": it["h"], "plan": None}
        return it

    @staticmethod
    def unverified(cell_html):
        t = strip_tags(cell_html).strip()
        return '<span class="unv">Unverified</span>' if t == "?" or "not yet checked" in t.lower() else cell_html

    def blocks(self, lines, where):
        out, i = [], 0
        is_check = lambda ln: ln.startswith(("- [ ] ", "- [x] "))
        while i < len(lines):
            ln = lines[i]
            if not ln.strip():
                i += 1
            elif ln.startswith("### "):
                out.append({"t": "h", "h": self.inline(take_id(ln[4:].strip())[0].strip())})
                i += 1
            elif ln.startswith("::: branch "):
                parts = ln.split()
                group, key = (parts[2], parts[3]) if len(parts) == 4 else (None, None)
                br = self.meta.get("branches", {}).get(group, {})
                if key not in br.get("options", {}):
                    self.err(f"'{ln}' names a branch that guide.json does not define")
                end = next((k for k in range(i + 1, len(lines)) if lines[k].strip() == ":::"), None)
                if end is None:
                    self.err(f"'{ln}' has no closing ':::'")
                    end = len(lines)
                out.append({"t": "branch", "group": group, "key": key, "blocks": self.blocks(lines[i + 1:end], where)})
                i = end + 1
            elif ln.startswith("|"):
                rows, ids = [], []
                while i < len(lines) and lines[i].startswith("|"):
                    cells = [c.strip() for c in re.split(r"(?<!\\)\|", lines[i].strip())[1:-1]]
                    if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                        cells[0], rid = take_id(cells[0])
                        cells[0] = cells[0].strip()
                        if rid:
                            self.claim(rid, where)
                        rows.append(cells)
                        ids.append(rid)
                    i += 1
                tb = {"t": "table", "head": [self.inline(c) for c in rows[0]],
                      "rows": [[self.unverified(self.inline(c)) for c in r] for r in rows[1:]], "raw": rows}
                if any(ids[1:]):
                    tb["ids"] = ids[1:]
                    for rid, raw, row in zip(ids[1:], rows[1:], tb["rows"]):
                        if rid:
                            self.tracked[rid] = {"h": row[1] if len(row) > 1 else row[0], "plan": (parse_range(raw[0]) or [None, None])[1]}
                out.append(tb)
            elif is_check(ln):
                items = []
                while i < len(lines) and is_check(lines[i]):
                    items.append(self.item(lines[i][6:], where))
                    i += 1
                out.append({"t": "check", "items": items})
            elif ln.startswith("- ") or re.match(r"\d+\. ", ln):
                ordered = not ln.startswith("- ")
                pat = r"\d+\. " if ordered else r"- "
                items = []
                while i < len(lines) and re.match(pat, lines[i]):
                    items.append(self.inline(re.sub("^" + pat, "", lines[i])))
                    i += 1
                out.append({"t": "ol" if ordered else "ul", "items": items})
            else:
                out.append({"t": "p", "h": self.inline(ln.strip())})
                i += 1
        return out

    # ---- screens by role ---------------------------------------------------
    def steps(self, sec):
        groups, intro = [], []
        for ln in sec["lines"]:
            if ln.startswith("### "):
                title = ln[4:].strip()
                rng = parse_range(title.split(":")[0])
                if not rng:
                    self.err(f"step group has no date range: {title}")
                groups.append({"id": "y%d" % len(groups), "title": self.inline(title), "range": rng, "items": []})
            elif ln.startswith(("- [ ] ", "- [x] ")) and groups:
                it = self.item(ln[6:], sec["id"])
                self.tracked[it["id"]]["plan"] = groups[-1]["range"][1] if groups[-1]["range"] else None
                groups[-1]["items"].append(it)
            elif ln.strip() and not ln.startswith("- "):
                intro.append(ln)
        return groups, self.blocks(intro, sec["id"])

    def focus_plan(self, blocks):
        table = next((b for b in blocks if b["t"] == "table"), None)
        if not table:
            self.err("focus screen has no table")
            return []
        head = [strip_tags(h).lower() for h in table["head"]]
        try:
            fc, dc = head.index("focus"), head.index("days")
            done = next(i for i, h in enumerate(head) if "done" in h)
        except (ValueError, StopIteration):
            self.err("focus table needs Focus, Days and Done columns")
            return []
        plan = []
        for k, (raw, row) in enumerate(zip(table["raw"][1:], table["rows"])):
            rng = parse_range(raw[done])
            rid = table.get("ids", [None] * len(table["rows"]))[k]
            if rid and rng:
                self.tracked[rid]["plan"] = rng[1]
            if rng and not raw[0].strip().startswith("Opt"):
                plan.append({"n": strip_tags(row[0]), "focus": row[fc], "days": row[dc], "done": row[done],
                             "start": rng[0], "end": rng[1], "id": rid})
        return plan

    def decisions(self, sec):
        decs, intro, cur = [], [], None
        for ln in sec["lines"]:
            if ln.startswith("### "):
                title, did = take_id(ln[4:].strip())
                cur = {"title": self.inline(title.strip()), "slug": did, "why": []}
                decs.append(cur)
            elif cur and ln.startswith("  ") and ln.strip():
                cur["why"].append(self.inline(ln.strip()))
            elif ln.strip() and not ln.startswith(("- ", "  ")):
                intro.append(self.inline(ln))
        for d in decs:
            d["why"] = "".join("<p>%s</p>" % p for p in d["why"])
        return decs, intro

    def phase(self, n, sec):
        full = sec["title"]
        head, _, sub = full.partition(" — ")
        dates = head.split(":", 1)[1].strip() if ":" in head else ""
        rng = parse_range(dates)
        if not rng:
            self.err(f"phase heading needs 'Phase N: <dates> — <name>': {full}")
        blocks = self.blocks(sec["lines"], sec["id"])
        return {"n": n, "title": "Phase %d" % n, "sub": self.inline(sub or full), "dates": dates,
                "range": rng, "blocks": blocks}

    def library(self, sec):
        cfg = self.meta["library"]
        blocks = self.blocks(sec["lines"], sec["id"])
        table = next(b for b in blocks if b["t"] == "table" and strip_tags(b["head"][0]) == "Situation")
        core = next((b for b in self.blocks(self.section(cfg["core"])["lines"], cfg["core"]) if b["t"] == "table"), None)
        core_by_name = {strip_tags(r[0]): r for r in core["rows"]} if core else {}
        note = next((b["h"] for b in blocks if b["t"] == "p" and cfg["notePrefix"] in b["h"]), "")
        intro = next(b["h"] for b in blocks if b["t"] == "p")
        rel = lambda links: [(label, self.route(href)) for label, href in links]
        sits = []
        for row in table["rows"]:
            raw0 = strip_tags(row[0])
            s = next((x for x in cfg["situations"] if raw0.startswith(x["match"])), None)
            if not s:
                self.err(f"library row has no situation in guide.json: {raw0}")
                continue
            name, core_row = s["template"], core_by_name.get(s["template"])
            tpl = {"id": slugify(name), "name": name, "line": row[1], "support": row[2], "width": row[3], "notes": row[4],
                   "core": ("Also in the core templates as <b>%s</b>: %s" % (name, core_row[4])) if core_row else ""}
            sits.append({"id": slugify(s["label"]), "label": s["label"], "full": row[0], "templates": [tpl], "links": rel(s["links"])})
        # Extra templates written as their own '### … {#id}' subsection: intro, a Part/Choice table, an ordered list.
        for ex in cfg.get("extra", []):
            start = next(i for i, ln in enumerate(sec["lines"]) if ln.startswith("### ") and take_id(ln)[1] == ex["heading"])
            end = next((i for i in range(start + 1, len(sec["lines"])) if sec["lines"][i].startswith("### ")), len(sec["lines"]))
            sub = self.blocks(sec["lines"][start + 1:end], sec["id"])
            parts = {strip_tags(r[0]): r[1] for r in next(b for b in sub if b["t"] == "table")["rows"]}
            tid = slugify(ex["template"])
            tpl = {"id": tid, "name": ex["template"], "line": parts.get("Line", ""), "support": parts.get("Support", ""),
                   "width": parts.get("Width", ""), "notes": next(b["h"] for b in sub if b["t"] == "p"),
                   "extra": [[k, parts[k]] for k in ("Equipment", "Doctrine", "General") if k in parts],
                   "how": next((b["items"] for b in sub if b["t"] == "ol"), []), "core": ""}
            sits.append({"id": ex["heading"], "label": ex["label"], "full": ex["label"], "templates": [tpl], "links": rel(ex["links"])})
        return blocks, {"intro": intro, "ma": note, "noteTitle": cfg["noteTitle"], "situations": sits}

    def meters(self):
        out = []
        for m in self.meta.get("meters", []):
            notes = []
            for nt in m.get("notes", []):
                key = "before" if "before" in nt else "from"
                notes.append({key: parse_range(nt[key])[0], "text": self.inline(nt["text"])})
            out.append({**{k: m[k] for k in ("id", "title", "label", "min", "max", "empty")},
                        "zones": [{**z, "tip": self.inline(z["tip"])} for z in m["zones"]], "notes": notes})
        return out

    # ---- assemble ----------------------------------------------------------
    def build(self):
        m = self.meta
        self.map_routes()
        data = {"meta": {k: m[k] for k in ("id", "title", "shortTitle", "subtitle", "version", "patch", "built", "years")},
                "engine": ENGINE_VERSION, "sections": [], "phases": [], "decisions": [], "decisionsIntro": [],
                "checklist": [], "focusPlan": [], "timeline": [], "setup": [], "meters": self.meters(), "roles": {}}
        data["meta"]["storage"] = "hoi4guides/" + m["id"]
        data["meta"]["hub"] = "index.html"
        if "legacy" in m:
            data["meta"]["legacy"] = m["legacy"]
        key_dates = []
        for sc in m["screens"]:
            sid, role = sc["id"], sc.get("role")
            if role:
                data["roles"][role] = self.routes[sid]
            sec = {"id": sid, "title": sc["title"], "short": sc["short"], "blocks": []}
            if role == "setup":
                data["setup"] = self.blocks(self.section(sid)["lines"], sid)
                continue
            if role == "steps":
                data["checklist"], sec["blocks"] = self.steps(self.section(sid))
            elif role == "decisions":
                data["decisions"], data["decisionsIntro"] = self.decisions(self.section(sid))
            elif role == "phases":
                data["phases"] = [self.phase(n, self.section(pid)) for n, pid in enumerate(sc["phases"], 1)]
            elif role == "library":
                sec["blocks"], data["library"] = self.library(self.section(sid))
            else:
                sec["blocks"] = self.blocks(self.section(sid)["lines"], sid)
            if role == "focus":
                data["focusPlan"] = self.focus_plan(sec["blocks"])
            if sc.get("keyDates"):
                table = next((b for b in sec["blocks"] if b["t"] == "table" and strip_tags(b["head"][0]) == "When"), None)
                for raw, row in zip(table["raw"][1:], table["rows"]) if table else []:
                    rng = parse_range(raw[0])
                    if rng:
                        key_dates.append({"when": row[0], "what": row[1], "r": rng})
            if role:
                sec["kind"] = role
            sec["group"] = sc.get("group", "reference")
            data["sections"].append(sec)

        # Timeline for the Now card: key dates, then every ⚠️ row of a phase's Date table.
        timeline = key_dates
        for p in data["phases"]:
            for b in p["blocks"]:
                if b["t"] == "table" and strip_tags(b["head"][0]).startswith("Date"):
                    for k, (raw, row) in enumerate(zip(b["raw"][1:], b["rows"])):
                        if "⚠️" in raw[0] + raw[1]:
                            rng = parse_range(raw[0])
                            if rng:
                                timeline.append({"when": row[0], "what": row[1], "r": rng, "id": b.get("ids", [None] * len(b["rows"]))[k]})
        data["timeline"] = sorted(timeline, key=lambda t: t["r"][0])
        self.check_dates(data)
        def walk(blocks):
            for b in blocks:
                yield b
                yield from walk(b.get("blocks", []))
        for b in walk([b for s in data["sections"] for b in s["blocks"]] + [b for p in data["phases"] for b in p["blocks"]]):
            b.pop("raw", None)
        for b in data["setup"]:
            b.pop("raw", None)
        data["search"] = self.search_index(data)
        data["plan"] = {k: v["plan"] for k, v in self.tracked.items() if v["plan"] is not None}
        data["branches"] = {g: {"title": b["title"], "options": b["options"]} for g, b in m.get("branches", {}).items()}
        data["trackers"] = self.trackers()
        data["pause"] = [self.inline(x) for x in m.get("pause", [])]
        return data

    def trackers(self):
        """Cooldowns (a decision usable every N days) and counters (count up to a target)."""
        out = []
        for t in self.meta.get("trackers", []):
            if t.get("kind") not in ("cooldown", "counter"):
                self.err(f"tracker '{t.get('id')}' needs kind cooldown or counter")
                continue
            self.claim(t["id"], "tracker")
            x = {"id": t["id"], "kind": t["kind"], "title": self.inline(t["title"]), "note": self.inline(t.get("note", ""))}
            for k in ("from", "until"):
                if k in t:
                    x[k] = parse_range(t[k])[0 if k == "from" else 1]
            if t["kind"] == "cooldown":
                x["months"] = max(1, round(t["days"] / 30))
                x["days"] = t["days"]
            else:
                x["target"] = t["target"]
            out.append(x)
        return out

    def check_dates(self, data):
        y0, y1 = self.meta["years"]
        lo, hi = y0 * 12, y1 * 12 + 11
        ranges = [("step group", g["range"]) for g in data["checklist"]] + [("phase", p["range"]) for p in data["phases"]]
        ranges += [("focus", [f["start"], f["end"]]) for f in data["focusPlan"]] + [("timeline", t["r"]) for t in data["timeline"]]
        for what, r in ranges:
            if r and not (lo <= r[0] <= r[1] <= hi):
                self.err(f"{what} date {r} is outside the guide's years {y0}-{y1}")

    def search_index(self, data):
        def text(blocks):
            out = []
            for b in blocks:
                if b["t"] == "branch":
                    out.append(text(b["blocks"]))
                if "h" in b:
                    out.append(strip_tags(b["h"]))
                for it in b.get("items", []):
                    out.append(strip_tags(it["h"] if isinstance(it, dict) else it))
                if b["t"] == "table":
                    out.append(" ".join(strip_tags(c) for c in b["head"]))
                    out += [" | ".join(strip_tags(c) for c in r) for r in b["rows"]]
            return "\n".join(out)
        idx = [{"route": "#/s/" + s["id"], "title": s["title"], "text": text(s["blocks"])}
               for s in data["sections"] if s["blocks"] and s.get("kind") != "library"]
        idx += [{"route": "#/phases/%d" % p["n"], "title": p["title"], "text": strip_tags(p["sub"]) + "\n" + text(p["blocks"])}
                for p in data["phases"]]
        idx += [{"route": "#/decisions/" + d["slug"], "title": "Key Decision", "text": strip_tags(d["title"]) + "\n" + strip_tags(d["why"])}
                for d in data["decisions"]]
        for sit in data.get("library", {}).get("situations", []):
            for t in sit["templates"]:
                idx.append({"route": "#/library/%s/%s" % (sit["id"], t["id"]), "title": "Template: " + t["name"],
                            "text": " | ".join(strip_tags(x) for x in [sit["label"], t["line"], t["support"], t["width"], t["notes"]])})
        if data["roles"].get("steps"):
            idx.append({"route": data["roles"]["steps"], "title": "Step-by-Step",
                        "text": "\n".join(strip_tags(it["h"]) for g in data["checklist"] for it in g["items"])})
        idx.append({"route": "#/settings", "title": "Setup & patch notes", "text": text(data["setup"])})
        return idx


def render(data):
    page = (ENGINE / "app.html").read_text(encoding="utf-8")
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    app_js = (ENGINE / "app.js").read_text(encoding="utf-8").replace("/*__APP_DATA__*/null", js)
    page = page.replace("/*__CSS__*/", (ENGINE / "app.css").read_text(encoding="utf-8"))
    page = page.replace("__TITLE__", html.escape(data["meta"]["title"])).replace("__VERSION__", data["meta"]["version"])
    return page.replace("/*__JS__*/", app_js)


def build_guide(folder, out=None):
    """Build one guide; return its hub entry, or None when the build failed."""
    g = Guide(folder)
    data = g.build()
    if g.errors:
        print("Build failed: %d problem(s) in %s" % (len(g.errors), folder), file=sys.stderr)
        for e in g.errors:
            print("  - " + e, file=sys.stderr)
        return None
    page = render(data)
    size = len(page.encode("utf-8"))
    if size > SIZE_BUDGET:
        print("Build failed: %s is %d KB, over the %d KB budget" % (folder, size // 1024, SIZE_BUDGET // 1024), file=sys.stderr)
        return None
    default_out = out is None
    out = pathlib.Path(out) if out else ENGINE.parent / g.meta["output"]
    out.write_text(page, encoding="utf-8")
    if default_out and g.meta.get("archive", True):
        archive(data, g.meta["output"])
    unv = json.dumps(data, ensure_ascii=False).count('class=\\"unv\\"')
    print("%s %s: %d sections, %d phases, %d decisions, %d steps, %d tracked items, %d unverified cells, %d KB -> %s" % (
        g.meta["id"], g.meta["version"], len(data["sections"]), len(data["phases"]), len(data["decisions"]),
        sum(len(x["items"]) for x in data["checklist"]), len(g.tracked), unv, size // 1024, out))
    m = data["meta"]
    return {"id": m["id"], "title": m["title"], "subtitle": m["subtitle"], "version": m["version"], "patch": m["patch"],
            "storage": m["storage"], "file": g.meta["output"], "total": len(g.tracked)}


def version_key(path):
    """'ussr-v1.2.10.html' -> (1, 2, 10), so archives sort by version, not by name."""
    m = re.search(r"-v(\d+)\.(\d+)\.(\d+)\.html$", path.name)
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def archive_page(gid, stem, version, page, root=None):
    """Keep a copy of a build in versions/<id>/ and only the newest KEEP_VERSIONS there."""
    folder = pathlib.Path(root or ENGINE.parent) / "versions" / gid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ("%s-%s.html" % (stem, version))).write_text(page, encoding="utf-8")
    for stale in sorted(folder.glob("*.html"), key=version_key)[:-KEEP_VERSIONS]:
        stale.unlink()


def archive(data, output, root=None):
    """Archive a guide build. The copy saves progress under its own key, so opening it never touches the current run."""
    m = data["meta"]
    old = copy.deepcopy(data)
    old["meta"].update(storage=m["storage"] + "@" + m["version"], hub="../../" + m["hub"], archived=True)
    old["meta"].pop("legacy", None)
    archive_page(m["id"], pathlib.Path(output).stem, m["version"], render(old), root)


# ---- the Rolodex tracker: the USSR app's main screen ------------------------------------------
NORM = [(re.compile(r"\[([^\]]+)\]\([^)]+\)"), r"\1"), (re.compile(r"[*\\]"), ""), (re.compile(r"\s+"), " ")]


def plain(md):
    """Guide Markdown as plain text, for checking that every tracker item is quoted from the guide."""
    for rx, sub in NORM:
        md = rx.sub(sub, md)
    return md


def split_focuses(plan, slot_names, errors):
    """One card per focus: the guide's Focus Order rows hold chains ('A → B → C', days '35+70+35')."""
    out = []
    for f in plan:
        parts = [x.strip() for x in f["focus"].split("→")]
        days = [x.strip() for x in strip_tags(f["days"]).split("+")]
        wait = re.match(r"<i>Wait (\d) \((\d+) days\):</i>\s*", parts[0])
        if wait:
            parts[0] = parts[0][wait.end():]
        if len(days) != len(parts):
            errors.append("focus row %s: %d focuses but %d day values" % (f["n"], len(parts), len(days)))
            continue
        done = strip_tags(f["done"])
        for k, (part, d) in enumerate(zip(parts, days)):
            text = strip_tags(part).strip()
            m = re.match(r"(.*?)\s*\(([^()]*)\)$", text)
            title, effect = (m.group(1), m.group(2)) if m else (text, "")
            notes = [effect] if effect else []
            if wait:
                notes.append("fills wait %s (%s days) before the next purge" % wait.groups())
            last = k == len(parts) - 1
            out.append({"id": f["id"] + ("" if len(parts) == 1 else "-%d" % (k + 1)), "t": title,
                        "days": "?" if d == "?" else d, "d": ("~done " if last else "chain done ~") + done,
                        "n": "; ".join(notes) + ("" if d != "?" else ("; " if notes else "") + "length not yet checked"),
                        "key": "<b>" in part or title in slot_names, "slot": title in slot_names})
    for name in slot_names:
        if not any(x["slot"] for x in out if x["t"] == name):
            errors.append("slot focus '%s' is not in the Focus Order" % name)
    return out


def build_tracker(folder, root=None):
    """Build guides/<id>/tracker.json (plus the guide's Focus Order) into the app's main page."""
    folder = pathlib.Path(folder)
    cfg = json.loads((folder / "tracker.json").read_text(encoding="utf-8"))
    g = Guide(folder)
    gdata = g.build()
    errors = list(g.errors)
    text = plain(g.md)
    data = {"meta": {"title": cfg["title"], "version": cfg["version"], "built": cfg["built"], "patch": g.meta["patch"],
                     "guideVersion": g.meta["version"], "slots": cfg["researchSlots"],
                     "storage": "hoi4guides/%s-tracker" % g.meta["id"]},
            "notes": cfg["notes"], "focus": split_focuses(gdata["focusPlan"], cfg["slotFocuses"], errors)}
    seen = {x["id"] for x in data["focus"]}
    for col in ("pp", "research", "objectives"):
        data[col] = []
        for it in cfg[col]:
            if it["id"] in seen:
                errors.append("tracker id '%s' is used twice" % it["id"])
            seen.add(it["id"])
            if plain(it.get("q", it["t"])) not in text:
                errors.append("%s '%s': quote not found in guide.md: %s" % (col, it["id"], it.get("q", it["t"])))
            data[col].append({k: it[k] for k in ("id", "t", "d", "n") if k in it})
    if errors:
        print("Tracker build failed: %d problem(s)" % len(errors), file=sys.stderr)
        for e in errors:
            print("  - " + e, file=sys.stderr)
        return None
    out = pathlib.Path(root or ENGINE.parent) / cfg["output"]
    out.write_text(render_tracker(data, cfg["guide"]), encoding="utf-8")
    old = copy.deepcopy(data)
    old["meta"].update(storage=data["meta"]["storage"] + "@" + cfg["version"], archived=True)
    archive_page(g.meta["id"], pathlib.Path(cfg["output"]).stem, cfg["version"], render_tracker(old, "../../" + cfg["guide"]), root)
    print("tracker %s: %d focuses, %d PP, %d research, %d objectives -> %s" % (
        cfg["version"], len(data["focus"]), len(data["pp"]), len(data["research"]), len(data["objectives"]), out))
    return data


def render_tracker(data, guide_href):
    page = (ENGINE / "tracker.html").read_text(encoding="utf-8")
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    for k, v in (("__TITLE__", html.escape(data["meta"]["title"])), ("__VERSION__", data["meta"]["version"]),
                 ("__GUIDE_HREF__", html.escape(guide_href)), ("__GUIDE__", json.dumps(guide_href))):
        page = page.replace(k, v)
    return page.replace("/*__DATA__*/null", js)


def render_index():
    """index.html sends visitors to the app; old index.html#/<screen> links go to the full guide."""
    cfg = json.loads((ENGINE.parent / "guides" / "hub.json").read_text(encoding="utf-8"))
    page = (ENGINE / "hub.html").read_text(encoding="utf-8")
    page = page.replace("__TITLE__", html.escape(cfg["title"])).replace("/*__APP__*/null", json.dumps(cfg["app"]))
    page = page.replace("/*__LEGACY__*/null", json.dumps(cfg["legacyGuide"])).replace("__APP_HREF__", html.escape(cfg["app"]))
    out = ENGINE.parent / cfg["output"]
    out.write_text(page, encoding="utf-8")
    print("index -> %s (opens %s)" % (out, cfg["app"]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("guide", nargs="?", help="guide folder, e.g. guides/ussr")
    ap.add_argument("-o", "--out", help="output file (default: 'output' in guide.json)")
    ap.add_argument("--all", action="store_true", help="build every guide, its tracker and index.html")
    args = ap.parse_args(argv)
    if args.all:
        entries = [build_guide(f.parent) for f in sorted((ENGINE.parent / "guides").glob("*/guide.json"))]
        if None in entries:
            return 1
        for f in sorted((ENGINE.parent / "guides").glob("*/tracker.json")):
            if not build_tracker(f.parent):
                return 1
        render_index()
        return 0
    if not args.guide:
        ap.error("name a guide folder, or use --all")
    return 0 if build_guide(args.guide, args.out) else 1


if __name__ == "__main__":
    sys.exit(main())
