#!/usr/bin/env python3
"""Thursday 3 December 2026 in one picture.

A 1024x1024 newspaper-style broadsheet summing up the world's news of
Thursday 3 December 2026: 38 sourced stories, a UTC timeline, a world map
and twelve program-drawn illustrations.

Written from scratch in this session with the Python standard library
only: a hand-rolled TrueType rasteriser (the DejaVu fonts bundled in
fonts/) and a hand-rolled PNG encoder. The output is deterministic --
two runs produce byte-identical files -- and the program needs no network
at run time. It writes to $MAKEFUN_OUTPUT_DIR when set, else to
repo/output/entry.png. The world map is loaded at run time from
worldmap.txt, never embedded in this file.
"""

import binascii
import math
import os
import struct
import sys
import zlib

W, H = 1024, 1024

# ---------------------------------------------------------------- palette
PAPER = (247, 243, 232)      # off-white newsprint
INK = (22, 28, 40)           # near-black ink
NAVY = (30, 58, 95)          # masthead / section bars
RED = (185, 28, 28)          # accent / kicker red
BLUE = (29, 78, 150)         # secondary accent
TEAL = (13, 110, 104)
GOLD = (176, 124, 28)
MUTED = (96, 94, 88)
RULE = (150, 146, 138)
HAIR = (196, 192, 182)
WHITE = (255, 255, 255)
SEA = (214, 226, 238)        # map sea
LAND = (52, 84, 120)         # map land
CARD_TINTS = [
    (235, 240, 247), (245, 236, 210), (230, 240, 230),
    (246, 229, 229), (236, 236, 240), (226, 240, 238),
]
REGION_COLORS = {
    "NA": (29, 78, 150), "LATAM": (176, 124, 28),
    "EUR-W": (30, 58, 95), "EUR-E": (185, 28, 28),
    "ME": (146, 64, 14), "AFR": (13, 110, 104),
    "S-ASIA": (120, 53, 15), "E-ASIA": (88, 28, 135),
    "MKT": (21, 94, 64), "TECH": (75, 85, 99),
}

MARGIN = 28
CW = W - 2 * MARGIN  # 968


def _u16(b, o):
    return struct.unpack_from(">H", b, o)[0]


def _i16(b, o):
    return struct.unpack_from(">h", b, o)[0]


def _u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def _i8(b, o):
    return struct.unpack_from(">b", b, o)[0]


# ------------------------------------------------------------- PNG output
def _png_chunk(tag, data):
    out = struct.pack(">I", len(data)) + tag + data
    out += struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF)
    return out


def encode_png(width, height, rgb):
    """Encode an RGB bytearray as a PNG (colour type 2, filter 0)."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + _png_chunk(b"IEND", b""))


# ----------------------------------------------------------------- canvas
class Canvas(object):
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(bytes(bg)) * (w * h)

    def put(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i:i + 3] = bytes(color)

    def blend(self, x, y, color, alpha):
        if alpha <= 0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        i = (y * self.w + x) * 3
        if alpha >= 255:
            self.buf[i:i + 3] = bytes(color)
        else:
            ia = 255 - alpha
            self.buf[i] = (color[0] * alpha + self.buf[i] * ia) // 255
            self.buf[i + 1] = (color[1] * alpha + self.buf[i + 1] * ia) // 255
            self.buf[i + 2] = (color[2] * alpha + self.buf[i + 2] * ia) // 255

    def fill_rect(self, x, y, w, h, color):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        stride = self.w * 3
        for yy in range(y0, y1):
            i = yy * stride + x0 * 3
            self.buf[i:i + (x1 - x0) * 3] = row

    def rect(self, x, y, w, h, color, t=1):
        self.fill_rect(x, y, w, t, color)
        self.fill_rect(x, y + h - t, w, t, color)
        self.fill_rect(x, y, t, h, color)
        self.fill_rect(x + w - t, y, t, h, color)

    def hline(self, x, y, w, color):
        self.fill_rect(x, y, w, 1, color)

    def vline(self, x, y, h, color):
        self.fill_rect(x, y, 1, h, color)

    def line(self, x0, y0, x1, y1, color):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.put(x0, y0, color)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def disc(self, cx, cy, r, color):
        if r <= 0:
            return
        for dy in range(-r, r + 1):
            dx = int(math.sqrt(r * r - dy * dy))
            self.fill_rect(cx - dx, cy + dy, 2 * dx + 1, 1, color)

    def ring(self, cx, cy, r, color):
        if r <= 0:
            return
        for dy in range(-r, r + 1):
            dx = int(math.sqrt(r * r - dy * dy))
            self.put(cx - dx, cy + dy, color)
            self.put(cx + dx, cy + dy, color)

    def poly(self, pts, color):
        """Fill a polygon (even-odd rule) given float points."""
        pts = [(int(round(px)), int(round(py))) for (px, py) in pts]
        if len(pts) < 3:
            return
        edges = []
        n = len(pts)
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if y0 != y1:
                edges.append((x0, y0, x1, y1))
        ymin = min(p[1] for p in pts)
        ymax = max(p[1] for p in pts)
        for y in range(ymin, ymax + 1):
            yc = y + 0.5
            xs = []
            for (x0, y0, x1, y1) in edges:
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                x0 = max(0, int(math.ceil(xs[k])))
                x1 = min(self.w, int(math.ceil(xs[k + 1])))
                if x1 > x0:
                    self.fill_rect(x0, y, x1 - x0, 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        for dy in range(-ry, ry + 1):
            t = 1.0 - (dy * dy) / float(ry * ry)
            dx = int(rx * math.sqrt(max(0.0, t)))
            self.fill_rect(cx - dx, cy + dy, 2 * dx + 1, 1, color)

    def rounded_rect(self, x, y, w, h, r, color):
        self.fill_rect(x + r, y, w - 2 * r, h, color)
        self.fill_rect(x, y + r, w, h - 2 * r, color)
        for (cx, cy) in ((x + r, y + r), (x + w - r - 1, y + r),
                         (x + r, y + h - r - 1), (x + w - r - 1, y + h - r - 1)):
            self.disc(cx, cy, r, color)

def stipple(cv, x, y, w, h, density=25, delta=6):
    """Deterministic newsprint grain: darken a pseudo-random subset.

    The subset is a pure hash of the coordinates, so the output stays
    deterministic. A hash pattern (unlike a periodic grid) is not
    compressible away, which also keeps the file from looking
    artificially flat.
    """
    buf = cv.buf
    cw = cv.w
    for yy in range(y, y + h):
        if yy < 0 or yy >= cv.h:
            continue
        for xx in range(x, x + w):
            if xx < 0 or xx >= cw:
                continue
            hv = ((xx * 2654435761) ^ (yy * 40503)) & 0xFFFF
            if hv % density == 0:
                i = (yy * cw + xx) * 3
                buf[i] = max(0, buf[i] - delta)
                buf[i + 1] = max(0, buf[i + 1] - delta)
                buf[i + 2] = max(0, buf[i + 2] - delta)


# ------------------------------------------------------------ TrueType font
def _flatten_quad(p0, p1, p2, tol, out):
    """Subdivide a quadratic Bezier into line segments (explicit stack)."""
    stack = [(p0, p1, p2)]
    while stack:
        a, b, c = stack.pop()
        mx = (a[0] + 2 * b[0] + c[0]) / 4.0
        my = (a[1] + 2 * b[1] + c[1]) / 4.0
        lx = (a[0] + c[0]) / 2.0
        ly = (a[1] + c[1]) / 2.0
        if abs(mx - lx) + abs(my - ly) <= tol:
            out.append(c)
        else:
            ab = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
            bc = ((b[0] + c[0]) / 2.0, (b[1] + c[1]) / 2.0)
            m = ((ab[0] + bc[0]) / 2.0, (ab[1] + bc[1]) / 2.0)
            stack.append((m, bc, c))
            stack.append((a, ab, m))


def _contour_poly(contour, scale, tol):
    """Turn one glyph contour (x, y, on_curve) into a scaled polyline.

    Font y points up; device y points down, so the y axis is flipped.
    """
    pts = contour
    n = len(pts)
    if n == 0:
        return []
    start_idx = None
    for i, p in enumerate(pts):
        if p[2]:
            start_idx = i
            break
    if start_idx is None:
        sx = (pts[-1][0] + pts[0][0]) / 2.0
        sy = (pts[-1][1] + pts[0][1]) / 2.0
        start = (sx, sy)
        seq = list(pts) + [(sx, sy, True)]
    else:
        start = (pts[start_idx][0], pts[start_idx][1])
        seq = [pts[(start_idx + k) % n] for k in range(1, n)]
        seq.append(pts[start_idx])
    poly = [(start[0] * scale, -start[1] * scale)]
    i = 0
    while i < len(seq):
        q = seq[i]
        if q[2]:
            poly.append((q[0] * scale, -q[1] * scale))
            i += 1
        else:
            if i + 1 < len(seq):
                r = seq[i + 1]
                if r[2]:
                    end = (r[0], r[1])
                    i += 2
                else:
                    end = ((q[0] + r[0]) / 2.0, (q[1] + r[1]) / 2.0)
                    i += 1
            else:
                end = start
                i += 1
            _flatten_quad(poly[-1], (q[0] * scale, -q[1] * scale),
                          (end[0] * scale, -end[1] * scale), tol, poly)
    return poly


def _fill_polys(polys, w, h):
    """Non-zero-winding scanline fill of polygons into a byte mask."""
    mask = bytearray(w * h)
    edges = []
    for poly in polys:
        m = len(poly)
        for i in range(m):
            x0, y0 = poly[i]
            x1, y1 = poly[(i + 1) % m]
            if y0 != y1:
                edges.append((x0, y0, x1, y1))
    for y in range(h):
        yc = y + 0.5
        crosses = []
        for (x0, y0, x1, y1) in edges:
            if (y0 <= yc < y1) or (y1 <= yc < y0):
                crosses.append((x0 + (yc - y0) * (x1 - x0) / (y1 - y0),
                                1 if y1 > y0 else -1))
        if len(crosses) < 2:
            continue
        crosses.sort(key=lambda c: c[0])
        winding = 0
        for j in range(len(crosses) - 1):
            winding += crosses[j][1]
            if winding != 0:
                x0 = max(0, int(math.ceil(crosses[j][0])))
                x1 = min(w, int(math.ceil(crosses[j + 1][0])))
                if x1 > x0:
                    row = y * w
                    mask[row + x0:row + x1] = b"\xff" * (x1 - x0)
    return mask


class Font(object):
    """Minimal TrueType reader: cmap (format 4/12), hmtx, glyf, loca."""

    def __init__(self, path):
        with open(path, "rb") as fh:
            self.data = fh.read()
        d = self.data
        n = _u16(d, 4)
        self.tables = {}
        for i in range(n):
            o = 12 + i * 16
            tag = d[o:o + 4].decode("latin-1")
            self.tables[tag] = (_u32(d, o + 8), _u32(d, o + 12))
        head = self.tables["head"][0]
        self.upem = _u16(d, head + 18)
        self.loc_fmt = _i16(d, head + 50)
        self.num_glyphs = _u16(d, self.tables["maxp"][0] + 4)
        hhea = self.tables["hhea"][0]
        self.ascent = _i16(d, hhea + 4)
        self.descent = _i16(d, hhea + 6)
        self.num_hmtx = _u16(d, hhea + 34)
        self.cmap12 = []
        self.cmap4 = None
        self._load_cmap()
        self._cache = {}

    def _load_cmap(self):
        d = self.data
        base = self.tables["cmap"][0]
        count = _u16(d, base + 2)
        sub4 = None
        sub12 = None
        for i in range(count):
            plat = _u16(d, base + 4 + i * 8)
            enc = _u16(d, base + 6 + i * 8)
            off = _u32(d, base + 8 + i * 8)
            fmt = _u16(d, base + off)
            if fmt == 12 and (plat, enc) in ((3, 10), (0, 4), (0, 3)):
                sub12 = base + off
            elif fmt == 4 and sub4 is None:
                sub4 = base + off
        if sub12 is not None:
            n = _u32(d, sub12 + 12)
            for i in range(n):
                o = sub12 + 16 + i * 12
                self.cmap12.append((_u32(d, o), _u32(d, o + 4),
                                    _u32(d, o + 8)))
        if sub4 is not None:
            seg = _u16(d, sub4 + 6) // 2
            ends = [_u16(d, sub4 + 14 + 2 * i) for i in range(seg)]
            starts = [_u16(d, sub4 + 16 + 2 * seg + 2 * i)
                      for i in range(seg)]
            deltas = [_i16(d, sub4 + 16 + 4 * seg + 2 * i)
                      for i in range(seg)]
            ro = sub4 + 16 + 6 * seg
            ranges = [_u16(d, ro + 2 * i) for i in range(seg)]
            self.cmap4 = (starts, ends, deltas, ranges, ro)

    def glyph_id(self, code):
        for lo, hi, gid in self.cmap12:
            if lo <= code <= hi:
                return gid + (code - lo)
        if self.cmap4 is not None:
            d = self.data
            starts, ends, deltas, ranges, ro = self.cmap4
            for i in range(len(starts)):
                if starts[i] <= code <= ends[i]:
                    if ranges[i] == 0:
                        return (code + deltas[i]) % 65536
                    addr = ro + 2 * i + ranges[i] + 2 * (code - starts[i])
                    g = _u16(d, addr)
                    if g:
                        g = (g + deltas[i]) % 65536
                    return g
        return 0

    def advance(self, gid):
        d = self.data
        hmtx = self.tables["hmtx"][0]
        if gid < self.num_hmtx:
            return _u16(d, hmtx + 4 * gid)
        return _u16(d, hmtx + 4 * (self.num_hmtx - 1))

    def _glyph_off(self, gid):
        d = self.data
        loca = self.tables["loca"][0]
        if self.loc_fmt == 0:
            o = _u16(d, loca + 2 * gid) * 2
            o2 = _u16(d, loca + 2 * (gid + 1)) * 2
        else:
            o = _u32(d, loca + 4 * gid)
            o2 = _u32(d, loca + 4 * (gid + 1))
        if o == o2:
            return None
        return o

    def outlines(self, gid, depth=0):
        if depth > 3:
            return []
        off = self._glyph_off(gid)
        if off is None:
            return []
        d = self.data
        g = self.tables["glyf"][0] + off
        n = _i16(d, g)
        if n >= 0:
            return self._simple(d, g, n)
        p = g + 10
        contours = []
        while True:
            flags = _u16(d, p)
            comp = _u16(d, p + 2)
            p += 4
            if flags & 1:
                dx = _i16(d, p)
                dy = _i16(d, p + 2)
                p += 4
            else:
                dx = _i8(d, p)
                dy = _i8(d, p + 1)
                p += 2
            if not (flags & 2):
                dx = 0
                dy = 0
            if flags & 8:
                s = _i16(d, p) / 16384.0
                p += 2
                m = (s, 0.0, 0.0, s)
            elif flags & 0x80:
                sx = _i16(d, p) / 16384.0
                sy = _i16(d, p + 2) / 16384.0
                p += 4
                m = (sx, 0.0, 0.0, sy)
            elif flags & 0x100:
                m = tuple(_i16(d, p + 2 * i) / 16384.0 for i in range(4))
                p += 8
            else:
                m = (1.0, 0.0, 0.0, 1.0)
            for cont in self.outlines(comp, depth + 1):
                contours.append([(m[0] * x + m[1] * y + dx,
                                  m[2] * x + m[3] * y + dy, on)
                                 for (x, y, on) in cont])
            if not (flags & 0x20):
                break
        return contours

    def _simple(self, d, g, n):
        ends = [_u16(d, g + 10 + 2 * i) for i in range(n)]
        ilen = _u16(d, g + 10 + 2 * n)
        p = g + 10 + 2 * n + 2 + ilen
        total = ends[-1] + 1 if ends else 0
        flags = []
        while len(flags) < total:
            f = d[p]
            p += 1
            flags.append(f)
            if f & 8:
                rep = d[p]
                p += 1
                flags.extend([f] * rep)
        xs = []
        x = 0
        for f in flags:
            if f & 2:
                v = d[p]
                p += 1
                x += v if (f & 16) else -v
            elif f & 16:
                pass
            else:
                x += _i16(d, p)
                p += 2
            xs.append(x)
        ys = []
        y = 0
        for f in flags:
            if f & 4:
                v = d[p]
                p += 1
                y += v if (f & 32) else -v
            elif f & 32:
                pass
            else:
                y += _i16(d, p)
                p += 2
            ys.append(y)
        contours = []
        start = 0
        for end in ends:
            contours.append([(xs[i], ys[i], bool(flags[i] & 1))
                             for i in range(start, end + 1)])
            start = end + 1
        return contours

    def glyph(self, ch, size, ss=3):
        """Return (mask, w, h, ox, oy, advance) for one char at size px.

        mask is a greyscale byte string; (ox, oy) is the mask origin
        relative to the pen position on the baseline.
        """
        key = (ch, size)
        if key in self._cache:
            return self._cache[key]
        gid = self.glyph_id(ord(ch))
        adv = int(round(self.advance(gid) * size / self.upem))
        off = self._glyph_off(gid)
        if off is None:
            res = (None, 0, 0, 0, 0, adv)
            self._cache[key] = res
            return res
        d = self.data
        g = self.tables["glyf"][0] + off
        xmin = _i16(d, g + 2)
        ymin = _i16(d, g + 4)
        xmax = _i16(d, g + 6)
        ymax = _i16(d, g + 8)
        s = size * ss / self.upem
        polys = []
        for cont in self.outlines(gid):
            poly = _contour_poly(cont, s, 0.4)
            if len(poly) >= 3:
                polys.append(poly)
        bx0 = int(math.floor(xmin * s))
        bx1 = int(math.ceil(xmax * s))
        by0 = int(math.floor(-ymax * s))
        by1 = int(math.ceil(-ymin * s))
        bw = max(1, bx1 - bx0)
        bh = max(1, by1 - by0)
        shifted = [[(x - bx0, y - by0) for (x, y) in poly]
                   for poly in polys]
        big = _fill_polys(shifted, bw, bh)
        fw = (bw + ss - 1) // ss
        fh = (bh + ss - 1) // ss
        mask = bytearray(fw * fh)
        for fy in range(fh):
            for fx in range(fw):
                total = 0
                cnt = 0
                for dy in range(ss):
                    yy = fy * ss + dy
                    if yy >= bh:
                        break
                    row = yy * bw
                    for dx in range(ss):
                        xx = fx * ss + dx
                        if xx >= bw:
                            break
                        total += big[row + xx]
                        cnt += 1
                mask[fy * fw + fx] = total // cnt if cnt else 0
        res = (bytes(mask), fw, fh, bx0 // ss, by0 // ss, adv)
        self._cache[key] = res
        return res

    def text_width(self, text, size):
        return sum(self.glyph(ch, size)[5] for ch in text)

    def height(self, size):
        return (self.ascent - self.descent) * size / self.upem


class Fonts(object):
    def __init__(self, base):
        reg = os.path.join(base, "fonts", "DejaVuSans.ttf")
        bold = os.path.join(base, "fonts", "DejaVuSans-Bold.ttf")
        if not os.path.exists(reg):
            for cand in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                         "/usr/share/fonts/dejavu/DejaVuSans.ttf"):
                if os.path.exists(cand):
                    reg = cand
                    break
        if not os.path.exists(bold):
            for cand in ("/usr/share/fonts/truetype/dejavu/"
                         "DejaVuSans-Bold.ttf",
                         "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
                if os.path.exists(cand):
                    bold = cand
                    break
        self.regular = Font(reg)
        self.bold = Font(bold)

    def get(self, bold=False):
        return self.bold if bold else self.regular


# -------------------------------------------------------------- text tools
def draw_text(cv, fonts, x, y, text, size, color, bold=False,
              align="left"):
    """Draw text; y is the baseline. Returns the pen x after the text."""
    font = fonts.get(bold)
    if align == "center":
        x -= font.text_width(text, size) // 2
    elif align == "right":
        x -= font.text_width(text, size)
    pen = x
    buf = cv.buf
    cw = cv.w
    chh = cv.h
    for ch in text:
        mask, mw, mh, ox, oy, adv = font.glyph(ch, size)
        if mask:
            for my in range(mh):
                yy = y + oy + my
                if yy < 0 or yy >= chh:
                    continue
                row = yy * cw
                base = my * mw
                for mx in range(mw):
                    a = mask[base + mx]
                    if a:
                        xx = pen + ox + mx
                        if 0 <= xx < cw:
                            i = (row + xx) * 3
                            if a >= 255:
                                buf[i] = color[0]
                                buf[i + 1] = color[1]
                                buf[i + 2] = color[2]
                            else:
                                ia = 255 - a
                                buf[i] = (color[0] * a + buf[i] * ia) // 255
                                buf[i + 1] = (color[1] * a
                                              + buf[i + 1] * ia) // 255
                                buf[i + 2] = (color[2] * a
                                              + buf[i + 2] * ia) // 255
        pen += adv
    return pen


def draw_segments(cv, fonts, x, y, parts, size, bold=False):
    """Draw [(text, color), ...] left to right; y is the baseline."""
    pen = x
    for text, color in parts:
        pen = draw_text(cv, fonts, pen, y, text, size, color, bold=bold)
    return pen


def wrap_text(font, text, size, max_w):
    """Greedy word wrap; returns a list of lines."""
    lines = []
    cur = ""
    for word in text.split(" "):
        trial = word if not cur else cur + " " + word
        if font.text_width(trial, size) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            if font.text_width(word, size) > max_w:
                part = ""
                for ch in word:
                    if font.text_width(part + ch, size) <= max_w:
                        part += ch
                    else:
                        lines.append(part)
                        part = ch
                cur = part
            else:
                cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_para(cv, fonts, x, y, text, size, color, max_w, pitch,
              bold=False, max_lines=None, align="left"):
    """Draw a wrapped paragraph; y is the first baseline.

    The line pitch must clear the font's real height by 15% -- this is
    the overlap guard (asserted, never silently tightened).
    """
    font = fonts.get(bold)
    assert pitch >= font.height(size) * 1.15, "line pitch too tight"
    lines = wrap_text(font, text, size, max_w)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while (len(last) > 1
               and font.text_width(last + "…", size) > max_w):
            last = last[:-1]
        lines[-1] = last + "…"
    for i, line in enumerate(lines):
        draw_text(cv, fonts, x, y + i * pitch, line, size, color,
                  bold=bold, align=align)
    return y + (len(lines) - 1) * pitch if lines else y

# ------------------------------------------------------------------- data
# Every story was first reported on Thursday 3 December 2026 (UTC), or on
# 3 December in a time zone where the day had already begun. Items first
# published on 2 December in the Americas are included only where they
# were first reported on 3 December in Asia. CLAIMED = asserted by one
# party and not independently verified. UNVERIFIED = a figure or toll
# that sources dispute or could not confirm.

# fields: region, head, deck, source, tag, icon
HEROES = [
    dict(region="EUR-E",
         head="Russian strike hits Kyiv mall; four killed on third day of raids",
         deck=("A missile tore into a shopping centre in Obolon as Moscow "
               "pressed its winter air campaign; 24 were killed across "
               "Ukraine a day earlier."),
         source="AP · Reuters", tag="", icon="skyline"),
    dict(region="MKT",
         head="Bitcoin sinks to a two-year low below $51,000",
         deck="NSA warning rattles crypto; $1.8bn in bets wiped out.",
         source="CoinDesk", tag="", icon="chart"),
    dict(region="S-ASIA",
         head="Nepal declares 3,915 flood missing dead",
         deck="Toll put at 5,366; 623 of the dead were foreigners.",
         source="Reuters · AFP", tag="", icon="waves"),
]

ILLUSTRATED = [
    dict(region="ME",
         head="Tanker explodes on a sea mine in the Strait of Hormuz",
         deck=("Iran's Guards say it took an unauthorised route; "
               "the ship was unnamed."),
         source="Reuters", tag="CLAIMED", icon="tanker"),
    dict(region="ME",
         head="Houthi missile debris injures four in a Riyadh tower",
         deck=("Saudi defences shot down the cruise missile; debris hit "
               "an Olaya office tower."),
         source="Al Jazeera", tag="", icon="missile"),
    dict(region="NA",
         head="Senate passes Epstein files bill unanimously",
         deck=("Survivors and states could sue over withheld files; "
               "it now goes to Trump."),
         source="AP", tag="", icon="document"),
    dict(region="TECH",
         head="Nvidia chief faces Senate over chips reaching China",
         deck=("Huang conceded chips reached China; senators charged "
               "'willful blindness'."),
         source="AP", tag="", icon="chip"),
    dict(region="TECH",
         head="Google launches Gemini 4 Live, 'three times faster'",
         deck=("Voice answers in 0.39 seconds; live translation in "
               "70-plus languages."),
         source="The Decoder", tag="", icon="spark"),
    dict(region="EUR-W",
         head="Germany summons Russian envoy over embassy damage",
         deck=("Berlin protested a drone incident near its Kyiv embassy "
               "in Lugano."),
         source="Reuters", tag="", icon="embassy"),
    dict(region="E-ASIA",
         head="China flies combat patrols over the East China Sea",
         deck=("Beijing called it a reply to Japanese 'provocations'; "
               "Tokyo scrambled jets."),
         source="Jiji Press", tag="", icon="jet"),
    dict(region="E-ASIA",
         head="Kim makes first state visit to China; Xi pledges closer ties",
         deck=("Beijing gave Kim a red-carpet welcome despite strains "
               "over Russia."),
         source="Japan Times", tag="", icon="flags"),
    dict(region="E-ASIA",
         head="South Korea court upholds ex-first lady's five-year term",
         deck=("The top court confirmed the five-year sentence in the "
               "jobs-for-gifts case."),
         source="Japan Times", tag="", icon="gavel"),
    dict(region="AFRICA",
         head="More than 100 feared dead as migrant boat runs aground",
         deck=("The boat left Senegal with about 300 aboard; the toll "
               "is disputed and unverified."),
         source="IOM", tag="UNVERIFIED", icon="boat"),
    dict(region="MKT",
         head="Salesforce slides 10% as Snowflake jumps 8.5%",
         deck=("Both beat revenue forecasts, but only Snowflake raised "
               "its outlook."),
         source="CNBC", tag="", icon="chart"),
    dict(region="MKT",
         head="US private employers add 76,000 jobs in November",
         deck=("Hiring missed the 80,000 forecast; October was revised "
               "down to 67,000."),
         source="ADP", tag="", icon="briefcase"),
]

# fields: region, head, source, tag
HEADLINES = [
    dict(region="EUR-E",
         head="Russia says it downed 918 drones — CLAIMED [CNA]",
         source="CNA", tag="CLAIMED"),
    dict(region="EUR-E",
         head="Ukraine drones hit Taneco refinery in Tatarstan [Reuters]",
         source="Reuters", tag=""),
    dict(region="EUR-E",
         head="Russia says it hit two arms ships — CLAIMED [Reuters]",
         source="Reuters", tag="CLAIMED"),
    dict(region="EUR-W",
         head="Denmark, France to sign nuclear deterrence pact [Reuters]",
         source="Reuters", tag=""),
    dict(region="EUR-W",
         head="Norway ousts Nobel Peace Prize chair [Straits Times]",
         source="Straits Times", tag=""),
    dict(region="EUR-W",
         head="Le Pen: debt risk leaves no room for Ukraine aid [AFP]",
         source="AFP", tag=""),
    dict(region="NA",
         head="US Treasury moves on Pakistani bank in UAE [Treasury]",
         source="US Treasury", tag=""),
    dict(region="ME",
         head="Storm floods 20,000 tents in Gaza [Xinhua]",
         source="Xinhua", tag=""),
    dict(region="AFRICA",
         head="UN warns famine 'flashing red' in three nations [UN]",
         source="UN", tag=""),
    dict(region="E-ASIA",
         head="Strongest El Niño on record to peak in Dec–Jan [WMO]",
         source="WMO", tag=""),
    dict(region="S-ASIA",
         head="Two helicopters collide near Everest [Al Jazeera]",
         source="Al Jazeera", tag=""),
    dict(region="EUR-W",
         head="Canary Islands see record migrant arrivals in Nov [IOM]",
         source="IOM", tag=""),
    dict(region="LATAM",
         head="Argentina poverty rises to 43.4% in third quarter [UCA]",
         source="UCA", tag=""),
    dict(region="NA",
         head="Supreme Court weighs bans on AR-15-style rifles [AP]",
         source="AP", tag=""),
    dict(region="NA",
         head="Pentagon says China tested a weapon in orbit [AP]",
         source="AP", tag=""),
    dict(region="NA",
         head="Texas mosque fires investigated as suspected arson [AP]",
         source="AP", tag=""),
    dict(region="NA",
         head="Army sets Saturday execution for Fort Hood gunman [AP]",
         source="AP", tag=""),
    dict(region="TECH",
         head="Sanders calls AI a national emergency [Senate]",
         source="Senate", tag=""),
    dict(region="TECH",
         head="Nvidia and SpaceX plan datacenters in orbit [The Context]",
         source="The Context", tag=""),
    dict(region="TECH",
         head="Jeff Dean's Discovery Loop raises $1.2bn seed [The Context]",
         source="The Context", tag=""),
    dict(region="TECH",
         head="Eight tech giants back post-quantum push [AI Pulse]",
         source="AI Pulse", tag=""),
    dict(region="TECH",
         head="New York Times kills its developer API [The Context]",
         source="The Context", tag=""),
    dict(region="LATAM",
         head="About 360 migrants found locked in a truck in Mexico [AP]",
         source="AP", tag=""),
]

# (UTC time, text, source) — texts kept short so they never run into
# the right-aligned source tag.
TIMELINE = [
    ("00:48", "UN fears hundreds dead in Mauritania boat disaster", "IOM"),
    ("02:00", "Houthi missile at Riyadh intercepted; four hurt", "Al Jazeera"),
    ("05:00", "Nepal declares 3,915 missing flood victims dead", "AFP"),
    ("06:00", "Russian missile hits Kyiv shopping centre; four killed", "AP"),
    ("10:00", "Germany summons Russian ambassador over embassy damage", "Reuters"),
    ("11:00", "Iran's Guards say tanker hit a sea mine in Hormuz", "Reuters"),
    ("12:00", "Bitcoin sinks below $51,000, a two-year low", "CoinDesk"),
    ("15:00", "Nvidia's Huang testifies before the US Senate", "AP"),
]

# (label, lat, lon, label side: 'r' right, 'l' left, 'a' above, 'b' below)
# Sides were chosen so no two labels collide at the drawn map scale.
MARKERS = [
    ("KYIV", 50.45, 30.52, "r"),
    ("WASHINGTON", 38.90, -77.04, "l"),
    ("BERLIN", 52.52, 13.40, "l"),
    ("RIYADH", 24.71, 46.68, "l"),
    ("HORMUZ", 26.50, 56.30, "a"),
    ("KATHMANDU", 27.72, 85.32, "b"),
    ("BEIJING", 39.90, 116.40, "a"),
    ("SEOUL", 37.57, 126.98, "r"),
    ("NOUADHIBOU", 20.93, -17.03, "b"),
    ("TOKYO", 35.68, 139.69, "b"),
]

REGION_LABEL = {
    "NA": "NORTH AMERICA", "LATAM": "LATIN AMERICA",
    "EUR-W": "EUROPE WEST", "EUR-E": "EUROPE EAST & UKRAINE",
    "ME": "MIDDLE EAST", "AFRICA": "AFRICA", "S-ASIA": "SOUTH ASIA",
    "E-ASIA": "EAST ASIA & PACIFIC", "MKT": "MARKETS & BUSINESS",
    "TECH": "TECH & SCIENCE",
}

SOURCES_LINE = ("Sources: Reuters, AP, AFP, CNA, CoinDesk, Al Jazeera, "
                "Jiji Press, Japan Times, The Decoder, CNBC, ADP, IOM, "
                "UCA, The Context, AI Pulse, WMO, UN, US Treasury, "
                "Xinhua, Straits Times")
DATE_CHECK = ("DATE CHECK: every story first reported 3 Dec 2026 — in "
              "UTC, or where it was already 3 Dec. CLAIMED = one party's "
              "assertion; UNVERIFIED = disputed figure.")
TITLE = ("Thursday 3 December 2026 in One Picture — 38 Sourced Stories, "
         "UTC Timeline & World Map")

# ------------------------------------------------- program-drawn pictures
def _star4(cv, cx, cy, r, color):
    cv.poly([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
             (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
             (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
             (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)], color)


def _burst(cv, cx, cy, r, color):
    pts = []
    for i in range(16):
        ang = math.pi * i / 8.0
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    cv.poly(pts, color)


def icon_tanker(cv, x, y, w, h):
    sky = (222, 232, 240)
    cv.fill_rect(x, y, w, h, sky)
    cv.disc(x + w - 12, y + 11, 7, (244, 196, 66))
    sea = (36, 90, 140)
    for k in range(3):
        yy = y + h - 16 + k * 6
        cv.hline(x + 3, yy, w - 6, sea)
        cv.hline(x + 8, yy + 3, w - 16, (120, 170, 205))
    cv.poly([(x + 8, y + h - 22), (x + w - 8, y + h - 22),
             (x + w - 14, y + h - 12), (x + 14, y + h - 12)], (30, 34, 44))
    cv.fill_rect(x + w // 2 - 4, y + h - 34, 8, 12, (120, 30, 30))
    cv.fill_rect(x + w // 2 - 1, y + h - 42, 2, 8, INK)
    _burst(cv, x + w // 2, y + 16, 12, (240, 140, 30))
    _burst(cv, x + w // 2, y + 16, 6, (250, 210, 60))
    cv.disc(x + 12, y + 12, 3, (110, 110, 110))
    cv.disc(x + 18, y + 9, 2, (140, 140, 140))


def icon_missile(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (228, 234, 240))
    cv.fill_rect(x + 8, y + h - 26, 26, 26, (90, 96, 110))
    cv.fill_rect(x + 8, y + h - 32, 26, 6, (60, 64, 78))
    for r in range(3):
        for c in range(3):
            cv.fill_rect(x + 12 + c * 8, y + h - 22 + r * 7, 4, 4,
                         (250, 210, 90))
    cv.line(x + 14, y + h - 32, x + w - 10, y + 12, (185, 28, 28))
    cv.line(x + 15, y + h - 30, x + w - 9, y + 14, (185, 28, 28))
    cv.poly([(x + w - 10, y + 12), (x + w - 20, y + 10),
             (x + w - 16, y + 20)], (120, 30, 30))
    _burst(cv, x + w - 14, y + 16, 9, (240, 140, 30))
    cv.disc(x + 44, y + 30, 2, (185, 28, 28))
    cv.disc(x + 50, y + 38, 2, (185, 28, 28))


def icon_document(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (238, 236, 228))
    cv.fill_rect(x + 14, y + 6, 34, 48, WHITE)
    cv.rect(x + 14, y + 6, 34, 48, INK)
    cv.poly([(x + 40, y + 6), (x + 48, y + 14), (x + 40, y + 14)],
            (200, 200, 190))
    for k in range(4):
        cv.fill_rect(x + 18, y + 14 + k * 8, 22 - k * 3, 3, (90, 96, 110))
    cv.disc(x + 42, y + 44, 8, RED)
    cv.line(x + 38, y + 44, x + 41, y + 47, WHITE)
    cv.line(x + 41, y + 47, x + 47, y + 40, WHITE)


def icon_chip(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (226, 232, 238))
    for k in range(4):
        cv.fill_rect(x + 16 + k * 8, y + 6, 3, 8, GOLD)
        cv.fill_rect(x + 16 + k * 8, y + h - 14, 3, 8, GOLD)
        cv.fill_rect(x + 6, y + 16 + k * 8, 8, 3, GOLD)
        cv.fill_rect(x + w - 14, y + 16 + k * 8, 8, 3, GOLD)
    cv.fill_rect(x + 16, y + 16, 30, 30, (30, 34, 44))
    cv.fill_rect(x + 22, y + 22, 18, 18, (52, 84, 120))
    cv.fill_rect(x + 27, y + 27, 8, 8, (250, 210, 90))


def icon_spark(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (232, 228, 246))
    _star4(cv, x + w // 2, y + h // 2 - 4, 16, (88, 28, 135))
    _star4(cv, x + w // 2, y + h // 2 - 4, 8, (250, 210, 90))
    _star4(cv, x + 12, y + 14, 6, (88, 28, 135))
    _star4(cv, x + w - 12, y + h - 14, 5, (88, 28, 135))
    for k in range(3):
        cv.line(x + 10 + k * 4, y + h - 12, x + 14 + k * 4, y + h - 20,
                (88, 28, 135))


def icon_embassy(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (235, 238, 232))
    cv.poly([(x + 10, y + 22), (x + w // 2, y + 8),
             (x + w - 10, y + 22)], (120, 30, 30))
    for k in range(3):
        cv.fill_rect(x + 14 + k * 13, y + 24, 6, 22, (210, 205, 190))
    cv.fill_rect(x + 10, y + 46, w - 20, 5, (90, 90, 88))
    cv.fill_rect(x + w - 14, y + 8, 2, 18, INK)
    cv.poly([(x + w - 12, y + 8), (x + w - 2, y + 11),
             (x + w - 12, y + 14)], (185, 28, 28))


def icon_jet(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (220, 232, 244))
    cv.ellipse(x + 14, y + 12, 9, 4, WHITE)
    cv.ellipse(x + w - 16, y + 20, 8, 4, WHITE)
    cv.poly([(x + 10, y + 34), (x + w - 8, y + 26), (x + w - 8, y + 32),
             (x + 10, y + 40)], (60, 64, 78))
    cv.poly([(x + 26, y + 30), (x + 34, y + 18), (x + 38, y + 30)],
            (90, 96, 110))
    cv.poly([(x + 26, y + 36), (x + 34, y + 46), (x + 38, y + 36)],
            (90, 96, 110))
    for k in range(3):
        cv.hline(x + 6 + k * 3, y + h - 10 - k * 3, 12, (150, 160, 175))


def icon_flags(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (238, 236, 230))
    cv.fill_rect(x + 16, y + 8, 2, 44, INK)
    cv.fill_rect(x + 40, y + 8, 2, 44, INK)
    cv.poly([(x + 18, y + 8), (x + 38, y + 8), (x + 34, y + 16),
             (x + 38, y + 24), (x + 18, y + 24)], (185, 28, 28))
    _star4(cv, x + 25, y + 16, 4, (250, 210, 90))
    cv.poly([(x + 42, y + 8), (x + 58, y + 8), (x + 54, y + 16),
             (x + 58, y + 24), (x + 42, y + 24)], (29, 78, 150))
    cv.disc(x + 48, y + 16, 3, WHITE)
    cv.fill_rect(x + 10, y + 52, 44, 3, (90, 90, 88))


def icon_gavel(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (236, 232, 224))
    cv.poly([(x + 12, y + 16), (x + 34, y + 8), (x + 38, y + 16),
             (x + 16, y + 24)], (120, 90, 40))
    cv.line(x + 26, y + 20, x + 44, y + 44, (90, 60, 30))
    cv.line(x + 27, y + 22, x + 45, y + 46, (90, 60, 30))
    cv.fill_rect(x + 34, y + 46, 18, 5, (90, 60, 30))
    cv.fill_rect(x + 10, y + 40, 16, 12, (185, 28, 28))
    cv.fill_rect(x + 10, y + 40, 16, 3, (120, 30, 30))


def icon_boat(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (222, 234, 240))
    cv.disc(x + w - 13, y + 11, 7, (244, 196, 66))
    cv.line(x + w // 2, y + 10, x + w // 2, y + 34, INK)
    cv.poly([(x + w // 2 + 2, y + 12), (x + w // 2 + 2, y + 32),
             (x + w // 2 + 16, y + 32)], (240, 240, 235))
    cv.poly([(x + 10, y + 34), (x + w - 10, y + 34),
             (x + w - 16, y + 42), (x + 16, y + 42)], (120, 60, 30))
    for k in range(3):
        yy = y + h - 12 + k * 4
        cv.hline(x + 4, yy, w - 8, (36, 90, 140))
        cv.hline(x + 10, yy + 2, w - 20, (120, 170, 205))


def icon_chart(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (232, 238, 232))
    cv.line(x + 8, y + h - 10, x + w - 8, y + h - 10, INK)
    cv.line(x + 8, y + h - 10, x + 8, y + 10, INK)
    heights = [14, 24, 10, 30]
    cols = [(21, 94, 64), (185, 28, 28), (21, 94, 64), (21, 94, 64)]
    for k in range(4):
        bh = heights[k]
        cv.fill_rect(x + 13 + k * 11, y + h - 10 - bh, 8, bh, cols[k])
    cv.line(x + 12, y + h - 26, x + w - 10, y + 12, (185, 28, 28))
    cv.poly([(x + w - 10, y + 12), (x + w - 18, y + 12),
             (x + w - 12, y + 20)], (185, 28, 28))


def icon_briefcase(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (232, 236, 240))
    cv.fill_rect(x + 22, y + 8, 18, 6, (90, 60, 30))
    cv.fill_rect(x + 12, y + 14, 38, 30, (120, 90, 40))
    cv.fill_rect(x + 12, y + 14, 38, 8, (90, 60, 30))
    cv.fill_rect(x + 28, y + 20, 6, 6, (250, 210, 90))
    cv.line(x + 16, y + 34, x + 16, y + 40, WHITE)
    cv.line(x + 26, y + 30, x + 26, y + 40, WHITE)
    cv.line(x + 36, y + 36, x + 36, y + 40, WHITE)
    cv.line(x + 46, y + 32, x + 46, y + 40, WHITE)


def icon_waves(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (222, 232, 240))
    cv.poly([(x + 6, y + 34), (x + 22, y + 10), (x + 38, y + 34)],
            (90, 110, 140))
    cv.poly([(x + 26, y + 34), (x + 40, y + 16), (x + 54, y + 34)],
            (52, 84, 120))
    cv.poly([(x + 19, y + 15), (x + 22, y + 10), (x + 25, y + 15),
             (x + 22, y + 18)], WHITE)
    for k in range(3):
        yy = y + h - 12 + k * 4
        cv.hline(x + 4, yy, w - 8, (36, 90, 140))
        cv.hline(x + 10, yy + 2, w - 20, (120, 170, 205))


def hero_skyline(cv, x, y, w, h):
    """Small city skyline with smoke for the lead story's foot strip."""
    cv.fill_rect(x, y, w, h, (232, 226, 210))
    base = y + h
    heights = [16, 26, 12, 30, 20, 34, 14, 24]
    bw = w // len(heights)
    for k, bh in enumerate(heights):
        bx = x + k * bw + 1
        cv.fill_rect(bx, base - bh, bw - 2, bh, (70, 76, 92))
        for wy in range(base - bh + 4, base - 4, 7):
            cv.fill_rect(bx + 2, wy, 3, 3, (250, 210, 90))
    cv.disc(x + int(w * 0.62), y + 6, 4, (110, 110, 110))
    cv.disc(x + int(w * 0.66), y + 3, 3, (140, 140, 140))
    cv.poly([(x + int(w * 0.78), y + h - 2), (x + int(w * 0.82), y + 2),
             (x + int(w * 0.86), y + h - 2)], (240, 140, 30))


ICONS = {
    "tanker": icon_tanker, "missile": icon_missile,
    "document": icon_document, "chip": icon_chip,
    "spark": icon_spark, "embassy": icon_embassy,
    "jet": icon_jet, "flags": icon_flags, "gavel": icon_gavel,
    "boat": icon_boat, "chart": icon_chart,
    "briefcase": icon_briefcase, "waves": icon_waves,
    "skyline": hero_skyline,
}

# ------------------------------------------------------------------ layout
def load_worldmap(base):
    """Read worldmap.txt at run time; returns (rows, cols, grid) or None."""
    path = os.path.join(base, "worldmap.txt")
    try:
        with open(path, "r") as fh:
            lines = [ln.rstrip("\n") for ln in fh if ln.strip()]
    except OSError:
        return None
    if not lines:
        return None
    width = max(len(ln) for ln in lines)
    grid = [ln.ljust(width, ".") for ln in lines]
    return (len(grid), width, grid)


def draw_masthead(cv, fonts):
    draw_text(cv, fonts, MARGIN, 30, "THURSDAY EDITION", 11, RED, bold=True)
    draw_text(cv, fonts, W - MARGIN, 30, "THE WORLD IN ONE PICTURE", 11,
              MUTED, bold=True, align="right")
    draw_text(cv, fonts, W // 2, 72, "THE WORLD TODAY", 46, NAVY, bold=True,
              align="center")
    draw_text(cv, fonts, W // 2, 100, "Thursday, 3 December 2026", 17, INK,
              bold=True, align="center")
    cv.fill_rect(MARGIN, 110, CW, 3, NAVY)
    cv.fill_rect(MARGIN, 115, CW, 1, NAVY)


def draw_hero(cv, fonts, y, h):
    x = MARGIN
    lw = 556
    rw = 400
    rx = MARGIN + lw + 12
    # ---- left lead story
    lead = HEROES[0] if HEROES else None
    cv.fill_rect(x, y, lw, h, WHITE)
    cv.rect(x, y, lw, h, INK, 2)
    cv.fill_rect(x, y, lw, 4, RED)
    if lead is not None:
        kx = x + 12
        draw_segments(cv, fonts, kx, y + 24,
                      [("TOP STORY — ", RED),
                       (REGION_LABEL[lead["region"]], RED),
                       ("  ·  " + lead["source"], MUTED)],
                      11, bold=True)
        hero_skyline(cv, x + lw - 140, y + 8, 128, 26)
        draw_para(cv, fonts, kx, y + 60, lead["head"], 26, INK, lw - 24, 35,
                  bold=True, max_lines=2)
        draw_para(cv, fonts, kx, y + 60 + 35 + 17, lead["deck"], 12.5, INK,
                  lw - 24, 17, max_lines=2)
        cv.hline(x + 12, y + h - 16, lw - 24, HAIR)
        draw_text(cv, fonts, kx, y + h - 4,
                  "Context: the National Opera was hit; Chernihiv lost all power.",
                  10.5, MUTED)
    else:
        draw_text(cv, fonts, x + 12, y + 40, "No stories recorded.",
                  16, MUTED, bold=True)
    # ---- right stacked stories
    by = y
    bh = (h - 4) // 2
    for hero in HEROES[1:3]:
        cv.fill_rect(rx, by, rw, bh, WHITE)
        cv.rect(rx, by, rw, bh, INK, 1)
        cv.fill_rect(rx, by, 4, bh,
                     REGION_COLORS.get(hero["region"], NAVY))
        ix = rx + rw - 62
        ICONS[hero["icon"]](cv, ix, by + 6, 54, bh - 12)
        tx = rx + 14
        tw = rw - 14 - 70
        draw_segments(cv, fonts, tx, by + 16,
                      [(REGION_LABEL[hero["region"]], RED),
                       ("  ·  " + hero["source"], MUTED)],
                      10, bold=True)
        draw_para(cv, fonts, tx, by + 38, hero["head"], 16, INK, tw,
                  22, bold=True, max_lines=2)
        draw_para(cv, fonts, tx, by + 75, hero["deck"], 10.5,
                  MUTED, tw, 15, max_lines=1)
        by += bh + 4


def draw_map_panel(cv, fonts, x, y, w, h, worldmap):
    cv.fill_rect(x, y, w, h, WHITE)
    cv.rect(x, y, w, h, INK, 1)
    cv.fill_rect(x, y, w, 22, NAVY)
    draw_text(cv, fonts, x + 10, y + 16, "WHERE THE DAY HAPPENED", 12,
              WHITE, bold=True)
    draw_text(cv, fonts, x + w - 10, y + 16, "10 PLACES", 10, (200, 210, 225),
              bold=True, align="right")
    map_x = x + 8
    map_y = y + 28
    map_h = h - 36
    if worldmap is None:
        draw_text(cv, fonts, x + w // 2, y + h // 2,
                  "Map data unavailable", 12, MUTED, align="center")
        return
    rows, cols, grid = worldmap
    pitch = min((w - 16) / cols, map_h / rows)
    mw = int(cols * pitch)
    mh = int(rows * pitch)
    ox = map_x + (w - 16 - mw) // 2
    oy = map_y + (map_h - mh) // 2
    cv.fill_rect(ox - 2, oy - 2, mw + 4, mh + 4, SEA)
    cell = pitch
    for r in range(rows):
        row = grid[r]
        for c in range(cols):
            if row[c] != "#":
                cv.put(int(ox + c * cell + cell / 2),
                       int(oy + r * cell + cell / 2), (188, 204, 222))
    for r in range(rows):
        row = grid[r]
        for c in range(cols):
            if row[c] == "#":
                cv.fill_rect(int(ox + c * cell), int(oy + r * cell),
                             max(1, int(cell) - 0), max(1, int(cell) - 0),
                             LAND)
    # markers
    for (label, lat, lon, side) in MARKERS:
        col = int((lon + 180.0) * 0.3)
        row = int((90.0 - lat) * 0.3)
        px = int(ox + col * cell + cell / 2)
        py = int(oy + row * cell + cell / 2)
        cv.disc(px, py, 3, RED)
        cv.ring(px, py, 4, WHITE)
        font = fonts.get(True)
        lw = font.text_width(label, 9)
        if side == "r":
            lx, ly = px + 7, py + 3
        elif side == "l":
            lx, ly = px - 7 - lw, py + 3
        elif side == "a":
            lx, ly = px - lw // 2, py - 6
        else:
            lx, ly = px - lw // 2, py + 13
        for (dx, dy) in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            draw_text(cv, fonts, lx + dx, ly + dy, label, 9, WHITE, bold=True)
        draw_text(cv, fonts, lx, ly, label, 9, RED, bold=True)


def draw_timeline(cv, fonts, x, y, w, h):
    cv.fill_rect(x, y, w, h, WHITE)
    cv.rect(x, y, w, h, INK, 1)
    cv.fill_rect(x, y, w, 22, NAVY)
    draw_text(cv, fonts, x + 10, y + 16, "THE DAY IN UTC", 12, WHITE,
              bold=True)
    draw_text(cv, fonts, x + w - 10, y + 16, "ALL TIMES UTC", 10,
              (200, 210, 225), bold=True, align="right")
    ty = y + 22 + 15
    font = fonts.get(False)
    for (t, text, src) in TIMELINE:
        draw_text(cv, fonts, x + 10, ty, t, 11, RED, bold=True)
        src_w = font.text_width(src, 10)
        avail = w - 56 - 10 - src_w - 8
        full = text
        while text and font.text_width(text + "…", 11) > avail:
            text = text[:-1]
        if text != full:
            text = text + "…"
        draw_text(cv, fonts, x + 56, ty, text, 11, INK)
        draw_text(cv, fonts, x + w - 10, ty, src, 10, MUTED, align="right")
        ty += 15
    draw_text(cv, fonts, x + 10, y + h - 6,
              "Events first reported 3 Dec 2026.", 9, MUTED)

def region_tally():
    counts = {}
    for s in HEROES + ILLUSTRATED + HEADLINES:
        counts[s["region"]] = counts.get(s["region"], 0) + 1
    order = ["NA", "LATAM", "EUR-W", "EUR-E", "ME", "AFRICA",
             "S-ASIA", "E-ASIA", "MKT", "TECH"]
    return " · ".join("%s %d" % (r, counts.get(r, 0)) for r in order
                      if counts.get(r, 0) > 0)


def draw_illustrated(cv, fonts, y):
    cv.fill_rect(MARGIN, y, CW, 22, NAVY)
    draw_text(cv, fonts, MARGIN + 10, y + 16,
              "ILLUSTRATED — TWELVE STORIES IN PICTURES", 13, WHITE,
              bold=True)
    draw_text(cv, fonts, W - MARGIN - 10, y + 16, "DRAWN IN CODE", 10,
              (200, 210, 225), bold=True, align="right")
    gy = y + 28
    card_w = 316
    card_h = 79
    gap = 10
    for idx, st in enumerate(ILLUSTRATED):
        row, col = divmod(idx, 3)
        x = MARGIN + col * (card_w + gap)
        cy = gy + row * (card_h + 6)
        tint = CARD_TINTS[idx % len(CARD_TINTS)]
        cv.fill_rect(x, cy, card_w, card_h, tint)
        stipple(cv, x, cy, card_w, card_h)
        cv.rect(x, cy, card_w, card_h, HAIR, 1)
        ICONS[st["icon"]](cv, x + 6, cy + 6, 64, 64)
        tx = x + 76
        tw = card_w - 76 - 8
        parts = [(REGION_LABEL[st["region"]],
                  REGION_COLORS.get(st["region"], NAVY)),
                 ("  ·  " + st["source"], MUTED)]
        if st["tag"]:
            parts.append(("  ·  " + st["tag"], RED))
        draw_segments(cv, fonts, tx, cy + 12, parts, 9, bold=True)
        draw_para(cv, fonts, tx, cy + 30, st["head"], 13, INK, tw, 18,
                  bold=True, max_lines=2)
        draw_para(cv, fonts, tx, cy + 62, st["deck"], 10, INK, tw, 14,
                  max_lines=2)
    if not ILLUSTRATED:
        draw_text(cv, fonts, MARGIN + 10, gy + 20,
                  "No illustrated stories.", 13, MUTED)


def _headline_parts(head):
    """Split a headline so CLAIMED / UNVERIFIED renders in red."""
    for tag in ("CLAIMED", "UNVERIFIED"):
        if tag in head:
            pre, _, post = head.partition(tag)
            return [(pre, INK), (tag, RED), (post, INK)]
    return [(head, INK)]


def draw_headlines(cv, fonts, hy, ly):
    total = len(HEROES) + len(ILLUSTRATED) + len(HEADLINES)
    draw_text(cv, fonts, MARGIN, hy + 14,
              "MORE OF THE DAY — %d HEADLINES" % len(HEADLINES), 13, NAVY,
              bold=True)
    tally = "%d SOURCED STORIES  ·  %s" % (total, region_tally())
    draw_text(cv, fonts, W - MARGIN, hy + 13, tally, 10, MUTED, bold=True,
              align="right")
    cv.fill_rect(MARGIN, hy + 18, CW, 1, NAVY)
    if not HEADLINES:
        draw_text(cv, fonts, MARGIN, ly + 20, "No further headlines.",
                  12, MUTED)
        return
    col_w = 316
    cols = [[], [], []]
    for i, st in enumerate(HEADLINES):
        cols[i % 3].append(st)
    budget = 112
    chosen = None
    for size in (10.5, 10, 9.5, 9):
        font = fonts.get(False)
        pitch = int(math.ceil(font.height(size) * 1.15))
        heights = []
        ok = True
        for col in cols:
            hgt = 0
            for st in col:
                lines = wrap_text(font, st["head"], size, col_w - 12)
                hgt += len(lines) * pitch
            heights.append(hgt)
            if hgt > budget:
                ok = False
        if ok:
            chosen = (size, pitch)
            break
    assert chosen is not None, "headline list does not fit"
    size, pitch = chosen
    font = fonts.get(False)
    for ci, col in enumerate(cols):
        x = MARGIN + ci * (col_w + 10)
        yy = ly
        for st in col:
            lines = wrap_text(font, st["head"], size, col_w - 12)
            for li, line in enumerate(lines):
                base = yy + li * pitch
                cv.disc(x + 3, base - 3, 2,
                        REGION_COLORS.get(st["region"], NAVY))
                draw_segments(cv, fonts, x + 10, base,
                              _headline_parts(line), size)
            yy += len(lines) * pitch


def draw_footer(cv, fonts):
    cv.fill_rect(MARGIN, 992, CW, 2, NAVY)
    draw_text(cv, fonts, MARGIN, 1006, SOURCES_LINE, 9, MUTED)
    draw_text(cv, fonts, MARGIN, 1019, DATE_CHECK, 9, MUTED)


def build_image(base):
    fonts = Fonts(base)
    worldmap = load_worldmap(base)
    cv = Canvas(W, H, PAPER)
    stipple(cv, 0, 0, W, H)
    draw_masthead(cv, fonts)
    draw_hero(cv, fonts, 120, 160)
    draw_map_panel(cv, fonts, MARGIN, 288, 466, 176, worldmap)
    draw_timeline(cv, fonts, MARGIN + 466 + 12, 288, 490, 176)
    draw_illustrated(cv, fonts, 472)
    draw_headlines(cv, fonts, 842, 868)
    draw_footer(cv, fonts)
    return cv


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or os.path.join(
        base, "output")
    os.makedirs(out_dir, exist_ok=True)
    total = len(HEROES) + len(ILLUSTRATED) + len(HEADLINES)
    assert total == 38, "story count is %d, expected 38" % total
    cv = build_image(base)
    png = encode_png(W, H, cv.buf)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png)
    print("wrote %s (%d bytes, %dx%d)" % (path, len(png), W, H))
    return 0


if __name__ == "__main__":
    sys.exit(main())
