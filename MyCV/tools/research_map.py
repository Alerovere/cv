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
from matplotlib.patches import Circle, Rectangle, Wedge  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INK, MUTED, LAND, RULE = "#2b2b2b", "#7a7a7a", "#d8d4cc", "#c9c4ba"
ACCENT = "#5c1f0a"  # close to the CV's Sepia headings
LAT_MIN, LAT_MAX, LON_MIN, LON_MAX = -58, 75, -180, 180
STEP = 1.6  # degrees between map dots

WORDS = {
    "en": {"regions": "field regions", "continents": "continents", "themes": "research themes"},
    "it": {"regions": "aree di studio", "continents": "continenti", "themes": "temi di ricerca"},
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


def dot_grid(paths, lon0, lon1, lat0, lat1, step):
    lons = np.arange(lon0 + step / 2, lon1, step)
    lats = np.arange(lat0 + step / 2, lat1, step)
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


def fit(fig, txt, room):
    """Shrink a label until it fits in `room` inches (keeps long Italian text inside its column)."""
    renderer = fig.canvas.get_renderer()
    while txt.get_window_extent(renderer).width / fig.dpi > room and txt.get_fontsize() > 4.8:
        txt.set_fontsize(txt.get_fontsize() - 0.1)


def inside(site, box):
    return bool(box) and box["lon"][0] <= site["lon"] <= box["lon"][1] and box["lat"][0] <= site["lat"] <= box["lat"][1]


def dotted_land(ax, dots, size):
    ax.scatter(dots[:, 0], dots[:, 1], s=size, color=LAND, lw=0, zorder=1)


def draw(data, lang, paths, out):
    W = WORDS[lang]
    themes, box = data["themes"], data.get("inset")
    sites = sorted(data["sites"], key=lambda s: s["lon"])
    colors = lambda s: [themes[t]["color"] for t in s["themes"]]  # noqa: E731
    width = 6.3
    map_h = width * (LAT_MAX - LAT_MIN) / (LON_MAX - LON_MIN + 14)
    stat_h, gap = 0.72, 0.12
    cols = 3
    per = -(-len(sites) // cols)
    legend_rows = -(-len(themes) // cols)
    leg_row = 0.36 if any(t.get("def") for t in themes.values()) else 0.2
    chip_h = leg_row * legend_rows + 0.12
    row = 0.29
    list_h = per * row + 0.14
    height = stat_h + gap + map_h + gap + chip_h + list_h
    fig = plt.figure(figsize=(width, height))
    ax0 = fig.add_axes([0, 0, 1, 1]); ax0.axis("off")
    inch = fig.dpi_scale_trans  # isotropic coordinates in inches, origin bottom-left
    ytop = height

    # ---- headline numbers
    stats = [(len(themes), W["themes"]), (len({s["region"] for s in sites}), W["continents"]),
             (len(sites), W["regions"])]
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
    dotted_land(ax, dot_grid(paths, LON_MIN, LON_MAX, LAT_MIN, LAT_MAX, STEP), 2.1)
    for i, s in enumerate(sites, 1):
        if not inside(s, box):
            disc(ax, s["lon"], s["lat"], 3.7, colors(s), i, 6.2, ax.transData, halo=True)

    # ---- enlarged inset (e.g. the Mediterranean) in the empty south-east Pacific
    if box and any(inside(s, box) for s in sites):
        (x0, x1), (y0, y1) = box["lon"], box["lat"]
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=ACCENT, lw=0.7, zorder=3))
        left, w_deg = -178, 88  # free ocean between the date line and South America
        h_deg = w_deg * (y1 - y0) / (x1 - x0)
        top = -26
        bottom = top - h_deg
        ins = ax.inset_axes([left, bottom, w_deg, top - bottom], transform=ax.transData)
        ins.set_xlim(x0, x1); ins.set_ylim(y0, y1); ins.set_aspect("equal")
        ins.set_xticks([]); ins.set_yticks([])
        for sp in ins.spines.values():
            sp.set_color(ACCENT); sp.set_linewidth(0.7)
        dotted_land(ins, dot_grid(paths, x0, x1, y0, y1, 0.55), 1.3)
        ins.text(x0 + 0.5, y0 + 0.6, pick(box, lang).upper(), ha="left", va="bottom", fontsize=5.8,
                 color=ACCENT, fontweight="semibold")
        r = 3.7 * (x1 - x0) / w_deg  # same printed size as on the world map
        for i, s in enumerate(sites, 1):
            if inside(s, box):
                disc(ins, s["lon"], s["lat"], r, colors(s), i, 6.2, ins.transData, halo=True)
        ax.plot([x0, left + w_deg], [y0, top], color=ACCENT, lw=0.5, ls=(0, (2, 2)), zorder=2)

    # ---- theme legend, on a grid aligned with the list below
    colw = width / cols
    y_leg = y_map - gap - 0.12
    for k, (key, t) in enumerate(themes.items()):
        c, r = k % cols, k // cols
        x, y = c * colw + 0.08, y_leg - r * leg_row
        disc(ax0, x, y, 0.06, [t["color"]], None, 0, inch)
        lab = ax0.text(x + 0.14, y, pick(t, lang), ha="left", va="center_baseline", fontsize=7.2,
                       color=INK, fontweight="semibold", transform=inch)
        fit(fig, lab, colw - 0.26)
        if t.get("def"):
            words, lines = pick(t["def"], lang).split(), [""]
            for word in words:  # wrap onto at most two lines
                trial = (lines[-1] + " " + word).strip()
                probe = ax0.text(0, 0, trial, fontsize=5.9, transform=inch)
                too_wide = probe.get_window_extent(fig.canvas.get_renderer()).width / fig.dpi > colw - 0.26
                probe.remove()
                if too_wide and lines[-1]:
                    lines.append(word)
                else:
                    lines[-1] = trial
            ax0.text(x + 0.14, y - 0.075, "\n".join(lines[:2]), ha="left", va="top", fontsize=5.9,
                     color=MUTED, linespacing=1.15, transform=inch)
    y_rule = y_map - gap - chip_h - 0.02
    ax0.plot([0, width], [y_rule] * 2, color=RULE, lw=0.6, transform=inch)

    # ---- numbered list
    y0 = y_rule - 0.07
    for i, s in enumerate(sites):
        c, r = divmod(i, per)
        x, y = c * colw + 0.08, y0 - (r + 0.5) * row
        disc(ax0, x, y, 0.075, colors(s), i + 1, 5.6, inch)
        room = colw - 0.24
        fit(fig, ax0.text(x + 0.14, y + 0.052, pick(s["name"], lang), ha="left", va="center", fontsize=7.2,
                          fontweight="semibold", color=INK, transform=inch), room)
        fit(fig, ax0.text(x + 0.14, y - 0.062, pick(s, lang), ha="left", va="center", fontsize=6.3,
                          color=MUTED, transform=inch), room)
    fig.savefig(out, facecolor="white")
    plt.close(fig)


def render(data, layout, outputs):
    """data: the section's `map:` block; outputs: {lang: file name in layout/}."""
    set_font()
    paths = land_polygons(Path(layout) / "land-110m.geojson")
    for lang, name in outputs.items():
        draw(data, lang, paths, Path(layout) / name)
        print("Research map written: layout/" + name)


def main(argv):
    section = Path(argv[1]) if len(argv) > 1 else ROOT / "content/sections/21-research-map.yaml"
    sec = yaml.safe_load(section.read_text(encoding="utf-8"))
    fig = sec.get("figure")
    outputs = fig if isinstance(fig, dict) else {"en": "research-map-en.pdf", "it": "research-map-it.pdf"}
    render(sec["map"], ROOT / "layout", outputs)


if __name__ == "__main__":
    main(sys.argv)
