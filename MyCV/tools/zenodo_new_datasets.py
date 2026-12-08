#!/usr/bin/env python3
"""Add datasets that are on Zenodo but not yet in content/publications.bib.

Needs in content/profile.yaml:  orcid
Needs no key: the Zenodo REST API is public.

How it works
  1. Lists every Zenodo record that has your ORCID among its creators (latest version of each).
  2. Keeps only datasets, software and "other" records (supplementary material). Posters,
     presentations and publications are left out: those come from Scopus or are not wanted.
     Change KEEP_TYPES below to include more.
  3. Skips what is already in publications.bib: same DOI as ANY version of the record
     (the bib often cites an older version), same concept DOI, or same / near-identical title.
  4. Skips anything listed in content/publications-ignore.txt (a DOI, concept DOI or exact title).
  5. Appends the new entries at the end of publications.bib as @dataset, citing the concept DOI
     (it always points to the latest version), each with a comment
     "% Added automatically from Zenodo on <date>", and prints a short report.

A failure (Zenodo down) changes nothing and is not an error for the Action.
Run:  python3 tools/zenodo_new_datasets.py            (add new datasets)
      python3 tools/zenodo_new_datasets.py --dry-run  (only list what would be added)
"""
import datetime, sys, time, urllib.parse
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bibtex import load, normalize_doi  # noqa: E402
from scopus_new_pubs import Library, get_json, make_key, tex  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BIB = ROOT / "content" / "publications.bib"
IGNORE = ROOT / "content" / "publications-ignore.txt"
REPORT = ROOT / "build" / "new-datasets.md"
API = "https://zenodo.org/api/records"

KEEP_TYPES = {"dataset", "software", "other"}   # Zenodo resource_type.type values to add


def zenodo_records(orcid):
    """Latest version of every record with this ORCID among the creators."""
    recs, page = [], 1
    while True:
        q = urllib.parse.urlencode({"q": "creators.orcid:%s" % orcid, "size": 25, "page": page, "sort": "newest"})
        r = get_json(API + "?" + q)
        hits = r["hits"]["hits"]
        recs += hits
        if not hits or not r.get("links", {}).get("next") or len(recs) >= r["hits"]["total"]:
            return recs
        page += 1
        time.sleep(1)  # be gentle with the public API


def version_dois(rec):
    """DOIs of every version of a record (the bib may cite an old one)."""
    dois = {rec.get("doi"), rec.get("conceptdoi")}
    try:
        r = get_json("%s/%s/versions?%s" % (API, rec["id"], urllib.parse.urlencode({"size": 25, "allversions": "true"})))
        dois |= {h.get("doi") for h in r["hits"]["hits"]}
    except Exception as e:  # noqa: BLE001
        print("  could not list the versions of %s (%s); checking its own DOIs only." % (rec.get("doi"), e), file=sys.stderr)
    return {normalize_doi(d) for d in dois if d}


def build_entry(rec, used_keys):
    m = rec["metadata"]
    authors = []
    for c in m.get("creators", []):
        name = tex(c.get("name", ""))
        authors.append(name if ("," in name or " " in name) else "{" + name + "}")
    author = " and ".join(authors)
    date = m.get("publication_date", "")
    year, month = date[:4], (str(int(date[5:7])) if len(date) >= 7 else "")
    doi = rec.get("conceptdoi") or rec.get("doi") or ""
    first = (m.get("creators") or [{}])[0].get("name", "")
    first = first.split(",")[0] if "," in first else first.split(" ")[-1]
    f = {"author": author, "title": tex(m.get("title", "")), "year": year, "month": month,
         "publisher": "Zenodo", "doi": doi, "url": "https://doi.org/" + doi if doi else ""}
    rt = m.get("resource_type", {}).get("type")
    if rt == "software":
        f["note"] = "Software"
    f = {k: v for k, v in f.items() if v}
    return make_key(first, year, m.get("title", ""), used_keys), f


def render(key, fields, today, rec):
    note = "%% Added automatically from Zenodo on %s (%s). Check it, and add mentees = {Surname} if needed.\n" % (
        today, rec["metadata"].get("resource_type", {}).get("title", "?"))
    rows = ["@dataset{%s," % key] + ["  %s = {%s}," % (k, v) for k, v in fields.items()] + ["}"]
    return note + "\n".join(rows) + "\n"


def main(argv):
    dry = "--dry-run" in argv
    prof = yaml.safe_load((ROOT / "content" / "profile.yaml").read_text(encoding="utf-8"))
    orcid = str(prof.get("orcid") or "").strip()
    if not orcid:
        print("New datasets: skipped (needs orcid in profile.yaml).", file=sys.stderr)
        return 0
    try:
        recs = zenodo_records(orcid)
    except Exception as e:  # noqa: BLE001
        print("New datasets: Zenodo not reachable, nothing changed:", e, file=sys.stderr)
        return 0
    entries = load(BIB)
    lib = Library(entries, IGNORE.read_text(encoding="utf-8").splitlines() if IGNORE.exists() else [])
    used = {e.key.lower() for e in entries}
    today = datetime.date.today().isoformat()

    new, chunks, skipped_types = [], [], 0
    for rec in sorted(recs, key=lambda r: r["metadata"].get("publication_date", "")):
        m = rec["metadata"]
        if m.get("resource_type", {}).get("type") not in KEEP_TYPES:
            skipped_types += 1
            continue
        title = m.get("title", "")
        own = {normalize_doi(d) for d in (rec.get("doi"), rec.get("conceptdoi")) if d}
        if own & lib.ignore or lib.ignored({"dc:title": title}):
            continue
        if any(lib.known(d, "") for d in own) or lib.known("", title):
            continue
        dois = version_dois(rec)   # only for records that still look new
        if dois & lib.ignore or any(lib.known(d, "") for d in dois):
            continue
        key, f = build_entry(rec, used)
        for d in dois:
            lib.add(d, title)
        new.append((key, rec, f))
        chunks.append(render(key, f, today, rec))

    print("New datasets: %d records on Zenodo (%d posters/presentations/publications left out), %d new."
          % (len(recs), skipped_types, len(new)))
    lines = []
    for key, rec, f in new:
        line = "- %s (%s, %s): %s" % (key, rec["metadata"].get("resource_type", {}).get("title", "?"), f.get("year", "?"),
                                      f.get("title", "")[:120])
        print("  " + line)
        lines.append(line)
    if new and not dry:
        text = BIB.read_text(encoding="utf-8")
        BIB.write_text(text.rstrip("\n") + "\n\n" + "\n".join(chunks), encoding="utf-8")
        load(BIB)  # fail loudly if the file is no longer valid BibTeX
        REPORT.parent.mkdir(exist_ok=True)
        REPORT.write_text("### New datasets added from Zenodo\n\n" + "\n".join(lines) + "\n\n"
                          "Check them in `MyCV/content/publications.bib` (search for *Added automatically from Zenodo*). "
                          "To stop one from coming back after you delete it, put its DOI in `MyCV/content/publications-ignore.txt`.\n",
                          encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
