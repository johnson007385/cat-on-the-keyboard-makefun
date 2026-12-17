#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard — make.fun entry.

A deterministic, standard-library-only program that draws one cartoon and
writes it to /output/entry.png (falling back to ./entry.png when /output
is not writable, e.g. local runs).

The gag: an orange cat sits squarely on a keyboard, caught mid-crime. One
paw is raised palm-out in denial under a crooked halo, wide side-eye
pupils and a sweat drop doing the innocent act — while the other paw is
still planted on a giant red ENTER key. On the glowing monitor the
gibberish it typed has already gone out: TO: BOSS ... SENT! Keycaps are
still flying. No caption; the face, the paw and the screen tell it.

Rendering: shapes are rasterised at 2x supersampling with scanline fills
(ellipses, polygons, capsules, rings, a 5x7 bitmap font), box-downscaled
for anti-aliasing, and encoded as a PNG with zlib. No randomness, no
clock, no network, no third-party packages — byte-identical every run.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW, SH = W * SS, H * SS

# Palette: flat colours, big silhouettes, one red accent (ENTER / SENT).
WALL = (26, 44, 66)
WALL_L = (38, 62, 88)
DESK = (122, 82, 54)
DESK_D = (96, 62, 40)
INK = (34, 30, 42)
CAT = (246, 146, 46)
CAT_D = (216, 106, 26)
CREAM = (255, 230, 194)
PINK = (244, 140, 150)
PINK_D = (226, 104, 122)
RED = (216, 48, 49)
RED_D = (168, 32, 40)
GOLD = (250, 198, 64)
SCREEN = (196, 242, 255)
SCREEN_D = (150, 220, 245)
NAVY = (22, 42, 74)
FRAME = (40, 44, 58)
KEY = (226, 230, 238)
KEY_D = (188, 194, 208)
BOARD = (52, 58, 76)
WHITE = (255, 255, 255)
TEAL = (64, 190, 190)


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)

    def fill_all(self, c):
        self.px[:] = bytes(c) * (SW * SH)

    def _span(self, y, x0, x1, c):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        i = (y * SW + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)

    def rect(self, x0, y0, x1, y1, c):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._span(y, int(x0 * SS), int(x1 * SS) - 1, c)

    def ellipse(self, cx, cy, rx, ry, c, rot=0.0):
        cr, sr = math.cos(rot), math.sin(rot)
        ext = math.sqrt((rx * cr) ** 2 + (ry * sr) ** 2)
        eyt = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2)
        y0, y1 = int((cy - eyt) * SS), int((cy + eyt) * SS)
        for y in range(y0, y1 + 1):
            dy = (y + 0.5) / SS - cy
            # solve quadratic for x extent on this scanline
            a = (cr / rx) ** 2 + (sr / ry) ** 2
            b = 2 * dy * cr * sr * (1 / rx ** 2 - 1 / ry ** 2)
            cc = dy * dy * ((sr / rx) ** 2 + (cr / ry) ** 2) - 1
            disc = b * b - 4 * a * cc
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            xa = cx + (-b - sq) / (2 * a)
            xb = cx + (-b + sq) / (2 * a)
            self._span(y, int(xa * SS), int(xb * SS), c)

    def circle(self, cx, cy, r, c):
        self.ellipse(cx, cy, r, r, c)

    def ring(self, cx, cy, r, wdt, c, a0=0.0, a1=2 * math.pi):
        steps = max(24, int(r * SS))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.circle(cx + r * math.cos(a), cy + r * math.sin(a),
                        wdt / 2, c)

    def ring_ellipse(self, cx, cy, rx, ry, wdt, c, rot=0.0):
        cr, sr = math.cos(rot), math.sin(rot)
        steps = max(48, int((rx + ry) * SS))
        for i in range(steps + 1):
            a = 2 * math.pi * i / steps
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            self.circle(cx + ex * cr - ey * sr, cy + ex * sr + ey * cr,
                        wdt / 2, c)

    def poly(self, pts, c):
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for y in range(y0, y1 + 1):
            yy = (y + 0.5) / SS
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yy < yy2) or (yy2 <= yy < yy1):
                    xs.append(x1 + (yy - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(xs[i] * SS), int(xs[i + 1] * SS), c)

    def line(self, x1, y1, x2, y2, wdt, c):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist * SS))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        wdt / 2, c)

    def outline_ellipse(self, cx, cy, rx, ry, wdt, c, rot=0.0):
        self.ring_ellipse(cx, cy, rx, ry, wdt, c, rot)


# 5x7 bitmap font (only the glyphs the screen and keys need).
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["###..", "#..#.", "#...#", "#...#", "#...#", "#..#.", "###.."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    ";": [".....", "..#..", "..#..", ".....", "..#..", "..#..", ".#..."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    " ": ["....."] * 7,
}


def text(cv, s, x, y, scale, c):
    """Draw string s with top-left at (x, y); glyph cell 5x7 * scale."""
    for ch in s:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "#":
                    cv.rect(x + col * scale, y + row * scale,
                            x + (col + 1) * scale, y + (row + 1) * scale, c)
        x += 6 * scale
    return x


def text_w(s, scale):
    return len(s) * 6 * scale - scale


def drop(cv, cx, cy, s, c):
    cv.poly([(cx, cy - s), (cx - s * 0.62, cy + s * 0.45),
             (cx + s * 0.62, cy + s * 0.45)], c)
    cv.circle(cx, cy + s * 0.45, s * 0.62, c)


def keycap(cv, cx, cy, w, h, face=KEY, edge=KEY_D):
    cv.rect(cx - w / 2, cy - h / 2 + 5, cx + w / 2, cy + h / 2 + 5, edge)
    cv.rect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, face)


def draw():
    cv = Canvas()
    cv.fill_all(WALL)
    cv.ellipse(512, 470, 620, 520, WALL_L)          # spotlight pool
    cv.rect(0, 812, 1024, 1024, DESK)               # desk
    cv.rect(0, 812, 1024, 838, DESK_D)

    # --- monitor (right half): the evidence -------------------------------
    cv.rect(452, 56, 988, 578, FRAME)
    cv.rect(478, 82, 962, 522, SCREEN)
    cv.rect(478, 82, 962, 142, NAVY)                # mail header bar
    text(cv, "TO: BOSS", 502, 96, 5, WHITE)
    cv.circle(928, 112, 13, RED)                    # record dot
    text(cv, "ASDFGHJKL;", 548, 172, 7, NAVY)       # the gibberish, huge
    text(cv, "QWERTYUIOP", 548, 254, 7, NAVY)
    text(cv, "ZXCVBNM!!!", 548, 336, 7, NAVY)
    # SENT stamp, bottom-right of the screen
    cv.rect(664, 402, 950, 508, RED)
    cv.rect(676, 414, 938, 496, SCREEN)
    text(cv, "SENT!", 720, 434, 6, RED)
    cv.rect(688, 578, 752, 652, FRAME)              # stand neck
    cv.ellipse(720, 660, 150, 26, FRAME)            # stand foot

    # --- keyboard slab + back rows (cat will sit on these) ----------------
    cv.poly([(36, 1024), (992, 1024), (908, 742), (128, 742)], BOARD)
    cv.poly([(128, 742), (908, 742), (900, 766), (136, 766)], KEY_D)
    for (ry, rh, x0, x1, n) in [(798, 38, 176, 872, 10),
                                (856, 46, 146, 906, 10)]:
        step = (x1 - x0) / n
        for i in range(n):
            keycap(cv, x0 + step * (i + 0.5), ry, step - 12, rh)

    # soft shadow grounding the cat on the keyboard slab
    cv.ellipse(345, 908, 268, 44, (38, 42, 58))
    cv.ellipse(345, 902, 238, 36, (44, 50, 68))

    # --- tail curling up beside the monitor -------------------------------
    for (x1, y1, x2, y2) in [(528, 796, 606, 724), (606, 724, 622, 626),
                             (622, 626, 596, 548)]:
        cv.line(x1, y1, x2, y2, 58, CAT_D)
        cv.line(x1, y1, x2, y2, 46, CAT)
    cv.circle(596, 548, 28, CAT_D)                  # tail tip
    cv.line(600, 640, 640, 652, 14, CAT_D)           # tail stripes
    cv.line(592, 700, 634, 706, 14, CAT_D)

    # --- cat: ears, body, head (ink underlay = cartoon outline) -----------
    cv.poly([(140, 318), (172, 108), (306, 212)], INK)
    cv.poly([(520, 318), (488, 108), (354, 212)], INK)
    cv.poly([(156, 302), (184, 136), (292, 218)], CAT)
    cv.poly([(504, 302), (476, 136), (368, 218)], CAT)
    cv.poly([(182, 272), (198, 178), (262, 226)], PINK)
    cv.poly([(478, 272), (462, 178), (398, 226)], PINK)
    cv.ellipse(335, 706, 242, 222, INK)
    cv.ellipse(335, 700, 234, 214, CAT)             # body planted on keys
    cv.ellipse(335, 752, 142, 152, CREAM)           # belly
    cv.ellipse(330, 372, 222, 197, INK)
    cv.ellipse(330, 366, 214, 189, CAT)             # head
    cv.ellipse(330, 462, 128, 88, CREAM)            # muzzle patch
    for sx in (282, 330, 378):                      # forehead stripes
        cv.line(sx, 196, sx, 244, 16, CAT_D)
    cv.line(128, 420, 196, 436, 14, CAT_D)          # cheek stripes
    cv.line(532, 420, 464, 436, 14, CAT_D)

    # --- the denying face --------------------------------------------------
    cv.ellipse(248, 362, 56, 66, WHITE)             # huge innocent eyes
    cv.ellipse(412, 362, 56, 66, WHITE)
    cv.circle(274, 344, 25, INK)                    # pupils: side-eye right
    cv.circle(438, 344, 25, INK)                    #   and up, at the viewer
    cv.circle(282, 334, 9, WHITE)
    cv.circle(446, 334, 9, WHITE)
    cv.ring(248, 306, 58, 13, INK, math.pi * 1.12, math.pi * 1.88)  # brows
    cv.ring(412, 306, 58, 13, INK, math.pi * 1.12, math.pi * 1.88)  # raised
    cv.poly([(308, 434), (352, 434), (330, 460)], PINK_D)           # nose
    cv.line(330, 460, 330, 476, 8, INK)
    cv.line(296, 484, 364, 484, 10, INK)            # flat "not me" mouth
    cv.ellipse(196, 452, 34, 20, PINK)              # blush
    cv.ellipse(464, 452, 34, 20, PINK)
    for (x1, y1, x2, y2) in [(212, 452, 96, 428), (214, 478, 104, 486),
                             (448, 452, 564, 428), (446, 478, 556, 486)]:
        cv.line(x1, y1, x2, y2, 7, WHITE)           # whiskers

    # crooked halo: innocence, slightly askew
    cv.ring_ellipse(338, 108, 118, 31, 17, GOLD, rot=-0.13)
    cv.ring_ellipse(338, 108, 118, 31, 6, CREAM, rot=-0.13)
    drop(cv, 84, 212, 28, TEAL)                     # sweat drops

    # --- raised left paw, palm out: "stop, wasn't me" ---------------------
    cv.line(192, 648, 112, 478, 98, INK)
    cv.line(192, 648, 112, 478, 86, CAT)
    cv.ellipse(104, 428, 66, 76, INK)
    cv.ellipse(104, 428, 58, 68, CAT)
    cv.ellipse(104, 452, 30, 24, PINK)              # main pad
    for (bx, by) in [(66, 402), (104, 388), (142, 402)]:
        cv.circle(bx, by, 15, PINK)                 # toe beans
    cv.ring(104, 428, 104, 9, TEAL, math.pi * 0.72, math.pi * 1.28)

    # --- front key row + giant red ENTER ----------------------------------
    for i in range(6):
        keycap(cv, 150 + i * 86, 936, 74, 62)
    star = []
    for i in range(16):                             # click starburst
        a = math.pi * i / 8
        r = 196 if i % 2 == 0 else 150
        star.append((812 + r * math.cos(a), 930 + r * 0.52 * math.sin(a)))
    cv.poly(star, GOLD)
    cv.rect(646, 884, 972, 994, RED_D)              # ENTER, pressed down
    cv.rect(646, 872, 972, 982, RED)
    text(cv, "ENTER", 762, 908, 7, WHITE)

    # --- right paw still planted on ENTER ---------------------------------
    cv.line(496, 664, 664, 856, 100, INK)
    cv.line(496, 664, 664, 856, 88, CAT)
    cv.ellipse(686, 892, 84, 56, INK, rot=-0.18)
    cv.ellipse(686, 888, 76, 49, CAT, rot=-0.18)
    for (tx, ty) in [(648, 872), (686, 862), (724, 868)]:
        cv.line(tx, ty, tx - 4, ty + 26, 8, CAT_D)  # toe separations
    cv.ring(686, 888, 116, 9, GOLD, math.pi * 1.15, math.pi * 1.85)

    # hind feet splayed on the front keys: sitting ON the keyboard
    for fx in (196, 478):
        cv.ellipse(fx, 912, 74, 44, INK)
        cv.ellipse(fx, 908, 66, 38, CAT)
        for tx in (fx - 34, fx, fx + 34):
            cv.line(tx, 886, tx, 908, 8, CAT_D)

    # --- flying keycaps: the crime scene ----------------------------------
    for (cx, cy, ang, ch) in [(128, 716, 0.5, "A"), (912, 668, -0.4, "S"),
                              (84, 842, -0.6, "D")]:
        pts = []
        for (dx, dy) in [(-34, -30), (34, -30), (34, 30), (-34, 30)]:
            pts.append((cx + dx * math.cos(ang) - dy * math.sin(ang),
                        cy + dx * math.sin(ang) + dy * math.cos(ang)))
        cv.poly(pts, KEY_D)
        pts = [(x, y - 6) for (x, y) in pts]
        cv.poly(pts, KEY)
        text(cv, ch, cx - 13, cy - 24, 5, NAVY)
    cv.ring(128, 716, 62, 8, WHITE, math.pi * 0.15, math.pi * 0.75)
    cv.ring(912, 668, 58, 8, WHITE, math.pi * 1.1, math.pi * 1.7)
    return cv


def encode_png(cv):
    # box-downscale SS x SS -> 1024x1024, then PNG-encode with zlib
    raw = bytearray()
    px = cv.px
    for y in range(H):
        raw.append(0)                               # filter: none
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * SW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += px[i]
                    g += px[i + 1]
                    b += px[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    png = encode_png(draw())
    try:
        os.makedirs("/output", exist_ok=True)
        with open("/output/entry.png", "wb") as f:
            f.write(png)
    except OSError:
        with open("entry.png", "wb") as f:
            f.write(png)


if __name__ == "__main__":
    main()
