#!/usr/bin/env python3
"""Update content/citations.yaml with citations per year from Scopus and Google Scholar.

Needs in content/profile.yaml:  scopus_id, scholar_id
Needs in the environment:       SCOPUS_API_KEY   (free key from https://dev.elsevier.com)
Citations per year come from OpenAlex (free, no key, found via the ORCID in profile.yaml).
Google Scholar is tried without a key; it often blocks automatic requests.

A source that fails keeps its previous numbers, so the CV never loses data.
Run:  python3 tools/citations.py
"""
import datetime, json, os, re, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "content" / "citations.yaml"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError("HTTP %s from %s: %s" % (e.code, url.split("?")[0], body)) from None


def scopus(author_id, key):
    """Uses only the Scopus Search API, which works with a plain API key (no campus network needed)."""
    h = {"X-ELS-APIKey": key, "Accept": "application/json"}
    if os.environ.get("SCOPUS_INSTTOKEN"):
        h["X-ELS-Insttoken"] = os.environ["SCOPUS_INSTTOKEN"]
    base = "https://api.elsevier.com/content/search/scopus?"

    def search(query, **kw):
        return json.loads(get(base + urllib.parse.urlencode({"query": query, **kw}), h))["search-results"]

    # The author's documents: total citations and h-index from their cited-by counts.
    cites, years, start = [], [], 0
    while True:
        r = search("AU-ID(%s)" % author_id, start=start, count=25, field="citedby-count,prism:coverDate")
        rows = [e for e in r.get("entry") or [] if "error" not in e]
        cites += [int(e.get("citedby-count") or 0) for e in rows]
        years += [int(e["prism:coverDate"][:4]) for e in rows if e.get("prism:coverDate")]
        start += 25
        if not rows or start >= int(r["opensearch:totalResults"]):
            break
    if not cites:
        raise RuntimeError("no documents found for Scopus author %s" % author_id)
    cites.sort(reverse=True)
    hidx = sum(1 for i, c in enumerate(cites, 1) if c >= i)
    # Citations per year = Scopus documents published that year that cite the author.
    by_year, this_year = {}, datetime.date.today().year
    first = min(years) if years else this_year - 15
    for y in range(first, this_year + 1):
        n = int(search("REFAUID(%s) AND PUBYEAR = %d" % (author_id, y), count=1, field="dc:identifier")["opensearch:totalResults"])
        print("  Scopus %d: %d citing documents" % (y, n))
        if n:
            by_year[y] = n
    if not by_year:
        print("WARNING: Scopus returned no citing documents per year (REFAUID search may need institutional access).", file=sys.stderr)
    return {"total": sum(cites), "h_index": hidx, "documents": len(cites), "by_year": by_year}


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


def openalex(orcid):
    """OpenAlex (free, no key): totals and citations per year (OpenAlex keeps the last ~10 years)."""
    d = json.loads(get("https://api.openalex.org/authors/orcid:%s" % orcid))
    by_year = {int(x["year"]): int(x["cited_by_count"]) for x in d.get("counts_by_year") or [] if x.get("cited_by_count")}
    return {"total": int(d["cited_by_count"]), "h_index": int((d.get("summary_stats") or {}).get("h_index") or 0), "by_year": by_year}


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
    if prof.get("orcid"):
        try:
            new["openalex"] = openalex(prof["orcid"]); ok = True
            print("OpenAlex: %(total)s citations, h-index %(h_index)s" % new["openalex"])
        except Exception as e:
            print("OpenAlex failed, keeping previous numbers:", e, file=sys.stderr)
    if gid:
        try:
            new["scholar"] = scholar_direct(gid); ok = True
            print("Google Scholar: %(total)s citations, h-index %(h_index)s" % new["scholar"])
        except Exception as e:
            print("Google Scholar not reachable (it often blocks automatic requests), keeping previous numbers:", e, file=sys.stderr)
    if not ok:
        print("ERROR: no source could be updated (see messages above).", file=sys.stderr)
        return 1
    if ok:
        new["updated"] = datetime.date.today().strftime("%m/%Y")
    new.setdefault("from_year", 2012)
    header = ("# Citations per year, written by tools/citations.py (run monthly by the GitHub Action).\n"
              "# Do not edit by hand; it is overwritten. from_year = first year shown in the CV.\n")
    OUT.write_text(header + yaml.safe_dump({"from_year": new["from_year"], "updated": new.get("updated") or "", "scopus": {k: v for k, v in (new.get("scopus") or {}).items() if k != "documents"}, "openalex": new.get("openalex") or {}, "scholar": new.get("scholar") or {}},
                                           sort_keys=False, allow_unicode=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
