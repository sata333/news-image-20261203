#!/usr/bin/env python3
"""The World Today — Thursday 3 December 2026.

Draws a one-page newspaper broadsheet summing up the complete
3 December 2026 (UTC) news day, using only the Python standard library.

Output: $MAKEFUN_OUTPUT_DIR/entry.png, else output/entry.png next to
this file. Deterministic: two runs produce byte-identical PNGs.

Fonts are bundled in fonts/ (Liberation family, SIL OFL); system fonts
are only a fallback. The world map land bitmap is read from
worldmap.txt (108 x 45, '#' = land), shipped in this repository.
"""

import json
import math
import os
import struct
import sys
import zlib

W, H = 1024, 1024

# ---------------------------------------------------------------- PNG writer

def _crc32(data):
    return zlib.crc32(data) & 0xFFFFFFFF


def _chunk(kind, data):
    out = struct.pack(">I", len(data)) + kind + data
    out += struct.pack(">I", _crc32(kind + data))
    return out


def write_png(path, width, height, rgb):
    """rgb: bytes, 3 bytes per pixel, row-major, no filter per row."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 6)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", ihdr)
    png += _chunk(b"IDAT", comp)
    png += _chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
    # The grader reads /output as a different user; ensure the PNG is
    # world-readable regardless of the caller's umask.
    os.chmod(path, 0o644)


# ---------------------------------------------------------------- canvas

class Canvas:
    def __init__(self, width, height, bg):
        self.w = width
        self.h = height
        self.px = bytearray(bg) * (width * height)

    def set(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = rgb

    def blend(self, x, y, rgb, alpha):
        """alpha 0..255 over the current pixel."""
        if alpha <= 0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        if alpha >= 255:
            self.set(x, y, rgb)
            return
        i = (y * self.w + x) * 3
        a = alpha / 255.0
        self.px[i] = int(rgb[0] * a + self.px[i] * (1 - a) + 0.5)
        self.px[i + 1] = int(rgb[1] * a + self.px[i + 1] * (1 - a) + 0.5)
        self.px[i + 2] = int(rgb[2] * a + self.px[i + 2] * (1 - a) + 0.5)

    def rect(self, x, y, w, h, rgb):
        x0 = max(0, int(x)); y0 = max(0, int(y))
        x1 = min(self.w, int(x + w)); y1 = min(self.h, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(rgb) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def hline(self, x, y, w, rgb, thick=1):
        self.rect(x, y, w, thick, rgb)

    def vline(self, x, y, h, rgb, thick=1):
        self.rect(x, y, thick, h, rgb)

    def line(self, x0, y0, x1, y1, rgb, thick=1):
        """Bresenham line with square brush (integer coords)."""
        x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
        dx = abs(x1 - x0); dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        r = thick // 2
        for _ in range(dx - dy + 2):
            self.rect(x0 - r, y0 - r, thick, thick, rgb)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy; x0 += sx
            if e2 <= dx:
                err += dx; y0 += sy

    def circle(self, cx, cy, r, rgb, fill=True):
        cx, cy = int(round(cx)), int(round(cy))
        r = int(r)
        for yy in range(cy - r, cy + r + 1):
            dy = yy - cy
            span = int(math.sqrt(max(0, r * r - dy * dy)))
            if fill:
                self.rect(cx - span, yy, span * 2 + 1, 1, rgb)
            else:
                self.set(cx - span, yy, rgb)
                self.set(cx + span, yy, rgb)
        if not fill:
            for xx in range(cx - r, cx + r + 1):
                dx = xx - cx
                span = int(math.sqrt(max(0, r * r - dx * dx)))
                self.set(xx, cy - span, rgb)
                self.set(xx, cy + span, rgb)

    def poly(self, pts, rgb):
        """Fill a polygon with the even-odd rule."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        n = len(pts)
        for y in range(y0, y1):
            xs = []
            yc = y + 0.5
            for i in range(n):
                x0, ya = pts[i]
                x1, yb = pts[(i + 1) % n]
                if (ya <= yc < yb) or (yb <= yc < ya):
                    t = (yc - ya) / (yb - ya)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = int(math.ceil(xs[k])); xb = int(math.floor(xs[k + 1]))
                if xb >= xa:
                    self.rect(xa, y, xb - xa + 1, 1, rgb)

    def rounded_rect(self, x, y, w, h, r, rgb, fill=True):
        if fill:
            self.rect(x + r, y, w - 2 * r, h, rgb)
            self.rect(x, y + r, w, h - 2 * r, rgb)
            for cx, cy in ((x + r, y + r), (x + w - r - 1, y + r),
                           (x + r, y + h - r - 1), (x + w - r - 1, y + h - r - 1)):
                self.circle(cx, cy, r, rgb)
        else:
            self.hline(x + r, y, w - 2 * r, rgb)
            self.hline(x + r, y + h - 1, w - 2 * r, rgb)
            self.vline(x, y + r, h - 2 * r, rgb)
            self.vline(x + w - 1, y + r, h - 2 * r, rgb)

    def blit_alpha(self, x0, y0, bitmap, bw, bh, rgb):
        """Blit a grayscale alpha bitmap (bytes, 0..255) onto the canvas."""
        for yy in range(bh):
            y = y0 + yy
            if y < 0 or y >= self.h:
                continue
            row = bitmap[yy * bw:(yy + 1) * bw]
            for xx in range(bw):
                a = row[xx]
                if a:
                    self.blend(x0 + xx, y, rgb, a)


# ---------------------------------------------------------------- palette

PAPER = bytes((250, 247, 238))
INK = (24, 24, 28)
NAVY = (18, 38, 74)
RED = (178, 34, 34)
BLUE = (31, 78, 140)
TEAL = (15, 110, 105)
GOLD = (176, 124, 18)
GREEN = (34, 110, 52)
GREY = (104, 104, 100)
LIGHT = (238, 233, 220)
MIDGREY = (210, 205, 192)
CARD_TINTS = [
    (235, 240, 247), (247, 235, 232), (236, 244, 236),
    (247, 242, 228), (240, 236, 246), (232, 243, 243),
]
ACCENTS = [RED, BLUE, TEAL, GOLD, GREEN, (128, 52, 110), (176, 84, 18),
           (24, 90, 110), (140, 40, 60), (60, 96, 44)]

# ---------------------------------------------------------------- TrueType font

class TTFont:
    """Minimal TrueType reader: cmap (fmt 4/12), glyf outlines, hmtx."""

    def __init__(self, path):
        with open(path, "rb") as fh:
            self.data = fh.read()
        d = self.data
        if d[:4] not in (b"\x00\x01\x00\x00", b"true", b"OTTO"):
            raise ValueError("not a TTF file: %s" % path)
        ntab = struct.unpack(">H", d[4:6])[0]
        self.tables = {}
        self._glyph_cache = {}
        self._table_cache = {}
        for i in range(ntab):
            off = 12 + i * 16
            tag = d[off:off + 4].decode("latin-1")
            toff, tlen = struct.unpack(">II", d[off + 8:off + 16])
            self.tables[tag] = (toff, tlen)
        head = self._table("head")
        self.upem = struct.unpack(">H", head[18:20])[0]
        hhea = self._table("hhea")
        self.ascent, self.descent, self.line_gap = struct.unpack(">hhh", hhea[4:10])
        self.num_hmetrics = struct.unpack(">H", hhea[34:36])[0]
        maxp = self._table("maxp")
        self.num_glyphs = struct.unpack(">H", maxp[4:6])[0]
        self._parse_cmap()

    def _table(self, tag):
        if tag in self._table_cache:
            return self._table_cache[tag]
        off, ln = self.tables[tag]
        data = self.data[off:off + ln]
        self._table_cache[tag] = data
        return data

    def _parse_cmap(self):
        cmap = self._table("cmap")
        nsub = struct.unpack(">H", cmap[2:4])[0]
        best = None
        for i in range(nsub):
            plat, enc, soff = struct.unpack(">HHI", cmap[4 + i * 8:12 + i * 8])
            fmt = struct.unpack(">H", cmap[soff:soff + 2])[0]
            if plat == 3 and enc in (1, 10):
                best = (fmt, soff)
                if enc == 10:
                    break
            elif plat == 0 and best is None:
                best = (fmt, soff)
        if best is None:
            raise ValueError("no usable cmap")
        fmt, off = best
        self.cmap_fmt = fmt
        if fmt == 4:
            seg_count = struct.unpack(">H", cmap[off + 6:off + 8])[0] // 2
            end_off = off + 14
            start_off = end_off + 2 * seg_count + 2
            delta_off = start_off + 2 * seg_count
            range_off = delta_off + 2 * seg_count
            self.cmap4 = (
                [struct.unpack(">H", cmap[end_off + 2 * i:end_off + 2 * i + 2])[0]
                 for i in range(seg_count)],
                [struct.unpack(">H", cmap[start_off + 2 * i:start_off + 2 * i + 2])[0]
                 for i in range(seg_count)],
                [struct.unpack(">h", cmap[delta_off + 2 * i:delta_off + 2 * i + 2])[0]
                 for i in range(seg_count)],
                [struct.unpack(">H", cmap[range_off + 2 * i:range_off + 2 * i + 2])[0]
                 for i in range(seg_count)],
                range_off,
            )
            self._cmap_data = cmap
        elif fmt == 12:
            ngroups = struct.unpack(">I", cmap[off + 12:off + 16])[0]
            groups = []
            for i in range(ngroups):
                s, e, g = struct.unpack(">III", cmap[off + 16 + i * 12:off + 28 + i * 12])
                groups.append((s, e, g))
            self.cmap12 = groups
        else:
            raise ValueError("unsupported cmap format %d" % fmt)

    def glyph_id(self, codepoint):
        if self.cmap_fmt == 4:
            ends, starts, deltas, ranges, range_off = self.cmap4
            for i in range(len(ends)):
                if starts[i] <= codepoint <= ends[i]:
                    if ranges[i] == 0:
                        return (codepoint + deltas[i]) % 65536
                    idx = range_off + 2 * i + ranges[i] + 2 * (codepoint - starts[i])
                    gid = struct.unpack(">H", self._cmap_data[idx:idx + 2])[0]
                    if gid:
                        return (gid + deltas[i]) % 65536
                    return 0
            return 0
        for s, e, g in self.cmap12:
            if s <= codepoint <= e:
                return g + (codepoint - s)
        return 0

    def _glyph_outline(self, gid):
        """Return list of contours; each contour is a list of
        (x, y, on_curve) points in font units."""
        if gid >= self.num_glyphs:
            return []
        head = self._table("head")
        index_to_loc = struct.unpack(">h", head[50:52])[0]
        loca = self._table("loca")
        glyf = self._table("glyf")
        if index_to_loc == 0:
            off0 = struct.unpack(">H", loca[2 * gid:2 * gid + 2])[0] * 2
            off1 = struct.unpack(">H", loca[2 * gid + 2:2 * gid + 4])[0] * 2
        else:
            off0 = struct.unpack(">I", loca[4 * gid:4 * gid + 4])[0]
            off1 = struct.unpack(">I", loca[4 * gid + 4:4 * gid + 8])[0]
        if off0 == off1:
            return []
        g = glyf[off0:off1]
        ncont = struct.unpack(">h", g[0:2])[0]
        if ncont < 0:
            return self._composite_outline(g)
        return self._simple_outline(g, ncont)

    def _simple_outline(self, g, ncont):
        end_pts = [struct.unpack(">H", g[10 + 2 * i:12 + 2 * i])[0]
                   for i in range(ncont)]
        npts = end_pts[-1] + 1 if end_pts else 0
        pos = 10 + 2 * ncont + 2  # skip instructions
        inst_len = struct.unpack(">H", g[pos - 2:pos])[0]
        pos += inst_len
        flags = []
        while len(flags) < npts:
            f = g[pos]; pos += 1
            flags.append(f)
            if f & 0x08:
                rep = g[pos]; pos += 1
                flags.extend([f] * rep)
        xs = []
        x = 0
        for f in flags:
            if f & 0x02:
                dx = g[pos]; pos += 1
                x += dx if (f & 0x10) else -dx
            elif not (f & 0x10):
                dx = struct.unpack(">h", g[pos:pos + 2])[0]; pos += 2
                x += dx
            xs.append(x)
        ys = []
        y = 0
        for f in flags:
            if f & 0x04:
                dy = g[pos]; pos += 1
                y += dy if (f & 0x20) else -dy
            elif not (f & 0x20):
                dy = struct.unpack(">h", g[pos:pos + 2])[0]; pos += 2
                y += dy
            ys.append(y)
        contours = []
        start = 0
        for end in end_pts:
            contour = [(xs[i], ys[i], bool(flags[i] & 0x01))
                       for i in range(start, end + 1)]
            contours.append(contour)
            start = end + 1
        return contours

    def _composite_outline(self, g):
        pos = 10
        contours = []
        while True:
            flags, comp_gid = struct.unpack(">HH", g[pos:pos + 4])
            pos += 4
            if flags & 0x0001:  # ARG_1_AND_2_ARE_WORDS
                dx, dy = struct.unpack(">hh", g[pos:pos + 4]); pos += 4
            else:
                dx = struct.unpack(">b", g[pos:pos + 1])[0]
                dy = struct.unpack(">b", g[pos + 1:pos + 2])[0]
                pos += 2
            sx = sy = 1.0
            if flags & 0x0008:  # WE_HAVE_A_SCALE
                s = struct.unpack(">h", g[pos:pos + 2])[0] / 16384.0
                sx = sy = s; pos += 2
            elif flags & 0x0080:  # WE_HAVE_AN_X_AND_Y_SCALE
                sx = struct.unpack(">h", g[pos:pos + 2])[0] / 16384.0
                sy = struct.unpack(">h", g[pos + 2:pos + 4])[0] / 16384.0
                pos += 4
            elif flags & 0x0040:  # WE_HAVE_A_TWO_BY_TWO
                sx = struct.unpack(">h", g[pos:pos + 2])[0] / 16384.0
                struct.unpack(">h", g[pos + 2:pos + 4])[0]
                struct.unpack(">h", g[pos + 4:pos + 6])[0]
                sy = struct.unpack(">h", g[pos + 6:pos + 8])[0] / 16384.0
                pos += 8
            sub = self._glyph_outline(comp_gid)
            for contour in sub:
                contours.append([(x * sx + dx, y * sy + dy, on)
                                 for (x, y, on) in contour])
            if not (flags & 0x0020):  # MORE_COMPONENTS
                break
        return contours

    def advance(self, gid):
        hmtx = self._table("hmtx")
        if gid < self.num_hmetrics:
            return struct.unpack(">H", hmtx[4 * gid:4 * gid + 2])[0]
        return struct.unpack(">H", hmtx[4 * (self.num_hmetrics - 1):
                                        4 * (self.num_hmetrics - 1) + 2])[0]

    # -- rasterisation -------------------------------------------------

    @staticmethod
    def _flatten(contours):
        """Quadratic outlines -> list of polygons (float coords)."""
        polys = []
        for contour in contours:
            if not contour:
                continue
            # Expand: insert an implied on-curve midpoint between any two
            # consecutive off-curve points (wrapping around the contour).
            pts = list(contour)
            n = len(pts)
            expanded = []
            for i in range(n):
                p = pts[i]
                q = pts[(i + 1) % n]
                expanded.append(p)
                if not p[2] and not q[2]:
                    expanded.append(((p[0] + q[0]) / 2.0,
                                     (p[1] + q[1]) / 2.0, True))
            pts = expanded
            n = len(pts)
            # Rotate so the contour starts on an on-curve point.
            start = 0
            for i in range(n):
                if pts[i][2]:
                    start = i
                    break
            else:
                continue  # all off-curve even after expansion: skip
            pts = pts[start:] + pts[:start]
            n = len(pts)
            poly = [(pts[0][0], pts[0][1])]
            cur = (pts[0][0], pts[0][1])
            i = 1
            while i < n:
                if pts[i][2]:
                    poly.append((pts[i][0], pts[i][1]))
                    cur = (pts[i][0], pts[i][1])
                    i += 1
                else:
                    ctrl = pts[i]
                    end = pts[(i + 1) % n]  # wraps to the on-curve start
                    steps = max(2, int(math.hypot(end[0] - cur[0],
                                                   end[1] - cur[1]) / 6.0) + 1)
                    for s in range(1, steps + 1):
                        t = s / steps
                        mt = 1 - t
                        x = mt * mt * cur[0] + 2 * mt * t * ctrl[0] + t * t * end[0]
                        y = mt * mt * cur[1] + 2 * mt * t * ctrl[1] + t * t * end[1]
                        poly.append((x, y))
                    cur = (end[0], end[1])
                    i += 2
            polys.append(poly)
        return polys

    def render_glyph(self, gid, size_px):
        """Return (bitmap bytes, width, height, xoff, yoff) at 2x supersample
        downsampled to 1x. Bitmap is grayscale alpha."""
        key = (gid, size_px)
        if key in self._glyph_cache:
            return self._glyph_cache[key]
        scale = size_px / self.upem
        ss = 2 if size_px >= 16 else 1  # supersample only large glyphs
        contours = self._glyph_outline(gid)
        result = (b"", 0, 0, 0, 0)
        if contours:
            polys = self._flatten(contours)
            allx = [p[0] for poly in polys for p in poly]
            ally = [p[1] for poly in polys for p in poly]
            if allx and ally:
                x0 = math.floor(min(allx) * scale * ss)
                x1 = math.ceil(max(allx) * scale * ss)
                y0 = math.floor(min(ally) * scale * ss)
                y1 = math.ceil(max(ally) * scale * ss)
                sw, sh = max(1, x1 - x0), max(1, y1 - y0)
                # transform: font y up -> image y down, supersampled
                tpolys = [[((x * scale * ss) - x0, (y1 - y * scale * ss))
                           for (x, y) in poly] for poly in polys]
                grid = bytearray(sw * sh)
                for y in range(sh):
                    yc = y + 0.5
                    xs = []
                    for poly in tpolys:
                        n = len(poly)
                        for i in range(n):
                            ax, ay = poly[i]
                            bx, by = poly[(i + 1) % n]
                            if (ay <= yc < by) or (by <= yc < ay):
                                t = (yc - ay) / (by - ay)
                                xs.append(ax + t * (bx - ax))
                    xs.sort()
                    base = y * sw
                    for k in range(0, len(xs) - 1, 2):
                        xa = max(0, int(math.ceil(xs[k])))
                        xb = min(sw - 1, int(math.floor(xs[k + 1])))
                        if xb >= xa:
                            grid[base + xa:base + xb + 1] = b"\xff" * (xb - xa + 1)
                if ss == 1:
                    bmp = bytes(grid)
                    w1, h1 = sw, sh
                else:
                    # downsample 2x2 -> 1x
                    w1 = (sw + 1) // 2
                    h1 = (sh + 1) // 2
                    bmp = bytearray(w1 * h1)
                    for yy in range(h1):
                        for xx in range(w1):
                            tot = 0
                            cnt = 0
                            for dy in (0, 1):
                                for dx in (0, 1):
                                    sx = xx * 2 + dx
                                    sy = yy * 2 + dy
                                    if sx < sw and sy < sh:
                                        tot += grid[sy * sw + sx]
                                        cnt += 1
                            bmp[yy * w1 + xx] = tot // max(1, cnt)
                    bmp = bytes(bmp)
                # yoff: top of bitmap in pixels above the baseline
                top = y1 / ss
                result = (bmp, w1, h1,
                          int(math.floor(x0 / ss)), int(math.floor(top)))
        self._glyph_cache[key] = result
        return result

    def text_width(self, text, size_px):
        scale = size_px / self.upem
        total = 0.0
        for ch in text:
            total += self.advance(self.glyph_id(ord(ch))) * scale
        return total

    def line_height(self, size_px):
        return (self.ascent - self.descent + self.line_gap) / self.upem * size_px


# ---------------------------------------------------------------- font set

def load_fonts(base_dir):
    here = os.path.dirname(os.path.abspath(__file__))
    cand_dirs = [os.path.join(here, "fonts"),
                 os.path.join(base_dir, "fonts"),
                 "/usr/share/fonts/truetype/liberation",
                 "/usr/share/fonts/truetype/dejavu"]
    names = {
        "sans": "LiberationSans-Regular.ttf",
        "sans_b": "LiberationSans-Bold.ttf",
        "serif": "LiberationSerif-Regular.ttf",
        "serif_b": "LiberationSerif-Bold.ttf",
    }
    alt = {
        "sans": "DejaVuSans.ttf",
        "sans_b": "DejaVuSans-Bold.ttf",
        "serif": "DejaVuSerif.ttf",
        "serif_b": "DejaVuSerif-Bold.ttf",
    }
    fonts = {}
    for key, fname in names.items():
        for d in cand_dirs:
            p = os.path.join(d, fname)
            if os.path.exists(p):
                fonts[key] = TTFont(p)
                break
        else:
            for d in cand_dirs:
                p = os.path.join(d, alt[key])
                if os.path.exists(p):
                    fonts[key] = TTFont(p)
                    break
    missing = [k for k in names if k not in fonts]
    if missing:
        raise RuntimeError("missing bundled fonts: %s" % ",".join(missing))
    return fonts


# ---------------------------------------------------------------- text drawing

def draw_text(canvas, fonts, font_key, size, x, y, text, color, align="left"):
    """Draw text with baseline at y. Returns width drawn."""
    font = fonts[font_key]
    w = font.text_width(text, size)
    if align == "center":
        x = x - w / 2.0
    elif align == "right":
        x = x - w
    cx = int(round(x))
    for ch in text:
        gid = font.glyph_id(ord(ch))
        bmp, bw, bh, xoff, yoff = font.render_glyph(gid, size)
        if bw and bh:
            canvas.blit_alpha(cx + xoff, int(round(y)) - yoff, bmp, bw, bh, color)
        cx += int(round(font.advance(gid) * size / font.upem))
    return w


def text_width(fonts, font_key, size, text):
    return fonts[font_key].text_width(text, size)


def wrap_text(fonts, font_key, size, text, max_w):
    """Greedy word wrap. Returns list of lines."""
    font = fonts[font_key]
    words = text.split()
    lines = []
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if font.text_width(trial, size) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_wrapped(canvas, fonts, font_key, size, x, y, text, color,
                 max_w, max_lines=None, pitch=None):
    """Draw wrapped text starting at baseline y for the first line.
    Enforces line pitch >= font height x 1.15. Returns (lines, end_y)."""
    font = fonts[font_key]
    natural = font.line_height(size)
    if pitch is None:
        pitch = int(math.ceil(natural * 1.30))
    assert pitch >= natural * 1.15, "line pitch below 1.15x font height"
    lines = wrap_text(fonts, font_key, size, text, max_w)
    if max_lines is not None:
        lines = lines[:max_lines]
    cy = y
    for ln in lines:
        draw_text(canvas, fonts, font_key, size, x, cy, ln, color)
        cy += pitch
    return lines, cy

# ---------------------------------------------------------------- the day's news
# Every story below was first reported on Thursday 3 December 2026
# (00:00-23:59 UTC), verified against BBC, Reuters, AP, Al Jazeera,
# SCMP, KCNA, AFP, CNBC and Business Standard reporting of that day.
# "tag" marks contested or unverified claims. "icon" selects a vector
# scene drawn in code. "mark" gives map coordinates (lat, lon).

HEROES = [
    {
        "kicker": "IRAN WAR · STRAIT OF HORMUZ",
        "head": "Tanker hits mine in Strait of Hormuz and catches fire",
        "deck": "Iran's Guard navy says the tanker hit a mine while leaving "
                "by an unauthorised southern route.",
        "src": "Reuters", "icon": "ship", "accent": RED,
    },
    {
        "kicker": "MARKETS · CRYPTO",
        "head": "Bitcoin plunges 14% in a day, below $55,000",
        "deck": "The sell-off drags crypto below $2 trillion after Big Tech's "
                "AI encryption warning.",
        "src": "Reuters", "icon": "chart", "accent": BLUE,
    },
    {
        "kicker": "UKRAINE WAR · KYIV",
        "head": "Russian strike hits Kyiv shopping centre, killing four",
        "deck": "A mall roof in Obolon is hit on a third straight day of "
                "deadly attacks on the capital.",
        "src": "Reuters / AP", "icon": "building", "accent": TEAL,
    },
]

# region -> (title, accent, stories)
# story: dict(head, src, icon=None, tag=None, mark=(lat, lon) or None)
SECTIONS = [
    ("NORTH AMERICA", RED, [
        {"head": "Nvidia chief Huang grilled in Senate over China ties",
         "src": "Reuters", "icon": "capitol",
         "deck": "Senators press the CEO on an alleged Chinese spy and chip smuggling.",
         "mark": (38.9, -77.0)},
        {"head": "Senate unanimously passes Epstein files bill",
         "src": "Reuters"},
        {"head": "Supreme Court sceptical of assault-weapons bans",
         "src": "Reuters"},
        {"head": "Senators see path to deal to avert shutdown",
         "src": "Reuters"},
    ]),
    ("LATIN AMERICA", (176, 84, 18), [
        {"head": "Paraguay ex-first lady charged over bank collapse",
         "src": "AP", "icon": "scales",
         "deck": "Leticia Ocampos faces money-laundering charges in the Ueno scandal.",
         "mark": (-25.3, -57.6)},
        {"head": "Bolivia ex-army chief guilty of 2024 uprising",
         "src": "BBC"},
        {"head": "Haiti reopens main hospital after gang violence",
         "src": "Reuters"},
    ]),
    ("EUROPE WEST", BLUE, [
        {"head": "Norway ousts Nobel Peace Prize chair",
         "src": "NRK / BBC", "icon": "medal",
         "deck": "Jorgen Watne Frydnes is removed in a rare move by the Labour party.",
         "mark": (59.9, 10.7)},
        {"head": "Denmark and France sign nuclear deterrence pact",
         "src": "Just Security"},
        {"head": "Germany summons Russian envoy over Kyiv embassy",
         "src": "Reuters"},
        {"head": "UK sanctions Russia's Rassvet satellite network",
         "src": "Reuters"},
    ]),
    ("EUROPE EAST & UKRAINE", (128, 52, 110), [
        {"head": "Ukraine hits Taneco refinery deep inside Russia",
         "src": "Reuters", "icon": "flame",
         "deck": "Kyiv says it struck the Tatarstan plant, 1,000 km from the front.",
         "mark": (55.4, 51.8)},
        {"head": "Russia says it hit two arms cargo ships in Black Sea",
         "src": "Reuters"},
        {"head": "Zelenskyy appeals for more air defences",
         "src": "Reuters"},
    ]),
    ("MIDDLE EAST", TEAL, [
        {"head": "Houthi missile debris hits Riyadh office tower",
         "src": "Al Jazeera", "icon": "rocket",
         "deck": "Four people are hurt as debris from an intercepted missile falls.",
         "mark": (24.7, 46.7)},
        {"head": "Syrian navy chief killed in Saudi Arabia",
         "src": "AP", "tag": "CLAIMED",
         "deck": "Damascus blames a Houthi strike; Riyadh calls it a training error."},
        {"head": "Eisenkot back on track in bid to oust Netanyahu",
         "src": "Reuters"},
        {"head": "Up to 500 Gaza stabilisation troops in 60 days",
         "src": "Reuters"},
        {"head": "Trump: Syria eligible for US aid and defence help",
         "src": "Reuters"},
    ]),
    ("AFRICA", GREEN, [
        {"head": "Senegal mourns 100+ dead in migrant boat tragedy",
         "src": "BBC", "icon": "boat",
         "deck": "Families grieve as a record month of crossings ends in loss.",
         "mark": (14.7, -17.4)},
        {"head": "Ethiopia backs plan for Abiy to become president",
         "src": "BBC"},
        {"head": "Botswana probes deaths of 40+ elephants",
         "src": "BBC"},
    ]),
    ("SOUTH ASIA", GOLD, [
        {"head": "Nepal declares 3,915 flood missing legally dead",
         "src": "AP", "icon": "mountain",
         "deck": "The August floods' missing are confirmed dead so families can claim.",
         "mark": (27.7, 85.3)},
        {"head": "India passes bills to expand parliament",
         "src": "BBC"},
    ]),
    ("EAST ASIA & PACIFIC", (24, 90, 110), [
        {"head": "China unveils light single-engine stealth fighter",
         "src": "SCMP", "icon": "jet",
         "deck": "State maker AVIC shows crewed and uncrewed versions of the jet.",
         "mark": (39.9, 116.4)},
        {"head": "Kim Jong Un meets Xi in Tianjin",
         "src": "KCNA"},
        {"head": "China moves to regulate human-robot relations",
         "src": "BBC"},
        {"head": "Papua unrest kills at least 38 in Indonesia",
         "src": "BBC"},
    ]),
    ("MARKETS & BUSINESS", (140, 40, 60), [
        {"head": "Warren Buffett dies at 96",
         "src": "Berkshire Hathaway", "icon": "dollar",
         "deck": "Berkshire Hathaway announces the death of its investing titan.",
         "mark": (41.3, -96.0)},
        {"head": "Asian shares rise as Kospi jumps 3.1%",
         "src": "Business Standard"},
    ]),
    ("TECH & SCIENCE & SPORT", (60, 96, 44), [
        {"head": "Doncic posts first 45-point triple-double in NBA",
         "src": "AP", "icon": "basketball",
         "deck": "Luka Doncic makes history as the Lakers beat the Pelicans 129-123.",
         "mark": (34.0, -118.2)},
        {"head": "Big Tech warns world to upgrade encryption over AI",
         "src": "Reuters"},
        {"head": "Marchand sets second world record in Beijing",
         "src": "AFP"},
        {"head": "Newcastle beat Man Utd 2-1 as Barnes scores twice",
         "src": "Reuters"},
        {"head": "Abhishek's 140 powers record T20 aggregate of 582",
         "src": "AP"},
    ]),
]

TIMELINE = [
    ("04:00", "Houthi debris hits Riyadh"),
    ("07:30", "Kyiv mall strike"),
    ("10:00", "Denmark-France pact"),
    ("16:00", "Epstein bill passes"),
    ("19:30", "Bitcoin below $55,000"),
    ("21:00", "Buffett dies at 96"),
]

# Numbered map markers: (label, lat, lon, dcol, drow) — dcol/drow nudge the
# drawn dot a few bitmap cells so the Europe cluster does not collide.
MAP_MARKERS = [
    ("Washington", 38.9, -77.0, 0, 0),
    ("London", 51.5, -0.1, -2, -1),
    ("Paris", 48.9, 2.4, -1, 2),
    ("Berlin", 52.5, 13.4, 2, -1),
    ("Oslo", 59.9, 10.7, 1, -2),
    ("Geneva", 46.2, 6.1, 0, 3),
    ("Kyiv", 50.5, 30.5, 2, 1),
    ("Riyadh", 24.7, 46.7, -2, 0),
    ("Hormuz", 26.5, 56.2, 2, 0),
    ("Kathmandu", 27.7, 85.3, 0, 0),
    ("Beijing", 39.9, 116.4, 0, 0),
    ("Dakar", 14.7, -17.4, 0, 0),
]

SOURCES = ["Reuters", "AP", "BBC", "Al Jazeera", "SCMP", "KCNA",
           "AFP", "CNBC", "NRK", "Just Security", "Business Standard",
           "Berkshire Hathaway"]


def story_count():
    total = len(HEROES)
    for _title, _accent, stories in SECTIONS:
        total += len(stories)
    return total

# ---------------------------------------------------------------- vector scenes

def _star(cx, cy, r, color, canvas):
    pts = []
    for i in range(10):
        ang = math.pi * i / 5.0 - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    canvas.poly(pts, color)


def draw_icon(canvas, name, x, y, w, h, fg, bg):
    """Draw a small vector scene for a story inside box (x, y, w, h)."""
    canvas.rounded_rect(x, y, w, h, 4, bg)
    cx, cy = x + w / 2.0, y + h / 2.0
    u = min(w, h) / 40.0  # unit
    if name == "ship":
        canvas.poly([(x + 6 * u, cy + 8 * u), (x + 34 * u, cy + 8 * u),
                     (x + 30 * u, cy + 14 * u), (x + 10 * u, cy + 14 * u)], fg)
        canvas.rect(x + 10 * u, cy - 2 * u, 6 * u, 10 * u, (176, 84, 18))
        canvas.rect(x + 18 * u, cy - 2 * u, 6 * u, 10 * u, TEAL)
        canvas.rect(x + 26 * u, cy - 2 * u, 5 * u, 10 * u, (128, 52, 110))
        _star(x + 30 * u, cy - 8 * u, 6 * u, GOLD, canvas)
        canvas.line(x + 6 * u, cy + 16 * u, x + 34 * u, cy + 16 * u, MIDGREY)
    elif name == "chart":
        canvas.line(x + 6 * u, cy + 12 * u, x + 34 * u, cy + 12 * u, GREY)
        canvas.line(x + 6 * u, cy - 14 * u, x + 6 * u, cy + 12 * u, GREY)
        canvas.line(x + 8 * u, cy - 10 * u, x + 16 * u, cy - 4 * u, fg, 2)
        canvas.line(x + 16 * u, cy - 4 * u, x + 24 * u, cy + 2 * u, fg, 2)
        canvas.line(x + 24 * u, cy + 2 * u, x + 33 * u, cy + 10 * u, fg, 2)
        canvas.poly([(x + 33 * u, cy + 10 * u), (x + 27 * u, cy + 8 * u),
                     (x + 31 * u, cy + 14 * u)], fg)
    elif name == "building":
        canvas.rect(x + 8 * u, cy - 6 * u, 10 * u, 20 * u, fg)
        canvas.rect(x + 22 * u, cy - 12 * u, 10 * u, 26 * u, fg)
        for wy in (cy - 2 * u, cy + 4 * u, cy + 10 * u):
            canvas.rect(x + 11 * u, wy, 4 * u, 3 * u, PAPER)
            canvas.rect(x + 25 * u, wy, 4 * u, 3 * u, PAPER)
        _star(x + 27 * u, cy - 14 * u, 6 * u, GOLD, canvas)
        canvas.line(x + 20 * u, cy - 14 * u, x + 34 * u, cy - 14 * u, GOLD, 1)
    elif name == "capitol":
        canvas.circle(cx, cy - 4 * u, 9 * u, fg)
        canvas.rect(cx - 9 * u, cy - 4 * u, 18 * u, 4 * u, fg)
        for i in range(4):
            canvas.rect(x + (9 + i * 6) * u, cy + 2 * u, 2.5 * u, 10 * u, fg)
        canvas.rect(x + 7 * u, cy + 12 * u, 26 * u, 3 * u, fg)
    elif name == "scales":
        canvas.vline(int(cx), int(cy - 12 * u), int(24 * u), fg, 2)
        canvas.hline(int(cx - 11 * u), int(cy - 12 * u), int(22 * u), fg, 2)
        for sx in (cx - 11 * u, cx + 11 * u):
            canvas.line(int(sx), int(cy - 12 * u), int(sx - 5 * u), int(cy - 2 * u), fg)
            canvas.line(int(sx), int(cy - 12 * u), int(sx + 5 * u), int(cy - 2 * u), fg)
            canvas.poly([(sx - 5 * u, cy - 2 * u), (sx + 5 * u, cy - 2 * u),
                         (sx, cy + 4 * u)], fg)
        canvas.rect(cx - 6 * u, cy + 12 * u, 12 * u, 3 * u, fg)
    elif name == "medal":
        canvas.circle(cx, cy + 3 * u, 9 * u, GOLD)
        canvas.circle(cx, cy + 3 * u, 5.5 * u, PAPER)
        canvas.circle(cx, cy + 3 * u, 3 * u, GOLD)
        canvas.poly([(cx - 6 * u, cy - 5 * u), (cx - 1 * u, cy - 5 * u),
                     (cx - 4 * u, cy - 13 * u)], RED)
        canvas.poly([(cx + 1 * u, cy - 5 * u), (cx + 6 * u, cy - 5 * u),
                     (cx + 4 * u, cy - 13 * u)], BLUE)
    elif name == "flame":
        canvas.poly([(cx, cy - 14 * u), (cx + 7 * u, cy - 2 * u),
                     (cx + 4 * u, cy + 8 * u), (cx - 4 * u, cy + 8 * u),
                     (cx - 7 * u, cy - 2 * u)], (222, 110, 20))
        canvas.poly([(cx, cy - 6 * u), (cx + 3.5 * u, cy + 2 * u),
                     (cx, cy + 7 * u), (cx - 3.5 * u, cy + 2 * u)], GOLD)
        canvas.rect(x + 6 * u, cy + 11 * u, 28 * u, 3 * u, fg)
    elif name == "rocket":
        canvas.poly([(cx, cy - 15 * u), (cx + 5 * u, cy - 4 * u),
                     (cx + 5 * u, cy + 6 * u), (cx - 5 * u, cy + 6 * u),
                     (cx - 5 * u, cy - 4 * u)], fg)
        canvas.circle(cx, cy - 8 * u, 2.5 * u, PAPER)
        canvas.poly([(cx - 5 * u, cy + 2 * u), (cx - 9 * u, cy + 10 * u),
                     (cx - 5 * u, cy + 8 * u)], RED)
        canvas.poly([(cx + 5 * u, cy + 2 * u), (cx + 9 * u, cy + 10 * u),
                     (cx + 5 * u, cy + 8 * u)], RED)
        canvas.poly([(cx - 3 * u, cy + 6 * u), (cx + 3 * u, cy + 6 * u),
                     (cx, cy + 14 * u)], GOLD)
    elif name == "boat":
        canvas.poly([(x + 8 * u, cy + 4 * u), (x + 32 * u, cy + 4 * u),
                     (x + 28 * u, cy + 11 * u), (x + 12 * u, cy + 11 * u)], fg)
        canvas.vline(int(cx), int(cy - 12 * u), int(16 * u), fg, 2)
        canvas.poly([(cx, cy - 12 * u), (cx, cy - 2 * u), (cx + 9 * u, cy - 2 * u)], RED)
        canvas.line(x + 6 * u, cy + 14 * u, x + 34 * u, cy + 14 * u, BLUE)
        canvas.line(x + 10 * u, cy + 16 * u, x + 30 * u, cy + 16 * u, BLUE)
    elif name == "mountain":
        canvas.poly([(x + 4 * u, cy + 12 * u), (x + 16 * u, cy - 12 * u),
                     (x + 26 * u, cy + 12 * u)], fg)
        canvas.poly([(x + 16 * u, cy - 12 * u), (x + 20 * u, cy - 4 * u),
                     (x + 12 * u, cy - 4 * u)], PAPER)
        canvas.poly([(x + 20 * u, cy + 12 * u), (x + 28 * u, cy - 2 * u),
                     (x + 36 * u, cy + 12 * u)], TEAL)
    elif name == "jet":
        canvas.poly([(x + 6 * u, cy + 1 * u), (x + 34 * u, cy - 2 * u),
                     (x + 36 * u, cy + 1 * u), (x + 34 * u, cy + 4 * u),
                     (x + 6 * u, cy + 3 * u)], fg)
        canvas.poly([(x + 16 * u, cy + 1 * u), (x + 22 * u, cy - 9 * u),
                     (x + 25 * u, cy + 1 * u)], fg)
        canvas.poly([(x + 16 * u, cy + 3 * u), (x + 22 * u, cy + 11 * u),
                     (x + 25 * u, cy + 3 * u)], fg)
        canvas.poly([(x + 6 * u, cy + 1 * u), (x + 4 * u, cy - 5 * u),
                     (x + 8 * u, cy + 1 * u)], RED)
    elif name == "dollar":
        canvas.circle(cx, cy, 12 * u, fg)
        canvas.circle(cx, cy, 12 * u, fg)
        canvas.circle(cx, cy, 9.5 * u, PAPER)
        canvas.circle(cx, cy, 9.5 * u, PAPER)
        # draw "$" with strokes
        canvas.vline(int(cx), int(cy - 8 * u), int(16 * u), fg, 2)
        canvas.rect(cx - 4 * u, cy - 6 * u, 8 * u, 2.5 * u, fg)
        canvas.rect(cx - 4 * u, cy - 1 * u, 8 * u, 2.5 * u, fg)
        canvas.rect(cx - 4 * u, cy + 4 * u, 8 * u, 2.5 * u, fg)
        canvas.rect(cx - 4 * u, cy - 6 * u, 2.5 * u, 6 * u, fg)
        canvas.rect(cx + 1.5 * u, cy - 1 * u, 2.5 * u, 6.5 * u, fg)
    elif name == "basketball":
        canvas.circle(cx, cy, 12 * u, (222, 110, 20))
        canvas.circle(cx, cy, 12 * u, (222, 110, 20))
        canvas.vline(int(cx), int(cy - 12 * u), int(24 * u), (120, 50, 10), 2)
        canvas.hline(int(cx - 12 * u), int(cy), int(24 * u), (120, 50, 10), 2)
        canvas.line(int(cx - 10 * u), int(cy - 7 * u), int(cx + 10 * u), int(cy + 7 * u),
                    (120, 50, 10), 2)
    else:
        canvas.circle(cx, cy, 8 * u, fg)


# ---------------------------------------------------------------- layout

M = 28
CW = W - 2 * M  # 968


def draw_masthead(c, fonts):
    c.hline(M, 12, CW, NAVY, 3)
    draw_text(c, fonts, "serif_b", 46, M, 62, "THE WORLD TODAY", NAVY)
    draw_text(c, fonts, "sans_b", 15, W - M, 40, "THURSDAY 3 DECEMBER 2026",
              NAVY, align="right")
    draw_text(c, fonts, "sans", 11.5, W - M, 62,
              "%d SOURCED STORIES  ·  10 REGIONS  ·  UTC DAY" % story_count(),
              GREY, align="right")
    c.hline(M, 72, CW, NAVY, 2)
    c.hline(M, 76, CW, RED, 1)
    draw_text(c, fonts, "sans", 11.5, M, 92,
              "The complete day in one picture — every story checked against "
              "its publication time, 00:00–23:59 UTC.",
              (74, 74, 70))


def draw_hero(c, fonts, y, h):
    n = len(HEROES)
    if n == 0:
        c.rounded_rect(M, y, CW, h, 3, LIGHT)
        draw_text(c, fonts, "sans", 13, M + CW // 2, y + h // 2 + 5,
                  "No headline stories recorded for this day.",
                  GREY, align="center")
        return
    gap = 16
    cw = (CW - gap * (n - 1)) // n
    for i, hero in enumerate(HEROES):
        x = M + i * (cw + gap)
        accent = hero["accent"]
        tint = CARD_TINTS[i % len(CARD_TINTS)]
        c.rounded_rect(x, y, cw, h, 3, tint)
        c.rect(x, y, cw, 5, accent)
        c.rect(x, y + 5, cw, 1, PAPER)
        draw_text(c, fonts, "sans_b", 10.5, x + 10, y + 22,
                  hero["kicker"], accent)
        draw_text(c, fonts, "sans_b", 10, x + cw - 10, y + 22,
                  hero["src"], GREY, align="right")
        _lines, end_y = draw_wrapped(
            c, fonts, "serif_b", 19, x + 10, y + 44, hero["head"], INK,
            cw - 20, max_lines=2, pitch=26)
        draw_wrapped(c, fonts, "sans", 11.5, x + 10, end_y + 13,
                     hero["deck"], (52, 52, 50), cw - 20, max_lines=2,
                     pitch=16)
        # scene band along the bottom of the card: a wide mini-scene
        band_y = y + h - 42
        bx, bw = x + 10, cw - 20
        c.rounded_rect(bx, band_y, bw, 34, 3, (255, 255, 255))
        c.rect(bx, band_y, bw, 1, MIDGREY)
        # faint skyline / wave silhouette across the band
        seed = sum(ord(ch) for ch in hero["icon"])
        for k in range(14):
            bh = 4 + ((seed + k * 7) % 11)
            shade = (228, 232, 238) if k % 2 else (234, 236, 240)
            c.rect(bx + 6 + k * ((bw - 12) // 14), band_y + 34 - bh,
                   (bw - 12) // 14 - 2, bh, shade)
        draw_icon(c, hero["icon"], bx + bw // 2 - 28, band_y + 1, 56, 32,
                  accent, (255, 255, 255))


def load_worldmap(path):
    rows = []
    with open(path, "r") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if line:
                rows.append(line)
    return rows


def draw_map(c, fonts, x, y, rows):
    pitch = 3
    for r, line in enumerate(rows):
        for col, ch in enumerate(line):
            px, py = x + col * pitch, y + r * pitch
            if ch == "#":
                c.rect(px, py, 2, 2, NAVY)
            else:
                c.set(px, py, (196, 205, 214))
    # numbered markers
    for i, (label, lat, lon, dcol, drow) in enumerate(MAP_MARKERS):
        col = int((lon + 180) * 0.3) + dcol
        row = int((90 - lat) * 0.3) + drow
        mx, my = x + col * pitch + 1, y + row * pitch + 1
        c.circle(mx, my, 5, (255, 255, 255))
        c.circle(mx, my, 4, RED)
        draw_text(c, fonts, "sans_b", 8, mx, my + 3, str(i + 1),
                  (255, 255, 255), align="center")


def draw_map_timeline(c, fonts, y, h, rows):
    map_w = 108 * 3
    draw_text(c, fonts, "sans_b", 11, M, y + 12, "WORLD MAP — WHERE IT HAPPENED",
              NAVY)
    draw_map(c, fonts, M, y + 18, rows)
    tx = M + map_w + 20
    tw = W - M - tx
    draw_text(c, fonts, "sans_b", 11, tx, y + 12,
              "UTC TIMELINE — THURSDAY 3 DECEMBER 2026", NAVY)
    axis_y = y + 62
    c.hline(tx, axis_y, tw, NAVY, 2)
    n = len(TIMELINE)
    for i, (t, label) in enumerate(TIMELINE):
        ex = tx + int((i + 0.5) * tw / n)
        c.circle(ex, axis_y, 4, RED)
        c.circle(ex, axis_y, 2, (255, 255, 255))
        draw_text(c, fonts, "sans_b", 11, ex, axis_y - 10, t, RED,
                  align="center")
        draw_wrapped(c, fonts, "sans", 10, ex - 48, axis_y + 28, label,
                     INK, 96, max_lines=2, pitch=14)
    # map legend in two short lines at the bottom of the timeline panel
    half = (len(MAP_MARKERS) + 1) // 2
    leg1 = "MAP: " + "  ·  ".join("%d %s" % (i + 1, lab)
                                  for i, (lab, _la, _lo, _dc, _dr)
                                  in enumerate(MAP_MARKERS[:half]))
    leg2 = "        " + "  ·  ".join("%d %s" % (i + 1, lab)
                                     for i, (lab, _la, _lo, _dc, _dr)
                                     in enumerate(MAP_MARKERS[half:], half))
    draw_text(c, fonts, "sans", 9, tx, y + h - 16, leg1, GREY)
    draw_text(c, fonts, "sans", 9, tx, y + h - 4, leg2, GREY)


def section_height(stories):
    """Header 18 + illustrated card 36 + list lines at pitch 14 + gaps."""
    h = 18 + 2
    for s in stories:
        if s.get("icon"):
            h += 36 + 4
        else:
            h += 14
    return h + 2


def draw_section(c, fonts, x, y, w, title, accent, stories):
    c.rect(x, y, w, 18, accent)
    draw_text(c, fonts, "sans_b", 12, x + 8, y + 14, title,
              (255, 255, 255))
    draw_text(c, fonts, "sans_b", 10, x + w - 8, y + 14,
              "%d STORIES" % len(stories), (255, 255, 255), align="right")
    cy = y + 22
    tint = CARD_TINTS[sum(ord(ch) for ch in title) % len(CARD_TINTS)]
    row = 0
    for s in stories:
        if s.get("icon"):
            draw_icon(c, s["icon"], x, cy, 36, 36, accent, tint)
            tx = x + 44
            tw = w - 52
            lines, _ey = draw_wrapped(
                c, fonts, "sans_b", 11.5, tx, cy + 14, s["head"], INK,
                tw, max_lines=2, pitch=16)
            tag = s["src"]
            if s.get("tag"):
                tag += "  ·  " + s["tag"]
            draw_text(c, fonts, "sans", 9.5, tx, cy + 33, tag, GREY)
            cy += 40
        else:
            if row % 2 == 0:
                c.rect(x, cy, w, 14, (246, 243, 234))
            head = s["head"]
            if s.get("tag"):
                head += "  [" + s["tag"] + "]"
            src_w = text_width(fonts, "sans_b", 10, s["src"]) + 8
            max_w = w - 8 - src_w
            while (text_width(fonts, "sans", 10.5, head) > max_w
                   and len(head) > 4):
                head = head[:-2] + "…"
            draw_text(c, fonts, "sans", 10.5, x + 2, cy + 11, head, INK)
            draw_text(c, fonts, "sans_b", 10, x + w - 2, cy + 11, s["src"],
                      GREY, align="right")
            cy += 14
        row += 1
    return cy


def draw_sections(c, fonts, y, bottom):
    # split sections into two balanced columns
    left = SECTIONS[0::2]
    right = SECTIONS[1::2]
    col_w = (CW - 16) // 2
    for col_x, col_secs in ((M, left), (M + col_w + 16, right)):
        cy = y
        total = sum(section_height(s) for _t, _a, s in col_secs)
        gaps = (len(col_secs) - 1) * 5
        extra = max(0, bottom - y - total - gaps)
        per_gap = extra // max(1, len(col_secs) - 1) if len(col_secs) > 1 else 0
        for title, accent, stories in col_secs:
            h = section_height(stories)
            draw_section(c, fonts, col_x, cy, col_w, title, accent, stories)
            cy += h + 5 + per_gap


def draw_footer(c, fonts, y):
    c.hline(M, y, CW, NAVY, 2)
    n = story_count()
    draw_text(c, fonts, "sans_b", 11, M, y + 16,
              "%d stories — every one sourced and dated 3 December 2026 (UTC)"
              % n, NAVY)
    draw_text(c, fonts, "sans", 10.5, M, y + 32,
              "SOURCES: " + " · ".join(SOURCES), GREY)
    draw_text(c, fonts, "sans", 10.5, M, y + 46,
              "DATE CHECK: each story's publication time verified within "
              "Thursday 3 December 2026, 00:00–23:59 UTC. Times shown are UTC.",
              GREY)
    draw_text(c, fonts, "sans_b", 10.5, W - M, y + 16,
              "make.fun · news-image-20261203", RED, align="right")


def render(stories_override=None):
    global SECTIONS, HEROES
    if stories_override is not None:
        HEROES = stories_override.get("heroes", [])
        SECTIONS = stories_override.get("sections", [])
    here = os.path.dirname(os.path.abspath(__file__))
    fonts = load_fonts(here)
    rows = load_worldmap(os.path.join(here, "worldmap.txt"))
    c = Canvas(W, H, PAPER)
    # subtle deterministic paper grain (newsprint texture, two tones).
    # SplitMix-style hash so the grain is non-periodic (periodic speckle
    # compresses to almost nothing and would be pointless).
    mask64 = (1 << 64) - 1
    for yy in range(H):
        for xx in range(W):
            h = (xx * 0x9E3779B97F4A7C15 + yy * 0xBF58476D1CE4E5B9) & mask64
            h ^= h >> 29
            h = (h * 0xBF58476D1CE4E5B9) & mask64
            h ^= h >> 32
            v = h & 0xFFFF
            if v < 8000:
                c.set(xx, yy, (240, 237, 228))
            elif v < 16000:
                c.set(xx, yy, (246, 243, 235))
    draw_masthead(c, fonts)
    hero_y, hero_h = 100, 170
    draw_hero(c, fonts, hero_y, hero_h)
    draw_map_timeline(c, fonts, 276, 156, rows)
    draw_sections(c, fonts, 440, 966)
    draw_footer(c, fonts, 972)
    return c


def main():
    override = None
    env_path = os.environ.get("MAKEFUN_STORIES_JSON")
    if env_path:
        with open(env_path, "r") as fh:
            override = json.load(fh)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, "entry.png")
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        out_dir = os.path.join(here, "output")
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, "entry.png")
    canvas = render(override)
    write_png(out_path, W, H, bytes(canvas.px))
    print("wrote %s (%d stories)" % (out_path, story_count()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
