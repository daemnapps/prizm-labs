"""Offline: both services are stand-ins, nothing is sent."""
import copy, datetime, json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import page, tracker as R

D = {"brand": "acme", "state": "approved", "question": "q", "leave_out": ["acme"], "windows": [7, 14, 30, 60, 90], "growing": {"min_growth": 1.2, "last_days": 3, "min_last": 1.0},
     "kalodata": {"categories": ["Beauty"], "money_floor": 70, "min_video_share": 0.3, "read": 100, "check": 8, "keep": 3},
     "trendtrack": {"categories": ["Beauty > Face"], "countries": ["US"], "money_floor": 100, "min_ads": 5, "min_new_ads": 3, "min_traffic_growth": 0, "read_winning": 10, "read_growing": 10, "check": 4, "keep": 3}}
TODAY = (datetime.datetime.utcnow() - datetime.timedelta(hours=8)).date()
FLAT = [100.0] * 180
UP = [100.0] * 173 + [200, 200, 200, 200, 250, 250, 250]          # up in the last week, still climbing
STALLED = [100.0] * 173 + [400, 400, 400, 400, 50, 50, 50]        # up in the last week, already falling
SLOW = [20.0] * 90 + [60.0] * 90                                  # up over 90 days, flat lately
CAPS = {"kalodata": 5.0, "trendtrack": 500.0}


def kp(i, shop, name="Thing", rev=5000, vid=4000):
    return {"product_id": str(i), "product_name": name, "seller_name": shop, "revenue": rev, "video_revenue": vid, "unit_price": 20, "sales_volumn": 9, "master_image_url": "https://x/%s.jpg" % i}


def wk(v):
    day = lambda n: (TODAY - datetime.timedelta(days=7 * (len(v) - n) + 1)).isoformat()
    return [{"from": day(n), "to": (datetime.date.fromisoformat(day(n)) + datetime.timedelta(days=6)).isoformat(), "activeAds": x} for n, x in enumerate(v)]


def tp(i, shop, title="Thing", rev=90000, weeks=None):
    return {"weeklyHistory": wk(weeks or [40] * 26), "id": "%s:1" % i, "title": title, "url": "https://%s.com/products/x" % shop, "imageUrl": "https://x/%s.jpg" % i, "price": {"amountUsd": 30}, "sales": {"monthlyRevenueUsd": rev},
            "ads": {"active": 40, "launched30d": 8}, "shop": {"id": "s%s" % i, "name": shop, "domain": shop + ".com"}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); (Path(self.tmp.name) / "brands").mkdir()
        os.environ["AI_WORKSPACE"] = self.tmp.name
        self.sent, self.called = [], []
        self.won = [kp(1, "Solo"), kp(2, "Acme Official Store"), kp(3, "Duo", vid=10), kp(4, "Trio"), kp(5, "Trio")]
        self.grew = [kp(10, "Riser"), kp(11, "Stall"), kp(1, "Solo")]
        self.trend = {"10": UP, "11": STALLED, "1": [500.0] * 180, "4": FLAT, "5": [90.0] * 180}; self.half = {}
        self.twon = [tp(1, "bigshop", rev=99000), tp(2, "bigshop"), tp(3, "othershop", rev=95000), tp(4, "acme")]
        self.tgrew = [tp(7, "climber", weeks=[20] * 25 + [80]), tp(8, "stopper", weeks=[20] * 13 + [90] * 12 + [70]), tp(9, "shrinker", weeks=[90] * 25 + [10])]
        self.cost = {}
    def tearDown(self):
        del os.environ["AI_WORKSPACE"]; self.tmp.cleanup()
    def money_for(self, pid, dates):
        t = self.trend.get(pid, FLAT) or []
        a, b = (int(dates[4:-3]), 0) if dates.startswith("last") else [(TODAY - datetime.date.fromisoformat(x)).days for x in dates.split("~")]
        b = b - 1 if b else 0
        return sum(t[len(t) - a: len(t) - b]) or 1
    def send(self, path, body):
        self.sent.append((path, body))
        if "balance" in path: return {"balance": 17.5}
        if "category" in path: return [{"category_name": "Beauty", "category_id": "7"}]
        if "detail" in path: return {"revenue": self.half.get(body["product_id"], sum(self.trend.get(body["product_id"], FLAT) or [])), "video_number": 12, "creator_number": 7}
        rows = copy.deepcopy(self.grew if body["sort_field"]["field"] == "revenue_growth_rate" else self.won)
        for r in rows:
            share = r["video_revenue"] / r["revenue"]; r["revenue"] = self.money_for(r["product_id"], body["date_range"]); r["video_revenue"] = r["revenue"] * share
        return rows
    def call(self, path, params=None, body=None):
        self.called.append((path, body))
        if path == "/v1/usage": return {"credits": {"totalRemaining": 21000}}, 0, "21000"
        if "facets" in path: return {"data": [{"id": 1, "path": "Beauty"}, {"id": 2, "path": "Beauty > Face"}, {"id": 3, "path": "Beauty > Face > Skin"}, {"id": 4, "path": "Beauty > Facelift"}]}, 0, None
        if path == "/v1/products/query":
            rows = self.tgrew if "minAdsLaunched" in body else self.twon
            return {"data": copy.deepcopy(rows), "pagination": {"nextCursor": None}}, self.cost.get(path, 4 * len(rows)), None
        raise AssertionError(path)
    def go(self, label="a", caps=None, sources=("kalodata", "trendtrack"), d=None, now=None):
        return R.run(d or D, caps or CAPS, list(sources), label, self.send, self.call, now)
    keys = staticmethod(lambda rows: [r["key"] for r in rows])


class Lists(Base):
    def win(self, res, src, w, l): return self.keys(res["sources"][src]["windows"][str(w)][l])
    def test_what_lands_where(self):
        r = self.go()
        self.assertEqual(self.win(r, "kalodata", 7, "growing"), ["k:11", "k:10"])   # 11 drops inside the week, which totals cannot see
        self.assertEqual(self.win(r, "kalodata", 7, "winning"), ["k:1", "k:4"])  # 2 is ours, 3 is not sold by video, 5 is 4's shop again
        self.assertEqual(self.win(r, "trendtrack", 7, "growing"), ["t:7:1"])           # 8 is falling, 9 shrinks
        self.assertEqual(self.win(r, "trendtrack", 7, "winning"), ["t:1:1", "t:3:1", "t:8:1"])  # by money; second one from bigshop and ours left out; 9 is under the ad floor
        p = r["sources"]["kalodata"]["products"]["k:10"]
        self.assertEqual((p["pushers"]["videos"], p["pushers"]["creators"], p["price"]), (12, 7, 20))
    def test_every_window(self):
        self.trend["10"] = SLOW; self.won.append(kp(10, "Riser")); r = self.go()
        for w in (7, 14, 30): self.assertNotIn("k:10", self.win(r, "kalodata", w, "growing"))
        x = r["sources"]["kalodata"]["windows"]
        self.assertEqual((self.win(r, "kalodata", 90, "growing"), x["90"]["growing"][0]["growth"], x["90"]["growing"][0]["money"]), (["k:10"], 3.0, 5400))
        self.assertEqual(x["60"]["winning"][0]["money"], 30000)
    def test_totals_become_growth(self):
        g = D["growing"]; st = lambda sp, w, **k: R.span_stats(sp, w, g, **k)
        a = st({7: (700, 7), 14: (1050, 14)}, 7); self.assertEqual((a["growth"], a["rising"]), (2.0, True))
        self.assertEqual(st({7: (700, 7), 14: (1000, 13)}, 7)["growth"], 2.0)                          # a day short is counted as a day short
        b = st({7: (70, 7), 30: (3000, 30), 60: (3500, 60)}, 30); self.assertFalse(b["rising"])       # up over 30 days, already dropping
        self.assertTrue(st({7: (700, 7), 14: (701, 14)}, 7)["new"]); self.assertIsNone(st({7: (700, 7)}, 7)["growth"])
        self.assertFalse(st({7: (700, 7)}, 7)["rising"]); self.assertIsNone(st({7: (700, 7)}, 14)["money"])
        self.assertFalse(st({14: (1400, 14), 30: (1500, 30)}, 14)["rising"])                           # nothing known of the last week
    def test_longer_than_30_days_is_read_in_pieces(self):
        self.assertEqual(R.spans([7, 14, 30, 60, 90]), [(7, 0), (14, 0), (30, 0), (60, 30), (90, 60)])
        self.go(); got = [b["date_range"] for p, b in self.sent if p.endswith("product/rank")]
        day = lambda n: (TODAY - datetime.timedelta(days=n)).isoformat()
        self.assertEqual(got, ["last7Day", day(14) + "~" + day(1), "last30Day", day(60) + "~" + day(31), day(90) + "~" + day(61), "last7Day", day(14) + "~" + day(1), "last30Day"])
        self.assertEqual({b["date_range"] for p, b in self.sent if p.endswith("detail")}, {"last180Day"})
    def test_on_one_list_per_window(self):
        for x in self.go()["sources"].values():
            for w in x["windows"].values(): self.assertFalse(set(self.keys(w["growing"])) & set(self.keys(w["winning"])))
    def test_a_wrong_half_year_total_is_not_used(self):
        self.half["10"] = 5; self.trend["10"] = SLOW; self.won.append(kp(10, "Riser"))
        self.assertNotIn("k:10", self.win(self.go(), "kalodata", 90, "growing"))
    def test_what_is_asked_for(self):
        self.go(); ranks = [b for p, b in self.sent if p.endswith("product/rank")]
        for b in ranks:
            self.assertEqual((b["category_ids"], b["need_image"], b["need_extra"]), (["7"], 1, True))
            self.assertFalse([k for k in b if "follower" in k or "ai" == k])
        self.assertEqual([b["revenue_range"] for b in ranks][:3], [">70", ">140", ">300"])
        q = [b for p, b in self.called if p == "/v1/products/query"]
        self.assertEqual(q[0]["categoryIds"], [2, 3]); self.assertEqual((q[0]["sortBy"], q[1]["adsLaunchedPeriod"]), ("est-sales", "14d"))
        self.assertEqual({p for p, b in self.called}, {"/v1/usage", "/v1/facets/categories", "/v1/products/query"})
    def test_ads_by_window(self):
        g = D["growing"]
        up = R.ad_stats([10] * 13 + [30] * 13, 90, g, 5); self.assertEqual((up["growth"], up["rising"], up["held"]), (3.0, True, True))
        self.assertFalse(R.ad_stats([10] * 13 + [30] * 13, 30, g, 5)["rising"])                 # flat lately is not growth
        new = R.ad_stats([10, 60, 90], 30, g, 5); self.assertEqual((new["new"], new["growth"], new["rising"], new["held"]), (True, None, True, False))
        self.assertFalse(R.ad_stats([10] * 24 + [80, 60], 14, g, 5)["rising"])                  # already coming down
        self.assertFalse(R.ad_stats([], 7, g, 5)["held"])
    def test_a_week_still_running_is_not_counted(self):
        self.tgrew = [tp(7, "climber", weeks=[20] * 24 + [80, 2])]; self.tgrew[0]["weeklyHistory"][-1]["to"] = (TODAY + datetime.timedelta(days=3)).isoformat()
        self.assertEqual(self.win(self.go(), "trendtrack", 7, "growing"), ["t:7:1"])
    def test_only_what_is_for_our_customer(self):
        d = dict(D, audience={"must": ["men", "men s", "razor bumps"], "never": ["women", "women s"]})
        f = lambda n, shop="": R.fits({"name": n, "shop": shop}, d)
        self.assertEqual([f("Face wash for Men"), f("Men's balm"), f("Razor Bumps serum"), f("Women's razor bumps"), f("For men and women"), f("Women"), f("Night cream"), f("Night cream", "Men Co")], [True, True, True, False, False, False, False, True])
        self.assertTrue(R.fits({"name": "x"}, D))
        res = self.go(d=d); self.assertEqual([w for s in res["sources"].values() for x in s["windows"].values() for l in R.LISTS for w in x[l]], [])
    def test_searches_are_read_one_by_one_and_priced(self):
        d = copy.deepcopy(D); d["kalodata"]["searches"] = [{"word": "razor bumps", "for": "Bumps"}, {"word": "beard", "for": "Beard"}]
        self.assertEqual(R.need(d, "kalodata"), 1.9)
        res = self.go(d=d, sources=("kalodata",)); ranks = [b for p, b in self.sent if p.endswith("product/rank")]
        self.assertEqual((len(ranks), {b["keyword"] for b in ranks}), (10, {"razor bumps", "beard"})); self.assertLessEqual(res["credits_spent"]["kalodata"], 1.9)
        self.assertEqual(res["sources"]["kalodata"]["products"]["k:1"]["for"], "Bumps")
        self.assertEqual(res["sources"]["kalodata"]["products"]["k:1"]["totals"]["30"], 15000)
    def test_unknown_category_spends_one_read(self):
        d = copy.deepcopy(D); d["kalodata"]["categories"] = ["Nope"]; res = self.go(d=d, sources=("kalodata",))
        self.assertIn("Nope", res["stopped"]["kalodata"]); self.assertEqual(res["credits_spent"]["kalodata"], 0.1)


class Money(Base):
    def test_plan_covers_the_run(self):
        res = self.go()
        for s in CAPS: self.assertLessEqual(res["credits_spent"][s], R.need(D, s))
        self.assertEqual((R.need(D, "kalodata"), R.need(D, "trendtrack")), (1.7, 80.0))
    def test_account_charge_is_recorded(self):
        left = iter([17.5, 16.4]); ok = self.send
        self.send = lambda p, b: {"balance": next(left)} if "balance" in p else ok(p, b)
        self.assertEqual(self.go()["kalodata_account_charged"], 1.1)
    def test_held_dials_send_nothing(self):
        with self.assertRaises(SystemExit): self.go(d=dict(D, state="held"))
        self.assertEqual((self.sent, self.called), ([], []))
    def test_low_ceiling_sends_nothing(self):
        for caps in ({"kalodata": 1.6, "trendtrack": 500}, {"kalodata": 5, "trendtrack": 79}):
            with self.assertRaises(SystemExit): self.go(caps=caps)
        self.assertEqual((self.sent, self.called), ([], []))
        self.assertFalse(R.home(D).exists())
    def test_empty_account_sends_nothing_paid(self):
        self.send = lambda p, b: {"balance": 0.2}
        with self.assertRaises(SystemExit): self.go()
    def test_purse_refuses_before_sending(self):
        n = []
        with self.assertRaises(R.OverCeiling): R.kalodata(D, R.Purse(0.15), lambda p, b: n.append(p) or self.send(p, b), lambda a, f: f())
        self.assertEqual(len(n), 1)
    def test_overcharge_stops_the_source_and_keeps_what_was_paid_for(self):
        self.cost = {"/v1/products/query": 600}; res = self.go()
        self.assertIn("charged", res["stopped"]["trendtrack"]); self.assertEqual(res["complete"], ["kalodata"])
        self.assertEqual(res["credits_spent"]["trendtrack"], 600)
    def test_a_crash_keeps_the_raw_reads(self):
        def bad(path, params=None, body=None):
            if body and "minAdsLaunched" in body: raise ValueError("boom")
            return self.call_ok(path, params, body)
        self.call_ok, self.call = self.call, bad
        res = self.go(); self.assertIn("boom", res["stopped"]["trendtrack"])
        self.assertTrue((R.home(D) / "a" / "raw" / "trendtrack-winning.json").exists()); self.assertTrue((R.home(D) / "a" / "list.json").exists())
    def test_a_stopped_run_is_finished_without_paying_twice(self):
        ok, hits = self.call, []
        def bad(path, params=None, body=None):
            if body and "minAdsLaunched" in body: raise ValueError("boom")
            return ok(path, params, body)
        self.call = bad; a = self.go(sources=("trendtrack",)); self.call = ok; self.called = []
        b = R.run(D, CAPS, ["trendtrack"], "a", self.send, self.call, finish=True)
        self.assertEqual(b["complete"], ["trendtrack"]); self.assertEqual(len([p for p, _ in self.called if p == "/v1/products/query"]), 1)
        self.assertGreater(b["credits_spent"]["trendtrack"], a["credits_spent"]["trendtrack"])
        with self.assertRaises(SystemExit): R.run(D, CAPS, ["trendtrack"], "a", self.send, self.call, finish=True)
    def test_finishing_keeps_the_same_ceiling(self):
        self.cost = {}; ok = self.call
        def bad(path, params=None, body=None):
            if body and "minAdsLaunched" in body: raise ValueError("boom")
            return ok(path, params, body)
        self.call = bad; spent = self.go(sources=("trendtrack",))["credits_spent"]["trendtrack"]; self.call = ok
        b = R.run(D, {"trendtrack": spent}, ["trendtrack"], "a", self.send, self.call, finish=True)
        self.assertIn("ceiling", b["stopped"]["trendtrack"])
    def test_one_slow_answer_is_not_a_lost_run(self):
        ok = self.send
        def slow(path, body):
            if path.endswith("detail") and body["product_id"] == "10": raise TimeoutError("slow")
            return ok(path, body)
        self.send = slow; r = self.go(sources=("kalodata",)); self.assertEqual(r["complete"], ["kalodata"])
        self.assertEqual(r["sources"]["kalodata"]["products"]["k:10"]["pushers"], {})
    def test_finishing_one_source_keeps_the_other(self):
        ok = self.send
        def bad(path, body):
            if path.endswith("detail"): raise SystemExit("down")
            return ok(path, body)
        self.send = bad; a = self.go(); self.assertEqual(a["complete"], ["trendtrack"]); self.send = ok
        b = R.run(D, CAPS, ["kalodata"], "a", self.send, self.call, finish=True)
        self.assertEqual((b["complete"], sorted(b["credits_spent"])), (["kalodata", "trendtrack"], ["kalodata", "trendtrack"]))
    def test_slow_down_is_waited_out(self):
        n, waits = [], []
        def post(p, b):
            n.append(p)
            if len(n) < 3: raise SystemExit("refused: 2017 Try again later")
            return "ok"
        self.assertEqual(R.paced(post, waits.append)("/x", {}), "ok"); self.assertEqual(len(n), 3)
        def dead(p, b): n.append(p); raise SystemExit("refused: 401")
        del n[:]
        with self.assertRaises(SystemExit): R.paced(dead, waits.append)("/x", {})
        self.assertEqual(len(n), 1)
    def test_rebuild_spends_nothing(self):
        a = self.go(); n = [p for p, _ in self.sent if "balance" not in p]; q = len([p for p, _ in self.called if "query" in p])
        b = R.run(D, {}, ["kalodata", "trendtrack"], "a", self.send, self.call, rebuild=True)
        self.assertEqual([p for p, _ in self.sent if "balance" not in p], n); self.assertEqual(len([p for p, _ in self.called if "query" in p]), q)
        self.assertEqual((b["credits_spent"], b["ran_at"], b["stopped"]), (a["credits_spent"], a["ran_at"], {}))
        self.assertEqual(b["sources"]["kalodata"]["windows"]["30"]["winning"][0]["key"], a["sources"]["kalodata"]["windows"]["30"]["winning"][0]["key"])
    def test_rebuild_cannot_buy_what_is_missing(self):
        self.go(); n = len([p for p, _ in self.sent if p.endswith("detail")])
        next((R.home(D) / "a" / "raw").glob("kalodata-detail-*")).rename(R.home(D) / "gone.txt")
        R.run(D, {}, ["kalodata", "trendtrack"], "a", self.send, self.call, rebuild=True)
        self.assertEqual(len([p for p, _ in self.sent if p.endswith("detail")]), n)
    def test_never_overwrites_a_run(self):
        self.go(); n = len(self.sent)
        with self.assertRaises(SystemExit): self.go()
        self.assertEqual(len(self.sent), n)
    def test_next_read_stays_under_its_own_ceiling(self):
        k = R.next_read({"source": "kalodata", "id": "9", "name": "A b"}, "d"); t = R.next_read({"source": "trendtrack", "id": "5:handle:x y", "name": ""}, "d")
        self.assertIn("--product 9", k["command"]); self.assertEqual(k["credits"], 0.1)
        self.assertIn("'/v1/products/5:handle:x y/ads'", t["command"]); self.assertIn("--max-credits 36", t["command"])


class Matching(unittest.TestCase):
    row = staticmethod(lambda shop, name, domain=None: {"shop": shop, "name": name, "domain": domain})
    def test_certain(self):
        self.assertTrue(R.same_product(self.row("Medix US Store", "Medix Zero Pore Pad 2.0 toner for men"), self.row("medix", "Zero Pore Pad", "medix.com")))
    def test_never_guessed(self):
        for a, b in ((("Medix", "Zero Pore Pad"), ("medix", "Collagen Night Mask")), (("Medix", "Zero Pore Pad"), ("medixy", "Zero Pore Pad")), (("Medix", "Pad"), ("medix", "Pad")), (("", "Zero Pore Pad"), ("", "Zero Pore Pad"))):
            self.assertFalse(R.same_product(self.row(*a), self.row(*b)))


class History(Base):
    def moves(self, res, w=7): return {r["key"]: r["move"] for s in res["sources"].values() for l in R.LISTS for r in s["windows"][str(w)][l]}
    def test_folded_row(self):
        self.won[0] = kp(1, "Bigshop US", "Bigshop Face Brush Pro vibrating"); self.grew[2] = kp(1, "Bigshop US", "Bigshop Face Brush Pro vibrating"); self.twon[0] = tp(1, "bigshop", "Face Brush Pro")
        res = self.go(); self.assertEqual(res["sources"]["kalodata"]["products"]["k:1"]["also"], "t:1:1")
        self.assertEqual([r["key"] for r in res["sources"]["trendtrack"]["windows"]["7"]["winning"] if r.get("folded")], ["t:1:1"])
        b = self.go("b"); self.assertEqual(set(self.moves(b).values()), {"steady"}); self.assertEqual(b["gone"], [])
    def test_new_climbing_falling_gone(self):
        self.assertEqual(set(self.moves(self.go()).values()), {"first run"})
        self.trend.update({"4": [800.0] * 180, "6": [300.0] * 180}); self.won = [kp(4, "Trio"), kp(6, "Fresh"), kp(1, "Solo")]; self.grew = []; self.twon = [tp(3, "othershop", rev=95000)]
        b = self.go("b"); m = self.moves(b)
        self.assertEqual((m["k:4"], m["k:6"], m["k:1"], m["t:3:1"]), ("climbing", "new", "falling", "climbing"))
        self.assertEqual([g["key"] for g in b["gone"]], ["k:10", "k:11", "t:1:1"])
    def test_moved_between_lists(self):
        self.go(); self.trend["1"] = [x * 5 for x in UP]
        self.assertEqual(self.moves(self.go("b"))["k:1"], "moved from winning")
    def test_a_different_search_is_not_compared(self):
        self.go(); d = copy.deepcopy(D); d["trendtrack"]["query"] = "men"
        b = self.go("b", d=d); self.assertEqual(set(self.moves(b).values()), {"first run"}); self.assertEqual(b["gone"], [])
    def test_unread_source_is_not_gone(self):
        self.go(); b = self.go("b", sources=("kalodata",)); self.assertEqual(b["gone"], [])
        c = self.go("c"); self.assertEqual({r["move"] for r in c["sources"]["trendtrack"]["windows"]["7"]["winning"]}, {"steady"})
    def test_sources_read_on_different_days_show_together(self):
        self.go(sources=("trendtrack",)); self.go("b", sources=("kalodata",), now=datetime.datetime(2099, 1, 2, tzinfo=datetime.timezone.utc))
        n = R.newest(R.history(D)); self.assertEqual(sorted(n["sources"]), ["kalodata", "trendtrack"]); self.assertEqual(n["read"]["kalodata"], "2099-01-02")
        self.assertIsNone(R.newest([]))
    def test_pick_keeps_top_videos_one_per_creator(self):
        page.get_picture = lambda u, f: f.parent.mkdir(parents=True, exist_ok=True) or f.write_bytes(b'x') > 0; page.small = lambda f: None; page.tiktok_cover = lambda l: "https://c/x.jpg"
        self.go(); hit = next(r for r in R.all_products(R.newest(R.history(D))) if r["key"] == "k:1")
        rows = [{"video_id": str(i), "belonged_creator_handle": h, "revenue": m, "views": 5, "link": "https://t/%d" % i} for i, (h, m) in enumerate((("a", 5), ("b", 9), ("a", 8), ("c", None)))]
        pk = json.loads(R.save_pick(D, hit, rows, "d").read_text()); self.assertEqual([v["video_id"] for v in pk["videos"]], ["1", "2", "3"])
        t = (Path(self.tmp.name) / json.loads(page.build(D, R.history(D), R.plan(D)))["page"]).read_text(); self.assertIn("1. @b", t)
    def test_market_sums_by_kind_and_grows_like_for_like(self):
        d = dict(D, types=[{"name": "Brush", "words": ["brush"]}]); self.won = [kp(1, "Solo", "Face Brush"), kp(4, "Trio", "Cream")]; self.grew = []; self.twon = [tp(1, "shopa", "Brush set", rev=7000)]; self.tgrew = []
        self.trend["1"] = [10.0] * 150 + [20.0] * 30; self.go(d=d); m = R.market(d, "a")
        self.assertEqual((m["Brush"]["shop"], m["Brush"]["growth"], m["Brush"]["store"], m["Other"]["shop"]), (600, 2.0, 7000, 3000))
        page.get_picture = lambda u, f: f.parent.mkdir(parents=True, exist_ok=True) or f.write_bytes(b'x') > 0; page.small = lambda f: None
        (R.home(d) / "unique.json").write_text(json.dumps({"products": [{"key": "t:1:1", "what": "A set"}, {"key": "gone", "what": "x"}]}))
        t = (Path(self.tmp.name) / json.loads(page.build(d, R.history(d), R.plan(d)))["page"]).read_text(); self.assertIn("What men buy", t); self.assertIn("A set", t)
        self.assertEqual(R.kind({"name": "Brushed steel"}, d["types"]), "Other")
    def test_page_before_and_after(self):
        page.get_picture = lambda u, f: f.parent.mkdir(parents=True, exist_ok=True) or f.write_bytes(b'x') > 0; page.small = lambda f: None
        p = json.loads(page.build(dict(D, state="held"), [], R.plan(D))); t = (Path(self.tmp.name) / p["page"]).read_text()
        self.assertIn("Run the first list?", t)
        self.won[0]["product_name"] = "<script>x</script>"; self.go()
        p = json.loads(page.build(D, R.history(D), R.plan(D))); t = (Path(self.tmp.name) / p["page"]).read_text()
        self.assertNotIn("<script>x", t); self.assertIn("90 days", t); self.assertIn("Growing fast", t); self.assertNotIn("Run the first list?", t); self.assertTrue(p["pictures"])


if __name__ == "__main__":
    unittest.main()
