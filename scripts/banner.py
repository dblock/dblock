#!/usr/bin/env python3
"""Generate an animated SVG of the profile's contribution graph, with a green chomper eating it.

GitHub strips JavaScript from READMEs, so the animation is planned here ahead of time and baked into CSS keyframes: after
--idle seconds, a green cartoon monster with white teeth, drooling, crosses the contribution graph from left to right, chomping
and eating every square it passes. The squares come back column by column, then it comes back from the right and eats them
again from right to left, they come back once more, and the cycle loops. The header,
labels and legend stay put.
Viewers who prefer reduced motion see a still image.

The image draws the authenticated gh user's contribution graph as GitHub's profile page does, with the total of the
stars listed in README.md in place of its settings menu. Labels are SVG text in GitHub's font stack, sizes and colors,
so they render in the viewer's system font like the README around the image; their positions come from laying them out
in Chrome with that stack, so they match exactly on macOS.

Requires gh and, on macOS, Google Chrome.

Usage: python3 -I scripts/banner.py --theme light --out assets/banner-light.svg
         [--idle 0] [--seed 1] [--calendar calendar.json]
"""

import argparse
import datetime
import html
import json
import os
import random
import re
import subprocess
import tempfile

FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
README = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "README.md")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
QUERY = ("{ viewer { contributionsCollection { contributionCalendar { totalContributions "
         "weeks { contributionDays { date weekday contributionLevel } } } } } }")
WIDTH = 746  # px, GitHub's profile README column
SQUARE = 10  # px, contribution square size
PITCH = 13  # px from one square to the next
GRID_LEFT = 45  # px from the box's left edge
GRID_TOP = 34  # px from the box's top edge
BOX_BOTTOM = 36  # px from the grid's bottom edge to the box's
CHOMPER = 46  # px, the chomper's radius, a little taller than the graph
SPEED = 120  # px/s, how fast the chomper crosses the graph
CHOMP = 0.18  # seconds to open or close its mouth
COMEBACK = 0.05  # seconds between columns coming back
REST = 1.0  # seconds the restored graph rests before each meal
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
THEMES = {
    "light": {"text": "#000000", "muted": "#59636e", "link": "#0969da", "border": "#d1d9e0",
              "outline": "rgba(31,35,40,0.05)", "chomper_line": "#116329", "spot": "#4ac26b", "drool": "#7cc4f0", "levels": ["#eff2f5", "#aceebb", "#4ac26b", "#2da44e", "#116329"]},
    "dark": {"text": "#f0f6fc", "muted": "#9198a1", "link": "#4493f8", "border": "#3d444d",
             "outline": "rgba(240,246,252,0.05)", "chomper_line": "#033a16", "spot": "#56d364", "drool": "#a5d8ff", "levels": ["#151b23", "#033a16", "#196c2e", "#2ea043", "#56d364"]},
}

MEASURE = """<!doctype html><meta charset="utf-8"><body style="margin:0">%s<pre id="out"></pre><script>
const r = document.createRange(), runs = [];
for (const div of document.querySelectorAll("div")) {
  const node = div.lastChild, top = div.getBoundingClientRect().top, chars = [];
  const baseline = div.firstChild.getBoundingClientRect().top - top;
  let first = null;
  for (let i = 0; i < node.length; i++) {
    r.setStart(node, i); r.setEnd(node, i + 1);
    const b = r.getBoundingClientRect();
    if (first === null) first = b.top - top;
    chars.push([node.data[i], b.left, b.top - top - first + baseline, b.width]);
  }
  runs.push({chars, width: div.firstChild.parentNode.scrollWidth});
}
document.getElementById("out").textContent = "LAYOUT" + JSON.stringify(runs) + "END";
</script>"""


def measure(runs):
    """Lays out each (text, size, wrap width) run in Chrome with GitHub's font stack. Returns, per run, its characters
    as (char, left, baseline, width) relative to the run's origin and first baseline, and the run's width."""
    divs = "".join(
        '<div style="position:absolute;left:0;top:%dpx;font:%dpx/%dpx %s;%s"><span style="display:inline-block;'
        'width:0;height:0"></span>%s</div>' % (i * 200, size, size * 1.5, FONT,
                                               "width:%dpx" % wrap if wrap else "white-space:nowrap", html.escape(text))
        for i, (text, size, wrap) in enumerate(runs))
    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "measure.html")
        with open(page, "w") as f:
            f.write(MEASURE % divs)
        dom = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--dump-dom", "file://" + page], check=True,
                             capture_output=True, text=True).stdout
    measured = json.loads(html.unescape(re.search(r"LAYOUT(.*)END", dom).group(1)))
    first = [run["chars"][0][2] if run["chars"] else 0 for run in measured]
    return [([(c, l, b - f, w) for c, l, b, w in run["chars"]], max((l + w for _, l, _, w in run["chars"]), default=0))
            for run, f in zip(measured, first)]


def glyphs(chars, x, baseline, size, cls, link=None):
    """Returns the letters of a measured run placed with its first baseline at (x, baseline)."""
    out = []
    for i, (ch, left, base, width) in enumerate(chars):
        if ch.strip():
            out.append(dict(ch=ch, cls="a" if link and i in link else cls, left=x + left, baseline=baseline + base,
                            w=width, h=size * 0.75, top=baseline + base - size * 0.75))
    return out


def build(calendar, stars):
    """Returns the image's labels and squares, the box's top and bottom, and the image's label."""
    cal = calendar["data"]["viewer"]["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    header = "{:,} contributions in the last year".format(cal["totalContributions"])
    starred = "{:,} stars".format(stars)
    months = []
    for col, week in enumerate(weeks):
        for d in week["contributionDays"]:
            date = datetime.date.fromisoformat(d["date"])
            if date.day == 1 and (not months or col - months[-1][0] >= 3):
                months.append((col, date.strftime("%b")))
    runs = [(header, 16, None), (starred, 14, None), ("Less", 12, None), ("More", 12, None)]
    runs += [(day, 12, None) for day in ("Mon", "Wed", "Fri")] + [(name, 12, None) for _, name in months]
    m = measure(runs)

    # The header's baseline sits where a 24px line box puts it.
    lift = 24 * 0.5 + 16 * 0.36
    header_top = 0
    items = []
    items += glyphs(m[0][0], 0, header_top + lift, 16, "t")
    items += glyphs(m[1][0], WIDTH - 14 - m[1][1], header_top + lift, 14, "s")
    box_top = header_top + 24 + 8
    grid_top = box_top + GRID_TOP
    for col, week in enumerate(weeks):
        for d in week["contributionDays"]:
            items.append(dict(level=LEVELS.index(d["contributionLevel"]), col=col, row=d["weekday"],
                              left=GRID_LEFT + col * PITCH,
                              top=grid_top + d["weekday"] * PITCH, w=SQUARE, h=SQUARE))
    for i, (col, _) in enumerate(months):
        items += glyphs(m[7 + i][0], GRID_LEFT + col * PITCH, box_top + 26, 12, "m")
    for i, row in enumerate((1, 3, 5)):
        items += glyphs(m[4 + i][0], 14, grid_top + row * PITCH + 9, 12, "m")
    grid_bottom = grid_top + 7 * PITCH - (PITCH - SQUARE)
    legend = grid_bottom + 20
    more_left = GRID_LEFT + len(weeks) * PITCH - 27 - m[3][1]
    items += glyphs(m[3][0], more_left, legend, 12, "m")
    squares_left = more_left - 5 - 5 * PITCH
    for level in range(5):
        items.append(dict(level=level, left=squares_left + level * PITCH, top=legend - 9, w=SQUARE, h=SQUARE))
    items += glyphs(m[2][0], squares_left - 5 - m[2][1], legend, 12, "m")
    box_bottom = grid_bottom + BOX_BOTTOM
    return items, grid_top, box_top, box_bottom, header + ", " + starred


def total_stars():
    with open(README) as f:
        return sum(int(n.replace(",", "")) for n in re.findall(r"\(([\d,]+) stars?\b", f.read()))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--theme", choices=THEMES, default="light")
    p.add_argument("--calendar", help="contribution calendar JSON from QUERY, instead of fetching it with gh")
    p.add_argument("--out", required=True)
    p.add_argument("--idle", type=float, default=0, help="seconds the image sits still before the chomper comes")
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args()
    random.seed(args.seed)

    theme = THEMES[args.theme]
    if args.calendar:
        with open(args.calendar) as f:
            calendar = json.load(f)
    else:
        calendar = json.loads(subprocess.run(["gh", "api", "graphql", "-f", "query=" + QUERY], check=True,
                                             capture_output=True, text=True).stdout)
    items, grid_top, box_top, box_bottom, label = build(calendar, total_stars())
    height = box_bottom + 1
    r = CHOMPER
    center_y = grid_top + (7 * PITCH - (PITCH - SQUARE)) / 2
    start = args.idle + 0.3
    off = r + 16  # far enough past each edge that its outline, teeth and drool are out of sight too
    finish = start + (WIDTH + 2 * off) / SPEED
    back = finish + 0.6
    columns = 1 + max(l["col"] for l in items if "col" in l)
    start2 = back + columns * COMEBACK + 0.45 + REST
    home = start2 + (WIDTH + 2 * off) / SPEED
    back2 = home + 0.6
    period = back2 + columns * COMEBACK + 0.45 + REST

    def pct(t):
        return "%.3f%%" % (100 * t / period)

    css, shapes = [], []
    for i, l in enumerate(items):
        if "col" in l:
            # Each graph square vanishes as the chomper's middle passes it, and comes back with its column after each
            # meal, in the direction the chomper went.
            frames = ["0%{transform:none}"]
            for eaten, again in ((start + (l["left"] + SQUARE / 2 + off) / SPEED, back + l["col"] * COMEBACK),
                                 (start2 + (WIDTH + off - l["left"] - SQUARE / 2) / SPEED,
                                  back2 + (columns - 1 - l["col"]) * COMEBACK)):
                frames += ["%s{transform:none}" % pct(eaten), "%s{transform:scale(0)}" % pct(eaten + 0.06),
                           "%s{transform:scale(0);animation-timing-function:cubic-bezier(.2,1.3,.4,1)}" % pct(again),
                           "%s{transform:none}" % pct(again + 0.45)]
            frames.append("100%{transform:none}")
            css.append("@keyframes f%d{%s}.l%d{animation-name:f%d}" % (i, "".join(frames), i, i))
        if "ch" in l:
            shapes.append('<text class="%s" x="%.2f" y="%.2f">%s</text>'
                          % (l["cls"], l["left"], l["baseline"], html.escape(l["ch"])))
        else:
            shapes.append('<rect%s x="%.1f" y="%.1f" width="%d" height="%d" rx="2" fill="%s"/>'
                          % (' class="l%d"' % i if "col" in l else "", l["left"] + 0.5, l["top"] + 0.5, SQUARE - 1,
                             SQUARE - 1, theme["levels"][l["level"]]))

    # The chomper crosses from just off the left edge to just off the right one, its jaws opening and closing.
    # It turns around off screen on the right and, after the graph comes back, eats its way home facing left.
    css.append("@keyframes chomper{0%%,%s{transform:translateX(%dpx) scaleX(1);opacity:1}"
               "%s{transform:translateX(%dpx) scaleX(1);opacity:1}%s{transform:translateX(%dpx) scaleX(-1);opacity:1}"
               "%s,100%%{transform:translateX(%dpx) scaleX(-1);opacity:1}}.chomper{animation:chomper %.2fs linear infinite}"
               % (pct(start), -off, pct(finish), WIDTH + off, pct(start2), WIDTH + off, pct(home), -off, period))
    css.append("@keyframes upper{to{transform:rotate(-35deg)}}@keyframes lower{to{transform:rotate(35deg)}}"
               ".upper{animation:upper %.2fs ease-in-out infinite alternate}"
               ".lower{animation:lower %.2fs ease-in-out infinite alternate}" % (CHOMP, CHOMP))
    # A cartoon monster: outlined jaws with spots, a shine, horns, an angry eye and a little hand, drooling saliva.
    body, line, spot, drool = theme["levels"][3], theme["chomper_line"], theme["spot"], theme["drool"]
    outline = 'stroke="%s" stroke-width="2" stroke-linejoin="round"' % line
    teeth = range(int(r * 0.2), int(r * 0.95) - 8, 9)
    # One little hand in the middle of its body, three fingers pointing right, waving wildly.
    hand = ('<g class="hand">%s<circle r="6" fill="%s" %s/><circle r="5" fill="%s"/></g>'
            % ("".join('<circle cx="%d" cy="%d" r="3" fill="%s" %s/>' % (x, y, spot, outline)
                       for x, y in ((-4, -6), (0, -8), (4, -6))), spot, outline, spot))
    hands = '<g transform="translate(%.1f %.1f) rotate(90)">%s</g>' % (-r * 0.2, r * 0.4, hand)
    # Each jaw's outline follows its round edge and only the front of the mouth, not across the body.
    def jaw(sweep):
        arc = "M%d 0A%d %d 0 0 %d %d 0" % (-r, r, r, sweep, r)
        return ('<path d="%sz" fill="%s"/><path d="%sH%.1f" fill="none" %s stroke-linecap="round"/>'
                % (arc, body, arc, r * 0.12, outline))

    lower = ('<g class="lower">%s'
             '<circle cx="%.1f" cy="%.1f" r="5" fill="%s"/><circle cx="%.1f" cy="%.1f" r="3" fill="%s"/>'
             '<path d="%s" fill="#ffffff" stroke="%s" stroke-width="0.75" stroke-linejoin="round"/></g>'
             % (jaw(0), -r * 0.35, r * 0.45, spot, -r * 0.05, r * 0.7, spot,
                "".join("M%d 0l4.5 -7l4.5 7z" % (x + 4) for x in teeth), line))
    horns = "".join('<path d="M%.1f %.1fQ%.1f %.1f %.1f %.1fQ%.1f %.1f %.1f %.1fz" fill="%s" %s/>'
                    % (x - 7, y + 4, x - 3, y - 8, x + 1, y - 13, x + 4, y - 6, x + 8, y + 3, spot, outline)
                    for x, y in ((-r * 0.45, -r * 0.88), (r * 0.02, -r * 0.99)))
    ex, ey = r * 0.2, -r * 0.48
    upper = ('<g class="upper">%s%s'
             '<circle cx="%.1f" cy="%.1f" r="6" fill="%s"/><circle cx="%.1f" cy="%.1f" r="3.5" fill="%s"/>'
             '<ellipse cx="%.1f" cy="%.1f" rx="9" ry="5" transform="rotate(-35 %.1f %.1f)" fill="#ffffff" '
             'fill-opacity="0.35"/>'
             '<path d="%s" fill="#ffffff" stroke="%s" stroke-width="0.75" stroke-linejoin="round"/>'
             '<circle cx="%.1f" cy="%.1f" r="9" fill="#ffffff" %s/><circle cx="%.1f" cy="%.1f" r="4.5" fill="#1f2328"/>'
             '<circle cx="%.1f" cy="%.1f" r="1.5" fill="#ffffff"/>'
             '<path d="M%.1f %.1fl18 6" stroke="%s" stroke-width="3" stroke-linecap="round"/></g>'
             % (horns, jaw(1), -r * 0.6, -r * 0.3, spot, -r * 0.3, -r * 0.62, spot,
                -r * 0.35, -r * 0.6, -r * 0.35, -r * 0.6,
                "".join("M%d 0l4.5 7l4.5 -7z" % x for x in teeth), line,
                ex, ey, outline, ex + 3, ey + 1, ex + 4.5, ey - 0.5, ex - 10, ey - 15, line))
    # Saliva strands stretch across the mouth as it opens, and drops fall from the lower lip.
    strands = "".join('<path class="strand" d="M%.1f %.1fq%.1f %.1f 0 %.1f" stroke="%s" stroke-width="%.1f" '
                      'stroke-linecap="round" fill="none"/>' % (x, -h, bow, h, 2 * h, drool, w)
                      for x, h, bow, w in ((r * 0.42, r * 0.42 * 0.7, 3, 2), (r * 0.7, r * 0.7 * 0.7, -4, 1.5)))
    drops = "".join('<path class="drop d%d" d="M%.1f %.1fq-3 5 0 7q3 -2 0 -7z" fill="%s"/>' % (k, x, y, drool)
                    for k, (x, y) in enumerate(((r * 0.78, r * 0.52), (r * 0.55, r * 0.72))))
    css.append("@keyframes strand{from{transform:scaleY(0.05)}to{transform:scaleY(1)}}"
               ".strand{transform-box:fill-box;transform-origin:center;opacity:0.85;"
               "animation:strand %.2fs ease-in-out infinite alternate}"
               "@keyframes drop{0%%{transform:translateY(0) scale(0.4);opacity:0}15%%{transform:translateY(0) scale(1);"
               "opacity:0.9}100%%{transform:translateY(26px) scale(0.8);opacity:0}}"
               ".drop{transform-box:fill-box;transform-origin:top;animation:drop 0.9s ease-in infinite}"
               ".d1{animation-delay:-0.45s}"
               "@keyframes wave{from{transform:translate(-3px,3px) rotate(-35deg)}to{transform:translate(3px,-4px) rotate(35deg)}}"
               ".hand{animation:wave 0.36s ease-in-out infinite alternate}" % CHOMP)
    shapes.append('<g transform="translate(0 %%.1f)"><g class="chomper">%s%s%s%s%s</g></g>' % (lower, upper, hands,
                                                                                              strands, drops)
                  % center_y)

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="%s">\n'
        "<style>text{font-family:%s;font-size:16px;fill:%s}.s{font-size:14px;fill:%s}"
        ".m{font-size:12px;fill:%s}rect{stroke:%s}"
        "rect{transform-box:fill-box;transform-origin:center}"
        "rect{animation-duration:%.2fs;animation-iteration-count:infinite;animation-timing-function:linear}"
        ".chomper{opacity:0}.upper,.lower{transform-origin:0 0}"
        "@media (prefers-reduced-motion:reduce){rect,path,g{animation:none!important}}\n%s</style>\n"
        '<path d="M6.5 %.1fh%dA6 6 0 0 1 %.1f %.1fv%dA6 6 0 0 1 %.1f %.1fh-%dA6 6 0 0 1 0.5 %.1fv-%dA6 6 0 0 1 6.5 %.1fz" '
        'fill="none" stroke="%s"/>\n%s\n</svg>\n'
    ) % (WIDTH, height, WIDTH, height, html.escape(label + "."), FONT, theme["text"],
         theme["muted"], theme["muted"], theme["outline"], period, "\n".join(css),
         box_top + 0.5, WIDTH - 13, WIDTH - 0.5, box_top + 6.5, box_bottom - box_top - 12, WIDTH - 6.5,
         box_bottom - 0.5, WIDTH - 13, box_bottom - 6.5, box_bottom - box_top - 12, box_top + 0.5, theme["border"],
         "\n".join(shapes))
    with open(args.out, "w") as f:
        f.write(svg)
    print("Wrote %s: %d letters and squares, %dx%d, %.1fs loop, %d KB."
          % (args.out, len(items), WIDTH, height, period, len(svg) // 1024))


if __name__ == "__main__":
    main()
