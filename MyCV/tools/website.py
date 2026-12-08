#!/usr/bin/env python3
"""Build the personal website (GitHub Pages) from the same files as the CV.

    ./cv website                 write the site into ../docs (repository root)
    python3 tools/website.py     same thing

Everything comes from content/: section YAMLs, profile.yaml, short-cv.yaml, citations.yaml
and publications.bib. The PDFs in output/ are copied for download. The site is plain HTML/CSS
with a little JavaScript (no Jekyll, no build step on GitHub): GitHub Pages serves docs/ as is.
Which CV section goes on which page is set in PAGES below; any section not listed there
appears automatically on the "CV" page.
"""
import datetime
import html
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv  # noqa: E402
from bibtex import split_authors  # noqa: E402

ROOT = cv.ROOT
SITE = ROOT.parent / "docs"
LANG = "en"

# page file, menu label, page title, section keys (file name without number) shown on it
PAGES = [
    ("index.html", "Home", None, []),
    ("research.html", "Research", "Research", ["research-map", "funding-pi", "funding-co-pi"]),
    ("publications.html", "Publications", "Publications", ["publication-stats", "publications"]),
    ("group.html", "Group", "Group &amp; mentoring", ["postdocs", "phd-students", "research-assistants", "theses"]),
    ("teaching.html", "Teaching", "Teaching", ["teaching"]),
    ("media.html", "Media", "In the media", ["media"]),
    ("cv.html", "CV", "Curriculum vitae", None),  # None = every section not used elsewhere
]
HIDDEN = {"profile", "outreach"}  # profile: shown on the home page in its own way; outreach: not on the site

PUB_LABEL = {"journal": "Journal article", "other": "Peer-reviewed article", "book": "Book / chapter",
             "proceedings": "Proceedings", "dataset": "Dataset", "presentation": "Presentation"}

HERE = Path(__file__).resolve().parent / "website"
ICON_DATA = json.loads((HERE / "icons.json").read_text())  # Font Awesome Free 6 (CC BY 4.0), inlined
ICON_ALIAS = {"twitter-square": "x-twitter", "twitter": "x-twitter", "facebook-square": "facebook", "facebook-official": "facebook",
              "youtube-play": "youtube", "linkedin-square": "linkedin", "instagram-square": "instagram", "github-square": "github"}


def icon(name, cls=""):
    """Inline SVG icon (no external icon font needed). Names as in Font Awesome (4 or 6)."""
    name = ICON_ALIAS.get(name, name)
    if name == "doi":
        return ('<svg class="ic %s" viewBox="0 0 512 512" aria-hidden="true"><circle cx="256" cy="256" r="240" fill="currentColor"/>'
                '<text x="256" y="318" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" font-size="170" fill="#fff">doi</text></svg>' % cls)
    if name == "scopus":
        return ('<svg class="ic %s" viewBox="0 0 512 512" aria-hidden="true"><rect x="16" y="16" width="480" height="480" rx="96" fill="currentColor"/>'
                '<text x="256" y="350" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" font-size="260" fill="var(--icon-bg,#fff)">Sc</text></svg>' % cls)
    vb, d = ICON_DATA.get(name) or ICON_DATA["link"]
    return '<svg class="ic %s" viewBox="%s" aria-hidden="true"><path fill="currentColor" d="%s"/></svg>' % (cls, vb, d)


# --------------------------------------------------------------------------- text

def md(text):
    """CV light markup -> HTML: **bold**, *italic*, __underline__, [text](url), newline = <br>."""
    text = str(text or "").strip()
    links = []

    def keep(m):
        links.append((m[1], m[2]))
        return "\x00%d\x00" % (len(links) - 1)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", keep, text)
    text = text.replace("\\*", "\x01")
    out = html.escape(text, quote=False)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out, flags=re.S)
    out = re.sub(r"__(.+?)__", r"<u>\1</u>", out, flags=re.S)
    out = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*", r"<em>\1</em>", out, flags=re.S)
    out = out.replace("\x01", "*")
    out = re.sub(r"\x00(\d+)\x00", lambda m: '<a href="%s">%s</a>' % (html.escape(links[int(m[1])][1]), md(links[int(m[1])][0])), out)
    return re.sub(r"\s*\n\s*", "<br>", out)


def T(value, state, sec=None):
    return md(cv.fill(cv.pick(value, LANG), state, sec))


def plain(value, state, sec=None):
    return re.sub(r"<[^>]+>", "", T(value, state, sec))


ACCENT = {"'": "\u0301", "`": "\u0300", '"': "\u0308", "^": "\u0302", "~": "\u0303", "c": "\u0327", "v": "\u030c", "=": "\u0304"}


def delatex(s):
    s = str(s or "")
    s = re.sub(r"\\([`'\"^~=])\s*\{?\s*\\?([A-Za-z])\s*\}?", lambda m: unicodedata.normalize("NFC", m[2] + ACCENT[m[1]]), s)
    s = re.sub(r"\\([cv])\{([A-Za-z])\}", lambda m: unicodedata.normalize("NFC", m[2] + ACCENT[m[1]]), s)
    s = s.replace("\\&", "&").replace("--", "–").replace("\\%", "%").replace("\\_", "_")
    s = re.sub(r"\$_?\{?([^$}]*)\}?\$", r"\1", s)
    s = re.sub(r"\\[a-zA-Z]+\s*", "", s)
    return re.sub(r"\s+", " ", s.replace("{", "").replace("}", "")).strip()


def initials(given):
    parts = re.split(r"[\s.]+", given.strip())
    out = []
    for p in parts:
        if not p:
            continue
        out.append("-".join(x[:1] + "." for x in p.split("-") if x))
    return " ".join(out)


def author_html(author, bold, under):
    a = delatex(cv.clean_author(author) if hasattr(cv, "clean_author") else author)
    if "," in a:
        fam, given = [x.strip() for x in a.split(",", 1)]
    else:
        w = a.rsplit(None, 1)
        given, fam = (w if len(w) == 2 else ("", a))
    name = html.escape(fam + (" " + initials(given) if given else ""))
    if bold and cv.matches(author, bold):
        name = "<strong>%s</strong>" % name
    if any(cv.matches(author, s) for s in under):
        name = '<u title="Supervised by me at the time">%s</u>' % name
    return name


# --------------------------------------------------------------------------- page frame

CSS_VERSION = "5"


def frame(state, filename, title, body, description=""):
    p = state["profile"]
    name = "%s %s" % (p["first_name"], p["last_name"])
    nav = []
    for f, label, _, _ in PAGES:
        cur = ' aria-current="page"' if f == filename else ""
        nav.append('<a href="%s"%s>%s</a>' % (f, cur, label))
    full_title = name if not title else "%s – %s" % (re.sub(r"<[^>]+>", "", html.unescape(title)), name)
    desc = description or plain(state["short"].get("about", ""), state)[:300]
    today = datetime.date.today()
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{full_title}</title>
<meta name="description" content="{desc}">
<meta property="og:title" content="{full_title}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="assets/portrait.jpg">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/style.css?v={v}">
</head>
<body>
<header class="top">
  <div class="wrap top-in">
    <a class="brand" href="index.html"><span class="brand-mark" aria-hidden="true"></span>{name}</a>
    <button class="menu-btn" aria-label="Menu" aria-expanded="false" onclick="this.setAttribute('aria-expanded', document.body.classList.toggle('nav-open'))">{bars}</button>
    <nav class="nav">{nav}</nav>
  </div>
</header>
<main>
{body}
</main>
<footer class="foot">
  <div class="wrap foot-in">
    <div>
      <div class="foot-name">{name}</div>
      <div>{affil}</div>
      <div><a href="mailto:{email}">{email}</a></div>
    </div>
    <div class="foot-links">{links}</div>
  </div>
  <div class="wrap foot-note">Generated from my CV on {date}. <a href="cv.html#downloads">Download the CV (PDF)</a>.</div>
</footer>
</body>
</html>
""".format(full_title=html.escape(full_title), desc=html.escape(desc), v=CSS_VERSION, name=html.escape(name),
           nav="".join(nav), body=body, email=html.escape(p["email"]), affil=html.escape(p.get("address", "")),
           links=profile_links(p), bars=icon("bars"), date=today.strftime("%-d %B %Y"))


def profile_links(p, labels=False):
    items = []
    if p.get("orcid"):
        items.append(("orcid", "ORCID", "https://orcid.org/" + p["orcid"]))
    if p.get("scholar_id"):
        items.append(("google-scholar", "Google Scholar", "https://scholar.google.com/citations?user=" + p["scholar_id"]))
    if p.get("scopus_id"):
        items.append(("scopus", "Scopus", "https://www.scopus.com/authid/detail.uri?authorId=" + p["scopus_id"]))
    if p.get("github"):
        items.append(("github", "GitHub", "https://github.com/" + p["github"]))
    for s in p.get("social") or []:
        items.append((s.get("icon", "link"), s.get("text", ""), s["url"]))
    out = []
    for ic, label, url in items:
        if labels:
            out.append('<a class="chip" href="%s">%s %s</a>' % (html.escape(url), icon(ic), html.escape(label)))
        else:
            out.append('<a href="%s" title="%s" aria-label="%s">%s</a>' % (html.escape(url), html.escape(label), html.escape(label), icon(ic)))
    return "".join(out)


# --------------------------------------------------------------------------- generic sections

# Funded projects get a link to their public page: CORDIS for EU projects, GEPRIS for DFG projects.
# The number is read from the entry text ("grant 101334860", "DFG project 313882311");
# projects whose text has no number are listed here by their subtitle.
PROJECT_IDS = {
    "WARMCOASTS": ("cordis", "802414"),
    "Frozen in time": ("gepris", "468589501"),
    "Holocene Sea-Level Changes in SE Asia": ("gepris", "313882311"),
    "Holocene and Anthropocene Sea-Level Records from Indonesia": ("gepris", "423705513"),
}
PROJECT_SITES = {"cordis": ("CORDIS", "https://cordis.europa.eu/project/id/%s"),
                 "gepris": ("GEPRIS", "https://gepris.dfg.de/gepris/projekt/%s")}
EU_WORDS = re.compile(r"\b(ERC|European Research Council|Horizon|H2020|Marie|MSCA|European Commission)\b")


def project_link(e):
    text = cv.pick(e.get("text"), "en") + " " + cv.pick(e.get("title"), "en")
    found = PROJECT_IDS.get(cv.pick(e.get("subtitle"), "en").strip())
    m = re.search(r"\bgrant (?:n(?:o|r)?\.? ?)?(\d{6,9})\b", text)
    if m and EU_WORDS.search(text):
        found = ("cordis", m[1])
    m = re.search(r"\bDFG (?:project|projekt)(?: number| no\.?)? (\d{6,9})\b", text, re.I)
    if m:
        found = ("gepris", m[1])
    if not found:
        return ""
    name, url = PROJECT_SITES[found[0]]
    return '<a class="ext" href="%s">Project page on %s %s</a>' % (url % found[1], name, icon("link"))


def slug(sec):
    return sec["_key"]


def render_entries(sec, state):
    out = []
    for e in sec.get("entries") or []:
        sub = cv.pick(e.get("subtitle"), LANG)
        when = cv.date_label(e.get("when"), LANG)
        out.append('<article class="entry">')
        out.append('<div class="entry-when">%s</div>' % html.escape(when) if when else '<div class="entry-when"></div>')
        out.append('<div class="entry-body"><h3>%s%s</h3>' % (T(e["title"], state), ' <span class="sub">%s</span>' % md(sub) if sub else ""))
        if e.get("text"):
            out.append("<p>%s</p>" % T(e["text"], state))
        link = project_link(e)
        if link:
            out.append('<p class="links">%s</p>' % link)
        for d in e.get("details") or []:
            label = cv.pick(d.get("label"), LANG)
            out.append('<p class="detail">%s%s</p>' % ("<span>%s</span> " % md(label) if label else "", T(d.get("text"), state)))
        out.append("</div></article>")
    return "\n".join(out)


def render_lists(sec, state):
    out = []
    for lst in sec.get("lists") or []:
        if lst.get("title"):
            out.append("<h3 class='list-title'>%s</h3>" % T(lst["title"], state))
        out.append('<ul class="dated">')
        for it in lst.get("items") or []:
            label = cv.pick(it.get("label"), LANG)
            out.append('<li><span class="d">%s</span><span>%s</span></li>' % (md(label), T(it.get("text"), state)))
        out.append("</ul>")
    return "\n".join(out)


def render_section(sec, state, heading=True):
    if sec.get("show") == "publication-stats":
        return publication_stats(state)
    if sec.get("show") == "publication-list":
        return publication_list(sec, state)
    if sec.get("map"):
        return research_map(sec, state)
    if sec["_key"] == "media":
        return render_media(sec, state)
    out = ['<section class="block" id="%s">' % slug(sec)]
    if heading:
        out.append("<h2>%s</h2>" % T(sec.get("title"), state))
    if sec.get("intro"):
        out.append('<p class="intro">%s</p>' % T(sec["intro"], state, sec))
    out.append(render_lists(sec, state))
    if sec.get("entries"):
        out.append('<div class="entries%s">%s</div>' % (" compact" if sec.get("compact") else "", render_entries(sec, state)))
    out.append("</section>")
    return "\n".join(out)


# --------------------------------------------------------------------------- media coverage

# Media items are written as  "Headline" (Outlet, Type, National|International).
# Type -> (label, icon, css class). Unknown types fall back to "Press".
MEDIA_TYPES = {
    "press": ("Press", "newspaper", "m-press"),
    "web press": ("Web", "globe", "m-web"),
    "press agency": ("Press agency", "tower-broadcast", "m-agency"),
    "television": ("TV", "tv", "m-tv"),
    "tv": ("TV", "tv", "m-tv"),
    "radio": ("Radio", "radio", "m-radio"),
    "podcast": ("Podcast", "podcast", "m-radio"),
}


def media_item(item, state):
    raw = cv.pick(item.get("text"), LANG).strip()
    m = re.match(r'^(.*?)\s*\(([^()]*)\)\s*$', raw)
    headline, meta = (m[1], m[2]) if m else (raw, "")
    parts = [x.strip() for x in meta.split(",")] if meta else []
    scope = parts.pop() if parts and parts[-1].lower() in ("national", "international", "local", "regional") else ""
    kind = parts.pop() if len(parts) > 1 and parts[-1].lower() in MEDIA_TYPES else (parts.pop() if len(parts) > 1 else "press")
    outlet = ", ".join(parts)
    label, ic, cls = MEDIA_TYPES.get(kind.lower(), MEDIA_TYPES["press"])
    headline = headline.strip().strip('"“”')
    return {"year": cv.pick(item.get("label"), LANG), "headline": headline, "outlet": outlet, "label": label,
            "icon": ic, "cls": cls, "scope": scope}


def render_media(sec, state):
    items = [media_item(it, state) for lst in sec.get("lists") or [] for it in lst.get("items") or []]
    order = [v[0] for v in MEDIA_TYPES.values()]
    kinds = sorted({(it["label"], it["cls"]) for it in items}, key=lambda k: order.index(k[0]) if k[0] in order else 99)
    buttons = ['<button class="on" data-kind="all">All <span>%d</span></button>' % len(items)]
    buttons += ['<button data-kind="%s">%s <span>%d</span></button>' % (html.escape(l), html.escape(l), sum(i["label"] == l for i in items)) for l, _ in kinds]
    cards = []
    for it in items:
        scope = '<span class="scope">%s International</span>' % icon("earth-europe") if it["scope"].lower() == "international" else ""
        cards.append('<article class="media-card %s" data-kind="%s"><div class="m-icon" title="%s">%s</div><div class="m-body">'
                     '<div class="m-meta"><b>%s</b> · %s · %s</div><h3>%s</h3>%s</div></article>'
                     % (it["cls"], html.escape(it["label"]), html.escape(it["label"]), icon(it["icon"]), html.escape(it["outlet"]),
                        html.escape(it["label"]), html.escape(it["year"]), html.escape("“%s”" % it["headline"]), scope))
    intl = sum(i["scope"].lower() == "international" for i in items)
    return """<section class="block" id="{key}">
<p class="intro">{intro}</p>
<p class="pub-count">{n} reports, {intl} in international outlets.</p>
<div class="pub-filter media-filter" role="group" aria-label="Type of media">{buttons}</div>
<div class="media-grid">{cards}</div>
</section>
<script>
(function () {{
  var btns = document.querySelectorAll('.media-filter button'), cards = document.querySelectorAll('.media-card');
  btns.forEach(function (b) {{ b.addEventListener('click', function () {{
    btns.forEach(function (x) {{ x.classList.remove('on'); }}); b.classList.add('on');
    cards.forEach(function (c) {{ c.hidden = b.dataset.kind !== 'all' && c.dataset.kind !== b.dataset.kind; }});
  }}); }});
}})();
</script>""".format(key=slug(sec), intro=T(sec.get("intro"), state, sec), n=len(items), intl=intl, buttons="".join(buttons), cards="".join(cards))


# --------------------------------------------------------------------------- research map (interactive)

def land_dots(step=2.0):
    """Dots on land, from layout/land-110m.geojson (same base as the CV map). Cached in build/."""
    src = cv.LAYOUT / "land-110m.geojson"
    cache = ROOT / "build" / ("land-dots-%s.json" % step)
    if cache.exists() and cache.stat().st_mtime >= src.stat().st_mtime:
        return json.loads(cache.read_text())
    rings = []
    for feat in json.loads(src.read_text())["features"]:
        g = feat["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            ring = poly[0]
            xs, ys = [q[0] for q in ring], [q[1] for q in ring]
            rings.append((min(xs), max(xs), min(ys), max(ys), ring))

    def inside(x, y, ring):
        c, j = False, len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i][:2]
            xj, yj = ring[j][:2]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                c = not c
            j = i
        return c
    dots = []
    y = 84 - step / 2
    while y > -58:
        x = -180 + step / 2
        while x < 180:
            if any(a <= x <= b and c <= y <= d and inside(x, y, r) for a, b, c, d, r in rings):
                dots.append((round(x, 2), round(y, 2)))
            x += step
        y -= step
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(dots))
    return dots


def research_map(sec, state):
    m = sec["map"]
    themes = {k: {"color": v["color"], "label": cv.pick(v, LANG)} for k, v in m["themes"].items()}
    sites = sorted(m["sites"], key=lambda s: s["lon"])
    W, H, top, bottom = 1000, 0, 84, -58
    sx = W / 360.0
    H = (top - bottom) * sx
    X = lambda lon: (lon + 180) * sx  # noqa: E731
    Y = lambda lat: (top - lat) * sx  # noqa: E731
    r = 2.0 * sx * 0.36
    dots = "".join('<circle cx="%.1f" cy="%.1f" r="%.2f"/>' % (X(x), Y(y), r) for x, y in land_dots())
    pins, rows = [], []
    for n, s in enumerate(sites, 1):
        name = cv.pick(s["name"], LANG)
        text = cv.pick(s, LANG)
        cols = [themes[t]["color"] for t in s.get("themes", [])] or ["#888"]
        x, y, R = X(s["lon"]), Y(s["lat"]), 9
        if len(cols) == 1:
            shape = '<circle r="%d" fill="%s"/>' % (R, cols[0])
        else:
            shape = ('<path d="M0,-%d A%d,%d 0 0 0 0,%d Z" fill="%s"/><path d="M0,-%d A%d,%d 0 0 1 0,%d Z" fill="%s"/>'
                     % (R, R, R, R, cols[0], R, R, R, R, cols[1]))
        tags = ", ".join(themes[t]["label"] for t in s.get("themes", []))
        pins.append('<g class="pin" transform="translate(%.1f %.1f)" tabindex="0" data-name="%s" data-text="%s" data-tags="%s">'
                    '<circle class="halo" r="%d"/>%s<text y="3.5">%d</text></g>'
                    % (x, y, html.escape(name), html.escape(text), html.escape(tags), R + 2.5, shape, n))
        rows.append('<li><span class="num">%d</span><b>%s</b> %s</li>' % (n, html.escape(name), html.escape(text)))
    legend = "".join('<li><span class="dot" style="background:%s"></span>%s</li>' % (t["color"], html.escape(t["label"])) for t in themes.values())
    return """<section class="block" id="{key}">
<h2>{title}</h2>
<p class="intro">{intro}</p>
<div class="map-card">
  <div class="map" id="map">
    <svg viewBox="0 0 {W} {H:.0f}" role="img" aria-label="World map of my field regions">
      <g class="land">{dots}</g>
      <g class="pins">{pins}</g>
    </svg>
    <div class="tip map-tip" hidden></div>
  </div>
  <ul class="legend">{legend}</ul>
  <ol class="site-list">{rows}</ol>
</div>
<script>
(function () {{
  var box = document.getElementById('map'), tip = box.querySelector('.map-tip');
  function show(g) {{
    var b = g.getBoundingClientRect(), c = box.getBoundingClientRect();
    tip.innerHTML = '<b>' + g.dataset.name + '</b><br>' + g.dataset.text + '<br><i>' + g.dataset.tags + '</i>';
    tip.hidden = false;
    var x = b.left - c.left + b.width / 2, w = tip.offsetWidth;
    tip.style.left = Math.max(4, Math.min(c.width - w - 4, x - w / 2)) + 'px';
    tip.style.top = (b.top - c.top - tip.offsetHeight - 8) + 'px';
  }}
  box.querySelectorAll('.pin').forEach(function (g) {{
    g.addEventListener('mouseenter', function () {{ show(g); }});
    g.addEventListener('focus', function () {{ show(g); }});
    g.addEventListener('mouseleave', function () {{ tip.hidden = true; }});
    g.addEventListener('blur', function () {{ tip.hidden = true; }});
  }});
}})();
</script>
</section>""".format(key=slug(sec), title=T(sec.get("title"), state), intro=T(state["short"].get("research") or sec.get("intro"), state, sec),
                     W=W, H=H, dots=dots, pins="".join(pins), legend=legend, rows="".join(rows))


# --------------------------------------------------------------------------- publications

def pub_record(e, state):
    f = e.fields
    p = state["profile"]
    kind = cv.cvtype(e)
    under = [s.strip() for s in f.get("mentees", "").split(";") if s.strip()]
    if kind in cv.MANUSCRIPTS:
        under += p.get("always_underline") or []
    authors = split_authors(f.get("author", ""))
    shown = [author_html(a, p.get("bold_author"), under) for a in authors]
    venue = delatex(f.get("journal") or f.get("booktitle") or f.get("publisher") or f.get("howpublished") or "")
    bits = []
    if f.get("volume"):
        bits.append(delatex(f["volume"]) + ("(%s)" % delatex(f["number"]) if f.get("number") else ""))
    if f.get("pages"):
        bits.append(delatex(f["pages"]))
    doi = cv.normalize_doi(f.get("doi", "")) if f.get("doi") else ""
    url = ("https://doi.org/" + doi) if doi else f.get("url", "")
    return {"kind": kind, "year": str(f.get("year", "")).strip()[:4], "title": delatex(f.get("title", "")),
            "authors": shown, "venue": venue, "where": ", ".join(bits), "url": url, "doi": doi,
            "abstract": delatex(f.get("abstract", "")), "key": e.key}


def pub_item(r):
    authors = r["authors"]
    if len(authors) > 12:
        idx = [i for i, a in enumerate(authors) if "<strong>" in a or "<u" in a]
        keep = sorted(set(range(6)) | set(idx) | {len(authors) - 1})
        authors = [authors[i] if i in keep else None for i in range(len(authors))]
        compact, gap = [], False
        for a in authors:
            if a is None:
                if not gap:
                    compact.append("…")
                gap = True
            else:
                compact.append(a)
                gap = False
        authors = compact
    title = html.escape(r["title"])
    if r["url"]:
        title = '<a href="%s">%s</a>' % (html.escape(r["url"]), title)
    venue = "<em>%s</em>" % html.escape(r["venue"]) if r["venue"] else ""
    tail = ", ".join(x for x in [venue, html.escape(r["where"])] if x)
    extra = ""
    if r["abstract"]:
        extra += '<details class="abs"><summary>Abstract</summary><p>%s</p></details>' % html.escape(r["abstract"])
    search = html.escape((r["title"] + " " + r["venue"] + " " + re.sub(r"<[^>]+>", "", " ".join(r["authors"]))).lower())
    return ('<li class="pub" data-kind="%s" data-year="%s" data-search="%s">'
            '<div class="pub-title">%s</div><div class="pub-authors">%s</div>'
            '<div class="pub-venue"><span class="badge b-%s">%s</span> %s%s</div>%s</li>'
            % (r["kind"], r["year"], search, title, ", ".join(authors), r["kind"], PUB_LABEL[r["kind"]], tail,
               ' <a class="doi" href="https://doi.org/%s" title="doi:%s" aria-label="Open via DOI">%s DOI</a>' % (html.escape(r["doi"]), html.escape(r["doi"]), icon("link")) if r["doi"] else "",
               extra))


def all_pubs(state):
    recs = [pub_record(e, state) for e in state["pubs"]]
    recs.sort(key=lambda r: (r["year"], r["title"]), reverse=True)
    return recs


def publication_list(sec, state):
    recs = all_pubs(state)
    groups = [g["type"] for g in sec.get("groups") or []] or cv.CVTYPES
    counts = {k: sum(r["kind"] == k for r in recs) for k in groups}
    buttons = ['<button class="on" data-kind="all">All <span>%d</span></button>' % len(recs)]
    for k in groups:
        if counts[k]:
            buttons.append('<button data-kind="%s">%s <span>%d</span></button>' % (k, PUB_LABEL[k], counts[k]))
    out = ['<section class="block" id="list"><h2>All publications</h2>']
    if sec.get("note"):
        out.append('<p class="note">%s</p>' % T(sec["note"], state))
    out.append('<div class="pub-tools"><input type="search" id="pub-q" placeholder="Search title, author, journal…" aria-label="Search publications">'
               '<div class="pub-filter" role="group" aria-label="Type">%s</div></div>' % "".join(buttons))
    out.append('<p class="pub-count" id="pub-count"></p>')
    year = None
    for r in recs:
        if r["year"] != year:
            if year is not None:
                out.append("</ol>")
            year = r["year"]
            out.append('<h3 class="year" data-year="%s">%s</h3><ol class="pubs">' % (year, year))
        out.append(pub_item(r))
    out.append("</ol></section>")
    out.append("""<script>
(function () {
  var q = document.getElementById('pub-q'), kind = 'all', btns = document.querySelectorAll('.pub-filter button');
  var items = document.querySelectorAll('li.pub'), years = document.querySelectorAll('h3.year'), count = document.getElementById('pub-count');
  function apply() {
    var t = q.value.trim().toLowerCase(), n = 0, seen = {};
    items.forEach(function (li) {
      var ok = (kind === 'all' || li.dataset.kind === kind) && (!t || li.dataset.search.indexOf(t) >= 0);
      li.hidden = !ok; if (ok) { n++; seen[li.dataset.year] = 1; }
    });
    years.forEach(function (h) { h.hidden = !seen[h.dataset.year]; h.nextElementSibling.hidden = !seen[h.dataset.year]; });
    count.textContent = n + (n === 1 ? ' publication' : ' publications');
  }
  btns.forEach(function (b) { b.addEventListener('click', function () {
    btns.forEach(function (x) { x.classList.remove('on'); }); b.classList.add('on'); kind = b.dataset.kind; apply(); }); });
  q.addEventListener('input', apply);
  var h = location.hash.match(/type=(\\w+)/); if (h) { var b = document.querySelector('.pub-filter [data-kind="' + h[1] + '"]'); if (b) b.click(); }
  apply();
})();
</script>""")
    return "\n".join(out)


def citations(state):
    path = cv.CONTENT / "citations.yaml"
    return cv.read_yaml(path) if path.exists() else {}


def fmt(n):
    return "{:,}".format(int(n))


def citation_chart(state):
    data = citations(state)
    names = {"scopus": "Scopus", "scholar": "Google Scholar", "openalex": "OpenAlex"}
    srcs = [k for k in names if (data.get(k) or {}).get("by_year")]
    if not srcs:
        return ""
    first = int(data.get("from_year") or 0)
    this_year = datetime.date.today().year
    series = {}
    for k in srcs:
        by = {int(y): int(n) for y, n in data[k]["by_year"].items() if int(y) >= first}
        series[k] = {"name": names[k], "total": data[k].get("total"), "h": data[k].get("h_index"),
                     "years": sorted(by), "values": [by[y] for y in sorted(by)]}
    tabs = "".join('<button data-src="%s"%s>%s</button>' % (k, ' class="on"' if i == 0 else "", names[k]) for i, k in enumerate(srcs))
    return """<div class="chart-card">
  <div class="chart-head"><h3>Citations per year</h3><div class="tabs" role="group" aria-label="Source">{tabs}</div></div>
  <div class="chart-meta" id="cite-meta"></div>
  <div class="chart" id="cite-chart"></div>
  <p class="chart-note">Updated {upd}. {partial}</p>
</div>
<script>
(function () {{
  var S = {series}, cur = '{first}', thisYear = {ty};
  var box = document.getElementById('cite-chart'), meta = document.getElementById('cite-meta');
  var tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true; box.appendChild(tip);
  function nice(m) {{ var p = Math.pow(10, Math.floor(Math.log10(m))), f = m / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p; }}
  function draw() {{
    var s = S[cur], W = box.clientWidth || 640, H = 260, L = 44, R = 8, T = 12, B = 28;
    var max = nice(Math.max.apply(null, s.values)), n = s.years.length, bw = (W - L - R) / n, gap = Math.max(2, bw * 0.22);
    var svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="' + H + '" role="img" aria-label="Citations per year, ' + s.name + '">';
    for (var i = 0; i <= 4; i++) {{
      var v = max * i / 4, y = T + (H - T - B) * (1 - i / 4);
      svg += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y + '" y2="' + y + '" class="grid"/>';
      svg += '<text x="' + (L - 6) + '" y="' + (y + 4) + '" class="ax" text-anchor="end">' + v.toLocaleString('en') + '</text>';
    }}
    s.years.forEach(function (yr, i) {{
      var v = s.values[i], h = (H - T - B) * v / max, x = L + i * bw + gap / 2, y = H - B - h, w = bw - gap;
      var partial = yr === thisYear;
      svg += '<path class="bar' + (partial ? ' partial' : '') + '" d="M' + x + ',' + (H - B) + 'V' + (y + Math.min(4, h)) + 'q0,-4 4,-4h' + (w - 8) + 'q4,0 4,4V' + (H - B) + 'Z"/>';
      svg += '<rect class="hit" x="' + (L + i * bw) + '" y="' + T + '" width="' + bw + '" height="' + (H - T - B) + '" data-i="' + i + '"/>';
      if (n < 14 || i % 2 === (n - 1) % 2) svg += '<text x="' + (x + w / 2) + '" y="' + (H - 10) + '" class="ax" text-anchor="middle">' + yr + '</text>';
    }});
    svg += '</svg>';
    box.innerHTML = svg; box.appendChild(tip);
    meta.innerHTML = '<span><b>' + Number(s.total).toLocaleString('en') + '</b> citations</span><span>h-index <b>' + s.h + '</b></span>';
    box.querySelectorAll('.hit').forEach(function (r) {{
      r.addEventListener('mouseenter', function () {{
        var i = +r.dataset.i; tip.hidden = false;
        tip.innerHTML = '<b>' + s.years[i] + '</b> ' + s.values[i].toLocaleString('en') + ' citations' + (s.years[i] === thisYear ? ' (so far)' : '');
        var bx = r.getBoundingClientRect(), cb = box.getBoundingClientRect();
        tip.style.left = Math.min(cb.width - 150, Math.max(0, bx.left - cb.left + bx.width / 2 - 70)) + 'px'; tip.style.top = '0px';
        r.classList.add('on');
      }});
      r.addEventListener('mouseleave', function () {{ tip.hidden = true; r.classList.remove('on'); }});
    }});
  }}
  document.querySelectorAll('.chart-card .tabs button').forEach(function (b) {{
    b.addEventListener('click', function () {{
      document.querySelectorAll('.chart-card .tabs button').forEach(function (x) {{ x.classList.remove('on'); }});
      b.classList.add('on'); cur = b.dataset.src; draw(); }}); }});
  window.addEventListener('resize', draw); draw();
}})();
</script>""".format(tabs=tabs, upd=html.escape(str(data.get("updated", ""))), series=json.dumps(series), first=srcs[0], ty=this_year,
                    partial="The last bar (lighter) is the current, incomplete year." if any(this_year in s["years"] for s in series.values()) else "")


def publication_stats(state):
    c, _, a = cv.pub_stats(state)
    tiles = [(c["journal"], "journal articles", "publications.html#type=journal"),
             (c["book"], "books &amp; chapters", "publications.html#type=book"),
             (c["dataset"], "open datasets", "publications.html#type=dataset"),
             (a["first"], "as first author", None),
             (a["with_mentee"], "with a mentee co-author", None)]
    t = "".join('<%s class="tile"%s><b>%s</b><span>%s</span></%s>' % ("a" if u else "div", ' href="%s"' % u if u else "", n, l, "a" if u else "div") for n, l, u in tiles)
    return '<section class="block" id="stats"><h2>At a glance</h2><div class="tiles">%s</div>%s</section>' % (t, citation_chart(state))


# --------------------------------------------------------------------------- pages

def page_header(title, lead=""):
    return '<section class="page-head"><div class="wrap"><h1>%s</h1>%s</div></section>' % (title, '<p class="lead">%s</p>' % lead if lead else "")


def home(state):
    p = state["profile"]
    secs = {s["_key"]: s for s in state["sections"]}
    prof = secs.get("profile", {})
    short = state["short"]
    tagline = [x.strip().rstrip(".") for x in cv.pick(short.get("tagline"), LANG).strip().splitlines()]
    data = citations(state)
    c, _, _ = cv.pub_stats(state)
    sc = data.get("scopus") or {}
    gs = data.get("scholar") or {}
    n_people = sum(len(secs[k].get("entries") or []) for k in ("postdocs", "phd-students", "theses") if k in secs)
    stats = [(c["journal"], "journal articles", "publications.html"),
             (fmt(sc["total"]) if sc.get("total") else None, "citations · Scopus", "publications.html#stats"),
             (gs.get("h_index") or sc.get("h_index"), "h-index · %s" % ("Scholar" if gs.get("h_index") else "Scopus"), "publications.html#stats"),
             (n_people, "people mentored", "group.html")]
    # funding totals, read from the funding paragraph of short-cv.yaml (first amount = PI, second = Co-PI)
    money = re.findall(r"\*\*(~?)\s*([\d.,]+)\s*(million|thousand)\s*€\*\*", cv.pick(short.get("funding"), LANG), re.I)
    for (approx, amount, unit), label, anchor in zip(money, ("as PI", "as Co-PI"), ("funding-pi", "funding-co-pi")):
        stats.append(("%s€%s%s" % (approx, amount, "M" if unit.lower() == "million" else "k"), "funding " + label, "research.html#" + anchor))
    stats_html = "".join('<a class="stat" href="%s"><b>%s</b><span>%s</span></a>' % (u, n, l) for n, l, u in stats if n)

    paras = [x for x in cv.fill(cv.pick(prof.get("intro") or short.get("about"), LANG), state, prof).split("\n") if x.strip()]
    intro = "".join("<p>%s</p>" % md(x) for x in paras)

    cards = [("research.html", "water", "Research", "Coastal change and past sea levels, from the field to models. Field sites, projects and funding."),
             ("publications.html", "book-open", "Publications", "%d outputs, searchable and filterable, with citation trends." % len(state["pubs"])),
             ("group.html", "people-group", "Group", "Postdocs, PhD students and thesis students I have mentored."),
             ("teaching.html", "chalkboard-user", "Teaching", "Courses I teach and have taught in Italy and abroad.")]
    cards_html = "".join('<a class="card" href="%s">%s<h3>%s</h3><p>%s</p></a>' % (u, icon(i), t, d) for u, i, t, d in cards)

    # news: newest dated entries from a few sections
    news = []
    for key in ("positions", "university-service", "funding-pi", "research-service", "editorial", "other-roles"):
        for e in (secs.get(key) or {}).get("entries") or []:
            w = cv.parse_when(e.get("when"))
            if not w:
                continue
            news.append((w["start"], e, secs[key]))
    news.sort(key=lambda x: x[0], reverse=True)
    news_html = "".join('<li><span class="d">%s</span><span><strong>%s</strong> · %s</span></li>' % (
        html.escape(cv.date_label(e.get("when"), LANG, short=True)), md(cv.pick(e.get("subtitle"), LANG) or cv.pick(e.get("title"), LANG)),
        T(e.get("title"), state) if e.get("subtitle") else plain(s.get("title"), state)) for _, e, s in news[:6])

    recent = all_pubs(state)
    recent = [r for r in recent if r["kind"] in ("journal", "other", "book")][:4]
    recent_html = "<ol class='pubs'>%s</ol>" % "".join(pub_item(dict(r, abstract="")) for r in recent)

    body = """
<section class="hero">
  <div class="wrap hero-in">
    <img class="portrait" src="assets/portrait.jpg" alt="Portrait of {name}" width="240" height="240">
    <div>
      <p class="kicker">{tag1}</p>
      <h1>{name}</h1>
      <p class="role">{tag2}</p>
      <p class="affil">{i_loc} {affil}</p>
      <div class="hero-links">
        <a class="btn" href="mailto:{email}">{i_mail} Email</a>
        <a class="btn ghost" href="cv.html#downloads">{i_pdf} CV</a>
        <span class="icons">{icons}</span>
      </div>
    </div>
  </div>
  <svg class="wave" viewBox="0 0 1440 60" preserveAspectRatio="none" aria-hidden="true"><path d="M0,32 C240,60 480,4 720,28 C960,52 1200,10 1440,30 L1440,60 L0,60 Z"/></svg>
</section>
<div class="wrap">
  <div class="stats">{stats}</div>
  <section class="block about"><h2>About</h2>{intro}<p class="aside">{about}</p></section>
  <div class="cards">{cards}</div>
  <div class="two">
    <section class="block"><h2>Latest</h2><ul class="dated">{news}</ul><p><a class="more" href="cv.html">Full CV →</a></p></section>
    <section class="block"><h2>Recent papers</h2>{recent}<p><a class="more" href="publications.html">All publications →</a></p></section>
  </div>
</div>""".format(name=html.escape(p["first_name"] + " " + p["last_name"]), tag1=html.escape(tagline[0] if tagline else ""),
                 tag2=html.escape(tagline[1] if len(tagline) > 1 else ""), affil=html.escape(p.get("address", "")),
                 email=html.escape(p["email"]), icons=profile_links(p), stats=stats_html, intro=intro,
                 about=md(short.get("about", "")).split(". ")[-1] if short.get("about") else "",
                 cards=cards_html, news=news_html, recent=recent_html,
                 i_loc=icon("location-dot"), i_mail=icon("envelope"), i_pdf=icon("file-pdf"))
    return body


def downloads():
    files = [("Resume_full_ENG.pdf", "Full CV", "English"), ("Resume_full_ITA.pdf", "Full CV", "Italiano"),
             ("Resume_short_ENG.pdf", "Short CV", "English, 2 pages")]
    items = "".join('<a class="dl" href="files/%s">%s<span><b>%s</b> %s</span></a>' % (f, icon("file-pdf"), a, b)
                    for f, a, b in files if (cv.OUTPUT / f).exists())
    return '<section class="block" id="downloads"><h2>Download</h2><div class="dls">%s</div></section>' % items if items else ""


def build_site(state):
    pages = {f for f, _, _, _ in PAGES}
    if SITE.exists():  # remove pages that no longer exist; keep CNAME and anything added by hand
        for f in SITE.glob("*.html"):
            if f.name not in pages:
                f.unlink()
    (SITE / "assets").mkdir(parents=True, exist_ok=True)
    (SITE / "files").mkdir(exist_ok=True)
    for f in HERE.iterdir():
        if f.suffix in (".css", ".svg", ".js"):
            shutil.copyfile(f, SITE / "assets" / f.name)
    portrait = cv.LAYOUT / "portrait.jpg"
    try:
        from PIL import Image
        im = Image.open(portrait)
        im.thumbnail((600, 600))
        im.convert("RGB").save(SITE / "assets" / "portrait.jpg", quality=85)
    except Exception:
        shutil.copyfile(portrait, SITE / "assets" / "portrait.jpg")
    for f in ("Resume_full_ENG.pdf", "Resume_full_ITA.pdf", "Resume_short_ENG.pdf"):
        if (cv.OUTPUT / f).exists():
            shutil.copyfile(cv.OUTPUT / f, SITE / "files" / f)
    (SITE / ".nojekyll").write_text("")

    secs = [s for s in state["sections"] if s["_key"] not in HIDDEN]
    used = {k for _, _, _, keys in PAGES if keys for k in keys}
    for filename, label, title, keys in PAGES:
        if filename == "index.html":
            body = home(state)
        else:
            chosen = [s for s in secs if s["_key"] not in used] if keys is None else \
                     [s for k in keys for s in secs if s["_key"] == k]
            toc = ""
            if len(chosen) > 3:
                toc = '<nav class="toc">%s</nav>' % "".join('<a href="#%s">%s</a>' % (slug(s), plain(s.get("title"), state)) for s in chosen if s.get("title"))
            inner = "\n".join(render_section(s, state) for s in chosen)
            if filename == "cv.html":
                inner = downloads() + inner
                toc = toc.replace('<nav class="toc">', '<nav class="toc"><a href="#downloads">Download</a>')
            body = page_header(title) + '<div class="wrap">%s%s</div>' % (toc, inner)
        (SITE / filename).write_text(frame(state, filename, title, body), encoding="utf-8")
    print("Website written to %s (open docs/index.html to preview)" % SITE)


def main():
    state = cv.load_all()
    build_site(state)


if __name__ == "__main__":
    try:
        main()
    except cv.CVError as e:
        sys.exit("Error: %s" % e)
