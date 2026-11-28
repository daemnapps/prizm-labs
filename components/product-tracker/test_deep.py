import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import deep
class T(unittest.TestCase):
    def setUp(self): self.t = tempfile.TemporaryDirectory(); self.sent = []
    def tearDown(self): self.t.cleanup()
    def call(self, path, params=None, body=None):
        self.sent.append(path)
        if path == "/v1/lookup": return {"data": [{"shop": {"id": "s"}}]}, 0, None
        if path.endswith("/sales/history"): raise SystemExit("down")
        return {"data": []}, (2.5 if "ads" in path else 0), None
    def out(self): return Path(self.t.name) / "x"
    def test_low_ceiling_sends_nothing(self):
        with self.assertRaises(SystemExit): deep.run("a.com", 100, self.call, self.out())
        self.assertEqual(self.sent, [])
    def test_one_failure_does_not_stop_the_rest(self):
        spent, failed = deep.run("a.com", 180, self.call, self.out()); self.assertEqual(list(failed), ["sales"]); self.assertLessEqual(spent, 180)
        self.assertTrue((self.out() / "similar.json").exists())
        with self.assertRaises(SystemExit): deep.run("a.com", 180, self.call, self.out())
class Page(unittest.TestCase):
    def test_page_from_a_saved_read(self):
        import json, deep_page, page
        page.get_picture = lambda u, f: f.parent.mkdir(parents=True, exist_ok=True) or f.write_bytes(b"x") > 0; page.small = lambda f: None
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); w = lambda n, x: (d / (n + ".json")).write_text(json.dumps(x))
            ad = {"id": "facebook_9", "daysRunning": 40, "media": {"type": "image", "mediaUrl": "https://x/y.jpg"}, "advertiser": {"name": "<b>Page"}, "metrics": {"reach": 5000, "duplicates": 2}, "content": {"body": "words here", "landingPageUrl": "https://a.com/x"}}
            w("ads-longest", {"data": [ad]}); w("ads-newest", {"data": []}); w("landing", {"data": [{"url": "https://a.com/pages/red-skin", "activeAdsCount": 3}, {"url": "http://a.com/pages/red-skin", "activeAdsCount": 1}]})
            w("shop", {"data": {"sales": {"estMonthlySales": 566000, "unitsSold": 14000}, "advertising": {"history": [{"period": "2026-0%d-01" % i, "value": i} for i in range(1, 6)]}}})
            self.assertIn("words here", deep_page.digest(d))
            w("reading", {"page_name": "A Research", "title": "A", "take": [["x", "y"]], "formats": [{"name": "Split", "what": "z", "ads": ["9"]}]})
            t2 = deep_page.build(d, "a.com", "2026-11-26").read_text()
            for x in ("$566K", "40 days", "red skin", "4 ads", "&lt;b&gt;Page", "data:image/jpeg"): self.assertIn(x, t2)
            w("reading", {"page_name": "A", "title": "A", "take": [], "formats": [{"name": "Split", "what": "z", "ads": ["404"]}]})
            with self.assertRaises(SystemExit): deep_page.build(d, "a.com", "2026-11-26")


if __name__ == "__main__": unittest.main()
