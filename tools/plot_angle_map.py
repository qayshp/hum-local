"""Regenerate evidence/angle-map.svg from the portable HE1 engine observations."""

from itertools import groupby
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hum_local.angle_guidance import GUIDED_SEQUENCE, _GRID


INK = "#102f45"
MUTED = "#465f71"
FIT = "#00796e"
MISS = "#e7eef2"


def runs(row, bit):
    # Split the -180° sample over both edges. Its right half repeats at +180°.
    x = 0
    for fits, cells in groupby((*row, row[0]), lambda mask: bool(mask & bit)):
        end = x + len(list(cells))
        if fits:
            yield max(0, 2 * x - 1), min(360, 2 * end - 1)
        x = end


def region(bit):
    # One SVG unit per degree. The first and last rows are centred at ±88°.
    return "".join(
        f"M{left} {2 * y}H{right}v2H{left}Z"
        for y, row in enumerate(reversed(_GRID))
        for left, right in runs(row, bit)
    )


def label(zone):
    jaw = "Upper" if zone.startswith("Up") else "Lower"
    area = {"Inc": "front", "MolLe": "left molars", "MolRi": "right molars"}[zone[2:-3]]
    face = {"Ext": "outer", "Int": "inner", "Occ": "chewing"}[zone[-3:]]
    return f"{jaw} {area} · {face}"


def render():
    if ((GUIDED_SEQUENCE[3], GUIDED_SEQUENCE[7]) != ("UpMolRiOcc", "UpMolLeOcc")
            or region(1 << 3) != region(1 << 7)):
        raise ValueError("Recheck the comparison of the upper chewing surfaces.")
    poses = sum(map(len, _GRID))
    shared = sum(mask.bit_count() > 1 for row in _GRID for mask in row)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1300" height="980" '
        'viewBox="0 0 1300 980" role="img" aria-labelledby="title desc" '
        f'font-family="Arial, sans-serif" font-size="16" fill="{INK}">',
        '<title id="title">HE1 prompt angle compatibility</title>',
        '<desc id="desc">Each chart shows which simulated handle poses the Android engine '
        'accepted for one prompt. Roll increases from −180° to +180° to the right and pitch '
        'increases from −88° to +88° upward. Both upper chewing surfaces have identical '
        'results. An angle cannot establish mouth location.</desc>',
        '<rect width="1300" height="980" fill="white"/>',
        '<text x="44" y="53" font-weight="bold" font-size="35">HE1 prompt angle compatibility</text>',
        f'<text x="45" y="87" font-size="19" fill="{MUTED}">Android 2.27.0 · '
        f'{poses:,} simulated poses per prompt · 2° steps</text>',
        f'<rect x="892" y="34" width="24" height="18" fill="{FIT}"/>',
        '<text x="926" y="50" font-size="18">Angle fits</text>',
        f'<rect x="1045" y="34" width="24" height="18" fill="{MISS}" stroke="#a8bbc6"/>',
        '<text x="1079" y="50" font-size="18">Angle does not fit</text>',
        f'<text x="892" y="87" font-size="18" fill="{MUTED}">Angle fit only. Location is unknown.</text>',
    ]
    for index, zone in enumerate(GUIDED_SEQUENCE):
        row, col = divmod(index, 4)
        number = f"{index + 1:02}"
        bit = 1 << index
        accepted = sum(bool(mask & bit) for line in _GRID for mask in line)
        svg.extend([
            f'<g transform="translate({80 + col * 304} {146 + row * 196})">',
            f'<title>{label(zone)}. Accepted {accepted:,} of {poses:,} poses.</title>',
            f'<text y="-13" fill="{FIT}" font-weight="bold">{number}</text>',
            f'<text x="28" y="-13" font-weight="bold">{label(zone)}</text>',
            '<g transform="scale(.75)" shape-rendering="crispEdges">',
            f'<rect width="360" height="178" fill="{MISS}"/>',
            f'<path fill="{FIT}" d="{region(bit)}"/>',
            '</g>',
            '<path d="M135 0V133.5M0 66.75H270" stroke="#17374e" stroke-opacity=".46" '
            'stroke-dasharray="4 4" fill="none"/>',
        ])
        if col == 0:
            svg.append(f'<g text-anchor="end" fill="{MUTED}">')
            for y, value in [(6, "+88°"), (72, "0°"), (138, "−88°")]:
                svg.append(f'<text x="-8" y="{y}">{value}</text>')
            svg.append('</g>')
        if row == 3:
            svg.append('<path d="M0 134v5M67.5 134v5M135 134v5M202.5 134v5M270 134v5" '
                       f'stroke="{MUTED}"/>')
            svg.append(f'<g text-anchor="middle" fill="{MUTED}">')
            svg.append('<text y="158" text-anchor="start">−180°</text>')
            for x, value in [(67.5, "−90°"), (135, "0°"), (202.5, "+90°")]:
                svg.append(f'<text x="{x}" y="158">{value}</text>')
            svg.append('<text x="270" y="158" text-anchor="end">+180°</text>')
            svg.append('</g>')
        svg.append('</g>')
    svg.extend([
        '<g font-size="18" text-anchor="middle" font-weight="bold">',
        '<text transform="translate(20 507) rotate(-90)">Pitch</text>',
        '<text x="671" y="920">Roll</text>',
        '</g>',
        '<rect y="934" width="1300" height="46" fill="#eff8f6"/>',
        f'<text x="650" y="964" text-anchor="middle" font-size="19">'
        f'{shared:,} poses fit multiple prompts. Both upper chewing surfaces (04 and 08) '
        'accept exactly the same poses.</text>',
        '</svg>',
    ])
    return "\n".join(svg) + "\n"


if __name__ == "__main__":
    (ROOT / "evidence" / "angle-map.svg").write_text(render(), encoding="utf-8", newline="\n")
