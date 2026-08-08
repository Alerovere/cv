# alessiorovere.github.io — Academic website

Personal academic website for Alessio Rovere, built with [al-folio](https://github.com/alshedivat/al-folio) (Jekyll, gem-based v1.x architecture) and deployed to GitHub Pages via GitHub Actions.

## Structure

- `_config.yml` — site-wide settings (title, keywords, `scholar` block for author-name highlighting, nav toggles). Contains a required `al_folio:` contract block near the top — do not remove those keys.
- `_data/socials.yml` — email, ORCID, Google Scholar, ResearchGate, GitHub, LinkedIn, CV download link
- `_data/cv.yml` — full CV data (education, positions, service, funding, mentoring, skills), rendered by `_pages/cv.md` (`cv_format: rendercv`)
- `_bibliography/papers.bib` — all 171 publications; rendered automatically on `_pages/publications.md` via jekyll-scholar. Author name "Rovere" is auto-highlighted per the `scholar.last_name`/`first_name` config.
- `_teachings/` — one file per course taught (see front matter fields: `title`, `year`, `course_id`, `description`, `instructor`, `term`, `location`)
- `_news/` — short announcements shown on the About page
- `_pages/about.md` — homepage bio and profile
- `assets/pdf/` — downloadable CV PDFs (English & Italian, generated from the LaTeX CV in `Resume_AR/`)

## Updating content

- **CV**: edit `_data/cv.yml` directly. Sections are free-form; each entry's fields determine how it renders (e.g. `institution/studyType` → education entry, `company/position` → experience entry, `title/awarder` → award entry).
- **Publications**: edit `_bibliography/papers.bib` (standard BibTeX). New entries appear automatically, grouped by year, most recent first.
- **Talks/courses**: add a file to `_teachings/` (only `layout: course`, `title`, `year`, `course_id` are required).
- **News**: add a file to `_news/` (see existing files for the inline-announcement format).

## Local preview

```bash
bundle install
npm ci
bundle exec jekyll serve
```

Then open `http://localhost:4000/Resume/`.

## Publishing

This repo is a **project page** (`Alerovere/Resume`), so the site is served at `https://alerovere.github.io/Resume/`.

Deployment is handled by `.github/workflows/deploy.yml` **at the repository root** (not inside `docs/`), which builds this `docs/` folder with Jekyll/Bundler and pushes the compiled site to the `gh-pages` branch. In the repo's Settings → Pages, set **Source: Deploy from a branch**, branch **`gh-pages`**, folder **`/ (root)`** — this branch is created automatically after the first successful Action run (check the **Actions** tab after your first push).

Note: unlike a plain "docs folder" GitHub Pages site, this theme requires the Actions workflow to build it (it uses several Ruby gems and Tailwind CSS that GitHub's built-in Jekyll processor doesn't support). If the Actions run fails, check the workflow log — the two most likely causes are a YAML formatting error in `_config.yml`/`_data/*.yml` or a malformed BibTeX entry in `_bibliography/papers.bib`.
