"""The owner's page: the newest run as two picture lists, or how it works before the first run. Built into runs/, published by a person."""
import html, json, pathlib, re, sys, urllib.parse, urllib.request
import tracker

E = lambda x: html.escape(str(x if x is not None else ""))
CSS = """
/* what needs the owner on top, then two lists of pictures, then how it works */
:root{--bg:#f2f5ee;--fg:#14231b;--mut:#55635a;--line:#cbd6c5;--card:#fff;--acc:#0b5a30;--soft:#dde8d4;--up:#0b5a30;--down:#9a3412;--two:#c98a2b;--display:"Space Grotesk",system-ui,sans-serif;--text:Inter,system-ui,sans-serif}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0c100f;--fg:#eaf0e4;--mut:#9eaa9d;--line:#28322c;--card:#141a17;--acc:#bbc79e;--soft:#1f2a22;--up:#bbc79e;--down:#f0a37c;--two:#d9a24a;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0c100f;--fg:#eaf0e4;--mut:#9eaa9d;--line:#28322c;--card:#141a17;--acc:#bbc79e;--soft:#1f2a22;--up:#bbc79e;--down:#f0a37c;--two:#d9a24a;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font:17px/1.4 var(--text)}
main{max-width:980px;margin:auto;padding-block:28px 64px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:grid;gap:40px;grid-template-columns:minmax(0,1fr)}
h1,h2,h3,.big{font-family:var(--display);text-wrap:balance}h1{font-size:34px;line-height:1.1;margin:0}h2{font-size:24px;margin:0 0 14px}h3{font-size:18px;margin:18px 0 10px}p{margin:0}.m{color:var(--mut)}
svg.i{width:34px;height:34px;stroke:var(--acc);fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;display:block}
.ask{background:var(--acc);color:var(--bg);border-radius:12px;padding:20px;display:grid;gap:14px}.ask .big{font-size:26px;line-height:1.15;font-weight:700}
.cost{display:flex;flex-wrap:wrap;gap:10px 28px}.cost div{min-width:0}.cost b{font:700 26px/1.1 var(--display);display:block;font-variant-numeric:tabular-nums}.cost span{font-size:15px}
.chips{display:flex;flex-wrap:wrap;gap:8px;list-style:none;margin:0;padding:0}.chips li{border:1.5px solid currentColor;border-radius:99px;padding:5px 12px;font-size:15px}
.four{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));list-style:none;padding:0;margin:0}.four li,.src{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;display:grid;gap:6px;align-content:start}.four b{font-family:var(--display);font-size:19px}.four span,.src span{color:var(--mut);font-size:15px}
.wins{grid-template-columns:repeat(auto-fit,minmax(min(100%,130px),1fr))}.span{height:12px;border-radius:6px;background:var(--soft);overflow:hidden}.span i{display:block;height:100%;background:var(--acc)}.pane{display:grid;gap:40px;grid-template-columns:minmax(0,1fr)}
.two{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr))}.src b{font-family:var(--display);font-size:21px}
.bars{display:flex;align-items:flex-end;gap:5px;height:56px}.bars i{flex:1;background:var(--acc);border-radius:3px 3px 0 0}.bars i.q{background:var(--soft)}
.rows{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(min(100%,210px),1fr))}
.p{background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden;display:grid;align-content:start;min-width:0}.p img,.p .no{width:100%;aspect-ratio:1;object-fit:cover;background:var(--soft);display:block}.p .t{padding:12px;display:grid;gap:5px;min-width:0}.p a{color:inherit;font-weight:600;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.p small{color:var(--mut);font-size:14px}.p .n{display:flex;justify-content:space-between;gap:8px;font-variant-numeric:tabular-nums}.p .n b{font-family:var(--display);font-size:20px}
.up{color:var(--up);font-weight:700}.down{color:var(--down);font-weight:700}
.win{display:flex;flex-wrap:wrap;gap:8px}.win button{font:600 17px/1 var(--display);padding:13px 18px;border-radius:99px;border:1.5px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}.win button[aria-pressed="true"]{background:var(--acc);border-color:var(--acc);color:var(--bg)}.win button:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
.dots{display:flex;gap:4px;font-size:13px;color:var(--mut);font-variant-numeric:tabular-nums}.dots i{font-style:normal;border-radius:5px;padding:1px 6px;background:var(--soft)}.dots i.on{background:var(--acc);color:var(--bg)}
.p .tall{aspect-ratio:9/16}.five{grid-template-columns:repeat(auto-fill,minmax(min(46%,165px),1fr))}.key{display:flex;gap:18px;list-style:none;padding:0;margin:0 0 12px;font-size:15px}.key i{display:inline-block;width:14px;height:14px;border-radius:3px;margin-right:6px;vertical-align:-2px}.key .a,.bar.a i{background:var(--acc)}.key .b,.bar.b i{background:var(--two)}
.kinds{display:grid;gap:14px}.kind{display:grid;gap:4px 16px;grid-template-columns:minmax(0,220px) minmax(0,1fr);align-items:center}.kind .k{font-weight:600}.bar{display:flex;align-items:center;gap:8px;height:22px}.bar i{height:16px;border-radius:0 4px 4px 0}.bar b{font-size:15px;font-variant-numeric:tabular-nums}@media(max-width:600px){.kind{grid-template-columns:minmax(0,1fr)}}
.pics{display:grid;grid-template-columns:repeat(3,1fr);gap:3px}.pics img:first-child{grid-column:1/-1}.pics img{aspect-ratio:1}.spark{width:100%;height:40px;display:block}.spark polyline{fill:none;stroke:var(--acc);stroke-width:2.5;vector-effect:non-scaling-stroke}
details summary{cursor:pointer;color:var(--mut)}details ul{padding-left:20px}a:focus-visible,summary:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
"""
ICON = {"cup": '<path d="M8 4h16v8a8 8 0 0 1-16 0zM8 6H3c0 5 2 7 5 7M24 6h5c0 5-2 7-5 7M16 20v5M10 28h12"/>', "up": '<path d="M3 25l8-9 6 5 11-13M20 8h8v8"/>',
        "cart": '<path d="M3 5h4l4 15h13l4-11H9"/><circle cx="13" cy="26" r="2"/><circle cx="23" cy="26" r="2"/>', "ad": '<path d="M4 13v6l5 1 12 6V6L9 12z"/><path d="M25 12c2 2 2 6 0 8M10 20l2 8"/>',
        "tap": '<path d="M13 17V6a2.5 2.5 0 0 1 5 0v8l6 2c2 1 2 2 2 4l-2 8H13l-6-8c-1-2 2-4 4-2z"/>', "video": '<rect x="4" y="6" width="24" height="20" rx="3"/><path d="M13 11l8 5-8 5z"/>', "cut": '<circle cx="8" cy="9" r="4"/><circle cx="8" cy="23" r="4"/><path d="M11 12l16 13M11 20L27 7"/>', "pen": '<path d="M5 27l2-7L22 5l5 5-15 15z"/>'}
ico = lambda n: '<svg class="i" viewBox="0 0 32 32" aria-hidden="true">%s</svg>' % ICON[n]
NAMES = {"kalodata": ("TikTok Shop", "from Kalodata"), "trendtrack": ("Brand stores and Meta ads", "from TrendTrack")}


def money(n):
    if n is None: return "?"
    n = float(n)
    return "$%.1fM" % (n / 1e6) if n >= 1e6 else "$%dK" % round(n / 1e3) if n >= 1e3 else "$%d" % round(n)


def price(r):
    return "$%.0f" % float(r["price"]) if r.get("price") else ""


def pushers(r):
    p = r.get("pushers") or {}
    return " · ".join("%s %s" % ("{:,}".format(int(p[k])), k) for k in ("videos", "creators", "ads", "new ads", "pages") if p.get(k))


https = tracker.https


def safe(u):
    return u if isinstance(u, str) and u.startswith("https://") else "#"


def get_picture(url, dest):
    """One product picture into the run folder, or nothing. Pictures only, 3 MB at most."""
    if dest.exists(): return True
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "prizm-client"})
        with urllib.request.urlopen(req, timeout=20) as r:
            if not (r.headers.get("Content-Type") or "").startswith("image/"): return False
            data = r.read(3000001)
        if len(data) > 3000000: return False
        dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data)
        return True
    except Exception:
        return False


def on_windows(s):
    """{product key: [the windows whose lists it is on]}"""
    out = {}
    for w, x in s["windows"].items():
        for l in tracker.LISTS:
            for r in x[l]: out.setdefault(r["key"], set()).add(w)
    return out


def tiktok_cover(link):
    """The cover picture's address, read from the public video page by yt-dlp. Free; nothing when the reader is not there."""
    import shutil, subprocess
    exe = shutil.which("yt-dlp") or ("/opt/homebrew/bin/yt-dlp" if pathlib.Path("/opt/homebrew/bin/yt-dlp").exists() else None)
    if not exe or not link.startswith("https://www.tiktok.com/"): return None
    try:
        r = subprocess.run([exe, "--no-update", "--skip-download", "--no-warnings", "--print", "%(thumbnail)s", "--", link], capture_output=True, text=True, timeout=60)
        return next((x for x in r.stdout.split() if x.startswith("https://")), None)
    except Exception:
        return None


def video_card(v, n, pic):
    paid = "ad, pays back ×%.1f" % v["ads_roas"] if v.get("ad") and v.get("ads_roas") else "ad" if v.get("ad") else "organic"
    return '<article class="p">%s<div class="t"><a href="%s">%d. @%s</a><div class="n"><b>%s</b><span class="m">%s views</span></div>%s<small>%s</small><small>Posted %s</small></div></article>' % (
        '<a href="%s"><img class="tall" alt="" loading="lazy" src="%s"></a>' % (E(safe(v.get("link"))), E(pic)) if pic else '<div class="no tall"></div>', E(safe(v.get("link"))), n, E(v.get("belonged_creator_handle")),
        money(v.get("revenue")), money(v.get("views")).replace("$", ""), "".join("<small>%s</small>" % E(x) for x in ("\u201c%s\u201d" % v["says"] if v.get("says") else None, v.get("of")) if x), E(paid), E((v.get("publish_date") or "")[:10].replace("/", "-")))


def kind_bars(d, label):
    m = sorted(tracker.market(d, label).items(), key=lambda z: -(z[1]["shop"] + z[1]["store"]))
    top = max([x[k] for _, x in m for k in ("shop", "store")] or [1]) or 1
    row = lambda v, cls: '<div class="bar %s"><i style="width:%.1f%%"></i><b>%s</b></div>' % (cls, max(0.6, 74.0 * v / top), money(v)) if v else ""
    return "".join('<div class="kind"><div class="k">%s%s</div><div>%s%s</div></div>' % (E(n), ' <span class="%s">%s</span>' % ("up" if x["growth"] >= 1.2 else "down" if x["growth"] < 0.9 else "m", "×%.1f" % x["growth"]) if x["growth"] else "", row(x["shop"], "a"), row(x["store"], "b")) for n, x in m if x["shop"] + x["store"] > 0)


def spark(v):
    v = [float(x or 0) for x in v]
    if len(v) < 3 or not max(v): return ""
    pts = " ".join("%.1f,%.1f" % (i * 200.0 / (len(v) - 1), 38 - 34 * x / max(v)) for i, x in enumerate(v))
    return '<svg class="spark" viewBox="0 0 200 40" preserveAspectRatio="none" role="img" aria-label="Live ads by week"><polyline points="%s"/></svg>' % pts


def small(f):
    """Down to card size where the Mac's own picture tool is there; left alone anywhere else."""
    import shutil, subprocess
    if shutil.which("sips") and f.exists(): subprocess.run(["sips", "-Z", "360", "-s", "format", "jpeg", str(f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def card(r, s, others, pics, w, seen, all_w):
    p, pic, mv = s["products"][r["key"]], pics.get(r["key"]), r.get("move") or ""
    cls = "up" if mv in ("new", "climbing") or mv.startswith("moved") else "down" if mv == "falling" else "m"
    grow = '<span class="up">took off</span>' if r.get("new") else '<span class="up">×%.1f%s</span>' % (r["growth"], " ads" if "ads" in r else "") if r.get("growth") and r["growth"] >= 1 else ""
    b = others.get(p.get("also"))
    both = "<small>Also on its own store: %s</small>" % E(pushers(b)) if b else ""
    where = p["money_is"] if "ads" in r else "%s, %s days" % (p["money_is"], w)
    dots = '<div class="dots" title="Windows it is on">%s</div>' % "".join('<i%s>%s</i>' % (' class="on"' if x in seen.get(r["key"], ()) else "", x) for x in all_w)
    return '<article class="p">%s<div class="t"><a href="%s">%s</a><small>%s</small><div class="n"><b>%s</b>%s</div><small>%s</small>%s%s<small>%s</small>%s</div></article>' % (
        '<img alt="" loading="lazy" src="%s">' % E(pic) if pic else '<div class="no"></div>', E(safe(p.get("link"))), E(p["name"]), E(" · ".join(x for x in (p.get("shop"), price(p)) if x)),
        money(r.get("money")), grow, E(where), dots, '<span class="%s">%s</span>' % (cls, E(mv)) if mv and mv != "first run" else "", E(pushers(p)), both)


def dials(d):
    k, t = d["kalodata"], d["trendtrack"]
    pr = "Any price" if not (k.get("price") or t.get("min_price") or t.get("max_price")) else "Price band set"
    look = ["Searches: " + ", ".join(x["word"] for x in k["searches"])] if k.get("searches") else ["All of " + ", ".join(k["categories"])]
    fit = sorted({x["for"] for x in k.get("searches") or []})
    return fit + look + ["%s days" % " · ".join(str(w) for w in d["windows"]), ", ".join(t["countries"]), pr, "%s+ a week on TikTok Shop" % money(k["money_floor"]), "%s+ a month on its own store" % money(t["money_floor"]), "%d+ live ads" % t["min_ads"], "Sold by video", "One per shop", "%d a list at most" % k["keep"]]


def build(d, runs, plan):
    new = tracker.newest(runs)
    kc, tc = [round(sum(c for s, _, c in plan if s == x), 1) for x in ("kalodata", "trendtrack")]
    usd = kc * tracker.KAL["usd"] + tc * tracker.TT["usd"]
    out = tracker.home(d) / (new["label"] if new else "design"); out.mkdir(parents=True, exist_ok=True)
    pics, files = {}, []
    if new:
        shown = {r["key"] for s in new["sources"].values() for x in s["windows"].values() for l in tracker.LISTS for r in x[l]}
        for r in tracker.all_products(new):
            if r["key"] not in shown: continue
            name = "pictures/%s.jpg" % re.sub(r"[^A-Za-z0-9]+", "-", r["key"])
            if r.get("picture") and get_picture(r["picture"], out / name): pics[r["key"]] = name; files.append(name)
    h = ['<title>Winning Products</title><meta name="claude:viewport-fit-sides" content="cover">', '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=Space+Grotesk:wght@600;700&display=swap">', "<style>%s</style><main>" % CSS]
    h.append('<section><h1>What sells, what\'s rising</h1><p class="m" style="margin-top:8px">%s</p></section>' % ("Read %s. Figures are the tools' estimates." % E(max(new["read"].values())) if new else "Nothing pulled yet."))
    ask = d.get("state") != "approved" and (not new or not all(tracker.same_scope(d, r["dials"]) for r in runs[-1:]))
    if ask:
        h.append('<section class="ask"><p class="big">' + E(d.get("ask") or "Run the first list?") + '</p><div class="cost"><div><b>$%.2f</b><span>at most, all of it</span></div><div><b>$%.2f</b><span>Kalodata, %.1f credits</span></div><div><b>$%.2f</b><span>TrendTrack, already in the plan</span></div></div><ul class="chips">%s</ul></section>' % (
            usd, kc * tracker.KAL["usd"], kc, tc * tracker.TT["usd"], "".join("<li>%s</li>" % E(x) for x in dials(d))))
    if new:
        if d.get("types"):
            h.append('<section><h2>What men buy</h2><p class="m" style="margin:-8px 0 14px">Money in 30 days, from what our searches found. ×: TikTok Shop against the 30 days before.</p><ul class="key"><li><i class="a"></i>TikTok Shop</li><li><i class="b"></i>Own stores</li></ul><div class="kinds">%s</div></section>' % kind_bars(d, new["label"]))
        uq = tracker.home(d) / "unique.json"
        if uq.exists():
            got, cards = tracker.pulled(d, new["label"]), []
            rows = dict(got["kalodata"]); rows.update(got["trendtrack"])
            for u in json.loads(uq.read_text())["products"]:
                r = rows.get(u["key"])
                if not r: continue
                names = []
                for n, url in enumerate([r.get("picture")] + (r.get("ad_pictures") or [])[:3]):
                    name = "pictures/u-%s-%d.jpg" % (re.sub(r"[^A-Za-z0-9]+", "-", r["key"]), n)
                    if url and get_picture(url, out / name): names.append(name); files.append(name)
                tt = r["source"] == "trendtrack"
                now, was = (r["month"], None) if tt else (r["seen"].get("30-0"), r["seen"].get("60-30"))
                wk = [a for _, _, a in sorted(r.get("weeks") or [], key=lambda z: z[0] or "")] if tt else []
                cards.append('<article class="p u">%s<div class="t"><span class="up">%s</span><a href="%s">%s</a><small>%s</small><div class="n"><b>%s</b>%s</div><small>%s</small>%s</div></article>' % (
                    '<div class="pics">%s</div>' % "".join('<img alt="" loading="lazy" src="%s">' % n for n in names) if names else '<div class="no"></div>', E(u["what"]), E(safe(r.get("link"))), E(r["name"]), E(" · ".join(x for x in (r["shop"], price(r)) if x)),
                    money(now), '<span class="%s">×%.1f</span>' % ("up" if now >= was else "down", now / was) if was and now else "", "own store, 30 days" if tt else "TikTok Shop, 30 days", '<small>%s live ads</small>%s' % ("{:,}".format(r["pushers"]["ads"] or 0), spark(wk)) if tt else ""))
            h.append('<section><h2>Not another razor</h2><p class="m" style="margin:-8px 0 14px">Small pictures are their real ads. The line is live ads by week.</p><div class="rows">%s</div></section>' % "".join(cards))
        for pf in sorted((tracker.home(d) / "picks").glob("*.json")):
            pk, cards = json.loads(pf.read_text()), []
            if pk.get("state") == "test": continue
            for n, v in enumerate(pk["videos"], 1):
                name = "pictures/v-%s.jpg" % re.sub(r"[^0-9]+", "", str(v["video_id"]))
                got = (out / name).exists()
                if not got:
                    u = tiktok_cover(v.get("link") or "")
                    got = bool(u and u != "#" and get_picture(u, out / name))
                if got and name not in files: files.append(name)
                cards.append(video_card(v, n, name if got else None))
            h.append('<section><h2>%s</h2><p class="m" style="margin:-8px 0 14px">Money made in %s, one per creator.</p><div class="rows five">%s</div></section>' % (E(pk.get("title") or pk["product"]["name"]), E(pk["window"]), "".join(cards)))
        all_w = [str(w) for w in d["windows"]]
        h.append('<section><div class="win" role="group" aria-label="Days">%s</div></section>' % "".join('<button type="button" id="w%s" data-w="%s" aria-pressed="%s">%s days</button>' % (w, w, "true" if i == 0 else "false", w) for i, w in enumerate(all_w)))
        seen = {}
        for s in new["sources"].values(): seen.update(on_windows(s))
        others = (new["sources"].get("trendtrack") or {}).get("products", {})
        for i, w in enumerate(all_w):
            h.append('<div class="pane" data-pane="%s"%s>' % (w, "" if i == 0 else " hidden"))
            for l, title in (("growing", "Growing fast"), ("winning", "Winning now")):
                h.append("<section><h2>%s</h2>" % title)
                for name in ("kalodata", "trendtrack"):
                    s = new["sources"].get(name)
                    h.append("<h3>%s <span class=\"m\">%s</span></h3>" % NAMES[name])
                    if s is None: h.append('<p class="m">Not read yet.</p>'); continue
                    x = s["windows"][w]; rows = [r for r in x[l] if not r.get("folded")]
                    if not rows: h.append('<p class="m">None passed.</p>')
                    else: h.append('<div class="rows">%s</div>' % "".join(card(r, s, others, pics, w, seen, all_w) for r in rows))
                h.append("</section>")
            h.append("</div>")
        if new.get("gone"):
            h.append("<section><details><summary>Off the list since last time: %d</summary><ul>%s</ul></details></section>" % (len(new["gone"]), "".join("<li>%s</li>" % E(g["name"]) for g in new["gone"])))
    flat, rise = [90, 94, 88, 92, 95, 91, 93, 92, 95, 90, 96, 92, 94, 97], [18, 20, 19, 24, 22, 26, 25, 40, 46, 52, 63, 74, 86, 98]
    bars = lambda v: '<div class="bars" aria-hidden="true">%s</div>' % "".join('<i%s style="height:%d%%"></i>' % (' class="q"' if i < 7 else "", x) for i, x in enumerate(v))
    if not new:
        h.append('<section><h2>Five windows</h2><ul class="four wins">%s</ul></section>' % "".join('<li><b>%d days</b><div class="span"><i style="width:%d%%"></i></div></li>' % (w, max(6, round(100.0 * w / max(d["windows"])))) for w in d["windows"]))
        h.append('<section><h2>Two lists in each</h2><div class="two"><div class="src">%s<b>Winning now</b>%s<span>Most money in those days</span></div><div class="src">%s<b>Growing fast</b>%s<span>Up on the same days before, and still climbing now</span></div></div></section>' % (ico("cup"), bars(flat), ico("up"), bars(rise)))
        h.append('<section><h2>Two places we look</h2><div class="two"><div class="src">%s<b>TikTok Shop</b><span>Kalodata. Money, videos, creators pushing it</span></div><div class="src">%s<b>Brand stores and Meta ads</b><span>TrendTrack. Store sales, live ads pushing it</span></div></div></section>' % (ico("cart"), ico("ad")))
    h.append('<section><h2>From a product to our video</h2><ol class="four"><li>%s<b>You pick</b><span>From the pictures</span></li><li>%s<b>Its top videos</b><span>1 to 4 cents a product</span></li><li>%s<b>Teardown</b><span>Format and script, stripped</span></li><li>%s<b>Our writing</b><span>Our product, our customer</span></li></ol></section>' % tuple(ico(x) for x in ("tap", "video", "cut", "pen")))
    h.append('<section><details><summary>What each run marks</summary><ul><li>New, climbing, falling or gone since the last run</li><li>A product found in both places is one card, only when the shop and the product clearly match</li><li>Followers, and AI or human, are never filters</li></ul></details></section></main>')
    if new:
        h.append('<script>document.querySelectorAll(".win button").forEach(function(b){b.onclick=function(){document.querySelectorAll(".win button").forEach(function(x){x.setAttribute("aria-pressed",x===b)});document.querySelectorAll(".pane").forEach(function(p){p.hidden=p.dataset.pane!==b.dataset.w})}});</script>')
    f = out / "winning-products.html"
    f.write_text("\n".join(h) + "\n")
    if files:                                                          # one file to publish, pictures inside; never in git
        import base64
        t, data = f.read_text(), {}
        for n in files:
            small(out / n); data[n] = "data:image/jpeg;base64," + base64.b64encode((out / n).read_bytes()).decode()
        t = t.replace('src="pictures/', 'data-p="pictures/')           # each picture once, however many windows it is on
        t += '<script>(function(d){document.querySelectorAll("[data-p]").forEach(function(i){i.src=d[i.dataset.p]})})(%s);</script>' % json.dumps(data)
        (out / "pictures" / "publish-this.html").write_text(t)
    return json.dumps({"page": str(f.relative_to(tracker.paths.repo())), "pictures": files}, indent=1)
