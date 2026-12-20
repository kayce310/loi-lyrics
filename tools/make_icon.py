#!/usr/bin/env python3
"""Draws the Lời app icon (assets/loi.ico + assets/loi-256.png).

Pure standard library: shapes are evaluated per sub-pixel and written as PNG,
then wrapped into a multi-resolution .ico file.
"""

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SIZE = 256
SS = 3  # supersampling

# colours
C_START = (167, 139, 250)   # #a78bfa
C_END = (34, 211, 238)      # #22d3ee
C_GLYPH = (13, 16, 23)


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def in_poly(px, py, pts):
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > py) != (yj > py):
            x_cross = (xj - xi) * (py - yi) / (yj - yi) + xi
            if px < x_cross:
                inside = not inside
        j = i
    return inside


def rot_rect(px, py, cx, cy, hw, hh, deg):
    a = math.radians(deg)
    dx, dy = px - cx, py - cy
    rx = dx * math.cos(a) + dy * math.sin(a)
    ry = -dx * math.sin(a) + dy * math.cos(a)
    return abs(rx) <= hw and abs(ry) <= hh


def rot_ellipse(px, py, cx, cy, rx_, ry_, deg):
    a = math.radians(deg)
    dx, dy = px - cx, py - cy
    ex = dx * math.cos(a) + dy * math.sin(a)
    ey = -dx * math.sin(a) + dy * math.cos(a)
    return (ex / rx_) ** 2 + (ey / ry_) ** 2 <= 1.0


def rounded_rect(px, py, x0, y0, x1, y1, r):
    if px < x0 or px > x1 or py < y0 or py > y1:
        return False
    cx = min(max(px, x0 + r), x1 - r)
    cy = min(max(py, y0 + r), y1 - r)
    return (px - cx) ** 2 + (py - cy) ** 2 <= r * r


def build_glyph_polys():
    """Beamed double eighth note, coordinates in a 0..256 box."""
    s = 256.0
    polys = []

    def P(x, y):
        return (x * s, y * s)

    # note heads: ellipses approximated by polygons
    def ellipse(cx, cy, rx, ry, deg, steps=36):
        pts = []
        a = math.radians(deg)
        for i in range(steps):
            t = 2 * math.pi * i / steps
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(a) - ey * math.sin(a), cy + ex * math.sin(a) + ey * math.cos(a)))
        return [P(x, y) for x, y in pts]

    polys.append(ellipse(0.345, 0.705, 0.125, 0.092, -24))
    polys.append(ellipse(0.665, 0.625, 0.125, 0.092, -24))
    # stems
    stem_w = 0.040
    lx = 0.345 + 0.086
    rx = 0.665 + 0.086
    polys.append([P(lx - stem_w, 0.70), P(lx + stem_w, 0.70), P(lx + stem_w, 0.335), P(lx - stem_w, 0.335)])
    polys.append([P(rx - stem_w, 0.62), P(rx + stem_w, 0.62), P(rx + stem_w, 0.245), P(rx - stem_w, 0.245)])
    # slanted beam
    polys.append([P(lx - stem_w, 0.340), P(rx + stem_w, 0.248), P(rx + stem_w, 0.338), P(lx - stem_w, 0.430)])
    return polys


def render(size):
    polys = build_glyph_polys()
    pads = []
    for p in polys:
        xs = [q[0] for q in p]
        ys = [q[1] for q in p]
        pads.append((min(xs) - 2, min(ys) - 2, max(xs) + 2, max(ys) + 2))
    radius = size * 0.227
    rows = []
    scale = SIZE / size if size != SIZE else 1.0
    for gy in range(size):
        row = bytearray()
        for gx in range(size):
            acc_r = acc_g = acc_b = acc_a = 0.0
            for sy in range(SS):
                for sx in range(SS):
                    x = (gx + (sx + 0.5) / SS) * scale
                    y = (gy + (sy + 0.5) / SS) * scale
                    if not rounded_rect(x, y, 1.5, 1.5, SIZE - 1.5, SIZE - 1.5, radius):
                        continue
                    in_glyph = False
                    for pts, (x0, y0, x1, y1) in zip(polys, pads):
                        if x0 <= x <= x1 and y0 <= y <= y1 and in_poly(x, y, pts):
                            in_glyph = True
                            break
                    if in_glyph:
                        r, g, b = C_GLYPH
                    else:
                        t = max(0.0, min(1.0, (x * 0.55 + y * 0.45) / SIZE))
                        r, g, b = mix(C_START, C_END, t)
                    acc_r += r
                    acc_g += g
                    acc_b += b
                    acc_a += 255
            n = SS * SS
            a = acc_a / n
            if a <= 0:
                row += bytes((0, 0, 0, 0))
            else:
                # un-premultiply colour
                row += bytes((int(acc_r / n), int(acc_g / n), int(acc_b / n), int(a)))
        rows.append(bytes(row))
    return rows


def png_chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def encode_png(size, rows):
    raw = b"".join(b"\x00" + r for r in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + png_chunk(b"IDAT", zlib.compress(raw, 9))
        + png_chunk(b"IEND", b"")
    )


def main():
    ASSETS.mkdir(exist_ok=True)
    base = render(SIZE)
    (ASSETS / "loi-256.png").write_bytes(encode_png(SIZE, base))

    sizes = [256, 64, 48, 32, 16]
    images = []
    for s in sizes:
        rows = render(s)
        # resample simple box filter from base for non-256 sizes? render() draws at target size directly.
        images.append((s, encode_png(s, rows)))

    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    payload = b""
    for s, data in images:
        w = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", w, w, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        payload += data
    (ASSETS / "loi.ico").write_bytes(header + entries + payload)
    print("wrote", ASSETS / "loi.ico", (ASSETS / "loi.ico").stat().st_size, "bytes")


if __name__ == "__main__":
    main()
