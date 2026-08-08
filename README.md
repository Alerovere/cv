# Resume

LaTeX resume + python scripts for publications stats (`Resume_AR/`), plus a short resume variant (`Short_resume/`).

## Website

`docs/` contains an academic personal website (Jekyll, [al-folio](https://github.com/alshedivat/al-folio) theme) built from the CV and publications in `Resume_AR/`, published via GitHub Pages at **https://alerovere.github.io/Resume/**.

Deployment runs through `.github/workflows/deploy.yml` (builds `docs/` and pushes the compiled site to the `gh-pages` branch — this theme needs a real build step, unlike a plain static docs folder). After the first push, go to repo Settings → Pages → Source: "Deploy from a branch" → Branch: `gh-pages`, folder: `/ (root)`. See `docs/README.md` for how to edit content (CV, publications, teaching, news).
