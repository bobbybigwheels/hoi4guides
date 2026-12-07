"""Fast checks for engine/build.py. Run: python3 -m unittest discover tests"""
import json, pathlib, shutil, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import build  # noqa: E402

GUIDES = sorted(p.parent for p in (ROOT / "guides").glob("*/guide.json"))


class ParseRange(unittest.TestCase):
    def test_ranges(self):
        y = lambda yr, m: yr * 12 + m
        cases = {"~Sep 1936": [y(1936, 8)] * 2, "1938": [y(1938, 0), y(1938, 11)], "Late 1940": [y(1940, 8), y(1940, 11)],
                 "Early 1945": [y(1945, 0), y(1945, 3)], "Jun 1941 – 1943": [y(1941, 5), y(1943, 11)],
                 "Aug–Sep 1939": [y(1939, 7), y(1939, 8)], "14 Jun 1938": [y(1938, 5)] * 2, "Every 180 days": None}
        for text, want in cases.items():
            self.assertEqual(build.parse_range(text), want, text)


class EveryGuide(unittest.TestCase):
    def test_builds_cleanly(self):
        self.assertTrue(GUIDES, "no guides found")
        for folder in GUIDES:
            with self.subTest(guide=folder.name):
                g = build.Guide(folder)
                data = g.build()
                self.assertEqual(g.errors, [])
                ids = [i["id"] for grp in data["checklist"] for i in grp["items"]]
                self.assertEqual(len(ids), len(set(ids)))
                page = build.render(data)
                self.assertLess(len(page.encode()), build.SIZE_BUDGET)
                for old, new in data["meta"].get("legacy", {}).get("ids", {}).items():
                    self.assertIn(new, g.ids, f"legacy id {old} maps to missing id {new}")

    def test_build_is_deterministic(self):
        for folder in GUIDES:
            with self.subTest(guide=folder.name):
                self.assertEqual(build.render(build.Guide(folder).build()), build.render(build.Guide(folder).build()))


class Archive(unittest.TestCase):
    def test_keeps_last_five_by_version_with_own_storage(self):
        root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        data = build.Guide(GUIDES[0]).build()
        for v in ["v1.2.9", "v1.2.10", "v1.3.0", "v1.0.0", "v1.1.0", "v1.2.0"]:
            d = json.loads(json.dumps(data))
            d["meta"]["version"] = v
            build.archive(d, "g.html", root)
        folder = root / "versions" / data["meta"]["id"]
        kept = sorted(p.name for p in folder.glob("*.html"))
        self.assertEqual(kept, ["g-v1.1.0.html", "g-v1.2.0.html", "g-v1.2.10.html", "g-v1.2.9.html", "g-v1.3.0.html"])
        page = (folder / "g-v1.3.0.html").read_text(encoding="utf-8")
        self.assertIn('"storage":"%s@v1.3.0"' % data["meta"]["storage"], page)
        self.assertIn('"archived":true', page)
        self.assertNotIn('"legacy":', page)

    def test_pause_list(self):
        data = build.Guide(ROOT / "guides" / "ussr").build()
        self.assertTrue(data["pause"])


class Tracker(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        shutil.copytree(ROOT / "guides" / "ussr", self.tmp / "guides" / "ussr")

    def build(self, edit=None):
        f = self.tmp / "guides" / "ussr" / "tracker.json"
        if edit:
            cfg = json.loads(f.read_text(encoding="utf-8"))
            edit(cfg)
            f.write_text(json.dumps(cfg), encoding="utf-8")
        return build.build_tracker(self.tmp / "guides" / "ussr", self.tmp)

    def test_builds_from_the_guide(self):
        data = self.build()
        self.assertIsNotNone(data)
        self.assertEqual(data["meta"]["slots"], 3)
        self.assertEqual(data["focus"][0]["t"], "Heavy Industry")
        self.assertEqual([f["t"] for f in data["focus"] if f["slot"]], ["The USSR Academy of Sciences", "Leningrad Polytechnical Institute"])
        chain = [f["t"] for f in data["focus"] if f["id"].startswith("f-wait-1-")]
        self.assertEqual(chain, ["Secure the Administration", "Socialism in One Country", "The Collectivization Process"])
        ids = [x["id"] for col in ("focus", "pp", "research", "objectives") for x in data[col]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue((self.tmp / "ussr.html").exists())
        self.assertTrue(list((self.tmp / "versions" / "ussr").glob("ussr-v*.html")))

    def test_every_item_is_quoted_from_the_guide(self):
        self.assertIsNone(self.build(lambda c: c["pp"].append({"id": "pp-x", "t": "Invented advisor", "d": "1936"})))

    def test_duplicate_id(self):
        self.assertIsNone(self.build(lambda c: c["research"].append(dict(c["research"][0]))))


class Validation(unittest.TestCase):
    def broken(self, edit):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copytree(ROOT / "guides" / "ussr", tmp / "g")
        md = tmp / "g" / "guide.md"
        md.write_text(edit(md.read_text(encoding="utf-8")), encoding="utf-8")
        g = build.Guide(tmp / "g")
        g.build()
        return " | ".join(g.errors)

    def test_missing_item_id(self):
        self.assertIn("has no {#id}", self.broken(lambda s: s.replace(" {#pause-on-1-jan-focus-heavy}", "", 1)))

    def test_duplicate_id(self):
        self.assertIn("duplicate id", self.broken(lambda s: s.replace("{#research-basic-machine-tools}", "{#pause-on-1-jan-focus-heavy}", 1)))

    def test_unknown_link(self):
        self.assertIn("unknown id '#no-such-id'", self.broken(lambda s: s.replace("(#focus)", "(#no-such-id)", 1)))

    def test_unknown_branch(self):
        self.assertIn("names a branch that guide.json does not define", self.broken(lambda s: s.replace("::: branch latewar asia", "::: branch latewar moon", 1)))

    def test_unclosed_branch(self):
        self.assertIn("has no closing", self.broken(lambda s: s[:s.rindex(":::")] + s[s.rindex(":::") + 3:]))

    def test_tracked_rows(self):
        data = build.Guide(ROOT / "guides" / "ussr").build()
        focus = next(sc for sc in data["sections"] if sc.get("kind") == "focus")
        table = next(b for b in focus["blocks"] if b["t"] == "table")
        self.assertTrue(all(table["ids"]), "every focus row is tickable")
        self.assertTrue(all(f["id"] for f in data["focusPlan"]))
        self.assertIn(table["ids"][0], data["plan"])

    def test_date_outside_years(self):
        self.assertIn("outside the guide's years", self.broken(lambda s: s.replace("| 1946 | Pacific fleet", "| 1952 | Pacific fleet", 1)))


if __name__ == "__main__":
    unittest.main()
