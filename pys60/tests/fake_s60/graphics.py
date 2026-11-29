"""Fake PyS60 graphics for PC tests: every Image records its drawing ops and
checks the argument types the phone insists on."""
import struct
FONT_ANTIALIAS = 16
FONT_BOLD = 1


def _font_w(font):
    if isinstance(font, tuple):
        return max(int(font[1] or 14) * 7 // 15, 4)
    return 7


def _ints(coords):
    for v in coords:
        if isinstance(v, tuple):
            for c in v:
                assert isinstance(c, (int, long)), coords
        else:
            assert isinstance(v, (int, long)), coords


class Image(object):
    def __init__(self, size, mode="RGB16"):
        self.size = tuple(size)
        self.mode = mode
        self.ops = []

    @staticmethod
    def new(size, mode="RGB16"):
        assert len(size) == 2 and size[0] > 0 and size[1] > 0, size
        return Image(size, mode)

    @staticmethod
    def open(path):
        data = open(path, "rb").read()
        if data[:4] == "\x89PNG":
            w, h = struct.unpack(">II", data[16:24])
            return Image((w, h))
        assert data[:2] == "\xff\xd8" and data[-2:] == "\xff\xd9", "not a JPEG/PNG"
        return Image((120, 90))

    def resize(self, size, callback=None, keepaspect=0):
        return Image(size)

    def save(self, path, quality=75):
        open(path, "wb").write("\xff\xd8saved\xff\xd9")

    def texts(self):
        return [o[2] for o in self.ops if o[0] == "text"]

    def clear(self, colour=0xffffff):
        self.ops = []

    def text(self, xy, text, fill=0, font=None):
        assert isinstance(text, unicode), repr(text)
        _ints(xy)
        self.ops.append(("text", xy, text))

    def measure_text(self, text, font=None, maxwidth=-1, maxadvance=-1):
        assert isinstance(text, unicode), repr(text)
        cw = _font_w(font)
        n = len(text)
        if maxwidth >= 0:
            n = min(n, maxwidth // cw)
        return ((0, -10, len(text) * cw, 3), len(text) * cw, n)

    def rectangle(self, coords, fill=None, outline=None, width=1):
        _ints(coords)
        self.ops.append(("rect", coords))

    def ellipse(self, coords, fill=None, outline=None, width=1):
        _ints(coords)

    def line(self, coords, outline=None, width=1, fill=None):
        _ints(coords)

    def polygon(self, coords, fill=None, outline=None, width=1):
        for p in coords:
            _ints(p)

    def blit(self, img, target=(0, 0), source=None, mask=None, scale=0):
        _ints(target)
        if mask is not None:
            assert mask.size == img.size, (mask.size, img.size)
        self.ops.append(("blit", target, img))
