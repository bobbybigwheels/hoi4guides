import asyncio, json, os, sys
from playwright.async_api import async_playwright
import pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "ussr-guide.html").resolve().as_uri()
async def fresh(pg, route):
    await pg.goto(URL + "#/"); await pg.evaluate("sessionStorage.clear(); localStorage.clear()")
    await pg.goto(URL + "#/"); await pg.reload(); await pg.wait_for_timeout(80)
    await pg.evaluate(f"location.hash = {json.dumps(route)}"); await pg.wait_for_timeout(100)
async def main():
  (ROOT / "tests" / "shots").mkdir(exist_ok=True)
  out=[]
  async with async_playwright() as p:
    b = await p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
    for vp,size,mob in [("desktop",{"width":1440,"height":1280},False),("mobile",{"width":390,"height":844},True)]:
        pg = await b.new_page(viewport=size, is_mobile=mob, has_touch=mob)
        st = lambda: pg.evaluate("document.querySelector('#main').scrollTop")
        # deep link back chain
        await pg.goto(URL + "#/library/mountains/mountaineer"); await pg.evaluate("sessionStorage.clear()"); await pg.reload(); await pg.wait_for_timeout(120)
        seq=[]
        for _ in range(3):
            await pg.click("#backBtn"); await pg.wait_for_timeout(120); seq.append(await pg.evaluate("location.hash||'#/'"))
        out.append((vp,"Back from a deep link (no history)", seq==["#/library/mountains","#/library","#/"], " → ".join(seq)))
        # template back with real scroll: situation near the bottom
        await fresh(pg, "#/library")
        await pg.click("#acc-garrison .acc-h"); await pg.wait_for_timeout(150)
        s1 = await st()
        await pg.click("#acc-garrison .tcard"); await pg.wait_for_timeout(120)
        await pg.click("[data-back]"); await pg.wait_for_timeout(150)
        s2 = await st(); op = await pg.evaluate("document.querySelector('#acc-garrison').classList.contains('open')")
        out.append((vp,"Template card → detail → in-page Back (bottom situation)", op and abs(s1-s2)<=2 and (s1>0 or not mob), f"scroll {s1}→{s2}, open={op}"))
        # long page scroll restore, every back method
        for how in ["top Back","browser back","Escape"] + (["bottom Back"] if mob else []):
            await fresh(pg, "#/s/knowledge")
            await pg.evaluate("document.querySelector('#main').scrollTop = 1500"); await pg.wait_for_timeout(60); s1 = await st()
            await pg.evaluate("location.hash='#/s/steps'"); await pg.wait_for_timeout(100)
            if how=="top Back": await pg.click("#backBtn")
            elif how=="browser back": await pg.go_back()
            elif how=="Escape": await pg.keyboard.press("Escape")
            else: await pg.click("#bBack")
            await pg.wait_for_timeout(150); s2 = await st()
            out.append((vp,f"{how} from a long page (Soviet Game Knowledge)", s1>0 and abs(s1-s2)<=2 and (await pg.evaluate("location.hash"))=="#/s/knowledge", f"{s1}→{s2}"))
        # progress saved by an older build (other storage key, positional ids) is carried over once
        legacy = await pg.evaluate("DATA.meta.legacy || null")
        if legacy and vp == "desktop":
            ids = legacy["ids"]; old_ids = list(ids)[:2] + [k for k in ids if not k.startswith("y")][:1]
            old = {"ticks": {k: True for k in old_ids}, "recent": [{"id": old_ids[0], "t": 1}], "date": {"y": 1937, "m": 4},
                   "paranoia": "30", "q": "", "mode": "desktop"}
            await pg.goto(URL + "#/"); await pg.evaluate("localStorage.clear()")
            await pg.evaluate(f"localStorage.setItem({json.dumps(legacy['key'])}, {json.dumps(json.dumps(old))})")
            await pg.reload(); await pg.wait_for_timeout(120)
            new = await pg.evaluate("JSON.parse(localStorage.getItem(DATA.meta.storage))")
            meter = next(iter(legacy.get("meters", {})), None)
            ok = (all(new["ticks"].get(ids[k]) == 2 for k in old_ids) and new["date"] == {**old["date"], "d": 1}
                  and new["recent"][0]["id"] == ids[old_ids[0]] and (not meter or new["meters"][meter] == "30"))
            await pg.evaluate(f"location.hash = '#/s/steps'"); await pg.wait_for_timeout(100)
            shown = await pg.evaluate(f"document.querySelector(\"[data-st='{ids[old_ids[0]]}']\").classList.contains('s2')")
            out.append((vp, "Old saved progress carried over as done (ticks, date, recent, meter)", ok and shown, ", ".join(ids[k] for k in old_ids)))
        # index.html opens the tracker; old index.html#/… links land in the full guide; the guide links back
        if sys.argv[1:] == [] and vp == "desktop":
            idx = (ROOT / "index.html").resolve().as_uri(); app = (ROOT / "ussr.html").resolve().as_uri()
            await pg.goto("about:blank"); await pg.goto(idx); await pg.wait_for_timeout(200)
            to_app = pg.url == app
            await pg.goto("about:blank"); await pg.goto(idx + "#/s/focus"); await pg.wait_for_timeout(200)
            to_guide = pg.url == URL + "#/s/focus"
            await pg.goto("about:blank"); await pg.goto(app + "#/s/focus"); await pg.wait_for_timeout(200)
            old_link = pg.url == URL + "#/s/focus"
            await pg.goto(URL + "#/"); await pg.wait_for_timeout(100)
            await pg.click("text=Back to the tracker"); await pg.wait_for_timeout(250)
            back = pg.url == app
            out.append((vp, "index.html opens the tracker; old #/… links open the full guide; guide links back",
                        to_app and to_guide and old_link and back, f"app={to_app} guide={to_guide} old={old_link} back={back}"))
        await pg.close()
    await b.close()
  for o in out: print(("OK  " if o[2] else "XX  ")+o[0]+" | "+o[1]+" | "+o[3])
  json.dump(out, open(str(ROOT / "tests" / "targeted.json"),"w"))
asyncio.run(main())
