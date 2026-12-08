#!/usr/bin/env python3
"""Add publications that are on Scopus but not yet in content/publications.bib.

Needs in content/profile.yaml:  scopus_id
Needs in the environment:       SCOPUS_API_KEY   (SCOPUS_INSTTOKEN optional)

How it works
  1. Lists every document of the Scopus author (Scopus Search API, plain API key).
  2. Skips what is already in publications.bib: same DOI, or same title (also the
     English or the original-language half of a bilingual Scopus title, and near-identical titles).
  3. Skips errata and anything listed in content/publications-ignore.txt.
  4. For each new item, gets the full author list from Crossref (free, by DOI);
     without a DOI it uses the Scopus record (first author + "others").
  5. Appends the new entries at the end of publications.bib, each with a comment
     "% Added automatically from Scopus on <date>", and prints a short report.

A failure (no key, Scopus down) changes nothing and is not an error for the Action.
Run:  python3 tools/scopus_new_pubs.py            (add new publications)
      python3 tools/scopus_new_pubs.py --dry-run  (only list what would be added)
"""
import datetime, difflib, html, json, os, re, sys, unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bibtex import load, normalize_doi, normalized, split_authors  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BIB = ROOT / "content" / "publications.bib"
IGNORE = ROOT / "content" / "publications-ignore.txt"
REPORT = ROOT / "build" / "new-publications.md"
UA = "MyCV-publication-updater/1.0 (+https://github.com/Alerovere/Resume)"

# Scopus document subtype -> (BibTeX type, cvtype or None when the type already says it)
SUBTYPES = {
    "ar": ("article", None),          # Article
    "re": ("article", None),          # Review
    "dp": ("article", None),          # Data paper
    "le": ("article", "other"),       # Letter
    "ed": ("article", "other"),       # Editorial
    "no": ("article", "other"),       # Note
    "sh": ("article", "other"),       # Short survey
    "cr": ("article", "other"),       # Conference review
    "cp": ("inproceedings", None),    # Conference paper
    "ch": ("incollection", None),     # Book chapter
    "bk": ("book", None),             # Book
}
SKIP_SUBTYPES = {"er"}                # Erratum


def get_json(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError("HTTP %s from %s: %s" % (e.code, url.split("?")[0], body)) from None


# ---------------------------------------------------------------- Scopus

def scopus_documents(author_id, key):
    h = {"X-ELS-APIKey": key}
    if os.environ.get("SCOPUS_INSTTOKEN"):
        h["X-ELS-Insttoken"] = os.environ["SCOPUS_INSTTOKEN"]
    fields = ("eid,dc:title,dc:creator,prism:publicationName,prism:volume,prism:issueIdentifier,prism:pageRange,"
              "article-number,prism:coverDate,prism:doi,prism:aggregationType,subtype,subtypeDescription,prism:isbn,prism:issn")
    docs, start = [], 0
    while True:
        q = urllib.parse.urlencode({"query": "AU-ID(%s)" % author_id, "start": start, "count": 25, "field": fields})
        r = get_json("https://api.elsevier.com/content/search/scopus?" + q, h)["search-results"]
        rows = [e for e in r.get("entry") or [] if "error" not in e]
        docs += rows
        start += 25
        if not rows or start >= int(r["opensearch:totalResults"]):
            return docs


# ---------------------------------------------------------------- matching

def title_variants(title):
    """Scopus writes non-English papers as 'English title; [Original title]'."""
    title = re.sub(r"<[^>]+>", "", title or "")
    parts = [title]
    m = re.match(r"(.*?);?\s*\[(.+)\]\s*$", title, re.S)
    if m:
        parts += [m[1], m[2]]
    return {normalized(p) for p in parts if normalized(p)}


class Library:
    def __init__(self, entries, ignore_lines):
        self.dois = {normalize_doi(e.fields["doi"]) for e in entries if e.fields.get("doi")}
        self.titles = set()
        for e in entries:
            self.titles |= title_variants(e.fields.get("title", ""))
        self.ignore = set()
        for line in ignore_lines:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            self.ignore.add(line.lower())
            self.ignore.add(normalize_doi(line))
            self.ignore |= title_variants(line)

    def known(self, doi, title):
        if doi and normalize_doi(doi) in self.dois:
            return "DOI already in publications.bib"
        tv = title_variants(title)
        if tv & self.titles:
            return "title already in publications.bib"
        for t in tv:
            if len(t) > 30 and any(difflib.SequenceMatcher(None, t, have).ratio() > 0.93
                                   for have in self.titles if abs(len(have) - len(t)) < 15):
                return "near-identical title already in publications.bib"
        return None

    def ignored(self, doc):
        doi = doc.get("prism:doi") or ""
        if doi and normalize_doi(doi) in self.ignore:
            return True
        if (doc.get("eid") or "").lower() in self.ignore:
            return True
        return bool(title_variants(doc.get("dc:title", "")) & self.ignore)

    def add(self, doi, title):
        if doi:
            self.dois.add(normalize_doi(doi))
        self.titles |= title_variants(title)


# ---------------------------------------------------------------- building entries

def tex(text):
    """Plain text -> safe BibTeX value (keeps accents as UTF-8, escapes LaTeX specials)."""
    text = html.unescape(re.sub(r"<[^>]+>", "", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?<!\\)([&%#_$])", r"\\\1", text)
    return text.replace("{", "").replace("}", "")


def crossref(doi):
    try:
        return get_json("https://api.crossref.org/works/" + urllib.parse.quote(doi))["message"]
    except Exception as e:  # noqa: BLE001
        print("  Crossref not available for %s (%s); using Scopus data only." % (doi, e), file=sys.stderr)
        return None


def ascii_word(text):
    text = unicodedata.normalize("NFKD", text or "")
    return re.sub(r"[^a-z]", "", "".join(c for c in text if not unicodedata.combining(c)).lower())


def make_key(first_author, year, title, used):
    stop = {"a", "an", "the", "of", "on", "in", "and", "for", "to", "from", "with", "at", "by", "new"}
    words = [ascii_word(w) for w in re.split(r"\s+", title or "")]
    word = next((w for w in words if w and w not in stop and len(w) > 2), "paper")
    base = "%s%s%s" % (ascii_word(first_author) or "anon", year or "", word)
    key, n = base, 0
    while key.lower() in used:
        n += 1
        key = base + "abcdefghijklmnopqrstuvwxyz"[(n - 1) % 26] * ((n - 1) // 26 + 1)
    used.add(key.lower())
    return key


def build_entry(doc, used_keys):
    sub = (doc.get("subtype") or "").lower()
    kind, cvtype = SUBTYPES.get(sub, ("article", None))
    agg = (doc.get("prism:aggregationType") or "").lower()
    if sub not in SUBTYPES:
        kind = {"book": "incollection", "book series": "incollection", "conference proceeding": "inproceedings"}.get(agg, "article")
    doi = doc.get("prism:doi") or ""
    year = (doc.get("prism:coverDate") or "")[:4]
    cr = crossref(doi) if doi else None

    if cr and cr.get("author"):
        authors = []
        for a in cr["author"]:
            if a.get("family"):
                authors.append(tex(a["family"]) + (", " + tex(a["given"]) if a.get("given") else ""))
            elif a.get("name"):
                authors.append("{" + tex(a["name"]) + "}")
        author = " and ".join(authors)
    else:
        creator = doc.get("dc:creator") or ""
        # Scopus gives only the first author, as "Surname I."
        m = re.match(r"(.+?)\s+([A-Z][A-Z.\-\s]*)$", creator)
        author = ("%s, %s" % (tex(m[1]), m[2].strip()) if m else tex(creator)) + " and others"
    first = split_authors(author)[0].split(",")[0].strip("{} ") if author else ""

    title = doc.get("dc:title") or (cr or {}).get("title", [""])[0]
    venue = doc.get("prism:publicationName") or ((cr or {}).get("container-title") or [""])[0]
    pages = doc.get("prism:pageRange") or (cr or {}).get("page") or doc.get("article-number") or ""
    pages = re.sub(r"\s*[-–]\s*", "--", pages)

    f = {"author": author, "title": tex(title)}
    if kind == "article":
        f["journal"] = tex(venue)
    elif kind in ("incollection", "inproceedings"):
        f["booktitle"] = tex(venue)
    elif kind == "book":
        f["series"] = tex(venue) if venue and venue != title else ""
    f["volume"] = tex(doc.get("prism:volume") or (cr or {}).get("volume") or "")
    f["number"] = tex(doc.get("prism:issueIdentifier") or (cr or {}).get("issue") or "")
    f["pages"] = tex(pages)
    f["year"] = year
    f["doi"] = doi
    f["url"] = "https://doi.org/" + doi if doi else ""
    f["publisher"] = tex((cr or {}).get("publisher") or "")
    f["issn"] = tex(doc.get("prism:issn") or "")
    if kind in ("incollection", "book"):
        isbn = doc.get("prism:isbn")
        if isinstance(isbn, list):
            isbn = "; ".join(i.get("$", "") for i in isbn if isinstance(i, dict))
        f["isbn"] = tex(isbn or "")
    if cvtype:
        f["cvtype"] = cvtype
    f = {k: v for k, v in f.items() if v}
    return kind, make_key(first, year, title, used_keys), f


def render(kind, key, fields, today, doc):
    note = "%% Added automatically from Scopus on %s (Scopus type: %s). Check it, and add mentees = {Surname} if needed.\n" % (
        today, doc.get("subtypeDescription") or "?")
    rows = ["@%s{%s," % (kind, key)] + ["  %s = {%s}," % (k, v) for k, v in fields.items()] + ["}"]
    return note + "\n".join(rows) + "\n"


# ---------------------------------------------------------------- main

def main(argv):
    dry = "--dry-run" in argv
    prof = yaml.safe_load((ROOT / "content" / "profile.yaml").read_text(encoding="utf-8"))
    sid, key = str(prof.get("scopus_id") or ""), os.environ.get("SCOPUS_API_KEY")
    if not sid or not key:
        print("New publications: skipped (needs scopus_id in profile.yaml and SCOPUS_API_KEY).", file=sys.stderr)
        return 0
    try:
        docs = scopus_documents(sid, key)
    except Exception as e:  # noqa: BLE001
        print("New publications: Scopus not reachable, nothing changed:", e, file=sys.stderr)
        return 0
    entries = load(BIB)
    lib = Library(entries, IGNORE.read_text(encoding="utf-8").splitlines() if IGNORE.exists() else [])
    used = {e.key.lower() for e in entries}
    today = datetime.date.today().isoformat()

    new, chunks = [], []
    for d in sorted(docs, key=lambda d: d.get("prism:coverDate") or ""):
        doi, title = d.get("prism:doi") or "", d.get("dc:title") or ""
        if (d.get("subtype") or "").lower() in SKIP_SUBTYPES or lib.ignored(d) or lib.known(doi, title):
            continue
        kind, k, f = build_entry(d, used)
        lib.add(doi, title)
        new.append((k, d, f))
        chunks.append(render(kind, k, f, today, d))

    print("New publications: %d on Scopus, %d new." % (len(docs), len(new)))
    lines = []
    for k, d, f in new:
        line = "- %s (%s, %s): %s%s" % (k, d.get("subtypeDescription") or "?", f.get("year", "?"), f.get("title", "")[:120],
                                      "" if d.get("prism:doi") else "  [no DOI: only the first author is known, please complete]")
        print("  " + line)
        lines.append(line)
    if new and not dry:
        text = BIB.read_text(encoding="utf-8")
        BIB.write_text(text.rstrip("\n") + "\n\n" + "\n".join(chunks), encoding="utf-8")
        load(BIB)  # fail loudly if the file is no longer valid BibTeX
        REPORT.parent.mkdir(exist_ok=True)
        REPORT.write_text("### New publications added from Scopus\n\n" + "\n".join(lines) + "\n\n"
                          "Check them in `MyCV/content/publications.bib` (search for *Added automatically*). "
                          "To stop one from coming back after you delete it, put its DOI in `MyCV/content/publications-ignore.txt`.\n",
                          encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
