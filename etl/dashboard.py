"""Generate the static analytics dashboard from the DuckDB warehouse.

Usage (from the project root, after `make pipeline` and optionally `make incremental`):
    python -m etl.dashboard                       # writes site/
    python -m etl.dashboard --db other.duckdb --out /tmp/site --junit reports/pytest-junit.xml

Every figure on the pages is queried from the warehouse at build time. Charts are
inline SVG written here (no JavaScript, no external requests), so the site works
from file:// and on GitHub Pages. Pages: overview, pricing, inventory, data quality.
"""

from __future__ import annotations

import argparse
import html
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb

from config.settings import PROJECT_ROOT, get_settings
from etl.checks import CheckResult, run_checks

DEFAULT_OUT = PROJECT_ROOT / "site"
DEFAULT_JUNIT = PROJECT_ROOT / "reports" / "pytest-junit.xml"
REPO_URL = "https://github.com/s4ql4ind43m0n/mercury-data-platform"

PAGES = (
    ("index.html", "Overview"),
    ("pricing.html", "Pricing"),
    ("inventory.html", "Inventory"),
    ("quality.html", "Data quality"),
)

# --------------------------------------------------------------------------- formatting


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def money(value: object, decimals: int = 0) -> str:
    return f"${float(value):,.{decimals}f}"


def money_short(value: object) -> str:
    v = float(value)
    if abs(v) >= 1_000_000:
        return f"${v / 1_000_000:.2f}M"
    if abs(v) >= 1_000:
        return f"${v / 1_000:.1f}k"
    return f"${v:,.0f}"


def num(value: object) -> str:
    return f"{int(value):,}"


def pct(value: object, decimals: int = 1, signed: bool = False) -> str:
    if value is None:
        return "–"
    v = float(value)
    return f"{v:+.{decimals}f}%" if signed else f"{v:.{decimals}f}%"


def plain(value: object) -> str:
    if value is None:
        return "–"
    if isinstance(value, (float, Decimal)):
        return f"{float(value):,.2f}"
    if isinstance(value, datetime):
        return f"{value:%Y-%m-%d %H:%M}"
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


# --------------------------------------------------------------------------- SVG charts

W, H = 640, 260
PAD_L, PAD_R, PAD_T, PAD_B = 56, 12, 14, 30


def _nice_max(value: float) -> float:
    if value <= 0:
        return 1.0
    magnitude = 10 ** (len(str(int(value))) - 1)
    for step in (1, 2, 2.5, 5, 10):
        top = step * magnitude
        if top >= value:
            return float(top)
    return float(10 * magnitude)


def _ticks(lo: float, hi: float, count: int = 4) -> list[float]:
    step = (hi - lo) / count
    return [lo + i * step for i in range(count + 1)]


def bar_chart(labels: list[str], values: list[float], fmt, title: str, axis_fmt=None) -> str:
    """Single-series vertical bars from a zero baseline, 4px rounded tops."""
    axis_fmt = axis_fmt or fmt
    top = _nice_max(max(values) * 1.05)
    plot_w, plot_h = W - PAD_L - PAD_R, H - PAD_T - PAD_B
    slot = plot_w / len(values)
    bar_w = max(4.0, slot * 0.62)
    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(title)}" class="chart">']
    for tick in _ticks(0, top):
        y = PAD_T + plot_h - tick / top * plot_h
        parts.append(f'<line class="grid" x1="{PAD_L}" x2="{W - PAD_R}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(f'<text class="tick" x="{PAD_L - 6}" y="{y + 4:.1f}" text-anchor="end">{esc(axis_fmt(tick))}</text>')
    for i, (label, value) in enumerate(zip(labels, values, strict=True)):
        h = value / top * plot_h
        x = PAD_L + i * slot + (slot - bar_w) / 2
        y = PAD_T + plot_h - h
        r = min(4.0, bar_w / 2, h)
        path = (
            f"M{x:.1f},{PAD_T + plot_h:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
            f"H{x + bar_w - r:.1f} Q{x + bar_w:.1f},{y:.1f} {x + bar_w:.1f},{y + r:.1f} V{PAD_T + plot_h:.1f} Z"
        )
        parts.append(
            f'<g class="mark"><rect class="hit" x="{PAD_L + i * slot:.1f}" y="{PAD_T}" width="{slot:.1f}" height="{plot_h}"/>'
            f'<path class="bar" d="{path}"/><title>{esc(label)}: {esc(fmt(value))}</title></g>'
        )
        parts.append(f'<text class="tick" x="{x + bar_w / 2:.1f}" y="{H - 10}" text-anchor="middle">{esc(label)}</text>')
    parts.append(f'<line class="axis" x1="{PAD_L}" x2="{W - PAD_R}" y1="{PAD_T + plot_h}" y2="{PAD_T + plot_h}"/>')
    parts.append("</svg>")
    return "".join(parts)


def line_chart(labels: list[str], values: list[float], fmt, title: str, lo: float, hi: float) -> str:
    """Single-series line with 8px markers; the y-range is given explicitly (not zero-based for %)."""
    plot_w, plot_h = W - PAD_L - PAD_R, H - PAD_T - PAD_B
    slot = plot_w / len(values)
    xs = [PAD_L + slot * (i + 0.5) for i in range(len(values))]
    ys = [PAD_T + plot_h - (v - lo) / (hi - lo) * plot_h for v in values]
    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(title)}" class="chart">']
    for tick in _ticks(lo, hi):
        y = PAD_T + plot_h - (tick - lo) / (hi - lo) * plot_h
        parts.append(f'<line class="grid" x1="{PAD_L}" x2="{W - PAD_R}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(f'<text class="tick" x="{PAD_L - 6}" y="{y + 4:.1f}" text-anchor="end">{esc(fmt(tick))}</text>')
    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys, strict=True))
    parts.append(f'<polyline class="line" points="{points}"/>')
    for label, value, x, y in zip(labels, values, xs, ys, strict=True):
        parts.append(
            f'<g class="mark"><rect class="hit" x="{x - slot / 2:.1f}" y="{PAD_T}" width="{slot:.1f}" height="{plot_h}"/>'
            f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="4"/><title>{esc(label)}: {esc(fmt(value))}</title></g>'
        )
        parts.append(f'<text class="tick" x="{x:.1f}" y="{H - 10}" text-anchor="middle">{esc(label)}</text>')
    parts.append(f'<line class="axis" x1="{PAD_L}" x2="{W - PAD_R}" y1="{PAD_T + plot_h}" y2="{PAD_T + plot_h}"/>')
    parts.append("</svg>")
    return "".join(parts)


def gap_panel(category: str, weeks: list[date], gaps: list[float], lo: float, hi: float) -> str:
    """One small multiple: weekly average gap %, a zero line and the +/-3% in-line band."""
    w, h, pl, pr, pt, pb = 300, 150, 34, 8, 22, 20
    plot_w, plot_h = w - pl - pr, h - pt - pb

    def sx(i: int) -> float:
        return pl + plot_w * i / max(1, len(weeks) - 1)

    def sy(v: float) -> float:
        return pt + plot_h - (v - lo) / (hi - lo) * plot_h

    parts = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(category)} price gap by week" class="chart small">']
    parts.append(f'<text class="panel-title" x="{pl}" y="14">{esc(category)}</text>')
    parts.append(f'<rect class="band" x="{pl}" y="{sy(3):.1f}" width="{plot_w}" height="{sy(-3) - sy(3):.1f}"/>')
    for tick in (lo, 0, hi):
        parts.append(f'<text class="tick" x="{pl - 4}" y="{sy(tick) + 3:.1f}" text-anchor="end">{tick:+.0f}%</text>')
    parts.append(f'<line class="axis" x1="{pl}" x2="{w - pr}" y1="{sy(0):.1f}" y2="{sy(0):.1f}"/>')
    points = " ".join(f"{sx(i):.1f},{sy(max(lo, min(hi, g))):.1f}" for i, g in enumerate(gaps))
    parts.append(f'<polyline class="line" points="{points}"/>')
    for i, (week, gap) in enumerate(zip(weeks, gaps, strict=True)):
        parts.append(
            f'<g class="mark"><rect class="hit" x="{sx(i) - plot_w / len(weeks) / 2:.1f}" y="{pt}" width="{plot_w / len(weeks):.1f}" height="{plot_h}"/>'
            f'<title>Week of {week.isoformat()}: {gap:+.2f}%</title></g>'
        )
    first, last = weeks[0], weeks[-1]
    parts.append(f'<text class="tick" x="{pl}" y="{h - 5}">{first:%b %Y}</text>')
    parts.append(f'<text class="tick" x="{w - pr}" y="{h - 5}" text-anchor="end">{last:%b %Y}</text>')
    parts.append("</svg>")
    return "".join(parts)


def price_step_panel(title: str, versions: list[tuple[date, date, float]], market: list[tuple[date, float]], start: date, end: date) -> str:
    """Our list price as a step line (one segment per SCD2 version) against weekly competitor medians."""
    w, h, pl, pr, pt, pb = 300, 160, 46, 8, 22, 20
    plot_w, plot_h = w - pl - pr, h - pt - pb
    values = [v[2] for v in versions] + [m[1] for m in market]
    lo, hi = min(values) * 0.97, max(values) * 1.03
    span = (end - start).days or 1

    def sx(d: date) -> float:
        return pl + plot_w * (min(max(d, start), end) - start).days / span

    def sy(v: float) -> float:
        return pt + plot_h - (v - lo) / (hi - lo) * plot_h

    parts = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)} list price history" class="chart small">']
    parts.append(f'<text class="panel-title" x="{pl}" y="14">{esc(title)}</text>')
    for tick in (lo, (lo + hi) / 2, hi):
        parts.append(f'<line class="grid" x1="{pl}" x2="{w - pr}" y1="{sy(tick):.1f}" y2="{sy(tick):.1f}"/>')
        parts.append(f'<text class="tick" x="{pl - 4}" y="{sy(tick) + 3:.1f}" text-anchor="end">{money(tick)}</text>')
    for day, price in market:
        parts.append(f'<g class="mark"><circle class="market" cx="{sx(day):.1f}" cy="{sy(price):.1f}" r="2"/><title>Competitor median, week of {day.isoformat()}: {money(price, 2)}</title></g>')
    path: list[str] = []
    for valid_from, valid_to, price in versions:
        if valid_to < start:
            continue
        x0, x1, y = sx(valid_from), sx(min(valid_to, end - timedelta(days=1)) + timedelta(days=1)), sy(price)
        path.append(f"M{x0:.1f},{y:.1f}" if not path else f"V{y:.1f}")
        path.append(f"H{x1:.1f}")
        parts.append(f'<g class="mark"><rect class="hit" x="{x0:.1f}" y="{pt}" width="{max(1.0, x1 - x0):.1f}" height="{plot_h}"/><title>{money(price, 2)} from {valid_from.isoformat()}</title></g>')
    parts.append(f'<path class="step" d="{" ".join(path)}"/>')
    parts.append(f'<text class="tick" x="{pl}" y="{h - 5}">{start:%b %Y}</text>')
    parts.append(f'<text class="tick" x="{w - pr}" y="{h - 5}" text-anchor="end">{end:%b %Y}</text>')
    parts.append("</svg>")
    return "".join(parts)


def diverging_cell(value: float | None, scale: float) -> str:
    """Inline bar for a signed percentage, centred on zero (blue up, red down)."""
    if value is None:
        return '<td class="num">–</td>'
    v = float(value)
    width = min(50.0, abs(v) / scale * 50)
    left = 50 if v >= 0 else 50 - width
    cls = "pos" if v >= 0 else "neg"
    return (
        f'<td class="num divcell"><span class="divbar"><span class="divfill {cls}" style="left:{left:.1f}%;width:{width:.1f}%"></span></span>'
        f"<span>{pct(v, 1, signed=True)}</span></td>"
    )


# --------------------------------------------------------------------------- page shell

CSS = """
:root{color-scheme:light;--page:#f9f9f7;--surface:#fcfcfb;--ink:#0b0b0b;--ink-2:#52514e;--muted:#898781;
--grid:#e1e0d9;--axis:#c3c2b7;--border:rgba(11,11,11,.10);--series:#2a78d6;--series-soft:rgba(42,120,214,.10);
--neg:#e34948;--good:#006300;--good-mark:#0ca30c;--critical:#d03b3b;--band:rgba(137,135,129,.14);--accent:#2a78d6}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;
--ink-2:#c3c2b7;--muted:#898781;--grid:#2c2c2a;--axis:#383835;--border:rgba(255,255,255,.10);--series:#3987e5;
--series-soft:rgba(57,135,229,.16);--neg:#e66767;--good:#0ca30c;--good-mark:#0ca30c;--critical:#e66767;--band:rgba(137,135,129,.18);--accent:#3987e5}}
:root[data-theme="dark"]{color-scheme:dark;--page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink-2:#c3c2b7;--muted:#898781;
--grid:#2c2c2a;--axis:#383835;--border:rgba(255,255,255,.10);--series:#3987e5;--series-soft:rgba(57,135,229,.16);--neg:#e66767;
--good:#0ca30c;--good-mark:#0ca30c;--critical:#e66767;--band:rgba(137,135,129,.18);--accent:#3987e5}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--accent)}
header.top{background:var(--surface);border-bottom:1px solid var(--border)}
.wrap{max-width:1180px;margin:0 auto;padding:0 16px}
.brand{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px;padding:18px 0 6px}
.brand h1{font-size:20px;margin:0;font-weight:650}
.brand .sub{color:var(--ink-2);font-size:13px}
nav{display:flex;gap:2px;overflow-x:auto}
nav a{padding:10px 12px;color:var(--ink-2);text-decoration:none;border-bottom:2px solid transparent;white-space:nowrap;font-size:14px}
nav a[aria-current="page"]{color:var(--ink);border-bottom-color:var(--accent);font-weight:600}
main{padding:22px 0 40px}
h2{font-size:17px;margin:30px 0 4px;font-weight:650}
h2:first-child{margin-top:0}
p.lede{color:var(--ink-2);margin:0 0 14px;max-width:820px;font-size:14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:8px}
.tile{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 16px}
.tile .label{color:var(--ink-2);font-size:13px}
.tile .value{font-size:26px;font-weight:650;margin-top:2px;letter-spacing:-.01em}
.tile .note{color:var(--muted);font-size:12px;margin-top:2px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(330px,100%),1fr));gap:14px}
.grid3{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(250px,100%),1fr));gap:12px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 16px;min-width:0}
.card h3{font-size:14px;margin:0 0 6px;font-weight:600}
.card .hint{color:var(--muted);font-size:12px;margin:6px 0 0}
svg.chart{width:100%;height:auto;display:block}
svg .grid{stroke:var(--grid);stroke-width:1}
svg .axis{stroke:var(--axis);stroke-width:1}
svg .tick{fill:var(--muted);font-size:11px;font-variant-numeric:tabular-nums}
svg.small .tick{font-size:10px}
svg .panel-title{fill:var(--ink);font-size:12px;font-weight:600}
svg .bar{fill:var(--series)}
svg .line,svg .step{fill:none;stroke:var(--series);stroke-width:2;stroke-linejoin:round}
svg .dot{fill:var(--series);stroke:var(--surface);stroke-width:2}
svg .market{fill:var(--muted)}
svg .band{fill:var(--band)}
svg .hit{fill:transparent}
svg .mark:hover .bar,svg .mark:hover .dot{opacity:.8}
svg .mark:hover .hit{fill:var(--series-soft)}
.table-wrap{overflow-x:auto;background:var(--surface);border:1px solid var(--border);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:7px 10px;border-bottom:1px solid var(--grid);text-align:left;white-space:nowrap}
th{color:var(--ink-2);font-weight:600;background:var(--surface);position:sticky;top:0}
tr:last-child td{border-bottom:0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
td.wrap{white-space:normal;min-width:200px}
.divcell{min-width:126px}
.divcell>span:last-child{display:inline-block;min-width:58px}
.divbar{display:inline-block;position:relative;width:56px;height:8px;margin-right:6px;vertical-align:middle;background:linear-gradient(var(--axis),var(--axis)) 50% 0/1px 100% no-repeat}
.divfill{position:absolute;top:0;height:100%;border-radius:2px}
.divfill.pos{background:var(--series)}.divfill.neg{background:var(--neg)}
.status{display:inline-flex;align-items:center;gap:6px;font-weight:600}
.status.pass{color:var(--good)}.status.fail{color:var(--critical)}
details{margin-top:8px;font-size:13px}
summary{cursor:pointer;color:var(--ink-2)}
.legend{display:flex;gap:14px;flex-wrap:wrap;color:var(--ink-2);font-size:12px;margin:2px 0 8px}
.legend i{display:inline-block;width:14px;height:3px;border-radius:2px;background:var(--series);vertical-align:middle;margin-right:5px}
.legend i.dotkey{width:6px;height:6px;border-radius:50%;background:var(--muted)}
.legend i.bandkey{height:10px;background:var(--band)}
.caveat{border-left:3px solid var(--axis);padding:8px 12px;color:var(--ink-2);font-size:13px;background:var(--surface);border-radius:0 8px 8px 0;margin:10px 0}
footer{color:var(--muted);font-size:12px;border-top:1px solid var(--border);padding:16px 0 30px}
@media (max-width:600px){.tile .value{font-size:22px}th,td{padding:6px 8px}}
"""

ICON_PASS = '<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
ICON_FAIL = '<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>'


def status(passed: bool) -> str:
    return f'<span class="status pass">{ICON_PASS}Pass</span>' if passed else f'<span class="status fail">{ICON_FAIL}Fail</span>'


@dataclass(frozen=True)
class Context:
    coverage: str
    batches: str
    built_from: str


def page(file_name: str, title: str, body: str, ctx: Context) -> str:
    current = ' aria-current="page"'
    nav = "".join(f'<a href="{f}"{current if f == file_name else ""}>{esc(label)}</a>' for f, label in PAGES)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · Mercury Analytics</title>
<meta name="description" content="Mercury Analytics pricing-intelligence dashboard generated from a DuckDB warehouse (synthetic data).">
<style>{CSS}</style>
</head>
<body>
<header class="top"><div class="wrap">
<div class="brand"><h1>Mercury Analytics</h1><span class="sub">Pricing intelligence · {esc(ctx.coverage)} · synthetic data</span></div>
<nav aria-label="Dashboard pages">{nav}</nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer><div class="wrap">Generated by <code>python -m etl.dashboard</code> from the DuckDB warehouse ({esc(ctx.built_from)}).
Loads recorded in <code>etl_load_state</code>: {esc(ctx.batches)}. All data is synthetic; product names are real public products used for realism, their prices, costs and demand are invented.
Source: <a href="{REPO_URL}">{REPO_URL.removeprefix("https://")}</a>.</div></footer>
</body>
</html>
"""


def table(headers: list[tuple[str, bool]], rows: list[list[str]], numeric_rows_html: bool = False) -> str:
    head = "".join(f'<th class="num">{esc(h)}</th>' if is_num else f"<th>{esc(h)}</th>" for h, is_num in headers)
    body = []
    for row in rows:
        cells = []
        for (_, is_num), cell in zip(headers, row, strict=True):
            if cell.startswith("<td"):
                cells.append(cell)
            else:
                cells.append(f'<td class="num">{cell}</td>' if is_num else f"<td>{cell}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def tile(label: str, value: str, note: str = "") -> str:
    note_html = f'<div class="note">{esc(note)}</div>' if note else ""
    return f'<div class="tile"><div class="label">{esc(label)}</div><div class="value">{esc(value)}</div>{note_html}</div>'


def data_table(columns: list[str], rows: list[tuple]) -> str:
    """Collapsed table view of a chart's data (the accessible alternative to the SVG)."""
    head = "".join(f"<th>{esc(c)}</th>" for c in columns)
    body = "".join("<tr>" + "".join(f"<td>{esc(plain(v))}</td>" for v in row) + "</tr>" for row in rows)
    return f'<details><summary>Show data</summary><div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></details>'


# --------------------------------------------------------------------------- pages

MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def q(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> list[tuple]:
    return con.execute(sql, params or []).fetchall()


def overview_page(con: duckdb.DuckDBPyConnection) -> str:
    totals = q(con, """
        SELECT SUM(orders), SUM(units_sold), SUM(net_revenue), SUM(gross_margin),
               100 * SUM(gross_margin) / SUM(net_revenue), SUM(units_returned), SUM(discounts)
        FROM sales_monthly_performance""")[0]
    orders, units, revenue, margin, margin_pct, returned, discounts = totals
    realization = q(con, "SELECT 100 * SUM(net_revenue) / SUM(list_value) FROM pricing_realized_vs_list")[0][0]
    months = q(con, "SELECT year_number, month_number, net_revenue, gross_margin_pct, orders FROM sales_monthly_performance ORDER BY 1, 2")
    multi_year = len({m[0] for m in months}) > 1
    labels = [MONTH_ABBR[m[1] - 1] + (f" {str(m[0])[2:]}" if multi_year and m[1] == 1 else "") for m in months]
    rev_chart = bar_chart(labels, [float(m[2]) for m in months], lambda v: money(v), "Net revenue by month", axis_fmt=money_short)
    margins = [float(m[3]) for m in months]
    lo, hi = (int(min(margins)) // 2) * 2 - 2, (int(max(margins)) // 2) * 2 + 4
    margin_chart = line_chart(labels, margins, lambda v: f"{v:.1f}%", "Gross margin % by month", lo, hi)

    categories = q(con, """
        SELECT category_group, category, products_sold, units_sold, net_revenue, gross_margin_pct, discount_pct, return_rate_pct
        FROM pricing_margin_by_category ORDER BY net_revenue DESC""")
    share_total = sum(float(c[4]) for c in categories)
    cat_rows = [
        [esc(c[0]), esc(c[1]), num(c[2]), num(c[3]), money(c[4]), pct(100 * float(c[4]) / share_total), pct(c[5], 2), pct(c[6], 2), pct(c[7], 2)]
        for c in categories
    ]
    best = max(months, key=lambda m: m[2])
    worst = min(months, key=lambda m: m[3])
    body = f"""
<h2>Executive overview</h2>
<p class="lede">Sales, margin and returns across every order line in the warehouse. Net revenue is after line discounts; gross margin uses the standard cost valid on each order date.</p>
<div class="tiles">
{tile("Net revenue", money_short(revenue), f"{num(orders)} orders")}
{tile("Gross margin", pct(margin_pct), money_short(margin))}
{tile("Units sold", num(units), f"{num(returned)} returned ({pct(100 * returned / units)})")}
{tile("Price realisation", pct(realization), f"{money_short(discounts)} given as discounts")}
</div>
<div class="grid2">
<div class="card"><h3>Net revenue by month</h3>{rev_chart}<p class="hint">Highest month: {MONTH_ABBR[best[1] - 1]} {best[0]} at {money(best[2])}.</p>
{data_table(["year", "month", "net revenue", "orders"], [(m[0], m[1], m[2], m[4]) for m in months])}</div>
<div class="card"><h3>Gross margin % by month</h3>{margin_chart}<p class="hint">Lowest month: {MONTH_ABBR[worst[1] - 1]} {worst[0]} at {pct(worst[3], 2)}, see the promotion calendar in the README.</p>
{data_table(["year", "month", "gross margin %"], [(m[0], m[1], m[3]) for m in months])}</div>
</div>
<h2>Categories</h2>
<p class="lede">Margin, discount depth and return rate per leaf category, largest first.</p>
{table([("Group", False), ("Category", False), ("Products", True), ("Units", True), ("Net revenue", True), ("Share", True), ("Gross margin", True), ("Discount", True), ("Return rate", True)], cat_rows)}
"""
    return body


def pricing_page(con: duckdb.DuckDBPyConnection) -> str:
    changes = q(con, """
        SELECT COUNT(*), COUNT(DISTINCT product_id),
               COUNT(*) FILTER (WHERE list_price < prev_price), COUNT(*) FILTER (WHERE list_price > prev_price)
        FROM (SELECT product_id, list_price, LAG(list_price) OVER (PARTITION BY product_id ORDER BY valid_from) AS prev_price
              FROM dim_product_prices) WHERE prev_price IS NOT NULL""")[0]
    n_changes, n_products, n_cuts, n_rises = changes
    positions = dict(q(con, "SELECT price_position, COUNT(*) FROM pricing_competitor_price_gap GROUP BY 1"))
    pooled = {
        bool(r[0]): r[1:]
        for r in q(con, """
            SELECT price_change_pct < 0, COUNT(*),
                   100 * (SUM(units_per_day_after) / SUM(units_per_day_before) - 1),
                   MEDIAN(category_units_change_pct), MEDIAN(elasticity_vs_category)
            FROM pricing_price_change_impact GROUP BY 1""")
    }
    impact = q(con, """
        SELECT sku, product_name, category, change_date, change_reason, old_list_price, new_list_price, price_change_pct,
               units_per_day_before, units_per_day_after, units_change_pct, category_units_change_pct,
               revenue_change_pct, elasticity_naive, elasticity_vs_category, promo_days_in_window
        FROM pricing_price_change_impact ORDER BY change_date, sku""")
    scale = max([abs(float(r[10])) for r in impact if r[10] is not None] + [abs(float(r[12])) for r in impact if r[12] is not None] + [1.0])
    scale = min(scale, 100.0)
    impact_rows = [
        [esc(r[3].isoformat()), f"{esc(r[1])}<br><span style='color:var(--muted)'>{esc(r[0])} · {esc(r[2])}</span>", esc(r[4].replace("_", " ").lower()),
         f"{money(r[5], 2)} → {money(r[6], 2)}", pct(r[7], 1, signed=True), f"{float(r[8]):.2f} → {float(r[9]):.2f}",
         diverging_cell(r[10], scale), pct(r[11], 1, signed=True), diverging_cell(r[12], scale), plain(r[13]), plain(r[14])]
        for r in impact
    ]

    trend = q(con, "SELECT week_start, category, avg_price_gap_pct FROM pricing_competitor_gap_trend ORDER BY category, week_start")
    by_cat: dict[str, list[tuple[date, float]]] = defaultdict(list)
    for week, category, gap in trend:
        by_cat[category].append((week, float(gap)))
    all_gaps = [g for series in by_cat.values() for _, g in series]
    lo, hi = min(-6.0, float(int(min(all_gaps)) - 1)), max(10.0, float(int(max(all_gaps)) + 1))
    order = [r[0] for r in q(con, "SELECT category FROM pricing_margin_by_category ORDER BY net_revenue DESC")]
    panels = "".join(
        f'<div class="card">{gap_panel(cat, [w for w, _ in by_cat[cat]], [g for _, g in by_cat[cat]], lo, hi)}</div>' for cat in order if cat in by_cat
    )
    latest_trend = q(con, """
        SELECT category, avg_price_gap_pct, products_above_market, products_observed
        FROM pricing_competitor_gap_trend WHERE week_start = (SELECT MAX(week_start) FROM pricing_competitor_gap_trend)
        ORDER BY category""")

    top = q(con, """
        SELECT v.product_id, p.product_name, COUNT(*) AS versions
        FROM dim_product_prices v JOIN dim_products p USING (product_id)
        GROUP BY ALL HAVING COUNT(*) > 1 ORDER BY versions DESC, product_id LIMIT 6""")
    start, end = q(con, "SELECT MIN(full_date), MAX(full_date) FROM dim_date")[0]
    step_panels = []
    for product_id, name, _ in top:
        versions = [(r[0], r[1], float(r[2])) for r in q(con, "SELECT valid_from, valid_to, list_price FROM dim_product_prices WHERE product_id = ? ORDER BY valid_from", [product_id])]
        market = [(r[0], float(r[1])) for r in q(con, """
            SELECT CAST(date_trunc('week', d.full_date) AS DATE), MEDIAN(f.competitor_price)
            FROM fact_competitor_prices f JOIN dim_date d ON f.observed_date_key = d.date_key
            WHERE f.product_id = ? AND f.availability_status <> 'OUT_OF_STOCK' GROUP BY 1 ORDER BY 1""", [product_id])]
        step_panels.append(f'<div class="card">{price_step_panel(name, versions, market, start, end)}</div>')

    above = q(con, """
        SELECT sku, product_name, category, list_price, median_competitor_price, min_competitor_price, competitors, price_gap_pct
        FROM pricing_competitor_price_gap WHERE price_position = 'ABOVE_MARKET' ORDER BY price_gap_pct DESC""")
    above_rows = [[esc(r[0]), esc(r[1]), esc(r[2]), money(r[3], 2), money(r[4], 2), money(r[5], 2), num(r[6]), pct(r[7], 2, signed=True)] for r in above]

    cuts, rises = pooled.get(True), pooled.get(False)

    def pooled_note(p) -> str:
        if not p:
            return ""
        return f"pooled over {num(p[0])} changes; other products in the category: {pct(p[2], 1, signed=True)} (median)"

    body = f"""
<h2>Price changes</h2>
<p class="lede">List prices are a type 2 slowly changing dimension (<code>dim_product_prices</code>): every change opens a new version and closes the previous one, and each sale is priced from the version valid on its order date.</p>
<div class="tiles">
{tile("List-price changes", num(n_changes), f"{num(n_products)} products repriced")}
{tile("Cuts / increases", f"{num(n_cuts)} / {num(n_rises)}", "excluding cost-only changes")}
{tile("Units after cuts", pct(cuts[1], 1, signed=True) if cuts else "–", pooled_note(cuts))}
{tile("Units after increases", pct(rises[1], 1, signed=True) if rises else "–", pooled_note(rises))}
{tile("Above market now", num(positions.get("ABOVE_MARKET", 0)), f"{num(positions.get('IN_LINE', 0))} in line, {num(positions.get('BELOW_MARKET', 0))} below (latest 4 weeks)")}
</div>
<div class="caveat"><strong>Read with care.</strong> The impact figures compare 21 days before a change with the change day and 20 days after. They are naive before/after estimates, not causal: a product sells a few units a day, so single orders move them, and seasonality, competitor moves and stock are not controlled for beyond the same-category baseline. Median category-adjusted elasticity: {plain(cuts[3]) if cuts else "–"} for cuts, {plain(rises[3]) if rises else "–"} for increases. Changes without a complete 21-day window after them (for example the January 2026 clearance) are not listed yet.</div>

<h2 id="impact">Price-change impact</h2>
<p class="lede">One row per list-price change with complete windows (<code>pricing_price_change_impact</code>).</p>
{table([("Date", False), ("Product", False), ("Reason", False), ("List price", True), ("Change", True), ("Units/day", True), ("Units", True), ("Category units", True), ("Revenue", True), ("Elasticity", True), ("vs category", True)], impact_rows)}
<p class="hint" style="color:var(--muted);font-size:12px">Units/day: 21 days before → change day and 20 days after. Units, Category units and Revenue: % change between the two windows. Elasticity: % change in units ÷ % change in price; "vs category" divides out the change in other products of the same category.</p>

<h2 id="history">List price history</h2>
<p class="lede">Our list price (line, one step per version) against the weekly median competitor price (dots) for the six products with the most changes.</p>
<div class="legend"><span><i></i>Our list price</span><span><i class="dotkey"></i>Competitor median, weekly</span></div>
<div class="grid3">{"".join(step_panels)}</div>

<h2 id="trend">Competitor gap trend</h2>
<p class="lede">Weekly average gap between our list price (valid on the observation date) and the competitor median, by category (<code>pricing_competitor_gap_trend</code>). Above zero means we are dearer. The shaded band is the ±3% "in line" zone; the late-November spike is the competitors' holiday promotion.</p>
<div class="legend"><span><i></i>Average gap %</span><span><i class="bandkey"></i>±3% in line</span></div>
<div class="grid3">{panels}</div>
{data_table(["category", "latest week gap %", "products above market", "products observed"], latest_trend)}

<h2 id="above-market">Products above market</h2>
<p class="lede">Products whose list price is more than 3% above the competitor median over the latest four weeks of observations (<code>pricing_competitor_price_gap</code>).</p>
{table([("SKU", False), ("Product", False), ("Category", False), ("List price", True), ("Competitor median", True), ("Lowest competitor", True), ("Competitors", True), ("Gap", True)], above_rows)}
"""
    return body


def inventory_page(con: duckdb.DuckDBPyConnection) -> str:
    alerts = q(con, """
        SELECT snapshot_date, warehouse_code, sku, product_name, quantity_on_hand, quantity_reserved, quantity_available,
               reorder_point, units_below_reorder_point, cost_to_reach_reorder_point
        FROM inventory_reorder_alerts ORDER BY units_below_reorder_point DESC, warehouse_code, sku""")
    snapshot = alerts[0][0] if alerts else None
    by_wh = q(con, """
        SELECT warehouse_code, COUNT(*), SUM(units_below_reorder_point), SUM(cost_to_reach_reorder_point)
        FROM inventory_reorder_alerts GROUP BY 1 ORDER BY 1""")
    stocked = q(con, """
        SELECT COUNT(*), SUM(quantity_available) FROM fact_inventory_snapshot
        WHERE snapshot_date_key = (SELECT MAX(snapshot_date_key) FROM fact_inventory_snapshot)""")[0]
    chart = bar_chart([r[0] for r in by_wh], [float(r[2]) for r in by_wh], lambda v: f"{v:,.0f} units", "Units short by warehouse")
    rows = [[esc(r[1]), esc(r[2]), esc(r[3]), num(r[4]), num(r[5]), num(r[6]), num(r[7]), num(r[8]), money(r[9])] for r in alerts]
    zero = sum(1 for r in alerts if r[6] <= 0)
    return f"""
<h2>Reorder alerts</h2>
<p class="lede">Stock positions at or below the reorder point in the latest weekly snapshot ({esc(plain(snapshot))}), from <code>inventory_reorder_alerts</code>. Cost to reorder values the shortfall at the standard cost valid on the snapshot date.</p>
<div class="tiles">
{tile("Positions to replenish", num(len(alerts)), f"of {num(stocked[0])} product × warehouse positions")}
{tile("Units short", num(sum(r[8] for r in alerts)), "below reorder point")}
{tile("Cost to reorder", money_short(sum(float(r[9]) for r in alerts)), "at standard cost")}
{tile("Nothing available", num(zero), "positions with 0 available")}
</div>
<div class="grid2">
<div class="card"><h3>Units short by warehouse</h3>{chart}{data_table(["warehouse", "positions", "units short", "cost to reorder"], by_wh)}</div>
<div class="card"><h3>By warehouse</h3>{table([("Warehouse", False), ("Positions", True), ("Units short", True), ("Cost to reorder", True)], [[esc(r[0]), num(r[1]), num(r[2]), money(r[3])] for r in by_wh])}</div>
</div>
<h2>All alerts</h2>
{table([("Warehouse", False), ("SKU", False), ("Product", False), ("On hand", True), ("Reserved", True), ("Available", True), ("Reorder point", True), ("Units short", True), ("Cost to reorder", True)], rows)}
"""


@dataclass(frozen=True)
class PytestSummary:
    total: int
    failed: int
    skipped: int
    by_file: list[tuple[str, int, int]]


def read_junit(path: Path) -> PytestSummary | None:
    if not path.exists():
        return None
    root = ET.parse(path).getroot()
    files: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    total = failed = skipped = 0
    for case in root.iter("testcase"):
        module = (case.get("classname") or "").split(".")
        name = "/".join(module[:2]) + ".py" if len(module) >= 2 else case.get("file", "?")
        bad = case.find("failure") is not None or case.find("error") is not None
        skip = case.find("skipped") is not None
        total += 1
        failed += bad
        skipped += skip
        files[name][0] += 1
        files[name][1] += bad
    return PytestSummary(total, failed, skipped, sorted((f, c[0], c[1]) for f, c in files.items()))


def quality_page(con: duckdb.DuckDBPyConnection, results: list[CheckResult], junit: PytestSummary | None) -> str:
    passed = sum(r.passed for r in results)
    rows = [[esc(r.check.category), esc(r.check.name), num(r.failing_rows), f"<td>{status(r.passed)}</td>"] for r in results]
    state = q(con, """
        SELECT batch_id, load_mode, table_name, rows_inserted, rows_updated, row_count_after, high_watermark
        FROM etl_load_state ORDER BY batch_id, table_name""")
    state_rows = [[esc(r[0]), esc(r[1]), esc(r[2]), num(r[3]), num(r[4]), num(r[5]), esc(plain(r[6]))] for r in state]
    if junit:
        pytest_tiles = tile("pytest suite", f"{num(junit.total - junit.failed - junit.skipped)} / {num(junit.total)}", "passed in this CI run")
        pytest_table = table(
            [("Test file", False), ("Tests", True), ("Failed", True), ("Status", False)],
            [[f"<code>{esc(f)}</code>", num(n), num(bad), f"<td>{status(bad == 0)}</td>"] for f, n, bad in junit.by_file],
        )
        pytest_section = f"""<h2>pytest data-quality suite</h2>
<p class="lede">Result of <code>make test</code> in the same run (JUnit report). The suite builds its own copies of the warehouse: a full refresh, an incremental load and a cumulative full refresh, and checks that the last two are identical.</p>
{pytest_table}"""
    else:
        pytest_tiles = tile("pytest suite", "not run", "no JUnit report found")
        pytest_section = ""
    return f"""
<h2>Data quality</h2>
<p class="lede">Checks re-run on the exact database this site was generated from (<code>etl/checks.py</code>), the pytest suite result, and the load history.</p>
<div class="tiles">
{tile("Warehouse checks", f"{num(passed)} / {num(len(results))}", "passed on the published data")}
{pytest_tiles}
{tile("Loads recorded", num(len({r[0] for r in state})), ", ".join(sorted({f"{r[0]} ({r[1]})" for r in state})))}
</div>
<h2>Checks on the published warehouse</h2>
{table([("Category", False), ("Check", False), ("Failing rows", True), ("Status", False)], rows)}
{pytest_section}
<h2>Load history (<code>etl_load_state</code>)</h2>
<p class="lede">One row per load and table. A full refresh records the month of its latest order as its batch; incremental runs skip batches at or below that watermark and insert only rows that are not already loaded.</p>
{table([("Batch", False), ("Mode", False), ("Table", False), ("Inserted", True), ("Updated", True), ("Rows after", True), ("High watermark", False)], state_rows)}
"""


# --------------------------------------------------------------------------- build


def build_site(db_path: Path, out_dir: Path, junit_path: Path | None = None) -> dict[str, int]:
    """Write the HTML pages to out_dir and return {file name: bytes}."""
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        first, last = q(con, "SELECT MIN(d.full_date), MAX(d.full_date) FROM fact_sales f JOIN dim_date d ON f.order_date_key = d.date_key")[0]
        loads = q(con, "SELECT batch_id, ANY_VALUE(load_mode) FROM etl_load_state GROUP BY 1 ORDER BY 1")
        ctx = Context(
            coverage=f"orders {first:%-d %b %Y} – {last:%-d %b %Y}",
            batches=", ".join(f"{b} ({m})" for b, m in loads),
            built_from=db_path.name,
        )
        results = run_checks(con)
        junit = read_junit(junit_path) if junit_path else None
        bodies = {
            "index.html": overview_page(con),
            "pricing.html": pricing_page(con),
            "inventory.html": inventory_page(con),
            "quality.html": quality_page(con, results, junit),
        }
    finally:
        con.close()
    out_dir.mkdir(parents=True, exist_ok=True)
    titles = dict(PAGES)
    written = {}
    for name, body in bodies.items():
        text = page(name, titles[name], body, ctx)
        (out_dir / name).write_text(text, encoding="utf-8")
        written[name] = len(text.encode("utf-8"))
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    failed = [r.check.name for r in results if not r.passed]
    if failed:
        raise SystemExit(f"dashboard written, but warehouse checks failed: {failed}")
    return written


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate the static Mercury dashboard.")
    parser.add_argument("--db", type=Path, default=get_settings().duckdb_path)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--junit", type=Path, default=DEFAULT_JUNIT, help="pytest JUnit XML to summarise (optional).")
    args = parser.parse_args(argv)
    for name, size in build_site(args.db, args.out, args.junit).items():
        print(f"{args.out / name}  {size:,} bytes")


if __name__ == "__main__":
    main()
