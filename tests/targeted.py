import asyncio, json, os
from playwright.async_api import async_playwright
import pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = (ROOT / "index.html").as_uri()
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
        await pg.close()
    await b.close()
  for o in out: print(("OK  " if o[2] else "XX  ")+o[0]+" | "+o[1]+" | "+o[3])
  json.dump(out, open(str(ROOT / "tests" / "targeted.json"),"w"))
asyncio.run(main())
