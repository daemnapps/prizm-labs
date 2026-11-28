"""The owner's page for one brand read by deep.py. The numbers come from the saved read; the formats and takeaways come from reading.json, which
a person or their session writes after looking at the ads. Spends nothing."""
import base64, json, re
import page

E = page.E
CSS = page.CSS + '''.big3{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(46%,150px),1fr))}.big3 div{border-top:4px solid var(--acc);padding-top:8px}.big3 b{font:700 30px/1.1 var(--display);display:block}.big3 span{color:var(--mut);font-size:15px}
.f{border-top:1px solid var(--line);padding:18px 0;display:grid;gap:8px}.f h3{margin:0;font-size:21px}.ads{display:grid;gap:10px;grid-template-columns:repeat(auto-fill,minmax(min(30%,140px),1fr));max-width:560px}.ad{color:inherit;text-decoration:none;min-width:0}.ad img,.ad .no{width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:8px;background:var(--soft);display:block}.ad b{font-family:var(--display);display:block;margin-top:4px}.ad small{color:var(--mut);font-size:13px;display:block;overflow-wrap:anywhere}
.chips.o li{border-color:var(--line)}.line{width:100%;height:120px;display:block}.line polyline{fill:none;stroke:var(--acc);stroke-width:3;vector-effect:non-scaling-stroke}.ends{display:flex;justify-content:space-between;color:var(--mut);font-size:15px}.us{background:var(--soft);border-radius:12px;padding:18px}.us ul{margin:8px 0 0;padding-left:20px}.us li{padding:3px 0}'''


def load(d, name, default):
    f = d / (name + ".json")
    return json.loads(f.read_text()).get("data", default) if f.exists() else default


def ads(d):
    """Every ad read, by its Meta number."""
    return {str(a["id"]).replace("facebook_", ""): a for n in ("ads-longest", "ads-newest") for a in load(d, n, []) or []}


def digest(d):
    """What a person reads to name the formats: each ad's age, copies, reach, page, words."""
    out = []
    for i, a in sorted(ads(d).items(), key=lambda z: -((z[1].get("metrics") or {}).get("reach") or 0)):
        c, m = a.get("content") or {}, a.get("metrics") or {}
        out.append("%s | %s days | %s | %s copies | reach %s | %s | %s\n   words: %s\n   said: %s" % (i, a.get("daysRunning"), (a.get("media") or {}).get("type"), m.get("duplicates"), m.get("reach"), (a.get("advertiser") or {}).get("name"), c.get("landingPageUrl"),
                   (c.get("body") or "").replace("\n", " / ")[:300], (c.get("transcript") or "")[:300].replace("\n", " ")))
    return "\n".join(out)


def pictures(d, ids=None):
    """The ads' covers, into the run folder. Free."""
    got = 0
    for i, a in ads(d).items():
        if ids and i not in ids: continue
        m = a.get("media") or {}
        u = m.get("thumbnailUrl") or (m.get("mediaUrl") if m.get("type") == "image" else None)
        f = d / "pictures" / ("ad-%s.jpg" % i)
        if u and page.https(u) and (f.exists() or page.get_picture(u, f)): page.small(f); got += 1
    return got


def build(d, domain, today):
    r, A = json.loads((d / "reading.json").read_text()), ads(d)
    for f in r["formats"]:
        missing = [i for i in f["ads"] if i not in A]
        if missing: raise SystemExit("reading.json names ads that were not read: %s" % missing)
    pictures(d, {i for f in r["formats"] for i in f["ads"]})
    shop = load(d, "shop", {}) or {}
    hist = [(x["period"], x["value"]) for x in ((shop.get("advertising") or {}).get("history") or [])][:-1]      # the week still running is left out
    sales, readings = shop.get("sales") or {}, (load(d, "sales", {}) or {}).get("history") or []
    us = next((c["share"] for c in ((shop.get("traffic") or {}).get("topCountries") or []) if c["countryCode"] == "US"), None)
    imgs = {}
    def one(i):
        a, f = A[i], d / "pictures" / ("ad-%s.jpg" % i)
        pic = '<div class="no"></div>'
        if f.exists(): imgs[i] = "data:image/jpeg;base64," + base64.b64encode(f.read_bytes()).decode(); pic = '<img alt="" data-p="%s">' % E(i)
        reach = (a.get("metrics") or {}).get("reach")
        return '<a class="ad" href="https://www.facebook.com/ads/library/?id=%s">%s<b>%s days</b><small>%s%s</small></a>' % (E(i), pic, E(a.get("daysRunning")), page.money(reach).replace("$", "") + " reach, " if reach else "", E((a.get("advertiser") or {}).get("name")))
    num = lambda b, t: "<div><b>%s</b><span>%s</span></div>" % (E(b), E(t))
    big = [num(page.money(sales.get("estMonthlySales")), "30 days" + (", first reading %s" % page.money(readings[0]["estMonthlySales"]) if readings else ""))] if sales.get("estMonthlySales") else []
    if sales.get("unitsSold"): big.append(num("{:,}".format(int(sales["unitsSold"])), "items sold, 30 days"))
    if us is not None: big.append(num("%d%%" % round(us * 100), "of visitors in the US"))
    h = ['<title>%s</title><meta name="claude:viewport-fit-sides" content="cover"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=Space+Grotesk:wght@600;700&display=swap"><style>%s</style><main>' % (E(r["page_name"]), CSS),
         '<section><h1>%s</h1><p class="m" style="margin-top:8px">TrendTrack, %s. Figures are estimates. Reach is Europe and UK only.</p></section>' % (E(r["title"]), E(today)),
         '<section class="us"><h2 style="margin:0">What to take for us</h2><ul>%s</ul></section>' % "".join("<li><b>%s</b> %s</li>" % (E(a), E(b)) for a, b in r["take"]), '<section class="big3">%s</section>' % "".join(big)]
    if len(hist) > 2 and max(v for _, v in hist):
        top = max(hist, key=lambda z: z[1])
        pts = " ".join("%.1f,%.1f" % (i * 600.0 / (len(hist) - 1), 112 - 104.0 * v / top[1]) for i, (_, v) in enumerate(hist))
        h.append('<section><h2>Live ads, by week</h2><svg class="line" viewBox="0 0 600 120" preserveAspectRatio="none" role="img" aria-label="Live ads by week"><polyline points="%s"/></svg><div class="ends"><span>%s: %d</span><span>Peak, %s: %d</span><span>%s: %d</span></div></section>' % ((pts,) + sum([(E(p), v) for p, v in (hist[0], top, hist[-1])], ())))
    h.append("<section><h2>Their formats</h2>%s</section>" % "".join('<article class="f"><h3>%s</h3><p class="m">%s</p><div class="ads">%s</div></article>' % (E(f["name"]), E(f["what"]), "".join(one(i) for i in f["ads"])) for f in r["formats"]))
    land = {}
    for x in load(d, "landing", []) or []:
        k = re.sub(r"^https?://", "", x["url"]).rstrip("/"); land[k] = land.get(k, 0) + x["activeAdsCount"]
    land = sorted(land.items(), key=lambda z: -z[1])[:7]
    if land: h.append('<section><h2>Where ads send people</h2><div class="kinds">%s</div></section>' % "".join('<div class="kind"><div class="k" style="overflow-wrap:anywhere">%s</div><div><div class="bar a"><i style="width:%.1f%%"></i><b>%d ads</b></div></div></div>' % (E(k.split("/", 1)[-1].replace("-", " ") if "/" in k else k), 74.0 * v / land[0][1], v) for k, v in land))
    pf = d / "pages.json"
    live = [p for p in sorted(((json.loads(pf.read_text()) or {}).get("facebookPages") or []) if pf.exists() else [], key=lambda p: -(p.get("runningAds") or 0)) if p.get("runningAds")][:6]
    if live: h.append('<section><h2>Who the ads come from</h2><div class="two">%s</div></section>' % "".join('<div class="src"><b>%s</b><span>%d live ads, %s</span></div>' % (E(p["name"]), p["runningAds"], E((p.get("rank") or "").lower())) for p in live))
    if r.get("offer"): h.append('<section><h2>Offer</h2><ul class="chips o">%s</ul></section>' % "".join("<li>%s</li>" % E(x) for x in r["offer"]))
    h.append("<section><details><summary>Limits</summary><ul>%s</ul></details></section></main>" % "".join("<li>%s</li>" % E(x) for x in r.get("limits", []) + ["%d of their ads read" % len(A), "Read from ad words and covers, not watched"]))
    t = "\n".join(h)
    (d / "brand-research.html").write_text(t + "\n")
    (d / "pictures").mkdir(exist_ok=True)
    (d / "pictures" / "publish-this.html").write_text(t + '<script>(function(d){document.querySelectorAll("[data-p]").forEach(function(i){i.src=d[i.dataset.p]})})(%s);</script>' % json.dumps(imgs))
    return d / "pictures" / "publish-this.html"
