#!/usr/bin/env python3
"""Build the USSR 1936 Campaign Companion from the guide's Markdown export.

Usage: python3 build.py guide.md app_template.html "USSR 1936 Campaign Companion.html"
The template holds the app shell; this script only produces the APP_DATA object.
"""
import html, json, re, sys, datetime

VERSION = "v1.1.0"
PATCH = "1.20.1"
BUILT = datetime.date(2026, 12, 5).isoformat()

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

# ---- anchors used by links inside the guide -> app routes -------------------
SECTION_ANCHORS = {
    "107": "#/settings", "53377": "#/s/steps", "24544": "#/s/quickref",
    "67746": "#/s/research", "70629": "#/decisions", "96794": "#/s/knowledge",
    "28115": "#/phases/1", "44670": "#/s/scw", "29955": "#/phases/2",
    "32112": "#/phases/3", "34466": "#/phases/4", "17366": "#/phases/5",
    "19401": "#/phases/6", "11920": "#/s/templates", "50119": "#/library",
    "52327": "#/library/low-supply-strike-group/low-supply-strike-group", "48416": "#/s/officers", "46272": "#/s/construction",
    "13899": "#/s/defense", "15703": "#/s/air", "40880": "#/s/achievements",
    "21362": "#/s/warnings", "22756": "#/s/sources", "130431": "#/s/navy",
}
# Key decisions in the order they appear in the guide, with their heading ids.
DECISION_IDS = ["75261", "75502", "75818", "76043", "76267", "76502", "76772",
                "77113", "77319", "77571", "77886", "78119", "78339", "78557",
                "78827", "79048", "79314", "79512", "95921", "96335",
                "133463", "133774", "134035"]


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48]


# ---- date parsing -----------------------------------------------------------
TOK = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b|\b(19\d\d)\b")


def parse_range(text):
    """Return [startIndex, endIndex] as year*12+month, or None."""
    s = text.replace("\\~", "").replace("~", "")
    points, pending = [], []
    for m in TOK.finditer(s):
        if m.group(1):
            pending.append(MONTHS[m.group(1).lower()])
        else:
            y = int(m.group(2))
            if pending:
                points += [(y * 12 + p, y * 12 + p) for p in pending]
            else:
                points.append((y * 12, y * 12 + 11))
            pending = []
    if not points:
        return None
    start, end = points[0][0], points[-1][1]
    low = s.lower()
    if len(points) == 1 and points[0][1] - points[0][0] == 11:
        y0 = points[0][0]
        if "late" in low:
            start, end = y0 + 8, y0 + 11
        elif "early" in low:
            start, end = y0, y0 + 3
        elif "mid" in low:
            start, end = y0 + 4, y0 + 7
    return [start, end]


# ---- inline markdown -> html ------------------------------------------------
LINK = re.compile(r"(?<!\\)\[([^\]]+?)\]\(([^)\s]+)\)")


def route_for(anchor):
    num = anchor.split(".")[-1]
    if num in DECISION_IDS:
        return "#/decisions/" + DEC_SLUGS[DECISION_IDS.index(num)]
    return SECTION_ANCHORS.get(num, "#/")


def inline(s):
    s = html.escape(s, quote=False)

    def link(m):
        text, href = m.group(1), m.group(2)
        if href.startswith("#mabz"):
            return '<a href="%s" class="dl">%s</a>' % (route_for(href), text)
        if href.startswith("#/"):
            return '<a href="%s" class="dl">%s</a>' % (href, text)
        if href.startswith("http"):
            return '<a href="%s" target="_blank" rel="noopener" class="ext">%s</a>' % (html.escape(href), text)
        return text
    s = LINK.sub(link, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\*\w])\*(?!\s)([^*]+?)\*(?!\*)", r"<i>\1</i>", s)
    s = re.sub(r"\\([~\[\]*_#()|>\-.!+])", r"\1", s)
    s = s.replace("⚠️", '<span class="warn">⚠️</span>')
    return s


def strip_tags(s):
    return re.sub(r"<[^>]+>", "", s)


def unverified(cell_html):
    t = strip_tags(cell_html).strip()
    if t == "?" or "not yet checked" in t.lower():
        return '<span class="unv">Unverified</span>'
    return cell_html


# ---- block parser -----------------------------------------------------------
def parse_blocks(lines):
    blocks, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        if ln.startswith("### "):
            blocks.append({"t": "h", "h": inline(ln[4:].strip())})
            i += 1
        elif ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in re.split(r"(?<!\\)\|", lines[i].strip())[1:-1]]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            head = [inline(c) for c in rows[0]]
            body = [[unverified(inline(c)) for c in r] for r in rows[1:]]
            blocks.append({"t": "table", "head": head, "rows": body, "raw": rows})
        elif ln.startswith("- [ ] ") or ln.startswith("- [x] "):
            items = []
            while i < len(lines) and (lines[i].startswith("- [ ] ") or lines[i].startswith("- [x] ")):
                items.append(inline(lines[i][6:]))
                i += 1
            blocks.append({"t": "check", "items": items})
        elif ln.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(inline(lines[i][2:]))
                i += 1
            blocks.append({"t": "ul", "items": items})
        elif re.match(r"\d+\. ", ln):
            items = []
            while i < len(lines) and re.match(r"\d+\. ", lines[i]):
                items.append(inline(re.sub(r"^\d+\. ", "", lines[i])))
                i += 1
            blocks.append({"t": "ol", "items": items})
        else:
            blocks.append({"t": "p", "h": inline(ln.strip())})
            i += 1
    return blocks


def split_sections(md):
    sections, cur = [], None
    for ln in md.splitlines():
        if ln.startswith("## "):
            cur = {"title": ln[3:].strip(), "lines": []}
            sections.append(cur)
        elif cur is not None:
            cur["lines"].append(ln)
    return sections


def cut_sub(lines, heading_prefix):
    """Remove a '### heading' subsection (up to the next ### or end) and return (rest, sub)."""
    start = next(i for i, l in enumerate(lines) if l.startswith("### " + heading_prefix))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("### ")), len(lines))
    return lines[:start] + lines[end:], lines[start:end]


def blocks_text(blocks):
    out = []
    for b in blocks:
        if "h" in b:
            out.append(strip_tags(b["h"]))
        for it in b.get("items", []):
            out.append(strip_tags(it))
        if b["t"] == "table":
            out.append(" ".join(strip_tags(c) for c in b["head"]))
            out += [" | ".join(strip_tags(c) for c in r) for r in b["rows"]]
    return "\n".join(out)


SIT_LABELS = [  # (prefix in the guide's Situation column, short label, template name, related links)
    ("Cheap defensive line", "Cheap defensive line", "Line holder", [("Defensive Line", "#/s/defense")]),
    ("Main line", "Main line", "Space marine", [("Why space marines: 1934 Heavy tank", "#/decisions/1934-heavy-tank-in-1936"), ("Core templates", "#/s/templates")]),
    ("Tank breakthrough", "Tank breakthrough", "Breakthrough", [("Mass Assault armor picks", "#/s/massassault")]),
    ("Exploitation", "Exploitation", "Pursuit group", []),
    ("Late heavy breakthrough", "Late heavy breakthrough", "Heavy breakthrough", []),
    ("Urban assault", "Urban assault", "Urban assault", []),
    ("Mountains", "Mountains", "Mountaineer", []),
    ("Winter", "Winter / Arctic", "Winter infantry", [("Officer corps: Winter Specialist", "#/s/officers")]),
    ("Marsh", "Marsh", "Marsh infantry", [("Defensive Line: Pripyat", "#/s/defense")]),
    ("Desert", "Desert", "Desert motorized", []),
    ("Jungle", "Jungle", "Jungle infantry", []),
    ("Naval invasion", "Naval invasion", "Marine", [("Navy Plan", "#/s/navy")]),
    ("Airborne", "Airborne", "Paratrooper", []),
    ("Far East", "Quiet fronts", "Screen", []),
    ("Garrison", "Garrison", "Garrison", []),
]


def build_library(lib, core_lines):
    blocks = lib["blocks"]
    table = next(b for b in blocks if b["t"] == "table" and strip_tags(b["head"][0]) == "Situation")
    core = next(b for b in parse_blocks(core_lines) if b["t"] == "table")
    core_by_name = {strip_tags(r[0]): r for r in core["rows"]}
    ma_note = next(strip_tags(b["h"]) for b in blocks if b["t"] == "p" and "Mass Assault adjustments" in b["h"])
    ma_note = next(b["h"] for b in blocks if b["t"] == "p" and "Mass Assault adjustments" in b["h"])
    intro = next(b["h"] for b in blocks if b["t"] == "p")
    sits = []
    for row in table["rows"]:
        raw0 = strip_tags(row[0])
        pre, label, name, rel = next(x for x in SIT_LABELS if raw0.startswith(x[0]))
        core_row = core_by_name.get(name)
        tpl = {"id": slugify(name), "name": name, "line": row[1], "support": row[2], "width": row[3], "notes": row[4],
               "core": ("Also in the core templates as <b>%s</b>: %s" % (name, core_row[4])) if core_row else ""}
        sits.append({"id": slugify(label), "label": label, "full": row[0], "templates": [tpl], "links": rel})
    # Strike group from its own subsection
    i = next(k for k, b in enumerate(blocks) if b["t"] == "h" and "Low-Supply" in b["h"])
    sub = blocks[i + 1:]
    use = next(b["h"] for b in sub if b["t"] == "p")
    parts = {strip_tags(r[0]): r[1] for r in next(b for b in sub if b["t"] == "table")["rows"]}
    how = next(b for b in sub if b["t"] == "ol")["items"]
    tpl = {"id": "low-supply-strike-group", "name": "Low-supply strike group", "line": parts.get("Line", ""),
           "support": parts.get("Support", ""), "width": parts.get("Width", ""), "notes": use,
           "extra": [["Equipment", parts.get("Equipment", "")], ["Doctrine", parts.get("Doctrine", "")], ["General", parts.get("General", "")]],
           "how": how, "core": ""}
    sits.append({"id": "low-supply-strike-group", "label": "Late-game low-supply strike group", "full": "Late-game low-supply strike group",
                 "templates": [tpl], "links": [("Mass Assault supply bonuses", "#/s/massassault")]})
    return {"intro": intro, "ma": ma_note, "situations": sits}


def main(src, template, out):
    md = open(src, encoding="utf-8").read()
    secs = {s["title"].split(":")[0].split(" (")[0].strip(): s for s in split_sections(md)}

    def get(prefix):
        return next(s for t, s in secs.items() if t.startswith(prefix))

    # Key decisions first, so links can resolve to their slugs.
    global DEC_SLUGS
    dec_lines = get("Key Decisions")["lines"]
    titles = [l[4:].strip() for l in dec_lines if l.startswith("### ")]
    DEC_SLUGS = [slugify(t) for t in titles]
    decisions, cur = [], None
    for l in dec_lines:
        if l.startswith("### "):
            cur = {"title": inline(l[4:].strip()), "slug": DEC_SLUGS[len(decisions)], "why": []}
            decisions.append(cur)
        elif cur and l.startswith("  ") and l.strip():
            cur["why"].append(inline(l.strip()))
    dec_intro = [inline(l) for l in dec_lines if l.strip() and not l.startswith(("### ", "- ", "  "))]
    for d in decisions:
        d["why"] = "".join("<p>%s</p>" % p for p in d["why"])

    data = {"version": VERSION, "patch": PATCH, "built": BUILT,
            "sections": [], "decisions": decisions, "decisionsIntro": dec_intro}

    def add(sid, title, short, lines, extra=None):
        blocks = parse_blocks(lines)
        sec = {"id": sid, "title": title, "short": short, "blocks": blocks}
        if extra:
            sec.update(extra)
        data["sections"].append(sec)
        return sec

    # Setup / how to use (shown in Settings)
    data["setup"] = parse_blocks(get("How to use")["lines"])

    # Step-by-step checklist, grouped by year
    groups, g = [], None
    for l in get("Full Playthrough")["lines"]:
        if l.startswith("### "):
            title = l[4:].strip()
            g = {"title": inline(title), "range": parse_range(title.split(":")[0]), "items": []}
            groups.append(g)
        elif g and (l.startswith("- [ ] ") or l.startswith("- [x] ")):
            g["items"].append(inline(l[6:]))
    for gi, grp in enumerate(groups):
        grp["id"] = "y%d" % gi
        grp["items"] = [{"id": "y%d-%d" % (gi, ii), "h": h} for ii, h in enumerate(grp["items"])]
    data["checklist"] = groups
    steps_intro = [l for l in get("Full Playthrough")["lines"] if l.strip() and not l.startswith(("### ", "- "))]
    add("steps", "Step-by-Step", "Full playthrough checklist", steps_intro, {"kind": "steps"})

    # Quick reference, with the focus table split into its own screen
    qr = get("Quick Reference")["lines"]
    fstart = next(i for i, l in enumerate(qr) if l.startswith("**Focus order"))
    fend = next(i for i in range(fstart, len(qr)) if qr[i].startswith("**Political power"))
    focus_lines, qr_rest = qr[fstart:fend], qr[:fstart] + qr[fend:]
    add("quickref", "Quick Reference", "PP order, paranoia, templates, key dates",
        ["See **[Focus Order](#/s/focus)** for the full dated focus list.", ""] + qr_rest)
    fsec = add("focus", "Focus Order", "Every focus with days and dates", focus_lines)

    # Focus plan data for the Now card
    ftable = next(b for b in fsec["blocks"] if b["t"] == "table")
    plan = []
    for raw, row in zip(ftable["raw"][1:], ftable["rows"]):
        rng = parse_range(raw[3])
        if rng and raw[0].strip() not in ("Opt.",):
            plan.append({"n": strip_tags(row[0]), "focus": row[1], "days": row[2], "done": row[3], "end": rng[1], "start": rng[0]})
    data["focusPlan"] = plan

    # Key dates + warnings timeline for the Now card
    timeline = []
    kd = next(b for b in parse_blocks(qr) if b["t"] == "table" and strip_tags(b["head"][0]) == "When")
    for raw, row in zip(kd["raw"][1:], kd["rows"]):
        rng = parse_range(raw[0])
        if rng:
            timeline.append({"when": row[0], "what": row[1], "r": rng})

    add("research", "Research Plan", "What to research each year, and what to skip", get("Research Plan")["lines"])
    data["sections"].append({"id": "decisions", "title": "Key Decisions", "short": "Tap Why? for the reasoning", "blocks": [], "kind": "decisions"})

    # Phases (sub-menu); Spanish Civil War split out of Phase 1
    phases = []
    p1_rest, scw = cut_sub(get("Phase 1")["lines"], "Spanish Civil War")
    phase_src = [("Phase 1", p1_rest), ("Phase 2", None), ("Phase 3", None), ("Phase 4", None), ("Phase 5", None), ("Phase 6", None)]
    for n, (key, lines) in enumerate(phase_src, 1):
        sec = get(key)
        lines = lines if lines is not None else sec["lines"]
        full = sec["title"]
        sub = full.split(" — ", 1)[1] if " — " in full else full
        dates = full.split(":", 1)[1].split(" — ")[0].strip()
        rng = parse_range(dates) if n < 6 else [1944 * 12, 1948 * 12 + 11]
        if n == 6:
            dates = "1944–1948"
        blocks = parse_blocks(lines)
        phases.append({"n": n, "title": "Phase %d" % n, "sub": inline(sub), "dates": dates, "range": rng, "blocks": blocks})
        for b in blocks:
            if b["t"] == "table" and strip_tags(b["head"][0]).startswith("Date"):
                for raw, row in zip(b["raw"][1:], b["rows"]):
                    if "⚠️" in raw[1] or "⚠️" in raw[0]:
                        r2 = parse_range(raw[0])
                        if r2:
                            timeline.append({"when": row[0], "what": row[1], "r": r2})
    data["phases"] = phases
    data["timeline"] = sorted(timeline, key=lambda t: t["r"][0])
    data["sections"].append({"id": "phases", "title": "Phases 1–6", "short": "Dated action tables, 1936–1948", "blocks": [], "kind": "phases"})

    add("scw", "Spanish Civil War", "Volunteers playbook, Jul 1936–1939", scw[1:])
    add("templates", "Templates", "Core templates and upgrade timing", get("Division Templates")["lines"])
    lib = add("library", "Template Library", "Pick a situation, then a template", get("Template Library")["lines"], {"kind": "library"})
    data["library"] = build_library(lib, get("Division Templates")["lines"])
    add("construction", "Construction & Production", "What to build when; factory split", get("Construction and Production")["lines"])
    add("officers", "Officer Corps", "High command, generals, theorists", get("Officer Corps")["lines"])
    add("defense", "Defensive Line", "Stalin Line forts, sectors, supply", get("Defensive Line")["lines"])
    add("air", "Air & Intel", "Plane designs, air focuses, NKVD", get("Air Force")["lines"])
    add("navy", "Navy Plan", "When to start, focuses, ratios, deadlines", get("Navy Plan")["lines"])
    kn_rest, ma = cut_sub(get("Soviet Game Knowledge")["lines"], "Mass Assault Doctrine")
    add("massassault", "Mass Assault", "Doctrine milestones and subdoctrine picks",
        ma[1:] + ["", "Why these picks: **[Mass Assault: subdoctrine picks](#/decisions/%s)**" % next(x for x in DEC_SLUGS if x.startswith("mass-assault"))])
    add("knowledge", "Soviet Game Knowledge", "Spirits, paranoia, advisors, focus effects", kn_rest)
    add("achievements", "Achievements", "Easy and medium achievements by date", get("Achievements")["lines"])
    add("warnings", "Warnings", "Common mistakes and triggers", get("Warnings")["lines"])
    add("sources", "Sources", "Where the facts come from", get("Sources")["lines"])

    # Re-run inline on the hand-added lines that use app routes directly
    for sec in data["sections"]:
        for b in sec["blocks"]:
            b.pop("raw", None)
    for p in phases:
        for b in p["blocks"]:
            b.pop("raw", None)

    # Search index
    index = [{"route": "#/s/" + s["id"], "title": s["title"], "text": blocks_text(s["blocks"])} for s in data["sections"] if s["blocks"] and s.get("kind") != "library"]
    index += [{"route": "#/phases/%d" % p["n"], "title": "Phase %d" % p["n"], "text": strip_tags(p["sub"]) + "\n" + blocks_text(p["blocks"])} for p in phases]
    index += [{"route": "#/decisions/" + d["slug"], "title": "Key Decision", "text": strip_tags(d["title"]) + "\n" + strip_tags(d["why"])} for d in decisions]
    for sit in data["library"]["situations"]:
        for t in sit["templates"]:
            index.append({"route": "#/library/%s/%s" % (sit["id"], t["id"]), "title": "Template: " + t["name"],
                          "text": " | ".join(strip_tags(x) for x in [sit["label"], t["line"], t["support"], t["width"], t["notes"]])})
    index.append({"route": "#/s/steps", "title": "Step-by-Step", "text": "\n".join(strip_tags(it["h"]) for g in groups for it in g["items"])})
    index.append({"route": "#/settings", "title": "Setup & patch notes", "text": blocks_text(data["setup"])})
    data["search"] = index

    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = open(template, encoding="utf-8").read()
    page = page.replace("/*__APP_DATA__*/null", js).replace("__VERSION__", VERSION).replace("__PATCH__", PATCH).replace("__BUILT__", BUILT)
    open(out, "w", encoding="utf-8").write(page)
    print("sections", len(data["sections"]), "phases", len(phases), "decisions", len(decisions),
          "checklist items", sum(len(g["items"]) for g in groups), "plan", len(plan), "timeline", len(timeline))


DEC_SLUGS = []
if __name__ == "__main__":
    main(*sys.argv[1:4])
