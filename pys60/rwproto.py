# RetroWA protocol helpers: parsing the relay's TAB-separated text (RW/1 and
# RW/2, see ../PROTOCOL.md), building URLs, cleaning text for the phone's
# fonts (known emoji become sheet characters, see rwemoji.py), word wrap,
# times, and a small callback-driven HTTP/1.0 client (GET, and POST with a
# file body streamed in chunks for /upload).
# Imports nothing from S60, so the PC tests can run it as is.
# Python 2.2: no sets, sorted(), enumerate(), generators, conditional
# expressions or step slices; ASCII source only; substring tests use find().
import time

try:
    import calendar
except:
    calendar = None


def to_u(s):
    if type(s) is type(u""):
        return s
    if s is None:
        return u""
    try:
        return unicode(s, "utf-8")
    except:
        return unicode(s, "latin-1")


def to_b(s):
    if type(s) is type(u""):
        return s.encode("utf-8")
    return str(s)


def to_int(s, default=0):
    try:
        return int(s)
    except:
        return default


# ---- escaping ------------------------------------------------------------

def unesc(s):
    """Undoes the field escaping: \\\\ -> \\, \\t -> TAB, \\n -> newline."""
    if s.find("\\") < 0:
        return s
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            d = s[i + 1]
            if d == "t":
                out.append("\t")
            elif d == "n":
                out.append("\n")
            else:
                out.append(d)
            i = i + 2
        else:
            out.append(c)
            i = i + 1
    return "".join(out)


def quote(s):
    """Percent-encodes UTF-8 for a query value."""
    s = to_b(s)
    out = []
    for ch in s:
        if ch.isalnum() or ch in "-_.~":
            out.append(ch)
        else:
            out.append("%%%02X" % ord(ch))
    return "".join(out)


def rows(body, nfields):
    """Splits a response into rows of unescaped byte-string fields.
    Rows with fewer than nfields fields are skipped."""
    out = []
    for ln in body.split("\n"):
        if ln[-1:] == "\r":
            ln = ln[:-1]
        if not ln:
            continue
        f = ln.split("\t")
        if len(f) < nfields:
            continue
        i = 0
        while i < len(f):
            f[i] = unesc(f[i])
            i = i + 1
        out.append(f)
    return out


# ---- text for the phone's fonts -----------------------------------------
# The phone fonts have no emoji. Characters the fonts are known to have are
# kept; anything else (emoji, CJK, symbols) becomes '?'. Joiners, variation
# selectors and skin tones vanish, so one emoji gives one '?'.

OK_RANGES = [(0x20, 0x7E), (0xA0, 0x24F), (0x370, 0x52F), (0x590, 0x6FF),
             (0x900, 0xDFF), (0xE00, 0xE7F), (0x1E00, 0x1EFF), (0x2010, 0x2027),
             (0x2030, 0x203A), (0x20AC, 0x20AC), (0x2122, 0x2122)]
DROP = {0x200B: 1, 0x200C: 1, 0x200D: 1, 0xFE0E: 1, 0xFE0F: 1, 0x20E3: 1}


def char_ok(o):
    for lo, hi in OK_RANGES:
        if o < lo:
            return 0
        if o <= hi:
            return 1
    return 0


# Emoji pictures: rwemoji.load() puts {codepoint: sheet index} here; a known
# emoji then becomes the private-use character EMOJI_BASE + index, which the
# drawing code (rwemoji.txt) blits from a sprite sheet. Without an index every
# emoji is one '?', as in RW/1.
EMOJI = [None]
EMOJI_BASE = 57344        # U+E000
EMOJI_END = 57855


def clean_text(t):
    t = to_u(t)
    idx = EMOJI[0]
    out = []
    i = 0
    n = len(t)
    glue = 0          # after a zero-width joiner the next emoji is part of the last one
    flag = 0          # regional indicators come in pairs (one flag)
    while i < n:
        o = ord(t[i])
        i = i + 1
        if o >= 0xD800 and o <= 0xDBFF and i < n:
            lo = ord(t[i])
            if lo >= 0xDC00 and lo <= 0xDFFF:
                o = 0x10000 + (o - 0xD800) * 1024 + (lo - 0xDC00)
                i = i + 1
        if o == 10:
            out.append(u"\n")
            glue = 0
            continue
        if o < 32:
            out.append(u" ")
            continue
        if DROP.has_key(o):
            if o == 0x200D:
                glue = 1
            continue
        if (o >= 0x1F3FB and o <= 0x1F3FF) or (o >= 0xE0000 and o <= 0xE007F):
            continue
        if glue and (o > 0xFFFF or (idx is not None and idx.has_key(o))):
            glue = 0
            continue
        if idx is not None and idx.has_key(o):
            out.append(unichr(EMOJI_BASE + idx[o]))
            glue = 0
            flag = 0
            continue
        if char_ok(o):
            out.append(unichr(o))
            glue = 0
            flag = 0
            continue
        if glue:
            glue = 0
            continue
        if o >= 0x1F1E6 and o <= 0x1F1FF:
            if flag:
                flag = 0
                continue
            flag = 1
        out.append(u"?")
    return u"".join(out)


def utf8_of(cp):
    """UTF-8 bytes of one codepoint (works on narrow Python builds too)."""
    if cp < 0x80:
        return chr(cp)
    if cp < 0x800:
        return chr(0xC0 + cp / 64) + chr(0x80 + cp % 64)
    if cp < 0x10000:
        return (chr(0xE0 + cp / 4096) + chr(0x80 + (cp / 64) % 64) +
                chr(0x80 + cp % 64))
    return (chr(0xF0 + cp / 262144) + chr(0x80 + (cp / 4096) % 64) +
            chr(0x80 + (cp / 64) % 64) + chr(0x80 + cp % 64))


def one_line(t):
    return t.replace(u"\n", u" ")


# ---- model ------------------------------------------------------------------

def field(f, i):
    if i < len(f):
        return f[i]
    return ""


class Chat:
    def __init__(self, f):
        self.jid = f[0]
        self.name = clean_text(f[1])
        if not self.name:
            self.name = to_u(self.jid.split("@")[0])
        self.unread = to_int(f[2])
        self.ts = to_int(f[3])
        self.last = one_line(clean_text(f[4]))
        self.group = (f[5] == "1") or (self.jid[-5:] == "@g.us")
        # RW/2: flags p pinned, m muted, a archived, u marked unread, o online, t typing
        self.flags = field(f, 6)
        self.draft = one_line(clean_text(field(f, 7)))

    def has(self, letter):
        return self.flags.find(letter) >= 0

    def set_flag(self, letter, on):
        f = self.flags.replace(letter, "")
        if on:
            f = f + letter
        self.flags = f


def parse_reactions(s):
    """'<emoji>2 <emoji>1' (UTF-8) -> [(cleaned emoji text, count)]."""
    out = []
    for tok in to_b(s).split(" "):
        if not tok:
            continue
        k = len(tok)
        while k > 0 and tok[k - 1].isdigit():
            k = k - 1
        e = tok[:k]
        n = 1
        if k < len(tok):
            n = to_int(tok[k:], 1)
        if not e:
            continue
        out.append((clean_text(e), n))
    return out


class Msg:
    def __init__(self, f):
        self.id = f[0]
        self.me = (f[1] == "1")
        self.ts = to_int(f[2])
        self.status = to_int(f[3])
        self.sender = clean_text(f[4])
        self.kind = f[5] or "t"
        self.text = clean_text(f[6])
        # RW/2 trailing fields (absent from RW/1 relays)
        self.qid = field(f, 7)
        self.qtext = one_line(clean_text(field(f, 8)))
        self.rraw = field(f, 9)
        self.reacts = parse_reactions(self.rraw)
        self.flags = field(f, 10)
        self.extra = field(f, 11)
        self.prog = -1           # upload progress (local messages), percent
        self.lay = None          # layout cache (set by the conversation view)

    def has(self, letter):
        return self.flags.find(letter) >= 0

    def set_flag(self, letter, on):
        f = self.flags.replace(letter, "")
        if on:
            f = f + letter
        self.flags = f
        self.lay = None

    def update(self, o):
        if (self.status != o.status or self.text != o.text or self.flags != o.flags or
                self.rraw != o.rraw or self.qtext != o.qtext or self.extra != o.extra):
            self.lay = None
        self.status = o.status
        self.text = o.text
        self.ts = o.ts
        self.qid = o.qid
        self.qtext = o.qtext
        self.rraw = o.rraw
        self.reacts = o.reacts
        self.flags = o.flags
        self.extra = o.extra

    def seconds(self):
        """audio/video duration from extra, or 0."""
        return to_int(self.extra.split(",")[0], 0)

    def location(self):
        """(lat, lon, label) for a location message."""
        p = self.extra.split(",", 2)
        while len(p) < 3:
            p.append("")
        return to_u(p[0]), to_u(p[1]), clean_text(p[2])

    def contact(self):
        """(name, number) for a contact card."""
        p = self.extra.split(",", 1)
        while len(p) < 2:
            p.append("")
        return clean_text(p[0]), to_u(p[1])

    def document(self):
        """(file name, size in bytes) for a document. The name may hold commas."""
        e = self.extra
        k = e.rfind(",")
        if k >= 0 and e[k + 1:].strip().isdigit():
            return clean_text(e[:k]), to_int(e[k + 1:])
        return clean_text(e), 0

    def quote(self):
        """(sender, text) of the quoted message."""
        t = self.qtext
        k = t.find(u": ")
        if k > 0 and k < 40:
            return t[:k], t[k + 2:]
        return u"", t


KINDS = {"t": u"", "i": u"Photo", "a": u"Audio", "v": u"Video", "d": u"Document",
         "s": u"Sticker", "l": u"Location", "c": u"Contact", "x": u"Message"}
MEDIA_KINDS = "iavds"


def parse_status(body):
    r = rows(body, 1)
    if not r:
        return "", ""
    f = r[0]
    if len(f) < 2:
        return f[0], ""
    return f[0], f[1]


def parse_ok(body):
    """'ok<TAB>value' -> (1, value); 'err<TAB>reason' -> (0, reason)."""
    r = rows(body, 1)
    if not r:
        return 0, "empty answer"
    f = r[0]
    v = ""
    if len(f) > 1:
        v = f[1]
    if f[0] == "ok":
        return 1, v
    if f[0] == "err":
        return 0, v
    return 0, f[0]


def parse_chats(body):
    out = []
    for f in rows(body, 6):
        out.append(Chat(f))
    return out


def parse_msgs(body):
    out = []
    for f in rows(body, 7):
        out.append(Msg(f))
    return out


def parse_kv(body):
    """/chatinfo and /me: key<TAB>value lines -> (dict of raw values,
    [(jid, cleaned name, role)] for the member lines)."""
    d = {}
    members = []
    for f in rows(body, 1):
        if f[0] == "member" and len(f) >= 3:
            members.append((f[1], clean_text(f[2]), field(f, 3)))
        elif f[0] == "err" and not d:
            d["err"] = field(f, 1)
        elif len(f) >= 2:
            d[f[0]] = f[1]
        else:
            d[f[0]] = ""
    return d, members


def parse_contacts(body):
    """[(jid, name, number, about)]"""
    out = []
    for f in rows(body, 2):
        name = clean_text(f[1])
        num = to_u(field(f, 2))
        if not name:
            name = num or to_u(f[0].split("@")[0])
        out.append((f[0], name, num, one_line(clean_text(field(f, 3)))))
    return out


def parse_search(body):
    """/search -> (chats [(jid, name)], msgs [(jid, id, ts, snippet)])."""
    chats = []
    msgs = []
    for f in rows(body, 3):
        if f[0] == "chat":
            chats.append((f[1], clean_text(f[2])))
        elif f[0] == "msg" and len(f) >= 4:
            msgs.append((f[1], f[2], to_int(f[3]), one_line(clean_text(field(f, 4)))))
    return chats, msgs


def parse_msginfo(body):
    """[(what, ts, name)] with what = delivered / read / played."""
    out = []
    for f in rows(body, 2):
        if f[0] in ("delivered", "read", "played"):
            out.append((f[0], to_int(f[1]), clean_text(field(f, 2))))
    return out


def parse_statuses(body):
    """[(jid, name, count, latest ts)]"""
    out = []
    for f in rows(body, 4):
        name = clean_text(f[1])
        if not name:
            name = to_u(f[0].split("@")[0])
        out.append((f[0], name, to_int(f[2]), to_int(f[3])))
    return out


def parse_status_items(body):
    """[(id, ts, kind, text)]"""
    out = []
    for f in rows(body, 3):
        out.append((f[0], to_int(f[1]), f[2] or "t", clean_text(field(f, 3))))
    return out


def unquote(s):
    """Percent-decoding (for the X-Name header)."""
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "%" and i + 2 < n + 1:
            try:
                out.append(chr(int(s[i + 1:i + 3], 16)))
                i = i + 3
                continue
            except:
                pass
        out.append(c)
        i = i + 1
    return "".join(out)


def find_link(t):
    """The first web address in the text, or u''."""
    t = to_u(t)
    best = -1
    for p in (u"http://", u"https://", u"www."):
        k = t.find(p)
        if k >= 0 and (best < 0 or k < best):
            best = k
    if best < 0:
        return u""
    e = best
    while e < len(t) and t[e] not in (u" ", u"\n", u"\t"):
        e = e + 1
    url = t[best:e]
    while url and url[-1] in (u".", u",", u")", u"!", u"?"):
        url = url[:-1]
    if url.find(u"www.") == 0:
        url = u"http://" + url
    return url


def human_size(n):
    n = float(n)
    if n >= 1048576.0:
        return u"%.1f MB" % (n / 1048576.0)
    if n >= 1024.0:
        return u"%d KB" % int(n / 1024.0 + 0.5)
    return u"%d B" % int(n)


def mmss(seconds):
    s = int(seconds)
    if s < 0:
        s = 0
    return u"%d:%02d" % (s / 60, s % 60)


class Event:
    def __init__(self, f):
        self.seq = to_int(f[0])
        self.type = f[1]
        self.jid = f[2]
        self.id = f[3]
        self.extra = ""
        if len(f) > 4:
            self.extra = f[4]


def parse_poll(body):
    """Returns (head, [Event]). Raises ValueError without a head line."""
    head = None
    evs = []
    for f in rows(body, 2):
        if f[0] == "head":
            head = to_int(f[1], -1)
        elif len(f) >= 4:
            evs.append(Event(f))
    if head is None or head < 0:
        raise ValueError("no head line in poll answer")
    return head, evs


MAX_MSGS = 120


def merge_msgs(have, new):
    """Merges new messages into the list `have` (oldest first) by id.
    Returns (list, number of messages that were not there before)."""
    idx = {}
    i = 0
    while i < len(have):
        idx[have[i].id] = have[i]
        i = i + 1
    added = []
    for m in new:
        if idx.has_key(m.id):
            idx[m.id].update(m)
        else:
            idx[m.id] = m
            added.append(m)
    if not added:
        return have, 0
    allm = have + added
    dec = []
    i = 0
    while i < len(allm):
        dec.append((allm[i].ts, i, allm[i]))
        i = i + 1
    dec.sort()
    out = []
    for d in dec:
        out.append(d[2])
    return out, len(added)


def trim_msgs(msgs, keep_old):
    """Caps the list at MAX_MSGS, dropping the newest (keep_old) or oldest."""
    if len(msgs) <= MAX_MSGS:
        return msgs
    if keep_old:
        return msgs[:MAX_MSGS]
    return msgs[len(msgs) - MAX_MSGS:]


# ---- URLs ----------------------------------------------------------------

def split_url(url):
    if url.find("http://") != 0:
        raise ValueError("only http:// addresses work")
    rest = url[7:]
    i = rest.find("/")
    if i < 0:
        hostport, path = rest, "/"
    else:
        hostport, path = rest[:i], rest[i:]
    j = hostport.find(":")
    if j >= 0:
        host, port = hostport[:j], int(hostport[j + 1:])
    else:
        host, port = hostport, 80
    if not host:
        raise ValueError("no host in address")
    return host, port, path


def make_url(base, endpoint, params, token):
    """base 'http://h:p/' or 'http://h:p/prefix'; params is [(name, value)]."""
    if base[-1:] != "/":
        base = base + "/"
    q = []
    for k, v in params:
        q.append(k + "=" + quote(v))
    q.append("k=" + quote(token))
    return base + endpoint + "?" + "&".join(q)


def safe_name(s):
    out = []
    for ch in to_b(s):
        if ch.isalnum() or ch in "-_":
            out.append(ch)
        else:
            out.append("_")
    return "".join(out)[:48]


EXTS = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif",
        "image/webp": ".webp", "audio/ogg": ".ogg", "audio/mpeg": ".mp3",
        "audio/mp4": ".m4a", "audio/amr": ".amr", "video/mp4": ".mp4",
        "video/3gpp": ".3gp", "application/pdf": ".pdf", "text/plain": ".txt",
        "audio/wav": ".wav", "audio/x-wav": ".wav", "application/zip": ".zip"}
KIND_EXT = {"i": ".jpg", "a": ".ogg", "v": ".mp4", "d": ".bin", "s": ".webp"}


def media_ext(ctype, kind):
    c = ctype.split(";")[0].strip().lower()
    if EXTS.has_key(c):
        return EXTS[c]
    if KIND_EXT.has_key(kind):
        return KIND_EXT[kind]
    return ".bin"


# ---- times ------------------------------------------------------------------

def local_offset():
    """Seconds to add to a UTC timestamp to get the phone's wall clock (the
    difference between localtime() and gmtime() of the same instant)."""
    try:
        t = time.time()
        off = int(round((calendar.timegm(time.localtime(t)) -
                         calendar.timegm(time.gmtime(t))) / 900.0)) * 900
        return off
    except:
        pass
    try:
        return -int(time.timezone)
    except:
        return 0


DAYS = [u"Mon", u"Tue", u"Wed", u"Thu", u"Fri", u"Sat", u"Sun"]


def hhmm(ts, off):
    t = time.gmtime(ts + off)
    return u"%02d:%02d" % (t[3], t[4])


def short_time(ts, now, off):
    """Chat list time: 14:05 today, a weekday this week, else 28/11/26."""
    if ts <= 0:
        return u""
    t = time.gmtime(ts + off)
    n = time.gmtime(now + off)
    if t[0] == n[0] and t[7] == n[7]:
        return u"%02d:%02d" % (t[3], t[4])
    days = (now + off) / 86400 - (ts + off) / 86400
    if days == 1:
        return u"Yesterday"
    if days > 1 and days < 7:
        return DAYS[t[6]]
    return u"%02d/%02d/%02d" % (t[2], t[1], t[0] % 100)


def day_label(ts, now, off):
    t = time.gmtime(ts + off)
    days = (now + off) / 86400 - (ts + off) / 86400
    if days == 0:
        return u"Today"
    if days == 1:
        return u"Yesterday"
    return u"%d/%d/%d" % (t[2], t[1], t[0])


def day_of(ts, off):
    return (ts + off) / 86400


# ---- word wrap ------------------------------------------------------------

def wrap(text, maxw, width, fit, maxlines=80):
    """Greedy word wrap. width(u) gives pixels, fit(u, w) how many leading
    characters fit in w pixels. Newlines start new lines."""
    lines = []
    space = width(u" ")
    for para in text.split(u"\n"):
        cur = u""
        curw = 0
        for word in para.split(u" "):
            if not word:
                if cur:
                    cur = cur + u" "
                    curw = curw + space
                continue
            ww = width(word)
            if cur and curw + space + ww <= maxw:
                cur = cur + u" " + word
                curw = curw + space + ww
                continue
            if cur:
                lines.append(cur.rstrip())
                cur = u""
                curw = 0
            while ww > maxw:
                k = fit(word, maxw)
                if k < 1:
                    k = 1
                lines.append(word[:k])
                word = word[k:]
                ww = width(word)
            cur = word
            curw = ww
        lines.append(cur.rstrip())
        if len(lines) >= maxlines:
            lines = lines[:maxlines]
            lines[-1] = lines[-1] + u"\u2026"
            break
    while len(lines) > 1 and not lines[-1]:
        del lines[-1]
    return lines


def ellipsize(text, maxw, width, fit):
    if width(text) <= maxw:
        return text
    dots = u"\u2026"
    k = fit(text, maxw - width(dots))
    if k < 0:
        k = 0
    return text[:k].rstrip() + dots


# ---- HTTP/1.0 over a callback network ------------------------------------
# `net` gives: later(sec, func) -> object with cancel(); connect(host, port,
# on_ok(conn), on_err(msg)); conn.send(data, on_done, on_err);
# conn.recv(on_data) ("" at the end); conn.close().

CHUNK = 8192


class HttpGet:
    def __init__(self, net, url, on_done, on_err, sink=None, timeout=40,
                 limit=300000, log=None, body=None):
        """on_done(status, content_type, body) -- body is "" when a sink(data)
        took the data. timeout counts seconds without any data moving.
        body = (path, length, progress(sent, total)) turns this into a POST
        that streams the file in CHUNK pieces (one send in flight)."""
        self.net = net
        self.on_done = on_done
        self.on_err = on_err
        self.sink = sink
        self.limit = limit
        self.timeout = timeout
        self.done = 0
        self.conn = None
        self.head = None
        self.hbuf = ""
        self.parts = []
        self.size = 0
        self.length = -1
        self.status = 0
        self.ctype = ""
        self.headers = {}
        self.active = 0
        self.timer = None
        self.body = body
        self.bfile = None
        self.sent_n = 0
        try:
            host, port, path = split_url(url)
        except:
            self.done = 1
            net.later(0, lambda on_err=on_err: on_err("bad relay address"))
            return
        if body is not None:
            try:
                self.bfile = open(body[0], "rb")
            except:
                self.done = 1
                net.later(0, lambda on_err=on_err: on_err("cannot read the file"))
                return
            self.req = ("POST " + path + " HTTP/1.0\r\nHost: " + host + ":" + str(port) +
                        "\r\nUser-Agent: RetroWA\r\nContent-Type: application/octet-stream"
                        "\r\nContent-Length: " + str(body[1]) +
                        "\r\nConnection: close\r\n\r\n")
        else:
            self.req = ("GET " + path + " HTTP/1.0\r\nHost: " + host + ":" + str(port) +
                        "\r\nUser-Agent: RetroWA\r\nConnection: close\r\n\r\n")
        self.timer = net.later(timeout, self.check_idle)
        net.connect(host, port, self.connected, self.fail)

    def check_idle(self):
        if self.done:
            return
        if self.active:
            self.active = 0
            self.timer = self.net.later(self.timeout, self.check_idle)
            return
        self.fail("timed out")

    def connected(self, conn):
        if self.done:
            conn.close()
            return
        self.conn = conn
        self.active = 1
        conn.send(self.req, self.sent, self.fail)

    def sent(self):
        if self.done:
            return
        if self.bfile is not None:
            self.active = 1
            try:
                data = self.bfile.read(CHUNK)
            except:
                self.fail("cannot read the file")
                return
            if data:
                self.sent_n = self.sent_n + len(data)
                if self.body[2] is not None:
                    try:
                        self.body[2](self.sent_n, self.body[1])
                    except:
                        pass
                self.conn.send(data, self.sent, self.fail)
                return
            self.close_body()
        self.conn.recv(self.got)

    def close_body(self):
        f = self.bfile
        self.bfile = None
        if f is not None:
            try:
                f.close()
            except:
                pass

    def got(self, data):
        if self.done:
            return
        if not data:
            self.finish()
            return
        self.active = 1
        if self.head is None:
            self.hbuf = self.hbuf + data
            k = self.hbuf.find("\r\n\r\n")
            if k < 0:
                if len(self.hbuf) > 16384:
                    self.fail("bad answer header")
                    return
                self.conn.recv(self.got)
                return
            self.head = self.hbuf[:k]
            data = self.hbuf[k + 4:]
            self.hbuf = ""
            lines = self.head.split("\r\n")
            try:
                self.status = int(lines[0].split(" ")[1])
            except:
                self.fail("bad answer")
                return
            for h in lines[1:]:
                low = h.lower()
                if low.find("content-length:") == 0:
                    self.length = to_int(h[15:].strip(), -1)
                elif low.find("content-type:") == 0:
                    self.ctype = h[13:].strip()
                else:
                    c = h.find(":")
                    if c > 0:
                        self.headers[low[:c].strip()] = h[c + 1:].strip()
        if data:
            self.size = self.size + len(data)
            if self.sink is not None and self.status == 200:
                self.sink(data)
            else:
                self.parts.append(data)
                if self.size > self.limit:
                    self.fail("answer too big")
                    return
        if self.length >= 0 and self.size >= self.length:
            self.finish()
            return
        self.conn.recv(self.got)

    def close(self):
        self.close_body()
        if self.timer is not None:
            try:
                self.timer.cancel()
            except:
                pass
            self.timer = None
        c = self.conn
        self.conn = None
        if c is not None:
            c.close()

    def finish(self):
        if self.done:
            return
        self.done = 1
        self.close()
        if self.head is None:
            self.on_err("no answer from the relay")
            return
        if self.length >= 0 and self.size < self.length:
            self.on_err("answer cut short")
            return
        self.on_done(self.status, self.ctype, "".join(self.parts))
        self.parts = []

    def fail(self, msg):
        if self.done:
            return
        self.done = 1
        self.close()
        self.on_err(str(msg))

    def abort(self):
        self.done = 1
        self.close()
