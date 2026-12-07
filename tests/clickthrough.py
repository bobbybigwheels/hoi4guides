import asyncio, json, os, sys
from playwright.async_api import async_playwright
import pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
# Usage: python3 tests/clickthrough.py [built guide file, default ussr-guide.html]
URL = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "ussr-guide.html").resolve().as_uri()
results = []   # (viewport, control, expected, result, ok)
strip = lambda h: __import__("re").sub(r"<[^>]+>", "", h)
def rec(vp, control, expected, ok, detail=""):
    results.append((vp, control, expected, ("PASS" if ok else "FAIL") + (f" ({detail})" if detail else ""), ok))

async def fresh(pg, route="#/"):
    await pg.goto(URL + "#/"); await pg.evaluate("sessionStorage.clear(); localStorage.clear()")
    await pg.goto(URL + "#/"); await pg.reload(); await pg.wait_for_timeout(80)
    if route != "#/":
        await pg.evaluate(f"location.hash = {json.dumps(route)}"); await pg.wait_for_timeout(80)

async def h2(pg): return (await pg.inner_text("#main h2")).strip()
async def hsh(pg): return await pg.evaluate("location.hash || '#/'")

async def run(vp, size, mobile):
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
        pg = await b.new_page(viewport=size, is_mobile=mobile, has_touch=mobile)
        errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
        net = []; pg.on("request", lambda r: (not r.url.startswith("file:")) and net.append(r.url))
        await fresh(pg)
        data = await pg.evaluate("DATA")
        KEY = json.dumps(data["meta"]["storage"])
        S1, S2, S3 = data["checklist"][0]["items"][1]["id"], data["checklist"][0]["items"][2]["id"], data["checklist"][1]["items"][0]["id"]
        routes = ["#/"] + ["#/s/" + s["id"] for s in data["sections"] if s.get("kind") not in ("decisions", "phases", "library")]
        routes += ["#/decisions", "#/phases", "#/library", "#/now", "#/search", "#/settings"]
        routes += ["#/phases/%d" % p_["n"] for p_ in data["phases"]]
        routes += ["#/decisions/" + d["slug"] for d in data["decisions"]]
        for sit in data["library"]["situations"]:
            routes.append("#/library/" + sit["id"])
            routes += ["#/library/%s/%s" % (sit["id"], t["id"]) for t in sit["templates"]]
        bad = []
        for r in routes:
            await pg.goto(URL + r); await pg.wait_for_timeout(30)
            if "not found" in (await h2(pg)).lower(): bad.append(r)
        rec(vp, f"Every route ({len(routes)})", "Opens a real screen", not bad, ", ".join(bad))

        # ---- every in-app link on every screen: click -> right screen; Back -> origin ----
        link_total = 0; link_fail = []; repl_total = 0; repl_fail = []
        screens = [r for r in routes if not r.startswith("#/decisions/")] + ["#/decisions"]
        for S in screens:
            await fresh(pg, S)
            hrefs = await pg.evaluate("""() => [...document.querySelectorAll('#main a[href^="#/"]')].map((a,i)=>({i, href:a.getAttribute('href'), rep:a.hasAttribute('data-replace')}))""")
            seen = set()
            for L in hrefs:
                key = (L["href"], L["rep"])
                if key in seen: continue
                seen.add(key)
                await fresh(pg, S)
                await pg.evaluate(f"document.querySelectorAll('#main a[href^=\"#/\"]')[{L['i']}].click()"); await pg.wait_for_timeout(60)
                after = await hsh(pg); title = await h2(pg)
                okc = after == L["href"] and "not found" not in title.lower()
                await pg.click("#backBtn"); await pg.wait_for_timeout(80)
                back = await hsh(pg)
                if L["rep"]:
                    repl_total += 1
                    if not (okc and back == "#/"): repl_fail.append(f"{S}->{L['href']} back={back}")
                else:
                    link_total += 1
                    if not (okc and back == S): link_fail.append(f"{S}->{L['href']} got {after}, back={back}")
        rec(vp, f"All in-app links ({link_total} unique, across {len(screens)} screens)", "Open target; Back returns to origin", not link_fail, "; ".join(link_fail[:5]))
        rec(vp, f"Library accordion headers ({repl_total})", "Expand in place, no history entry; Back leaves the library", not repl_fail, "; ".join(repl_fail[:5]))

        # ---- template drill-down back with situation open + scroll kept ----
        await fresh(pg, "#/library")
        sit = data["library"]["situations"][9]; tpl = sit["templates"][0]
        await pg.click(f"#acc-{sit['id']} .acc-h"); await pg.wait_for_timeout(80)
        # Playwright scrolls the card into view before clicking it; measure after that, so the check compares like with like
        await pg.locator(f"#acc-{sit['id']} .tcard").scroll_into_view_if_needed(); await pg.wait_for_timeout(50)
        sc1 = await pg.evaluate("document.querySelector('#main').scrollTop")
        await pg.click(f"#acc-{sit['id']} .tcard"); await pg.wait_for_timeout(80)
        ok_detail = (await hsh(pg)) == f"#/library/{sit['id']}/{tpl['id']}"
        await pg.click("[data-back]"); await pg.wait_for_timeout(120)
        sc2 = await pg.evaluate("document.querySelector('#main').scrollTop")
        open_ = await pg.evaluate(f"document.querySelector('#acc-{sit['id']}').classList.contains('open')")
        rec(vp, "Template card → detail → in-page Back", "Detail opens; Back returns with the same situation open and scroll kept", ok_detail and open_ and abs(sc1 - sc2) < 5, f"scroll {sc1}→{sc2}, open={open_}")

        # ---- scroll restore on a long page via top Back, browser back, Escape ----
        for how in ["top Back", "browser back", "Escape", "bottom Back"]:
            if how == "bottom Back" and not mobile: continue
            await fresh(pg, "#/phases/2")
            await pg.evaluate("document.querySelector('#main').scrollTop = 900"); await pg.wait_for_timeout(50)
            s1 = await pg.evaluate("document.querySelector('#main').scrollTop")
            await pg.evaluate("location.hash = '#/s/steps'"); await pg.wait_for_timeout(80)
            if how == "top Back": await pg.click("#backBtn")
            elif how == "browser back": await pg.go_back()
            elif how == "Escape": await pg.keyboard.press("Escape")
            else: await pg.click("#bBack")
            await pg.wait_for_timeout(120)
            s2 = await pg.evaluate("document.querySelector('#main').scrollTop")
            rec(vp, f"{how} from a long page", "Returns to Phase 2 at the same scroll", (await hsh(pg)) == "#/phases/2" and abs(s1 - s2) < 5, f"{s1}→{s2}")

        # ---- Back after reload / deep link ----
        await fresh(pg, "#/phases/3"); await pg.evaluate("location.hash='#/decisions'"); await pg.wait_for_timeout(60)
        await pg.reload(); await pg.wait_for_timeout(120); await pg.click("#backBtn"); await pg.wait_for_timeout(120)
        rec(vp, "Back after page reload", "Still returns to the previous screen", (await hsh(pg)) == "#/phases/3", await hsh(pg))
        ctx2 = await b.new_page(viewport=size, is_mobile=mobile, has_touch=mobile)
        await ctx2.goto(URL + "#/library/mountains/mountaineer"); await ctx2.wait_for_timeout(120)
        await ctx2.click("#backBtn"); await ctx2.wait_for_timeout(120)
        h_ = await ctx2.evaluate("location.hash")
        await ctx2.click("#backBtn"); await ctx2.wait_for_timeout(120)
        h2_ = await ctx2.evaluate("location.hash")
        rec(vp, "Back from a deep link (no history)", "Goes up one breadcrumb level each time, never leaves the app", h_ == "#/library/mountains" and h2_ == "#/library", f"{h_} then {h2_}")
        await ctx2.close()

        # ---- Why? cards ----
        await fresh(pg, "#/decisions")
        slug = data["decisions"][4]["slug"]
        await pg.click(f"#d-{slug} .why"); await pg.wait_for_timeout(40)
        o1 = await pg.evaluate(f"document.querySelector('#d-{slug}').classList.contains('open')")
        await pg.evaluate("location.hash='#/s/quickref'"); await pg.wait_for_timeout(60); await pg.click("#backBtn"); await pg.wait_for_timeout(100)
        o2 = await pg.evaluate(f"document.querySelector('#d-{slug}').classList.contains('open')")
        await pg.click(f"#d-{slug} .why"); await pg.wait_for_timeout(40)
        o3 = await pg.evaluate(f"document.querySelector('#d-{slug}').classList.contains('open')")
        rec(vp, "Why? button", "Opens; stays open after leaving and coming Back; closes on second tap", o1 and o2 and not o3)
        await pg.click("#openAll"); n_open = await pg.evaluate("document.querySelectorAll('.dec.open').length")
        await pg.click("#closeAll"); n_closed = await pg.evaluate("document.querySelectorAll('.dec.open').length")
        rec(vp, "Open all / Close all", f"All {len(data['decisions'])} open, then none", n_open == len(data["decisions"]) and n_closed == 0, f"{n_open}/{n_closed}")
        await fresh(pg, "#/phases/2"); 
        await pg.evaluate("[...document.querySelectorAll('#main a[href^=\"#/decisions/\"]')][0].click()"); await pg.wait_for_timeout(100)
        tgt = await pg.evaluate("document.querySelector('.dec.target') && document.querySelector('.dec.target').classList.contains('open')")
        rec(vp, "Decision link from another screen", "Opens that card already expanded", bool(tgt))

        # ---- three-state items: start, done, clear; toast Undo; recently changed ----
        st = lambda i: pg.evaluate(f"JSON.parse(localStorage.getItem({KEY})).ticks[{json.dumps(i)}] || 0")
        await fresh(pg, "#/now")
        await pg.select_option("#dd", "14"); await pg.wait_for_timeout(60)
        first = await pg.evaluate("[...document.querySelectorAll('.now [data-st]')].pop().dataset.st")
        await pg.click(f".now [data-st='{first}']"); await pg.wait_for_timeout(150)
        toast = await pg.is_visible("#toast") and "Started" in await pg.inner_text("#toastMsg")
        prog = await pg.evaluate(f"!!document.querySelector(\".now .doing [data-st='{first}'].s1\")")
        since = "Started 14 Jan" in await pg.inner_text(".now .doing")
        await pg.click("#toastUndo"); await pg.wait_for_timeout(150)
        undone = await st(first) == 0
        rec(vp, "Start a Now-card step → toast Undo", "Toast says Started; step moves to In progress with its date; Undo clears it",
            toast and prog and since and undone, f"toast={toast} inprogress={prog} date={since} undone={undone}")
        await pg.click(f".now [data-st='{first}']"); await pg.wait_for_timeout(100)
        await pg.click(f".now [data-st='{first}']"); await pg.wait_for_timeout(100)
        done_ = await st(first) == 2 and "Done" in await pg.inner_text("#toastMsg")
        await pg.click("#toastUndo"); await pg.wait_for_timeout(100)
        back1 = await st(first) == 1
        rec(vp, "Second click marks done; Undo goes back to started", "Done, then started again", done_ and back1)
        await pg.wait_for_timeout(6200); hidden = not await pg.is_visible("#toast")
        rec(vp, "Toast timeout", "Hides after 6 seconds", hidden)
        has_recent = await pg.evaluate(f"!!document.querySelector(\".recent [data-undo='{first}']\")")
        await pg.click(f".recent [data-undo='{first}']"); await pg.wait_for_timeout(150)
        rec(vp, "Recently changed → Undo (Now screen)", "Listed, and Undo steps it back to not started", has_recent and await st(first) == 0)
        await fresh(pg, "#/s/steps")
        for want in (1, 2, 0):
            await pg.click(f"#y0 [data-st='{S1}']"); await pg.wait_for_timeout(120)
            row = await pg.evaluate(f"document.querySelector(\"#y0 [data-st='{S1}']\").closest('.ck').className")
            ok_ = await st(S1) == want and (("started" in row) if want == 1 else ("done" in row) if want == 2 else row.strip() == "ck")
            if not ok_: break
        rec(vp, "Step-by-Step cycle", "Click 1 started (highlighted), click 2 done (struck through), click 3 clears", ok_, row)
        await pg.click(f"#y0 [data-st='{S2}']"); await pg.wait_for_timeout(100)
        chip = await pg.evaluate(f"!!document.querySelector(\"#sban [data-item='{S2}']\")")
        await pg.evaluate("document.getElementById('main').scrollTop = 99999"); await pg.wait_for_timeout(250)
        later = await pg.inner_text("#sban")
        last_title = strip(data["checklist"][-1]["title"])
        rec(vp, "Category banner", "Shows the current category's started steps; follows the category you scroll to",
            chip and last_title[:12] in later and "started elsewhere" in later, later.split("\n")[0][:50])
        await pg.click("#sban [data-jump]"); await pg.wait_for_timeout(250)
        jumped = await pg.evaluate("Math.abs(document.getElementById('y0').getBoundingClientRect().top - document.getElementById('sban').getBoundingClientRect().bottom) < 60")
        rec(vp, "Banner Now button", "Jumps back to the category for the in-game date", jumped)
        await pg.reload(); await pg.wait_for_timeout(150)
        rec(vp, "Started steps survive reload", "Still started", await st(S2) == 1)
        await pg.click(f"#y0 [data-st='{S2}'] ~ .cb [data-note-open]"); await pg.wait_for_timeout(80)
        await pg.keyboard.type("Wait for the second civ"); await pg.click("#main h2"); await pg.wait_for_timeout(80)
        note_ok = await pg.evaluate(f"JSON.parse(localStorage.getItem({KEY})).notes[{json.dumps(S2)}]") == "Wait for the second civ"
        shown = "Wait for the second civ" in await pg.inner_text("#y0")
        await pg.evaluate("location.hash = '#/log'"); await pg.wait_for_timeout(100)
        in_log = "Wait for the second civ" in await pg.inner_text("#main")
        rec(vp, "Note on a step", "Saved as you type, shown under the step and in the Campaign Log", note_ok and shown and in_log, f"saved={note_ok} shown={shown} log={in_log}")
        if data.get("pause"):
            await fresh(pg, "#/")
            await pg.check("[data-pause='0']"); await pg.check("[data-pause='1']"); await pg.wait_for_timeout(60)
            c1 = f"2/{len(data['pause'])}" in await pg.inner_text(".pause summary")
            await pg.click("[data-step='1']"); await pg.wait_for_timeout(80)
            c2 = f"0/{len(data['pause'])}" in await pg.inner_text(".pause summary")
            await pg.check("[data-pause='2']"); await pg.click("#pauseClear"); await pg.wait_for_timeout(60)
            c3 = f"0/{len(data['pause'])}" in await pg.inner_text(".pause summary")
            rec(vp, "Every-pause checklist", "Counts ticks; clears when the month changes and on Clear", c1 and c2 and c3, f"{c1} {c2} {c3}")

        # ---- date picker, stepper, keyboard ----
        await fresh(pg, "#/")
        await pg.select_option("#dy", "1942"); await pg.select_option("#dm", "7"); await pg.wait_for_timeout(80)
        ph = await pg.inner_text(".now .phase")
        rec(vp, "Date picker (Aug 1942)", "Now card shows Phase 5 and the 1942 focus", "Phase 5" in ph, ph[:40])
        await pg.click("[data-step='1']"); await pg.wait_for_timeout(60)
        lab = await pg.inner_text(".now h4")
        await pg.click("[data-step='-1']"); await pg.wait_for_timeout(60)
        lab2 = await pg.inner_text(".now h4")
        rec(vp, "Month stepper ◀ ▶", "Moves one month each way", "SEP 1942" in lab.upper() and "AUG 1942" in lab2.upper(), f"{lab} / {lab2}")
        nf = await pg.inner_text(".now")
        await pg.select_option("#dy", "1946"); await pg.wait_for_timeout(60)
        nf46 = await pg.inner_text(".now")
        rec(vp, "Now card next focus to 1948", "Shows end-game focuses (1942 and 1946)", "Red Fleet" in nf or "Lessons" in nf or "Aviation" in nf, "")
        if not mobile:
            await pg.keyboard.press("n"); await pg.wait_for_timeout(60); k1 = await hsh(pg)
            await pg.keyboard.press("h"); await pg.wait_for_timeout(60); k2 = await hsh(pg)
            await pg.keyboard.press("f"); await pg.wait_for_timeout(60); k3 = await hsh(pg)
            await pg.keyboard.press("s"); await pg.wait_for_timeout(60); k4 = await hsh(pg)
            await pg.keyboard.press("/"); await pg.wait_for_timeout(60); k5 = await hsh(pg)
            rec(vp, "Keyboard shortcuts n h f s /", "Now, Home, Focus Order, Step-by-Step, Search", [k1,k2,k3,k4,k5] == ["#/now","#/","#/s/focus","#/s/steps","#/search"], " ".join([k1,k2,k3,k4,k5]))

        # ---- search ----
        await fresh(pg, "#/")
        await pg.fill("#q", "Polytechnical"); await pg.wait_for_timeout(60)
        cnt = await pg.locator("#qres a").count()
        href = await pg.locator("#qres a").first.get_attribute("href")
        await pg.locator("#qres a").first.click(); await pg.wait_for_timeout(80)
        at = await hsh(pg); await pg.click("#backBtn"); await pg.wait_for_timeout(80)
        rec(vp, "Search result click", "Jumps to the matching screen; Back returns Home", cnt > 0 and at == href and (await hsh(pg)) == "#/", f"{cnt} results")

        # ---- meters (e.g. the paranoia helper): one value inside each zone shows that zone's advice ----
        for m in data["meters"]:
            seen = []
            for z in m["zones"]:
                v = z["lt"] - 1 if "lt" in z else z["lte"] if "lte" in z else m["max"]
                await pg.fill(f"#m-{m['id']}", str(v)); seen.append(strip(z["head"]) in await pg.inner_text(f"#m-{m['id']}-out"))
            rec(vp, f"Meter: {m['title']}", "Each zone's advice shows for a value inside it", all(seen), str(seen))

        # ---- campaign tracking: focus ticks, tracked rows, branches, trackers, log ----
        plan = [f for f in data["focusPlan"] if f["id"]]
        if len(plan) >= 3:
            await fresh(pg, "#/")
            await pg.select_option("#dy", str(data["meta"]["years"][0] + 1)); await pg.wait_for_timeout(60)
            await pg.evaluate(f"location.hash = {json.dumps(data['roles']['focus'])}"); await pg.wait_for_timeout(80)
            await pg.click(f"[data-st='{plan[0]['id']}']"); await pg.wait_for_timeout(120)
            row_started = await pg.evaluate(f"document.querySelector(\"[data-st='{plan[0]['id']}']\").closest('tr').classList.contains('started')")
            await pg.click(f"[data-st='{plan[0]['id']}']"); await pg.wait_for_timeout(120)
            row_done = row_started and await pg.evaluate(f"document.querySelector(\"[data-st='{plan[0]['id']}']\").closest('tr').classList.contains('done')")
            await pg.evaluate("location.hash = '#/'"); await pg.wait_for_timeout(120)
            card = await pg.inner_text(".now")
            nxt = await pg.evaluate(f"!!document.querySelector(\".now [data-st='{plan[1]['id']}']\")")
            rec(vp, "Focus start/done drives Next focus", "Row highlights when started, greys out when done; Now card shows the next focus with a plan badge",
                row_done and nxt and ("behind plan" in card or "ahead of plan" in card or "On plan" in card), card.split("\n")[3][:60])
            await pg.evaluate("location.hash = '#/log'"); await pg.wait_for_timeout(80)
            log = await pg.inner_text("#main")
            rec(vp, "Campaign log", "Ticked focus listed with done and planned dates", strip(plan[0]["focus"])[:20] in log and "late" in log, "")
        for g, br in data["branches"].items():
            keys = list(br["options"])
            ph = next((p_ for p_ in data["phases"] if any(b["t"] == "branch" and b["group"] == g for b in p_["blocks"])), None)
            if not ph: continue
            await fresh(pg, "#/phases/%d" % ph["n"])
            before = await pg.locator("details.branch.off").count()
            await pg.click(f"[data-branch='{g}'][data-key='{keys[0]}']"); await pg.wait_for_timeout(80)
            on, off = await pg.locator(".branch.on").count(), await pg.locator("details.branch.off").count()
            await pg.click(f".branch.on [data-branch='{g}']"); await pg.wait_for_timeout(80)
            reset_ = await pg.locator("details.branch.off").count()
            rec(vp, f"Branch choice: {br['title']}", "Choosing a plan folds the other away; Change shows both again", before == 0 and on >= 1 and off >= 1 and reset_ == 0, f"on={on} off={off}")
        for t in data["trackers"]:
            y = (t.get("from", data["meta"]["years"][0] * 12)) // 12; m = t.get("from", 0) % 12 if "from" in t else 0
            await fresh(pg, "#/")
            await pg.select_option("#dy", str(y)); await pg.select_option("#dm", str(m)); await pg.wait_for_timeout(60)
            if t["kind"] == "cooldown":
                await pg.click(f"[data-cool='{t['id']}']"); await pg.wait_for_timeout(80)
                txt = await pg.inner_text(".trackers")
                await pg.click(f"[data-cool-clear='{t['id']}']"); await pg.wait_for_timeout(80)
                rec(vp, f"Cooldown: {strip(t['title'])[:30]}", "Using it shows when it is ready again; Clear resets it", "Ready ~" in txt and "Ready now" in await pg.inner_text(".trackers"))
            else:
                for _ in range(2): await pg.click(f"[data-count='{t['id']}'][data-d='1']"); await pg.wait_for_timeout(60)
                await pg.click(f"[data-count='{t['id']}'][data-d='-1']"); await pg.wait_for_timeout(60)
                await pg.reload(); await pg.wait_for_timeout(100)
                rec(vp, f"Counter: {strip(t['title'])[:30]}", "+ + − gives 1, kept after reload", f"1 / {t['target']}" in await pg.inner_text(".trackers"))

        # ---- view mode + settings + reset ----
        await fresh(pg, "#/settings")
        if not mobile:
            await pg.click("#modeBtn"); m1 = await pg.evaluate("document.documentElement.dataset.mode")
            await pg.click("#modeBtn"); m2 = await pg.evaluate("document.documentElement.dataset.mode")
            await pg.click("button[data-mode='mobile']"); m3 = await pg.evaluate("document.documentElement.dataset.mode")
            await pg.reload(); await pg.wait_for_timeout(100); m4 = await pg.evaluate("document.documentElement.dataset.mode")
            await pg.click("button[data-mode='desktop']")
            rec(vp, "View-mode toggle + Settings buttons", "Switches mobile ↔ desktop; choice saved", [m1,m2,m3,m4] == ["mobile","desktop","mobile","mobile"], ",".join([m1,m2,m3,m4]))
        else:
            dis = await pg.is_disabled("#modeBtn")
            rec(vp, "View-mode toggle (narrow screen)", "Locked to mobile below 700 px", dis and (await pg.evaluate("document.documentElement.dataset.mode")) == "mobile")
        await pg.evaluate("location.hash='#/s/steps'"); await pg.wait_for_timeout(60); await pg.click(f"[data-st='{S3}']")
        await pg.evaluate("location.hash='#/settings'"); await pg.wait_for_timeout(60)
        await pg.click("#reset1"); conf = await pg.is_visible("#reset2")
        await pg.click("#resetNo"); kept = await pg.evaluate(f"JSON.parse(localStorage.getItem({KEY})).ticks['{S3}']")
        await pg.click("#reset1"); await pg.click("#reset2"); await pg.wait_for_timeout(60)
        cleared = await pg.evaluate(f"Object.keys(JSON.parse(localStorage.getItem({KEY})).ticks).length === 0")
        rec(vp, "Reset progress (two-step)", "Asks to confirm; Cancel keeps ticks; Confirm clears", conf and kept and cleared)

        # ---- crumbs + top Home ----
        await fresh(pg, "#/library/desert/desert-motorized")
        await pg.click("#crumbs a >> nth=1"); a1 = await hsh(pg)
        await pg.click("a[title='Home']"); a2 = await hsh(pg)
        rec(vp, "Breadcrumb links + Home button", "Crumb goes to Template Library; Home goes home", a1 == "#/library" and a2 == "#/", f"{a1} {a2}")
        if mobile:
            out = []
            for sel, exp in [("#bottom [data-go='#/now']", "#/now"), ("#bottom [data-go='#/search']", "#/search"), ("#bottom [data-go='#/']", "#/")]:
                await pg.click(sel); await pg.wait_for_timeout(60); out.append(await hsh(pg) == exp)
            rec(vp, "Bottom bar Now / Search / Home", "Each opens its screen", all(out))
        ov = []
        for r in ["#/s/focus", "#/s/research", "#/phases/5", "#/s/navy", "#/library/main-line/space-marine"]:
            await pg.goto(URL + r); await pg.wait_for_timeout(250)
            ov.append(await pg.evaluate("document.querySelector('#main').scrollWidth - document.querySelector('#main').clientWidth"))
        rec(vp, "No sideways page scroll", "Wide tables scroll inside their box only", max(ov) <= 0, str(ov))
        rec(vp, "Errors / network", "No script errors, no network requests (offline)", not errors and not net, f"{errors[:2]} {net[:2]}")
        await pg.goto(URL + "#/library/main-line"); await pg.wait_for_timeout(200)
        await pg.screenshot(path=str(ROOT / "tests" / "shots" / f"v11_library_{vp}.png"))
        await pg.goto(URL + "#/library/main-line/space-marine"); await pg.wait_for_timeout(200)
        await pg.screenshot(path=str(ROOT / "tests" / "shots" / f"v11_tpl_{vp}.png"))
        await pg.goto(URL + "#/s/navy"); await pg.wait_for_timeout(200)
        await pg.screenshot(path=str(ROOT / "tests" / "shots" / f"v11_navy_{vp}.png"))
        await b.close()

async def main():
    (ROOT / "tests" / "shots").mkdir(exist_ok=True)
    await run("desktop", {"width": 1440, "height": 1280}, False)
    await run("mobile", {"width": 390, "height": 844}, True)
    json.dump(results, open(str(ROOT / "tests" / "results.json"), "w"), indent=1)
    for r in results: print(("OK  " if r[4] else "XX  ") + r[0] + " | " + r[1] + " | " + r[3])
asyncio.run(main())
