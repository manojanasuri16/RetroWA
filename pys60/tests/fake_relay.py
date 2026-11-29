#!/usr/bin/env python3
"""A tiny fake RetroWA relay (RW/1 + RW/2, see ../../PROTOCOL.md) with canned chats,
for the PC tests and for trying the app by hand.
    python3 tests/fake_relay.py --port 18301 --token secret
Test-only control endpoints (no token needed):
    /_ctl?state=qr            set the connection state (adds a status event)
    /_inject?type=msg&jid=J&text=T[&from_me=1]   new message (adds a msg event)
    /_inject?type=call&jid=J&id=C&extra=NAME     any other event
    /_log                     every request so far, one per line (token removed)
    /_uploads                 sizes of every POST /upload body, one per line
"""
import argparse
import struct
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote as urlquote

NOW = int(time.time())
LOCK = threading.Condition()
STATE = {"state": "open", "detail": "15550009999"}
EVENTS = []          # (seq, type, jid, id, extra)
SEQ = [100]
LOG = []
CALLS = {}

SAM = "15550001111@s.whatsapp.net"
MIA = "15550002222@s.whatsapp.net"
CLUB = "120363000000001@g.us"
MUM = "15550003333@s.whatsapp.net"
OLD = "15550004444@s.whatsapp.net"

ARCH = "15550005555@s.whatsapp.net"
# jid: [name, unread, ts, last, is_group, flags, draft]
CHATS = {
    SAM: ["Sam Carter", 2, NOW - 300, "See you at 6? \U0001F44D", 0, "po", ""],
    CLUB: ["Retro Phone Club", 5, NOW - 1200, "Mia: the N79 still rocks", 1, "", ""],
    MIA: ["Mia Chen", 0, NOW - 90000, "[image]", 0, "t", ""],
    MUM: ["Mum \u2764\ufe0f", 0, NOW - 3 * 86400, "Call me when you land", 0, "",
          "Landed safely \U0001F60A"],
    OLD: ["Dev\tTeam", 0, NOW - 30 * 86400, "Build is green\nship it", 0, "m", ""],
    ARCH: ["Old Landlord", 0, NOW - 60 * 86400, "Keys are under the mat", 0, "a", ""],
}
MSGS = {SAM: [], CLUB: [], MIA: [], MUM: [], OLD: [], ARCH: []}
UPLOADS = []
CONTACTS = [(SAM, "Sam Carter", "15550001111", "Busy"), (MIA, "Mia Chen", "15550002222", "Hey there!"),
            (MUM, "Mum \u2764\ufe0f", "15550003333", ""), ("15550006666@s.whatsapp.net", "Zoe Park",
                                                        "15550006666", "At the gym \U0001F4AA")]
MEMBERS = [("15550009999@s.whatsapp.net", "You", "super"), ("15550002222@s.whatsapp.net", "Mia Chen", "admin"),
           ("15550007777@s.whatsapp.net", "Leo Brandt", ""), (SAM, "Sam Carter", ""),
           ("15550008888@s.whatsapp.net", "Ana Silva", "")]
ME = {"name": "Retro Fan", "about": "Texting from a Nokia N79", "number": "15550009999"}
STATUSES = {MIA: [("ST1", NOW - 3600, "t", "Coffee time \u2615"), ("ST2", NOW - 1800, "i", "Sunset")],
            SAM: [("ST3", NOW - 7200, "t", "New phone, who dis \U0001F4F1")]}


def add(jid, me, ts, text, kind="t", sender="", status=3, mid=None, qid="", qtext="", reacts="",
        flags="", extra=""):
    if mid is None:
        mid = "M%d" % (sum(len(v) for v in MSGS.values()) + 1)
    MSGS[jid].append([mid, me, ts, status, sender, kind, text, qid, qtext, reacts, flags, extra])
    return mid


def find(mid):
    for jid, ms in MSGS.items():
        for m in ms:
            if m[0] == mid:
                return jid, m
    return None, None


for i in range(28):
    add(SAM, i % 3 == 0, NOW - 86400 - 7200 + i * 60,
        "Message number %d about the old phone, with a few more words to wrap" % i)
for me, text in [(0, "Hey! Did the N79 arrive?"), (1, "Yes, this morning. Battery is still good"),
                 (0, "Nice \U0001F600 what are you running on it?"),
                 (1, "WhatsApp, through a tiny relay on my PC. Plain HTTP, no TLS needed"),
                 (0, "Wait, really? On Symbian?"), (1, "Really. Python for S60 1.4.5"),
                 (0, "Haha amazing"), (0, "Send me a photo of it later"),
                 (1, "Will do"), (0, "Are you coming to the meetup?"),
                 (1, "Probably, if work ends on time"), (0, "Cool")]:
    add(SAM, me, NOW - 3600 + len(MSGS[SAM]) * 60, text)
add(SAM, 1, NOW - 400, "Are we still on for tonight?", status=2, qid="M30",
    qtext="Sam Carter: Are you coming to the meetup?")
add(SAM, 0, NOW - 300, "See you at 6? \U0001F44D", reacts="\u2764\ufe0f1 \U0001F6022", flags="s")
for m in MSGS[SAM]:
    if m[6] == "Haha amazing":
        m[9] = "\U0001F6023 \U0001F44D1"
    if m[6].startswith("WhatsApp, through"):
        m[10] = "s"
add(CLUB, 0, NOW - 86400 - 500, "Who still has an N82?", sender="Leo")
add(CLUB, 1, NOW - 3000, "Me! Running RetroWA on it", status=3)
add(CLUB, 0, NOW - 2000, "[image]", kind="i", sender="Mia", mid="IMG1")
add(CLUB, 0, NOW - 1200, "the N79 still rocks", sender="Mia")
add(MIA, 0, NOW - 99000, "Check this out \U0001F60D", flags="f")
add(MIA, 0, NOW - 98000, "[audio]", kind="a", mid="VOICE1", extra="7")
add(MIA, 1, NOW - 97500, "Nice voice note! Here is mine", qid="VOICE1", qtext="Mia Chen: Voice message 0:07",
    reacts="\U0001F44D")
add(MIA, 0, NOW - 97000, "[sticker]", kind="s", mid="STK1")
add(MIA, 0, NOW - 96000, "report-final.pdf", kind="d", mid="DOC1", extra="report-final.pdf,245760",
    flags="m")
add(MIA, 0, NOW - 95500, "[video]", kind="v", mid="VID1", extra="12", flags="m")
add(MIA, 0, NOW - 95000, "[location]", kind="l", mid="LOC1", extra="52.520008,13.404954,Berlin Hbf")
add(MIA, 0, NOW - 94500, "[contact]", kind="c", mid="CON1", extra="Zoe Park,+15550006666")
add(MIA, 0, NOW - 94000, "Lunch where?\n1. Pizza\n2. Sushi", flags="p")
add(MIA, 1, NOW - 93500, "This message was deleted", flags="d")
add(MIA, 1, NOW - 93000, "Fixed the typo, see https://example.com/n79", flags="e")
add(MIA, 0, NOW - 90000, "[image]", kind="i", mid="IMG2")
add(ARCH, 0, NOW - 60 * 86400, "Keys are under the mat")
add(MUM, 0, NOW - 3 * 86400, "Call me when you land")
add(OLD, 0, NOW - 30 * 86400, "Build is green\nship it")


def esc(v):
    return str(v).replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


def line(*f):
    return "\t".join(esc(x) for x in f) + "\n"


def event(typ, jid="", mid="", extra=""):
    with LOCK:
        SEQ[0] += 1
        EVENTS.append((SEQ[0], typ, jid, mid, extra))
        LOCK.notify_all()


def qr_modules(n=29):
    """A QR-looking 29x29 module grid: three finder squares, random data."""
    import random
    rnd = random.Random(79)
    m = [[rnd.random() < 0.5 for x in range(n)] for y in range(n)]
    for ox, oy in ((0, 0), (n - 7, 0), (0, n - 7)):
        for y in range(-1, 8):
            for x in range(-1, 8):
                if 0 <= ox + x < n and 0 <= oy + y < n:
                    ring = max(abs(x - 3), abs(y - 3))
                    m[oy + y][ox + x] = ring in (0, 1, 3)
    return m


def png(w, h):
    """Black-on-white QR-like PNG (stands in for the real QR code)."""
    m = qr_modules()
    scale = 8
    off = (w - len(m) * scale) // 2
    rows = b""
    for y in range(h):
        r = bytearray([0])
        for x in range(w):
            mx, my = (x - off) // scale, (y - off) // scale
            black = 0 <= mx < len(m) and 0 <= my < len(m) and m[my][mx]
            r.append(0 if black else 255)
        rows += bytes(r)
    def chunk(t, d):
        c = t + d
        return struct.pack(">I", len(d)) + c + struct.pack(">I", zlib.crc32(c) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


QR = png(240, 240)
THUMB = b"\xff\xd8" + b"thumbnail" * 50 + b"\xff\xd9"
AVATAR = b"\xff\xd8" + b"avatar" * 40 + b"\xff\xd9"
STICKER = None   # PNG, made on first use
AMR = b"#!AMR\n" + b"\x3c" * 4000
VIDEO = b"\x00\x00\x00\x18ftyp3gp4" + b"v" * 5000
MEDIA = b"\xff\xd8" + bytes(range(256)) * 300 + b"\xff\xd9"


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def reply(self, body, ctype="text/plain; charset=utf-8", code=200, extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
        n = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(n) if n > 0 else b""
        tok = q.pop("k", None)
        LOG.append(u.path.lstrip("/") + " " + "&".join("%s=%s" % (k, q[k]) for k in sorted(q)) +
                   " len=%d" % len(body))
        if tok != self.server.token:
            return self.reply("forbidden\n", code=403)
        if u.path != "/upload":
            return self.reply("err\tmethod\n", code=405)
        if n <= 0:
            return self.reply("err\tcontent-length required\n", code=411)
        jid = q.get("jid")
        if jid not in MSGS:
            return self.reply(line("err", "no such chat"))
        UPLOADS.append(len(body))
        kind = {"image": "i", "audio": "a", "ptt": "a", "video": "v", "document": "d"}[q["kind"]]
        extra = ""
        if kind == "d":
            extra = "%s,%d" % (q.get("name", "file"), len(body))
        elif kind == "a":
            extra = "3"
        text = q.get("caption") or "[%s]" % q["kind"]
        mid = add(jid, 1, int(time.time()), text, kind, status=1, qid=q.get("quote", ""), extra=extra)
        event("msg", jid, mid)
        self.reply(line("ok", mid))

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
        p = u.path.lstrip("/")
        if p == "_log":
            return self.reply("\n".join(LOG) + "\n")
        if p == "_uploads":
            return self.reply("\n".join(str(x) for x in UPLOADS) + "\n")
        if p == "_ctl":
            STATE["state"] = q.get("state", "open")
            STATE["detail"] = q.get("detail", "")
            event("status")
            return self.reply("ok\n")
        if p == "_inject":
            typ = q.get("type", "msg")
            jid = q.get("jid", SAM)
            if typ == "msg":
                me = int(q.get("from_me", "0"))
                mid = add(jid, me, int(time.time()), q.get("text", "hi"), q.get("kind", "t"),
                          q.get("sender", ""), 1)
                c = CHATS[jid]
                c[2] = int(time.time())
                c[3] = q.get("text", "hi")
                if q.get("react"):
                    MSGS[jid][-1][9] = q["react"]
                if not me:
                    c[1] += 1
                event("msg", jid, mid)
                event("chat")
            else:
                event(typ, jid, q.get("id", ""), q.get("extra", ""))
            return self.reply("ok\n")
        tok = q.pop("k", None)
        LOG.append(p + " " + "&".join("%s=%s" % (k, q[k]) for k in sorted(q)))
        if tok != self.server.token:
            return self.reply("forbidden\n", code=403)
        getattr(self, "ep_" + p.replace(".", "_"), self.ep_404)(q)

    def ep_404(self, q):
        self.reply("not found\n", code=404)

    def ep_status(self, q):
        self.reply(line(STATE["state"], STATE["detail"]))

    def ep_qr_png(self, q):
        if STATE["state"] != "qr":
            return self.ep_404(q)
        self.reply(QR, "image/png")

    def ep_pair(self, q):
        if not q.get("phone", "").isdigit():
            return self.reply(line("err", "bad number"))
        self.reply(line("ok", "ABCD1234"))

    def ep_logout(self, q):
        STATE["state"] = "qr"
        self.reply("ok\n")

    def ep_chats(self, q):
        n = min(int(q.get("n", "30")), 50)
        f = q.get("filter", "all")
        rows = sorted(CHATS.items(), key=lambda kv: (-("p" in kv[1][5]), -kv[1][2]))
        if f == "archived":
            rows = [r for r in rows if "a" in r[1][5]]
        else:
            rows = [r for r in rows if "a" not in r[1][5]]
        if f == "unread":
            rows = [r for r in rows if r[1][1] or "u" in r[1][5]]
        elif f == "groups":
            rows = [r for r in rows if r[1][4]]
        elif f == "starred":
            rows = [r for r in rows if any("s" in m[10] for m in MSGS[r[0]])]
        elif f == "fav":
            rows = [r for r in rows if "p" in r[1][5]]
        self.reply("".join(line(j, c[0], c[1], c[2], c[3][:60], c[4], c[5], c[6]) for j, c in rows[:n]))

    def ep_msgs(self, q):
        ms = MSGS.get(q.get("jid"), [])
        n = min(int(q.get("n", "30")), 50)
        if q.get("before"):
            ids = [m[0] for m in ms]
            if q["before"] in ids:
                ms = ms[:ids.index(q["before"])]
        ms = ms[-n:]
        self.reply("".join(line(*m) for m in ms))

    def ep_send(self, q):
        jid = q.get("jid")
        if jid not in MSGS:
            return self.reply(line("err", "no such chat"))
        qtext = ""
        if q.get("quote"):
            qj, qm = find(q["quote"])
            if qm is not None:
                qtext = ("You" if qm[1] else (qm[4] or CHATS[qj][0])) + ": " + qm[6][:60]
        mid = add(jid, 1, int(time.time()), q.get("text", ""), status=1, qid=q.get("quote", ""),
                  qtext=qtext)
        event("msg", jid, mid)
        self.reply(line("ok", mid))

    def ep_read(self, q):
        if q.get("jid") in CHATS:
            CHATS[q["jid"]][1] = 0
        self.reply("ok\n")

    def ep_thumb(self, q):
        if q.get("id") in ("IMG1", "IMG2", "VID1", "ST2"):
            return self.reply(THUMB, "image/jpeg")
        self.ep_404(q)

    def ep_media(self, q):
        if q.get("id") in ("IMG1", "IMG2"):
            return self.reply(MEDIA, "image/jpeg")
        if q.get("id") == "DOC1":
            return self.reply(b"%PDF-1.4 fake" * 100, "application/pdf",
                              extra={"X-Name": urlquote("report-final.pdf")})
        self.ep_404(q)

    def ep_sticker(self, q):
        global STICKER
        if q.get("id") != "STK1":
            return self.ep_404(q)
        if STICKER is None:
            STICKER = png(96, 96)
        self.reply(STICKER, "image/png")

    def ep_audio(self, q):
        if q.get("id") != "VOICE1":
            return self.ep_404(q)
        if q.get("fmt") == "amr":
            return self.reply(AMR, "audio/amr")
        self.reply(b"RIFF" + b"\x00" * 4000, "audio/wav")

    def ep_video(self, q):
        if q.get("id") != "VID1":
            return self.ep_404(q)
        self.reply(VIDEO, "video/3gpp")

    def ep_avatar(self, q):
        if q.get("jid") in (SAM, MIA, CLUB):
            return self.reply(AVATAR, "image/jpeg")
        self.ep_404(q)

    def msg_or_err(self, q):
        jid, m = find(q.get("id", ""))
        if m is None:
            self.reply(line("err", "message not found"))
        return jid, m

    def ep_react(self, q):
        jid, m = self.msg_or_err(q)
        if m is None:
            return
        e = q.get("emoji", "")
        m[9] = (e + "1") if e else ""
        event("reaction", jid, m[0])
        self.reply("ok\n")

    def ep_edit(self, q):
        jid, m = self.msg_or_err(q)
        if m is None:
            return
        m[6] = q.get("text", "")
        m[10] = m[10].replace("e", "") + "e"
        event("edit", jid, m[0])
        self.reply("ok\n")

    def ep_delete(self, q):
        jid, m = self.msg_or_err(q)
        if m is None:
            return
        if q.get("everyone") == "1":
            m[6] = "This message was deleted"
            m[10] = "d"
        else:
            MSGS[jid].remove(m)
        event("delete", jid, m[0])
        self.reply("ok\n")

    def ep_forward(self, q):
        jid, m = self.msg_or_err(q)
        if m is None:
            return
        to = q.get("jid")
        if to not in MSGS:
            return self.reply(line("err", "no such chat"))
        mid = add(to, 1, int(time.time()), m[6], m[5], status=1, flags="f", extra=m[11])
        event("msg", to, mid)
        self.reply(line("ok", mid))

    def ep_star(self, q):
        jid, m = self.msg_or_err(q)
        if m is None:
            return
        m[10] = m[10].replace("s", "") + ("s" if q.get("on") != "0" else "")
        self.reply("ok\n")

    def ep_location(self, q):
        jid = q.get("jid")
        mid = add(jid, 1, int(time.time()), "[location]", "l", status=1,
                  extra="%s,%s,%s" % (q.get("lat"), q.get("lon"), q.get("label", "")))
        event("msg", jid, mid)
        self.reply(line("ok", mid))

    def ep_msginfo(self, q):
        jid, m = self.msg_or_err(q)
        if m is None:
            return
        self.reply(line("delivered", NOW - 390, "Sam Carter") + line("read", NOW - 350, "Sam Carter"))

    def ep_contacts(self, q):
        qq = q.get("q", "").lower()
        rows = [c for c in CONTACTS if qq in c[1].lower() or qq in c[2]]
        self.reply("".join(line(*c) for c in rows))

    def ep_search(self, q):
        qq = q.get("q", "").lower()
        out = "".join(line("chat", j, c[0]) for j, c in CHATS.items() if qq in c[0].lower())
        for j, ms in MSGS.items():
            for m in ms:
                if qq in m[6].lower():
                    out += line("msg", j, m[0], m[2], m[6][:60])
        self.reply(out)

    def ep_msgsearch(self, q):
        qq = q.get("q", "").lower()
        ms = [m for m in MSGS.get(q.get("jid"), []) if qq in m[6].lower()]
        self.reply("".join(line(*m) for m in ms[-30:]))

    def ep_newchat(self, q):
        num = q.get("number", "")
        for j, c in CHATS.items():
            if j.startswith(num + "@"):
                return self.reply(line("ok", j))
        if num == "15550006666":
            j = num + "@s.whatsapp.net"
            CHATS[j] = ["Zoe Park", 0, int(time.time()), "", 0, "", ""]
            MSGS[j] = []
            return self.reply(line("ok", j))
        self.reply(line("err", "not on whatsapp"))

    def ep_chatinfo(self, q):
        jid = q.get("jid")
        if jid not in CHATS:
            return self.reply(line("err", "no such chat"))
        c = CHATS[jid]
        out = line("name", c[0]) + line("about", "" if c[4] else "Hey there! I am using WhatsApp.")
        out += line("number", "" if c[4] else jid.split("@")[0]) + line("jid", jid) + line("avatar", 1)
        if c[4]:
            out += line("desc", "Everything about old Nokia phones. Be nice \U0001F4F1")
            out += line("owner", MEMBERS[0][0]) + line("created", NOW - 400 * 86400)
            out += line("members", len(MEMBERS))
        out += line("muted", int("m" in c[5])) + line("blocked", int("b" in c[5])) + line("ephemeral", 0)
        if c[4]:
            out += "".join(line("member", *m) for m in MEMBERS)
        self.reply(out)

    def ep_chatctl(self, q):
        jid, a = q.get("jid"), q.get("a")
        if jid not in CHATS:
            return self.reply(line("err", "no such chat"))
        c = CHATS[jid]
        flag = {"mute": ("m", 1), "unmute": ("m", 0), "archive": ("a", 1), "unarchive": ("a", 0),
                "pin": ("p", 1), "unpin": ("p", 0), "unread": ("u", 1), "block": ("b", 1),
                "unblock": ("b", 0)}.get(a)
        if flag:
            c[5] = c[5].replace(flag[0], "") + (flag[0] if flag[1] else "")
        elif a == "clear":
            MSGS[jid] = []
        elif a == "delete":
            del CHATS[jid]
        event("chat")
        self.reply("ok\n")

    def ep_group(self, q):
        a = q.get("a")
        if a == "create":
            j = "120363000000099@g.us"
            CHATS[j] = [q.get("v", "Group"), 0, int(time.time()), "", 1, "", ""]
            MSGS[j] = []
            event("chat")
            return self.reply(line("ok", j))
        if a == "invite":
            return self.reply(line("ok", "AbCdEf123"))
        if a == "subject":
            CHATS[q["jid"]][0] = q.get("v", "")
        event("group", q.get("jid", ""))
        self.reply("ok\n")

    def ep_me(self, q):
        self.reply(line("name", ME["name"]) + line("about", ME["about"]) + line("number", ME["number"]))

    def ep_setme(self, q):
        for k in ("name", "about"):
            if k in q:
                ME[k] = q[k]
        self.reply("ok\n")

    def ep_presence(self, q):
        self.reply("ok\n")

    def ep_statuses(self, q):
        self.reply("".join(line(j, CHATS[j][0], len(v), v[-1][1]) for j, v in STATUSES.items()))

    def ep_status_items(self, q):
        self.reply("".join(line(*it) for it in STATUSES.get(q.get("jid"), [])))

    def ep_typing(self, q):
        self.reply("ok\n")

    def ep_rejectcall(self, q):
        CALLS[q.get("id")] = "rejected"
        self.reply("ok\n")

    def ep_poll(self, q):
        since = int(q.get("since", "0"))
        wait = min(int(q.get("wait", "25")), 30)
        end = time.time() + wait
        with LOCK:
            while not [e for e in EVENTS if e[0] > since] and time.time() < end:
                LOCK.wait(max(0.01, end - time.time()))
            evs = [e for e in EVENTS if e[0] > since]
            head = SEQ[0]
        self.reply(line("head", head) + "".join(line(*e) for e in evs))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18301)
    ap.add_argument("--token", default="secret")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--thumb", help="real JPEG to serve as thumbnail (for previews)")
    ap.add_argument("--avatar", help="real JPEG to serve as avatar (for previews)")
    ap.add_argument("--sticker", help="real PNG to serve as sticker (for previews)")
    a = ap.parse_args()
    global THUMB, AVATAR, STICKER
    if a.thumb:
        THUMB = open(a.thumb, "rb").read()
    if a.avatar:
        AVATAR = open(a.avatar, "rb").read()
    if a.sticker:
        STICKER = open(a.sticker, "rb").read()
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer((a.host, a.port), H)
    srv.daemon_threads = True
    srv.token = a.token
    print("fake relay on http://%s:%d/ token %s" % (a.host, a.port, a.token), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
