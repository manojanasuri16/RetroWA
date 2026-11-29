# RetroWA: a small WhatsApp client for S60 3rd Edition phones (Nokia N79 FP2,
# N82 FP1, 240x320) with Python for S60 1.4.5 (Python 2.2). The phone talks
# plain HTTP to a RetroWA relay (the relay holds the WhatsApp linked-device
# session); see ../PROTOCOL.md for the RW/1 and RW/2 text protocol.
#
# Modules: rwproto (protocol, HTTP), rwemoji (fonts, emoji pictures), rwui
# (drawing, a mix-in of App), rwmedia (media, uploads, recorder, camera,
# file picker; a mix-in of App) and this file (the app: requests, poll,
# chats, messages, actions, info, settings, keys).
#
# Networking is single-threaded: PyS60 sockets only work on the main thread,
# so every request uses e32socket's callback forms and the long poll simply
# stays pending while the UI keeps running (same design as RetroTele).
# Python 2.2: no sets, sorted(), enumerate(), generators, conditional
# expressions, step slices or "with"; ASCII source only; substring tests use
# find(). Run tools/check_py22.py and tools/check_ints.py before building.
import sys
import os
import time
import types
import socket
import e32
import appuifw
import graphics
import key_codes

import rwproto
import rwemoji
import rwui
import rwmedia
from rwproto import to_u, to_b
from rwui import DOT, GAP

VERSION = u"0.4.0"   # build_sis.sh reads this; bump on every change
APP = u"RetroWA"
CFG_DIR = "C:\\Data\\retrowa\\"
MEDIA_DIRS = ["E:\\Images\\RetroWA\\", "C:\\Data\\Images\\RetroWA\\"]
LOG_DIRS = ["E:\\", "C:\\Data\\", "C:\\"]
DEFAULT_URL = "http://192.168.1.100:1760/"


def _asset_dirs():
    """Where emoji.txt and the sheets are: next to the installed modules."""
    out = []
    try:
        d = os.path.dirname(os.path.abspath(rwproto.__file__))
        sep = "\\"
        if d.find("/") >= 0:
            sep = "/"
        out.append(d + sep)
    except:
        pass
    for drv in ["C", "E"]:
        out.append(drv + ":\\private\\e7a3d5f2\\")
    return out


ASSET_DIRS = _asset_dirs()

# ---------------------------------------------------------------- logging

_log = [None]


def log(msg):
    if _log[0] is None:
        for d in LOG_DIRS:
            try:
                name = d + "retrowa_log.txt"
                mode = "a"
                try:
                    if os.path.getsize(name) > 60000:
                        mode = "w"
                except:
                    pass
                _log[0] = open(name, mode)
                break
            except:
                pass
        if _log[0] is None:
            _log[0] = 0
    if not _log[0]:
        return
    try:
        _log[0].write(time.strftime("%H:%M:%S ") + to_b(msg) + "\n")
        _log[0].flush()
    except:
        pass


def err_text():
    try:
        return to_u(str(sys.exc_info()[1]))
    except:
        return u"error"


def log_exc(where):
    t = str(sys.exc_info()[1])
    try:
        import traceback
        t = "".join(traceback.format_exception(sys.exc_info()[0], sys.exc_info()[1],
                                               sys.exc_info()[2]))
    except:
        pass
    log("ERROR in " + where + ": " + t)


# ---------------------------------------------------------------- phone network
# IMPORTANT (PyS60 e32socket, see RetroSend docs/PYS60-NOTES.md): socket.close()
# stops the network for every socket, so sockets get shutdown(2) and are
# dropped while the app runs; only quitting really closes them.

def is_err(res):
    return (type(res) is types.TupleType and len(res) == 2 and
            type(res[0]) in (types.ClassType, types.TypeType))


def raw(sock):
    return getattr(sock, "_sock", sock)


class PhoneConn:
    def __init__(self, sock, app):
        self.sock = sock
        self.app = app

    def recv(self, on_data):
        def cb(res, on_data=on_data, app=self.app):
            if is_err(res) or res is None:
                res = ""
            app.safe(on_data, res)
        try:
            if self.sock is None:
                raise IOError("closed")
            self.sock.recv(8192, 0, cb)
        except:
            self.app.net.later(0, lambda on_data=on_data: on_data(""))

    def send(self, data, on_done, on_err):
        state = {"data": data}

        def cb(res, self=self, state=state, on_done=on_done, on_err=on_err):
            if is_err(res):
                self.app.safe(on_err, str(res[1]))
                return
            n = len(state["data"])
            if type(res) is types.IntType and res > 0 and res < n:
                n = res
            state["data"] = state["data"][n:]
            if state["data"]:
                self.go(state, cb, on_err)
            else:
                self.app.safe(on_done)
        self.go(state, cb, on_err)

    def go(self, state, cb, on_err):
        try:
            if self.sock is None:
                raise IOError("closed")
            self.sock.send(state["data"], 0, cb)
        except:
            self.app.safe(on_err, str(sys.exc_info()[1]))

    def close(self):
        s = self.sock
        self.sock = None
        if s is not None:
            try:
                s.shutdown(2)
            except:
                pass


class PhoneTimer:
    """One Ao_timer; cancel() also forgets it, so finished requests leave
    nothing behind."""
    def __init__(self, net, seconds, func):
        self.net = net
        self.func = func
        self.t = e32.Ao_timer()
        net.timers.append(self)
        self.t.after(seconds, self.fire)

    def forget(self):
        try:
            self.net.timers.remove(self)
        except:
            pass

    def fire(self):
        self.forget()
        self.net.app.safe(self.func)

    def cancel(self):
        self.forget()
        try:
            self.t.cancel()
        except:
            pass


class PhoneNet:
    """Callback sockets and Ao_timers, all on the main thread."""
    def __init__(self, app):
        self.app = app
        self.timers = []
        self.socks = []

    def later(self, seconds, func):
        return PhoneTimer(self, seconds, func)

    def connect(self, host, port, on_ok, on_err):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        except:
            msg = str(sys.exc_info()[1])
            self.later(0, lambda on_err=on_err, msg=msg: on_err(msg))
            return
        self.socks.append(s)
        if len(self.socks) > 8:
            del self.socks[0]

        def cb(res, self=self, s=s, on_ok=on_ok, on_err=on_err):
            if is_err(res):
                self.app.safe(on_err, str(res[1]))
                return
            self.app.safe(on_ok, PhoneConn(raw(s), self.app))
        try:
            raw(s).connect((host, port), cb)
        except:
            msg = str(sys.exc_info()[1])
            self.later(0, lambda on_err=on_err, msg=msg: on_err(msg))

    def close_all(self):
        for t in self.timers[:]:
            try:
                t.cancel()
            except:
                pass
        self.timers = []
        for s in self.socks:
            try:
                s.close()
            except:
                pass
        self.socks = []


# ---------------------------------------------------------------- settings

CFG_ORDER = ["url", "tok", "apid", "notify", "beep", "dl", "font", "emoji", "theme"]


def load_cfg():
    cfg = {"url": "", "tok": "", "apid": None}
    try:
        f = open(CFG_DIR + "retrowa.cfg", "r")
        for ln in f.read().split("\n"):
            i = ln.find("=")
            if i < 0:
                continue
            k, v = ln[:i].strip(), ln[i + 1:].strip()
            if k == "apid":
                try:
                    cfg["apid"] = int(v)
                except:
                    pass
            elif k:
                cfg[k] = v
        f.close()
    except:
        pass
    return cfg


def save_cfg(cfg):
    try:
        if not os.path.exists(CFG_DIR):
            os.makedirs(CFG_DIR)
        f = open(CFG_DIR + "retrowa.cfg", "w")
        for k in CFG_ORDER:
            if k == "apid":
                if cfg["apid"] is not None:
                    f.write("apid=" + str(cfg["apid"]) + "\n")
            elif cfg.has_key(k):
                f.write(k + "=" + str(cfg[k]) + "\n")
        f.close()
    except:
        log("save cfg failed: " + str(sys.exc_info()[1]))


def media_dir():
    for d in MEDIA_DIRS:
        try:
            if d[1:2] != ":" or os.path.exists(d[:3]):
                if not os.path.exists(d):
                    os.makedirs(d)
                return d
        except:
            pass
    return MEDIA_DIRS[-1]


def beep_wav():
    """Two short beeps as an 8 kHz 8-bit WAV (built once, kept in CFG_DIR)."""
    import struct
    hi = "\xb4\xb4\xb4\x4c\x4c\x4c"
    hi2 = "\xb4\xb4\x4c\x4c\x4c"
    data = hi * 130 + "\x80" * 500 + hi2 * 170
    fmt = struct.pack("<hhllhh", 1, 1, 8000, 8000, 1, 8)
    return ("RIFF" + struct.pack("<l", 36 + len(data)) + "WAVE" + "fmt " +
            struct.pack("<l", 16) + fmt + "data" + struct.pack("<l", len(data)) + data)


# ---------------------------------------------------------------- the app

TOAST_S = 4
QUICK = [0x1F44D, 0x2764, 0x1F602, 0x1F62E, 0x1F622, 0x1F64F]
# emoji that WhatsApp sends with a variation selector
VS16 = {0x2764: 1, 0x263A: 1, 0x2639: 1, 0x270C: 1, 0x261D: 1, 0x2600: 1, 0x2601: 1}


def emoji_utf8(cp):
    s = rwproto.utf8_of(cp)
    if VS16.has_key(cp):
        s = s + rwproto.utf8_of(0xFE0F)
    return s


class App(rwui.Draw, rwmedia.Media):
    CHIPS = [("all", u"All"), ("unread", u"Unread"), ("fav", u"Favourites"),
             ("groups", u"Groups")]
    QUICK = QUICK

    def __init__(self, net=None):
        self.lock = e32.Ao_lock()
        if net is None:
            net = PhoneNet(self)
        self.net = net
        self.version = VERSION
        self.cfg = load_cfg()
        rwemoji.set_font_size(to_int(self.cfg.get("font", "1"), 1))
        rwui.set_theme(self.cfg.get("theme", "d"))
        rwemoji.enable(self.cfg.get("emoji", "1") != "0")
        for d in ASSET_DIRS:
            if rwemoji.load(d):
                break
        self.off = rwproto.local_offset()
        self.running = 1
        self.screen = None
        self.state = ""          # relay /status state
        self.detail = ""
        self.me = ""
        self.net_err = u""
        self.lost = 0            # long poll failing
        self.chats = []
        self.key_busy = 0
        self.last_actions = None
        self.acting = {}             # RW/2 actions in flight (no double sends)
        self.conv_return = None      # list to go back to from a chat opened there
        self.tab = 0                 # filter chip
        self.btab = 0                # bottom tab: chats, updates, calls
        self.in_arch = 0             # showing the Archived chats
        self.arch_n = 0
        self.cfocus = None           # None, "search" or "arch" (rows above the chats)
        self.lastinfo = {}           # jid -> (ts, from me, status) of the last message
        self.li_busy = 0
        self.li_fail = {}
        self.members_line = u""
        self.call_log = []           # (name, ts, jid) of WhatsApp calls received
        self.st_rows = []
        self.st_latest = 0
        self.st_seen = 0
        self.wall = None
        self.av_under = 0
        self.tab_cache = {}
        self.seen_unread = {}
        self.chats_busy = 0
        self.chats_again = 0
        self.csel = 0
        self.ctop = 0
        self.cvis = []
        self.jid = None
        self.chat = None
        self.msgs = []
        self.msel = 0
        self.mtop = 0
        self.mys = []
        self.mhs = []
        self.mtotal = 0
        self.follow = 1
        self.mfit = 0
        self.no_older = 0
        self.loading = 0
        self.older_busy = 0
        self.want_msg = None
        self.thumbs = {}
        self.thumb_order = []
        self.thumb_fail = {}
        self.thumb_busy = 0
        self.thumb_sched = 0
        self.vis = []
        self.typing = 0
        self.typing_gen = 0
        self.typing_at = {}
        self.presence = ""
        self.q = []
        self.req = None
        self.bq = []
        self.breq = None
        self.breq_last = None
        self.since = -1
        self.poll_req = None
        self.polling = 0
        self.poll_wait = 5
        self.qr = None
        self.qr_timer = None
        self.pair_code = ""
        self.toast = u""
        self.toast_gen = 0
        self.banner = None
        self.calls = {}
        self.local_n = 0
        self.busy = u""
        self.token_warned = 0
        self.sound = None
        self.notes = 0           # notifications given (tests read it)
        self.focused = 1
        self.reply_to = None
        self.clipboard = u""
        self.mm = None
        self.grid = None
        self.lst = None
        self.lst_stack = []
        self.viewer = None
        self.story = None
        self.player = None
        self.rec = None
        self.cam = None
        self.camera = None
        self.fp = None
        self.av = {}
        self.av_order = []
        self.av_fail = {}
        self.av_want = []
        self.av_busy = 0
        self.masks = {}
        self.dl_busy = {}
        self.opened = []
        self.canvas = None
        self.buf = None
        self.ap_ready = 0
        self.canvas = appuifw.Canvas(redraw_callback=self.on_redraw)
        c = self.canvas
        c.bind(key_codes.EKeyUpArrow, lambda self=self: self.key("up"))
        c.bind(key_codes.EKeyDownArrow, lambda self=self: self.key("down"))
        c.bind(key_codes.EKeyLeftArrow, lambda self=self: self.key("left"))
        c.bind(key_codes.EKeyRightArrow, lambda self=self: self.key("right"))
        c.bind(key_codes.EKeySelect, lambda self=self: self.key("select"))
        try:
            for n in ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9"):
                c.bind(getattr(key_codes, "EKey" + n), lambda self=self, n=n: self.key(n))
        except:
            pass
        appuifw.app.body = c
        try:
            appuifw.app.focus = self.app_focus
        except:
            pass

    # ------------------------------------------------------------ plumbing

    def cfg_dir(self):
        return CFG_DIR

    def media_dirs(self):
        return MEDIA_DIRS

    def log(self, msg):
        log(msg)

    def log_exc(self, where):
        log_exc(where)

    # ------------------------------------------------------------ menus, safety
    # Every Options menu and popup goes through set_menu() / choose(): at most
    # six entries, the rest under a final "More", and every callback runs in
    # run_safe(), which logs any error with the screen name and brings the app
    # back to a working screen instead of leaving it stuck.

    TOP_MAX = 6

    def run_safe(self, f, what=""):
        try:
            f()
        except:
            log_exc("%s on screen %s" % (to_b(what), str(self.screen)))
            self.recover()

    def recover(self):
        try:
            self.key_busy = 0
            if self.state == "open" or self.screen in ("conv", "list", "grid", "rec", "cam",
                                                       "view", "story", "chats"):
                self.lst = None
                self.lst_stack = []
                self.mm = None
                self.show_chats()
            else:
                self.redraw()
            self.flash(u"Sorry, that did not work")
        except:
            log_exc("recover")

    def guarded(self, f, what):
        return lambda self=self, f=f, what=what: self.run_safe(f, what)

    def split_more(self, items):
        """(top, rest): at most TOP_MAX entries on top, the rest under More."""
        out = []
        for it in items:
            if it is not None:
                out.append(it)
        if len(out) <= self.TOP_MAX:
            return out, []
        return out[:self.TOP_MAX - 1], out[self.TOP_MAX - 1:]

    def set_menu(self, items, back):
        """Options menu (left softkey) and Back (right softkey) of a screen.
        An item's value is a callback or a list of (label, callback) (a
        submenu)."""
        top, rest = self.split_more(items)
        menu = []
        for lab, f in top:
            menu.append((lab, self.menu_value(f, lab)))
        if rest:
            sub = []
            for lab, f in rest:
                sub.append((lab, self.guarded(f, lab)))
            menu.append((u"More", tuple(sub)))
        a = appuifw.app
        a.menu = menu
        a.exit_key_handler = self.guarded(back, "back")

    def menu_value(self, f, lab):
        if type(f) in (types.ListType, types.TupleType):
            sub = []
            for l2, f2 in f:
                sub.append((l2, self.guarded(f2, l2)))
            return tuple(sub)
        return self.guarded(f, lab)

    def choose(self, title, items):
        """A popup list (Select picks, Back cancels) with More for long lists."""
        top, rest = self.split_more(items)
        labels = []
        for lab, f in top:
            labels.append(lab)
        if rest:
            labels.append(u"More")
        if not labels:
            return
        i = appuifw.popup_menu(labels, title[:30])
        if i is None or i < 0 or i >= len(labels):
            return
        if rest and i == len(top):
            self.choose(title, rest)
            return
        self.run_safe(top[i][1], top[i][0])

    def safe(self, func, *args):
        try:
            apply(func, args)
        except:
            log_exc(str(getattr(func, "__name__", "callback")))

    def later(self, sec, func):
        return self.net.later(sec, func)

    def app_focus(self, fg):
        self.focused = fg and 1 or 0

    def start(self):
        log("RetroWA " + to_b(VERSION) + " starting")
        if not self.cfg["url"] or not self.cfg["tok"]:
            self.show_setup()
            self.later(0.3, self.edit_setup)
            return
        self.connect()

    def run(self):
        self.start()
        self.lock.wait()

    def quit(self):
        log("quit")
        self.running = 0
        self.stop_voice()
        if self.rec is not None:
            try:
                self.rec["sound"].stop()
            except:
                pass
        if self.poll_req is not None:
            self.poll_req.abort()
        if self.req is not None:
            self.req.abort()
        if self.breq is not None:
            self.breq.abort()
        try:
            self.net.close_all()
        except:
            pass
        appuifw.app.exit_key_handler = None
        self.lock.signal()

    def setup_ap(self, force=0):
        if not hasattr(socket, "access_point"):
            return 1           # PC tests
        if self.ap_ready and not force:
            return 1
        if force or self.cfg["apid"] is None:
            try:
                apid = socket.select_access_point()
            except:
                apid = None
            if apid is None:
                return 0
            self.cfg["apid"] = int(apid)
            save_cfg(self.cfg)
        try:
            apo = socket.access_point(self.cfg["apid"])
            socket.set_default_access_point(apo)
            try:
                apo.start()
                log("access point up, ip " + str(apo.ip()))
            except:
                log("ap start: " + str(sys.exc_info()[1]))
            self.ap_ready = 1
            return 1
        except:
            log("ap: " + str(sys.exc_info()[1]))
            self.cfg["apid"] = None
            return 0

    # ------------------------------------------------------------ requests
    # Normal requests go one at a time through a queue (small heap, few socket
    # slots); big transfers (uploads, saving media, voice notes, videos) have
    # their own one-at-a-time "bulk" lane so chats stay usable meanwhile; the
    # long poll has its own connection.

    def request(self, ep, params, on_ok, on_err=None, sink=None, raw=0,
                timeout=30, front=0, bulk=0, body=None):
        item = (ep, params, on_ok, on_err, sink, raw, timeout, body)
        q = self.q
        if bulk:
            q = self.bq
        if front:
            q.insert(0, item)
        else:
            q.append(item)
        self.pump()

    def pending(self, ep, key=None):
        for it in self.q:
            if it[0] == ep and (key is None or it[1] == key):
                return 1
        return 0

    def ignore(self, *a):
        pass

    def fire(self, ep, params):
        """A request whose answer does not matter."""
        self.request(ep, params, self.ignore, self.ignore)

    def pump(self):
        if not self.running:
            return
        if self.req is None and self.q:
            self.req = self.start_req(self.q.pop(0), 0)
        if self.breq is None and self.bq:
            self.breq = self.start_req(self.bq.pop(0), 1)

    def start_req(self, item, bulk):
        ep, params, on_ok, on_err, sink, rawmode, timeout, body = item
        url = rwproto.make_url(self.cfg["url"], ep, params, self.cfg["tok"])
        desc = ep
        for k, v in params:
            if k not in ("text", "caption", "name", "about", "label"):
                desc = desc + " " + k + "=" + to_b(v)[:40]
        log("-> " + desc)
        holder = [None]

        def finished(self=self, bulk=bulk):
            if bulk:
                self.breq = None
            else:
                self.req = None

        def done(status, ctype, data, self=self, on_ok=on_ok, on_err=on_err,
                 rawmode=rawmode, desc=desc, finished=finished, holder=holder, bulk=bulk):
            finished()
            if bulk:
                self.breq_last = holder[0]
            self.net_err = u""
            log("<- %s %d %d bytes" % (desc, status, len(data)))
            if status == 403:
                self.bad_token()
            elif status != 200:
                if on_err is not None:
                    self.safe(on_err, "relay answered %d" % status)
            elif rawmode:
                self.safe(on_ok, ctype, data)
            else:
                self.safe(on_ok, data)
            self.pump()

        def err(msg, self=self, on_err=on_err, desc=desc, finished=finished):
            finished()
            log("<- " + desc + " failed: " + to_b(msg))
            self.net_err = to_u(msg)
            if on_err is not None:
                self.safe(on_err, msg)
            else:
                self.flash(u"Relay: " + to_u(msg))
            self.pump()
        limit = 300000
        if sink is not None:
            limit = 600000
        r = rwproto.HttpGet(self.net, url, done, err, sink, timeout, limit, None, body)
        holder[0] = r
        return r

    def bad_token(self):
        log("relay refused the token")
        self.state = "token"
        if not self.token_warned:
            self.token_warned = 1
            appuifw.note(u"The relay refused the token. Check Setup.", "error")
            self.show_setup()

    def act(self, ep, params, done_text, then=None):
        """An RW/2 action: ok -> toast done_text and then(value). The same
        action is not sent twice while the first one is still on its way."""
        key = ep + repr(params)
        if self.acting.has_key(key):
            self.flash(u"Please wait...")
            return
        self.acting[key] = 1

        def fin(self=self, key=key):
            if self.acting.has_key(key):
                del self.acting[key]

        def bad(msg, self=self, fin=fin):
            fin()
            self.flash(u"Relay: " + to_u(msg))

        def ok(body, self=self, done_text=done_text, then=then, fin=fin):
            fin()
            good, v = rwproto.parse_ok(body)
            if good:
                if done_text:
                    self.flash(done_text)
                if then is not None:
                    then(v)
            else:
                appuifw.note(u"Failed: " + to_u(v), "error")
            self.redraw()
        self.request(ep, params, ok, bad)

    # ------------------------------------------------------------ long poll

    def start_poll(self):
        if self.polling or not self.running or self.state == "token":
            return
        self.polling = 1
        wait = 25
        if self.since < 0:
            wait = 0
        since = self.since
        if since < 0:
            since = 0
        url = rwproto.make_url(self.cfg["url"], "poll",
                               [("since", str(since)), ("wait", str(wait))], self.cfg["tok"])
        self.poll_req = rwproto.HttpGet(self.net, url, self.polled, self.poll_err,
                                        None, wait + 20, 200000)

    def polled(self, status, ctype, body):
        self.polling = 0
        self.poll_req = None
        if not self.running:
            return
        if status == 403:
            self.bad_token()
            return
        if status != 200:
            self.poll_err("relay answered %d" % status)
            return
        try:
            head, evs = rwproto.parse_poll(body)
        except:
            self.poll_err("bad poll answer")
            return
        first = self.since < 0
        restarted = (not first) and head < self.since
        was_lost = self.lost
        self.since = head
        self.poll_wait = 5
        if was_lost or restarted:
            self.lost = 0
            log("poll back (restarted=%d)" % restarted)
            self.refresh()
        elif not first:
            self.handle(evs)
        self.later(0.1, self.start_poll)

    def poll_err(self, msg):
        self.polling = 0
        self.poll_req = None
        if not self.running:
            return
        log("poll failed: " + to_b(msg))
        if not self.lost:
            self.lost = 1
            self.redraw()
        self.later(self.poll_wait, self.start_poll)
        self.poll_wait = min(self.poll_wait * 2, 60)

    def in_conv(self):
        return self.screen in ("conv", "msgmenu", "grid", "rec") and self.jid is not None

    def handle(self, evs):
        need_chats = 0
        status = 0
        cur = 0
        upd = []
        for e in evs:
            t = e.type
            here = (e.jid == self.jid and self.jid is not None)
            if t == "msg":
                need_chats = 1
                if self.lastinfo.has_key(e.jid):
                    del self.lastinfo[e.jid]
                if here and self.in_conv():
                    cur = 1
            elif t in ("chat", "read", "group"):
                need_chats = 1
                if t == "group" and self.screen == "list" and self.lst.get("info") == e.jid:
                    self.later(0.5, lambda self=self, j=e.jid: self.show_info(j, 1))
            elif t in ("reaction", "edit", "delete"):
                if here and self.in_conv():
                    upd.append(e.id)
                if t != "reaction":
                    need_chats = 1
            elif t == "status":
                status = 1
            elif t == "typing":
                if here:
                    self.set_typing(e.extra == "1")
                self.chat_typing(e.jid, e.extra == "1")
            elif t == "presence":
                if here:
                    self.presence = e.extra
                    self.redraw()
                for c in self.chats:
                    if c.jid == e.jid:
                        c.set_flag("o", e.extra == "online")
            elif t == "call":
                self.later(0, lambda self=self, e=e: self.incoming_call(e.id, e.jid, e.extra))
        if status:
            self.check_status()
        if cur:
            self.load_new()
        for mid in upd:
            self.refresh_msg(mid)
        if need_chats and self.state == "open":
            self.load_chats(1)

    def refresh(self):
        self.check_status()
        if self.in_conv():
            self.load_new()

    def set_typing(self, on):
        self.typing = on
        self.typing_gen = self.typing_gen + 1
        if on:
            gen = self.typing_gen

            def off(self=self, gen=gen):
                if self.typing_gen == gen:
                    self.typing = 0
                    self.redraw()
            self.later(12, off)
        self.redraw()

    def chat_typing(self, jid, on):
        if on:
            self.typing_at[jid] = time.time() + 12
            self.later(12.5, self.redraw)
        elif self.typing_at.has_key(jid):
            del self.typing_at[jid]
        if self.screen == "chats":
            self.redraw()

    def is_typing(self, jid):
        t = self.typing_at.get(jid)
        return t is not None and t > time.time()

    # ------------------------------------------------------------ connection

    def connect(self):
        if not self.setup_ap():
            self.show_setup()
            self.flash(u"No Wi-Fi access point chosen")
            return
        self.token_warned = 0
        if self.state == "token":
            self.state = ""
        if self.screen in (None, "setup", "link"):
            self.show_link()
        self.check_status()
        self.start_poll()

    def check_status(self):
        if self.pending("status"):
            return
        self.request("status", [], self.got_status, self.status_err)

    def status_err(self, msg):
        self.state = ""
        self.redraw()

    def got_status(self, body):
        state, detail = rwproto.parse_status(body)
        log("status " + state + " " + detail)
        old = self.state
        self.state = state
        self.detail = detail
        if state == "open":
            self.me = detail
            self.qr = None
            self.pair_code = ""
            if self.screen in (None, "setup", "link"):
                self.show_chats()
            self.load_chats(old == "open")
            return
        if self.screen not in (None, "setup", "link"):
            self.stop_voice()
            self.show_link()
        if state == "qr" and not self.pair_code:
            self.fetch_qr()
        self.arm_qr_timer()
        self.redraw()

    def arm_qr_timer(self):
        if self.qr_timer is not None:
            return

        def tick(self=self):
            self.qr_timer = None
            if self.screen == "link" and self.running:
                self.check_status()
                self.arm_qr_timer()
        self.qr_timer = self.later(20, tick)

    def fetch_qr(self):
        if self.pending("qr.png"):
            return
        path = CFG_DIR + "qr.png"
        try:
            if not os.path.exists(CFG_DIR):
                os.makedirs(CFG_DIR)
            f = open(path, "wb")
        except:
            log("qr file: " + str(sys.exc_info()[1]))
            return

        def ok(ctype, body, self=self, f=f, path=path):
            f.close()
            try:
                img = graphics.Image.open(path)
                w, h = self.canvas.size
                if img.size[0] > w:
                    img = img.resize((w, w), keepaspect=1)
                self.qr = img
            except:
                log("qr open: " + str(sys.exc_info()[1]))
                self.qr = None
            self.redraw()

        def bad(msg, self=self, f=f):
            f.close()
            self.qr = None
            self.redraw()
        self.request("qr.png", [], ok, bad, f.write, 1)

    def pair(self):
        n = appuifw.query(u"Your WhatsApp number with country code (digits only)", "text")
        if not n:
            return
        digits = only_digits(n)
        if len(digits) < 7:
            appuifw.note(u"That does not look like a phone number.", "error")
            return
        self.busy = u"Asking for a code..."
        self.redraw()

        def ok(body, self=self):
            self.busy = u""
            good, v = rwproto.parse_ok(body)
            if good:
                self.pair_code = v.strip()
                self.qr = None
            else:
                appuifw.note(u"Pairing failed: " + to_u(v), "error")
            self.redraw()

        def bad(msg, self=self):
            self.busy = u""
            appuifw.note(u"Pairing failed: " + to_u(msg), "error")
            self.redraw()
        self.request("pair", [("phone", digits)], ok, bad)

    def show_qr_again(self):
        self.pair_code = ""
        self.check_status()
        self.redraw()

    def logout(self):
        if not appuifw.query(u"Unlink RetroWA from WhatsApp?", "query"):
            return

        def ok(body, self=self):
            self.chats = []
            self.tab_cache = {}
            self.state = ""
            self.show_link()
            self.check_status()
        self.request("logout", [], ok)

    # ------------------------------------------------------------ chats

    def tab_key(self):
        if self.in_arch:
            return "archived"
        return self.CHIPS[self.tab][0]

    def show_arch_row(self):
        return (not self.in_arch and self.tab == 0 and self.arch_n > 0 and
                self.screen == "chats")

    def load_arch_count(self):
        if self.pending("chats", [("n", "50"), ("filter", "archived")]):
            return

        def ok(body, self=self):
            n = len(rwproto.parse_chats(body))
            if n != self.arch_n:
                self.arch_n = n
                self.redraw()
        self.request("chats", [("n", "50"), ("filter", "archived")], ok, self.ignore)

    def status_new(self):
        return self.st_latest > self.st_seen

    def load_statuses(self, then=None):
        def ok(body, self=self, then=then):
            self.st_rows = rwproto.parse_statuses(body)
            for jid, name, n, ts in self.st_rows:
                if ts > self.st_latest:
                    self.st_latest = ts
            if then is not None:
                then()
            self.redraw()
        self.request("statuses", [], ok, self.ignore)

    def want_lastinfo(self):
        """Fetches the newest message of visible chats (one at a time) so the
        rows can show our ticks and 'You: ' like WhatsApp."""
        if self.li_busy or self.screen != "chats":
            return
        for i in self.cvis:
            if i >= len(self.chats):
                continue
            c = self.chats[i]
            li = self.lastinfo.get(c.jid)
            if (li is None or li[0] < c.ts - 2) and self.li_fail.get(c.jid) != c.ts:
                self.li_busy = 1
                jid = c.jid
                ts = c.ts

                def ok(body, self=self, jid=jid, ts=ts):
                    self.li_busy = 0
                    ms = rwproto.parse_msgs(body)
                    if ms:
                        m = ms[-1]
                        self.lastinfo[jid] = (m.ts, m.me, m.status)
                        if m.ts < ts - 2:
                            self.li_fail[jid] = ts
                    else:
                        self.li_fail[jid] = ts
                    self.redraw()

                def bad(msg, self=self, jid=jid, ts=ts):
                    self.li_busy = 0
                    self.li_fail[jid] = ts
                self.later(0.05, lambda self=self, jid=jid, ok=ok, bad=bad:
                           self.request("msgs", [("jid", jid), ("n", "1")], ok, bad))
                return

    def load_chats(self, notify=0):
        """Reloads the chat list. A reload asked for while one is on its way
        is not dropped: it runs once more afterwards (keeping the notify)."""
        if self.chats_busy:
            self.chats_again = max(self.chats_again, notify + 1)
            return
        self.chats_busy = 1
        filt = self.tab_key()

        def again(self=self):
            n = self.chats_again
            self.chats_again = 0
            if n:
                self.load_chats(n - 1)

        def ok(body, self=self, notify=notify, filt=filt, again=again):
            self.chats_busy = 0
            new = rwproto.parse_chats(body)
            self.tab_cache[filt] = new
            if filt == self.tab_key():
                self.got_chats(new, notify)
                again()
            else:
                self.chats_again = 0
                self.load_chats(notify)

        def bad(msg, self=self, again=again):
            self.chats_busy = 0
            self.redraw()
            again()
        params = [("n", "30")]
        if filt != "all":
            params.append(("filter", filt))
        self.request("chats", params, ok, bad)
        if filt == "all":
            self.load_arch_count()

    def got_chats(self, new, notify):
        if notify:
            for c in new:
                if c.unread > self.seen_unread.get(c.jid, 0) and not c.has("m") and \
                   not (c.jid == self.jid and self.in_conv()):
                    self.notify(c, c.last)
                    break
        for c in new:
            self.seen_unread[c.jid] = c.unread
        if not self.st_rows and not self.pending("statuses"):
            self.later(1, self.load_statuses)
        sel = None
        if self.csel < len(self.chats):
            sel = self.chats[self.csel].jid
        self.chats = new
        self.csel = 0
        i = 0
        while i < len(new):
            if new[i].jid == sel:
                self.csel = i
            if new[i].jid == self.jid and self.in_conv():
                new[i].unread = 0
                self.chat = new[i]
            i = i + 1
        self.redraw()

    def switch_tab(self, d):
        n = len(self.CHIPS)
        t = self.tab + d
        if t < 0 or t >= n:
            return
        self.tab = t
        self.csel = 0
        self.ctop = 0
        self.cfocus = None
        self.chats = self.tab_cache.get(self.tab_key(), [])
        self.redraw()
        self.load_chats()

    def open_archived(self):
        self.in_arch = 1
        self.cfocus = None
        self.csel = 0
        self.ctop = 0
        self.chats = self.tab_cache.get("archived", [])
        self.show_chats(1)
        self.load_chats()

    def close_archived(self):
        self.in_arch = 0
        self.csel = 0
        self.ctop = 0
        self.chats = self.tab_cache.get(self.tab_key(), [])
        self.show_chats()
        self.load_chats()

    def bottom_tab(self, i):
        """1 Chats, 3 Updates, 9 Calls (the bottom navigation)."""
        if i == 0:
            self.btab = 0
            self.lst = None
            self.lst_stack = []
            self.in_arch = 0
            self.show_chats()
            self.load_chats()
        elif i == 1:
            self.statuses()
        else:
            self.calls_tab()

    def calls_tab(self):
        self.btab = 2
        rows = []
        now = int(time.time())
        i = len(self.call_log) - 1
        while i >= 0:
            who, ts, jid = self.call_log[i]
            grp = "0"
            if jid[-5:] == "@g.us":
                grp = "1"
            rows.append({"t": who, "s": u"Incoming WhatsApp call " + DOT + u" " +
                         rwproto.short_time(ts, now, self.off), "jid": jid, "in_call": 1,
                         "av": rwproto.Chat([jid, to_b(who), "0", "0", "", grp])})
            i = i - 1
        self.lst_stack = []
        self.lst = None
        self.show_list(u"Calls", rows, lambda r, self=self: r and self.open_jid(r["jid"],
                                                                                r["t"]),
                       lambda self=self: self.bottom_tab(0), u"", None,
                       u"No calls yet",
                       [(u"Message caller", lambda self=self: self.list_key("select"))])
        if not rows:
            self.lst["menu"] = []
            self.show_list_again()
        self.lst["nav"] = 2
        self.lst["note"] = (u"WhatsApp calls are not supported yet. Calls you receive "
                            u"pop up so you can reject them, and are listed here.")
        self.redraw()

    def sel_chat(self):
        if self.csel < len(self.chats):
            return self.chats[self.csel]
        return None

    def find_chat(self, jid):
        for lst in [self.chats] + self.tab_cache.values():
            for c in lst:
                if c.jid == jid:
                    return c
        return None

    def open_chat(self, c=None):
        if c is None:
            c = self.sel_chat()
            if c is None:
                return
        if self.loading and self.jid == c.jid and self.screen == "conv":
            return                   # Select pressed twice
        self.stop_voice()
        self.chat = c
        self.jid = c.jid
        self.msgs = []
        self.msel = 0
        self.mtop = 0
        self.follow = 1
        self.no_older = 0
        self.thumbs = {}
        self.thumb_order = []
        self.thumb_fail = {}
        self.typing = 0
        self.presence = ""
        self.reply_to = None
        self.loading = 1
        self.show_conv()
        jid = c.jid
        self.members_line = u""
        if c.group:
            self.load_members(jid)

        def ok(body, self=self, jid=jid):
            if jid != self.jid:
                return
            self.loading = 0
            self.msgs, n = rwproto.merge_msgs([], rwproto.parse_msgs(body))
            self.note_last()
            self.follow = 1
            if self.want_msg is not None:
                self.select_id(self.want_msg)
                self.want_msg = None
            self.redraw()
            self.next_thumb()

        def bad(msg, self=self):
            self.loading = 0
            self.redraw()
        self.request("msgs", [("jid", jid), ("n", "30")], ok, bad)
        if c.unread or c.has("u"):
            c.unread = 0
            c.set_flag("u", 0)
            self.mark_read()
        if not c.group:
            self.fire("presence", [("jid", jid), ("on", "1")])

    def load_members(self, jid):
        def ok(body, self=self, jid=jid):
            if jid != self.jid:
                return
            d, mem = rwproto.parse_kv(body)
            names = []
            you = 0
            for mj, mn, role in mem:
                if mj.split("@")[0] == self.me:
                    you = 1
                    continue
                names.append(mn or u"+" + to_u(mj.split("@")[0]))
            if you:
                names.append(u"You")
            self.members_line = u", ".join(names)
            self.redraw()
        self.request("chatinfo", [("jid", jid)], ok, self.ignore)

    def note_last(self):
        """Remembers the newest message of the open chat for the chat list."""
        if self.jid is not None and self.msgs:
            m = self.msgs[-1]
            self.lastinfo[self.jid] = (m.ts, m.me, m.status)

    def open_jid(self, jid, name=u""):
        c = self.find_chat(jid)
        if c is None:
            grp = "0"
            if jid[-5:] == "@g.us":
                grp = "1"
            c = rwproto.Chat([jid, to_b(name), "0", "0", "", grp])
        ret = None
        if self.screen == "list" and self.lst is not None and self.jid != jid:
            ret = ("list", self.lst, self.lst_stack[:], self.btab)
        elif self.screen == "conv" and self.chat is not None and self.jid != jid:
            m = self.sel_msg()
            mid = None
            if m is not None:
                mid = m.id
            ret = ("chat", self.chat, mid, self.conv_return)
        self.lst_stack = []
        self.lst = None
        self.open_chat(c)
        self.conv_return = ret

    def select_id(self, mid):
        i = 0
        while i < len(self.msgs):
            if self.msgs[i].id == mid:
                self.msel = i
                self.follow = 0
                self.mfit = 1
                return 1
            i = i + 1
        return 0

    def mark_read(self):
        if self.jid is not None and not self.pending("read", [("jid", self.jid)]):
            self.request("read", [("jid", self.jid)], lambda body: None, lambda msg: None)

    def load_new(self):
        if self.jid is None:
            return
        jid = self.jid
        if self.pending("msgs", [("jid", jid), ("n", "15")]):
            return

        def ok(body, self=self, jid=jid):
            if jid != self.jid:
                return
            new = rwproto.parse_msgs(body)
            have = {}
            for m in self.msgs:
                have[m.id] = 1
            incoming = 0
            for m in new:
                if not have.has_key(m.id) and not m.me:
                    incoming = incoming + 1
            self.msgs, n = rwproto.merge_msgs(self.msgs, new)
            self.msgs = rwproto.trim_msgs(self.msgs, 0)
            self.note_last()
            if self.follow:
                self.msel = len(self.msgs)
            if incoming:
                self.typing = 0
                self.beep()
                if self.in_conv():
                    self.mark_read()
            self.redraw()
            self.next_thumb()
        self.request("msgs", [("jid", jid), ("n", "15")], ok, lambda msg: None)

    def refresh_msg(self, mid):
        """Reloads one message (reaction, edit, delete): the message just
        before the next one, or the newest ones."""
        i = 0
        n = len(self.msgs)
        while i < n and self.msgs[i].id != mid:
            i = i + 1
        if i >= n - 1:
            self.load_new()
            return
        jid = self.jid

        def ok(body, self=self, jid=jid):
            if jid != self.jid:
                return
            self.msgs, k = rwproto.merge_msgs(self.msgs, rwproto.parse_msgs(body))
            self.redraw()
        self.request("msgs", [("jid", jid), ("n", "1"), ("before", self.msgs[i + 1].id)], ok,
                     self.ignore)

    def load_older(self):
        if self.older_busy or self.no_older or not self.msgs or self.jid is None:
            return
        self.older_busy = 1
        jid = self.jid
        self.redraw()

        def ok(body, self=self, jid=jid):
            self.older_busy = 0
            if jid != self.jid:
                return
            self.msgs, n = rwproto.merge_msgs(self.msgs, rwproto.parse_msgs(body))
            if n == 0:
                self.no_older = 1
                self.flash(u"No older messages")
            elif self.follow:
                self.msgs = rwproto.trim_msgs(self.msgs, 1)
                self.msel = len(self.msgs)      # still on the input bar
            else:
                self.msel = self.msel + n
                self.mfit = 1
                self.msgs = rwproto.trim_msgs(self.msgs, 1)
                if self.msel >= len(self.msgs):
                    self.msel = len(self.msgs) - 1
            self.redraw()
            self.next_thumb()

        def bad(msg, self=self):
            self.older_busy = 0
            self.redraw()
        self.request("msgs", [("jid", jid), ("n", "20"), ("before", self.msgs[0].id)], ok, bad)

    # ------------------------------------------------------------ sending

    def local_msg(self, kind, text):
        self.local_n = self.local_n + 1
        ts = int(time.time())
        if self.msgs and self.msgs[-1].ts > ts:
            ts = self.msgs[-1].ts
        m = rwproto.Msg(["local%d" % self.local_n, "1", str(ts), "0", "", kind, ""])
        m.text = rwproto.clean_text(text)
        self.msgs.append(m)
        self.follow = 1
        return m

    def quote_text(self, q):
        who = u"You"
        if not q.me:
            who = q.sender or (self.chat is not None and self.chat.name) or u""
        return who + u": " + self.snippet(q)[:60]

    def reply(self, initial=None):
        """Writes a message (Select in a chat) with the phone's own editor; a
        reply quotes self.reply_to."""
        if self.jid is None:
            return
        jid = self.jid
        try:
            self.fire("typing", [("jid", jid), ("on", "1")])
        except:
            pass
        if initial is None and self.chat is not None and self.chat.draft:
            initial = self.chat.draft
        prompt = u"Message"
        if self.reply_to is not None:
            prompt = u"Reply"
        if initial:
            t = appuifw.query(prompt, "text", initial)
        else:
            t = appuifw.query(prompt, "text")
        if not t:
            self.fire("typing", [("jid", jid), ("on", "0")])
            self.reply_to = None
            self.redraw()
            return
        self.send_text(t)

    def send_text(self, t, raw=None):
        jid = self.jid
        t = t[:2000]
        m = self.local_msg("t", t)
        params = [("jid", jid), ("text", t)]
        if raw is not None:
            params = [("jid", jid), ("text", raw)]
        if self.reply_to is not None:
            q = self.reply_to
            params.append(("quote", q.id))
            m.qid = q.id
            m.qtext = self.quote_text(q)
            self.reply_to = None
        if self.chat is not None:
            self.chat.draft = u""
        self.redraw()

        def ok(body, self=self, m=m):
            good, v = rwproto.parse_ok(body)
            if good:
                if v:
                    m.id = v
                if m.status == 0:
                    m.status = 1
                self.note_last()
            else:
                m.status = 9
                self.flash(u"Not sent: " + to_u(v))
            m.lay = None
            self.redraw()

        def bad(msg, self=self, m=m):
            m.status = 9
            m.lay = None
            self.flash(u"Not sent: " + to_u(msg))
            self.redraw()
        self.request("send", params, ok, bad, None, 0, 40)

    def paste(self):
        if not self.clipboard:
            appuifw.note(u"Nothing copied yet. Use Copy text on a message first.", "info")
            return
        self.reply(self.clipboard)

    def sel_msg(self):
        if 0 <= self.msel < len(self.msgs):
            return self.msgs[self.msel]
        return None

    # ------------------------------------------------------------ message actions

    def msg_actions(self, m):
        """(top, more) actions of message m: the obvious media action first,
        then Reply, React, Copy, Forward, Delete (at most 5); the rest goes
        under More."""
        top = []
        more = []
        local = m.id.find("local") == 0
        deleted = m.has("d")
        text = m.text and not deleted and not (m.text[:1] == u"[" and m.text[-1:] == u"]")
        if local:
            if text:
                top.append((u"Copy", lambda self=self, m=m: self.copy_text(m)))
            top.append((u"Delete", lambda self=self, m=m: self.delete(m)))
            return top, []
        if deleted:
            return [(u"Delete", lambda self=self, m=m: self.delete(m))], []
        k = m.kind
        first = None
        if k == "i":
            first = (u"View photo", lambda self=self, m=m: self.view_photo(m))
        elif k == "a":
            lab = u"Play voice note"
            pl = self.player
            if pl is not None and pl["id"] == m.id and pl["on"]:
                lab = u"Pause"
            first = (lab, lambda self=self, m=m: self.play_voice(m))
        elif k == "v":
            first = (u"Play video", lambda self=self, m=m: self.play_video(m))
        elif k == "d":
            first = (u"Open document", lambda self=self, m=m: self.open_doc(m))
        elif k == "l":
            first = (u"Show location", lambda self=self, m=m: self.show_location(m))
        elif k == "c":
            first = (u"Message this contact", lambda self=self, m=m: self.contact_chat(m))
        if first is not None:
            top.append(first)
        top.append((u"Reply", lambda self=self, m=m: self.do_reply(m)))
        top.append((u"React", lambda self=self, m=m: self.react_grid(m)))
        copy = (u"Copy", lambda self=self, m=m: self.copy_text(m))
        if text and first is None:
            top.append(copy)
        elif text:
            more.append(copy)
        top.append((u"Forward", lambda self=self, m=m: self.forward(m)))
        top.append((u"Delete", lambda self=self, m=m: self.delete(m)))
        if m.has("s"):
            more.append((u"Unstar", lambda self=self, m=m: self.star(m, 0)))
        else:
            more.append((u"Star", lambda self=self, m=m: self.star(m, 1)))
        if m.me:
            more.append((u"Info", lambda self=self, m=m: self.msg_info(m)))
        if m.me and k == "t" and not m.has("p"):
            more.append((u"Edit", lambda self=self, m=m: self.edit(m)))
        if rwproto.MEDIA_KINDS.find(k) >= 0:
            more.append((u"Save to card", lambda self=self, m=m: self.save_media(m)))
        link = rwproto.find_link(m.text)
        if link and not deleted:
            more.append((u"Copy link", lambda self=self, link=link: self.copy_link(link)))
        return top, more

    def msg_menu(self, m=None):
        """Select on a message: its action list (Back closes it)."""
        if m is None:
            m = self.sel_msg()
        if m is None:
            return
        top, more = self.msg_actions(m)
        labels = []
        for lab, f in top:
            labels.append(lab)
        if more:
            labels.append(u"More")
        self.last_actions = (labels, more)
        i = appuifw.popup_menu(labels, u"Message")
        if i is None or i < 0 or i >= len(labels):
            return
        if more and i == len(top):
            self.choose(u"More", more)
            return
        self.run_safe(top[i][1], top[i][0])

    # older name
    open_msgmenu = msg_menu

    def do_reply(self, m):
        self.reply_to = m
        self.redraw()
        self.reply()

    def copy_link(self, url):
        self.clipboard = url
        self.flash(u"Link copied. Options > More > Paste puts it in a message.")

    def copy_text(self, m):
        self.clipboard = m.text
        try:
            appuifw.app.set_clipboard(m.text)
        except:
            pass
        self.flash(u"Copied. Options > More > Paste puts it in a message.")

    def react(self, m, cp):
        """cp: codepoint, or 0 to remove our reaction."""
        e = ""
        if cp:
            e = emoji_utf8(cp)

        def done(v, self=self, m=m):
            self.refresh_msg(m.id)
        lab = u"Reaction sent"
        if not cp:
            lab = u"Reaction removed"
        self.act("react", [("id", m.id), ("emoji", e)], lab, done)

    def react_grid(self, m):
        cells = []
        quick = {}
        for cp in QUICK:
            k = rwemoji.index_of(cp)
            if k >= 0:
                cells.append(k)
                quick[k] = 1
        cells.append(-1)
        k = 0
        for cp in rwemoji.codes():
            if not quick.has_key(k):
                cells.append(k)
            k = k + 1
        if len(cells) == 1:
            for cp in QUICK:
                cells.append(-2 - cp)
        self.show_grid(u"React", cells, lambda k, self=self, m=m: self.grid_react(m, k),
                       u"Pick a reaction")

    def grid_react(self, m, k):
        self.show_conv()
        if k == -1:
            self.react(m, 0)
        elif k <= -2:
            self.react(m, -2 - k)
        else:
            self.react(m, rwemoji.code_of(k))

    def emoji_send(self):
        if self.jid is None:
            return
        cells = []
        k = 0
        for cp in rwemoji.codes():
            cells.append(k)
            k = k + 1
        if not cells:
            appuifw.note(u"The emoji pictures are missing from this install.", "info")
            return
        self.show_grid(u"Send emoji", cells, self.grid_send, u"Select sends it")

    def grid_send(self, k):
        self.show_conv()
        cp = rwemoji.code_of(k)
        raw = emoji_utf8(cp)
        self.send_text(rwproto.to_u(raw), raw)

    def edit(self, m):
        t = appuifw.query(u"Edit message", "text", m.text)
        if not t or t == m.text:
            return

        def done(v, self=self, m=m, t=t):
            m.text = rwproto.clean_text(t)
            m.set_flag("e", 1)
            self.redraw()
        self.act("edit", [("id", m.id), ("text", t)], u"Edited", done)

    def delete(self, m):
        opts = [u"Delete for me"]
        if m.me and not m.has("d") and m.id.find("local") != 0:
            opts.append(u"Delete for everyone")
        i = appuifw.popup_menu(opts, u"Delete message?")
        if i is None or i < 0:
            return
        if m.id.find("local") == 0:
            self.drop_msg(m)
            return
        if i == 0:
            self.act("delete", [("id", m.id), ("everyone", "0")], u"Deleted",
                     lambda v, self=self, m=m: self.drop_msg(m))
        else:
            def done(v, self=self, m=m):
                m.set_flag("d", 1)
                self.redraw()
            self.act("delete", [("id", m.id), ("everyone", "1")], u"Deleted for everyone", done)

    def drop_msg(self, m):
        try:
            self.msgs.remove(m)
        except:
            pass
        if self.msel >= len(self.msgs):
            self.msel = len(self.msgs) - 1
        if self.msel < 0:
            self.msel = 0
        self.redraw()

    def star(self, m, on):
        def done(v, self=self, m=m, on=on):
            m.set_flag("s", on)
            self.redraw()
        lab = u"Starred"
        if not on:
            lab = u"Unstarred"
        self.act("star", [("id", m.id), ("on", str(on))], lab, done)

    def forward(self, m):
        chats = self.tab_cache.get("all") or self.chats
        rows = []
        for c in chats:
            rows.append({"t": c.name, "s": c.last, "av": c, "jid": c.jid})

        def pick(r, self=self, m=m):
            if r is None:
                return
            self.back_to_conv()
            self.act("forward", [("id", m.id), ("jid", r["jid"])], u"Forwarded to " + r["t"])
        self.show_list(u"Forward to...", rows, pick, self.back_to_conv, u"Choose a chat")

    def msg_info(self, m):
        rows = []

        def ok(body, self=self, rows=rows):
            names = {"delivered": u"Delivered", "read": u"Read", "played": u"Played"}
            now = int(time.time())
            for what, ts, name in rwproto.parse_msginfo(body):
                sub = names[what] + u" " + rwproto.short_time(ts, now, self.off)
                if ts and rwproto.short_time(ts, now, self.off).find(u":") < 0:
                    sub = sub + u" " + rwproto.hhmm(ts, self.off)
                rows.append({"t": name or names[what], "s": sub, "icon": what})
            if self.screen == "list" and self.lst.get("tag") == "info:" + m.id:
                self.lst["busy"] = 0
                self.redraw()
        self.show_list(u"Message info", rows, None, self.back_to_conv, self.snippet(m),
                       None, u"Not delivered yet")
        self.lst["tag"] = "info:" + m.id
        self.lst["busy"] = 1
        self.request("msginfo", [("id", m.id)], ok)

    def show_location(self, m):
        lat, lon, label = m.location()
        t = lat + u", " + lon
        if label:
            t = label + u"\n" + t
        self.clipboard = lat + u", " + lon
        appuifw.note(t + u"\n(copied)", "info")

    def contact_chat(self, m):
        name, num = m.contact()
        self.new_chat_number(only_digits(num), name)

    # ------------------------------------------------------------ chat options

    def chat_menu(self, c=None):
        if c is None:
            c = self.chat
            if self.screen == "chats":
                c = self.sel_chat()
        if c is None:
            return
        items = []
        if c.has("m"):
            items.append((u"Unmute", lambda self=self, c=c: self.chatctl(c, "unmute")))
        else:
            items.append((u"Mute...", lambda self=self, c=c: self.mute(c)))
        if c.has("a"):
            items.append((u"Unarchive", lambda self=self, c=c: self.chatctl(c, "unarchive")))
        else:
            items.append((u"Archive", lambda self=self, c=c: self.chatctl(c, "archive")))
        if c.has("p"):
            items.append((u"Unpin", lambda self=self, c=c: self.chatctl(c, "unpin")))
        else:
            items.append((u"Pin to top", lambda self=self, c=c: self.chatctl(c, "pin")))
        items.append((u"Chat info", lambda self=self, c=c: self.show_info(c.jid)))
        items.append((u"Mark as unread", lambda self=self, c=c: self.chatctl(c, "unread")))
        items.append((u"Disappearing messages...", lambda self=self, c=c: self.ephemeral(c)))
        if not c.group:
            items.append((u"Block / unblock...", lambda self=self, c=c: self.block(c)))
        items.append((u"Clear chat", lambda self=self, c=c: self.chatctl(c, "clear", "", 1)))
        items.append((u"Delete chat", lambda self=self, c=c: self.chatctl(c, "delete", "", 1)))
        self.choose(c.name[:24], items)

    CTL_DONE = {"mute": u"Muted", "unmute": u"Unmuted", "archive": u"Archived",
                "unarchive": u"Unarchived", "pin": u"Pinned", "unpin": u"Unpinned",
                "unread": u"Marked as unread", "clear": u"Chat cleared",
                "delete": u"Chat deleted", "block": u"Blocked", "unblock": u"Unblocked",
                "ephemeral": u"Disappearing messages set"}
    CTL_FLAG = {"mute": ("m", 1), "unmute": ("m", 0), "archive": ("a", 1),
                "unarchive": ("a", 0), "pin": ("p", 1), "unpin": ("p", 0), "unread": ("u", 1)}

    def chatctl(self, c, a, v="", confirm=0):
        if confirm and not appuifw.query(self.CTL_DONE[a].replace(u"Chat ", u"").capitalize() +
                                         u": " + c.name[:20] + u"?", "query"):
            return
        params = [("jid", c.jid), ("a", a)]
        if v != "":
            params.append(("v", str(v)))

        def done(val, self=self, c=c, a=a):
            fl = self.CTL_FLAG.get(a)
            if fl is not None:
                c.set_flag(fl[0], fl[1])
            if a == "clear" and c.jid == self.jid:
                self.msgs = []
            if a == "delete" and c.jid == self.jid:
                self.back()
                return
            self.load_chats()
        self.act("chatctl", params, self.CTL_DONE[a], done)

    def mute(self, c):
        i = appuifw.popup_menu([u"8 hours", u"1 week", u"Always"], u"Mute notifications")
        if i is None or i < 0:
            return
        self.chatctl(c, "mute", [8, 168, 0][i])

    def ephemeral(self, c):
        i = appuifw.popup_menu([u"Off", u"24 hours", u"7 days", u"90 days"],
                               u"Disappearing messages")
        if i is None or i < 0:
            return
        self.chatctl(c, "ephemeral", [0, 86400, 604800, 7776000][i])

    def block(self, c):
        def ok(body, self=self, c=c):
            d, mem = rwproto.parse_kv(body)
            if d.get("blocked") == "1":
                if appuifw.query(u"Unblock " + c.name[:20] + u"?", "query"):
                    self.chatctl(c, "unblock")
            elif appuifw.query(u"Block " + c.name[:20] + u"?", "query"):
                self.chatctl(c, "block")
        self.request("chatinfo", [("jid", c.jid)], ok)

    # ------------------------------------------------------------ info / profile

    def show_info(self, jid, reload=0):
        c = self.find_chat(jid)
        name = to_u(jid.split("@")[0])
        if c is not None:
            name = c.name
        grp = jid[-5:] == "@g.us"
        head = {"av": rwproto.Chat([jid, to_b(name), "0", "0", "", str(int(grp))]),
                "name": name, "lines": [], "photo": None}
        if not reload or self.screen != "list":
            self.show_list(name, [], self.info_row, self.list_back, u"Contact info", head,
                           u"Loading...", self.info_menu(jid, grp))
        L = self.lst
        L["info"] = jid
        L["busy"] = 1
        if grp:
            L["sub"] = u"Group info"

        def ok(body, self=self, jid=jid, grp=grp, L=L):
            if self.lst is not L:
                return
            d, members = rwproto.parse_kv(body)
            L["busy"] = 0
            L["d"] = d
            hd = L["head"]
            if d.get("name"):
                hd["name"] = rwproto.clean_text(d["name"])
                L["title"] = hd["name"]
            lines = []
            if grp:
                lines.append(u"Group " + DOT + u" %d members" % to_int(d.get("members", "0")))
                about = d.get("desc", "")
            else:
                if d.get("number"):
                    lines.append(u"+" + to_u(d["number"]))
                about = d.get("about", "")
            extra = []
            if d.get("muted") == "1":
                extra.append(u"muted")
            if d.get("blocked") == "1":
                extra.append(u"blocked")
            if to_int(d.get("ephemeral", "0")):
                extra.append(u"disappearing on")
            if extra:
                lines.append(u", ".join(extra))
            hd["lines"] = lines
            hd["about"] = rwproto.clean_text(about)
            rows = []
            if grp:
                hd["section"] = u"%d members" % len(members)
                for mj, mn, role in members:
                    r = {"t": mn or to_u(mj.split("@")[0]), "s": u"+" + to_u(mj.split("@")[0]),
                         "av": rwproto.Chat([mj, to_b(mn), "0", "0", "", "0"]), "jid": mj,
                         "role": role}
                    if mj.split("@")[0] == self.me:
                        r["t"] = u"You"
                    if role in ("admin", "super"):
                        r["r"] = u"Admin"
                    rows.append(r)
            else:
                hd["section"] = u"Chat"
                c = self.info_chat(jid)
                rows = [{"t": u"Message", "s": u"Open the chat", "icon": "msg",
                         "act": lambda self=self, jid=jid: self.open_jid(jid)},
                        {"t": u"Mute notifications", "s": [u"Off", u"On"][d.get("muted") == "1"],
                         "icon": "mute", "act": lambda self=self, c=c: self.chat_menu(c)},
                        {"t": u"Disappearing messages",
                         "s": [u"Off", u"On"][to_int(d.get("ephemeral", "0")) > 0],
                         "icon": "timer", "act": lambda self=self, c=c: self.ephemeral(c)},
                        {"t": u"Search in chat", "s": u"Find a message", "icon": "search",
                         "act": lambda self=self, jid=jid: self.info_search(jid)},
                        {"t": [u"Block", u"Unblock"][d.get("blocked") == "1"] + u" " + hd["name"],
                         "s": u"", "icon": "block", "act": lambda self=self, c=c: self.block(c)}]
            L["rows"] = rows
            L["empty"] = u""
            self.redraw()
        self.request("chatinfo", [("jid", jid)], ok)
        if self.cfg_dl():
            def got(img, L=L):
                L["head"]["photo"] = img
            self.big_avatar(jid, got)

    def info_menu(self, jid, grp):
        c = lambda self=self, jid=jid: self.info_chat(jid)
        m = [(u"Message", lambda self=self, jid=jid: self.open_jid(jid))]
        if grp:
            m = m + [(u"Member options", lambda self=self: self.info_row(self.lst_row())),
                     (u"Add member", lambda self=self, jid=jid: self.group_add(jid)),
                     (u"Chat options", lambda self=self, c=c: self.chat_menu(c())),
                     (u"Rename group", lambda self=self, jid=jid: self.group_text(jid, "subject")),
                     (u"Edit description", lambda self=self, jid=jid: self.group_text(jid, "desc")),
                     (u"Invite link", lambda self=self, jid=jid: self.group_invite(jid)),
                     (u"Leave group", lambda self=self, jid=jid: self.group_leave(jid))]
        else:
            m = m + [(u"Chat options", lambda self=self, c=c: self.chat_menu(c())),
                     (u"Search in chat", lambda self=self, jid=jid: self.info_search(jid))]
        return m

    def info_chat(self, jid):
        c = self.find_chat(jid)
        if c is None:
            grp = "0"
            if jid[-5:] == "@g.us":
                grp = "1"
            c = rwproto.Chat([jid, to_b(self.lst["title"]), "0", "0", "", grp])
        return c

    def info_search(self, jid):
        if self.jid != jid:
            self.open_jid(jid)
        else:
            self.back_to_conv()
        self.search_chat()

    def info_row(self, r):
        if r is not None and r.get("act") is not None:
            r["act"]()
            return
        if r is None or not r.get("jid"):
            return
        jid = self.lst.get("info")
        mj = r["jid"]
        items = [(u"Message " + r["t"][:16], lambda self=self, mj=mj: self.open_jid(mj))]
        if jid is not None and jid[-5:] == "@g.us":
            if r.get("role") in ("admin", "super"):
                items.append((u"Dismiss as admin",
                              lambda self=self, jid=jid, mj=mj: self.group_do(jid, "demote", mj)))
            else:
                items.append((u"Make group admin",
                              lambda self=self, jid=jid, mj=mj: self.group_do(jid, "promote", mj)))
            items.append((u"Remove from group",
                          lambda self=self, jid=jid, mj=mj: self.group_do(jid, "remove", mj, 1)))
        self.choose(r["t"][:24], items)

    def group_do(self, jid, a, v, confirm=0):
        if confirm and not appuifw.query(u"Remove this member?", "query"):
            return
        done = {"promote": u"Now an admin", "demote": u"No longer an admin",
                "remove": u"Removed", "add": u"Added", "subject": u"Group renamed",
                "desc": u"Description changed"}[a]
        self.act("group", [("a", a), ("jid", jid), ("v", v)], done,
                 lambda val, self=self, jid=jid: self.show_info(jid, 1))

    def group_text(self, jid, a):
        cur = u""
        L = self.lst
        if L is not None and L.get("d") is not None:
            if a == "subject":
                cur = rwproto.clean_text(L["d"].get("name", ""))
            else:
                cur = rwproto.clean_text(L["d"].get("desc", ""))
        prompt = u"Group name"
        if a == "desc":
            prompt = u"Group description"
        t = appuifw.query(prompt, "text", cur)
        if t is None:
            return
        self.group_do(jid, a, t)

    def group_add(self, jid):
        n = appuifw.query(u"Phone number(s) with country code, comma separated", "text")
        if not n:
            return
        nums = []
        for p in to_b(n).split(","):
            d = only_digits(p)
            if d:
                nums.append(d)
        if nums:
            self.group_do(jid, "add", ",".join(nums))

    def group_invite(self, jid):
        def got(v, self=self):
            link = to_u(v)
            if link and link.find(u"http") != 0:
                link = u"https://chat.whatsapp.com/" + link
            self.clipboard = link
            appuifw.note(u"Invite link (copied):\n" + link, "info")
        self.act("group", [("a", "invite"), ("jid", jid)], u"", got)

    def group_leave(self, jid):
        if not appuifw.query(u"Leave this group?", "query"):
            return

        def done(v, self=self):
            self.lst_stack = []
            self.show_chats()
            self.load_chats()
        self.act("group", [("a", "leave"), ("jid", jid)], u"You left the group", done)

    def new_group(self):
        s = appuifw.query(u"Group name", "text")
        if not s:
            return
        n = appuifw.query(u"Members: phone numbers with country code, comma separated", "text")
        if not n:
            return
        nums = []
        for p in to_b(n).split(","):
            d = only_digits(p)
            if d:
                nums.append(d)

        def done(v, self=self, s=s):
            self.load_chats()
            if v:
                self.open_jid(v, s)
        self.act("group", [("a", "create"), ("v", s), ("p", ",".join(nums))], u"Group created",
                 done)

    def my_profile(self):
        head = {"av": rwproto.Chat([self.me + "@s.whatsapp.net", "You", "0", "0", "", "0"]),
                "name": u"You", "lines": [u"+" + to_u(self.me)], "photo": None,
                "section": u"Options: edit name or about"}
        self.show_list(u"My profile", [], None, self.list_back, u"WhatsApp profile", head,
                       u"", [(u"Edit name", lambda self=self: self.set_me("name")),
                             (u"Edit about", lambda self=self: self.set_me("about"))])
        L = self.lst
        L["tag"] = "me"
        self.load_me(L)

    def load_me(self, L):
        def ok(body, self=self, L=L):
            d, mem = rwproto.parse_kv(body)
            L["d"] = d
            hd = L["head"]
            if d.get("name"):
                hd["name"] = rwproto.clean_text(d["name"])
            if d.get("number"):
                hd["lines"] = [u"+" + to_u(d["number"])]
            hd["about"] = rwproto.clean_text(d.get("about", ""))
            self.redraw()
        self.request("me", [], ok)

    def set_me(self, what):
        L = self.lst
        cur = u""
        if L is not None and L.get("d"):
            cur = rwproto.clean_text(L["d"].get(what, ""))
        prompt = u"Your name"
        if what == "about":
            prompt = u"About"
        t = appuifw.query(prompt, "text", cur)
        if t is None:
            return
        self.act("setme", [(what, t)], u"Profile saved",
                 lambda v, self=self, L=L: L is not None and self.load_me(L))

    # ------------------------------------------------------------ new chat, search

    def new_chat(self):
        self.choose(u"New chat", [(u"From contacts", self.contacts),
                                  (u"By phone number", self.new_chat_by_number),
                                  (u"New group", self.new_group)])

    def new_chat_by_number(self):
        n = appuifw.query(u"Phone number with country code", "text")
        if n:
            self.new_chat_number(only_digits(n))

    def new_chat_number(self, digits, name=u""):
        if len(digits) < 6:
            appuifw.note(u"That does not look like a phone number.", "error")
            return

        def ok(body, self=self, name=name, digits=digits):
            good, v = rwproto.parse_ok(body)
            if good:
                self.open_jid(v, name or u"+" + to_u(digits))
            else:
                appuifw.note(u"+" + to_u(digits) + u" is not on WhatsApp.", "info")
        self.request("newchat", [("number", digits)], ok)

    def contacts(self):
        q = appuifw.query(u"Search contacts (name or number)", "text")
        if q is None:
            return
        rows = []
        self.show_list(u"Contacts", rows, lambda r, self=self: r and self.open_jid(r["jid"],
                                                                                   r["t"]),
                       self.list_back, u"Select a contact to chat", None, u"No contacts found")
        L = self.lst
        L["busy"] = 1

        def ok(body, self=self, L=L):
            L["busy"] = 0
            for jid, name, num, about in rwproto.parse_contacts(body):
                sub = about
                if num:
                    sub = u"+" + num
                    if about:
                        sub = sub + u" " + DOT + u" " + about
                L["rows"].append({"t": name, "s": sub, "jid": jid,
                                  "av": rwproto.Chat([jid, to_b(name), "0", "0", "", "0"])})
            self.redraw()
        self.request("contacts", [("q", q)], ok)

    def search(self):
        q = appuifw.query(u"Search chats and messages", "text")
        if not q:
            return
        rows = []
        self.show_list(u"Search: " + q, rows, self.search_pick, self.list_back, u"", None,
                       u"Nothing found")
        L = self.lst
        L["busy"] = 1

        def ok(body, self=self, L=L):
            L["busy"] = 0
            chats, msgs = rwproto.parse_search(body)
            now = int(time.time())
            for jid, name in chats:
                c = self.find_chat(jid)
                av = c
                if av is None:
                    av = rwproto.Chat([jid, to_b(name), "0", "0", "", str(int(jid[-5:] == "@g.us"))])
                L["rows"].append({"t": name, "s": u"Chat", "jid": jid, "av": av})
            for jid, mid, ts, snip in msgs:
                c = self.find_chat(jid)
                name = to_u(jid.split("@")[0])
                if c is not None:
                    name = c.name
                L["rows"].append({"t": snip, "s": name + u" " + DOT + u" " +
                                  rwproto.short_time(ts, now, self.off), "jid": jid, "mid": mid,
                                  "icon": "msg"})
            self.redraw()
        self.request("search", [("q", q)], ok)

    def search_pick(self, r):
        if r is None:
            return
        self.want_msg = r.get("mid")
        self.open_jid(r["jid"])

    def search_chat(self):
        if self.jid is None:
            return
        q = appuifw.query(u"Search in this chat", "text")
        if not q:
            return
        rows = []
        jid = self.jid
        self.show_list(u"Search: " + q, rows, self.search_chat_pick, self.back_to_conv,
                       self.chat.name, None, u"No matching messages")
        L = self.lst
        L["busy"] = 1

        def ok(body, self=self, L=L):
            L["busy"] = 0
            now = int(time.time())
            for m in rwproto.parse_msgs(body):
                who = m.sender or u""
                if m.me:
                    who = u"You"
                L["rows"].append({"t": self.snippet(m), "s": (who and who + u" " + DOT + u" " or
                                                              u"") +
                                  rwproto.short_time(m.ts, now, self.off), "mid": m.id,
                                  "icon": "msg"})
            self.redraw()
        self.request("msgsearch", [("jid", jid), ("q", q)], ok)

    def search_chat_pick(self, r):
        if r is None:
            return
        self.back_to_conv()
        if not self.select_id(r["mid"]):
            self.flash(u"That message is older than the loaded ones")
        self.redraw()


    # ------------------------------------------------------------ status updates

    def statuses(self):
        """The Updates tab: status updates of your contacts."""
        self.btab = 1
        self.st_seen = self.st_latest
        rows = []
        self.lst_stack = []
        self.lst = None
        self.show_list(u"Updates", rows, self.status_pick, lambda self=self: self.bottom_tab(0),
                       u"", None, u"No status updates",
                       [(u"View status", lambda self=self: self.list_key("select")),
                        (u"Refresh", self.statuses)])
        L = self.lst
        L["nav"] = 1
        L["section"] = u"Status"
        L["busy"] = 1

        def done(self=self, L=L):
            L["busy"] = 0
            now = int(time.time())
            del L["rows"][:]
            for jid, name, n, ts in self.st_rows:
                L["rows"].append({"t": name, "s": rwproto.short_time(ts, now, self.off) +
                                  u" " + DOT + u" %d update(s)" % n, "jid": jid, "ring": 1,
                                  "av": rwproto.Chat([jid, to_b(name), "0", "0", "", "0"])})
            self.st_seen = self.st_latest
        self.load_statuses(done)

    def status_pick(self, r):
        if r is None:
            return
        self.story = {"jid": r["jid"], "name": r["t"], "items": [], "i": 0, "img": None}
        self.screen = "story"
        self.set_mode("full")
        self.set_menu([(u"Next", lambda self=self: self.story_step(1)),
                       (u"Previous", lambda self=self: self.story_step(-1))], self.story_back)
        self.redraw()
        st = self.story

        def ok(body, self=self, st=st):
            st["items"] = rwproto.parse_status_items(body)
            st["i"] = 0
            self.story_load()
        self.request("status_items", [("jid", r["jid"])], ok)

    def story_back(self):
        self.story = None
        self.show_list_again()

    def story_step(self, d):
        st = self.story
        if st is None:
            return
        i = st["i"] + d
        if i < 0:
            return
        if i >= len(st["items"]):
            self.story_back()
            return
        st["i"] = i
        self.story_load()

    def story_load(self):
        st = self.story
        st["img"] = None
        st["fail"] = 0
        self.redraw()
        if not st["items"]:
            return
        it = st["items"][st["i"]]
        if it[2] not in ("i", "v"):
            return
        path = self.cfg_dir() + "story.jpg"
        try:
            f = open(path, "wb")
        except:
            return
        idx = st["i"]

        def ok(ctype, body, self=self, f=f, path=path, st=st, idx=idx):
            f.close()
            if self.story is not st or st["i"] != idx:
                return
            try:
                w, h = self.canvas.size
                img = graphics.Image.open(path)
                img = img.resize((w, h - 60), keepaspect=1)
                st["img"] = img
            except:
                st["fail"] = 1
            self.redraw()

        def bad(msg, self=self, f=f, st=st):
            f.close()
            st["fail"] = 1
            self.redraw()
        self.request("thumb", [("id", it[0]), ("w", "160")], ok, bad, f.write, 1)

    def story_key(self, k):
        st = self.story
        if k in ("right", "down"):
            self.story_step(1)
        elif k in ("left", "up"):
            self.story_step(-1)
        elif k == "select":
            if st["items"] and st["items"][st["i"]][2] == "v":
                it = st["items"][st["i"]]
                m = rwproto.Msg([it[0], "0", str(it[1]), "3", "", "v", ""])
                self.play_video(m)
            else:
                self.story_step(1)

    # ------------------------------------------------------------ alerts

    def beep(self):
        self.notes = self.notes + 1
        try:
            e32.reset_inactivity()
        except:
            pass
        if self.cfg.get("beep", "1") == "0":
            return
        try:
            import audio
            if self.sound is None:
                path = CFG_DIR + "beep.wav"
                if not os.path.exists(path):
                    if not os.path.exists(CFG_DIR):
                        os.makedirs(CFG_DIR)
                    f = open(path, "wb")
                    f.write(beep_wav())
                    f.close()
                self.sound = audio.Sound.open(unicode(path))
            if self.sound.state() != audio.EPlaying:
                self.sound.play()
        except:
            log("beep: " + str(sys.exc_info()[1]))

    def notify_mode(self):
        m = to_int(self.cfg.get("notify", "1"), 1)
        if m < 0 or m > 2:
            m = 1
        return m

    def notify(self, c, text):
        mode = self.notify_mode()
        if mode == 0:
            return
        self.beep()
        if mode == 2 or not self.focused:
            try:
                appuifw.note(c.name + u"\n" + text, "info", 1)
            except TypeError:
                try:
                    appuifw.note(c.name + u"\n" + text, "info")
                except:
                    pass
            except:
                pass
        self.flash(c.name + u": " + text)
        self.banner = (c, text)

    def flash(self, text):
        self.toast = to_u(text)
        self.banner = None
        self.toast_gen = self.toast_gen + 1
        gen = self.toast_gen

        def off(self=self, gen=gen):
            if self.toast_gen == gen:
                self.toast = u""
                self.banner = None
                self.redraw()
        self.later(TOAST_S, off)
        self.redraw()

    def incoming_call(self, cid, jid, name):
        if self.calls.has_key(cid) or not self.running:
            return
        self.calls[cid] = 1
        who = rwproto.clean_text(name)
        if not who:
            who = to_u(jid.split("@")[0])
        log("call from " + to_b(who))
        self.call_log.append((who, int(time.time()), jid))
        if len(self.call_log) > 30:
            del self.call_log[0]
        self.beep()
        i = appuifw.popup_menu([u"Reject call", u"Ignore"], u"WhatsApp call: " + who[:18])
        if i == 0:
            self.request("rejectcall", [("id", cid)],
                         lambda body, self=self: self.flash(u"Call rejected"))

    # ------------------------------------------------------------ screens

    def set_mode(self, mode):
        try:
            if appuifw.app.screen != mode:
                appuifw.app.screen = mode
        except:
            pass

    def show_setup(self):
        self.screen = "setup"
        self.set_mode("large")
        appuifw.app.title = APP
        self.set_menu([(u"Connect", self.connect),
                       (u"Change relay and token", self.edit_setup),
                       (u"Wi-Fi access point", self.change_ap),
                       (u"About", self.about),
                       (u"Exit", self.quit)], self.quit)
        self.redraw()

    def show_link(self):
        self.screen = "link"
        self.set_mode("full")
        appuifw.app.title = APP
        back = self.quit
        if self.state == "open":
            back = self.link_back       # opened from the chat list: Back returns there
        self.set_menu([(u"Link with phone number", self.pair),
                       (u"Show QR code", self.show_qr_again),
                       (u"Refresh", self.check_status),
                       (u"Setup", self.show_setup),
                       (u"About", self.about),
                       (u"Exit", self.quit)], back)
        self.arm_qr_timer()
        self.redraw()

    def show_chats(self, keep_arch=0):
        self.stop_voice()
        if not keep_arch:
            self.in_arch = 0
        self.btab = 0
        self.screen = "chats"
        self.jid = None
        self.chat = None
        self.msgs = []
        self.thumbs = {}
        self.thumb_order = []
        self.reply_to = None
        self.lst = None
        self.lst_stack = []
        self.set_mode("full")
        appuifw.app.title = APP
        c = self.sel_chat()
        if self.in_arch:
            self.set_menu([c and (u"Chat options", self.chat_menu)], self.close_archived)
        else:
            more = [(u"Settings", self.settings),
                    self.arch_n and (u"Archived chats", self.open_archived) or None,
                    (u"New group", self.new_group),
                    (u"My profile", self.my_profile),
                    (u"Refresh", self.load_chats),
                    (u"Linked device", self.show_link),
                    (u"Log out of WhatsApp", self.logout),
                    (u"About", self.about),
                    (u"Exit", self.quit)]
            sub = []
            for it in more:
                if it is not None:
                    sub.append(it)
            self.set_menu([(u"New chat", self.new_chat),
                           (u"Search", self.search),
                           c and (u"Chat options", self.chat_menu) or None,
                           (u"Updates", self.statuses),
                           (u"Calls", self.calls_tab),
                           (u"More", sub)], self.quit)
        self.redraw()

    def link_back(self):
        if self.state == "open":
            self.show_chats()
            self.load_chats()
        else:
            self.quit()

    def show_conv(self):
        self.screen = "conv"
        self.set_mode("full")
        appuifw.app.title = APP
        more = [(u"Send emoji", self.emoji_send),
                self.clipboard and (u"Paste", self.paste) or None,
                self.reply_to is not None and (u"Cancel reply", self.cancel_reply) or None,
                (u"Chat options", self.chat_menu),
                (u"Load older messages", self.load_older),
                (u"Refresh", self.load_new)]
        sub = []
        for it in more:
            if it is not None:
                sub.append(it)
        self.set_menu([(u"Write message", self.reply),
                       (u"Attach", self.attach_items()),
                       (u"Search in chat", self.search_chat),
                       (u"Chat info", lambda self=self: self.jid and self.show_info(self.jid)),
                       (u"More", sub)], self.back)
        self.redraw()

    def back_to_conv(self):
        self.lst = None
        self.lst_stack = []
        self.viewer = None
        if self.jid is None:
            self.show_chats()
            return
        self.show_conv()

    def cancel_reply(self):
        self.reply_to = None
        self.show_conv()

    def back(self):
        """Back from a chat: to the list it was opened from, else the chat list
        (same chip, same selection)."""
        ret = self.conv_return
        self.conv_return = None
        if ret is not None and ret[0] == "chat":
            self.want_msg = ret[2]
            self.open_chat(ret[1])
            self.conv_return = ret[3]
            return
        if ret is not None:
            self.stop_voice()
            self.jid = None
            self.chat = None
            self.msgs = []
            self.reply_to = None
            self.lst, self.lst_stack, self.btab = ret[1], ret[2], ret[3]
            self.show_list_again()
            return
        self.show_chats(self.in_arch)
        self.load_chats()

    def show_rec(self):
        self.screen = "rec"
        self.set_mode("full")
        self.set_menu([(u"Send", lambda self=self: self.stop_rec(1)),
                       (u"Cancel", lambda self=self: self.stop_rec(0))],
                      lambda self=self: self.stop_rec(0))
        self.redraw()

    def show_cam(self):
        self.screen = "cam"
        self.set_mode("full")
        self.set_menu([(u"Take photo", self.take_photo), (u"Cancel", self.stop_cam)],
                      self.stop_cam)
        self.redraw()

    def show_view(self):
        self.screen = "view"
        self.set_mode("full")
        self.set_menu([(u"Save to card", lambda self=self: self.viewer and
                        self.save_media(self.viewer["m"]))], self.close_view)
        self.redraw()

    def close_view(self):
        self.viewer = None
        self.back_to_conv()

    def show_grid(self, title, cells, on_pick, hint):
        self.grid = {"title": title, "cells": cells, "sel": 0, "top": 0, "pick": on_pick,
                     "hint": hint}
        if len(cells) > 1 and cells[0] == -1:
            self.grid["sel"] = 1
        self.screen = "grid"
        self.set_mode("full")
        self.set_menu([(u"Select", lambda self=self: self.key("select"))], self.back_to_conv)
        self.redraw()

    def grid_key(self, k):
        gr = self.grid
        w, h = self.canvas.size
        cols = self.grid_cols(w)
        n = len(gr["cells"])
        s = gr["sel"]
        if k == "left":
            s = s - 1
        elif k == "right":
            s = s + 1
        elif k == "up":
            s = s - cols
        elif k == "down":
            s = s + cols
        elif k == "select":
            gr["pick"](gr["cells"][s])
            return
        if 0 <= s < n:
            gr["sel"] = s
        self.redraw()

    def show_list(self, title, rows, on_pick, on_back, sub=u"", head=None, empty=u"",
                  menu=None, sel=0):
        if self.screen == "list" and self.lst is not None:
            self.lst_stack.append(self.lst)
            if len(self.lst_stack) > 4:
                del self.lst_stack[0]
        self.lst = {"title": title, "sub": sub, "rows": rows, "sel": sel, "top": 0,
                    "head": head, "empty": empty, "pick": on_pick, "back": on_back,
                    "menu": menu}
        self.show_list_again()

    def show_list_again(self):
        L = self.lst
        if L is None:
            self.back_to_conv()
            return
        self.screen = "list"
        self.set_mode("full")
        menu = L["menu"]
        if menu is None:
            menu = []
            if L["pick"] is not None:
                menu = [(u"Open", lambda self=self: self.key("select"))]
        self.set_menu(menu, L["back"])
        self.redraw()

    def list_back(self):
        if self.lst_stack:
            self.lst = self.lst_stack.pop()
            self.show_list_again()
            return
        self.lst = None
        if self.jid is not None:
            self.show_conv()
        else:
            self.show_chats()

    def lst_row(self):
        L = self.lst
        if L is None or not L["rows"] or L["sel"] >= len(L["rows"]):
            return None
        return L["rows"][L["sel"]]

    def list_key(self, k):
        L = self.lst
        n = len(L["rows"])
        if k == "up" and L["sel"] > 0:
            L["sel"] = L["sel"] - 1
        elif k == "down" and L["sel"] < n - 1:
            L["sel"] = L["sel"] + 1
        elif k == "select":
            if L["pick"] is not None and self.lst_row() is not None:
                L["pick"](self.lst_row())
            return
        elif k == "left" and L.get("left") is not None:
            L["left"]()
            return
        self.redraw()

    # ------------------------------------------------------------ settings

    def settings(self):
        rows = self.settings_rows()
        self.show_list(u"Settings", rows, self.setting_pick, self.list_back, u"RetroWA " +
                       VERSION, None, u"", [(u"Change", lambda self=self: self.key("select"))])

    def settings_rows(self):
        c = self.cfg
        onoff = [u"Off", u"On"]
        tok = u"not set"
        if c["tok"]:
            tok = u"*" * min(len(c["tok"]), 12)
        return [
            {"t": u"Relay address", "s": to_u(c["url"] or "not set"), "icon": "link",
             "k": "relay"},
            {"t": u"Relay token", "s": tok, "icon": "key", "k": "relay"},
            {"t": u"Notifications", "s": [u"Off", u"Banner in the app", u"Popup note"]
             [self.notify_mode()], "icon": "bell", "k": "notify"},
            {"t": u"Beep on new messages", "s": onoff[c.get("beep", "1") != "0"],
             "icon": "speaker", "k": "beep"},
            {"t": u"Download media previews", "s": onoff[c.get("dl", "1") != "0"],
             "icon": "down", "k": "dl"},
            {"t": u"Font size", "s": [u"Small", u"Normal", u"Large"]
             [to_int(c.get("font", "1"), 1) % 3], "icon": "font", "k": "font"},
            {"t": u"Emoji pictures", "s": onoff[c.get("emoji", "1") != "0"], "icon": "emoji",
             "k": "emoji"},
            {"t": u"Theme", "s": [u"Dark", u"Light"][c.get("theme", "d") == "l"],
             "icon": "theme", "k": "theme"},
            {"t": u"Wi-Fi access point", "s": u"Choose again", "icon": "wifi", "k": "ap"},
            {"t": u"About RetroWA", "s": u"Version " + VERSION, "icon": "info",
             "k": "about"}]

    def setting_pick(self, r):
        if r is None:
            return
        k = r["k"]
        c = self.cfg
        if k == "relay":
            self.edit_setup(1)
        elif k == "notify":
            i = appuifw.popup_menu([u"Off", u"Banner in the app", u"Popup note"],
                                   u"Notifications")
            if i is not None and i >= 0:
                c["notify"] = str(i)
        elif k in ("beep", "dl", "emoji"):
            if c.get(k, "1") == "0":
                c[k] = "1"
            else:
                c[k] = "0"
            if k == "emoji":
                rwemoji.enable(c[k] == "1")
                self.reparse()
        elif k == "theme":
            t = "l"
            if c.get("theme", "d") == "l":
                t = "d"
            c["theme"] = t
            rwui.set_theme(t)
            self.theme_changed()
        elif k == "font":
            c["font"] = str((to_int(c.get("font", "1"), 1) + 1) % 3)
            rwemoji.set_font_size(to_int(c["font"], 1))
            for m in self.msgs:
                m.lay = None
        elif k == "ap":
            self.change_ap()
        elif k == "about":
            self.about()
        save_cfg(c)
        if self.lst is not None:
            self.lst["rows"] = self.settings_rows()
        self.redraw()

    def reparse(self):
        """Emoji on/off: text is cleaned when parsed, so load it again."""
        self.tab_cache = {}
        self.chats = []
        self.load_chats()

    def edit_setup(self, stay=0):
        u = appuifw.query(u"Relay address (http://host:port/)", "text",
                          to_u(self.cfg["url"] or DEFAULT_URL))
        if u is None:
            self.redraw()
            return
        u = to_b(u).strip()
        if u.find("://") < 0:
            u = "http://" + u
        try:
            rwproto.split_url(u)
        except:
            appuifw.note(u"Use an address like http://192.168.1.100:1760/", "error")
            return
        t = appuifw.query(u"Relay token", "text", to_u(self.cfg["tok"]))
        if t is None:
            self.redraw()
            return
        self.cfg["url"] = u
        self.cfg["tok"] = to_b(t).strip()
        save_cfg(self.cfg)
        self.since = -1
        self.redraw()
        self.connect()

    def change_ap(self):
        if self.setup_ap(1):
            appuifw.note(u"Wi-Fi access point saved.", "conf")

    def about(self):
        appuifw.note(u"RetroWA " + VERSION + u"\nWhatsApp through a RetroWA relay.\n" +
                     to_u(self.cfg["url"]) + u"\nEmoji: Twemoji, CC-BY 4.0", "info")

    # ------------------------------------------------------------ keys

    def key(self, k):
        """Every key goes through here: errors are logged and the app comes
        back to a working screen; a key pressed while one is still being
        handled (a modal dialog is open) is ignored."""
        if self.key_busy:
            return
        self.key_busy = 1
        try:
            try:
                self.dispatch_key(k)
            except:
                log_exc("key %s on screen %s" % (k, str(self.screen)))
                self.recover()
        finally:
            self.key_busy = 0

    PAD_KEYS = {"2": "up", "8": "down", "5": "select", "4": "left", "6": "right"}

    def dispatch_key(self, k):
        s = self.screen
        if s != "conv" and self.PAD_KEYS.has_key(k):
            k = self.PAD_KEYS[k]          # keypad works as arrows outside a chat
        if s == "chats":
            self.chats_key(k)
        elif s == "conv":
            self.conv_key(k)
        elif s == "grid":
            self.grid_key(k)
        elif s == "list":
            self.list_key(k)
        elif s == "rec":
            if k == "select":
                self.stop_rec(1)
        elif s == "cam":
            if k == "select":
                self.take_photo()
        elif s == "view":
            if k == "select":
                self.close_view()
        elif s == "story":
            self.story_key(k)
        elif s == "setup":
            if k == "select":
                self.edit_setup()
        elif s == "link":
            if k == "select":
                if self.state == "qr" or self.pair_code:
                    self.pair()
                else:
                    self.check_status()

    def chats_key(self, k):
        """Up/Down move (above the first chat: the Archived row, then the
        search bar), Select opens, Left/Right switch the filter chips."""
        n = len(self.chats)
        if k == "up":
            if self.cfocus == "search":
                pass
            elif self.cfocus == "arch":
                self.cfocus = "search"
            elif self.csel > 0:
                self.csel = self.csel - 1
            elif self.show_arch_row():
                self.cfocus = "arch"
            elif not self.in_arch:
                self.cfocus = "search"
        elif k == "down":
            if self.cfocus == "search":
                self.cfocus = None
                if self.show_arch_row():
                    self.cfocus = "arch"
                self.csel = 0
            elif self.cfocus == "arch":
                self.cfocus = None
                self.csel = 0
            elif self.csel < n - 1:
                self.csel = self.csel + 1
        elif k == "select":
            if self.cfocus == "search":
                self.search()
            elif self.cfocus == "arch":
                self.open_archived()
            elif n:
                self.open_chat()
            return
        elif k in ("right", "left") and not self.in_arch:
            d = 1
            if k == "left":
                d = -1
            self.switch_tab(d)
            return
        else:
            return
        if self.screen == "chats":
            self.show_chats(self.in_arch)       # Options follow the selection

    def conv_key(self, k):
        """Up/Down move through the messages; below the newest one is the
        input bar. Select on the input bar (or any number key) writes, Select
        on a message opens its action list."""
        n = len(self.msgs)
        if k in ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9"):
            self.reply()
            return
        if k == "select":
            m = self.sel_msg()
            if m is None:
                self.reply()
            else:
                self.msg_menu(m)
            return
        if k not in ("up", "down"):
            return
        if not n or not self.mys or len(self.mys) != n:
            if k == "up":
                self.load_older()
            return
        w, h = self.canvas.size
        top, bottom = self.conv_area(h)
        vh = bottom - top
        i = self.msel
        if k == "up":
            if i >= n:
                self.msel = n - 1
                self.follow = 0
                self.mfit = 1
            else:
                mt = self.mys[i]
                if mt < self.mtop:
                    self.mtop = max(self.mtop - vh / 2, mt - GAP)
                elif i > 0:
                    self.msel = i - 1
                    self.mfit = 1
                else:
                    self.load_older()
        else:
            if i >= n:
                pass
            else:
                mb = self.mys[i] + self.mhs[i]
                if mb > self.mtop + vh:
                    self.mtop = min(self.mtop + vh / 2, mb + GAP - vh)
                elif i < n - 1:
                    self.msel = i + 1
                    self.mfit = 1
                else:
                    self.msel = n
                    self.follow = 1
        self.redraw()
        self.next_thumb()


def only_digits(s):
    out = ""
    for ch in to_b(s):
        if ch.isdigit():
            out = out + ch
    return out


def to_int(s, default=0):
    return rwproto.to_int(s, default)


def main():
    app = App()
    try:
        app.run()
    finally:
        log("main loop ended")


if not getattr(sys, "retrowa_test", 0):
    main()
