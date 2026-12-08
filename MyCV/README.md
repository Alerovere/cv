# Alessio Rovere – CV

Everything needed to produce the three CVs, from plain text files. **Istruzioni rapide in italiano: [COME-AGGIORNARE-IL-CV.md](COME-AGGIORNARE-IL-CV.md).**

| PDF | Made from |
| --- | --- |
| `output/Resume_full_ENG.pdf` | `content/sections/*.yaml` + `content/publications.bib` |
| `output/Resume_full_ITA.pdf` | the same files (Italian text) |
| `output/Resume_short_ENG.pdf` | `content/short-cv.yaml` + entries tagged `short:` + selected publications |

You never need to touch LaTeX. LaTeX is only the backend (`layout/`) that turns the text into PDFs.

## Everyday use

```sh
./cv build            # make all three PDFs in output/
./cv build short      # or just one: long-en, long-it, short
./cv add              # add a new entry (asks a few questions, writes it in the right file)
./cv add-pub new.bib  # add publications from a BibTeX export; ones already present are skipped
./cv check            # look for mistakes without building
./cv map              # redraw the research-areas infographic (after editing its sites)
```

## Adding things by hand

Open the section file in `content/sections/` (numbered in the order they appear in the CV) and copy an existing entry. Newest go on top.

```yaml
  - title: Università Ca' Foscari Venezia     # bold part
    subtitle:                                 # italic part after the |
      en: Vice-Rector for Communication
      it: Prorettore alla Comunicazione
    when: 2026-10 to present                  # 2026-10 | 2026 | since 2022 | 2010-10 to 2016-12 | MSc 2025
    text:                                      # optional description
      en: I coordinate the university's **communication** strategy.
      it: Coordino la strategia di **comunicazione** dell'ateneo.
    short: service                            # optional: also show in the short CV
```

* Any text can be one line (same in both languages) or split into `en:` / `it:`.
* Formatting: `**bold**`, `*italic*`, `__underline__`, `[text](https://link)`. A new line inside a `|-` block is a line break.
* Special characters (`& % _ € ~ $`) just work.
* Optional `details:` adds a labelled list under an entry (see the postdocs and PhD students files).
* Simple lists (talks, media, committees) only need `label` and `text`.
* `short:` can be `work`, `education`, `honorary`, `service` or `editorial`. The short CV lists them newest first.
* Counts like "I mentored 9 postdocs" are automatic (`{{count}}` in a section intro, `{{count:postdocs}}` anywhere, `{{pubs:journal}}` for publication totals).
* To hide a section, rename its file to end in `.off`. To move a section, change the number in its file name.

## Publications

`content/publications.bib` holds every output. To add one, paste its BibTeX (from the journal, Zotero, Scopus…) or run `./cv add-pub file.bib`.

* The type decides where it appears: `@article` journal, `@periodical` other peer-reviewed, `@book`/`@incollection` book, `@inproceedings` proceedings, `@dataset` dataset, `@misc` presentation. Override with `cvtype = {other}` if needed.
* Your name is bold automatically. The people listed under `always_underline` in `content/profile.yaml` are underlined in every manuscript automatically.
* To underline anyone else who was supervised at the time, add `mentees = {Surname}` (or `{Surname; Other, Given}`) to that entry.
* Titles print exactly as written in the .bib file.
* Publications in the short CV are listed under `selected_publications` in `content/short-cv.yaml`.

## Other files

* `content/profile.yaml` – name, contacts, social links, underline rules.
* `content/short-cv.yaml` – the short CV's paragraphs (about, teaching, funding…).
* `layout/` – LaTeX layouts, class file, portrait and maps (`field-data.key` is the editable Keynote source of the map). Only for changing the look.
* Research-areas infographic (long CV): the sites, themes and colours are in the `map:` block at the bottom of
  `content/sections/21-research-map.yaml`. `./cv build` redraws `layout/research-map-en.pdf` / `-it.pdf` when that
  block changes (needs `python3 -m pip install matplotlib`); `./cv map` redraws them on demand.
* `tools/` – the build script (Python 3.9+, needs `pyyaml`: `python3 -m pip install pyyaml`).

Requirements: a TeX distribution (MacTeX / TeX Live) with `latexmk`, `pdflatex`, `xelatex` and `biber`.

## Citations (updated automatically every month)

The "Scientific production" section shows a table of citations per year from Scopus and Google Scholar,
read from `content/citations.yaml`. That file is written by `tools/citations.py`, which the GitHub
Action `.github/workflows/update-citations.yml` (at the repository root) runs on the 1st of each month.
When the numbers change, the Action rebuilds the PDFs and commits them.

Setup, once:
1. In `content/profile.yaml` fill `scopus_id` and `scholar_id`.
2. On GitHub, Settings > Secrets and variables > Actions, add `SCOPUS_API_KEY`
   (free key from https://dev.elsevier.com). Optional: `SERPAPI_KEY`, used for Google Scholar
   only if Scholar blocks the direct request.
3. Actions tab > "Update citations" > "Run workflow" to test it right away.

To update by hand: `SCOPUS_API_KEY=... python3 tools/citations.py && ./cv build`.
If a source fails, its previous numbers are kept. Change `from_year` in `citations.yaml` to choose the first year shown.

## Website (GitHub Pages)

`./cv build` also rebuilds the personal website in `docs/` (at the repository root), from the same files:
section YAMLs, `profile.yaml`, `short-cv.yaml`, `citations.yaml`, `publications.bib` and the PDFs in `output/`.
To rebuild only the site: `./cv website`. Preview it by opening `docs/index.html` in a browser.

* Which section goes on which page is set in `PAGES` at the top of `tools/website.py`.
  A new section file you add appears on the "CV" page automatically.
* Colours and fonts: `tools/website/style.css`.
* The research map is drawn from the `map:` block in `content/sections/21-research-map.yaml`.
* Publishing, once: on GitHub, Settings > Pages > Build and deployment > Source "Deploy from a branch",
  Branch `main`, folder `/docs`. The site is then at https://alerovere.github.io/Resume/.
  After that, every commit that includes `docs/` updates the site, and the monthly citations Action does it too.
