#!/usr/bin/env python3
"""Update content/citations.yaml with citations per year from Scopus and Google Scholar.

Needs in content/profile.yaml:  scopus_id, scholar_id
Needs in the environment:       SCOPUS_API_KEY   (free key from https://dev.elsevier.com)
Optional:                       SERPAPI_KEY      (used for Google Scholar if the direct fetch is blocked)

A source that fails keeps its previous numbers, so the CV never loses data.
Run:  python3 tools/citations.py
"""
import datetime, html, json, os, re, sys, urllib.parse, urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "content" / "citations.yaml"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def scopus(author_id, key):
    h = {"X-ELS-APIKey": key, "Accept": "application/json"}
    if os.environ.get("SCOPUS_INSTTOKEN"):
        h["X-ELS-Insttoken"] = os.environ["SCOPUS_INSTTOKEN"]
    a = json.loads(get("https://api.elsevier.com/content/author/author_id/%s?view=METRICS" % author_id, h))
    a = a["author-retrieval-response"][0]
    total = int(a["coredata"]["citation-count"])
    hidx = int(a.get("h-index") or 0)
    # Citations per year = documents indexed in Scopus that cite the author, by publication year.
    by_year, this_year = {}, datetime.date.today().year
    first = this_year
    q = urllib.parse.quote("AU-ID(%s)" % author_id)
    s = json.loads(get("https://api.elsevier.com/content/search/scopus?query=%s&sort=pubyear&count=1&field=prism:coverDate" % q, h))
    entries = s["search-results"].get("entry") or []
    if entries and entries[0].get("prism:coverDate"):
        first = int(entries[0]["prism:coverDate"][:4])
    for y in range(first, this_year + 1):
        q = urllib.parse.quote("REFAUID(%s) AND PUBYEAR = %d" % (author_id, y))
        s = json.loads(get("https://api.elsevier.com/content/search/scopus?query=%s&count=1&field=dc:identifier" % q, h))
        n = int(s["search-results"]["opensearch:totalResults"])
        if n:
            by_year[y] = n
    return {"total": total, "h_index": hidx, "by_year": by_year}


def scholar_direct(user):
    page = get("https://scholar.google.com/citations?user=%s&hl=en" % user, {"Accept-Language": "en"})
    years = [int(x) for x in re.findall(r'class="gsc_g_t"[^>]*>(\d{4})<', page)]
    counts = [int(x) for x in re.findall(r'class="gsc_g_al"[^>]*>(\d+)<', page)]
    std = [int(x) for x in re.findall(r'class="gsc_rsb_std">(\d+)<', page)]
    if not years or len(std) < 3:
        raise RuntimeError("Google Scholar page not readable (probably blocked)")
    # Years with zero citations have no bar; each bar's z-index counts back from the last year.
    bars = re.findall(r'class="gsc_g_a"[^>]*z-index:(\d+)[^>]*><span class="gsc_g_al">(\d+)<', page)
    if bars:
        by_year = {years[len(years) - int(z)]: int(n) for z, n in bars if 0 < int(z) <= len(years)}
    else:
        by_year = dict(zip(years, counts))
    return {"total": std[0], "h_index": std[2], "by_year": by_year}


def scholar_serpapi(user, key):
    d = json.loads(get("https://serpapi.com/search.json?engine=google_scholar_author&author_id=%s&hl=en&api_key=%s" % (user, key)))
    cb = d["cited_by"]
    tbl = {k: v["all"] for row in cb["table"] for k, v in row.items()}
    return {"total": tbl["citations"], "h_index": tbl["h_index"], "by_year": {int(g["year"]): g["citations"] for g in cb["graph"]}}


def main():
    prof = yaml.safe_load((ROOT / "content" / "profile.yaml").read_text(encoding="utf-8"))
    old = yaml.safe_load(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    new, ok = dict(old or {}), False
    sid, gid = str(prof.get("scopus_id") or ""), str(prof.get("scholar_id") or "")
    if sid and os.environ.get("SCOPUS_API_KEY"):
        try:
            new["scopus"] = scopus(sid, os.environ["SCOPUS_API_KEY"]); ok = True
            print("Scopus: %(total)s citations, h-index %(h_index)s" % new["scopus"])
        except Exception as e:
            print("Scopus failed, keeping previous numbers:", e, file=sys.stderr)
    else:
        print("Scopus skipped (set scopus_id in profile.yaml and SCOPUS_API_KEY)", file=sys.stderr)
    if gid:
        try:
            new["scholar"] = scholar_direct(gid); ok = True
        except Exception as e:
            print("Google Scholar direct fetch failed:", e, file=sys.stderr)
            if os.environ.get("SERPAPI_KEY"):
                try:
                    new["scholar"] = scholar_serpapi(gid, os.environ["SERPAPI_KEY"]); ok = True
                except Exception as e2:
                    print("SerpApi failed, keeping previous numbers:", e2, file=sys.stderr)
        if new.get("scholar"):
            print("Google Scholar: %(total)s citations, h-index %(h_index)s" % new["scholar"])
    else:
        print("Google Scholar skipped (set scholar_id in profile.yaml)", file=sys.stderr)
    if ok:
        new["updated"] = datetime.date.today().strftime("%m/%Y")
    new.setdefault("from_year", 2012)
    header = ("# Citations per year, written by tools/citations.py (run monthly by the GitHub Action).\n"
              "# Do not edit by hand; it is overwritten. from_year = first year shown in the CV.\n")
    OUT.write_text(header + yaml.safe_dump({"from_year": new["from_year"], "updated": new.get("updated") or "", "scopus": new.get("scopus") or {}, "scholar": new.get("scholar") or {}},
                                           sort_keys=False, allow_unicode=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
