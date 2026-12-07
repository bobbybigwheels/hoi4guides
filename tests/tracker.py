"""UI checks for the Rolodex tracker (ussr.html). Run: PW_CHROMIUM=/opt/pw-browsers/chromium python3 tests/tracker.py"""
import asyncio, json, os, pathlib, sys
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "ussr.html").resolve().as_uri()
out = []


def rec(vp, what, ok, detail=""):
    out.append((vp, what, bool(ok), detail))


async def run(b, vp, size):
    pg = await b.new_page(viewport=size)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    net = []
    pg.on("request", lambda r: (not r.url.startswith("file:")) and net.append(r.url))
    await pg.goto(URL); await pg.evaluate("localStorage.clear()"); await pg.reload(); await pg.wait_for_timeout(150)
    D = await pg.evaluate("DATA")
    KEY = json.dumps(D["meta"]["storage"])
    cur = lambda col: pg.evaluate(f"[...document.querySelectorAll('#col-{col} .cur')].map(c => c.dataset.card)")
    done = lambda: pg.evaluate(f"Object.keys(JSON.parse(localStorage.getItem({KEY}) || '{{}}').done || {{}})")

    # fresh start: each column's current item is the guide's first item; research shows the starting slots
    firsts = {c: (await cur(c)) for c in ("focus", "pp", "research", "objectives")}
    rec(vp, "Fresh start shows the guide's first items",
        firsts["focus"] == [D["focus"][0]["id"]] and firsts["pp"] == [D["pp"][0]["id"]] and firsts["objectives"] == [D["objectives"][0]["id"]]
        and firsts["research"] == [r["id"] for r in D["research"][:D["meta"]["slots"]]], json.dumps(firsts)[:120])
    rec(vp, "Research highlights one item per starting slot (3)", len(firsts["research"]) == 3 == D["meta"]["slots"]
        and await pg.locator("#col-research .slot").count() == 3)

    # tick the current focus: it is crossed out, the next one moves up
    f0, f1 = D["focus"][0]["id"], D["focus"][1]["id"]
    await pg.click(f"#col-focus .cur [data-tick]"); await pg.wait_for_timeout(400)
    struck = await pg.evaluate(f"document.querySelector('[data-card=\"{f0}\"]').classList.contains('done')")
    rec(vp, "Tick: current item is crossed out and the next moves up", struck and await cur("focus") == [f1] and f0 in await done())
    # undo by ticking the crossed-out item
    await pg.click(f"[data-card='{f0}'] [data-tick]"); await pg.wait_for_timeout(200)
    rec(vp, "Untick a crossed-out item brings it back as current", await cur("focus") == [f0] and f0 not in await done())

    # research: ticking a non-first slot keeps order and refills the slot
    r = [x["id"] for x in D["research"]]
    await pg.click(f"[data-card='{r[1]}'] [data-tick]"); await pg.wait_for_timeout(400)
    rec(vp, "Research: any slot can be ticked; the next tech fills the slot", await cur("research") == [r[0], r[2], r[3]])
    # research slots grow when a slot focus is ticked (The USSR Academy of Sciences)
    await pg.click("#col-focus [data-expand]"); await pg.wait_for_timeout(100)
    slot_focus = next(f for f in D["focus"] if f["slot"])
    await pg.click(f"[data-card='{slot_focus['id']}'] [data-tick]"); await pg.wait_for_timeout(200)
    four = await cur("research")
    hdr = await pg.inner_text("#col-research h2")
    rec(vp, f"Ticking {slot_focus['t']} adds a research slot (4)", len(four) == 4 and "4 SLOTS" in hdr.upper(), hdr)
    await pg.click(f"[data-card='{slot_focus['id']}'] [data-tick]"); await pg.wait_for_timeout(200)
    rec(vp, "Unticking it goes back to 3 slots", len(await cur("research")) == 3)

    # Show all lists every item and closes again
    n_all = await pg.locator("#col-focus .card").count()
    await pg.click("#col-focus [data-expand]"); await pg.wait_for_timeout(100)
    n_less = await pg.locator("#col-focus .card").count()
    rec(vp, "Show all / Show less", n_all == len(D["focus"]) and n_less < 10, f"{n_all} then {n_less}")

    # PP and objectives tick the same way; progress survives a reload
    await pg.click("#col-pp .cur [data-tick]"); await pg.wait_for_timeout(350)
    await pg.click("#col-objectives .cur [data-tick]"); await pg.wait_for_timeout(350)
    await pg.reload(); await pg.wait_for_timeout(150)
    rec(vp, "Ticks survive a reload", await cur("pp") == [D["pp"][1]["id"]] and await cur("objectives") == [D["objectives"][1]["id"]]
        and await cur("research") == [r[0], r[2], r[3]])

    # keyboard: Space on the current box ticks it and focus stays in the column
    await pg.focus("#col-pp .cur [data-tick]"); await pg.keyboard.press("Space"); await pg.wait_for_timeout(400)
    in_col = await pg.evaluate("!!document.activeElement.closest('#col-pp')")
    rec(vp, "Keyboard: Space ticks the current item; focus stays in the column", await cur("pp") == [D["pp"][2]["id"]] and in_col)

    # end of a list
    await pg.evaluate(f"localStorage.setItem({KEY}, JSON.stringify({{done: Object.fromEntries(DATA.pp.map(p => [p.id, true]))}}))")
    await pg.reload(); await pg.wait_for_timeout(150)
    rec(vp, "Finished column says All done", "All done." in await pg.inner_text("#col-pp"))

    # reset asks first
    await pg.click("#reset1"); asked = await pg.is_visible("#reset2")
    await pg.click("#resetNo"); kept = len(await done()) > 0
    await pg.click("#reset1"); await pg.click("#reset2"); await pg.wait_for_timeout(100)
    rec(vp, "Reset asks to confirm; Cancel keeps ticks; Confirm clears", asked and kept and await done() == [])

    sideways = await pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    rec(vp, "No sideways scroll", sideways <= 0, str(sideways))
    await pg.screenshot(path=str(ROOT / "tests" / "shots" / f"tracker_{vp}.png"), full_page=True)
    rec(vp, "No script errors, no network requests", not errors and not net, f"{errors[:2]} {net[:2]}")
    await pg.close()


async def main():
    (ROOT / "tests" / "shots").mkdir(exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
        for vp, size in (("desktop", {"width": 1440, "height": 1280}), ("half-screen", {"width": 960, "height": 1280}),
                         ("mobile", {"width": 390, "height": 844})):
            await run(b, vp, size)
        # an archived copy keeps its own progress
        arch = sorted((ROOT / "versions" / "ussr").glob("ussr-v2.*.html"))
        if arch:
            pg = await b.new_page()
            await pg.goto(arch[-1].resolve().as_uri()); await pg.wait_for_timeout(100)
            key = await pg.evaluate("DATA.meta.storage")
            rec("archive", "Archived tracker saves under its own key", "@v" in key, key)
        await b.close()
    for vp, what, ok, detail in out:
        print(("OK  " if ok else "XX  ") + vp + " | " + what + (" | " + detail if detail else ""))
    sys.exit(0 if all(o[2] for o in out) else 1)


asyncio.run(main())
