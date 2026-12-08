#!/usr/bin/env python3
"""Draw the research-areas infographic of the long CV (one PDF per language).

Reads the `map:` block of content/sections/21-research-map.yaml and the land shapes in
layout/land-110m.geojson (Natural Earth, public domain); writes the PDFs named under `figure:`
in that file (layout/research-map-en.pdf and layout/research-map-it.pdf).
`./cv build` redraws them automatically when the yaml changes and matplotlib is installed
(python3 -m pip install matplotlib); `./cv map` redraws them on demand.
"""
import json
import sys
from pathlib import Path

import yaml
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import Circle, Wedge  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INK, MUTED, LAND, RULE = "#2b2b2b", "#7a7a7a", "#d8d4cc", "#c9c4ba"
ACCENT = "#5c1f0a"  # close to the CV's Sepia headings
LAT_MIN, LAT_MAX, LON_MIN, LON_MAX = -57, 75, -180, 180
STEP = 1.6  # degrees between map dots

WORDS = {
    "en": {"regions": "field regions", "continents": "continents", "themes": "research themes",
           "led": "expeditions led", "fieldwork": "Fieldwork sites"},
    "it": {"regions": "aree di studio", "continents": "continenti", "themes": "temi di ricerca",
           "led": "spedizioni guidate", "fieldwork": "Siti di lavoro di campo"},
}


def pick(v, lang):
    return v.get(lang, v.get("en")) if isinstance(v, dict) else v


def set_font():
    for fam in ["Inter", "Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"]:
        try:
            font_manager.findfont(fam, fallback_to_default=False)
            plt.rcParams["font.family"] = fam
            return
        except Exception:
            continue


def land_polygons(geojson):
    from matplotlib.path import Path as MPath
    paths = []
    for feat in json.loads(Path(geojson).read_text())["features"]:
        g = feat["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            paths.append(MPath(np.array(poly[0])))
    return paths


def dot_grid(paths):
    lons = np.arange(LON_MIN + STEP / 2, LON_MAX, STEP)
    lats = np.arange(LAT_MIN + STEP / 2, LAT_MAX, STEP)
    xx, yy = np.meshgrid(lons, lats)
    pts = np.column_stack([xx.ravel(), yy.ravel()])
    inside = np.zeros(len(pts), bool)
    for p in paths:
        ext = p.get_extents()
        cand = (pts[:, 0] >= ext.x0) & (pts[:, 0] <= ext.x1) & (pts[:, 1] >= ext.y0) & (pts[:, 1] <= ext.y1)
        if cand.any():
            inside[cand] |= p.contains_points(pts[cand], radius=0)
    return pts[inside]


def disc(ax, x, y, r, colors, number, size, transform, z=5, halo=False):
    """A filled circle split into one slice per theme, with a white number on top."""
    n = len(colors)
    if halo:
        ax.add_patch(Circle((x, y), r * 1.3, color="white", transform=transform, zorder=z - 1, lw=0))
    for i, c in enumerate(colors):
        if n == 1:
            ax.add_patch(Circle((x, y), r, color=c, transform=transform, zorder=z, lw=0))
        else:
            ax.add_patch(Wedge((x, y), r, 90 + i * 360 / n, 90 + (i + 1) * 360 / n, color=c,
                               transform=transform, zorder=z, lw=0))
    if number is not None:
        ax.text(x, y, str(number), ha="center", va="center_baseline", color="white", fontsize=size,
                fontweight="bold", transform=transform, zorder=z + 1)


def draw(data, lang, dots, out):
    W = WORDS[lang]
    themes, sites = data["themes"], sorted(data["sites"], key=lambda s: s["lon"])
    width = 6.3
    map_w = width
    map_h = map_w * (LAT_MAX - LAT_MIN) / (LON_MAX - LON_MIN + 8)
    stat_h, chip_h, gap = 0.72, 0.36, 0.12
    cols = 3
    per = -(-len(sites) // cols)
    row = 0.31
    list_h = per * row + 0.14
    height = stat_h + gap + map_h + gap + chip_h + list_h
    fig = plt.figure(figsize=(width, height))
    ax0 = fig.add_axes([0, 0, 1, 1]); ax0.axis("off")
    inch = fig.dpi_scale_trans  # isotropic coordinates in inches, origin bottom-left
    ytop = height

    # ---- headline numbers
    stats = [(len(sites), W["regions"]), (len({s["region"] for s in sites}), W["continents"]),
             (len(themes), W["themes"])]
    if all(s.get("expeditions") for s in sites):  # shown only once every site has its count
        stats.append((sum(int(s["expeditions"]) for s in sites), W["led"]))
    for i, (num, label) in enumerate(stats):
        cx = width * (i + 0.5) / len(stats)
        ax0.text(cx, ytop - 0.30, str(num), ha="center", va="center", fontsize=24, fontweight="light",
                 color=ACCENT, transform=inch)
        ax0.text(cx, ytop - 0.62, label.upper(), ha="center", va="center", fontsize=6.3, color=MUTED,
                 fontweight="medium", transform=inch)
        if i:
            x = width * i / len(stats)
            ax0.plot([x, x], [ytop - 0.66, ytop - 0.08], color=RULE, lw=0.6, transform=inch)

    # ---- dotted world map
    y_map = ytop - stat_h - gap - map_h
    ax = fig.add_axes([0, y_map / height, 1, map_h / height])
    ax.set_xlim(LON_MIN - 7, LON_MAX + 7); ax.set_ylim(LAT_MIN, LAT_MAX); ax.set_aspect("equal"); ax.axis("off")
    for lat, ls in [(0, (0, (4, 3))), (23.44, (0, (1, 2.5))), (-23.44, (0, (1, 2.5)))]:
        ax.plot([LON_MIN, LON_MAX], [lat, lat], color=RULE, lw=0.5, ls=ls, zorder=0)
    ax.scatter(dots[:, 0], dots[:, 1], s=2.1, color=LAND, lw=0, zorder=1)
    for i, s in enumerate(sites, 1):
        disc(ax, s["lon"], s["lat"], 3.7, [themes[t]["color"] for t in s["themes"]], i, 6.2, ax.transData,
             halo=True)

    # ---- theme legend with counts, spread evenly across the width
    y_chip = y_map - gap - chip_h / 2
    items = []
    for key, t in themes.items():
        count = sum(key in s["themes"] for s in sites)
        lab = ax0.text(0, y_chip, pick(t, lang), ha="left", va="center_baseline", fontsize=7.4,
                       color=INK, fontweight="semibold", transform=inch)
        cnt = ax0.text(0, y_chip, str(count), ha="left", va="center_baseline", fontsize=7.4,
                       color=MUTED, transform=inch)
        items.append((t, lab, cnt))
    fig.canvas.draw()
    w = lambda txt: txt.get_window_extent().width / fig.dpi  # noqa: E731
    widths = [0.15 + w(lab) + 0.05 + w(cnt) for _, lab, cnt in items]
    spare = (width - 0.02 - sum(widths)) / max(len(items) - 1, 1)
    x = 0.01
    for (t, lab, cnt), iw in zip(items, widths):
        disc(ax0, x + 0.06, y_chip, 0.06, [t["color"]], None, 0, inch)
        lab.set_x(x + 0.15)
        cnt.set_x(x + 0.15 + w(lab) + 0.05)
        x += iw + spare
    ax0.plot([0, width], [y_chip - chip_h / 2 + 0.02] * 2, color=RULE, lw=0.6, transform=inch)

    # ---- numbered list
    y0 = y_chip - chip_h / 2 - 0.05
    colw = width / cols
    for i, s in enumerate(sites):
        c, r = divmod(i, per)
        x, y = c * colw + 0.08, y0 - (r + 0.5) * row
        disc(ax0, x, y, 0.075, [themes[t]["color"] for t in s["themes"]], i + 1, 5.6, inch)
        ax0.text(x + 0.14, y + 0.055, pick(s["name"], lang), ha="left", va="center", fontsize=7.3,
                 fontweight="semibold", color=INK, transform=inch)
        ax0.text(x + 0.14, y - 0.065, pick(s, lang), ha="left", va="center", fontsize=6.4, color=MUTED,
                 transform=inch)
    fig.savefig(out, facecolor="white")
    plt.close(fig)


def render(data, layout, outputs):
    """data: the section's `map:` block; outputs: {lang: file name in layout/}."""
    set_font()
    dots = dot_grid(land_polygons(Path(layout) / "land-110m.geojson"))
    for lang, name in outputs.items():
        draw(data, lang, dots, Path(layout) / name)
        print("Research map written: layout/" + name)


def main(argv):
    section = Path(argv[1]) if len(argv) > 1 else ROOT / "content/sections/21-research-map.yaml"
    sec = yaml.safe_load(section.read_text(encoding="utf-8"))
    fig = sec.get("figure")
    outputs = fig if isinstance(fig, dict) else {"en": "research-map-en.pdf", "it": "research-map-it.pdf"}
    render(sec["map"], ROOT / "layout", outputs)


if __name__ == "__main__":
    main(sys.argv)
