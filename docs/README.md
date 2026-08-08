# alessiorovere.github.io — Academic website

Personal academic website for Alessio Rovere, built with [Academic Pages](https://github.com/academicpages/academicpages.github.io) (a Jekyll theme forked from [Minimal Mistakes](https://mmistakes.github.io/minimal-mistakes/)) and hosted on GitHub Pages.

## Structure

- `_config.yml` — site-wide settings (title, bio, social/academic links, navigation behavior)
- `_data/navigation.yml` — top navigation menu
- `_pages/about.md` — homepage bio
- `_pages/cv.md` — full curriculum vitae (education, positions, service, funding, mentoring, metrics, etc.)
- `_publications/` — one Markdown file per publication (generated from `sample.bib`; see `Resume_AR/` for the LaTeX CV and BibTeX source)
- `_talks/` — invited seminars and talks
- `_teaching/` — courses taught
- `files/` — downloadable PDFs (full CV in English and Italian)
- `images/cv/` — bibliometric charts shown on the CV page

## Local preview

```bash
bundle install
bundle exec jekyll serve
```

Then open `http://localhost:4000/Resume/`.

## Updating content

- Edit `_pages/cv.md` directly for CV sections (education, positions, service, funding, etc.)
- Add/edit files in `_publications/`, `_talks/`, `_teaching/` for those sections — each is a Markdown file with YAML front matter (title, date, venue, etc.)
- Replace `images/profile.jpg` with a real headshot at any time
- To regenerate `_publications/` from an updated BibTeX file, see the conversion script noted in the project history (parses BibTeX with `bibtexparser` + `pylatexenc`, one Markdown file per entry)

## Publishing

This repo is configured as a **project page** (`Alerovere/Resume`), so GitHub Pages will serve it at `https://alerovere.github.io/Resume/`. In the repo's Settings → Pages, set the source to the branch you deploy from (e.g. `main`), and GitHub will build the site automatically with `github-pages` gem (no custom CI needed).
