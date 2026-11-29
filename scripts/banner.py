#!/usr/bin/env python3
"""Generate an animated SVG of the profile's contribution graph, with cartoon crocodiles eating it.

GitHub strips JavaScript from READMEs, so the animation is planned here ahead of time and baked into CSS keyframes: one at a
time, at uneven intervals, cartoon crocodiles peek over the bottom edge of the graph's box with their hands on it, sway,
breathe, glance around and some wink. Then each crouches, lunges with its jaws wide open and drooling, and eats every square
in its mouth, chews and ducks back out. Eaten squares stay gone until the loop starts over. The header, labels and legend
stay put.
Viewers who prefer reduced motion see a still image.

The image draws the authenticated gh user's contribution graph as GitHub's profile page does, with the total of the
stars listed in README.md in place of its settings menu. Labels are SVG text in GitHub's font stack, sizes and colors,
so they render in the viewer's system font like the README around the image; their positions come from laying them out
in Chrome with that stack, so they match exactly on macOS.

Requires gh and, on macOS, Google Chrome.

Usage: python3 -I scripts/banner.py --theme light --out assets/banner-light.svg
         [--seed 1] [--calendar calendar.json]
"""

import argparse
import datetime
import html
import json
import math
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
CROC = 76  # px, half a crocodile's width
WINK = 0.9  # seconds a wink takes
CROCS = 5  # crocodiles per loop
PERIOD = 20.0  # seconds, the loop
RISE = 0.6  # seconds to pop in
SINK = 0.45  # seconds to hide again
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
THEMES = {
    "light": {"text": "#000000", "muted": "#59636e", "link": "#0969da", "border": "#d1d9e0",
              "outline": "rgba(31,35,40,0.05)", "line": "#116329", "levels": ["#eff2f5", "#aceebb", "#4ac26b", "#2da44e", "#116329"]},
    "dark": {"text": "#f0f6fc", "muted": "#9198a1", "link": "#4493f8", "border": "#3d444d",
             "outline": "rgba(240,246,252,0.05)", "line": "#033a16", "levels": ["#151b23", "#033a16", "#196c2e", "#2ea043", "#56d364"]},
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


# A cartoon crocodile in profile, facing right, around the hinge of its jaws at (0, 0): a bean of a head with two
# googly eyes on bumps, a round snout with a nostril bump, and a chin that swings down as its head tips back.
HEAD = ("M-6 2C-32 2 -48 -8 -46 -26C-44 -42 -26 -46 -10 -42C4 -38 10 -32 24 -30C44 -28 66 -30 78 -22"
        "C90 -14 88 2 76 2Z")
CHIN = "M-8 0L76 0C86 0 88 9 79 14C64 22 20 24 0 21C-14 19 -20 8 -8 0Z"
NECK = "M-46 -16C-58 20 -64 60 -64 120L34 120C32 70 26 36 14 16Z"
TOP = 58  # px from a crocodile's hinge to the top of its eyes
REST = 50  # px from a crocodile's hinge to the box's edge while it peeks
LUNGE = 12  # px a crocodile lunges up to bite
UPPER, LOWER = 40, 20  # degrees its head tips back and its chin drops


def hand(x, y, color, line):
    """Returns a little hand at (x, y), three fingers up and its palm down."""
    outline = f'stroke="{line}" stroke-width="2"'
    fingers = "".join(f'<circle cx="{fx}" cy="-3" r="3.2" fill="{color}" {outline}/>' for fx in (-5, 0, 5))
    return (f'<g transform="translate({x} {y})"><g class="hand">{fingers}'
            f'<circle cy="2" r="6.5" fill="{color}" {outline}/><circle cy="2" r="5.5" fill="{color}"/></g></g>')


SALIVA = "#d8f1ff"
DRIP = "#7cc4f0"


def eats(x, left, hinge, cx, cy):
    """Returns whether a crocodile at x with its hinge at hinge has the point (cx, cy) in its wide open mouth."""
    u, v = (x - cx if left else cx - x), cy - hinge
    a = math.degrees(math.atan2(-v, u))
    return 6 < math.hypot(u, v) < 86 and -LOWER - 2 < a < UPPER + 2


def bites(t0):
    """Returns when a crocodile that starts at t0 opens its mouth wide and when it chomps, after it has had time to
    wink."""
    tb = t0 + RISE + 0.3 + WINK + 0.3
    return tb, tb + 0.85


def crocodile(i, x, bottom, left, color, theme, t0, hold, wink, wobble, lunge):
    """Returns the CSS and SVG of crocodile i, which peeks into the box over its bottom edge in profile, facing left or
    right, at t0 seconds, its hands on the edge, maybe winks, lunges up lunge px with its jaws wide open and drooling,
    chomps, chews and ducks back out after hold seconds."""
    line, T = theme["line"], "%.2f" % PERIOD

    def pct(t):
        return "%.3f%%" % (100 * t / PERIOD)

    outline = f'stroke="{line}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"'
    thin = f'stroke="{line}" stroke-width="1.2" stroke-linejoin="round"'
    bumps = "".join(f'<circle cx="{bx}" cy="{by}" r="7" fill="{color}" {outline}/>' for bx, by in ((-50, 2), (-56, 24), (-60, 46)))
    neck = (f'<path class="neck" d="{NECK}" fill="{color}" {outline}/>'
            f'<path d="M6 24C16 50 20 80 20 120L-4 120C-2 80 -2 50 -2 26Z" fill="{theme["levels"][1]}" opacity="0.8"/>')
    inside = ('<g class="inside">'
              f'<path d="M24 -18q4 12 -1 24M44 -34q-4 22 2 44M58 -46q4 30 -1 62" fill="none" stroke="{SALIVA}" '
              f'stroke-width="2.2" stroke-linecap="round" opacity="0.9"/><circle cx="23" cy="0" r="2.2" fill="{SALIVA}"/>'
              f'<circle cx="45" cy="-10" r="2" fill="{SALIVA}"/></g>')
    lower = (f'<g class="lower"><path d="{CHIN}" fill="{color}" {outline}/>'
             f'<ellipse clip-path="url(#chin)" cx="34" cy="24" rx="60" ry="9" fill="{line}" opacity="0.2"/>'
             '<ellipse cx="38" cy="-1" rx="22" ry="5" fill="#f47067"/>'
             f'<path d="{"".join(f"M{tx} 1q5 -14 10 0z" for tx in range(20, 74, 12))}" fill="#ffffff" {thin}/>'
             f'<path class="d{i}" d="M80 12q-4 6 0 8q4 -2 0 -8z" fill="{SALIVA}" stroke="{DRIP}" stroke-width="1"/></g>')
    eyes = "".join(
        f'<g class="{"wink" if wink and n else "eye"}"><circle cx="{ex}" cy="{ey}" r="{er}" fill="#ffffff" {outline}/>'
        f'<g class="look"><circle cx="{ex + 3}" cy="{ey}" r="{er * 0.45:.1f}" fill="#1f2328"/>'
        f'<circle cx="{ex + 4.5}" cy="{ey - 2}" r="1.5" fill="#ffffff"/></g></g>'
        for n, (ex, ey, er) in enumerate(((-26, -44, 9.5), (-4, -42, 8.5))))
    upper = (f'<g class="upper"><circle cx="-26" cy="-42" r="14" fill="{color}" {outline}/>'
             f'<circle cx="-4" cy="-40" r="12" fill="{color}" {outline}/><circle cx="72" cy="-26" r="6" fill="{color}" {outline}/>'
             f'<path class="body" d="{HEAD}" fill="{color}"/><g clip-path="url(#head)">'
             f'<ellipse cx="20" cy="6" rx="70" ry="12" fill="{line}" opacity="0.18"/>'
             '<ellipse cx="16" cy="-36" rx="50" ry="8" fill="#ffffff" opacity="0.2"/></g>'
             f'<path d="{HEAD[:-1]}L34 2" fill="none" {outline}/>'
             f'<ellipse cx="74" cy="-27" rx="2" ry="1.4" fill="{line}"/>'
             + "".join(f'<circle cx="{sx}" cy="{sy}" r="{sr}" fill="#ffffff" fill-opacity="0.25"/>'
                       for sx, sy, sr in ((34, -22, 2.5), (46, -23, 2), (58, -24, 2.5), (-36, -22, 3)))
             + '<ellipse cx="-22" cy="-12" rx="7" ry="4" fill="#f47067" opacity="0.35"/>'
             f'<path d="M-24 -15q-1 14 18 15M-26 -17q-3 1 -3 5" fill="none" stroke="{line}" stroke-width="2.5" '
             'stroke-linecap="round"/>'
             f'<path d="{"".join(f"M{tx} 1q5 14 10 0z" for tx in range(12, 72, 12))}" fill="#ffffff" {thin}/>'
             f'{eyes}</g>')
    hands = "".join(hand(hx, REST - 9, color, line) for hx in (-44, 22))
    croc = f'<g class="sway">{bumps}{neck}{inside}{lower}{upper}</g>{hands}'
    flip = f'scale({-1 if left else 1} 1)'

    # It waits just past the edge, out of sight, and peeks REST px of itself above it.
    hidden, shown = bottom + TOP + 4, bottom - REST
    up, leave = t0 + RISE, t0 + RISE + hold
    tb, tc = bites(t0)
    d = shown - hidden
    css = [f"@keyframes p{i}{{0%,{pct(t0)}{{transform:none;animation-timing-function:cubic-bezier(.3,1.3,.5,1)}}"
           f"{pct(up)},{pct(tb - 0.3)}{{transform:translateY({d:.1f}px);animation-timing-function:ease-in-out}}"
           f"{pct(tb)}{{transform:translateY({d + 4:.1f}px);animation-timing-function:ease-out}}"
           f"{pct(tb + 0.3)},{pct(tc)}{{transform:translateY({d - lunge:.1f}px);animation-timing-function:ease-in-out}}"
           f"{pct(tc + 0.35)},{pct(leave)}{{transform:translateY({d:.1f}px);animation-timing-function:ease-in}}"
           f"{pct(leave + SINK)},100%{{transform:none}}}}.p{i}{{animation:p{i} {T}s linear infinite}}"]
    # It lunges with its jaws opening wide, holds them open drooling, snaps them shut on the squares and chews twice.
    for name, part, wide, chew in (("u", "upper", f"rotate(-{UPPER}deg)", "rotate(-7deg)"),
                                   ("l", "lower", f"rotate({LOWER}deg)", "rotate(4deg)"),
                                   ("n", "inside", "none", "scaleY(0.18)")):
        shut = "scaleY(0)" if part == "inside" else "none"
        css.append(f"@keyframes {name}{i}{{0%,{pct(tb)}{{transform:{shut}}}{pct(tb + 0.35)},{pct(tc - 0.1)}"
                   f"{{transform:{wide}}}{pct(tc)}{{transform:{shut}}}{pct(tc + 0.25)}{{transform:{chew}}}"
                   f"{pct(tc + 0.45)}{{transform:{shut}}}{pct(tc + 0.7)}{{transform:{chew}}}"
                   f"{pct(tc + 0.9)},100%{{transform:{shut}}}}}.p{i} .{part}{{animation:{name}{i} {T}s ease-in-out infinite}}")
    css.append(f"@keyframes d{i}{{0%,{pct(tb + 0.25)}{{opacity:0;transform:none}}{pct(tb + 0.35)}{{opacity:1;"
               f"transform:none}}{pct(tc + 0.9)}{{opacity:0;transform:translateY(26px) scale(0.6)}}100%{{opacity:0}}}}"
               f".d{i}{{opacity:0;animation:d{i} {T}s ease-in infinite}}")
    if wink:
        # Its eye winks slowly before it eats.
        w = t0 + RISE + 0.3
        css.append(f"@keyframes w{i}{{0%,{pct(w)}{{transform:none}}{pct(w + 0.25)},{pct(w + WINK - 0.25)}"
                   f"{{transform:scaleY(0.1)}}{pct(w + WINK)},100%{{transform:none}}}}"
                   f".p{i} .wink{{animation:w{i} {T}s ease-in-out infinite}}")
    css.append(f".p{i} .body{{animation:wobble {wobble:.2f}s ease-in-out infinite alternate}}"
               f".p{i} .sway{{animation-duration:{wobble * 4:.2f}s}}")
    # It looks around at the viewer, eyes the squares before it bites, and blinks.
    css.append(f"@keyframes k{i}{{0%,{pct(up)}{{transform:none}}{pct(up + 0.3)},{pct(tb - 0.9)}"
               f"{{transform:translate(-2px,-1px)}}{pct(tb - 0.6)},{pct(tc)}{{transform:translate(2.5px,-1.5px)}}"
               f"{pct(tc + 0.3)},100%{{transform:none}}}}.p{i} .look{{animation:k{i} {T}s ease-in-out infinite}}")
    blinks = ([] if wink else [up + 0.5]) + [tc + 1.0]
    css.append(f"@keyframes b{i}{{0%{{transform:none}}"
               + "".join(f"{pct(b)}{{transform:none}}{pct(b + 0.08)}{{transform:scaleY(0.1)}}{pct(b + 0.16)}"
                         "{transform:none}" for b in blinks)
               + f"100%{{transform:none}}}}.p{i} .eye{{animation:b{i} {T}s linear infinite}}")
    svg = (f'<g transform="translate({x:.1f} {hidden:.1f})"><g class="p{i}"><g transform="{flip}">{croc}</g></g></g>')
    return css, svg


def schedule(rng, count):
    """Returns (time, hold, x) for each crocodile, spread over the loop at uneven intervals, never two at once in the
    same place."""
    out = []
    for n in range(count):
        t0 = n * PERIOD / count + rng.uniform(0, PERIOD / count * 0.6)
        hold = rng.uniform(3.9, 4.5)
        t0 = min(t0, PERIOD - RISE - hold - SINK - 0.1)  # gone before the loop starts over
        for _ in range(100):
            x = rng.uniform(CROC + 8, WIDTH - CROC - 8)
            busy = [o for o in out if o[0] < t0 + hold + RISE + SINK + 0.3 and t0 < o[0] + o[1] + RISE + SINK + 0.3]
            if all(abs(x - o[2]) > 3 * CROC for o in busy):
                break
        out.append((t0, hold, x))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--theme", choices=THEMES, default="light")
    p.add_argument("--calendar", help="contribution calendar JSON from QUERY, instead of fetching it with gh")
    p.add_argument("--out", required=True)
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args()
    rng = random.Random(args.seed)

    theme = THEMES[args.theme]
    if args.calendar:
        with open(args.calendar) as f:
            calendar = json.load(f)
    else:
        calendar = json.loads(subprocess.run(["gh", "api", "graphql", "-f", "query=" + QUERY], check=True,
                                             capture_output=True, text=True).stdout)
    items, grid_top, box_top, box_bottom, label = build(calendar, total_stars())
    height = box_bottom + 1

    # Each crocodile lunges up and eats every square in its wide open mouth. They stay eaten until the loop starts over.
    lunge = LUNGE
    hinge = box_bottom - REST - lunge
    plan, eaten, css = schedule(rng, CROCS), {}, []
    for i, (t0, hold, x) in enumerate(plan):
        tc = bites(t0)[1]
        for n, l in enumerate(items):
            if ("level" in l and n not in eaten and l["top"] < hinge
                    and eats(x, i % 2 == 0, hinge, l["left"] + SQUARE / 2, l["top"] + SQUARE / 2)):
                eaten[n] = len(eaten)
                k, back = eaten[n], PERIOD - 0.4
                css.append("@keyframes e%d{0%%,%.3f%%{transform:none}%.3f%%,%.3f%%{transform:scale(0)}"
                           "%.3f%%,100%%{transform:none}}.e%d{animation:e%d %.2fs ease-in-out infinite}"
                           % (k, 100 * (tc - 0.05) / PERIOD, 100 * (tc + 0.05) / PERIOD, 100 * back / PERIOD,
                              100 * (back + 0.35) / PERIOD, k, k, PERIOD))

    shapes = []
    for n, l in enumerate(items):
        if "ch" in l:
            shapes.append('<text class="%s" x="%.2f" y="%.2f">%s</text>'
                          % (l["cls"], l["left"], l["baseline"], html.escape(l["ch"])))
        else:
            shapes.append('<rect%s x="%.1f" y="%.1f" width="%d" height="%d" rx="2" fill="%s"/>'
                          % (' class="e%d"' % eaten[n] if n in eaten else "", l["left"] + 0.5, l["top"] + 0.5, SQUARE - 1, SQUARE - 1, theme["levels"][l["level"]]))

    css += ["@keyframes push{from{transform:scale(1.06,0.9)}to{transform:translateY(-1px)}}@keyframes sway{from{transform:rotate(-2deg)}to{transform:rotate(2deg)}}@keyframes breathe{from{transform:none}to{transform:scaleX(1.04)}}@keyframes wobble{from{transform:scale(1.02,0.99)}to{transform:scale(0.99,1.01)}}"]
    crocs = []
    for i, (t0, hold, x) in enumerate(plan):
        # Every other croc winks, and they take turns facing left and right.
        c, svg = crocodile(i, x, box_bottom, i % 2 == 0, theme["levels"][rng.choice((2, 3))], theme, t0,
                           hold, i % 2 == 0, rng.uniform(0.35, 0.6), lunge)
        css += c
        crocs.append(svg)

    box = ("M6.5 %.1fh%dA6 6 0 0 1 %.1f %.1fv%dA6 6 0 0 1 %.1f %.1fh-%dA6 6 0 0 1 0.5 %.1fv-%dA6 6 0 0 1 6.5 %.1fz"
           % (box_top + 0.5, WIDTH - 13, WIDTH - 0.5, box_top + 6.5, box_bottom - box_top - 12, WIDTH - 6.5,
              box_bottom - 0.5, WIDTH - 13, box_bottom - 6.5, box_bottom - box_top - 12, box_top + 0.5))
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="%s">\n'
        "<style>text{font-family:%s;font-size:16px;fill:%s}.s{font-size:14px;fill:%s}"
        ".m{font-size:12px;fill:%s}rect{stroke:%s}"
        ".body,.wink,.eye,.hand,.neck,rect,path[class]{transform-box:fill-box}rect{transform-origin:center}"
        ".upper,.lower,.inside,.sway{transform-box:view-box;transform-origin:0 0}"
        ".sway{animation:sway 2s ease-in-out infinite alternate}.neck{transform-origin:bottom;animation:breathe 1.4s ease-in-out infinite alternate}.body,.wink,.eye{transform-origin:center}"
        ".hand{transform-origin:bottom;animation:push 0.5s ease-in-out infinite alternate}"
        "@media (prefers-reduced-motion:reduce){g,path,rect{animation:none!important}}\n%s</style>\n"
        '<clipPath id="box"><path d="%s"/></clipPath><clipPath id="head"><path d="%s"/></clipPath>'
        '<clipPath id="chin"><path d="%s"/></clipPath>\n%s\n<g clip-path="url(#box)">\n%s\n</g>\n'
        '<path d="%s" fill="none" stroke="%s"/>\n</svg>\n'
    ) % (WIDTH, height, WIDTH, height, html.escape(label + "."), FONT, theme["text"], theme["muted"], theme["muted"],
         theme["outline"], "\n".join(css), box, HEAD, CHIN, "\n".join(shapes), "\n".join(crocs), box, theme["border"])
    with open(args.out, "w") as f:
        f.write(svg)
    print("Wrote %s: %d letters and squares, %d crocodiles, %dx%d, %.1fs loop, %d KB."
          % (args.out, len(items), len(crocs), WIDTH, height, PERIOD, len(svg) // 1024))


if __name__ == "__main__":
    main()
