#!/usr/bin/env python3
"""Build Alessio Rovere's CVs from the plain-text files in content/.

    ./cv build              build all three PDFs into output/
    ./cv build short        build one (long-en, long-it, short)
    ./cv check              validate content without compiling
    ./cv add                add an entry or list item interactively
    ./cv add-pub FILE.bib   add new publications from a BibTeX file (skips ones already present)
    ./cv website            rebuild only the website (docs/ at the repository root; also done by ./cv build)
    ./cv map                redraw the research-areas infographic (needs matplotlib)

Needs Python 3.9+, PyYAML and a TeX distribution (latexmk, pdflatex, xelatex, biber).
"""
import datetime
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("PyYAML is missing. Install it with:  python3 -m pip install pyyaml")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bibtex import Entry, clean_author, dumps, load, loads, normalize_doi, normalized, split_authors  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTENT, LAYOUT, BUILD, OUTPUT = ROOT / "content", ROOT / "layout", ROOT / "build", ROOT / "output"
TARGETS = {"long-en": ("pdflatex", "Resume_full_ENG.pdf"), "long-it": ("pdflatex", "Resume_full_ITA.pdf"),
           "short": ("xelatex", "Resume_short_ENG.pdf")}
CVTYPES = ["journal", "other", "book", "proceedings", "dataset", "presentation"]
MANUSCRIPTS = {"journal", "other", "book", "proceedings"}
BIBTYPE = {"article": "journal", "periodical": "other", "book": "book", "incollection": "book", "inbook": "book",
           "inproceedings": "proceedings", "dataset": "dataset", "misc": "presentation"}
SHORT_TAGS = ["work", "education", "honorary", "service", "editorial"]
ENTRY_KEYS = {"title", "subtitle", "when", "text", "details", "short", "id"}
SECTION_KEYS = {"title", "new_page", "compact", "show", "figure", "intro", "lists", "entries",
                "heading", "subheading", "note", "groups", "map"}


class CVError(Exception):
    pass


# --------------------------------------------------------------------------- text helpers

def pick(value, lang):
    """A text field is a string (both languages) or {en: ..., it: ...}."""
    if isinstance(value, dict):
        v = value[lang] if lang in value else value.get("en")
        return "" if v is None else str(v)
    return "" if value is None else str(value)


SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
           "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "€": r"\texteuro{}",
           "|": r"$|$"}


def esc(text):
    return "".join(SPECIAL.get(c, c) for c in str(text))


def tex(text):
    """Light markup -> LaTeX: **bold**, *italic*, __underline__, [text](url), newline = line break, \\* = literal *."""
    text = str(text).strip()
    links = []

    def keep_link(m):
        links.append((m[1], m[2]))
        return "\x00%d\x00" % (len(links) - 1)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", keep_link, text)
    text = text.replace("\\*", "\x01")
    out = esc(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", out, flags=re.S)
    out = re.sub(r"\*(.+?)\*", r"\\textit{\1}", out, flags=re.S)
    out = re.sub(r"\\_\\_(.+?)\\_\\_", r"\\underline{\1}", out, flags=re.S)
    out = out.replace("\x01", "*")
    out = re.sub(r"\x00(\d+)\x00", lambda m: r"\href{" + links[int(m[1])][1].replace("%", r"\%").replace("#", r"\#") + "}{" + tex(links[int(m[1])][0]) + "}", out)
    return re.sub(r"\s*\n\s*", r" \\\\ ", out)


# --------------------------------------------------------------------------- dates

WHEN = re.compile(r"^(?:(?P<prefix>(?!since\b)[A-Za-z][\w.]*)\s+)?(?:(?P<since>since)\s+)?(?P<start>\d{4}(?:-\d{2})?)"
                  r"(?:\s+to\s+(?P<end>present|\d{4}(?:-\d{2})?))?$", re.I)


def parse_when(value):
    if value in (None, ""):
        return None
    m = WHEN.match(str(value).strip())
    if not m:
        raise CVError("Bad date %r. Use e.g. 2024-11, 2024, '2021-10 to present', 'since 2022', 'MSc 2023'." % value)
    return m.groupdict()


def show_month(value, lang):
    if value.lower() == "present":
        return "Present" if lang == "en" else "Presente"
    p = value.split("-")
    return p[1] + "/" + p[0] if len(p) == 2 else value


def date_label(value, lang="en", short=False):
    w = parse_when(value)
    if not w:
        return ""
    start = show_month(w["start"], lang)
    since = "Since " if lang == "en" else "Dal "
    if w["since"] or (short and (w["end"] or "").lower() == "present"):
        label = since + start
    elif w["end"]:
        label = start + " - " + show_month(w["end"], lang)
    else:
        label = start
    return (w["prefix"] + " " if w["prefix"] else "") + label


def sort_key(value):
    w = parse_when(value)
    return w["start"] if w else ""


# --------------------------------------------------------------------------- loading and checking

def read_yaml(path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise CVError("%s is not valid YAML:\n%s" % (path.relative_to(ROOT), e))


def load_all():
    sections = []
    for path in sorted((CONTENT / "sections").glob("*.yaml")):
        sec = read_yaml(path)
        sec["_file"] = path
        sec["_key"] = re.sub(r"^\d+-", "", path.stem)
        sections.append(sec)
    pubs = load(CONTENT / "publications.bib")
    return dict(profile=read_yaml(CONTENT / "profile.yaml"), short=read_yaml(CONTENT / "short-cv.yaml"),
                sections=sections, pubs=pubs)


def cvtype(entry):
    t = entry.fields.get("cvtype", "").strip().lower() or BIBTYPE.get(entry.kind.lower())
    if t not in CVTYPES:
        raise CVError("Publication %s: set cvtype = {%s}" % (entry.key, " | ".join(CVTYPES)))
    return t


def check(state):
    errors = []
    ids = Counter()
    for sec in state["sections"]:
        name = sec["_file"].name
        for k in sec:
            if not k.startswith("_") and k not in SECTION_KEYS:
                errors.append("%s: unknown key '%s'" % (name, k))
        if "title" not in sec and sec.get("show") != "publication-list":
            errors.append(name + ": missing title")
        for i, e in enumerate(sec.get("entries") or [], 1):
            where = "%s, entry %d (%s)" % (name, i, pick(e.get("title"), "en"))
            for k in e:
                if k not in ENTRY_KEYS:
                    errors.append("%s: unknown key '%s'" % (where, k))
            if not e.get("title"):
                errors.append(where + ": missing title")
            try:
                parse_when(e.get("when"))
            except CVError as err:
                errors.append("%s: %s" % (where, err))
            if e.get("short") and e["short"] not in SHORT_TAGS:
                errors.append("%s: short must be one of %s" % (where, ", ".join(SHORT_TAGS)))
            if e.get("id"):
                ids[e["id"]] += 1
    errors += ["Duplicate id: " + i for i, n in ids.items() if n > 1]
    keys = Counter(p.key for p in state["pubs"])
    errors += ["Duplicate publication key: " + k for k, n in keys.items() if n > 1]
    for p in state["pubs"]:
        try:
            cvtype(p)
        except CVError as err:
            errors.append(str(err))
        for f in ("title", "year"):
            if not p.fields.get(f):
                errors.append("Publication %s: missing %s" % (p.key, f))
    for k in state["short"].get("selected_publications") or []:
        if k not in keys:
            errors.append("short-cv.yaml: selected publication %s is not in publications.bib" % k)
    ids = {e.get("id") for sec in state["sections"] for e in (sec.get("entries") or [])}
    for k in state["short"].get("current_roles") or []:
        if k not in ids:
            errors.append("short-cv.yaml: current role %s is not the id of any entry" % k)
    for tok in re.findall(r"\{\{(\w+):([\w-]+)\}\}", yaml.safe_dump(state["short"], allow_unicode=True)):
        if tok[0] == "count" and tok[1] not in {s["_key"] for s in state["sections"]}:
            errors.append("short-cv.yaml: no section called %s" % tok[1])
        if tok[0] == "date" and tok[1] not in ids:
            errors.append("short-cv.yaml: no entry with id %s" % tok[1])
    if errors:
        raise CVError("\n".join(errors))


# --------------------------------------------------------------------------- publications

def name_parts(author):
    a = clean_author(author)
    if "," in a:
        fam, given = a.split(",", 1)
    else:
        words = a.replace("{", "").replace("}", "").rsplit(None, 1)
        given, fam = (words if len(words) == 2 else ("", words[0] if words else ""))
    return normalized(fam), normalized(given)


def matches(author, spec):
    """spec is 'Surname' or 'Surname, Given'. A given name matches its initial."""
    fam, given = name_parts(author)
    s_fam, _, s_given = spec.partition(",")
    if fam != normalized(s_fam):
        return False
    s_given = normalized(s_given)
    return not s_given or (bool(given) and (given == s_given[:1] or given.startswith(s_given) or s_given.startswith(given)))


def marked_bib(entries, profile):
    bold = profile.get("bold_author", "")
    always = profile.get("always_underline") or []
    out = []
    for e in entries:
        fs = {k: v for k, v in e.fields.items() if k not in ("mentees", "cvtype")}
        kind = cvtype(e)
        fs["keywords"] = (fs["keywords"].rstrip(", ") + ", " if fs.get("keywords") else "") + "cvcat-" + kind
        under = [s.strip() for s in e.fields.get("mentees", "").split(";") if s.strip()]
        if kind in MANUSCRIPTS:
            under += always
        authors = split_authors(fs.get("author", ""))
        for i, author in enumerate(authors):
            cmds = (["textbf"] if bold and matches(author, bold) else []) + (["underline"] if any(matches(author, s) for s in under) else [])
            if not cmds:
                continue
            if "," in author:
                fam, rest = author.split(",", 1)
                before, after = "", "," + rest
            else:
                m = re.search(r"(\{[^{}]*\}|[^\s]+)\s*$", author)
                fam, before, after = m[1], author[:m.start()], ""
            for c in cmds:
                fam = "\\" + c + "{" + fam + "}"
            authors[i] = before + "{" + fam + "}" + after
        if authors:
            fs["author"] = " and ".join(authors)
        out.append(Entry(e.kind, e.key, fs))
    return dumps(out)


def pub_stats(state):
    cats, years, a = Counter(), defaultdict(Counter), Counter()
    under_all = state["profile"].get("always_underline") or []
    bold = state["profile"].get("bold_author", "")
    for e in state["pubs"]:
        t = cvtype(e)
        cats[t] += 1
        years[str(e.fields.get("year"))][t] += 1
        if t not in MANUSCRIPTS:
            continue
        authors = split_authors(e.fields.get("author", ""))
        own = [i for i, x in enumerate(authors) if bold and matches(x, bold)]
        if own:
            a["first"] += own[0] == 0
            a["last"] += own[0] == len(authors) - 1
        under = [s.strip() for s in e.fields.get("mentees", "").split(";") if s.strip()] + under_all
        marked = [i for i, x in enumerate(authors) if any(matches(x, s) for s in under)]
        a["with_mentee"] += bool(marked)
        a["mentee_first"] += 0 in marked
    return cats, dict(sorted(years.items())), a


def publication_stats_block(state, lang):
    c, years, a = pub_stats(state)
    if lang == "en":
        text = ("My scientific production includes \\textbf{%d articles in international peer-reviewed journals}, %d other peer-reviewed articles, "
                "%d books or book chapters, %d full papers in conference proceedings, %d open-access datasets and %d selected presentations. "
                "The complete list is at the end of this CV."
                % (c["journal"], c["other"], c["book"], c["proceedings"], c["dataset"], c["presentation"]))
        authors = ("Among articles, books and proceedings, I am first author of %d publications and last author of %d. "
                   "In addition, %d include at least one co-author who was under my supervision at the time (postdoc, PhD or master student), "
                   "and in %d of them this co-author is the first author." % (a["first"], a["last"], a["with_mentee"], a["mentee_first"]))
    else:
        text = ("La mia produzione scientifica comprende \\textbf{%d articoli su riviste internazionali peer-reviewed}, %d altri articoli peer-reviewed, "
                "%d libri o capitoli di libro, %d contributi completi in atti di convegno, %d dataset ad accesso aperto e %d presentazioni selezionate. "
                "L'elenco completo è in fondo a questo CV."
                % (c["journal"], c["other"], c["book"], c["proceedings"], c["dataset"], c["presentation"]))
        authors = ("Tra articoli, libri e atti di convegno, sono primo autore di %d pubblicazioni e ultimo autore di %d. "
                   "Inoltre, %d includono almeno un coautore che era sotto la mia supervisione al momento della pubblicazione (assegnista, dottorando o studente magistrale), "
                   "e in %d di queste il coautore supervisionato è primo autore." % (a["first"], a["last"], a["with_mentee"], a["mentee_first"]))
    return "{\\normalfont %s\\par\\medskip\\noindent %s}\n%s" % (text, authors, citations_block(lang))


def citations_block(lang):
    """Chart of citations per year from content/citations.yaml (written by tools/citations.py)."""
    path = CONTENT / "citations.yaml"
    data = read_yaml(path) if path.exists() else {}
    styles = {"scopus": ("Scopus", "Sepia", "*"), "openalex": ("OpenAlex", "teal", "square*"), "scholar": ("Google Scholar", "gray", "triangle*")}
    srcs = [k for k in styles if (data.get(k) or {}).get("total")]
    if not srcs:
        return ""
    first = int(data.get("from_year") or 0)
    this_year = datetime.date.today().year
    upd = str(data.get("updated", ""))
    en = lang == "en"
    head = ("\\textbf{Citations per year} (updated %s)" if en else "\\textbf{Citazioni per anno} (aggiornate al %s)") % upd
    plots, legend = [], []
    for k in srcs:
        name, col, mark = styles[k]
        by = {int(y): int(n) for y, n in (data[k].get("by_year") or {}).items() if int(y) >= first}
        pts = " ".join("(%d,%d)" % (y, n) for y, n in sorted(by.items()))
        part = (" (%s)" % ("partial year" if en else "anno in corso")) if by and max(by) == this_year else ""
        if pts:
            plots.append("\\addplot[color=%s, thick, mark=%s, mark size=1.4pt] coordinates {%s};" % (col, mark, pts))
            legend.append("%s: %s %s, h-index %s" % (name, "{:,}".format(int(data[k]["total"])).replace(",", "," if en else "."),
                                                      "total" if en else "totali", data[k].get("h_index", "--")))
    if not plots:
        return ""
    note = ("Last year shown is the current, incomplete year." if en else "L'ultimo anno è quello in corso, ancora parziale.")
    return ("\\medskip\n\\begin{center}\n{\\normalfont %s}\\par\\smallskip\n"
            "\\begin{tikzpicture}\n\\begin{axis}[width=0.95\\textwidth, height=6.5cm, font=\\footnotesize, ymin=0, xtick distance=2,"
            " x tick label style={/pgf/number format/1000 sep=}, y tick label style={/pgf/number format/1000 sep=},"
            " grid=major, grid style={gray!20}, axis lines=left, legend style={at={(0.02,0.98)}, anchor=north west, draw=none, fill=white, fill opacity=0.8, font=\\footnotesize}, legend cell align=left]\n"
            "%s\n\\legend{%s}\n\\end{axis}\n\\end{tikzpicture}\\par\n{\\scriptsize\\normalfont %s}\n\\end{center}\n"
            % (head, "\n".join(plots), ",".join("{%s}" % l for l in legend), note))


# --------------------------------------------------------------------------- rendering

def fill(text, state, sec=None):
    def rep(m):
        kind, arg = m[1], m[2]
        if kind == "count" and not arg:
            return str(len(sec.get("entries") or []))
        if kind == "count":
            return str(len(next(s for s in state["sections"] if s["_key"] == arg).get("entries") or []))
        if kind == "pubs":
            return str(pub_stats(state)[0][arg])
        if kind == "date":
            e = next(e for s in state["sections"] for e in (s.get("entries") or []) if e.get("id") == arg)
            return date_label(e.get("when"))
        raise CVError("Unknown placeholder " + m[0])
    return re.sub(r"\{\{(\w+)(?::([\w-]+))?\}\}", rep, text)


def T(value, lang, state, sec=None):
    return tex(fill(pick(value, lang), state, sec))


def description(items, lang, state):
    lines = []
    for it in items or []:
        label = pick(it.get("label"), lang)
        lines.append("  \\item " + ("[" + tex(label) + "] " if label else "") + T(it.get("text"), lang, state))
    return "{\\footnotesize\n\\begin{description}\n" + "\n".join(lines) + "\n\\end{description}}\n" if lines else ""


def render_long(state, lang):
    p = state["profile"]
    out = ["\\begin{center}",
           "{\\fontsize{36}{36}\\selectfont\\interthin %s \\interheavy %s} \\\\ \\bigskip" % (esc(p["first_name"]), esc(p["last_name"])),
           "{\\fontsize{14}{14}\\selectfont\\interthin %s}\\\\ \\bigskip" % ("Curriculum Vitae - English version" if lang == "en" else "Curriculum Vitae - Versione Italiana"),
           "{\\color{icnclr}\\faEnvelope[regular]} \\href{mailto:%s}{%s}" % (p["email"], esc(p["email"])),
           ]
    if p.get("social"):  # same links as the short CV, one row under the email
        fa5 = {"youtube-play": "youtube", "twitter-square": "twitter-square", "facebook-official": "facebook-square"}
        icon = lambda name: "\\fa" + "".join(w.capitalize() for w in fa5.get(name, name).split("-"))  # noqa: E731
        out.append("\\\\[0.4em]{\\footnotesize " + "\\hspace{1em plus 0.5em} ".join(
            "\\mbox{{\\color{icnclr}%s} \\href{%s}{%s}}" % (icon(x["icon"]), x["url"].replace("%", "\\%").replace("#", "\\#"), esc(x["text"]))
            for x in p["social"]) + "}")
    out += ["\\end{center}", ""]
    first = True
    for sec in state["sections"]:
        if sec.get("new_page") and not first:
            out.append("\\newpage")
        first = False
        if sec.get("show") == "publication-list":
            out.append(publication_list(sec, lang, state))
            continue
        out.append("\\section{%s}" % T(sec["title"], lang, state))
        if sec.get("intro"):
            spaced = sec.get("entries") and not sec.get("compact")
            out.append("{\\normalfont %s}\\\\" % T(sec["intro"], lang, state, sec) + ("\n\\bigskip" if spaced else ""))
        if sec.get("show") == "publication-stats":
            out.append(publication_stats_block(state, lang))
        if sec.get("figure"):
            out.append("\\begin{figure}[h]\n\\centering\n\\includegraphics[width=\\textwidth]{%s}\n\\end{figure}" % pick(sec["figure"], lang))
        for lst in sec.get("lists") or []:
            if lst.get("title"):
                out.append("{\\normalfont\n\\subsection{%s}}" % T(lst["title"], lang, state))
            out.append(description(lst.get("items"), lang, state))
        level = "subsubsection" if sec.get("compact") else "subsection"
        gap = "\\smallskip" if sec.get("compact") else "\\bigskip"
        for e in sec.get("entries") or []:
            sub = pick(e.get("subtitle"), lang)
            label = date_label(e.get("when"), lang)
            out.append("\\%s{%s%s%s}" % (level, T(e["title"], lang, state),
                                         " $|$ {\\normalfont\\textit{%s}}" % tex(sub) if sub else "",
                                         "\\hfill\\penalty50\\hspace*{0.3em}\\hspace*{\\fill}\\mbox{" + esc(label) + "}" if label else ""))
            if e.get("text"):
                out.append("{\\footnotesize %s}" % T(e["text"], lang, state))
            if e.get("details"):
                out.append(description(e["details"], lang, state).rstrip("\n"))
            out.append(gap + "\n")
    tpl = (LAYOUT / "long.tex").read_text(encoding="utf-8")
    return (tpl.replace("@@full_name@@", esc(p["first_name"] + " " + p["last_name"]))
               .replace("@@lang_code@@", "ENG" if lang == "en" else "ITA").replace("@@body@@", "\n".join(out)))


def publication_list(sec, lang, state):
    def heading(text):
        parts = re.split(r"\*\*(.+?)\*\*", text)
        return " ".join(("\\interheavy " if i % 2 else "\\interthin ") + esc(x.strip()) for i, x in enumerate(parts) if x.strip())
    out = ["\\begin{center}", "{\\fontsize{36}{36}\\selectfont %s} \\\\ \\bigskip" % heading(pick(sec.get("heading"), lang))]
    if pick(sec.get("subheading"), lang):
        out.append("{\\fontsize{14}{14}\\selectfont\\interthin %s}\\\\ \\bigskip" % T(sec["subheading"], lang, state))
    if sec.get("note"):
        out.append("{%s}" % T(sec["note"], lang, state))
    out += ["\\end{center}", "", "\\nocite{*}"]
    for g in sec.get("groups") or []:
        out.append("\\section{%s}\n\\printbibliography[keyword=cvcat-%s,heading=none]\n" % (T(g["title"], lang, state), g["type"]))
    return "\n".join(out)


def render_short(state):
    p, s = state["profile"], state["short"]
    entries = [e for sec in state["sections"] for e in (sec.get("entries") or [])]

    def tagged(tag):
        return sorted((e for e in entries if e.get("short") == tag), key=lambda e: sort_key(e.get("when")), reverse=True)

    def achievement(label, text):
        return "\\achievement{\\textbf{%s.} %s}" % (esc(label), text)

    def jobs(tag):
        return "\n".join("\\job{%s}{%s}{%s}{}" % (esc(date_label(e.get("when"), short=True)), T(e["title"], "en", state), T(e.get("subtitle"), "en", state))
                         for e in tagged(tag))

    def achievements(tag):
        return "\n".join(achievement(date_label(e.get("when"), short=True), T(e.get("subtitle"), "en", state) + ", " + T(e["title"], "en", state))
                         for e in tagged(tag))
    def current_roles():
        by_id = {e["id"]: e for e in entries if e.get("id")}
        return "\n".join("\\job{%s}{%s}{%s}{}" % (esc(date_label(by_id[i].get("when"), short=True)), T(by_id[i]["title"], "en", state), T(by_id[i].get("subtitle"), "en", state))
                         for i in s.get("current_roles") or [])

    cats, _, _ = pub_stats(state)
    contact = ["\\email{%s}" % p["email"], "\\location{%s}" % esc(p["address"])]
    if p.get("homepage"):
        contact.append("\\homepage{%s}{%s}" % (esc(p["homepage"]), p["homepage"]))
    if p.get("github"):
        contact.append("\\github{%s}{https://github.com/%s}" % (esc(p["github"]), p["github"]))
    if p.get("orcid"):
        contact.append("\\orcid{%s}{https://orcid.org/%s}" % (p["orcid"], p["orcid"]))
    icon = lambda name: "\\fa" + "".join(w.capitalize() for w in name.split("-"))  # noqa: E731
    social = "\\\\\n".join("%s \\hspace{0.5em} \\href{%s}{%s}" % (icon(x["icon"]), x["url"].replace("%", "\\%").replace("#", "\\#"), esc(x["text"]))
                           for x in p.get("social") or [])
    od = s.get("open_data") or {}
    open_data = "{\\small %s}\\\\\n" % T(od.get("intro", ""), "en", state) + "\\\\\n".join(
        "\\faExternalLink \\hspace{0.5em} \\href{%s}{%s}" % (x["url"].replace("%", "\\%").replace("#", "\\#"), esc(x["text"])) for x in od.get("links") or [])
    values = {
        "profile.full_name": esc(p["first_name"] + " " + p["last_name"]),
        "tagline": T(s.get("tagline", ""), "en", state), "about": T(s.get("about", ""), "en", state),
        "contact": "\n".join(contact), "social": social,
        "visiting": "\n".join(achievement(str(x["label"]), T(x["text"], "en", state)) for x in s.get("visiting") or []),
        "teaching": T(s.get("teaching", ""), "en", state), "mentoring": T(s.get("mentoring", ""), "en", state),
        "research": T(s.get("research", ""), "en", state), "open_data": open_data, "funding": T(s.get("funding", ""), "en", state),
        "conferences": "\n".join(achievement(str(x["label"]), T(x["text"], "en", state)) for x in s.get("conferences") or []),
        "short.current": current_roles(),
        "short.work": jobs("work"), "short.education": jobs("education"), "short.honorary": achievements("honorary"),
        "short.service": achievements("service"), "short.editorial": achievements("editorial"),
        "short.publications": "{\\small I published \\textbf{%d journal articles}, \\textbf{%d other peer-reviewed articles}, and \\textbf{%d books or book chapters}.}"
                              % (cats["journal"], cats["other"], cats["book"]),
    }
    tpl = (LAYOUT / "short.tex").read_text(encoding="utf-8")
    return re.sub(r"@@([\w.:-]+)@@", lambda m: values[m[1]], tpl)


# --------------------------------------------------------------------------- build

def refresh_maps(state, force=False):
    """Redraw infographics whose `map:` data is newer than their PDFs (needs matplotlib)."""
    for sec in state["sections"]:
        if not sec.get("map"):
            continue
        outputs = sec["figure"] if isinstance(sec.get("figure"), dict) else {"en": sec["figure"], "it": sec["figure"]}
        sources = [sec["_file"], ROOT / "tools" / "research_map.py"]
        newest = max(f.stat().st_mtime for f in sources)
        stale = [n for n in outputs.values() if not (LAYOUT / n).exists() or (LAYOUT / n).stat().st_mtime < newest]
        if not (force or stale):
            continue
        try:
            import research_map
        except ImportError:
            if force or any(not (LAYOUT / n).exists() for n in outputs.values()):
                raise CVError("Drawing the research map needs matplotlib:  python3 -m pip install matplotlib")
            print("Note: %s changed but matplotlib is missing, so the map PDF was not redrawn "
                  "(python3 -m pip install matplotlib)." % sec["_file"].name)
            continue
        research_map.render(sec["map"], LAYOUT, outputs)


def generate(state, targets):
    for target in targets:
        d = BUILD / target
        d.mkdir(parents=True, exist_ok=True)
        for f in LAYOUT.iterdir():
            if f.suffix in (".cls", ".jpg", ".png", ".pdf"):
                shutil.copyfile(f, d / f.name)
        if target == "short":
            src = render_short(state)
            chosen = set(state["short"].get("selected_publications") or [])
            (d / "selected-publications.bib").write_text(marked_bib([p for p in state["pubs"] if p.key in chosen], state["profile"]), encoding="utf-8")
        else:
            src = render_long(state, target[-2:])
            (d / "publications.bib").write_text(marked_bib(state["pubs"], state["profile"]), encoding="utf-8")
        (d / "cv.tex").write_text(src, encoding="utf-8")


def build(state, targets):
    missing = sorted({t for t in ["latexmk", "biber"] + [TARGETS[x][0] for x in targets] if not shutil.which(t)})
    if missing:
        raise CVError("Missing TeX tools: " + ", ".join(missing))
    generate(state, targets)
    OUTPUT.mkdir(exist_ok=True)
    for target in targets:
        d = BUILD / target
        engine, name = TARGETS[target]
        print("Building %s ..." % name, flush=True)
        cmd = ["latexmk", "-xelatex" if engine == "xelatex" else "-pdf", "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", "cv.tex"]
        with (d / "build.log").open("w") as log:
            r = subprocess.run(cmd, cwd=d, stdout=log, stderr=subprocess.STDOUT)
        if r.returncode:
            # a crashed biber run can leave stale files; retry once from scratch
            for f in d.glob("cv.*"):
                if f.suffix not in (".tex",):
                    f.unlink()
            with (d / "build.log").open("a") as log:
                r = subprocess.run(cmd, cwd=d, stdout=log, stderr=subprocess.STDOUT)
        if r.returncode:
            errs = [l for l in (d / "cv.log").read_text(errors="replace").splitlines() if l.startswith("!") or ".tex:" in l][:10] if (d / "cv.log").exists() else []
            if not errs:  # no TeX error line (e.g. biber or a missing font): show the end of the build log
                errs = (d / "build.log").read_text(errors="replace").splitlines()[-40:]
            raise CVError("LaTeX failed for %s:\n%s\nFull log: %s" % (target, "\n".join(errs), d / "build.log"))
        shutil.copyfile(d / "cv.pdf", OUTPUT / name)
        print("  -> output/" + name)


# --------------------------------------------------------------------------- adding things

def ask(prompt, default=None, required=False):
    while True:
        v = input(prompt + (" [%s]" % default if default else "") + ": ").strip()
        if not v and default is not None:
            return default
        if v or not required:
            return v
        print("  (required)")


def yq(s):
    return yaml.safe_dump(s, allow_unicode=True, width=10 ** 6).strip().removesuffix("...").strip()


def bilingual_yaml(key, en, it, indent):
    pad = " " * indent
    if not it or it == en:
        return "%s%s: %s\n" % (pad, key, yq(en))
    return "%s%s:\n%s  en: %s\n%s  it: %s\n" % (pad, key, pad, yq(en), pad, yq(it))


def add(state):
    secs = [s for s in state["sections"] if s.get("entries") or s.get("lists")]
    print("Where does the new item go?")
    for i, s in enumerate(secs, 1):
        kind = "entry" if s.get("entries") else "list item"
        print("  %2d. %s  (%s)" % (i, pick(s["title"], "en"), kind))
    sec = secs[int(ask("Number", required=True)) - 1]
    path = sec["_file"]
    text = path.read_text(encoding="utf-8")
    if sec.get("entries"):
        ex = sec["entries"][0]
        print("Example from this section: %s | %s | %s" % (pick(ex.get("title"), "en"), pick(ex.get("subtitle"), "en"), ex.get("when", "")))
        title = ask("Title (bold part, e.g. institution or person)", required=True)
        sub_en = ask("Subtitle in English (italic part, e.g. role)")
        sub_it = ask("Subtitle in Italian (Enter = same)") if sub_en else ""
        while True:
            when = ask("Date (2025-03 | 2025 | '2025-03 to present' | 'since 2025' | 'MSc 2025', Enter = none)")
            try:
                parse_when(when)
                break
            except CVError as e:
                print("  ", e)
        text_en = ask("Description in English (Enter = none)")
        text_it = ask("Description in Italian (Enter = same as English)") if text_en else ""
        short = ask("Also in the short CV? (%s, Enter = no)" % "/".join(SHORT_TAGS))
        block = "\n  - title: %s\n" % yq(title)
        if sub_en:
            block += bilingual_yaml("subtitle", sub_en, sub_it, 4)
        if when:
            block += "    when: %s\n" % yq(when)
        if text_en:
            block += bilingual_yaml("text", text_en, text_it, 4)
        if short in SHORT_TAGS:
            block += "    short: %s\n" % short
        anchor = re.search(r"^entries:[ \t]*\n", text, re.M)
    else:
        lists = sec["lists"]
        li = 0
        if len(lists) > 1:
            for i, l in enumerate(lists, 1):
                print("  %d. %s" % (i, pick(l.get("title"), "en")))
            li = int(ask("Which list", required=True)) - 1
        label = ask("Label (usually the year)", required=True)
        t_en = ask("Text in English", required=True)
        t_it = ask("Text in Italian (Enter = same)")
        block = "      - label: %s\n" % yq(label) + bilingual_yaml("text", t_en, t_it, 8)
        anchors = list(re.finditer(r"^  (?:- |  )items:[ \t]*\n", text, re.M))
        anchor = anchors[li] if li < len(anchors) else None
    if not anchor:
        raise CVError("Could not find where to insert in %s; please add it by hand." % path.name)
    new = text[:anchor.end()] + block + text[anchor.end():]
    path.write_text(new, encoding="utf-8")
    check(load_all())
    print("Added to %s (at the top). Run ./cv build to update the PDFs." % path.relative_to(ROOT))


def add_pub(state, file):
    incoming = loads(Path(file).read_text(encoding="utf-8", errors="replace"), export_mode=True)
    have_doi = {normalize_doi(p.fields["doi"]) for p in state["pubs"] if p.fields.get("doi")}
    have_title = {normalized(p.fields.get("title", "")) for p in state["pubs"]}
    keys = {p.key for p in state["pubs"]}
    added, skipped = [], []
    for e in incoming:
        doi = normalize_doi(e.fields.get("doi", "")) if e.fields.get("doi") else None
        if (doi and doi in have_doi) or normalized(e.fields.get("title", "")) in have_title:
            skipped.append(e.key)
            continue
        fs = {k: v for k, v in e.fields.items() if k.lower() not in {"abstract", "keywords", "file", "note", "affiliations", "author_keywords",
                                                                       "correspondence_address", "references", "funding_details", "funding_text",
                                                                       "art_number", "source", "publication_stage", "language", "abbrev_source_title",
                                                                       "coden", "issn", "isbn", "pubmed_id", "type", "document_type"}}
        key = e.key
        while key in keys:
            key += "a"
        keys.add(key)
        new = Entry(e.kind, key, fs)
        if e.kind.lower() not in BIBTYPE and "cvtype" not in fs:
            fs["cvtype"] = "journal"
            print("  %s: unknown type @%s, set cvtype = {journal}; please check." % (key, e.kind))
        added.append(new)
        if doi:
            have_doi.add(doi)
        have_title.add(normalized(fs.get("title", "")))
    if added:
        with (CONTENT / "publications.bib").open("a", encoding="utf-8") as f:
            f.write("\n" + dumps(added))
    for e in added:
        print("  added   %s (%s, %s): %s" % (e.key, cvtype(e), e.fields.get("year"), e.fields.get("title", "")[:70]))
    print("Added %d, skipped %d already present." % (len(added), len(skipped)))
    if added:
        print("If a supervised person (not in always_underline) is an author, add  mentees = {Surname}  to that entry.")


def main(argv):
    cmd = argv[0] if argv else "help"
    try:
        if cmd in ("help", "-h", "--help"):
            print(__doc__)
            return 0
        state = load_all()
        if cmd == "check":
            check(state)
            c, _, _ = pub_stats(state)
            print("OK: %d sections, %d entries, %d publications." % (len(state["sections"]), sum(len(s.get("entries") or []) for s in state["sections"]), sum(c.values())))
        elif cmd == "build":
            check(state)
            which = argv[1:] or list(TARGETS)
            for w in which:
                if w not in TARGETS:
                    raise CVError("Unknown CV '%s'. Choose from: %s" % (w, ", ".join(TARGETS)))
            if any(w.startswith("long") for w in which):
                refresh_maps(state)
            build(state, which)
            import website
            website.build_site(state)
        elif cmd == "website":
            check(state)
            import website
            website.build_site(state)
        elif cmd == "tex":
            check(state)
            generate(state, argv[1:] or list(TARGETS))
            print("LaTeX written to build/ (not compiled).")
        elif cmd == "map":
            check(state)
            refresh_maps(state, force=True)
        elif cmd == "add":
            check(state)
            add(state)
        elif cmd == "add-pub":
            if len(argv) < 2:
                raise CVError("Usage: ./cv add-pub FILE.bib")
            add_pub(state, argv[1])
            check(load_all())
        else:
            print(__doc__)
            return 1
    except CVError as e:
        print("Problem:\n" + str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
