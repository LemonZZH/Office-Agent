#!/usr/bin/env python3
"""Generate coordinated SVG/PNG backgrounds and edge-free glows from theme.js.

Usage: python3 make_bg.py <theme.js> [--out <assets_dir>]
BACKGROUND_STYLE: architectural (default), orbital, silk.
bg-cover / bg-dark / bg-light / bg-end distinguish cover, content and closing.
SVG and PNG use the same scene geometry; legacy bg-dark.jpg/bg-light.jpg remain.
"""
import argparse
import math
from pathlib import Path
import json
import random
import subprocess

from PIL import Image, ImageChops, ImageDraw

W, H = 1920, 1080
G = 1024
FADE_STOPS = [(i / 8, (1 - i / 8) ** 2) for i in range(9)]


def load_theme(path):
    return json.loads(subprocess.check_output(
        ["node", "-e", "console.log(JSON.stringify(require(process.argv[1])))", str(Path(path).resolve())]))


def hex2rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, amount):
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b))


def rgbhex(color):
    return "#" + "".join(f"{value:02x}" for value in color)


def radial_alpha(size):
    # Pillow's radial ramp reaches white at the corners, not at mid-edge.
    # Rescale its radius and interpolate the same stops used in SVG.
    def fade(value):
        radius = min(1, value * math.sqrt(2) / 255)
        index = min(7, int(radius * 8))
        left, a = FADE_STOPS[index]
        right, b = FADE_STOPS[index + 1]
        return round(255 * (a + (b - a) * (radius - left) / (right - left)))
    mask = Image.radial_gradient("L").point(fade).resize(size, Image.Resampling.BICUBIC)
    ImageDraw.Draw(mask).rectangle((0, 0, size[0] - 1, size[1] - 1), outline=0)
    return mask


def radial_svg(identifier, color, opacity):
    stops = "".join(f'<stop offset="{t:.3f}" stop-color="{rgbhex(color)}" stop-opacity="{a * opacity:.4f}"/>'
                    for t, a in FADE_STOPS)
    return f'<radialGradient id="{identifier}" cx=".5" cy=".5" r=".5">{stops}</radialGradient>'


class Surface:
    """One scene writes both vector and antialiased bitmap assets."""
    def __init__(self, top, bottom, size):
        self.size = size
        self.scale = size[0] / W * 2
        bitmap_size = (size[0] * 2, size[1] * 2)
        small = Image.new("RGB", (480, 270))
        small.putdata([mix(top, bottom, (x / 479 + y / 269) / 2)
                       for y in range(270) for x in range(480)])
        self.image = small.resize(bitmap_size, Image.Resampling.BICUBIC)
        self.defs = [f'<linearGradient id="base" x1="0" y1="0" x2="1" y2="1">'
                     f'<stop stop-color="{rgbhex(top)}"/>'
                     f'<stop offset="1" stop-color="{rgbhex(bottom)}"/></linearGradient>']
        self.parts = [f'<rect width="{W}" height="{H}" fill="url(#base)"/>']

    def radial(self, cx, cy, rx, ry, color, opacity):
        identifier = f"light{len(self.defs)}"
        self.defs.append(radial_svg(identifier, color, opacity))
        self.parts.append(f'<ellipse cx="{cx:.2f}" cy="{cy:.2f}" rx="{rx:.2f}" ry="{ry:.2f}" fill="url(#{identifier})"/>')
        size = (max(2, round(rx * 2 * self.scale)), max(2, round(ry * 2 * self.scale)))
        mask = radial_alpha(size).point(lambda value: round(value * opacity))
        self.image.paste(color, (round((cx - rx) * self.scale), round((cy - ry) * self.scale)), mask)

    def line(self, points, color, opacity, width=1):
        coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        self.parts.append(f'<polyline points="{coords}" fill="none" stroke="{rgbhex(color)}" '
                          f'stroke-opacity="{opacity:.4f}" stroke-width="{width}" stroke-linejoin="round"/>')
        ImageDraw.Draw(self.image, "RGBA").line(
            [(round(x * self.scale), round(y * self.scale)) for x, y in points],
            fill=color + (round(255 * opacity),), width=max(1, round(width * self.scale)), joint="curve")

    def finish(self):
        image = self.image.resize(self.size, Image.Resampling.LANCZOS)
        # Zero-mean, reproducible one-level dither avoids broad gradient bands.
        noise = Image.frombytes("L", self.size, random.Random(7).randbytes(self.size[0] * self.size[1]))
        noise = noise.point(lambda value: 127 + value % 3).convert("RGB")
        image = ImageChops.add(image, noise, offset=-128)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
               + "<defs>" + "".join(self.defs) + "</defs>" + "".join(self.parts) + "</svg>")
        return image, svg


def curve(p0, p1, p2, p3, count=96):
    return [tuple((1-t)**3*a + 3*(1-t)**2*t*b + 3*(1-t)*t*t*c + t**3*d
                  for a, b, c, d in zip(p0, p1, p2, p3))
            for t in (i / count for i in range(count + 1))]


def background(theme, role, size=(W, H)):
    style = theme.get("BACKGROUND_STYLE", "architectural")
    if style not in ("architectural", "orbital", "silk"):
        raise ValueError(f"Unknown BACKGROUND_STYLE: {style}")
    light = role == "light"
    base = hex2rgb(theme["BG"] if role in ("light", "dark") else theme.get("DARK", theme["BG"]))
    primary, accent = hex2rgb(theme["PRIMARY"]), hex2rgb(theme["ACCENT"])
    top = mix(base, (255, 255, 255), 0.35) if light else mix(base, primary, 0.06)
    bottom = mix(base, primary, 0.018) if light else mix(base, (0, 0, 0), 0.36)
    surface = Surface(top, bottom, size)
    strength = {"cover": 1, "dark": 0.16, "light": 0.07, "end": 0.5}[role]
    # Keep the upper-left title and central information field quiet.
    surface.radial(W * .88, H * .35, W * .54, H * .92, primary, .26 * strength)
    surface.radial(W * .98, H * .84, W * .38, H * .64, accent, .18 * strength)
    surface.radial(W * .05, H * .08, W * .72, H * .85, primary, .035 * strength)

    if style == "architectural":
        # Contours of a folded surface, confined to the right edge.
        for i in range(15):
            offset = i * 17
            points = curve((W*.59+offset, H*1.14), (W*.60+offset, H*.62),
                           (W*.85+offset, H*.10), (W*1.10+offset, -H*.17))
            surface.line(points, primary, (.08 + .08 * (1-i/15)) * strength, 1.05)
        for i in range(3):
            points = curve((W*.69+i*70, H*1.10), (W*.67+i*68, H*.66),
                           (W*.88+i*45, H*.22), (W*1.06+i*25, -H*.08))
            surface.line(points, accent, .20 * strength * (1-i*.25), .9)
        for i in range(4):
            y = H * (.22 + i*.14)
            surface.line([(W*.88, y), (W*1.04, y-H*.11)], primary, .06 * strength, .7)

    elif style == "orbital":
        # Elliptical trajectories with a single lit rim, rather than empty circles.
        cx, cy = W*.94, H*.52
        tilt = -.38
        for i in range(9):
            rx, ry = W*(.30+i*.014), H*(.33+i*.016)
            points = []
            for step in range(121):
                angle = math.radians(85 + step*2.5)
                x, y = rx*math.cos(angle), ry*math.sin(angle)
                points.append((cx+x*math.cos(tilt)-y*math.sin(tilt),
                               cy+x*math.sin(tilt)+y*math.cos(tilt)))
            surface.line(points, accent if i == 3 else primary,
                         (.22 if i == 3 else .11) * strength, 1.1 if i == 3 else .8)
        surface.radial(W*.79, H*.26, W*.18, H*.24, primary, .36 * strength)

    else:
        # A warm silk fold catches the light; the centre stays open for the title.
        surface.radial(W*.83, H*.66, W*.33, H*.74, accent, .20 * strength)
        for i in range(19):
            offset = i*7
            points = curve((W*.57+offset, H*1.17), (W*.48+offset, H*.81),
                           (W*1.06+offset, H*.30), (W*.84+offset, -H*.20))
            surface.line(points, primary, (.05 + .10*math.sin(i/18*math.pi)) * strength,
                         .8 if i % 5 else 1.4)
        for i in range(7):
            points = curve((-W*.1+i*10, -H*.12), (W*.24+i*8, H*.16),
                           (-W*.05+i*6, H*.75), (W*.16+i*5, H*1.18))
            surface.line(points, accent, .06 * strength, .75)
    return surface.finish()


def generate(theme, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for role in ("cover", "dark", "light", "end"):
        image, svg = background(theme, role)
        (destination / f"bg-{role}.svg").write_text(svg)
        image.save(destination / f"bg-{role}.png")
        if role in ("dark", "light"):
            image.save(destination / f"bg-{role}.jpg", quality=96, subsampling=0)
    color = hex2rgb(theme["ACCENT"])
    glow = Image.new("RGBA", (G, G), color + (0,))
    glow.putalpha(radial_alpha((G, G)).point(lambda value: round(value*.42)))
    glow.save(destination / "glow.png")
    (destination / "glow.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{G}" height="{G}" viewBox="0 0 {G} {G}">'
        f'<defs>{radial_svg("glow", color, .42)}</defs>'
        f'<ellipse cx="{G/2}" cy="{G/2}" rx="{G/2}" ry="{G/2}" fill="url(#glow)"/></svg>')
    print(f"assets → {destination} (cover/content/end, {theme.get('BACKGROUND_STYLE', 'architectural')})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme")
    parser.add_argument("--out")
    args = parser.parse_args()
    generate(load_theme(args.theme), args.out or Path(args.theme).resolve().parent / "assets")
