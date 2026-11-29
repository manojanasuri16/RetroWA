# RetroWA screens drawn on the Canvas (a mix-in of retrowa.App): chat list
# with tabs, conversation bubbles (quotes, reactions, media cards, voice
# notes, stickers), the message action menu, the emoji grid, list screens
# (search, contacts, chat/group info, settings, file picker, statuses), the
# recorder, camera, picture viewer and status viewer. Everything is drawn
# into one off-screen image (self.buf) and blitted to the Canvas.
# Python 2.2: no conditional expressions, sorted(), enumerate(); ASCII only.
import time

import rwproto
import rwemoji
from rwproto import to_u
from rwemoji import font, ELL

# ---------------------------------------------------------------- look

GREEN_DARK = 0x075E54     # header, toasts
GREEN = 0x25D366          # badges, unread time, online dot
TEAL = 0x128C7E
WHITE = 0xFFFFFF
INK = 0x111B21
GREY = 0x667781
GREY_LIGHT = 0xA6B0B6
LINE = 0xE9EDEF
SEL = 0xDDF2EC
CHAT_BG = 0xECE5DD
BUB_IN = 0xFFFFFF
BUB_OUT = 0xDCF8C6
BUB_EDGE = 0xC9C2B8
CARD_IN = 0xF0F2F5
CARD_OUT = 0xCDEBB6
TICK = 0x8696A0
TICK_READ = 0x34B7F1
RED = 0xD9433B
PILL = 0xD4EAF4
LINK = 0x027EB5
TAB_DIM = 0xA9D3CB
DARK = 0x101418
AVATAR = [0x00A884, 0x53BDEB, 0xFF8A65, 0xA27BE8, 0xE86F9D, 0x5E9F4A, 0xD7A12A, 0x4F7DD8]
NAMES = [0xC0392B, 0x1F7A8C, 0x8E44AD, 0xD35400, 0x16A085, 0x2C6FBB, 0xB03A75]
DOT = unichr(0xB7)

HEADER = 32
TAB_H = 24
ROW = 48
PAD = 6
NAME_H = 15
META_H = 13
GAP = 4
DAY_H = 26
INPUT_H = 32
REPLY_H = 36
QUOTE_H = 36
CHIP_H = 18
LROW = 40
STRIP = 32

# file badges: extension -> (label, colour)
FILE_KINDS = {
    "pdf": (u"PDF", 0xD93025), "zip": (u"ZIP", 0x8A6D00), "rar": (u"RAR", 0x8A6D00),
    "7z": (u"7Z", 0x8A6D00), "apk": (u"APK", 0x2E7D32), "sis": (u"SIS", 0x2E7D32),
    "sisx": (u"SIS", 0x2E7D32), "jar": (u"JAR", 0x2E7D32), "doc": (u"DOC", 0x2F6FBF),
    "docx": (u"DOC", 0x2F6FBF), "xls": (u"XLS", 0x1E7B4F), "xlsx": (u"XLS", 0x1E7B4F),
    "csv": (u"CSV", 0x1E7B4F), "ppt": (u"PPT", 0xC05621), "pptx": (u"PPT", 0xC05621),
    "txt": (u"TXT", 0x607D8B), "mp3": (u"MP3", 0x7B4FB0), "mp4": (u"MP4", 0x7B4FB0),
    "3gp": (u"3GP", 0x7B4FB0), "amr": (u"AMR", 0x7B4FB0), "jpg": (u"JPG", 0x3B7FA8),
    "jpeg": (u"JPG", 0x3B7FA8), "png": (u"PNG", 0x3B7FA8), "gif": (u"GIF", 0x3B7FA8),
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
        return (to_u(e[:3].upper()), 0x607D8B)
    return (u"FILE", 0x607D8B)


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


def star(g, x, y, col):
    """A small star, 9 px wide, top-left at (x, y)."""
    g.polygon([(x + 4, y), (x + 5, y + 3), (x + 9, y + 3), (x + 6, y + 5), (x + 7, y + 9),
               (x + 4, y + 7), (x + 1, y + 9), (x + 2, y + 5), (x, y + 3), (x + 3, y + 3)],
              fill=col)


def play_icon(g, cx, cy, r, col):
    g.polygon([(cx - r / 2, cy - r), (cx - r / 2, cy + r), (cx + r, cy)], fill=col)


def pause_icon(g, cx, cy, r, col):
    g.rectangle((cx - r, cy - r, cx - r / 3, cy + r), fill=col)
    g.rectangle((cx + r / 3, cy - r, cx + r, cy + r), fill=col)


def pin_icon(g, x, y, col):
    """Map pin, 12x16 at (x, y)."""
    g.ellipse((x, y, x + 12, y + 12), fill=col)
    g.polygon([(x + 2, y + 9), (x + 10, y + 9), (x + 6, y + 16)], fill=col)
    g.ellipse((x + 4, y + 4, x + 8, y + 8), fill=WHITE)


def mic_icon(g, cx, cy, col):
    g.ellipse((cx - 3, cy - 7, cx + 3, cy + 3), fill=col)
    g.rectangle((cx - 3, cy - 4, cx + 3, cy), fill=col)
    g.line((cx - 5, cy, cx - 5, cy + 1, cx, cy + 5, cx + 5, cy + 1, cx + 5, cy), outline=col)
    g.line((cx, cy + 5, cx, cy + 8), outline=col)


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

    def text(self, g, x, y, t, fill, f, bg="w"):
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

    def draw_header(self, g, w, title, sub, back=0):
        g.rectangle((0, 0, w, HEADER), fill=GREEN_DARK)
        dot = GREEN
        if self.lost or self.net_err:
            dot = RED
        g.ellipse((w - 14, 12, w - 6, 20), fill=dot)
        x = 8
        if back:
            g.line((12, 16, 18, 10), outline=WHITE, width=2)
            g.line((12, 16, 18, 22), outline=WHITE, width=2)
            x = 26
        if sub:
            self.text(g, x, 15, self.clip(title, w - x - 20, "name"), WHITE, "name", "h")
            self.text(g, x, 28, self.clip(sub, w - x - 20, "small"), 0xD0E8E2, "small", "h")
        else:
            self.text(g, x, 22, self.clip(title, w - x - 20, "title"), WHITE, "title", "h")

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
        g.rectangle((w - 3, by, w, by + bh), fill=GREY_LIGHT)

    # ------------------------------------------------------------ setup / link

    def draw_setup(self, g, w, h):
        g.clear(WHITE)
        self.draw_header(g, w, u"RetroWA setup", u"")
        y = HEADER + 26
        self.text(g, 10, y, u"Relay address", GREY, "small")
        self.text(g, 10, y + 18, self.clip(to_u(self.cfg["url"] or "not set"), w - 20, "text"),
                  INK, "text")
        y = y + 46
        tok = u"not set"
        if self.cfg["tok"]:
            tok = u"*" * min(len(self.cfg["tok"]), 12)
        self.text(g, 10, y, u"Token", GREY, "small")
        self.text(g, 10, y + 18, tok, INK, "text")
        y = y + 46
        if self.state == "token":
            self.text(g, 10, y, u"The relay refused this token.", RED, "smallb")
            y = y + 18
        elif self.net_err:
            self.text(g, 10, y, self.clip(u"Last error: " + self.net_err, w - 20, "small"), RED,
                      "small")
            y = y + 18
        g.rectangle((10, y, w - 10, y + 30), fill=TEAL)
        self.text(g, 20, y + 20, u"Select: change settings", WHITE, "smallb")
        self.text(g, 10, y + 52, u"Options > Connect to start.", GREY, "small")
        self.text(g, 10, h - 10, u"RetroWA " + self.version, GREY, "small")

    def draw_link(self, g, w, h):
        g.clear(WHITE)
        st = self.state
        if self.pair_code:
            self.draw_header(g, w, u"Link with phone number", u"")
            y = HEADER + 24
            for ln in [u"On your main phone open WhatsApp >", u"Linked devices > Link a device >",
                       u"Link with phone number instead,", u"then enter this code:"]:
                self.text(g, 10, y, ln, INK, "small")
                y = y + 16
            code = to_u(self.pair_code)
            if len(code) == 8:
                code = code[:4] + u"-" + code[4:]
            cw = self.tw(code, "big")
            g.rectangle((8, y + 12, w - 8, y + 64), fill=0xF0F2F5)
            self.text(g, (w - cw) / 2, y + 50, code, GREEN_DARK, "big")
            self.text(g, 10, y + 92, u"The code expires after a few minutes.", GREY, "small")
        elif st == "qr" and self.qr is not None:
            qw, qh = self.qr.size
            g.blit(self.qr, target=((w - qw) / 2, 0))
            y = qh + 16
            self.text(g, 8, y, u"Scan with WhatsApp > Linked devices >", INK, "small")
            self.text(g, 8, y + 16, u"Link a device", INK, "smallb")
            self.text(g, 8, y + 34, u"Select: link with phone number", TEAL, "small")
        else:
            self.draw_header(g, w, u"RetroWA", u"Linked device")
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
            y = HEADER + 50
            for ln in msg:
                self.text(g, 12, y, self.clip(ln, w - 24, "text"), INK, "text")
                y = y + 22
            self.text(g, 12, y + 10, u"Select: check again", GREY, "small")
        if self.busy:
            self.text(g, 8, h - 26, self.busy, TEAL, "small")
        self.text(g, 4, h - 6, u"Options", GREY, "smallb")
        ew = self.tw(u"Exit", "smallb")
        self.text(g, w - 4 - ew, h - 6, u"Exit", GREY, "smallb")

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
        if c.group:
            g.ellipse((x, y, x + s, y + s), fill=col)
            # two little people: the group marker
            u = s / 36.0
            hx = x + s / 2
            g.ellipse((hx - int(12 * u), y + int(9 * u), hx - int(3 * u), y + int(18 * u)),
                      fill=WHITE)
            g.ellipse((hx + int(3 * u), y + int(9 * u), hx + int(12 * u), y + int(18 * u)),
                      fill=WHITE)
            g.rectangle((hx - int(14 * u), y + int(20 * u), hx - int(1 * u), y + int(27 * u)),
                        fill=WHITE)
            g.rectangle((hx + int(1 * u), y + int(20 * u), hx + int(14 * u), y + int(27 * u)),
                        fill=WHITE)
        else:
            g.ellipse((x, y, x + s, y + s), fill=col)
            ini = initial_of(c.name)
            f = "name"
            if s >= 50:
                f = "head"
            iw = self.tw(ini, f)
            self.text(g, x + (s - iw) / 2, y + s / 2 + 6, ini, WHITE, f)

    # ------------------------------------------------------------ chat list

    def draw_tabs(self, g, w, y):
        g.rectangle((0, y, w, y + TAB_H), fill=GREEN_DARK)
        xs = []
        x = 0
        for key, label in self.TABS:
            tw = self.tw(label, "tab") + 10
            xs.append((x, tw, label))
            x = x + tw
        total = x
        off = 0
        if total > w:
            sx, sw, l = xs[self.tab]
            off = sx + sw / 2 - w / 2
            if off < 0:
                off = 0
            if off > total - w:
                off = total - w
        else:
            # spread the tabs over the full width
            extra = (w - total) / len(xs)
            n = []
            x = 0
            for sx, sw, l in xs:
                n.append((x, sw + extra, l))
                x = x + sw + extra
            xs = n
        i = 0
        for sx, sw, label in xs:
            x = sx - off
            col = TAB_DIM
            if i == self.tab:
                col = WHITE
                g.rectangle((x + 2, y + TAB_H - 3, x + sw - 2, y + TAB_H), fill=WHITE)
            lw = self.tw(label, "tab")
            self.text(g, x + (sw - lw) / 2, y + 16, label, col, "tab", "h")
            i = i + 1

    def draw_chats(self, g, w, h):
        g.clear(WHITE)
        sub = self.conn_sub()
        if not sub and self.me:
            sub = u"+" + to_u(self.me)
        self.draw_header(g, w, u"RetroWA", sub)
        self.draw_tabs(g, w, HEADER)
        top = HEADER + TAB_H
        if not self.chats:
            msg = self.TAB_EMPTY[self.tab]
            if self.chats_busy:
                msg = u"Loading chats..."
            self.text(g, (w - self.tw(msg, "text")) / 2, top + (h - top) / 2, msg, GREY, "text")
            return
        vis = (h - top) / ROW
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
        while i < len(self.chats) and i <= self.ctop + vis:
            self.cvis.append(i)
            self.draw_chat_row(g, w, top + (i - self.ctop) * ROW, self.chats[i], i == self.csel,
                               now)
            i = i + 1
        self.scrollbar(g, w, top, h, self.ctop, vis, len(self.chats))

    def draw_chat_row(self, g, w, y, c, selected, now):
        bg = "w"
        if selected:
            g.rectangle((0, y, w, y + ROW), fill=SEL)
            bg = "s"
        self.draw_avatar(g, 6, y + 6, 36, c)
        if c.has("o") and not c.group:
            ring = WHITE
            if selected:
                ring = SEL
            g.ellipse((31, y + 31, 43, y + 43), fill=ring)
            g.ellipse((33, y + 33, 41, y + 41), fill=GREEN)
        tcol = GREY
        if c.unread or c.has("u"):
            tcol = TEAL
        ts = rwproto.short_time(c.ts, now, self.off)
        tsw = self.tw(ts, "small")
        self.text(g, w - 8 - tsw, y + 19, ts, tcol, "small", bg)
        self.text(g, 50, y + 20, self.clip(c.name, w - 50 - tsw - 14, "name"), INK, "name", bg)
        right = w - 8
        if c.unread or c.has("u"):
            b = u""
            if c.unread:
                b = to_u(str(c.unread))
                if c.unread > 99:
                    b = u"99+"
            bw = self.tw(b, "smallb") + 10
            if bw < 19:
                bw = 19
            bcol = GREEN
            if c.has("m"):
                bcol = GREY_LIGHT
            g.ellipse((right - bw, y + 25, right, y + 42), fill=bcol)
            if b:
                self.text(g, right - bw + (bw - self.tw(b, "smallb")) / 2, y + 38, b, WHITE,
                          "smallb", bg)
            right = right - bw - 5
        if c.has("p"):
            self.draw_pin(g, right - 10, y + 27)
            right = right - 14
        if c.has("m"):
            self.draw_muted(g, right - 12, y + 27)
            right = right - 16
        room = right - 50 - 2
        tx = 50
        if self.is_typing(c.jid) or c.has("t"):
            self.text(g, tx, y + 39, self.clip(u"typing...", room, "small"), GREEN, "small", bg)
        elif c.draft:
            lab = u"Draft: "
            lw = self.tw(lab, "small")
            self.text(g, tx, y + 39, lab, RED, "small", bg)
            self.text(g, tx + lw, y + 39, self.clip(c.draft, room - lw, "small"), GREY, "small",
                      bg)
        else:
            self.text(g, tx, y + 39, self.clip(c.last, room, "small"), GREY, "small", bg)
        if not selected:
            g.line((50, y + ROW - 1, w, y + ROW - 1), outline=LINE)

    def draw_pin(self, g, x, y):
        g.polygon([(x + 3, y), (x + 9, y), (x + 8, y + 5), (x + 10, y + 7), (x + 2, y + 7),
                   (x + 4, y + 5)], fill=GREY_LIGHT)
        g.line((x + 6, y + 7, x + 6, y + 12), outline=GREY_LIGHT, width=2)

    def draw_muted_white(self, g, x, y):
        g.rectangle((x, y + 3, x + 3, y + 8), fill=WHITE)
        g.polygon([(x + 3, y + 3), (x + 7, y), (x + 7, y + 11), (x + 3, y + 8)], fill=WHITE)
        g.line((x, y, x + 11, y + 11), outline=WHITE, width=2)

    def draw_muted(self, g, x, y):
        g.rectangle((x, y + 3, x + 3, y + 8), fill=GREY_LIGHT)
        g.polygon([(x + 3, y + 3), (x + 7, y), (x + 7, y + 11), (x + 3, y + 8)], fill=GREY_LIGHT)
        g.line((x, y, x + 11, y + 11), outline=GREY_LIGHT, width=2)

    # ------------------------------------------------------------ conversation

    def conv_area(self, h):
        """(top, bottom) of the message area."""
        bottom = h - INPUT_H
        if self.reply_to is not None:
            bottom = bottom - REPLY_H
        return HEADER, bottom

    def layout(self, m, maxw, group):
        lh = self.lh()
        iw = maxw - 2 * PAD
        x = {"card": None, "label": u"", "chips": [], "quote": None, "link": u""}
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
            # stickers: no bubble, the picture (or a placeholder) and the time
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
            meta = u"edited " + meta
        mw = self.tw(meta, "small")
        if m.has("s"):
            mw = mw + 12
        if m.me:
            mw = mw + 18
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
            lw = self.tw(x["label"], "small") + 4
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
        bh = PAD
        if x["label"]:
            bh = bh + 14
        if name:
            bh = bh + NAME_H
        if x["quote"] is not None:
            bh = bh + QUOTE_H + 4
        if thumb is not None:
            bh = bh + thumb[1] + 4
        if x.get("card_h"):
            bh = bh + x["card_h"] + 4
        if m.prog >= 0:
            bh = bh + 14
        bh = bh + len(lines) * lh
        if not inline:
            bh = bh + META_H
        bh = bh + PAD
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
            chips.append((t, self.tw(t, "small") + 10))
        x["chips"] = chips

    def slot_h(self, m):
        """Height of a message on screen (the bubble plus its reaction chips)."""
        if m.lay[7]["chips"]:
            return m.lay[1] + CHIP_H - 4
        return m.lay[1]

    def layout_all(self, w):
        maxw = w * 4 / 5
        group = self.chat is not None and self.chat.group
        ys = []
        hs = []
        y = GAP
        lastday = None
        for m in self.msgs:
            if m.lay is None:
                self.layout(m, maxw, group)
            d = rwproto.day_of(m.ts, self.off)
            extra = 0
            if d != lastday:
                extra = DAY_H
                lastday = d
            ys.append(y + extra)
            sh = self.slot_h(m)
            hs.append(sh)
            y = y + extra + sh + GAP
        self.mys = ys
        self.mhs = hs
        self.mtotal = y

    def draw_ticks(self, g, x, y, status):
        """x, y: left end of the tick area at the text baseline."""
        if status == 0:
            g.ellipse((x + 2, y - 9, x + 11, y), outline=TICK)
            g.line((x + 6, y - 7, x + 6, y - 4, x + 9, y - 4), outline=TICK)
            return
        if status == 9:
            self.text(g, x + 4, y, u"!", RED, "smallb")
            return
        col = TICK
        if status >= 3:
            col = TICK_READ
        g.line((x, y - 4, x + 3, y - 1, x + 9, y - 8), outline=col, width=2)
        if status >= 2:
            g.line((x + 6, y - 1, x + 13, y - 8), outline=col, width=2)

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
                sub = u"group"
        return sub

    def draw_conv(self, g, w, h):
        g.clear(CHAT_BG)
        c = self.chat
        title = u"Chat"
        if c is not None:
            title = c.name
        sub = self.conv_sub()
        top, bottom = self.conv_area(h)
        vh = bottom - top
        self.layout_all(w)
        n = len(self.msgs)
        if n and self.msel >= n:
            self.msel = n - 1
        maxtop = self.mtotal - vh
        if maxtop < 0:
            maxtop = 0
        if self.follow and n:
            self.msel = n - 1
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
                    lw = self.tw(lab, "small") + 16
                    rrect(g, (w - lw) / 2, y - DAY_H + 4, (w + lw) / 2, y - 6, 6, PILL)
                    self.text(g, (w - lw) / 2 + 8, y - 10, lab, GREY, "small")
            bh = self.mhs[i]
            if y + bh > top and y < bottom:
                self.vis.append(i)
                self.draw_bubble(g, m, w, y, i == self.msel)
            i = i + 1
        if self.older_busy:
            rrect(g, w / 2 - 60, top + 6, w / 2 + 60, top + 24, 8, PILL)
            self.text(g, w / 2 - 50, top + 20, u"Loading older...", GREY, "small")
        elif not n:
            msg = u"No messages"
            if self.loading:
                msg = u"Loading..."
            self.text(g, (w - self.tw(msg, "text")) / 2, top + vh / 2, msg, GREY, "text")
        self.scrollbar(g, w, top, bottom, self.mtop, vh, max(self.mtotal, 1))
        self.draw_input(g, w, h, bottom)
        if not self.thumb_busy and not self.thumb_sched:
            self.thumb_sched = 1
            self.later(0.05, self.thumb_soon)
        self.draw_header(g, w, title, sub, 1)

    def draw_input(self, g, w, h, bottom):
        g.rectangle((0, bottom, w, h), fill=CHAT_BG)
        y = bottom
        if self.reply_to is not None:
            m = self.reply_to
            rrect(g, 4, y + 2, w - 4, y + REPLY_H - 2, 8, WHITE)
            g.rectangle((4, y + 4, 8, y + REPLY_H - 4), fill=TEAL)
            who = u"You"
            if not m.me:
                who = m.sender or (self.chat is not None and self.chat.name) or u""
            self.text(g, 14, y + 16, self.clip(u"Replying to " + who, w - 44, "smallb"), TEAL,
                      "smallb")
            self.text(g, 14, y + 30, self.clip(self.snippet(m), w - 44, "small"), GREY, "small")
            g.line((w - 22, y + 10, w - 14, y + 18), outline=GREY, width=2)
            g.line((w - 14, y + 10, w - 22, y + 18), outline=GREY, width=2)
            y = y + REPLY_H
        rrect(g, 4, y + 3, w - 38, h - 3, 12, WHITE)
        hint = u"Type a message"
        col = GREY_LIGHT
        if self.chat is not None and self.chat.draft:
            hint = self.chat.draft
            col = INK
        self.text(g, 14, h - 11, self.clip(hint, w - 60, "text"), col, "text")
        cx = w - 19
        cy = (y + h) / 2
        g.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=TEAL)
        mic_icon(g, cx, cy, WHITE)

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
            bx = w - 8 - bw
            fill = BUB_OUT
            bg = "o"
            card = CARD_OUT
        else:
            bx = 8
            fill = BUB_IN
            bg = "w"
            card = CARD_IN
        g.rectangle((bx + 1, y + 1, bx + bw + 1, y + bh + 1), fill=BUB_EDGE)
        rrect(g, bx, y, bx + bw, y + bh, 6, fill)
        if selected:
            g.rectangle((bx - 2, y - 2, bx + bw + 2, y + bh + 2), outline=TEAL, width=2)
        iw = bw - 2 * PAD
        cx = bx + PAD
        cy = y + PAD
        if x["label"]:
            self.text(g, cx, cy + 10, x["label"], GREY, "small", bg)
            cy = cy + 14
        if name:
            self.text(g, cx, cy + 11, name, NAMES[hash_of(m.sender) % len(NAMES)], "smallb", bg)
            cy = cy + NAME_H
        if x["quote"] is not None:
            qn, qt = x["quote"]
            g.rectangle((cx, cy, cx + iw, cy + QUOTE_H), fill=card)
            qc = NAMES[hash_of(qn) % len(NAMES)]
            if not qn:
                qn = u"Message"
            g.rectangle((cx, cy, cx + 3, cy + QUOTE_H), fill=qc)
            self.text(g, cx + 8, cy + 14, self.clip(qn, iw - 12, "smallb"), qc, "smallb", "w")
            self.text(g, cx + 8, cy + 30, self.clip(qt, iw - 12, "small"), GREY, "small", "w")
            cy = cy + QUOTE_H + 4
        if thumb is not None:
            self.draw_thumb(g, m, cx, cy, thumb, x)
            cy = cy + thumb[1] + 4
        if x.get("card_h"):
            self.draw_card(g, m, cx, cy, iw, x, card, bg)
            cy = cy + x["card_h"] + 4
        if m.prog >= 0:
            g.rectangle((cx, cy + 4, cx + iw, cy + 7), fill=0xBFD8C0)
            g.rectangle((cx, cy + 4, cx + iw * m.prog / 100, cy + 7), fill=TEAL)
            self.text(g, cx, cy + 14, u"Sending %d%%" % m.prog, GREY, "small", bg)
            cy = cy + 14
        tcol = INK
        if m.has("d") or (m.kind != "t" and m.kind not in "ivadlc" and not m.has("p")):
            tcol = GREY
        lh = self.lh()
        for ln in lines:
            if x["link"] and ln.find(u"http") >= 0 or x["link"] and ln.find(u"www.") >= 0:
                self.draw_link_line(g, cx, cy + lh - 5, ln, tcol, bg)
            else:
                self.text(g, cx, cy + lh - 5, ln, tcol, "text", bg)
            cy = cy + lh
        my = y + bh - 5
        mx = bx + bw - PAD - x["mw"]
        self.text(g, mx, my, meta, GREY, "small", bg)
        tx = mx + self.tw(meta, "small") + 3
        if m.has("s"):
            star(g, tx, my - 9, GREY)
            tx = tx + 12
        if m.me:
            self.draw_ticks(g, tx, my, m.status)
        if x["chips"]:
            self.draw_chips(g, m, x["chips"], bx, bw, y + bh - 4)

    def draw_link_line(self, g, x, y, ln, col, bg):
        for word in ln.split(u" "):
            c = col
            if word.find(u"http") == 0 or word.find(u"www.") == 0:
                c = LINK
            self.text(g, x, y, word, c, "text", bg)
            x = x + self.tw(word + u" ", "text")

    def draw_chips(self, g, m, chips, bx, bw, y):
        total = 0
        for t, cw in chips:
            total = total + cw + 3
        if m.me:
            x = bx + bw - 6 - total
        else:
            x = bx + 6
        for t, cw in chips:
            rrect(g, x - 1, y - 1, x + cw + 1, y + CHIP_H + 1, 8, BUB_EDGE)
            rrect(g, x, y, x + cw, y + CHIP_H, 8, WHITE)
            self.text(g, x + 5, y + 14, t, INK, "small", "w")
            x = x + cw + 3

    def draw_thumb(self, g, m, x, y, thumb, lay):
        img = self.thumbs.get(m.id)
        tw, th = thumb
        if img is not None:
            g.blit(img, target=(x, y))
        else:
            g.rectangle((x, y, x + tw, y + th), fill=0xD9DEE2)
            lab = u"Photo"
            if m.kind == "v":
                lab = u"Video"
            if self.thumb_fail.get(m.id) or not self.cfg_dl():
                lab = lab + u" (Select to view)"
            ly = y + th / 2 + 5
            if m.kind == "v":
                ly = y + th / 2 + 22
            self.text(g, x + (tw - self.tw(lab, "small")) / 2, ly, lab, GREY, "small")
        if m.kind == "v":
            cx = x + tw / 2
            cy = y + th / 2
            if img is None:
                cy = y + th / 2 - 14
            g.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), fill=0x404850)
            play_icon(g, cx + 2, cy, 8, WHITE)
            s = m.seconds()
            if s:
                d = rwproto.mmss(s)
                dw = self.tw(d, "small") + 8
                rrect(g, x + 4, y + th - 20, x + 4 + dw, y + th - 4, 6, 0x404850)
                self.text(g, x + 8, y + th - 8, d, WHITE, "small", "h")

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
            cx = x + 16
            cy = y + 16
            g.ellipse((cx - 15, cy - 15, cx + 15, cy + 15), fill=TEAL)
            if playing and pl.get("on"):
                pause_icon(g, cx, cy, 6, WHITE)
            else:
                play_icon(g, cx + 2, cy, 7, WHITE)
            bx1 = x + 38
            bx2 = x + iw - 4
            g.rectangle((bx1, cy - 1, bx2, cy + 2), fill=0xB8C4BC)
            kx = bx1 + int((bx2 - bx1) * frac)
            g.rectangle((bx1, cy - 1, kx, cy + 2), fill=TEAL)
            g.ellipse((kx - 5, cy - 5, kx + 5, cy + 5), fill=TEAL)
            self.text(g, bx1, y + 34, label, GREY, "small", bg)
            mic_icon(g, bx2 - 4, y + 28, GREY_LIGHT)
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
            self.text(g, x + 18 - lw / 2, y + 30, lab, WHITE, "smallb")
            self.text(g, x + 36, y + 18, self.clip(name, iw - 42, "smallb"), INK, "smallb")
            sub = lab
            if size:
                sub = lab + u" " + DOT + u" " + rwproto.human_size(size)
            self.text(g, x + 36, y + 34, self.clip(sub, iw - 42, "small"), GREY, "small")
        elif kind == "loc":
            lat, lon, label = m.location()
            rrect(g, x, y, x + iw, y + lay["card_h"], 6, card)
            pin_icon(g, x + 8, y + 10, RED)
            if not label:
                label = u"Location"
            self.text(g, x + 28, y + 17, self.clip(label, iw - 32, "smallb"), INK, "smallb")
            self.text(g, x + 28, y + 33, self.clip(lat + u", " + lon, iw - 32, "small"), GREY,
                      "small")
        elif kind == "contact":
            cname, num = m.contact()
            rrect(g, x, y, x + iw, y + lay["card_h"], 6, card)
            g.ellipse((x + 5, y + 5, x + 35, y + 35), fill=AVATAR[hash_of(num) % len(AVATAR)])
            ini = initial_of(cname)
            self.text(g, x + 20 - self.tw(ini, "name") / 2, y + 26, ini, WHITE, "name")
            self.text(g, x + 42, y + 17, self.clip(cname or u"Contact", iw - 46, "smallb"), INK,
                      "smallb")
            self.text(g, x + 42, y + 33, self.clip(num, iw - 46, "small"), GREY, "small")
        elif kind == "poll":
            rrect(g, x, y + 1, x + 40, y + 16, 4, TEAL)
            self.text(g, x + 6, y + 13, u"POLL", WHITE, "smallb", "h")
            self.text(g, x + 46, y + 13, u"read only", GREY, "small", bg)

    def draw_sticker(self, g, m, w, y, selected):
        bw, bh, lines, meta, inline, sz, name, x = m.lay
        if m.me:
            sx = w - 10 - sz[0]
        else:
            sx = 10
        img = self.thumbs.get(m.id)
        if selected:
            rrect(g, sx - 4, y - 2, sx + sz[0] + 4, y + bh, 8, SEL)
        if img is not None:
            g.blit(img, target=(sx, y))
        else:
            rrect(g, sx, y, sx + sz[0], y + sz[1], 10, 0xDCD5CB)
            k = rwemoji.first_index(m.text)
            if k < 0 or not rwemoji.big(g, sx + sz[0] / 2 - 16, y + sz[1] / 2 - 22, k):
                lab = u"Sticker"
                self.text(g, sx + (sz[0] - self.tw(lab, "small")) / 2, y + sz[1] / 2 + 4, lab,
                          GREY, "small")
        mw = self.tw(meta, "small") + 10
        if m.me:
            mw = mw + 16
        mx = sx + sz[0] - mw
        rrect(g, mx, y + sz[1] + 2, mx + mw, y + sz[1] + 17, 7, 0x8FA39A)
        self.text(g, mx + 5, y + sz[1] + 14, meta, WHITE, "small", "h")
        if m.me:
            self.draw_ticks(g, mx + mw - 17, y + sz[1] + 14, m.status)
        if x["chips"]:
            self.draw_chips(g, m, x["chips"], sx, sz[0], y + bh - 4)

    # ------------------------------------------------------------ action menu

    def draw_msgmenu(self, g, w, h):
        mm = self.mm
        if mm is None:
            return
        items = mm["items"]
        rh = 26
        maxrows = (h - HEADER - 20 - STRIP - 16) / rh
        n = len(items)
        rows = min(n, maxrows)
        ph = STRIP + 16 + rows * rh + 6
        top = h - ph
        g.line((0, top - 1, w, top - 1), outline=BUB_EDGE)
        rrect(g, 0, top, w, h + 10, 10, WHITE)
        # quick reactions
        sy = top + 8
        strip_w = len(self.QUICK) * STRIP + 30
        sx = (w - strip_w) / 2
        rrect(g, sx - 4, sy - 2, sx + strip_w + 4, sy + STRIP + 2, 12, CHAT_BG)
        i = 0
        for cp in self.QUICK:
            x = sx + i * STRIP
            if mm["sel"] == 0 and mm["ei"] == i:
                g.rectangle((x, sy - 2, x + STRIP, sy + STRIP + 2), outline=TEAL, width=2)
            k = rwemoji.index_of(cp)
            if not rwemoji.big(g, x, sy, k):
                self.text(g, x + 10, sy + 22, u"?", INK, "title")
            i = i + 1
        x = sx + i * STRIP
        if mm["sel"] == 0 and mm["ei"] == i:
            g.rectangle((x, sy - 2, x + 30, sy + STRIP + 2), outline=TEAL, width=2)
        g.ellipse((x + 3, sy + 4, x + 27, sy + 28), fill=0xD1D7DB)
        g.line((x + 15, sy + 10, x + 15, sy + 22), outline=GREY, width=2)
        g.line((x + 9, sy + 16, x + 21, sy + 16), outline=GREY, width=2)
        # actions
        first = mm.get("top", 0)
        sel = mm["sel"] - 1
        if sel >= 0:
            if sel < first:
                first = sel
            if sel >= first + rows:
                first = sel - rows + 1
        mm["top"] = first
        y = sy + STRIP + 8
        j = first
        while j < n and j < first + rows:
            lab = items[j][0]
            bg = "w"
            if j == sel:
                g.rectangle((0, y, w, y + rh), fill=SEL)
                bg = "s"
            self.text(g, 16, y + 18, lab, INK, "text", bg)
            y = y + rh
            j = j + 1
        self.scrollbar(g, w, sy + STRIP + 8, sy + STRIP + 8 + rows * rh, first, rows, n)

    # ------------------------------------------------------------ emoji grid

    CELL = 36

    def grid_cols(self, w):
        return max((w - 8) / self.CELL, 1)

    def draw_grid(self, g, w, h):
        gr = self.grid
        g.clear(CHAT_BG)
        self.draw_header(g, w, gr["title"], u"Left/right/up/down, Select to pick", 1)
        cells = gr["cells"]
        cols = self.grid_cols(w)
        top = HEADER + 6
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
                rrect(g, cx, cy, cx + self.CELL, cy + self.CELL, 6, TEAL)
                g.rectangle((cx + 2, cy + 2, cx + self.CELL - 2, cy + self.CELL - 2), fill=CHAT_BG)
            k = cells[i]
            if k < 0:
                g.ellipse((cx + 6, cy + 6, cx + 30, cy + 30), fill=0xD1D7DB)
                g.line((cx + 12, cy + 12, cx + 24, cy + 24), outline=GREY, width=2)
                g.line((cx + 24, cy + 12, cx + 12, cy + 24), outline=GREY, width=2)
            elif not rwemoji.big(g, cx + 2, cy + 2, k):
                self.text(g, cx + 12, cy + 24, u"?", INK, "title")
            i = i + 1
        total_rows = (len(cells) + cols - 1) / cols
        self.scrollbar(g, w, top, top + rows * self.CELL, gr["top"], rows, total_rows)
        lab = gr.get("hint") or u""
        if cells and cells[gr["sel"]] < 0:
            lab = u"Remove my reaction"
        self.text(g, 8, h - 6, self.clip(lab, w - 16, "small"), GREY, "small")

    # ------------------------------------------------------------ list screens
    # self.lst = {"title", "sub", "rows": [row dict], "sel", "top", "head", "empty"}
    # row: "t" title, "s" sub, "r" right tag, "av" (jid, name, group) or None,
    #      "icon" "folder"/"file"/"drive"/"setting", "name" (file name for badge)

    def draw_list(self, g, w, h):
        L = self.lst
        g.clear(WHITE)
        self.draw_header(g, w, L["title"], L.get("sub") or self.conn_sub(), 1)
        top = HEADER
        hd = L.get("head")
        if hd is not None:
            top = self.draw_info_head(g, w, top, hd)
        rows = L["rows"]
        vis = (h - top) / LROW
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
                self.text(g, (w - self.tw(msg, "text")) / 2, top + 40, msg, GREY, "text")
        i = L["top"]
        y = top
        while i < len(rows) and y < h:
            self.draw_list_row(g, w, y, rows[i], i == L["sel"])
            y = y + LROW
            i = i + 1
        self.scrollbar(g, w, top, h, L["top"], vis, len(rows))

    def draw_list_row(self, g, w, y, r, selected):
        bg = "w"
        if selected:
            g.rectangle((0, y, w, y + LROW), fill=SEL)
            bg = "s"
        x = 10
        av = r.get("av")
        ic = r.get("icon")
        if av is not None:
            self.draw_avatar(g, 8, y + 5, 30, av)
            x = 46
        elif ic is not None:
            self.draw_icon(g, 10, y + 6, ic, r.get("name") or u"")
            x = 46
        right = w - 8
        tag = r.get("r")
        if tag:
            tw = self.tw(tag, "small") + 10
            rrect(g, right - tw, y + 12, right, y + 28, 7, r.get("rc", 0xD9F2E6))
            self.text(g, right - tw + 5, y + 24, tag, r.get("rt", TEAL), "small", "w")
            right = right - tw - 6
        sub = r.get("s")
        if sub:
            self.text(g, x, y + 17, self.clip(r["t"], right - x, "name"), INK, "name", bg)
            self.text(g, x, y + 34, self.clip(sub, right - x, "small"), GREY, "small", bg)
        else:
            self.text(g, x, y + 25, self.clip(r["t"], right - x, "name"), INK, "name", bg)
        if not selected:
            g.line((x, y + LROW - 1, w, y + LROW - 1), outline=LINE)

    def draw_icon(self, g, x, y, ic, name):
        if ic == "folder":
            g.rectangle((x, y + 3, x + 12, y + 8), fill=0xE0A21B)
            g.rectangle((x, y + 6, x + 26, y + 25), fill=0xF5B83D)
            g.rectangle((x, y + 11, x + 26, y + 25), fill=0xFFCB57)
        elif ic == "drive":
            g.rectangle((x, y + 7, x + 26, y + 23), fill=0x9AA3AA)
            g.rectangle((x + 3, y + 17, x + 23, y + 20), fill=0x5E666C)
            g.rectangle((x + 20, y + 11, x + 22, y + 13), fill=GREEN)
        elif ic == "file":
            lab, col = badge_of(name)
            g.polygon([(x + 2, y), (x + 16, y), (x + 22, y + 6), (x + 22, y + 28), (x + 2, y + 28)],
                      fill=0xDCE3EA, outline=0x8D969C)
            g.rectangle((x + 4, y + 15, x + 20, y + 24), fill=col)
        elif ic == "setting":
            g.ellipse((x + 3, y + 3, x + 25, y + 25), fill=TEAL)
            g.ellipse((x + 9, y + 9, x + 19, y + 19), fill=WHITE)
        elif ic == "star":
            g.ellipse((x + 1, y + 1, x + 27, y + 27), fill=0xF0B323)
            star(g, x + 9, y + 9, WHITE)
        elif ic in ("mute", "block", "timer", "search", "trash"):
            col = {"mute": TEAL, "block": RED, "timer": 0x53BDEB, "search": GREY,
                   "trash": RED}[ic]
            g.ellipse((x + 1, y + 1, x + 27, y + 27), fill=col)
            if ic == "mute":
                self.draw_muted_white(g, x + 8, y + 8)
            elif ic == "block":
                g.ellipse((x + 7, y + 7, x + 21, y + 21), outline=WHITE, width=2)
                g.line((x + 9, y + 19, x + 19, y + 9), outline=WHITE, width=2)
            elif ic == "timer":
                g.ellipse((x + 7, y + 7, x + 21, y + 21), outline=WHITE, width=2)
                g.line((x + 14, y + 10, x + 14, y + 14, x + 17, y + 17), outline=WHITE, width=2)
            elif ic == "search":
                g.ellipse((x + 7, y + 7, x + 18, y + 18), outline=WHITE, width=2)
                g.line((x + 17, y + 17, x + 22, y + 22), outline=WHITE, width=2)
            else:
                g.rectangle((x + 9, y + 10, x + 19, y + 21), fill=WHITE)
                g.rectangle((x + 7, y + 7, x + 21, y + 8), fill=WHITE)
        elif ic == "msg":
            g.ellipse((x + 1, y + 1, x + 27, y + 27), fill=0xD1D7DB)
            g.rectangle((x + 8, y + 9, x + 20, y + 11), fill=GREY)
            g.rectangle((x + 8, y + 14, x + 17, y + 16), fill=GREY)
        elif ic in ("delivered", "read", "played"):
            g.ellipse((x + 1, y + 1, x + 27, y + 27), fill=0xEDF7F3)
            col = TICK
            if ic != "delivered":
                col = TICK_READ
            self.draw_ticks(g, x + 7, y + 19, 2)
            if ic == "played":
                mic_icon(g, x + 14, y + 12, col)

    def draw_info_head(self, g, w, top, hd):
        """Profile block: big avatar, name, details. Returns the y below it."""
        y = top + 10
        s = 60
        self.draw_avatar(g, 10, y, s, hd["av"], hd.get("photo"))
        x = 80
        self.text(g, x, y + 18, self.clip(hd["name"], w - x - 8, "name"), INK, "name")
        ly = y + 36
        for ln in hd.get("lines", [])[:2]:
            self.text(g, x, ly, self.clip(ln, w - x - 8, "small"), GREY, "small")
            ly = ly + 15
        y = y + s + 8
        about = hd.get("about")
        if about:
            for ln in rwemoji.wrap(self.buf, about, w - 20, "small", 3):
                self.text(g, 10, y + 10, ln, INK, "small")
                y = y + 15
            y = y + 4
        sec = hd.get("section")
        g.rectangle((0, y, w, y + 20), fill=0xF0F2F5)
        if sec:
            self.text(g, 10, y + 15, sec, TEAL, "smallb")
        return y + 20

    # ------------------------------------------------------------ recorder, camera, viewer

    def draw_rec(self, g, w, h):
        g.clear(CHAT_BG)
        title = u"Voice note"
        if self.chat is not None:
            title = self.chat.name
        self.draw_header(g, w, title, u"Recording a voice note", 1)
        r = self.rec or {}
        secs = int(r.get("secs", 0))
        cy = HEADER + (h - HEADER) / 2 - 20
        rad = 34
        if secs % 2:
            rad = 38
        g.ellipse((w / 2 - rad - 8, cy - rad - 8, w / 2 + rad + 8, cy + rad + 8), fill=0xF6C9C6)
        g.ellipse((w / 2 - rad, cy - rad, w / 2 + rad, cy + rad), fill=RED)
        mic_icon(g, w / 2, cy, WHITE)
        t = rwproto.mmss(secs)
        self.text(g, (w - self.tw(t, "big")) / 2, cy + rad + 44, t, INK, "big")
        hint = u"Select: stop and send   Back: cancel"
        self.text(g, (w - self.tw(hint, "small")) / 2, h - 12, hint, GREY, "small")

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
            self.text(g, (w - self.tw(msg, "text")) / 2, h / 2, msg, WHITE, "text")
        g.ellipse((w / 2 - 20, h - 50, w / 2 + 20, h - 10), fill=WHITE)
        g.ellipse((w / 2 - 15, h - 45, w / 2 + 15, h - 15), fill=0xCCCCCC)
        self.text(g, 6, h - 6, u"Select: take photo", WHITE, "small")
        bw = self.tw(u"Back", "small")
        self.text(g, w - 6 - bw, h - 6, u"Back", WHITE, "small")

    def draw_view(self, g, w, h):
        g.clear(0)
        v = self.viewer or {}
        img = v.get("img")
        if img is not None:
            iw, ih = img.size
            g.blit(img, target=((w - iw) / 2, (h - ih) / 2))
        else:
            msg = v.get("msg") or u"Loading picture..."
            self.text(g, (w - self.tw(msg, "text")) / 2, h / 2, msg, WHITE, "text")
        cap = v.get("caption")
        if cap:
            g.rectangle((0, h - 40, w, h - 20), fill=0x202020)
            self.text(g, 6, h - 25, self.clip(cap, w - 12, "small"), WHITE, "small", "h")
        self.text(g, 6, h - 6, u"Options", WHITE, "small")
        bw = self.tw(u"Back", "small")
        self.text(g, w - 6 - bw, h - 6, u"Back", WHITE, "small")

    def draw_story(self, g, w, h):
        st = self.story
        items = st["items"]
        it = None
        if 0 <= st["i"] < len(items):
            it = items[st["i"]]
        col = AVATAR[hash_of(st["jid"] + str(st["i"])) % len(AVATAR)]
        if it is not None and it[2] in ("i", "v"):
            col = DARK
        g.clear(col)
        # progress segments
        n = max(len(items), 1)
        sw = (w - 8 - (n - 1) * 3) / n
        i = 0
        while i < n:
            x = 4 + i * (sw + 3)
            c = 0x8A8A8A
            if i <= st["i"]:
                c = WHITE
            g.rectangle((x, 4, x + sw, 6), fill=c)
            i = i + 1
        when = u""
        if it is not None:
            when = rwproto.short_time(it[1], int(time.time()), self.off)
        self.text(g, 8, 24, self.clip(st["name"], w - 70, "name"), WHITE, "name", "h")
        self.text(g, w - 8 - self.tw(when, "small"), 24, when, WHITE, "small", "h")
        if it is None:
            self.text(g, 10, h / 2, u"No status updates", WHITE, "text", "h")
            return
        img = st.get("img")
        if it[2] in ("i", "v") and img is not None:
            iw, ih = img.size
            g.blit(img, target=((w - iw) / 2, (h - ih) / 2))
            if it[2] == "v":
                g.ellipse((w / 2 - 20, h / 2 - 20, w / 2 + 20, h / 2 + 20), fill=0x404850)
                play_icon(g, w / 2 + 2, h / 2, 10, WHITE)
        elif it[2] in ("i", "v"):
            lab = u"Loading..."
            if st.get("fail"):
                lab = u"No preview"
            self.text(g, (w - self.tw(lab, "text")) / 2, h / 2, lab, WHITE, "text", "h")
        t = it[3]
        if t and not (t[:1] == u"[" and t[-1:] == u"]"):
            f = "text"
            if it[2] == "t":
                f = "head"
            lines = rwemoji.wrap(self.buf, t, w - 24, f, 8)
            lh = 20
            if f == "head":
                lh = 26
            y = h / 2 - len(lines) * lh / 2 + lh
            if it[2] != "t":
                y = h - 30 - len(lines) * lh + lh
                g.rectangle((0, y - lh, w, y + (len(lines) - 1) * lh + 8), fill=0x202020)
            for ln in lines:
                self.text(g, (w - self.tw(ln, f)) / 2, y, ln, WHITE, f, "h")
                y = y + lh
        hint = u"Left/right: previous/next"
        if it[2] == "v":
            hint = u"Select: play video"
        self.text(g, 6, h - 6, hint, 0xDDDDDD, "small", "h")

    # ------------------------------------------------------------ toasts

    def draw_toast(self, g, w, h):
        t = self.clip(rwproto.one_line(self.toast), w - 32, "small")
        tw = self.tw(t, "small")
        x = (w - tw) / 2 - 8
        rrect(g, x, h - 34, x + tw + 16, h - 12, 8, GREEN_DARK)
        self.text(g, x + 8, h - 18, t, WHITE, "small", "h")

    def draw_banner(self, g, w, h):
        c, t = self.banner
        rrect(g, 4, 4, w - 4, 50, 8, GREEN_DARK)
        self.draw_avatar(g, 10, 11, 32, c)
        self.text(g, 50, 23, self.clip(c.name, w - 60, "smallb"), WHITE, "smallb", "h")
        self.text(g, 50, 40, self.clip(t, w - 60, "small"), 0xD0E8E2, "small", "h")
