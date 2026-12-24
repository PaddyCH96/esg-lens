"""Standalone, dependency-free charts for a benchmark report."""

from html import escape


def render(report, path):
    rows = report["pairs"]
    n = len(rows)
    sectors = report["statistics"]["sectors"]
    extra = 18 * max(0, len(sectors) - 11)
    height = 1120 + extra
    ink, teal, coral = "#142d42", "#007569", "#b44926"
    svg = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 {height}" '
            f'font-family="sans-serif" fill="{ink}"><rect width="1080" height="{height}" fill="#f2f5f6"/>'
        )
    ]

    def label(x, y, value, size=13, color=ink):
        svg.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{escape(str(value))}</text>'
        )

    def line(x, y, u, v, color="#c6d3d9", width=1):
        svg.append(
            f'<path d="M{x:.1f} {y:.1f}L{u:.1f} {v:.1f}" stroke="{color}" stroke-width="{width}"/>'
        )

    def dot(x, y, color, title):
        svg.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" opacity=".78" fill="{color}">'
            f"<title>{escape(title)}</title></circle>"
        )

    def panel(x, y, title, caption, h=310):
        svg.append(f'<rect x="{x}" y="{y}" width="500" height="{h}" rx="10" fill="white"/>')
        label(x + 22, y + 32, title, 19)
        label(x + 22, y + 55, caption, 12, "#476072")

    def scale(value, lo, hi):
        return (value - lo) / (hi - lo) if hi != lo else 0.5

    rho = report["statistics"]["spearman"]
    coefficient = f"{rho:.3f}" if rho is not None else "undefined"
    label(32, 40, "ESG Lens   /   External agreement", 26)
    label(
        32,
        69,
        f"{rows[0]['provider']}    ·    {n} issuers    ·    Spearman  {coefficient}",
        15,
    )
    panel(
        30,
        90,
        "01   Score comparison",
        "Horizontal  ESG Lens     ·     Vertical  external score (raw)",
        310 + extra,
    )
    panel(
        550,
        90,
        "02   Sector agreement",
        "Spearman by sector    ·    n in parentheses    ·    undefined shown as —",
        310 + extra,
    )
    lo, hi = min(r["score"] for r in rows), max(r["score"] for r in rows)
    for i in range(5):
        x = 100 + 95 * i
        y = 360 - 45 * i
        line(x, 180, x, 360)
        line(100, y, 480, y)
        label(x - 8, 382, i * 25)
        label(48, y + 4, f"{lo + (hi - lo) * i / 4:.1f}")
    for r in rows:
        dot(100 + 3.8 * r["composite"], 360 - 180 * scale(r["score"], lo, hi), teal, r["ticker"])
    for i, (sector, stats) in enumerate(sectors.items()):
        y = 176 + 18 * i
        label(568, y, f"{sector} ({stats['n']})", 12)
        line(754, y - 4, 978, y - 4)
        line(866, y - 10, 866, y + 2, ink)
        value = stats["spearman"]
        if value is not None:
            line(866, y - 4, 866 + 112 * value, y - 4, teal if value >= 0 else coral, 6)
        label(986, y, "—" if value is None else f"{value:+.2f}")
    y = 420 + extra
    panel(
        30,
        y,
        "03   Largest rank gaps",
        "ESG Lens minus external percentile    ·    percentage points",
    )
    panel(
        550, y, "04   Score distribution", "ESG Lens    ·    number of companies per 10-point band"
    )
    for i, r in enumerate(sorted(rows, key=lambda a: -abs(a["gap_pp"]))[:10]):
        v = y + 85 + 21 * i
        gap = r["gap_pp"]
        label(54, v, r["ticker"])
        line(285, v - 5, 285 + 1.65 * gap, v - 5, teal if gap >= 0 else coral, 9)
        label(458, v, f"{gap:+.1f}")
    bins = [0] * 10
    for r in rows:
        bins[min(9, int(r["composite"] / 10))] += 1
    for i, count in enumerate(bins):
        x = 590 + 45 * i
        top = y + 262 - 164 * count / max(bins)
        line(x, y + 262, x, top, teal, 30)
        label(x - 6, top - 9, count)
        label(x - 10, y + 284, i * 10)
    y += 330
    panel(
        30,
        y,
        "05   Confidence and disagreement",
        "Horizontal  confidence    ·    Vertical  absolute percentile gap",
    )
    panel(
        550,
        y,
        "06   Highest and lowest ESG Lens scores",
        "Within-sample percentiles    ·    teal  ESG Lens    ·    orange  external",
    )
    for i in range(5):
        line(100, y + 270 - 45 * i, 480, y + 270 - 45 * i)
        label(50, y + 274 - 45 * i, i * 25)
        label(90 + 95 * i, y + 290, f"{i / 4:.2f}")
    for r in rows:
        dot(100 + 380 * r["confidence"], y + 270 - 1.8 * abs(r["gap_pp"]), coral, r["ticker"])
    ordered = sorted(rows, key=lambda a: -a["composite"])
    k = min(n // 2, 5)
    for i, r in enumerate(ordered[:k] + ordered[-k:]):
        v = y + 85 + 20 * i + (12 if i >= k else 0)
        label(570, v, r["ticker"])
        a, b = [(r[key] - 1) * 100 / (n - 1) for key in ("lens_rank", "external_rank")]
        line(640 + 3 * a, v - 5, 640 + 3 * b, v - 5, ink)
        dot(640 + 3 * a, v - 5, teal, r["ticker"])
        dot(640 + 3 * b, v - 5, coral, r["ticker"])
        label(950, v, f"{a:.0f} / {b:.0f}")
    label(
        32,
        height - 20,
        "Higher percentile = better on either scale. Equal scores share the average rank.",
    )
    path.write_text("\n".join(svg) + "\n</svg>\n")
