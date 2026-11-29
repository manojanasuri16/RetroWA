# RetroWA screens drawn on the Canvas (a mix-in of retrowa.App), in the look
# of WhatsApp for Android: dark theme by default (colours sampled from the
# real app), light theme in Settings. Chat list with the WhatsApp top bar,
# search pill, filter chips, Archived row, chat rows, the new-chat button and
# the bottom navigation (Chats, Updates, Calls); conversation with wallpaper,
# tailed bubbles, quotes, reactions, media cards, voice notes, stickers, date
# pills and the WhatsApp input bar; message action popup, emoji grid, list
# screens (search, contacts, chat/group info, settings, file picker, updates,
# calls), recorder, camera, picture viewer and status viewer.
# Everything is drawn into one off-screen image (self.buf), blitted to the
# Canvas. Python 2.2: no conditional expressions, sorted(), enumerate();
# ASCII source only.
import time

import rwproto
import rwemoji
from rwproto import to_u
from rwemoji import font, ELL

# ---------------------------------------------------------------- themes

DARK = {
    "bg": 0x0A1014, "text": 0xF7F8FA, "sub": 0x8D9599, "icon": 0xAEB4B8, "title": 0xF7F8FA,
    "line": 0x1B2226, "pan": 0x23282C, "pan_sel": 0x30373C, "search": 0x23282C,
    "chip_sel": 0x103529, "chip_sel_t": 0xD9FDD3, "chip_line": 0x2A3135, "chip_t": 0x8D9599,
    "green": 0x21C063, "on_green": 0x0A1014, "badge_mute": 0x5B6368,
    "read": 0x53BDEB, "tick": 0x8D9599,
    "wall": 0x0A1014, "doodle": 0x151C20,
    "in": 0x1F2A30, "out": 0x144D37, "in_meta": 0x8D9599, "out_meta": 0xA1B8AF,
    "q_in": 0x182226, "q_out": 0x0E3C2B, "pill": 0x182024, "pill_t": 0x8D9599,
    "link_in": 0x53BDEB, "link_out": 0x21C063, "input": 0x20272B, "hl": 0x0F2F24,
    "red": 0xF15C6D, "nav_sel": 0x103529, "fab_icon": 0x0A1014,
    "names": [0xF3A07B, 0x53BDEB, 0xA5B337, 0xE37FA4, 0x7F66FF, 0x25D366, 0xFFBC38],
}
LIGHT = {
    "bg": 0xFFFFFF, "text": 0x111B21, "sub": 0x667781, "icon": 0x54656F, "title": 0x1DAA61,
    "line": 0xE9EDEF, "pan": 0xF0F2F5, "pan_sel": 0xE2E6EA, "search": 0xF0F2F5,
    "chip_sel": 0xD9FDD3, "chip_sel_t": 0x15603E, "chip_line": 0xDEE2E5, "chip_t": 0x667781,
    "green": 0x1DAA61, "on_green": 0xFFFFFF, "badge_mute": 0xB0B8BD,
    "read": 0x53BDEB, "tick": 0x8696A0,
    "wall": 0xEFEAE2, "doodle": 0xE4DDD2,
    "in": 0xFFFFFF, "out": 0xD9FDD3, "in_meta": 0x667781, "out_meta": 0x667781,
    "q_in": 0xF5F6F6, "q_out": 0xD1F4CC, "pill": 0xFFFFFF, "pill_t": 0x54656F,
    "link_in": 0x027EB5, "link_out": 0x027EB5, "input": 0xFFFFFF, "hl": 0xD4EDE0,
    "red": 0xEA0038, "nav_sel": 0xD9FDD3, "fab_icon": 0xFFFFFF,
    "names": [0xC0392B, 0x1F7A8C, 0x8E44AD, 0xD35400, 0x16A085, 0x2C6FBB, 0xB03A75],
}
C = {}
AVATAR = [0x5E6B73, 0x6B5B4E, 0x4E6B5C, 0x5C557A, 0x7A5560, 0x4F6A7D, 0x6E6A4B, 0x55707A]
DOT = unichr(0xB7)


def set_theme(name):
    t = DARK
    if name == "l":
        t = LIGHT
    C.clear()
    for k in t.keys():
        C[k] = t[k]
    rwemoji.set_theme(name)


set_theme("d")

TOP = 34          # chat-list top bar
HEAD = 40         # conversation / list header
NAV_H = 46
ROW = 50
LROW = 46
ARCH_H = 34
PAD = 6
NAME_H = 15
META_H = 13
GAP = 3
DAY_H = 26
INPUT_H = 42
REPLY_H = 42
QUOTE_H = 36
CHIP_H = 18
STRIP = 28
# kept for older callers
HEADER = HEAD

FILE_KINDS = {
    "pdf": (u"PDF", 0xE4544F), "zip": (u"ZIP", 0xB78A1D), "rar": (u"RAR", 0xB78A1D),
    "7z": (u"7Z", 0xB78A1D), "apk": (u"APK", 0x3D9A50), "sis": (u"SIS", 0x3D9A50),
    "sisx": (u"SIS", 0x3D9A50), "jar": (u"JAR", 0x3D9A50), "doc": (u"DOC", 0x3E7BD6),
    "docx": (u"DOC", 0x3E7BD6), "xls": (u"XLS", 0x2E8B57), "xlsx": (u"XLS", 0x2E8B57),
    "csv": (u"CSV", 0x2E8B57), "ppt": (u"PPT", 0xD9772E), "pptx": (u"PPT", 0xD9772E),
    "txt": (u"TXT", 0x7D8B93), "mp3": (u"MP3", 0x8E6BD0), "mp4": (u"MP4", 0x8E6BD0),
    "3gp": (u"3GP", 0x8E6BD0), "amr": (u"AMR", 0x8E6BD0), "jpg": (u"JPG", 0x3B8FC2),
    "jpeg": (u"JPG", 0x3B8FC2), "png": (u"PNG", 0x3B8FC2), "gif": (u"GIF", 0x3B8FC2),
}


def ext_of(name):
    name = to_u(name)
    i = name.rfind(u".")
    if i < 0:
        return ""
    try:
        return str(name[i + 1:].lower())
    except:
        return ""


def badge_of(name):
    e = ext_of(name)
    k = FILE_KINDS.get(e)
    if k is not None:
        return k
    if e:
        return (to_u(e[:3].upper()), 0x7D8B93)
    return (u"FILE", 0x7D8B93)


def hash_of(s):
    n = 0
    for ch in rwproto.to_b(s):
        n = (n * 31 + ord(ch)) % 65521
    return n


def initial_of(name):
    for c in name:
        o = ord(c)
        if o >= 0xE000 and o <= 0xE1FF:
            continue
        if c.strip() and c != u"+":
            return c.upper()
    return u"?"


def rrect(g, x1, y1, x2, y2, r, fill):
    """Filled rounded rectangle."""
    if r * 2 > y2 - y1:
        r = (y2 - y1) / 2
    if r * 2 > x2 - x1:
        r = (x2 - x1) / 2
    if r < 1:
        g.rectangle((x1, y1, x2, y2), fill=fill)
        return
    d = r * 2
    g.rectangle((x1 + r, y1, x2 - r, y2), fill=fill)
    g.rectangle((x1, y1 + r, x2, y2 - r), fill=fill)
    g.ellipse((x1, y1, x1 + d, y1 + d), fill=fill)
    g.ellipse((x2 - d, y1, x2, y1 + d), fill=fill)
    g.ellipse((x1, y2 - d, x1 + d, y2), fill=fill)
    g.ellipse((x2 - d, y2 - d, x2, y2), fill=fill)


def rframe(g, x1, y1, x2, y2, r, col, fill):
    """Rounded rectangle with a 1 px border."""
    rrect(g, x1, y1, x2, y2, r, col)
    rrect(g, x1 + 1, y1 + 1, x2 - 1, y2 - 1, max(r - 1, 0), fill)


def star(g, x, y, col):
    g.polygon([(x + 4, y), (x + 5, y + 3), (x + 9, y + 3), (x + 6, y + 5), (x + 7, y + 9),
               (x + 4, y + 7), (x + 1, y + 9), (x + 2, y + 5), (x, y + 3), (x + 3, y + 3)],
              fill=col)


def play_icon(g, cx, cy, r, col):
    g.polygon([(cx - r / 2, cy - r), (cx - r / 2, cy + r), (cx + r, cy)], fill=col)


def pause_icon(g, cx, cy, r, col):
    g.rectangle((cx - r, cy - r, cx - r / 3, cy + r), fill=col)
    g.rectangle((cx + r / 3, cy - r, cx + r, cy + r), fill=col)


def icon(g, name, x, y, col, bg=None):
    """Small WhatsApp-like line icons in a 16x16 box at (x, y)."""
    if name == "search":
        g.ellipse((x + 1, y + 1, x + 11, y + 11), outline=col, width=2)
        g.line((x + 10, y + 10, x + 15, y + 15), outline=col, width=2)
    elif name == "camera":
        g.rectangle((x, y + 4, x + 16, y + 15), outline=col, width=2)
        g.rectangle((x + 5, y + 1, x + 11, y + 4), fill=col)
        g.ellipse((x + 5, y + 6, x + 11, y + 12), outline=col, width=2)
    elif name == "dots":
        for dy in (2, 7, 12):
            g.ellipse((x + 6, y + dy, x + 9, y + dy + 3), fill=col)
    elif name == "back":
        g.line((x + 2, y + 8, x + 15, y + 8), outline=col, width=2)
        g.line((x + 2, y + 8, x + 8, y + 2), outline=col, width=2)
        g.line((x + 2, y + 8, x + 8, y + 14), outline=col, width=2)
    elif name == "archive":
        g.rectangle((x + 1, y + 2, x + 15, y + 15), outline=col, width=2)
        g.line((x + 1, y + 6, x + 15, y + 6), outline=col, width=2)
        g.line((x + 8, y + 8, x + 8, y + 13), outline=col, width=2)
        g.line((x + 5, y + 10, x + 8, y + 13, x + 11, y + 10), outline=col, width=2)
    elif name == "chats":
        rrect(g, x, y + 1, x + 16, y + 13, 3, col)
        g.polygon([(x + 3, y + 12), (x + 3, y + 16), (x + 7, y + 12)], fill=col)
        if bg is not None:
            g.rectangle((x + 4, y + 5, x + 12, y + 6), fill=bg)
            g.rectangle((x + 4, y + 8, x + 10, y + 9), fill=bg)
    elif name == "updates":
        g.ellipse((x, y, x + 16, y + 16), outline=col, width=2)
        g.ellipse((x + 4, y + 4, x + 12, y + 12), outline=col, width=2)
    elif name == "calls" or name == "phone":
        g.polygon([(x + 1, y + 2), (x + 5, y), (x + 7, y + 5), (x + 5, y + 7), (x + 9, y + 11),
                   (x + 11, y + 9), (x + 16, y + 11), (x + 14, y + 15), (x + 10, y + 15),
                   (x + 1, y + 6)], fill=col)
    elif name == "newchat":
        rrect(g, x, y + 1, x + 16, y + 13, 3, col)
        g.polygon([(x + 3, y + 12), (x + 3, y + 16), (x + 7, y + 12)], fill=col)
        if bg is not None:
            g.rectangle((x + 7, y + 4, x + 9, y + 11), fill=bg)
            g.rectangle((x + 4, y + 6, x + 12, y + 8), fill=bg)
    elif name == "emoji":
        g.ellipse((x, y, x + 16, y + 16), outline=col, width=2)
        g.ellipse((x + 4, y + 5, x + 6, y + 7), fill=col)
        g.ellipse((x + 10, y + 5, x + 12, y + 7), fill=col)
        g.line((x + 4, y + 10, x + 8, y + 12, x + 12, y + 10), outline=col, width=2)
    elif name == "clip":
        g.line((x + 11, y + 4, x + 5, y + 10, x + 6, y + 13, x + 9, y + 12, x + 14, y + 6,
                x + 13, y + 2, x + 9, y + 1, x + 3, y + 8), outline=col, width=2)
    elif name == "mic":
        g.ellipse((x + 5, y, x + 11, y + 10), fill=col)
        g.line((x + 3, y + 7, x + 4, y + 10, x + 8, y + 13, x + 12, y + 10, x + 13, y + 7),
               outline=col, width=2)
        g.line((x + 8, y + 13, x + 8, y + 16), outline=col, width=2)
    elif name == "send":
        g.polygon([(x + 1, y + 1), (x + 16, y + 8), (x + 1, y + 15), (x + 3, y + 8)], fill=col)
    elif name == "bell":
        g.ellipse((x + 3, y + 1, x + 13, y + 13), outline=col, width=2)
        g.line((x + 1, y + 13, x + 15, y + 13), outline=col, width=2)
        g.ellipse((x + 6, y + 13, x + 10, y + 16), fill=col)
    elif name == "key":
        g.ellipse((x, y + 4, x + 8, y + 12), outline=col, width=2)
        g.line((x + 8, y + 8, x + 16, y + 8), outline=col, width=2)
        g.line((x + 13, y + 8, x + 13, y + 12), outline=col, width=2)
    elif name == "link":
        g.ellipse((x, y + 4, x + 9, y + 12), outline=col, width=2)
        g.ellipse((x + 7, y + 4, x + 16, y + 12), outline=col, width=2)
    elif name == "wifi":
        g.ellipse((x, y + 2, x + 16, y + 18), outline=col, width=2)
        g.rectangle((x, y + 10, x + 16, y + 18), fill=bg)
        g.ellipse((x + 4, y + 6, x + 12, y + 14), outline=col, width=2)
        g.rectangle((x + 3, y + 11, x + 13, y + 16), fill=bg)
        g.ellipse((x + 6, y + 11, x + 10, y + 15), fill=col)
    elif name == "down":
        g.line((x + 8, y + 1, x + 8, y + 11), outline=col, width=2)
        g.line((x + 3, y + 7, x + 8, y + 12, x + 13, y + 7), outline=col, width=2)
        g.line((x + 1, y + 15, x + 15, y + 15), outline=col, width=2)
    elif name == "font":
        g.line((x, y + 15, x + 5, y + 1, x + 10, y + 15), outline=col, width=2)
        g.line((x + 2, y + 10, x + 8, y + 10), outline=col, width=2)
        g.line((x + 11, y + 15, x + 13, y + 8, x + 16, y + 15), outline=col, width=1)
    elif name == "theme":
        g.ellipse((x, y, x + 16, y + 16), outline=col, width=2)
        g.ellipse((x + 4, y + 4, x + 12, y + 12), fill=col)
    elif name == "info":
        g.ellipse((x, y, x + 16, y + 16), outline=col, width=2)
        g.rectangle((x + 7, y + 7, x + 9, y + 12), fill=col)
        g.rectangle((x + 7, y + 3, x + 9, y + 5), fill=col)
    elif name == "speaker" or name == "mute":
        g.rectangle((x + 1, y + 5, x + 5, y + 11), fill=col)
        g.polygon([(x + 5, y + 5), (x + 10, y + 1), (x + 10, y + 15), (x + 5, y + 11)], fill=col)
        if name == "mute":
            g.line((x + 1, y + 1, x + 15, y + 15), outline=col, width=2)
        else:
            g.line((x + 13, y + 4, x + 15, y + 8, x + 13, y + 12), outline=col, width=2)
    elif name == "block":
        g.ellipse((x, y, x + 16, y + 16), outline=col, width=2)
        g.line((x + 3, y + 13, x + 13, y + 3), outline=col, width=2)
    elif name == "timer":
        g.ellipse((x, y, x + 16, y + 16), outline=col, width=2)
        g.line((x + 8, y + 3, x + 8, y + 8, x + 12, y + 11), outline=col, width=2)
    elif name == "trash":
        g.rectangle((x + 3, y + 4, x + 13, y + 16), outline=col, width=2)
        g.line((x + 1, y + 3, x + 15, y + 3), outline=col, width=2)
        g.rectangle((x + 6, y, x + 10, y + 2), fill=col)
    elif name == "msg":
        rrect(g, x, y + 1, x + 16, y + 13, 3, col)
        g.polygon([(x + 3, y + 12), (x + 3, y + 16), (x + 7, y + 12)], fill=col)
    elif name == "star":
        star(g, x + 3, y + 3, col)
    elif name == "folder":
        g.rectangle((x, y + 2, x + 7, y + 5), fill=0xE0A21B)
        g.rectangle((x, y + 4, x + 16, y + 15), fill=0xF5B83D)
    elif name == "drive":
        rrect(g, x, y + 3, x + 16, y + 13, 2, col)
        g.rectangle((x + 12, y + 7, x + 13, y + 9), fill=C["green"])
    elif name == "person":
        g.ellipse((x + 4, y, x + 12, y + 8), fill=col)
        g.ellipse((x, y + 9, x + 16, y + 22), fill=col)
    elif name in ("delivered", "read", "played"):
        c = C["tick"]
        if name != "delivered":
            c = C["read"]
        g.line((x, y + 9, x + 3, y + 12, x + 9, y + 5), outline=c, width=2)
        g.line((x + 6, y + 12, x + 13, y + 5), outline=c, width=2)
    elif name == "call_in":
        g.line((x + 14, y + 2, x + 3, y + 13), outline=C["red"], width=2)
        g.line((x + 3, y + 6, x + 3, y + 13, x + 10, y + 13), outline=C["red"], width=2)


def ticks(g, x, y, status, col, readcol):
    """Delivery ticks; x, y = left end at the text baseline. Returns the width."""
    if status == 0:
        g.ellipse((x + 1, y - 9, x + 10, y), outline=col)
        g.line((x + 5, y - 7, x + 5, y - 4, x + 8, y - 4), outline=col)
        return 12
    if status == 9:
        g.ellipse((x, y - 10, x + 10, y), fill=C["red"])
        g.rectangle((x + 4, y - 8, x + 5, y - 4), fill=0xFFFFFF)
        g.rectangle((x + 4, y - 3, x + 5, y - 2), fill=0xFFFFFF)
        return 12
    c = col
    if status >= 3:
        c = readcol
    g.line((x, y - 4, x + 3, y - 1, x + 9, y - 8), outline=c, width=2)
    if status >= 2:
        g.line((x + 6, y - 1, x + 13, y - 8), outline=c, width=2)
        return 15
    return 11


class Draw:
    """Drawing half of the app. Needs from App: canvas, buf, screen and the
    model attributes (chats, msgs, ...)."""

    # ------------------------------------------------------------ helpers

    def tw(self, t, f):
        return rwemoji.width(self.buf, t, f)

    def fit(self, t, w, f):
        return rwemoji.fit_count(self.buf, t, f, w)

    def clip(self, t, w, f):
        return rwemoji.clip(self.buf, t, w, f)

    def text(self, g, x, y, t, fill, f, bg="bg"):
        rwemoji.txt(g, x, y, t, fill, f, bg)

    def lh(self):
        return rwemoji.LINE_H[0]

    def mask(self, s):
        m = self.masks.get(s)
        if m is None:
            try:
                import graphics
                m = graphics.Image.new((s, s), "1")
                m.clear(0)
                m.ellipse((0, 0, s, s), fill=0xFFFFFF)
            except:
                m = 0
            self.masks[s] = m
        return m

    def theme_changed(self):
        self.wall = None
        for m in self.msgs:
            m.lay = None

    # ------------------------------------------------------------ frame

    def on_redraw(self, rect=None):
        if self.canvas is None:
            return
        if self.buf is not None and self.buf.size == self.canvas.size:
            self.canvas.blit(self.buf)
        else:
            self.redraw()

    def redraw(self):
        c = self.canvas
        if c is None or not self.running:
            return
        size = c.size
        if self.buf is None or self.buf.size != size:
            import graphics
            self.buf = None
            self.buf = graphics.Image.new(size)
            rwemoji.check_fonts(self.buf)
            self.wall = None
            for m in self.msgs:
                m.lay = None
        g = self.buf
        w, h = size
        s = self.screen
        try:
            if s == "chats":
                self.draw_chats(g, w, h)
            elif s == "conv":
                self.draw_conv(g, w, h)
            elif s == "msgmenu":
                self.draw_conv(g, w, h)
                self.draw_msgmenu(g, w, h)
            elif s == "grid":
                self.draw_grid(g, w, h)
            elif s == "list":
                self.draw_list(g, w, h)
            elif s == "rec":
                self.draw_rec(g, w, h)
            elif s == "cam":
                self.draw_cam(g, w, h)
            elif s == "view":
                self.draw_view(g, w, h)
            elif s == "story":
                self.draw_story(g, w, h)
            elif s == "link":
                self.draw_link(g, w, h)
            else:
                self.draw_setup(g, w, h)
            if self.banner is not None:
                self.draw_banner(g, w, h)
            elif self.toast:
                self.draw_toast(g, w, h)
        except:
            self.log_exc("draw " + str(s))
        c.blit(g)

    def conn_sub(self):
        if self.busy:
            return self.busy
        if self.lost:
            return u"Relay unreachable, retrying..."
        return u""

    def scrollbar(self, g, w, top, bottom, first, vis, n):
        if n <= vis or n <= 0:
            return
        vh = bottom - top
        bh = vh * vis / n
        if bh < 8:
            bh = 8
        by = top + (vh - bh) * first / max(n - vis, 1)
        rrect(g, w - 3, by, w - 1, by + bh, 1, C["chip_line"])

    def draw_bar(self, g, w, title, sub, back=1, avatar=None, icons=("dots",)):
        """Header of a conversation or list: back arrow, optional avatar,
        title and subtitle, icons on the right."""
        g.rectangle((0, 0, w, HEAD), fill=C["bg"])
        x = 6
        if back:
            icon(g, "back", 6, 12, C["text"])
            x = 28
        if avatar is not None:
            self.draw_avatar(g, x, 6, 28, avatar)
            x = x + 34
        right = w - 6
        for ic in icons:
            icon(g, ic, right - 16, 12, C["text"], C["bg"])
            right = right - 26
        if self.lost or self.net_err:
            g.ellipse((right - 6, 17, right, 23), fill=C["red"])
            right = right - 8
        if sub:
            self.text(g, x, 18, self.clip(title, right - x - 4, "name"), C["text"], "name")
            self.text(g, x, 33, self.clip(sub, right - x - 4, "small"), C["sub"], "small")
        else:
            self.text(g, x, 26, self.clip(title, right - x - 4, "title"), C["text"], "title")
        g.line((0, HEAD - 1, w, HEAD - 1), outline=C["line"])

    # kept for older callers
    def draw_header(self, g, w, title, sub, back=0):
        self.draw_bar(g, w, title, sub, back)

    # ------------------------------------------------------------ setup / link

    def draw_setup(self, g, w, h):
        g.clear(C["bg"])
        self.draw_bar(g, w, u"RetroWA setup", u"Relay connection", 0, None, ())
        y = HEAD + 26
        self.text(g, 14, y, u"Relay address", C["green"], "smallb")
        self.text(g, 14, y + 18, self.clip(to_u(self.cfg["url"] or "not set"), w - 28, "text"),
                  C["text"], "text")
        y = y + 46
        tok = u"not set"
        if self.cfg["tok"]:
            tok = u"*" * min(len(self.cfg["tok"]), 12)
        self.text(g, 14, y, u"Token", C["green"], "smallb")
        self.text(g, 14, y + 18, tok, C["text"], "text")
        y = y + 46
        if self.state == "token":
            self.text(g, 14, y, u"The relay refused this token.", C["red"], "smallb")
            y = y + 18
        elif self.net_err:
            self.text(g, 14, y, self.clip(u"Last error: " + self.net_err, w - 28, "small"),
                      C["red"], "small")
            y = y + 18
        rrect(g, 14, y, w - 14, y + 32, 16, C["green"])
        lab = u"Select: change settings"
        self.text(g, (w - self.tw(lab, "smallb")) / 2, y + 21, lab, C["on_green"], "smallb")
        self.text(g, 14, y + 54, u"Options > Connect to start.", C["sub"], "small")
        self.text(g, 14, h - 10, u"RetroWA " + self.version, C["sub"], "small")

    def draw_link(self, g, w, h):
        st = self.state
        if self.pair_code:
            g.clear(C["bg"])
            self.draw_bar(g, w, u"Link with phone number", u"", 0, None, ())
            y = HEAD + 24
            for ln in [u"On your main phone open WhatsApp >", u"Linked devices > Link a device >",
                       u"Link with phone number instead,", u"then enter this code:"]:
                self.text(g, 12, y, ln, C["text"], "small")
                y = y + 16
            code = to_u(self.pair_code)
            if len(code) == 8:
                code = code[:4] + u"-" + code[4:]
            cw = self.tw(code, "big")
            rrect(g, 10, y + 12, w - 10, y + 64, 10, C["pan"])
            self.text(g, (w - cw) / 2, y + 50, code, C["green"], "big", "pan")
            self.text(g, 12, y + 92, u"The code expires after a few minutes.", C["sub"], "small")
        elif st == "qr" and self.qr is not None:
            g.clear(0xFFFFFF)
            qw, qh = self.qr.size
            g.blit(self.qr, target=((w - qw) / 2, 0))
            y = qh + 16
            g.text((8, y), u"Scan with WhatsApp > Linked devices >", fill=0x111B21,
                   font=font("small"))
            g.text((8, y + 16), u"Link a device", fill=0x111B21, font=font("smallb"))
            g.text((8, y + 34), u"Select: link with phone number", fill=0x1DAA61,
                   font=font("small"))
        else:
            g.clear(C["bg"])
            self.draw_bar(g, w, u"WhatsApp", u"Linked device", 0, None, ())
            msg = [u"Waiting for the relay..."]
            if st == "init":
                msg = [u"The relay is starting", u"its WhatsApp connection..."]
            elif st == "qr":
                msg = [u"Loading the QR code..."]
            elif st == "closed":
                msg = [u"WhatsApp connection closed.", u"The relay is reconnecting..."]
            elif st == "loggedout":
                msg = [u"This device was logged out.", u"Waiting for a new QR code..."]
            elif st == "token":
                msg = [u"The relay refused the token.", u"Options > Setup"]
            elif self.net_err:
                msg = [u"Cannot reach the relay:", self.net_err, to_u(self.cfg["url"])]
            y = HEAD + 50
            for ln in msg:
                self.text(g, 14, y, self.clip(ln, w - 28, "text"), C["text"], "text")
                y = y + 22
            self.text(g, 14, y + 10, u"Select: check again", C["sub"], "small")
        if self.busy:
            g.text((8, h - 26), self.busy, fill=C["green"], font=font("small"))
        g.text((4, h - 6), u"Options", fill=C["sub"], font=font("smallb"))
        ew = self.tw(u"Exit", "smallb")
        g.text((w - 4 - ew, h - 6), u"Exit", fill=C["sub"], font=font("smallb"))

    # ------------------------------------------------------------ avatars

    def draw_avatar(self, g, x, y, s, c, photo=None):
        """c: anything with jid, name, group. photo: an Image s x s or None."""
        if photo is None:
            photo = self.avatar_img(c.jid, s)
        if photo:
            m = self.mask(s)
            try:
                if m:
                    g.blit(photo, target=(x, y), mask=m)
                else:
                    g.blit(photo, target=(x, y))
                return
            except:
                pass
        col = AVATAR[hash_of(c.jid) % len(AVATAR)]
        g.ellipse((x, y, x + s, y + s), fill=col)
        u = s / 36.0
        cx = x + s / 2
        fg = 0xD5DADD
        if c.group:
            g.ellipse((cx - int(11 * u), y + int(9 * u), cx - int(3 * u), y + int(17 * u)),
                      fill=fg)
            g.ellipse((cx + int(3 * u), y + int(9 * u), cx + int(11 * u), y + int(17 * u)),
                      fill=fg)
            g.ellipse((cx - int(14 * u), y + int(19 * u), cx - int(1 * u), y + int(30 * u)),
                      fill=fg)
            g.ellipse((cx + int(1 * u), y + int(19 * u), cx + int(14 * u), y + int(30 * u)),
                      fill=fg)
        else:
            g.ellipse((cx - int(6 * u), y + int(7 * u), cx + int(6 * u), y + int(19 * u)),
                      fill=fg)
            g.ellipse((cx - int(11 * u), y + int(21 * u), cx + int(11 * u), y + int(33 * u)),
                      fill=fg)

    # ------------------------------------------------------------ chat list

    def chips_layout(self, w):
        xs = []
        x = 8
        for key, label in self.CHIPS:
            cw = self.tw(label, "tab") + 22
            xs.append((x, cw, label))
            x = x + cw + 6
        off = 0
        if x > w:
            sx, sw, l = xs[self.tab]
            if sx + sw + 8 > w:
                off = sx + sw + 8 - w
        return xs, off

    def draw_chips(self, g, w, y):
        xs, off = self.chips_layout(w)
        i = 0
        for sx, cw, label in xs:
            x = sx - off
            if i == self.tab:
                rrect(g, x, y, x + cw, y + 22, 11, C["chip_sel"])
                col = C["chip_sel_t"]
            else:
                rframe(g, x, y, x + cw, y + 22, 11, C["chip_line"], C["bg"])
                col = C["chip_t"]
            self.text(g, x + 11, y + 16, label, col, "tab")
            i = i + 1

    def draw_topbar(self, g, w, title):
        g.rectangle((0, 0, w, TOP), fill=C["bg"])
        self.text(g, 10, 25, title, C["title"], "head")
        icon(g, "dots", w - 18, 10, C["text"])
        if self.lost or self.net_err:
            g.ellipse((w - 34, 15, w - 28, 21), fill=C["red"])

    def draw_nav(self, g, w, h):
        y = h - NAV_H
        g.rectangle((0, y, w, h), fill=C["bg"])
        g.line((0, y, w, y), outline=C["line"])
        items = [("chats", u"Chats", u"1"), ("updates", u"Updates", u"3"),
                 ("calls", u"Calls", u"9")]
        i = 0
        for name, label, key in items:
            cx = w * (2 * i + 1) / 6
            sel = (i == self.btab)
            if sel:
                rrect(g, cx - 22, y + 5, cx + 22, y + 25, 10, C["nav_sel"])
            col = C["icon"]
            if sel:
                col = C["text"]
            bg = C["bg"]
            if sel:
                bg = C["nav_sel"]
            icon(g, name, cx - 8, y + 7, col, bg)
            if name == "updates" and self.status_new():
                g.ellipse((cx + 6, y + 4, cx + 13, y + 11), fill=C["green"])
            f = "small"
            if sel:
                f = "smallb"
            lw = self.tw(label, f)
            self.text(g, cx - lw / 2, y + 40, label, col, f)
            i = i + 1

    def draw_chats(self, g, w, h):
        g.clear(C["bg"])
        arch = self.in_arch
        if arch:
            self.draw_bar(g, w, u"Archived", self.conn_sub(), 1, None, ("dots",))
            top = HEAD
        else:
            self.draw_topbar(g, w, u"WhatsApp")
            # search pill (also shows the connection state)
            sel = (self.cfocus == "search")
            if sel:
                rframe(g, 8, TOP + 2, w - 8, TOP + 28, 13, C["green"], C["search"])
            else:
                rrect(g, 8, TOP + 2, w - 8, TOP + 28, 13, C["search"])
            icon(g, "search", 18, TOP + 7, C["sub"])
            hint = self.conn_sub() or u"Search"
            col = C["sub"]
            if self.lost:
                col = C["red"]
            f = "text"
            if self.conn_sub():
                f = "small"
            self.text(g, 42, TOP + 20, self.clip(hint, w - 58, f), col, f, "pan")
            self.draw_chips(g, w, TOP + 34)
            top = TOP + 62
        bottom = h - NAV_H
        if arch:
            bottom = h
        y = top
        if self.show_arch_row():
            if self.cfocus == "arch":
                g.rectangle((0, y, w, y + ARCH_H), fill=C["pan"])
            icon(g, "archive", 18, y + 9, C["sub"])
            bgr = "bg"
            if self.cfocus == "arch":
                bgr = "pan"
            self.text(g, 52, y + 22, u"Archived", C["text"], "name", bgr)
            n = to_u(str(self.arch_n))
            self.text(g, w - 12 - self.tw(n, "smallb"), y + 22, n, C["green"], "smallb", bgr)
            y = y + ARCH_H
        if not self.chats:
            msg = self.empty_text()
            if self.chats_busy:
                msg = u"Loading chats..."
            self.text(g, (w - self.tw(msg, "text")) / 2, y + (bottom - y) / 2, msg, C["sub"],
                      "text")
        else:
            vis = (bottom - y) / ROW
            if vis < 1:
                vis = 1
            if self.csel >= len(self.chats):
                self.csel = len(self.chats) - 1
            if self.csel < self.ctop:
                self.ctop = self.csel
            if self.csel >= self.ctop + vis:
                self.ctop = self.csel - vis + 1
            now = int(time.time())
            self.cvis = []
            i = self.ctop
            yy = y
            while i < len(self.chats) and yy < bottom:
                self.cvis.append(i)
                self.draw_chat_row(g, w, yy, self.chats[i],
                                   i == self.csel and self.cfocus is None, now)
                yy = yy + ROW
                i = i + 1
            self.scrollbar(g, w, y, bottom, self.ctop, vis, len(self.chats))
            self.want_lastinfo()
        if not arch:
            # new chat button
            fx = w - 52
            fy = bottom - 50
            rrect(g, fx, fy, fx + 42, fy + 42, 12, C["green"])
            icon(g, "newchat", fx + 13, fy + 13, C["fab_icon"], C["green"])
            self.draw_nav(g, w, h)

    def empty_text(self):
        if self.in_arch:
            return u"No archived chats"
        return [u"No chats yet", u"No unread chats", u"No favourites yet",
                u"No groups"][self.tab]

    def draw_chat_row(self, g, w, y, c, selected, now):
        bg = "bg"
        if selected:
            g.rectangle((0, y, w, y + ROW), fill=C["pan"])
            bg = "pan"
        self.av_under = C[bg]
        self.draw_avatar(g, 8, y + 6, 38, c)
        if c.has("o") and not c.group:
            g.ellipse((34, y + 32, 47, y + 45), fill=C[bg])
            g.ellipse((36, y + 34, 45, y + 43), fill=C["green"])
        unread = c.unread or c.has("u")
        tcol = C["sub"]
        if unread and not c.has("m"):
            tcol = C["green"]
        ts = rwproto.short_time(c.ts, now, self.off)
        tsw = self.tw(ts, "small")
        self.text(g, w - 10 - tsw, y + 20, ts, tcol, "small", bg)
        self.text(g, 56, y + 21, self.clip(c.name, w - 56 - tsw - 16, "name"), C["text"],
                  "name", bg)
        right = w - 10
        if unread:
            b = u""
            if c.unread:
                b = to_u(str(c.unread))
                if c.unread > 99:
                    b = u"99+"
            bw = self.tw(b, "smallb") + 10
            if bw < 19:
                bw = 19
            bcol = C["green"]
            if c.has("m"):
                bcol = C["badge_mute"]
            rrect(g, right - bw, y + 28, right, y + 46, 9, bcol)
            if b:
                self.text(g, right - bw + (bw - self.tw(b, "smallb")) / 2, y + 42, b,
                          C["on_green"], "smallb", bg)
            right = right - bw - 5
        if c.has("p"):
            self.draw_pin(g, right - 10, y + 30)
            right = right - 14
        if c.has("m"):
            icon(g, "mute", right - 14, y + 30, C["sub"])
            right = right - 18
        x = 56
        room = right - x - 2
        ly = y + 41
        if self.is_typing(c.jid) or c.has("t"):
            self.text(g, x, ly, self.clip(u"typing...", room, "text"), C["green"], "text", bg)
        elif c.draft:
            lab = u"Draft: "
            lw = self.tw(lab, "text")
            self.text(g, x, ly, lab, C["green"], "text", bg)
            self.text(g, x + lw, ly, self.clip(c.draft, room - lw, "text"), C["sub"], "text", bg)
        else:
            li = self.lastinfo.get(c.jid)
            t = c.last
            if li is not None and li[1] and li[0] >= c.ts - 2:
                tk = ticks(g, x, ly - 2, li[2], C["tick"], C["read"])
                x = x + tk + 4
                room = room - tk - 4
                if c.group and t[:5] != u"You: ":
                    t = u"You: " + t
            self.text(g, x, ly, self.clip(t, room, "text"), C["sub"], "text", bg)

    def draw_pin(self, g, x, y):
        col = C["sub"]
        g.polygon([(x + 3, y), (x + 9, y), (x + 8, y + 5), (x + 11, y + 8), (x + 1, y + 8),
                   (x + 4, y + 5)], fill=col)
        g.line((x + 6, y + 8, x + 6, y + 14), outline=col, width=2)

    # ------------------------------------------------------------ conversation

    def conv_area(self, h):
        """(top, bottom) of the message area."""
        bottom = h - INPUT_H
        if self.reply_to is not None:
            bottom = bottom - REPLY_H
        return HEAD, bottom

    def draw_wall(self, g, w, h):
        """The wallpaper: a plain colour with a faint doodle pattern, drawn
        once into an image and reused."""
        wl = self.wall
        if wl is None or wl.size != (w, h):
            try:
                import graphics
                wl = graphics.Image.new((w, h))
                wl.clear(C["wall"])
                col = C["doodle"]
                j = 0
                y = 6
                while y < h:
                    x = 6 + (j % 2) * 20
                    i = 0
                    while x < w:
                        k = (i * 3 + j * 5) % 6
                        if k == 0:
                            wl.ellipse((x, y, x + 10, y + 10), outline=col)
                        elif k == 1:
                            star(wl, x, y, col)
                        elif k == 2:
                            wl.line((x, y + 6, x + 4, y + 2, x + 8, y + 6, x + 12, y + 2),
                                    outline=col)
                        elif k == 3:
                            wl.rectangle((x + 1, y + 1, x + 9, y + 9), outline=col)
                        elif k == 4:
                            wl.ellipse((x + 2, y + 2, x + 6, y + 6), fill=col)
                            wl.ellipse((x + 7, y + 5, x + 11, y + 9), fill=col)
                        else:
                            wl.line((x, y + 10, x + 5, y, x + 10, y + 10, x, y + 10),
                                    outline=col)
                        x = x + 40
                        i = i + 1
                    y = y + 34
                    j = j + 1
                self.wall = wl
            except:
                self.wall = None
                g.clear(C["wall"])
                return
        g.clear(C["wall"])
        g.blit(wl)

    def layout(self, m, maxw, group):
        lh = self.lh()
        iw = maxw - 2 * PAD
        x = {"card": None, "label": u"", "chips": [], "quote": None, "link": u"",
             "overlay": 0}
        name = u""
        if group and not m.me and m.sender:
            name = self.clip(m.sender, iw, "smallb")
        thumb = None
        text = m.text
        k = m.kind
        placeholder = (text[:1] == u"[" and text[-1:] == u"]")
        widest = 0
        deleted = m.has("d")
        if deleted:
            text = u"This message was deleted"
            k = "t"
        if m.has("f") and not deleted:
            x["label"] = u"Forwarded"
        elif m.has("v") and not deleted:
            x["label"] = u"View once"
        if m.qtext and not deleted:
            qn, qt = m.quote()
            x["quote"] = (qn, qt)
            widest = 130
        if k == "s":
            img = self.thumbs.get(m.id)
            sz = (96, 96)
            if img is not None:
                sz = img.size
            meta = rwproto.hhmm(m.ts, self.off)
            m.lay = [max(sz[0], 60), sz[1] + META_H + 8, [], meta, 0, sz, name, x]
            x["card"] = "sticker"
            self.layout_chips(m, x)
            return m.lay
        if k in ("i", "v"):
            img = self.thumbs.get(m.id)
            if img is not None:
                thumb = img.size
            elif not self.thumb_fail.get(m.id):
                thumb = (160, 110)
            else:
                thumb = (160, 60)
            if placeholder:
                text = u""
            if k == "v":
                x["card"] = "video"
        elif k == "a":
            x["card"] = "voice"
            x["card_h"] = 36
            widest = max(widest, 176)
            if placeholder:
                text = u""
        elif k == "d":
            x["card"] = "doc"
            x["card_h"] = 42
            widest = max(widest, 184)
            dn, ds = m.document()
            if placeholder or text == dn:
                text = u""
        elif k == "l":
            x["card"] = "loc"
            x["card_h"] = 40
            widest = max(widest, 176)
            if placeholder:
                text = u""
        elif k == "c":
            x["card"] = "contact"
            x["card_h"] = 40
            widest = max(widest, 176)
            if placeholder:
                text = u""
        elif m.has("p") and not deleted:
            x["card"] = "poll"
            x["card_h"] = 18
            widest = max(widest, 90)
        elif k != "t" and not text:
            text = u"[" + rwproto.KINDS.get(k, u"Message") + u"]"
        if not deleted:
            x["link"] = rwproto.find_link(text)
        lines = []
        if text:
            lines = rwemoji.wrap(self.buf, text, iw, "text")
        meta = rwproto.hhmm(m.ts, self.off)
        if m.has("e") and not deleted:
            meta = u"Edited  " + meta
        mw = self.tw(meta, "small")
        if m.has("s"):
            mw = mw + 12
        if m.me:
            mw = mw + 17
        x["mw"] = mw
        if mw > widest:
            widest = mw
        lastw = 0
        for ln in lines:
            lw = self.tw(ln, "text")
            lastw = lw
            if lw > widest:
                widest = lw
        if name:
            nw = self.tw(name, "smallb")
            if nw > widest:
                widest = nw
        if x["label"]:
            lw = self.tw(x["label"], "small") + 16
            if lw > widest:
                widest = lw
        if thumb is not None and thumb[0] > widest:
            widest = thumb[0]
        if widest > iw:
            widest = iw
        inline = 0
        if lines and lastw + 8 + mw <= iw and not x["card"] == "poll":
            inline = 1
            if lastw + 8 + mw > widest:
                widest = lastw + 8 + mw
        if thumb is not None and not lines:
            x["overlay"] = 1         # time drawn on the picture
        bh = PAD
        if x["label"]:
            bh = bh + 14
        if name:
            bh = bh + NAME_H
        if x["quote"] is not None:
            bh = bh + QUOTE_H + 4
        if thumb is not None:
            bh = bh + thumb[1]
            if lines or not x["overlay"]:
                bh = bh + 4
        if x.get("card_h"):
            bh = bh + x["card_h"] + 4
        if m.prog >= 0:
            bh = bh + 14
        bh = bh + len(lines) * lh
        if not inline and not x["overlay"]:
            bh = bh + META_H
        if x["overlay"]:
            bh = bh - 2
        else:
            bh = bh + PAD - 1
        if bh < 26:
            bh = 26
        m.lay = [widest + 2 * PAD, bh, lines, meta, inline, thumb, name, x]
        self.layout_chips(m, x)
        return m.lay

    def layout_chips(self, m, x):
        chips = []
        for e, n in m.reacts:
            t = e
            if n > 1:
                t = e + u" " + to_u(str(n))
            chips.append((t, self.tw(t, "small") + 12))
        x["chips"] = chips

    def slot_h(self, m):
        """Height of a message on screen (the bubble plus its reaction chips)."""
        if m.lay[7]["chips"]:
            return m.lay[1] + CHIP_H - 2
        return m.lay[1]

    def layout_all(self, w):
        maxw = w * 4 / 5
        group = self.chat is not None and self.chat.group
        ys = []
        hs = []
        y = GAP + 2
        lastday = None
        prev = None
        for m in self.msgs:
            if m.lay is None:
                self.layout(m, maxw, group)
            d = rwproto.day_of(m.ts, self.off)
            extra = 0
            if d != lastday:
                extra = DAY_H
                lastday = d
                prev = None
            # the first message of a run gets the tail and a bit more space
            first = prev is None or prev.me != m.me or (m.sender != prev.sender)
            m.lay[7]["tail"] = first
            if first and prev is not None:
                extra = extra + 4
            ys.append(y + extra)
            sh = self.slot_h(m)
            hs.append(sh)
            y = y + extra + sh + GAP
            prev = m
        self.mys = ys
        self.mhs = hs
        self.mtotal = y

    def draw_ticks(self, g, x, y, status):
        ticks(g, x, y, status, C["out_meta"], C["read"])

    def conv_sub(self):
        c = self.chat
        sub = self.conn_sub()
        if not sub:
            if self.typing:
                sub = u"typing..."
            elif self.presence == "online":
                sub = u"online"
            elif self.presence and self.presence != "offline":
                sub = to_u(self.presence)
            elif c is not None and c.group:
                sub = self.members_line or u"tap for group info"
            elif c is not None and self.me and c.jid.split("@")[0] == self.me:
                sub = u"You"
        return sub

    def draw_conv(self, g, w, h):
        self.draw_wall(g, w, h)
        c = self.chat
        title = u"Chat"
        if c is not None:
            title = c.name
        sub = self.conv_sub()
        top, bottom = self.conv_area(h)
        vh = bottom - top
        self.layout_all(w)
        n = len(self.msgs)
        if self.msel > n or self.msel < 0:
            self.msel = n
        maxtop = self.mtotal - vh
        if maxtop < 0:
            maxtop = 0
        if self.follow or self.msel >= n:
            # the input bar is selected: show the newest messages
            self.follow = 1
            self.msel = n
            self.mtop = maxtop
        elif self.mfit and n:
            self.mfit = 0
            mt = self.mys[self.msel]
            mb = mt + self.mhs[self.msel]
            if mt - GAP < self.mtop:
                self.mtop = mt - GAP - 2
            elif mb + GAP > self.mtop + vh:
                self.mtop = mb + GAP - vh
                if self.mhs[self.msel] > vh:
                    self.mtop = mt - GAP
        if self.mtop > maxtop:
            self.mtop = maxtop
        if self.mtop < 0:
            self.mtop = 0
        self.vis = []
        now = int(time.time())
        lastday = None
        i = 0
        while i < n:
            m = self.msgs[i]
            d = rwproto.day_of(m.ts, self.off)
            y = top + self.mys[i] - self.mtop
            if d != lastday:
                lastday = d
                if y - DAY_H < bottom and y > top:
                    lab = rwproto.day_label(m.ts, now, self.off)
                    lw = self.tw(lab, "small") + 20
                    rrect(g, (w - lw) / 2, y - DAY_H + 3, (w + lw) / 2, y - 5, 7, C["pill"])
                    self.text(g, (w - lw) / 2 + 10, y - 10, lab, C["pill_t"], "small")
            bh = self.mhs[i]
            if y + bh > top and y < bottom:
                self.vis.append(i)
                if i == self.msel:
                    g.rectangle((0, y - 2, w, y + bh + 2), fill=C["hl"])
                self.draw_bubble(g, m, w, y, i == self.msel)
            i = i + 1
        if self.older_busy:
            rrect(g, w / 2 - 60, top + 6, w / 2 + 60, top + 24, 8, C["pill"])
            self.text(g, w / 2 - 50, top + 20, u"Loading older...", C["pill_t"], "small")
        elif not n:
            msg = u"No messages"
            if self.loading:
                msg = u"Loading..."
            lw = self.tw(msg, "small") + 20
            rrect(g, (w - lw) / 2, top + vh / 2 - 14, (w + lw) / 2, top + vh / 2 + 6, 7,
                  C["pill"])
            self.text(g, (w - lw) / 2 + 10, top + vh / 2, msg, C["pill_t"], "small")
        self.scrollbar(g, w, top, bottom, self.mtop, vh, max(self.mtotal, 1))
        self.draw_input(g, w, h, bottom)
        self.draw_bar(g, w, title, sub, 1, c, ("dots",))
        if not self.thumb_busy and not self.thumb_sched:
            self.thumb_sched = 1
            self.later(0.05, self.thumb_soon)

    def follow_hidden(self):
        """No selection band while following the newest message (as in
        WhatsApp, where nothing is selected until you move)."""
        return self.follow and self.screen == "conv"

    def draw_input(self, g, w, h, bottom):
        # repaint the wallpaper under the input bar (bubbles may reach into it)
        wl = self.wall
        if wl is not None:
            try:
                g.blit(wl, target=(0, bottom), source=((0, bottom), (w, h)))
            except:
                g.rectangle((0, bottom, w, h), fill=C["wall"])
        else:
            g.rectangle((0, bottom, w, h), fill=C["wall"])
        y = bottom
        if self.reply_to is not None:
            m = self.reply_to
            rrect(g, 4, y + 2, w - 48, y + REPLY_H, 10, C["input"])
            rrect(g, 9, y + 6, w - 53, y + REPLY_H - 3, 6, C["q_in"])
            g.rectangle((9, y + 6, 12, y + REPLY_H - 3), fill=C["green"])
            who = u"You"
            if not m.me:
                who = m.sender or (self.chat is not None and self.chat.name) or u""
            self.text(g, 17, y + 19, self.clip(who, w - 90, "smallb"), C["green"], "smallb",
                      "in")
            self.text(g, 17, y + 34, self.clip(self.snippet(m), w - 90, "small"), C["sub"],
                      "small", "in")
            g.line((w - 70, y + 10, w - 63, y + 17), outline=C["sub"], width=2)
            g.line((w - 63, y + 10, w - 70, y + 17), outline=C["sub"], width=2)
            y = y + REPLY_H
        py = h - INPUT_H + 4
        if self.screen == "conv" and self.msel >= len(self.msgs):
            rframe(g, 3, py - 1, w - 45, h - 3, 18, C["green"], C["input"])
        else:
            rrect(g, 4, py, w - 46, h - 4, 17, C["input"])
        icon(g, "emoji", 12, py + 9, C["sub"])
        hint = u"Message"
        col = C["sub"]
        has_text = self.chat is not None and self.chat.draft
        if has_text:
            hint = self.chat.draft
            col = C["text"]
        right = w - 46
        icon(g, "camera", right - 24, py + 9, C["sub"], C["input"])
        icon(g, "clip", right - 48, py + 9, C["sub"])
        self.text(g, 34, py + 23, self.clip(hint, right - 52 - 36, "text"), col, "text", "pan")
        cx = w - 22
        cy = py + 17
        g.ellipse((cx - 18, cy - 18, cx + 18, cy + 18), fill=C["green"])
        if has_text:
            icon(g, "send", cx - 7, cy - 8, C["fab_icon"])
        else:
            icon(g, "mic", cx - 8, cy - 8, C["fab_icon"])

    def snippet(self, m):
        if m.has("d"):
            return u"This message was deleted"
        t = m.text
        if m.kind != "t" and (not t or (t[:1] == u"[" and t[-1:] == u"]")):
            k = rwproto.KINDS.get(m.kind, u"Message")
            if m.kind == "a" and m.seconds():
                k = u"Voice message " + rwproto.mmss(m.seconds())
            return k
        return rwproto.one_line(t)

    def draw_bubble(self, g, m, w, y, selected):
        bw, bh, lines, meta, inline, thumb, name, x = m.lay
        if x["card"] == "sticker":
            self.draw_sticker(g, m, w, y, selected)
            return
        if m.me:
            bx = w - 10 - bw
            fill = C["out"]
            bg = "out"
            card = C["q_out"]
            mcol = C["out_meta"]
            lcol = C["link_out"]
        else:
            bx = 10
            fill = C["in"]
            bg = "in"
            card = C["q_in"]
            mcol = C["in_meta"]
            lcol = C["link_in"]
        rrect(g, bx, y, bx + bw, y + bh, 7, fill)
        if x.get("tail"):
            if m.me:
                g.rectangle((bx + bw - 7, y, bx + bw, y + 7), fill=fill)
                g.polygon([(bx + bw, y), (bx + bw + 7, y), (bx + bw, y + 8)], fill=fill)
            else:
                g.rectangle((bx, y, bx + 7, y + 7), fill=fill)
                g.polygon([(bx, y), (bx - 7, y), (bx, y + 8)], fill=fill)
        iw = bw - 2 * PAD
        cx = bx + PAD
        cy = y + PAD
        if thumb is not None and not name and not x["label"] and x["quote"] is None:
            cx = bx + 3
            cy = y + 3
        if x["label"]:
            self.draw_fwd(g, cx, cy + 1, mcol)
            self.text(g, cx + 14, cy + 10, x["label"], mcol, "small", bg)
            cy = cy + 14
        if name:
            self.text(g, cx, cy + 11, name, C["names"][hash_of(m.sender) % len(C["names"])],
                      "smallb", bg)
            cy = cy + NAME_H
        if x["quote"] is not None:
            qn, qt = x["quote"]
            rrect(g, cx, cy, cx + iw, cy + QUOTE_H, 5, card)
            qc = C["names"][hash_of(qn) % len(C["names"])]
            if not qn:
                qn = u"Message"
            if qn == u"You":
                qc = C["green"]
            g.rectangle((cx, cy + 1, cx + 3, cy + QUOTE_H - 1), fill=qc)
            self.text(g, cx + 9, cy + 15, self.clip(qn, iw - 14, "smallb"), qc, "smallb", bg)
            self.text(g, cx + 9, cy + 30, self.clip(qt, iw - 14, "small"), C["sub"], "small",
                      bg)
            cy = cy + QUOTE_H + 4
        if thumb is not None:
            self.draw_thumb(g, m, cx, cy, thumb, x)
            if x["overlay"]:
                self.draw_overlay_meta(g, m, cx + thumb[0], cy + thumb[1], meta)
            cy = cy + thumb[1] + 4
            cx = bx + PAD
        if x.get("card_h"):
            self.draw_card(g, m, cx, cy, iw, x, card, bg)
            cy = cy + x["card_h"] + 4
        if m.prog >= 0:
            rrect(g, cx, cy + 4, cx + iw, cy + 7, 1, card)
            g.rectangle((cx, cy + 4, cx + iw * m.prog / 100, cy + 7), fill=C["green"])
            self.text(g, cx, cy + 14, u"Sending %d%%" % m.prog, mcol, "small", bg)
            cy = cy + 14
        tcol = C["text"]
        if m.has("d"):
            tcol = C["sub"]
        lh = self.lh()
        for ln in lines:
            if x["link"] and (ln.find(u"http") >= 0 or ln.find(u"www.") >= 0):
                self.draw_link_line(g, cx, cy + lh - 5, ln, tcol, lcol, bg)
            else:
                self.text(g, cx, cy + lh - 5, ln, tcol, "text", bg)
            cy = cy + lh
        if not x["overlay"]:
            my = y + bh - 5
            mx = bx + bw - PAD - x["mw"]
            self.text(g, mx, my, meta, mcol, "small", bg)
            tx = mx + self.tw(meta, "small") + 3
            if m.has("s"):
                star(g, tx, my - 9, mcol)
                tx = tx + 12
            if m.me:
                ticks(g, tx, my, m.status, mcol, C["read"])
        if x["chips"]:
            self.draw_rchips(g, m, x["chips"], bx, bw, y + bh - 3)

    def draw_fwd(self, g, x, y, col):
        g.line((x, y + 9, x + 2, y + 5, x + 6, y + 3, x + 10, y + 3), outline=col)
        g.line((x + 7, y, x + 10, y + 3, x + 7, y + 6), outline=col)

    def draw_overlay_meta(self, g, m, rx, by, meta):
        tw = self.tw(meta, "small")
        extra = 0
        if m.me:
            extra = 16
        x = rx - tw - extra - 10
        rrect(g, x - 3, by - 17, rx - 3, by - 3, 7, 0x1A1F22)
        g.text((x + 1, by - 6), meta, fill=0xFFFFFF, font=font("small"))
        if m.me:
            ticks(g, x + tw + 4, by - 6, m.status, 0xFFFFFF, C["read"])

    def draw_link_line(self, g, x, y, ln, col, lcol, bg):
        for word in ln.split(u" "):
            c = col
            link = word.find(u"http") == 0 or word.find(u"www.") == 0
            if link:
                c = lcol
            self.text(g, x, y, word, c, "text", bg)
            ww = self.tw(word, "text")
            if link:
                g.line((x, y + 2, x + ww, y + 2), outline=lcol)
            x = x + ww + self.tw(u" ", "text")

    def draw_rchips(self, g, m, chips, bx, bw, y):
        total = 0
        for t, cw in chips:
            total = total + cw + 3
        if m.me:
            x = bx + bw - 8 - total
        else:
            x = bx + 8
        for t, cw in chips:
            rrect(g, x - 2, y - 2, x + cw + 2, y + CHIP_H + 2, 10, C["wall"])
            rrect(g, x, y, x + cw, y + CHIP_H, 9, C["pan"])
            self.text(g, x + 6, y + 14, t, C["text"], "small", "pan")
            x = x + cw + 3

    def draw_thumb(self, g, m, x, y, thumb, lay):
        img = self.thumbs.get(m.id)
        tw, th = thumb
        if img is not None:
            g.blit(img, target=(x, y))
        else:
            rrect(g, x, y, x + tw, y + th, 5, C["q_in"])
            lab = u"Photo"
            if m.kind == "v":
                lab = u"Video"
            if self.thumb_fail.get(m.id) or not self.cfg_dl():
                lab = lab + u" (Select to view)"
            ly = y + th / 2 + 5
            if m.kind == "v":
                ly = y + th / 2 + 24
            self.text(g, x + (tw - self.tw(lab, "small")) / 2, ly, lab, C["sub"], "small")
        if m.kind == "v":
            cx = x + tw / 2
            cy = y + th / 2
            if img is None:
                cy = y + th / 2 - 12
            g.ellipse((cx - 17, cy - 17, cx + 17, cy + 17), fill=0x1A1F22)
            play_icon(g, cx + 2, cy, 8, 0xFFFFFF)
            s = m.seconds()
            if s:
                d = rwproto.mmss(s)
                dw = self.tw(d, "small") + 10
                rrect(g, x + 4, y + th - 20, x + 4 + dw, y + th - 4, 7, 0x1A1F22)
                g.text((x + 9, y + th - 8), d, fill=0xFFFFFF, font=font("small"))

    def draw_card(self, g, m, x, y, iw, lay, card, bg):
        kind = lay["card"]
        if kind == "voice":
            pl = self.player
            playing = pl is not None and pl["id"] == m.id
            frac = 0.0
            secs = m.seconds()
            label = rwproto.mmss(secs)
            if playing:
                dur = pl.get("dur") or secs
                if dur:
                    frac = min(pl.get("pos", 0) / float(dur), 1.0)
                label = rwproto.mmss(pl.get("pos", 0)) + u" / " + rwproto.mmss(dur)
            elif self.dl_busy.has_key(m.id):
                label = u"Loading..."
            cy = y + 14
            col = C["sub"]
            if playing and pl.get("on"):
                pause_icon(g, x + 10, cy, 6, col)
            else:
                play_icon(g, x + 10, cy, 8, col)
            bx1 = x + 26
            bx2 = x + iw - 4
            # a waveform of little bars, filled up to the position
            n = (bx2 - bx1) / 4
            j = 0
            while j < n:
                hgt = 3 + (hash_of(m.id + str(j)) % 9)
                bxj = bx1 + j * 4
                c = C["sub"]
                if j < int(n * frac) or (playing and j == 0):
                    c = C["read"]
                g.rectangle((bxj, cy - hgt / 2, bxj + 2, cy + hgt / 2 + 1), fill=c)
                j = j + 1
            kx = bx1 + int((bx2 - bx1) * frac)
            g.ellipse((kx - 5, cy - 5, kx + 5, cy + 5), fill=C["read"])
            self.text(g, bx1, y + 34, label, C["sub"], "small", bg)
        elif kind == "doc":
            name, size = m.document()
            if not name:
                name = u"Document"
            rrect(g, x, y, x + iw, y + lay["card_h"], 6, card)
            lab, col = badge_of(name)
            g.rectangle((x + 6, y + 5, x + 30, y + 37), fill=col)
            g.polygon([(x + 22, y + 5), (x + 30, y + 5), (x + 30, y + 13)], fill=card)
            lw = self.tw(lab, "smallb")
            if lw > 24:
                lab = lab[:3]
                lw = self.tw(lab, "smallb")
            g.text((x + 18 - lw / 2, y + 30), lab, fill=0xFFFFFF, font=font("smallb"))
            self.text(g, x + 36, y + 18, self.clip(name, iw - 42, "smallb"), C["text"], "smallb",
                      bg)
            sub = lab
            if size:
                sub = lab + u" " + DOT + u" " + rwproto.human_size(size)
            self.text(g, x + 36, y + 34, self.clip(sub, iw - 42, "small"), C["sub"], "small", bg)
        elif kind == "loc":
            lat, lon, label = m.location()
            rrect(g, x, y, x + iw, y + lay["card_h"], 6, card)
            g.ellipse((x + 8, y + 10, x + 20, y + 22), fill=C["red"])
            g.polygon([(x + 10, y + 19), (x + 18, y + 19), (x + 14, y + 27)], fill=C["red"])
            g.ellipse((x + 12, y + 14, x + 16, y + 18), fill=0xFFFFFF)
            if not label:
                label = u"Location"
            self.text(g, x + 28, y + 17, self.clip(label, iw - 32, "smallb"), C["text"], "smallb",
                      bg)
            self.text(g, x + 28, y + 33, self.clip(lat + u", " + lon, iw - 32, "small"),
                      C["sub"], "small", bg)
        elif kind == "contact":
            cname, num = m.contact()
            rrect(g, x, y, x + iw, y + lay["card_h"], 6, card)
            fake = rwproto.Chat([rwproto.to_b(num), rwproto.to_b(cname), "0", "0", "", "0"])
            self.av_under = card
            self.draw_avatar(g, x + 5, y + 5, 30, fake)
            self.text(g, x + 42, y + 17, self.clip(cname or u"Contact", iw - 46, "smallb"),
                      C["text"], "smallb", bg)
            self.text(g, x + 42, y + 33, self.clip(num, iw - 46, "small"), C["sub"], "small", bg)
        elif kind == "poll":
            icon(g, "info", x, y, C["green"])
            self.text(g, x + 22, y + 13, u"Poll (read only)", C["sub"], "smallb", bg)

    def draw_sticker(self, g, m, w, y, selected):
        bw, bh, lines, meta, inline, sz, name, x = m.lay
        if m.me:
            sx = w - 12 - sz[0]
        else:
            sx = 12
        img = self.thumbs.get(m.id)
        if img is not None:
            g.blit(img, target=(sx, y))
        else:
            rrect(g, sx, y, sx + sz[0], y + sz[1], 12, C["pan"])
            k = rwemoji.first_index(m.text)
            if k < 0 or not rwemoji.big(g, sx + sz[0] / 2 - 12, y + sz[1] / 2 - 18, k):
                lab = u"Sticker"
                self.text(g, sx + (sz[0] - self.tw(lab, "small")) / 2, y + sz[1] / 2 + 4, lab,
                          C["sub"], "small", "pan")
        mw = self.tw(meta, "small") + 10
        if m.me:
            mw = mw + 16
        mx = sx + sz[0] - mw
        rrect(g, mx, y + sz[1] + 2, mx + mw, y + sz[1] + 17, 7, C["pill"])
        self.text(g, mx + 5, y + sz[1] + 14, meta, C["pill_t"], "small")
        if m.me:
            ticks(g, mx + mw - 17, y + sz[1] + 14, m.status, C["pill_t"], C["read"])
        if x["chips"]:
            self.draw_rchips(g, m, x["chips"], sx, sz[0], y + bh - 3)

    # ------------------------------------------------------------ action popup

    def draw_msgmenu(self, g, w, h):
        mm = self.mm
        if mm is None:
            return
        items = mm["items"]
        rh = 30
        maxrows = (h - HEAD - 20 - STRIP - 24) / rh
        n = len(items)
        rows = min(n, maxrows)
        ph = rows * rh + 8
        top = h - ph - 6
        # the reaction pill floats above the menu, like WhatsApp's
        strip_w = len(self.QUICK) * (STRIP + 4) + 28
        sx = (w - strip_w) / 2
        sy = top - STRIP - 14
        rrect(g, sx - 6, sy - 5, sx + strip_w + 4, sy + STRIP + 5, 18, C["pan"])
        i = 0
        for cp in self.QUICK:
            x = sx + i * (STRIP + 4)
            if mm["sel"] == 0 and mm["ei"] == i:
                rrect(g, x - 2, sy - 2, x + STRIP + 2, sy + STRIP + 2, 8, C["pan_sel"])
                g.rectangle((x + 2, sy + STRIP + 1, x + STRIP - 2, sy + STRIP + 2),
                            fill=C["green"])
            k = rwemoji.index_of(cp)
            if not rwemoji.big(g, x + 2, sy + 2, k):
                self.text(g, x + 8, sy + 20, u"?", C["text"], "title", "pan")
            i = i + 1
        x = sx + i * (STRIP + 4)
        if mm["sel"] == 0 and mm["ei"] == i:
            rrect(g, x - 2, sy - 2, x + 26, sy + STRIP + 2, 8, C["pan_sel"])
        g.ellipse((x + 1, sy + 3, x + 23, sy + 25), fill=C["chip_line"])
        g.line((x + 12, sy + 8, x + 12, sy + 20), outline=C["text"], width=2)
        g.line((x + 6, sy + 14, x + 18, sy + 14), outline=C["text"], width=2)
        # the action list
        rrect(g, 8, top, w - 8, top + ph, 10, C["pan"])
        first = mm.get("top", 0)
        sel = mm["sel"] - 1
        if sel >= 0:
            if sel < first:
                first = sel
            if sel >= first + rows:
                first = sel - rows + 1
        mm["top"] = first
        y = top + 4
        j = first
        while j < n and j < first + rows:
            lab = items[j][0]
            if j == sel:
                g.rectangle((8, y, w - 8, y + rh), fill=C["pan_sel"])
            self.text(g, 22, y + 20, lab, C["text"], "text", "pan")
            y = y + rh
            j = j + 1
        self.scrollbar(g, w - 10, top + 4, top + 4 + rows * rh, first, rows, n)

    # ------------------------------------------------------------ emoji grid

    CELL = 30

    def grid_cols(self, w):
        return max((w - 8) / self.CELL, 1)

    def draw_grid(self, g, w, h):
        gr = self.grid
        g.clear(C["pan"])
        self.draw_bar(g, w, gr["title"], u"Arrows to move, Select to pick", 1, None, ())
        cells = gr["cells"]
        cols = self.grid_cols(w)
        top = HEAD + 6
        rows = (h - top - 22) / self.CELL
        if rows < 1:
            rows = 1
        r = gr["sel"] / cols
        if r < gr["top"]:
            gr["top"] = r
        if r >= gr["top"] + rows:
            gr["top"] = r - rows + 1
        x0 = (w - cols * self.CELL) / 2
        i = gr["top"] * cols
        end = min(len(cells), (gr["top"] + rows) * cols)
        while i < end:
            cx = x0 + (i % cols) * self.CELL
            cy = top + (i / cols - gr["top"]) * self.CELL
            if i == gr["sel"]:
                rrect(g, cx, cy, cx + self.CELL, cy + self.CELL, 7, C["green"])
                g.rectangle((cx + 2, cy + 2, cx + self.CELL - 2, cy + self.CELL - 2),
                            fill=C["pan"])
            k = cells[i]
            if k < 0:
                g.ellipse((cx + 4, cy + 4, cx + 26, cy + 26), fill=C["chip_line"])
                g.line((cx + 10, cy + 10, cx + 20, cy + 20), outline=C["text"], width=2)
                g.line((cx + 20, cy + 10, cx + 10, cy + 20), outline=C["text"], width=2)
            elif not rwemoji.big(g, cx + 3, cy + 3, k):
                self.text(g, cx + 10, cy + 20, u"?", C["text"], "title", "pan")
            i = i + 1
        total_rows = (len(cells) + cols - 1) / cols
        self.scrollbar(g, w, top, top + rows * self.CELL, gr["top"], rows, total_rows)
        lab = gr.get("hint") or u""
        if cells and cells[gr["sel"]] < 0:
            lab = u"Remove my reaction"
        self.text(g, 8, h - 6, self.clip(lab, w - 16, "small"), C["sub"], "small", "pan")

    # ------------------------------------------------------------ list screens
    # self.lst = {"title", "sub", "rows": [row dict], "sel", "top", "head", "empty",
    #             "nav": bottom tab index for Updates/Calls, "note": text line}
    # row: "t" title, "s" sub, "r" right tag, "rt" right text, "av" chat-like or None,
    #      "icon" icon name, "name" (file name for badges), "ring" status ring

    def draw_list(self, g, w, h):
        L = self.lst
        g.clear(C["bg"])
        nav = L.get("nav")
        bottom = h
        if nav is not None:
            self.draw_topbar(g, w, L["title"])
            top = TOP + 4
            bottom = h - NAV_H
        else:
            self.draw_bar(g, w, L["title"], L.get("sub") or self.conn_sub(), 1, None, ("dots",))
            top = HEAD
        hd = L.get("head")
        if hd is not None:
            top = self.draw_info_head(g, w, top, hd)
        note = L.get("note")
        if note:
            for ln in rwemoji.wrap(self.buf, note, w - 28, "small", 5):
                self.text(g, 14, top + 14, ln, C["sub"], "small")
                top = top + 15
            top = top + 8
        sec = L.get("section")
        if sec:
            self.text(g, 14, top + 16, sec, C["text"], "name")
            top = top + 24
        rows = L["rows"]
        vis = (bottom - top) / LROW
        if vis < 1:
            vis = 1
        if L["sel"] >= len(rows):
            L["sel"] = len(rows) - 1
        if L["sel"] < 0:
            L["sel"] = 0
        if L["sel"] < L["top"]:
            L["top"] = L["sel"]
        if L["sel"] >= L["top"] + vis:
            L["top"] = L["sel"] - vis + 1
        if not rows:
            msg = L.get("empty")
            if msg is None:
                msg = u"Nothing here"
            if L.get("busy"):
                msg = u"Loading..."
            if msg:
                self.text(g, (w - self.tw(msg, "text")) / 2, top + 40, msg, C["sub"], "text")
        i = L["top"]
        y = top
        while i < len(rows) and y < bottom:
            self.draw_list_row(g, w, y, rows[i], i == L["sel"])
            y = y + LROW
            i = i + 1
        self.scrollbar(g, w, top, bottom, L["top"], vis, len(rows))
        if nav is not None:
            self.draw_nav(g, w, h)

    def draw_list_row(self, g, w, y, r, selected):
        bg = "bg"
        if selected:
            g.rectangle((0, y, w, y + LROW), fill=C["pan"])
            bg = "pan"
        self.av_under = C[bg]
        x = 14
        av = r.get("av")
        ic = r.get("icon")
        if av is not None:
            if r.get("ring"):
                g.ellipse((7, y + 4, 45, y + 42), outline=C["green"], width=2)
            self.draw_avatar(g, 10, y + 7, 32, av)
            x = 54
        elif ic is not None:
            if ic == "file":
                lab, col = badge_of(r.get("name") or u"")
                g.polygon([(14, y + 10), (26, y + 10), (32, y + 16), (32, y + 36), (14, y + 36)],
                          fill=col)
            else:
                icon(g, ic, 16, y + 14, C["sub"], C[bg])
            x = 54
        right = w - 12
        rt = r.get("rt")
        if rt:
            tw = self.tw(rt, "small")
            self.text(g, right - tw, y + 18, rt, C["sub"], "small", bg)
            right = right - tw - 6
        tag = r.get("r")
        if tag:
            tw = self.tw(tag, "small") + 10
            rrect(g, right - tw, y + 14, right, y + 30, 8, C["chip_sel"])
            self.text(g, right - tw + 5, y + 26, tag, C["chip_sel_t"], "small", bg)
            right = right - tw - 6
        sub = r.get("s")
        if sub:
            self.text(g, x, y + 19, self.clip(r["t"], right - x, "name"), C["text"], "name", bg)
            sx = x
            if r.get("in_call"):
                icon(g, "call_in", x, y + 26, C["red"])
                sx = x + 20
            self.text(g, sx, y + 36, self.clip(sub, right - sx, "small"), C["sub"], "small", bg)
        else:
            self.text(g, x, y + 28, self.clip(r["t"], right - x, "name"), C["text"], "name", bg)
        if not selected:
            g.line((x, y + LROW - 1, w, y + LROW - 1), outline=C["line"])

    # older callers
    def draw_icon(self, g, x, y, ic, name):
        icon(g, ic, x, y, C["sub"], C["bg"])

    def draw_info_head(self, g, w, top, hd):
        """Profile block: a big round photo, the name and details centred."""
        s = 64
        y = top + 10
        self.av_under = C["bg"]
        self.draw_avatar(g, (w - s) / 2, y, s, hd["av"], hd.get("photo"))
        y = y + s + 20
        nm = self.clip(hd["name"], w - 20, "title")
        self.text(g, (w - self.tw(nm, "title")) / 2, y, nm, C["text"], "title")
        y = y + 4
        for ln in hd.get("lines", [])[:2]:
            ln = self.clip(ln, w - 20, "small")
            self.text(g, (w - self.tw(ln, "small")) / 2, y + 14, ln, C["sub"], "small")
            y = y + 15
        y = y + 6
        g.rectangle((0, y, w, y + 4), fill=C["line"])
        y = y + 4
        about = hd.get("about")
        if about:
            for ln in rwemoji.wrap(self.buf, about, w - 28, "small", 3):
                self.text(g, 14, y + 15, ln, C["text"], "small")
                y = y + 15
            y = y + 6
            g.rectangle((0, y, w, y + 4), fill=C["line"])
            y = y + 4
        sec = hd.get("section")
        if sec:
            self.text(g, 14, y + 17, sec, C["sub"], "small")
            y = y + 22
        return y

    # ------------------------------------------------------------ recorder, camera, viewer

    def draw_rec(self, g, w, h):
        self.draw_wall(g, w, h)
        title = u"Voice message"
        if self.chat is not None:
            title = self.chat.name
        self.draw_bar(g, w, title, u"Recording...", 1, self.chat, ())
        r = self.rec or {}
        secs = int(r.get("secs", 0))
        cy = HEAD + (h - HEAD) / 2 - 30
        rad = 34
        if secs % 2:
            rad = 37
        g.ellipse((w / 2 - rad - 8, cy - rad - 8, w / 2 + rad + 8, cy + rad + 8), fill=C["pan"])
        g.ellipse((w / 2 - rad, cy - rad, w / 2 + rad, cy + rad), fill=C["red"])
        icon(g, "mic", w / 2 - 8, cy - 8, 0xFFFFFF)
        t = rwproto.mmss(secs)
        self.text(g, (w - self.tw(t, "big")) / 2, cy + rad + 44, t, C["text"], "big")
        py = h - INPUT_H + 4
        rrect(g, 4, py, w - 46, h - 4, 17, C["input"])
        g.ellipse((14, py + 12, 24, py + 22), fill=C["red"])
        self.text(g, 32, py + 23, u"Select: send   Back: cancel", C["sub"], "small", "pan")
        g.ellipse((w - 40, py - 1, w - 4, py + 35), fill=C["green"])
        icon(g, "send", w - 30, py + 9, C["fab_icon"])

    def draw_cam(self, g, w, h):
        g.clear(0)
        fr = self.cam and self.cam.get("frame")
        if fr is not None:
            fw, fh = fr.size
            g.blit(fr, target=((w - fw) / 2, (h - fh) / 2 - 10))
        else:
            msg = u"Starting the camera..."
            if self.cam and self.cam.get("err"):
                msg = self.cam["err"]
            g.text(((w - self.tw(msg, "text")) / 2, h / 2), msg, fill=0xFFFFFF, font=font("text"))
        g.ellipse((w / 2 - 22, h - 54, w / 2 + 22, h - 10), outline=0xFFFFFF, width=3)
        g.ellipse((w / 2 - 16, h - 48, w / 2 + 16, h - 16), fill=0xFFFFFF)
        g.text((6, h - 6), u"Select: photo", fill=0xFFFFFF, font=font("small"))
        bw = self.tw(u"Back", "small")
        g.text((w - 6 - bw, h - 6), u"Back", fill=0xFFFFFF, font=font("small"))

    def draw_view(self, g, w, h):
        g.clear(0)
        v = self.viewer or {}
        img = v.get("img")
        if img is not None:
            iw, ih = img.size
            g.blit(img, target=((w - iw) / 2, (h - ih) / 2))
        else:
            msg = v.get("msg") or u"Loading picture..."
            g.text(((w - self.tw(msg, "text")) / 2, h / 2), msg, fill=0xFFFFFF, font=font("text"))
        cap = v.get("caption")
        if cap:
            g.rectangle((0, h - 40, w, h - 20), fill=0)
            g.text((6, h - 25), self.clip(cap, w - 12, "small"), fill=0xFFFFFF, font=font("small"))
        g.text((6, h - 6), u"Options", fill=0xFFFFFF, font=font("small"))
        bw = self.tw(u"Back", "small")
        g.text((w - 6 - bw, h - 6), u"Back", fill=0xFFFFFF, font=font("small"))

    def draw_story(self, g, w, h):
        st = self.story
        items = st["items"]
        it = None
        if 0 <= st["i"] < len(items):
            it = items[st["i"]]
        col = AVATAR[hash_of(st["jid"] + str(st["i"])) % len(AVATAR)]
        if it is not None and it[2] in ("i", "v"):
            col = 0
        g.clear(col)
        n = max(len(items), 1)
        sw = (w - 8 - (n - 1) * 3) / n
        i = 0
        while i < n:
            x = 4 + i * (sw + 3)
            c = 0x8A8A8A
            if i <= st["i"]:
                c = 0xFFFFFF
            g.rectangle((x, 4, x + sw, 6), fill=c)
            i = i + 1
        when = u""
        if it is not None:
            when = rwproto.short_time(it[1], int(time.time()), self.off)
        g.text((8, 24), self.clip(st["name"], w - 70, "name"), fill=0xFFFFFF, font=font("name"))
        g.text((w - 8 - self.tw(when, "small"), 24), when, fill=0xFFFFFF, font=font("small"))
        if it is None:
            g.text((10, h / 2), u"No status updates", fill=0xFFFFFF, font=font("text"))
            return
        img = st.get("img")
        if it[2] in ("i", "v") and img is not None:
            iw, ih = img.size
            g.blit(img, target=((w - iw) / 2, (h - ih) / 2))
            if it[2] == "v":
                g.ellipse((w / 2 - 20, h / 2 - 20, w / 2 + 20, h / 2 + 20), fill=0x1A1F22)
                play_icon(g, w / 2 + 2, h / 2, 10, 0xFFFFFF)
        elif it[2] in ("i", "v"):
            lab = u"Loading..."
            if st.get("fail"):
                lab = u"No preview"
            g.text(((w - self.tw(lab, "text")) / 2, h / 2), lab, fill=0xFFFFFF, font=font("text"))
        t = it[3]
        if t and not (t[:1] == u"[" and t[-1:] == u"]"):
            f = "text"
            if it[2] == "t":
                f = "head"
            # status text: emoji as '?' free text only (no sheet for this background)
            plain = u""
            for ch in t:
                if ord(ch) < 0xE000 or ord(ch) > 0xE1FF:
                    plain = plain + ch
            lines = rwemoji.wrap(self.buf, plain.strip(), w - 24, f, 8)
            lh = 20
            if f == "head":
                lh = 26
            y = h / 2 - len(lines) * lh / 2 + lh
            if it[2] != "t":
                y = h - 30 - len(lines) * lh + lh
                g.rectangle((0, y - lh, w, y + (len(lines) - 1) * lh + 8), fill=0)
            for ln in lines:
                g.text(((w - self.tw(ln, f)) / 2, y), ln, fill=0xFFFFFF, font=font(f))
                y = y + lh
        hint = u"Left/right: previous/next"
        if it[2] == "v":
            hint = u"Select: play video"
        g.text((6, h - 6), hint, fill=0xDDDDDD, font=font("small"))

    # ------------------------------------------------------------ toasts

    def draw_toast(self, g, w, h):
        t = self.clip(rwproto.one_line(self.toast), w - 32, "small")
        tw = self.tw(t, "small")
        x = (w - tw) / 2 - 10
        y = h - 60
        rrect(g, x, y, x + tw + 20, y + 24, 12, C["pan"])
        self.text(g, x + 10, y + 16, t, C["text"], "small", "pan")

    def draw_banner(self, g, w, h):
        c, t = self.banner
        rrect(g, 4, 4, w - 4, 52, 12, C["pan"])
        self.av_under = C["pan"]
        self.draw_avatar(g, 10, 11, 34, c)
        self.text(g, 52, 24, self.clip(c.name, w - 62, "smallb"), C["text"], "smallb", "pan")
        self.text(g, 52, 42, self.clip(t, w - 62, "small"), C["sub"], "small", "pan")
