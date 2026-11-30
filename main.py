import math
import os
import random
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SIZE = 1024
SS = 2  # supersample factor for smooth edges


def write_png(path, w, h, buf):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += buf[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        head = struct.pack(">I", len(data)) + tag + data
        return head + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 3)

    def blend_px(self, x, y, r, g, b, a):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if a >= 255:
                self.buf[i] = r
                self.buf[i + 1] = g
                self.buf[i + 2] = b
            else:
                ia = 255 - a
                self.buf[i] = (r * a + self.buf[i] * ia) // 255
                self.buf[i + 1] = (g * a + self.buf[i + 1] * ia) // 255
                self.buf[i + 2] = (b * a + self.buf[i + 2] * ia) // 255

    def span(self, y, x0, x1, r, g, b, a):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(self.w - 1, int(math.floor(x1)))
        if x1 < x0:
            return
        if a >= 255:
            row = bytes((r, g, b)) * (x1 - x0 + 1)
            i = (y * self.w + x0) * 3
            self.buf[i:i + len(row)] = row
        else:
            for x in range(x0, x1 + 1):
                self.blend_px(x, y, r, g, b, a)

    def vgrad(self, top, bottom):
        for y in range(self.h):
            t = y / max(1, self.h - 1)
            r = int(top[0] + (bottom[0] - top[0]) * t)
            g = int(top[1] + (bottom[1] - top[1]) * t)
            b = int(top[2] + (bottom[2] - top[2]) * t)
            self.span(y, 0, self.w - 1, r, g, b, 255)

    def ellipse(self, cx, cy, rx, ry, color, a=255, rot=0.0):
        r, g, b = color
        if rot == 0.0:
            for y in range(int(cy - ry), int(cy + ry) + 1):
                dy = (y - cy) / ry
                if abs(dy) > 1:
                    continue
                dx = rx * math.sqrt(1 - dy * dy)
                self.span(y, cx - dx, cx + dx, r, g, b, a)
        else:
            cosr = math.cos(rot)
            sinr = math.sin(rot)
            rad = max(rx, ry)
            for y in range(int(cy - rad), int(cy + rad) + 1):
                for x in range(int(cx - rad), int(cx + rad) + 1):
                    px = x - cx
                    py = y - cy
                    u = (px * cosr + py * sinr) / rx
                    v = (-px * sinr + py * cosr) / ry
                    if u * u + v * v <= 1.0:
                        self.blend_px(x, y, r, g, b, a)

    def circle(self, cx, cy, rad, color, a=255):
        self.ellipse(cx, cy, rad, rad, color, a)

    def polygon(self, pts, color, a=255):
        r, g, b = color
        ys = [p[1] for p in pts]
        n = len(pts)
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], r, g, b, a)

    def arc_stroke(self, cx, cy, rad, a0, a1, width, color, a=255):
        steps = max(8, int(abs(a1 - a0) * rad / 2))
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            self.circle(cx + rad * math.cos(t), cy + rad * math.sin(t), width, color, a)

    def downscale2(self):
        w2 = self.w // 2
        h2 = self.h // 2
        out = Canvas(w2, h2)
        row = self.w * 3
        for y in range(h2):
            for x in range(w2):
                i = (2 * y) * row + 2 * x * 3
                o = (y * w2 + x) * 3
                for c in range(3):
                    out.buf[o + c] = (self.buf[i + c] + self.buf[i + 3 + c] +
                                      self.buf[i + row + c] + self.buf[i + row + 3 + c]) // 4
        return out


def lerp_c(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


DARK = (52, 38, 30)
FUR = (233, 177, 93)
FUR_DARK = (197, 133, 53)
FUR_LIGHT = (251, 215, 151)
MUZZLE = (253, 231, 191)


def draw_background(cv, s):
    cv.vgrad((255, 243, 218), (255, 216, 168))
    cv.circle(512 * s, 495 * s, 435 * s, (255, 255, 255), 70)
    cv.circle(512 * s, 495 * s, 340 * s, (255, 255, 255), 55)
    rng = random.Random(7)
    for _ in range(30):
        x = rng.uniform(36, 988) * s
        y = rng.uniform(36, 720) * s
        if math.hypot(x - 512 * s, y - 495 * s) < 370 * s:
            continue
        cv.circle(x, y, rng.uniform(5, 12) * s, (255, 190, 90), 110)
    cv.ellipse(512 * s, 905 * s, 330 * s, 60 * s, (0, 0, 0), 40)


def draw_body(cv, s):
    cx = 512 * s
    # body and belly
    cv.ellipse(cx, 805 * s, 262 * s, 188 * s, FUR)
    cv.ellipse(cx, 838 * s, 176 * s, 136 * s, FUR_LIGHT)
    # grounded front paw (left)
    cv.ellipse(cx - 148 * s, 922 * s, 84 * s, 47 * s, FUR)
    cv.ellipse(cx - 148 * s, 932 * s, 58 * s, 30 * s, FUR_LIGHT)


def draw_bandana_and_paw(cv, s):
    cx = 512 * s
    # bandana below the chin
    cv.polygon([(cx - 196 * s, 738 * s), (cx + 196 * s, 738 * s), (cx, 862 * s)], (214, 64, 64))
    cv.circle(cx, 776 * s, 15 * s, (255, 255, 255))
    cv.circle(cx - 74 * s, 762 * s, 9 * s, (255, 255, 255), 200)
    cv.circle(cx + 74 * s, 762 * s, 9 * s, (255, 255, 255), 200)
    # raised waving paw (right), drawn over the ear edge
    cv.ellipse(cx + 332 * s, 700 * s, 47 * s, 125 * s, FUR, 255, rot=-0.16)
    cv.ellipse(cx + 356 * s, 596 * s, 60 * s, 72 * s, FUR, 255, rot=-0.14)
    cv.ellipse(cx + 356 * s, 592 * s, 39 * s, 47 * s, FUR_LIGHT, 255, rot=-0.14)
    for dx, dy in [(-27, -44), (0, -55), (27, -44)]:
        cv.ellipse(cx + (356 + dx) * s, (592 + dy) * s, 13 * s, 18 * s, (250, 190, 190), 255, rot=-0.14)
    cv.ellipse(cx + 356 * s, 606 * s, 20 * s, 15 * s, (250, 190, 190))


def draw_head(cv, s):
    cx = 512 * s
    cy = 462 * s
    # floppy ears
    cv.ellipse(cx - 298 * s, cy + 36 * s, 104 * s, 212 * s, FUR_DARK, 255, rot=0.33)
    cv.ellipse(cx + 298 * s, cy + 36 * s, 104 * s, 212 * s, FUR_DARK, 255, rot=-0.33)
    cv.ellipse(cx - 306 * s, cy + 60 * s, 62 * s, 150 * s, FUR, 120, rot=0.33)
    cv.ellipse(cx + 306 * s, cy + 60 * s, 62 * s, 150 * s, FUR, 120, rot=-0.33)
    # head
    cv.ellipse(cx, cy, 322 * s, 286 * s, FUR)
    # tuft
    for dx, dy, rr in [(-66, -262, 42), (0, -280, 48), (66, -262, 42)]:
        cv.circle(cx + dx * s, cy + dy * s, rr * s, FUR)
    # muzzle
    cv.ellipse(cx, cy + 132 * s, 176 * s, 124 * s, MUZZLE)
    # nose
    cv.ellipse(cx, cy + 74 * s, 62 * s, 44 * s, (40, 30, 30))
    cv.ellipse(cx - 18 * s, cy + 58 * s, 20 * s, 12 * s, (255, 255, 255), 150)
    # smile
    cv.arc_stroke(cx - 48 * s, cy + 110 * s, 48 * s, 0.15 * math.pi, 0.85 * math.pi, 7 * s, DARK)
    cv.arc_stroke(cx + 48 * s, cy + 110 * s, 48 * s, 0.15 * math.pi, 0.85 * math.pi, 7 * s, DARK)
    # tongue
    cv.ellipse(cx, cy + 188 * s, 52 * s, 62 * s, (244, 130, 150))
    cv.ellipse(cx, cy + 208 * s, 30 * s, 38 * s, (250, 160, 175))
    cv.span(int(cy + 152 * s), cx - 4 * s, cx + 4 * s, 220, 100, 120, 255)
    # eyes with highlights
    ex = 145 * s
    ey = cy - 32 * s
    for sx in (-1, 1):
        cv.ellipse(cx + sx * ex, ey, 47 * s, 59 * s, (38, 28, 24))
        cv.circle(cx + sx * ex - 14 * s, ey - 21 * s, 15 * s, (255, 255, 255))
        cv.circle(cx + sx * ex + 16 * s, ey + 19 * s, 8 * s, (255, 255, 255), 200)
        cv.ellipse(cx + sx * ex, ey - 106 * s, 27 * s, 14 * s, FUR_LIGHT)
    # blush
    cv.ellipse(cx - 236 * s, cy + 96 * s, 52 * s, 30 * s, (250, 160, 160), 120)
    cv.ellipse(cx + 236 * s, cy + 96 * s, 52 * s, 30 * s, (250, 160, 160), 120)
    # gentle fur strokes along the rim
    rng = random.Random(42)
    for _ in range(64):
        ang = rng.uniform(0, 2 * math.pi)
        rr = rng.uniform(0.86, 0.97)
        x = cx + 322 * s * rr * math.cos(ang)
        y = cy + 286 * s * rr * math.sin(ang)
        if y > cy + 30 * s and abs(x - cx) < 190 * s:
            continue
        col = FUR_LIGHT if rng.random() < 0.55 else FUR_DARK
        cv.ellipse(x, y, 10 * s, 4 * s, col, 30, rot=ang)


def render():
    w = SIZE * SS
    s = SS * 1.0
    cv = Canvas(w, w)
    draw_background(cv, s)
    draw_body(cv, s)
    draw_head(cv, s)
    draw_bandana_and_paw(cv, s)
    return cv.downscale2()


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    img = render()
    write_png(os.path.join(out_dir, "entry.png"), SIZE, SIZE, img.buf)


if __name__ == "__main__":
    main()
