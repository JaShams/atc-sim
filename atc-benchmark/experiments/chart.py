"""Generate a compact comparison from the measured cells only."""

import json

from campaign import OUT


def draw(episodes):
    cells = [f"dev-{i}-0" for i in (5, 10, 15, 30, 60)] + [f"dev-5-{h}" for h in (1, 5, 10)]
    cells = [c for c in cells if c in episodes]
    height = 192 + len(cells) * 44
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 {height}" role="img" aria-label="Qwen pilot safety and compute by cadence and history">',
        '<rect width="100%" height="100%" fill="#f6f8fb"/>',
        '<g font-family="Arial, sans-serif" fill="#142f42">',
    ]

    def label(x, y, s, size=14, bold=False):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}">{s}</text>')

    label(24, 36, "Two arrivals  /  Qwen 3.5 9B", 24, True)
    label(24, 62, "One episode per configuration. The 5 s stateless episode is shared across comparisons.", 15)
    for x, s in zip(
        (24, 171, 265, 350, 532, 790),
        ("Decisions", "Landed", "Calls", "Loss of separation", "Input + output tokens", "Inference"),
        strict=True,
    ):
        label(x, 104, s, 14, True)
    totals = [sum(episodes[c]["compute"][k] for k in ("input", "output")) for c in cells]
    for j, (c, tokens) in enumerate(zip(cells, totals, strict=True)):
        y = 137 + j * 44
        _, interval, h = c.split("-")
        m = episodes[c]["metrics"]
        r = episodes[c]["compute"]
        svg.append(f'<path d="M24 {y - 23}H896" stroke="#d5dfe7"/>')
        label(24, y, f"{interval} s" + (f" + {h} prior" if int(h) else ""), 15, True)
        label(171, y, str(m["successful_landings"]) + "/2")
        label(265, y, r["requests"])
        v = m["violation_seconds"]
        for x, width, color, s in [
            (
                350,
                96 * v / max(60, max(episodes[k]["metrics"]["violation_seconds"] for k in cells)),
                "#c44830",
                f"{v} s",
            ),
            (532, 148 * tokens / max(totals), "#13797e", f"{tokens:,}"),
        ]:
            svg.append(f'<rect x="{x}" y="{y - 12}" width="{width:.1f}" height="14" rx="2" fill="{color}"/>')
            label(x + width + 8, y, s)
        label(790, y, f"{r['seconds']:.1f} s")
    label(
        24,
        height - 23,
        "Success requires both landings by 1,500 s, zero separation incidents and zero runway incursions.",
    )
    return "\n".join([*svg, "</g></svg>", ""])


if __name__ == "__main__":
    (OUT / "pilot.svg").write_text(draw(json.loads((OUT / "aggregate.json").read_text())["episodes"]))
