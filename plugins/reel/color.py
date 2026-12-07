"""Sony S-Log3 / S-Gamut3.Cine -> Rec.709 as a 3D LUT (.cube), built from the published formulas.

One conversion for every output: the express render applies the .cube with FFmpeg ``lut3d``,
the Resolve bridge puts the same file on each clip, and the editor preview runs the same math
(``apps/desktop/src/lib/color.ts``, shared test vectors keep the two in step). Our own LUT, so
there is nothing to license; it is a neutral base the editor can grade further in Resolve.

Input is full-range RGB as FFmpeg/Resolve/the browser decode legal-range video (code value
64 -> 0.0, 940 -> 1.0).
"""

from __future__ import annotations

from pathlib import Path

# S-Gamut3.Cine -> ITU-R BT.709 primaries (linear light, white preserved: rows sum to 1).
MATRIX = (
    (1.6269474, -0.5401385, -0.0868089),
    (-0.1785155, 1.4179409, -0.2394254),
    (-0.0444361, -0.1959199, 1.2403560),
)
GAIN = 1.4  # scene-linear pre-gain: 18 % grey lands at ~44 % on Rec.709
WHITE = 8.0  # linear value that reaches display white (soft shoulder, no hard clip)
CUBE_SIZE = 33


def slog3_to_linear(x: float) -> float:
    """S-Log3 OETF inverse (Sony technical summary); ``x`` full-range 0..1."""
    cv = x * 876 + 64  # 10-bit code value
    if cv >= 171.2102946929:
        return 10 ** ((cv - 420) / 261.5) * 0.19 - 0.01
    return (cv - 95) * 0.01125 / (171.2102946929 - 95)


def tone(lin: float, exposure: float = 0.0) -> float:
    """Extended Reinhard shoulder on scene-linear light (``exposure`` in stops)."""
    x = max(0.0, lin * GAIN * 2.0**exposure)
    return x * (1 + x / (WHITE * WHITE)) / (1 + x)


def rec709_oetf(v: float) -> float:
    v = min(max(v, 0.0), 1.0)
    return 4.5 * v if v < 0.018 else 1.099 * v**0.45 - 0.099


def convert(rgb: tuple[float, float, float], exposure: float = 0.0) -> tuple[float, float, float]:
    """One S-Log3 RGB triplet (0..1) -> Rec.709 RGB (0..1)."""
    lin = [slog3_to_linear(c) for c in rgb]
    out = []
    for row in MATRIX:
        v = row[0] * lin[0] + row[1] * lin[1] + row[2] * lin[2]
        out.append(rec709_oetf(tone(v, exposure)))
    return out[0], out[1], out[2]


def cube_text(exposure: float = 0.0, size: int = CUBE_SIZE) -> str:
    """The LUT in the .cube format (red changes fastest)."""
    lines = [
        f'TITLE "StudioFlow S-Log3 S-Gamut3.Cine to Rec.709 ({exposure:+.2f} EV)"',
        f"LUT_3D_SIZE {size}",
        "DOMAIN_MIN 0.0 0.0 0.0",
        "DOMAIN_MAX 1.0 1.0 1.0",
    ]
    n = size - 1
    for b in range(size):
        for g in range(size):
            for r in range(size):
                o = convert((r / n, g / n, b / n), exposure)
                lines.append(f"{o[0]:.6f} {o[1]:.6f} {o[2]:.6f}")
    return "\n".join(lines) + "\n"


def write_cube(path: Path, exposure: float = 0.0) -> Path:
    path.write_text(cube_text(exposure), encoding="ascii")
    return path
