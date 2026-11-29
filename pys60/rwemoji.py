# RetroWA text drawing: fonts, and emoji drawn as pictures.
#
# The phone fonts have no emoji. rwproto.clean_text() turns every emoji we
# have a picture for into the private-use character U+E000 + sheet index (the
# index comes from assets/emoji.txt, loaded here). txt() draws such text: the
# plain runs with the phone font, each emoji as a 16x16 cell blitted from a
# sprite sheet that is pre-blended on the background it lands on. Sheets come
# per theme (set_theme: "d" dark, "l" light) and role: "bg" page, "in"
# incoming bubble, "out" outgoing bubble, "pan" panels and selected rows; the
# 24 px sheet (panel colour) is for the reaction strip, grid and big emoji.
# width(), fit_count(), clip() and wrap() count each emoji as EMW pixels.
#
# Emoji images: Twemoji by Twitter, Inc and other contributors, CC-BY 4.0
# (https://github.com/twitter/twemoji). The lookup and drawing code is adapted
# from RetroTele's tgui.py (MIT, Manoj Anasuri). Python 2.2: no conditional
# expressions, sorted(), enumerate(); ASCII source only.
import graphics

import rwproto

BASE = rwproto.EMOJI_BASE
END = rwproto.EMOJI_END
EMW = 17           # advance of one emoji in a line of text
BIG = 24           # cell size of the big sheet
THEME = ["d"]
# old role names still accepted
ALIAS = {"w": "bg", "o": "out", "s": "pan", "h": "bg", "t": "pan"}


def set_theme(t):
    if t != "l":
        t = "d"
    if THEME[0] != t:
        THEME[0] = t
        _st["sheets"] = {}


def sheet_name(role):
    role = ALIAS.get(role, role)
    if THEME[0] == "l" and role == "in":
        role = "bg"
    return "16_" + THEME[0] + "_" + role
COLS = 20

ELL = unichr(0x2026)

_st = {"dir": None, "index": None, "codes": [], "sheets": {}, "on": 1}

# ---------------------------------------------------------------- fonts

try:
    _AA = graphics.FONT_ANTIALIAS
    _BOLD = graphics.FONT_BOLD
except:
    _AA = 0
    _BOLD = 0

SIZES = [  # small, normal, large: (text, name, small)
    (13, 14, 11), (15, 15, 12), (17, 17, 13)]
FONTS = {}
FALLBACK = {"title": "title", "name": "title", "text": "normal", "small": "dense",
            "smallb": "dense", "big": "title", "tab": "dense", "head": "title"}
_font_ok = [None]
LINE_H = [18]


def set_font_size(i):
    if i < 0 or i > 2:
        i = 1
    t, n, s = SIZES[i]
    FONTS["title"] = (None, 17, _BOLD | _AA)
    FONTS["head"] = (None, 20, _BOLD | _AA)
    FONTS["name"] = (None, n, _BOLD | _AA)
    FONTS["text"] = (None, t, _AA)
    FONTS["small"] = (None, s, _AA)
    FONTS["smallb"] = (None, s, _BOLD | _AA)
    FONTS["tab"] = (None, 12, _BOLD | _AA)
    FONTS["big"] = (None, 28, _BOLD | _AA)
    LINE_H[0] = t + 3
    _W.clear()


_W = {}
set_font_size(1)


def font(name):
    if _font_ok[0] == 0:
        return FALLBACK[name]
    return FONTS[name]


def check_fonts(img):
    """(name, size, flags) fonts need scalable fonts; fall back to the
    named fonts if this firmware refuses them."""
    if _font_ok[0] is not None:
        return
    try:
        img.text((0, 10), u"x", fill=0, font=FONTS["text"])
        img.measure_text(u"x", font=FONTS["text"])
        _font_ok[0] = 1
    except:
        _font_ok[0] = 0


# ---------------------------------------------------------------- emoji assets

def load(d):
    """Reads d + emoji.txt; afterwards rwproto.clean_text() makes sheet
    characters. Returns the number of emoji (0 = none, '?' as before)."""
    idx = {}
    codes = []
    try:
        f = open(d + "emoji.txt", "rb")
        n = 0
        for ln in f.read().split("\n"):
            ln = ln.strip()
            if ln:
                cp = int(ln, 16)
                idx[cp] = n
                codes.append(cp)
                n = n + 1
        f.close()
    except:
        idx = {}
        codes = []
    if not codes:
        return 0
    _st["dir"] = d
    _st["sheets"] = {}
    _st["index"] = idx
    _st["codes"] = codes
    if idx and _st["on"]:
        rwproto.EMOJI[0] = idx
    else:
        rwproto.EMOJI[0] = None
    return len(codes)


def enable(on):
    _st["on"] = on
    if on and _st["index"]:
        rwproto.EMOJI[0] = _st["index"]
    else:
        rwproto.EMOJI[0] = None


def active():
    return rwproto.EMOJI[0] is not None


def codes():
    """All codepoints with a picture, in sheet order."""
    return _st["codes"]


def code_of(k):
    if 0 <= k < len(_st["codes"]):
        return _st["codes"][k]
    return 0


def index_of(cp):
    idx = _st["index"]
    if not idx:
        return -1
    return idx.get(cp, -1)


def sheet(name):
    sh = _st["sheets"].get(name, 0)
    if sh == 0:
        sh = None
        if _st["dir"] is not None:
            try:
                sh = graphics.Image.open(_st["dir"] + "emoji%s.png" % name)
            except:
                sh = None
        _st["sheets"][name] = sh
    return sh


def drop_sheets():
    """Frees the decoded sheets (they are loaded again when needed)."""
    _st["sheets"] = {}


def has_emoji(t):
    return t and max(t) >= unichr(BASE)


def split_runs(t):
    """[(is_emoji, text or index)]"""
    runs = []
    cur = []
    for c in t:
        o = ord(c)
        if BASE <= o <= END:
            if cur:
                runs.append((0, u"".join(cur)))
                cur = []
            runs.append((1, o - BASE))
        else:
            cur.append(c)
    if cur:
        runs.append((0, u"".join(cur)))
    return runs


def plain_width(g, t, f):
    k = (t, f)
    v = _W.get(k)
    if v is not None:
        return v
    try:
        v = g.measure_text(t, font=font(f))[1]
    except:
        v = len(t) * 7
    if len(_W) > 800:
        _W.clear()
    _W[k] = v
    return v


def width(g, t, f):
    if not has_emoji(t):
        return plain_width(g, t, f)
    w = 0
    for is_e, v in split_runs(t):
        if is_e:
            w = w + EMW
        else:
            w = w + plain_width(g, v, f)
    return w


def fit_count(g, t, f, maxw):
    """How many leading characters of t fit in maxw pixels."""
    if not has_emoji(t):
        try:
            return g.measure_text(t, font=font(f), maxwidth=maxw)[2]
        except:
            return maxw / 7
    lo = 0
    hi = len(t)
    while lo < hi:
        mid = (lo + hi + 1) / 2
        if width(g, t[:mid], f) <= maxw:
            lo = mid
        else:
            hi = mid - 1
    return lo


def clip(g, t, maxw, f):
    t = rwproto.one_line(t)
    if len(t) > 200:
        t = t[:200]
    return rwproto.ellipsize(t, maxw, lambda x, g=g, f=f: width(g, x, f),
                             lambda x, w, g=g, f=f: fit_count(g, x, f, w))


def wrap(g, t, maxw, f, maxlines=80):
    return rwproto.wrap(t, maxw, lambda x, g=g, f=f: width(g, x, f),
                        lambda x, w, g=g, f=f: fit_count(g, x, f, w), maxlines)


def txt(g, x, y, t, fill, f, bg="w"):
    """Draws text (emoji as pictures) with its baseline at y."""
    if not has_emoji(t):
        g.text((x, y), t, fill=fill, font=font(f))
        return
    sh = sheet(sheet_name(bg))
    for is_e, v in split_runs(t):
        if is_e:
            if sh is not None:
                sx = (v % COLS) * 16
                sy = (v / COLS) * 16
                try:
                    g.blit(sh, target=(x, y - 13), source=((sx, sy), (sx + 16, sy + 16)))
                except:
                    pass
            else:
                g.text((x, y), u"?", fill=fill, font=font(f))
            x = x + EMW
        else:
            g.text((x, y), v, fill=fill, font=font(f))
            x = x + plain_width(g, v, f)


def big(g, x, y, k):
    """One emoji (sheet index k) as a BIG x BIG picture at (x, y), on the
    panel colour. Returns 0 if there is no sheet."""
    sh = sheet("24_" + THEME[0])
    if sh is None or k < 0:
        return 0
    sx = (k % COLS) * BIG
    sy = (k / COLS) * BIG
    try:
        g.blit(sh, target=(x, y), source=((sx, sy), (sx + BIG, sy + BIG)))
        return 1
    except:
        return 0


def first_index(t):
    """Sheet index of the first emoji in prepared text t, or -1."""
    for c in t:
        o = ord(c)
        if BASE <= o <= END:
            return o - BASE
    return -1
