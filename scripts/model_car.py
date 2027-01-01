"""Draws the simple car from "What makes a lap fast" as a technical drawing, with what each property is worth.

Run it again when the fitted car changes: python scripts/model_car.py
It writes docs/assets/model-car.svg and a narrow copy for phones, and build_site.py puts both on the page.
"""

import csv
from pathlib import Path

from home_screen import ARMS, BODY, SEAT, WHEELS

ROOT = Path(__file__).parents[1]
RESULTS = ROOT / "projects" / "09-what-makes-a-lap-fast" / "lap-time-simulation" / "results"
INK, SOFT, BLUE, GROUND, PALE = "#121414", "#414543", "#3d4dff", "#d9dbd7", "#eef0ec"
FRONT, REAR, SIDE = 17.2, -18.8, 10  # axles and the outside of the tyres, in tenths of a metre


def notes() -> list[tuple[str, str, str, tuple[float, float]]]:
    """Name, value, what 1% is worth, and the place on the car each one points at."""
    car = {row["Property"]: float(row["Value"]) for row in csv.DictReader((RESULTS / "car.csv").open())}
    gains = list(csv.DictReader((RESULTS / "sensitivity.csv").open()))

    def worth(name: str, change: str) -> str:
        values = [float(row[name]) for row in gains]
        return f"1% {change} saves {min(values):.2f} to {max(values):.2f} s a lap"

    return [
        ("Downforce", f"{car['downforce']:.1f} m² lift area", worth("downforce", "more"), (-25.5, -4)),
        ("Mass", f"{car['mass']:.0f} kg with driver and fuel", worth("mass", "less"), (3, -1)),
        ("Grip", f"{car['grip']:.1f} times the load on the tyres", worth("grip", "more"), (FRONT, -8.2)),
        ("Power", f"{car['power'] / 1000:.0f} kW, or {car['power'] / 745.7:.0f} hp, at the wheels", worth("power", "more"), (-9, 2)),
        ("Drag", f"{car['drag']:.1f} m² drag area", worth("drag", "less"), (24, 6)),
    ]


def line(d: str, width: float = 1.2, colour: str = INK) -> str:
    return f'<path class="pen" pathLength="1" d="{d}" fill="none" stroke="{colour}" stroke-width="{width}"/>'


def words(x: float, y: float, text: str, size: int = 13, colour: str = INK, weight: int = 400, anchor: str = "start") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="Plus Jakarta Sans,system-ui,sans-serif" font-size="{size}" font-weight="{weight}" '
            f'fill="{colour}" text-anchor="{anchor}">{text}</text>')


def drawing(x: float, y: float, scale: float) -> str:
    """The car seen from above, with its centre line and its two measured sizes."""
    thin = 1.3 / scale
    parts = "".join(f'<path class="pen" pathLength="1" d="{d}" fill="{fill}" stroke="{INK}" stroke-width="{thin:.3f}" stroke-linejoin="round"/>'
                    for d, fill in ((ARMS, "none"), *((f"M{w}", INK) for w in WHEELS.split("M")[1:]), *((f"M{b}", PALE) for b in BODY.split("M")[1:]), (SEAT, INK)))
    low, right = y + 12.5 * scale, x + 31 * scale
    front, rear, top, bottom = x + FRONT * scale, x + REAR * scale, y - SIDE * scale, y + SIDE * scale
    beside = front + 4.4 * scale
    centre = f'<path d="M{x - 30 * scale:.1f} {y}H{x + 30 * scale:.1f}" stroke="{SOFT}" stroke-width="1" stroke-dasharray="14 4 3 4"/>'
    return (f'{centre}<g transform="translate({x} {y}) scale({scale})">{parts}</g>'
            + line(f"M{rear:.1f} {bottom + 4:.1f}V{low + 6:.1f}M{front:.1f} {bottom + 4:.1f}V{low + 6:.1f}M{rear:.1f} {low:.1f}H{front:.1f}", 1)
            + line(f"M{rear + 7:.1f} {low - 4:.1f}L{rear:.1f} {low:.1f}L{rear + 7:.1f} {low + 4:.1f}M{front - 7:.1f} {low - 4:.1f}L{front:.1f} {low:.1f}L{front - 7:.1f} {low + 4:.1f}", 1)
            + line(f"M{beside:.1f} {top:.1f}H{right + 6:.1f}M{beside:.1f} {bottom:.1f}H{right + 6:.1f}M{right:.1f} {top:.1f}V{bottom:.1f}", 1)
            + line(f"M{right - 4:.1f} {top + 7:.1f}L{right:.1f} {top:.1f}L{right + 4:.1f} {top + 7:.1f}M{right - 4:.1f} {bottom - 7:.1f}L{right:.1f} {bottom:.1f}L{right + 4:.1f} {bottom - 7:.1f}", 1))


def wide() -> str:
    x, y, s = 500, 262, 9.5
    low, right = y + 12.5 * s, x + 31 * s
    out = [drawing(x, y, s), words(x - 7.4 * s, low + 17, "3.6 m between the axles, the 2024 limit"),
           words(right + 12, y + 4, "2.0 m wide")]
    places = [(40, 30), (395, 30), (750, 30), (230, 440), (650, 440)]
    for (name, value, gain, (px, py)), (tx, ty) in zip(notes(), places):
        cx, cy = x + px * s, y + py * s
        edge = ty + 52 if ty < y else ty - 20
        out.append(line(f"M{tx} {edge}H{tx + 250}M{cx:.1f} {edge}V{cy:.1f}") if tx <= cx <= tx + 250
                   else line(f"M{tx} {edge}H{tx + 250}L{cx:.1f} {cy:.1f}" if cx > tx + 250 else f"M{tx + 250} {edge}H{tx}L{cx:.1f} {cy:.1f}"))
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="{BLUE}" stroke="{PALE}" stroke-width="1.5"/>')
        out.append(words(tx, ty, name, 17, weight=600) + words(tx, ty + 21, value) + words(tx, ty + 40, gain, colour=SOFT))
    return sheet(1040, 500, out)


def narrow() -> str:
    x, y, s = 150, 74, 5.0
    low, right = y + 12.5 * s, x + 31 * s
    out = [drawing(x, y, s), words(x - .8 * s, low + 17, "3.6 m between the axles, the 2024 limit", anchor="middle"), words(right + 8, y + 4, "2.0 m")]
    for n, (name, value, gain, (px, py)) in enumerate(notes(), 1):
        cx, cy, ty = x + px * s, y + py * s, 196 + (n - 1) * 66
        for bx, by in ((cx, cy), (11, ty - 5)):
            out.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="9" fill="{BLUE}"/>' + words(bx, by + 4.5, str(n), 12, "#fff", 600, "middle"))
        out.append(words(30, ty, name, 16, weight=600) + words(30, ty + 19, value, 14) + words(30, ty + 37, gain, 14, SOFT))
    return sheet(358, 512, out)


def sheet(width: int, height: int, parts: list[str]) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}"><rect width="{width}" height="{height}" fill="{GROUND}"/>'
            + "".join(parts) + "</svg>\n")


if __name__ == "__main__":
    assets = ROOT / "docs" / "assets"
    (assets / "model-car.svg").write_text(wide(), encoding="utf-8")
    (assets / "phone" / "model-car.svg").write_text(narrow(), encoding="utf-8")
