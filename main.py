"""Render The World Today from the embedded edition and illustrations."""

from math import ceil, isqrt
from pathlib import Path
import struct
import sys
import zlib


SIZE = 1024
LIMIT = 1_048_576
DATE = "6 DEC 2026"
PAPER = 0xF6F1E7
INK = 0x1A1A1A
BODY = 0x333333
NAVY = 0x14213D
RED = 0xA0221D
RULE = 0xC9BFAE
WHITE = 0xFFFFFF
TAGS = {"SOLID": 0x23632A, "CLAIM": 0x805000, "EARLY": 0x15529A}

# Seven rows per glyph, with the high bit at the left of each row.
FONT = {
    "A": (14,17,17,31,17,17,17), "B": (30,17,17,30,17,17,30),
    "C": (14,17,16,16,16,17,14), "D": (30,17,17,17,17,17,30),
    "E": (31,16,16,30,16,16,31), "F": (31,16,16,30,16,16,16),
    "G": (14,17,16,23,17,17,14), "H": (17,17,17,31,17,17,17),
    "I": (14,4,4,4,4,4,14), "J": (7,2,2,2,18,18,12),
    "K": (17,18,20,24,20,18,17), "L": (16,16,16,16,16,16,31),
    "M": (17,27,21,17,17,17,17), "N": (17,25,21,19,17,17,17),
    "O": (14,17,17,17,17,17,14), "P": (30,17,17,30,16,16,16),
    "Q": (14,17,17,17,21,18,13), "R": (30,17,17,30,20,18,17),
    "S": (14,17,16,14,1,17,14), "T": (31,4,4,4,4,4,4),
    "U": (17,17,17,17,17,17,14), "V": (17,17,17,17,17,10,4),
    "W": (17,17,17,17,21,27,17), "X": (17,17,10,4,10,17,17),
    "Y": (17,17,10,4,4,4,4), "Z": (31,1,2,4,8,16,31),
    "0": (14,17,19,21,25,17,14), "1": (4,12,4,4,4,4,31),
    "2": (14,17,1,2,4,8,31), "3": (30,1,1,14,1,1,30),
    "4": (2,6,10,18,31,2,2), "5": (31,16,16,30,1,1,30),
    "6": (14,16,16,30,17,17,14), "7": (31,1,2,4,8,8,8),
    "8": (14,17,17,14,17,17,14), "9": (14,17,17,15,1,1,14),
    " ": (0,0,0,0,0,0,0), ".": (0,0,0,0,0,12,12),
    ",": (0,0,0,0,0,12,8), "'": (12,12,8,0,0,0,0),
    "-": (0,0,0,31,0,0,0), ":": (0,12,12,0,12,12,0),
    "/": (1,1,2,4,8,16,16), "|": (4,4,4,4,4,4,4),
    "!": (4,4,4,4,4,0,4), "?": (14,17,1,2,4,0,4),
    "(": (2,4,8,8,8,4,2), ")": (8,4,2,2,2,4,8),
    "&": (12,18,20,8,21,18,13), "%": (25,26,2,4,8,11,19),
    "+": (0,4,4,31,4,4,0),
}

STORIES = (
    ("ASIA", ("MILITANTS KILL 8 AT", "PAKISTAN'S REKO DIQ MINE"),
     ("3 FOREIGNERS", "DEAD. DOZENS", "HELD HOSTAGE"), "BBC", "SOLID"),
    ("MID EAST", ("IRAN SAYS 5 TANKERS WERE", "HIT IN STRAIT OF HORMUZ"),
     ("IRGC: SHIPS", "DEFIED ITS", "ROUTE RULES"), "DW", "CLAIM"),
    ("AFRICA", ("BARROW LEADS EARLY COUNT", "IN GAMBIA'S MARBLE VOTE"),
     ("VOTE: 5 DEC", "HE SEEKS A", "THIRD TERM"), "DW", "EARLY"),
    ("USA", ("SCHUMER WON'T SEEK", "RE-ELECTION IN 2028"),
     ("SURVIVED BID", "TO OUST HIM", "AS LEADER"), "BBC", "SOLID"),
)


class Canvas:
    """A clipped view of the shared RGB pixel buffer."""

    def __init__(self, pixels, x=0, y=0, w=SIZE, h=SIZE):
        self.pixels = pixels
        self.x, self.y, self.w, self.h = x, y, w, h

    def panel(self, x, y, w, h):
        assert 0 <= x < x + w <= self.w and 0 <= y < y + h <= self.h
        return Canvas(self.pixels, self.x + x, self.y + y, w, h)

    def rect(self, x, y, w, h, color):
        left, right = max(0, x), min(self.w, x + w)
        if left >= right:
            return
        row = color.to_bytes(3, "big") * (right - left)
        for yy in range(max(0, y), min(self.h, y + h)):
            start = ((self.y + yy) * SIZE + self.x + left) * 3
            self.pixels[start:start + len(row)] = row

    def fill(self, color):
        self.rect(0, 0, self.w, self.h, color)

    def border(self, color):
        self.rect(0, 0, self.w, 1, color)
        self.rect(0, self.h - 1, self.w, 1, color)
        self.rect(0, 0, 1, self.h, color)
        self.rect(self.w - 1, 0, 1, self.h, color)

    def circle(self, x, y, radius, color):
        for dy in range(-radius, radius):
            extent = isqrt(4 * radius ** 2 - (2 * dy + 1) ** 2)
            half = (extent + 1) // 2
            self.rect(x - half, y + dy, 2 * half, 1, color)

    def poly(self, color, *points):
        edges = list(zip(points, points[1:] + points[:1]))
        for yy in range(max(0, min(y for x, y in points)),
                        min(self.h, max(y for x, y in points))):
            scan = yy + 0.5
            crossings = sorted(
                x0 + (scan - y0) * (x1 - x0) / (y1 - y0)
                for (x0, y0), (x1, y1) in edges if min(y0, y1) <= scan < max(y0, y1)
            )
            for left, right in zip(crossings[::2], crossings[1::2]):
                start = ceil(left - 0.5)
                self.rect(start, yy, ceil(right - 0.5) - start, 1, color)

    def line(self, x0, y0, x1, y1, thickness, color):
        dx, dy = x1 - x0, y1 - y0
        steps = max(abs(dx), abs(dy), 1)
        for i in range(steps + 1):
            x = x0 + (dx * i + steps // 2) // steps
            y = y0 + (dy * i + steps // 2) // steps
            self.rect(x - thickness // 2, y - thickness // 2, thickness, thickness, color)

    def gradient(self, first, last, start, end):
        height = max(1, last - first - 1)
        for yy in range(first, last):
            shade = 0
            for a, b in zip(start.to_bytes(3, "big"), end.to_bytes(3, "big")):
                shade = shade * 256 + a + (b - a) * (yy - first) // height
            self.rect(0, yy, self.w, 1, shade)

    def text(self, y, value, scale, color=INK, *, x=0, width=None, align="left"):
        width = self.w - x if width is None else width
        sx, sy = (scale, scale) if isinstance(scale, int) else scale
        glyphs = [(rows, *glyph_edges(rows)) for rows in (FONT[char] for char in value.upper())]
        span = sum((right - left + 1) * sx for _, left, right in glyphs)
        assert 0 <= x <= x + width <= self.w, (value, x, width)
        assert span <= width and 0 <= y <= y + 7 * sy <= self.h, (value, span, width)
        spare = width - span
        x += {"left": 0, "center": spare // 2, "right": spare}[align]
        for rows, left, right in glyphs:
            for row, bits in enumerate(rows):
                for col in range(left, right):
                    if bits & (16 >> col):
                        self.rect(x + (col - left) * sx, y + row * sy, sx + 1, sy, color)
            x += (right - left + 1) * sx


def glyph_edges(rows):
    mask = 0
    for row in rows:
        mask |= row
    if not mask:
        return 0, 3
    return 5 - mask.bit_length(), 5 - ((mask & -mask).bit_length() - 1)


def gaza(s):
    s.gradient(0, 190, 0x1F2A44, 0x4A3F5C)
    s.rect(0, 190, 480, 30, 0x3B3530)
    distant = ((0,116,58), (46,104,52), (91,124,37), (132,94,49),
               (170,118,85), (255,106,62), (380,95,65), (456,111,24))
    for x, y, w in distant:
        s.rect(x, y, w, 190 - y, 0x3B374A)
        s.rect(x + 7, y - 6, 12, 6, 0x3B374A)
    skyline = ((0, 60, 70), (64, 50, 110), (118, 70, 60), (192, 40, 95),
               (236, 80, 50), (330, 60, 120), (394, 40, 80), (438, 42, 105))
    for x, w, h in skyline:
        s.rect(x, 190 - h, w, h, 0x25252B)
    s.poly(0x25252B, (236,140), (256,120), (276,138), (300,118), (316,140))
    s.poly(0x25252B, (118,130), (140,112), (160,128), (188,130))
    smoke = ((285,127,19), (299,108,24), (308,88,26), (326,65,34),
             (345,45,33), (356,23,43), (384,8,39))
    for x, y, r in reversed(smoke):
        s.circle(x, y, r, 0x6E6A66)
        s.circle(x + 5, y - 6, r - 9, 0x8F8A85)
    s.circle(280, 150, 24, 0xE8762B)
    s.circle(280, 150, 12, 0xF6B04A)
    for x, y in ((72, 94), (338, 84)):
        for row in range(7):
            for col in range(3):
                if (col + row) % 3 == 0:
                    s.rect(x + 14 * col, y + 14 * row, 3, 3, 0xF2E6B8)
    s.text(195, "ILLUSTRATION", (3, 3), WHITE, x=10)


def mine(s):
    s.fill(0xE9C89A)
    s.poly(0xA56D3D, (0,64), (50,20), (95,64))
    s.poly(0x8C5A2B, (70,64), (140,14), (210,64))
    s.poly(0xA56D3D, (180,64), (230,30), (244,40), (244,64))
    s.rect(0, 54, 244, 10, 0x5C3B1E)
    s.line(196, 54, 210, 26, 3, INK)
    s.line(224, 54, 210, 26, 3, INK)
    s.line(200, 40, 220, 40, 3, INK)
    s.circle(210, 26, 5, INK)
    s.rect(20, 44, 34, 10, 0xF2B33D)
    s.rect(54, 40, 10, 14, 0xF2B33D)
    s.circle(28, 56, 4, INK)
    s.circle(58, 56, 4, INK)


def hormuz(s):
    s.fill(0xBFD7EA)
    s.rect(0, 20, 244, 44, 0x2B5F8A)
    s.poly(0x8C7A5B, (0,20), (80,14), (160,18), (244,12), (244,20))
    for i in range(5):
        x, y = 10 + 46 * i, 36 + 10 * (i % 2)
        s.rect(x - 3, y + 8, 34, 1, 0x95C1D1)
        s.poly(0x242C37, (x,y), (x+34,y), (x+29,y+6), (x+3,y+6))
        s.rect(x + 24, y - 5, 6, 5, 0x242C37)
        s.circle(x + 16, y - 15, 5, 0x6E7279)
        s.poly(0xFFAA47, (x+9,y), (x+14,y-12), (x+20,y))


def gambia(s):
    s.fill(0xE8EFE0)
    for y, h, color in ((14,10,0xCE1126), (24,2,WHITE), (26,10,0x0C1C8C),
                        (36,2,WHITE), (38,10,0x3A7728)):
        s.rect(10, y, 50, h, color)
    s.rect(10, 14, 2, 48, INK)
    s.rect(96, 22, 56, 40, 0x3A6EA5)
    s.rect(96, 18, 56, 6, 0x2A4F7A)
    s.rect(120, 8, 8, 12, INK)
    for x, y in ((176,54), (186,56), (196,54), (206,56)):
        s.circle(x, y, 4, 0x667883)
        s.circle(x - 1, y - 1, 2, WHITE)


def capitol(s):
    s.fill(0xDCE4EE)
    s.rect(62, 44, 120, 20, 0x888888)
    s.rect(63, 45, 118, 18, 0xF0F0F0)
    for x in range(70, 175, 12):
        s.rect(x, 46, 2, 16, 0x888888)
    s.rect(102, 30, 40, 14, 0xF0F0F0)
    s.panel(0, 0, 244, 30).circle(122, 30, 20, 0xF0F0F0)
    s.rect(121, 2, 2, 9, 0x888888)


SCENES = (mine, hormuz, gambia, capitol)
LAND = (
    ((-168,66),(-140,70),(-95,72),(-80,63),(-60,55),(-66,45),(-81,25),
     (-97,18),(-87,15),(-79,8),(-105,22),(-117,32),(-125,48),(-150,60)),
    ((-80,8),(-60,10),(-35,-6),(-40,-22),(-58,-38),(-68,-50),(-75,-45),(-71,-18),(-81,-5)),
    ((-10,36),(-9,44),(2,51),(8,55),(12,60),(180,60),(178,55),(160,55),
     (140,40),(122,30),(108,18),(105,9),(100,4),(98,16),(92,22),(80,8),
     (72,20),(66,25),(57,25),(52,15),(43,13),(35,30),(28,37),(20,40),(12,44),(5,43),(-5,36)),
    ((-17,21),(-17,14),(-8,5),(9,4),(12,-5),(14,-22),(20,-35),(28,-33),(35,-25),
     (40,-15),(40,-3),(51,12),(43,12),(32,31),(10,37),(-6,36)),
    ((113,-22),(122,-17),(131,-12),(142,-11),(146,-19),(153,-26),(150,-37),
     (140,-38),(132,-32),(116,-35)),
)
LOCATIONS = ((62.2,29.1), (56.3,26.6), (-16.6,13.5), (-77,38.9))


def story_map(s):
    def project(lon, lat):
        return round((lon + 180) * (s.w - 1) / 360), 8 + round((72 - lat) * 90 / 135)

    s.fill(0xBFD3E3)
    for land in LAND:
        s.poly(0xD8CBA8, *(project(*point) for point in land))
    for lon, lat in LOCATIONS:
        x, y = project(lon, lat)
        s.circle(x, y, 5, WHITE)
        s.circle(x, y, 4, RED)
    x, y = project(34.4, 31.5)
    s.circle(x, y, 7, WHITE)
    s.circle(x, y, 6, NAVY)
    s.text(105, "STORY MAP", (2, 3), NAVY, align="center")
    s.border(RULE)


def draw_card(card, story, illustration):
    region, headline, facts, source, tag = story
    assert len(headline) == 2 and len(facts) == 3
    card.rect(0, 0, card.w, 31, NAVY)
    card.rect(206, 0, 92, 31, TAGS[tag])
    card.text(5, region, (3, 3), WHITE, x=8, width=134)
    card.text(5, source, (3, 3), WHITE, x=144, width=58, align="center")
    card.text(5, tag, (3, 3), WHITE, x=206, width=92, align="center")
    card.text(5, DATE, (3, 3), WHITE, x=306, width=174, align="right")
    for i, line in enumerate(headline):
        card.text(38 + 31 * i, line, (3, 4), x=8, width=card.w - 16)
    illustration(card.panel(8, 104, 244, 64))
    for i, line in enumerate(facts):
        card.text(102 + 23 * i, line, (3, 3), BODY, x=264, width=216)
    card.border(RULE)


def draw_edition(page):
    page.fill(PAPER)
    page.rect(0, 0, SIZE, 63, NAVY)
    page.text(12, "THE WORLD TODAY", (7, 6), WHITE, align="center")
    page.text(73, "SUNDAY 6 DECEMBER 2026 | REPORTED BY 13:30 UTC", (3, 3), align="center")
    page.rect(16, 101, 992, 2, INK)

    lead = page.panel(16, 111, 992, 329)
    lead.text(0, "LEAD STORY | GAZA, MIDDLE EAST", (3, 3), RED)
    lead.text(27, "ISRAEL SAYS IT KILLED HAMAS", (6, 5))
    lead.text(66, "MILITARY CHIEF IN GAZA STRIKE", (6, 5))
    gaza(lead.panel(0, 109, 480, 220))
    copy = lead.panel(496, 109, 496, 220)
    facts = ("ISRAEL'S MILITARY SAYS", "IT KILLED NAFEZ SABIH,", "HEAD OF HAMAS'S ARMED WING.",
             "FAMILY CONFIRMED HIS DEATH.", "STRIKE CAME DURING THE TRUCE.")
    for i, fact in enumerate(facts):
        copy.text(4 + 25 * i, fact, (3, 3), BODY)
    copy.text(142, "BBC, AL JAZEERA | " + DATE, (3, 3), RED)
    copy.rect(0, 178, 329, 32, TAGS["SOLID"])
    copy.text(183, "SOLID: IDF + FAMILY", (3, 3), WHITE, x=7, width=315)

    page.rect(16, 445, 992, 2, INK)
    metrics = (("8 KILLED", "REKO DIQ, PAKISTAN"), ("5 TANKERS", "HIT, IRAN CLAIMS"),
               ("3RD TERM", "BARROW'S BID"), ("2028", "SCHUMER WON'T RUN"))
    for i, (value, label) in enumerate(metrics):
        x = 16 + i * 248
        page.text(450, value, (4, 3), x=x, width=240, align="center")
        page.text(473, label, (2, 3), BODY, x=x, width=240, align="center")
        if i:
            page.rect(x - 4, 451, 1, 41, RULE)
    page.rect(16, 497, 992, 2, INK)

    card_boxes = [(16 + 504 * (i % 2), 504 + 184 * (i // 2), 488, 176) for i in range(4)]
    footer_boxes = [(16,874,140,142), (164,874,400,142), (572,874,436,142)]
    check_boxes([(0,0,1024,103), (16,111,992,329), (16,445,992,54), *card_boxes, *footer_boxes])
    for box, story, scene in zip(card_boxes, STORIES, SCENES, strict=True):
        draw_card(page.panel(*box), story, scene)
    story_map(page.panel(*footer_boxes[0]))
    key = page.panel(*footer_boxes[1])
    key.border(RULE)
    key.text(7, "DATE CHECK + KEY", (3, 3), RED, x=8)
    key.text(34, "ALL REPORTS: " + DATE, (3, 3), x=8)
    for i, (tag, meaning) in enumerate(zip(TAGS, ("CONFIRMED REPORT", "ONE SIDE'S WORD",
                                                "PARTIAL RESULTS"), strict=True)):
        y = 59 + 25 * i
        key.text(y, tag + ": " + meaning, (3, 3), TAGS[tag], x=8, width=384)
    omitted = page.panel(*footer_boxes[2])
    omitted.border(RULE)
    omitted.text(7, "LEFT OUT ON PURPOSE", (3, 3), RED, x=8)
    for i, line in enumerate(("FORT HOOD EXECUTED: 5 DEC", "CHINA TUNNEL FIRE: 5 DEC",
                              "US F-16 DOWNED: 5 DEC", "PAPUA TOLL 62: 5 DEC")):
        omitted.text(34 + 25 * i, line, (3, 3), x=8, width=420)


def check_boxes(boxes):
    for i, (x, y, w, h) in enumerate(boxes):
        assert 0 <= x < x + w <= SIZE and 0 <= y < y + h <= SIZE
        for xx, yy, ww, hh in boxes[:i]:
            assert x + w <= xx or xx + ww <= x or y + h <= yy or yy + hh <= y


def write_png(path, pixels):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    stride = SIZE * 3
    raw = b"".join(b"\x00" + pixels[i:i + stride] for i in range(0, len(pixels), stride))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    assert len(png) <= LIMIT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def main():
    pixels = bytearray(SIZE * SIZE * 3)
    draw_edition(Canvas(pixels))
    write_png(Path(sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"), pixels)


if __name__ == "__main__":
    main()
