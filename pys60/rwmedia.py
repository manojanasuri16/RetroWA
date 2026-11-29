# RetroWA media (a mix-in of retrowa.App): avatars, thumbnails, stickers,
# saving and opening files with the phone's own apps, the picture viewer,
# voice notes (download as AMR/WAV from /audio, play with the audio module),
# videos (176x144 3GP from /video, opened in the phone's player), sending
# files with POST /upload (streamed in chunks, with progress), recording voice
# notes (audio.Sound.record), taking photos (camera module), the file picker
# (folder walking adapted from RetroTele's filepick.py) and sending the GPS
# location (only if the positioning module exists).
# Python 2.2: no conditional expressions, sorted(), enumerate(); ASCII only.
import os
import sys
import time

import rwproto
from rwproto import to_u, to_b

SEP = "\\"
HIDDEN = ["sys", "private", "resource"]
MAX_UPLOAD = 16 * 1024 * 1024
IMAGE_EXT = ["jpg", "jpeg", "png", "gif", "bmp"]
AUDIO_EXT = ["amr", "wav", "mp3", "m4a", "aac", "ogg", "awb"]
VIDEO_EXT = ["3gp", "mp4"]
QUICK_DIRS = {
    "photo": [u"E:\\Images\\", u"C:\\Data\\Images\\"],
    "voice": [u"E:\\Sounds\\Digital\\", u"C:\\Data\\Sounds\\Digital\\", u"E:\\Sounds\\",
              u"C:\\Data\\Sounds\\"],
    "video": [u"E:\\Videos\\", u"C:\\Data\\Videos\\"],
    "any": [],
}
PICK_EXT = {"photo": IMAGE_EXT, "voice": AUDIO_EXT, "video": VIDEO_EXT, "any": None}


def ext_of(name):
    name = to_u(name)
    i = name.rfind(u".")
    if i < 0:
        return ""
    try:
        return str(name[i + 1:].lower())
    except:
        return ""


def base_name(path):
    i = max(path.rfind("\\"), path.rfind("/"))
    return path[i + 1:]


def is_root(path):
    return len(path) == 3 and path[1:2] == ":"


def parent(path):
    if is_root(path):
        return u""
    p = path
    if p[-1:] == SEP:
        p = p[:-1]
    i = p.rfind(SEP)
    if i < 0:
        return u""
    return p[:i + 1]


def file_size(path):
    try:
        return int(os.path.getsize(path))
    except:
        return 0


class Media:

    # ------------------------------------------------------------ settings

    def cfg_dl(self):
        return self.cfg.get("dl", "1") != "0"

    def kind_dir(self, kind):
        """Where saved media of this kind go (made on demand)."""
        sub = {"v": "Videos", "a": "Sounds", "d": "Others"}.get(kind)
        for d in self.media_dirs():
            if sub is not None and d.find("Images") >= 0:
                d = d.replace("Images", sub)
            try:
                if d[1:2] != ":" or os.path.exists(d[:3]):
                    if not os.path.exists(d):
                        os.makedirs(d)
                    return d
            except:
                pass
        return self.media_dirs()[-1]

    def cache_dir(self, sub):
        d = self.cfg_dir() + sub + SEP
        if self.cfg_dir().find("/") >= 0:
            d = self.cfg_dir() + sub + "/"
        try:
            if not os.path.exists(d):
                os.makedirs(d)
        except:
            pass
        return d

    # ------------------------------------------------------------ avatars

    def avatar_img(self, jid, s):
        key = (jid, s)
        img = self.av.get(key, 0)
        if img != 0:
            return img
        path = self.cache_dir("av") + rwproto.safe_name(jid) + ".jpg"
        if os.path.exists(path):
            try:
                import graphics
                img = graphics.Image.open(path).resize((s, s))
            except:
                img = None
            self.av[key] = img
            self.av_order.append(key)
            while len(self.av_order) > 24:
                old = self.av_order.pop(0)
                if self.av.has_key(old):
                    del self.av[old]
            return img
        if not self.av_fail.has_key(jid) and self.cfg_dl() and jid not in self.av_want:
            self.av_want.append(jid)
            if not self.av_busy:
                self.later(0.2, self.next_avatar)
        return None

    def next_avatar(self):
        if self.av_busy or not self.av_want or not self.running:
            return
        jid = self.av_want.pop(0)
        path = self.cache_dir("av") + rwproto.safe_name(jid) + ".jpg"
        tmp = path + ".part"
        try:
            f = open(tmp, "wb")
        except:
            self.av_fail[jid] = 1
            return
        self.av_busy = 1

        def ok(ctype, body, self=self, f=f, jid=jid, path=path, tmp=tmp):
            f.close()
            self.av_busy = 0
            try:
                if os.path.exists(path):
                    os.remove(path)
                os.rename(tmp, path)
            except:
                self.av_fail[jid] = 1
            for k in self.av.keys():
                if k[0] == jid:
                    del self.av[k]
            self.redraw()
            self.later(0.1, self.next_avatar)

        def bad(msg, self=self, f=f, jid=jid, tmp=tmp):
            f.close()
            self.av_busy = 0
            self.av_fail[jid] = 1
            try:
                os.remove(tmp)
            except:
                pass
            self.later(0.1, self.next_avatar)
        self.request("avatar", [("jid", jid), ("w", "64")], ok, bad, f.write, 1)

    def big_avatar(self, jid, on_done):
        """64 px avatar for the info screen, fetched fresh."""
        path = self.cfg_dir() + "avbig.jpg"
        try:
            f = open(path, "wb")
        except:
            return

        def ok(ctype, body, self=self, f=f, path=path, on_done=on_done):
            f.close()
            try:
                import graphics
                on_done(graphics.Image.open(path).resize((60, 60)))
            except:
                pass
            self.redraw()

        def bad(msg, f=f):
            f.close()
        self.request("avatar", [("jid", jid), ("w", "64")], ok, bad, f.write, 1)

    # ------------------------------------------------------------ thumbnails, stickers

    def thumb_soon(self):
        self.thumb_sched = 0
        self.next_thumb()

    def next_thumb(self):
        if self.thumb_busy or self.screen not in ("conv", "msgmenu") or not self.running:
            return
        if not self.cfg_dl():
            return
        for i in self.vis:
            if i < len(self.msgs):
                m = self.msgs[i]
                if m.kind in ("i", "v", "s") and not self.thumbs.has_key(m.id) and \
                   not self.thumb_fail.has_key(m.id) and m.id.find("local") != 0 and \
                   not m.has("d"):
                    self.fetch_thumb(m)
                    return

    def fetch_thumb(self, m):
        ep = "thumb"
        params = [("id", m.id), ("w", "120")]
        path = self.cfg_dir() + "thumb.jpg"
        if m.kind == "s":
            ep = "sticker"
            params = [("id", m.id), ("w", "96")]
            path = self.cfg_dir() + "sticker.png"
        elif m.kind == "v":
            params = [("id", m.id), ("w", "160")]
        try:
            if not os.path.exists(self.cfg_dir()):
                os.makedirs(self.cfg_dir())
            f = open(path, "wb")
        except:
            self.thumb_fail[m.id] = 1
            return
        self.thumb_busy = 1
        jid = self.jid

        def ok(ctype, body, self=self, f=f, m=m, path=path, jid=jid):
            f.close()
            self.thumb_busy = 0
            if jid != self.jid:
                return
            try:
                import graphics
                img = graphics.Image.open(path)
                lim = 160
                if m.kind == "s":
                    lim = 96
                if img.size[0] > lim or img.size[1] > lim:
                    img = img.resize((lim, lim), keepaspect=1)
                self.thumbs[m.id] = img
                self.thumb_order.append(m.id)
                if len(self.thumb_order) > 8:
                    old = self.thumb_order.pop(0)
                    if self.thumbs.has_key(old):
                        del self.thumbs[old]
                        for o in self.msgs:
                            if o.id == old:
                                o.lay = None
            except:
                self.log("thumb open: " + str(sys.exc_info()[1]))
                self.thumb_fail[m.id] = 1
            m.lay = None
            self.redraw()
            self.later(0.1, self.next_thumb)

        def bad(msg, self=self, f=f, m=m):
            f.close()
            self.thumb_busy = 0
            self.thumb_fail[m.id] = 1
            m.lay = None
            self.redraw()
            self.later(0.1, self.next_thumb)
        self.request(ep, params, ok, bad, f.write, 1)

    # ------------------------------------------------------------ downloads

    def download(self, ep, params, path, what, then, m=None, fail=None):
        """Streams an answer into path (bulk lane, progress in the header);
        then(path, ctype, headers) runs when it is complete."""
        tmp = path + ".part"
        try:
            f = open(tmp, "wb")
        except:
            appuifw_note(u"Cannot write to " + to_u(path), "error")
            return
        key = path
        if m is not None:
            key = m.id
            self.dl_busy[m.id] = 1
        got = [0, 0]

        def sink(data, self=self, f=f, got=got, what=what):
            f.write(data)
            got[0] = got[0] + len(data)
            if got[0] - got[1] >= 32768:
                got[1] = got[0]
                self.busy = u"%s %d KB..." % (what, got[0] / 1024)
                self.redraw()

        def done(self=self, key=key):
            if self.dl_busy.has_key(key):
                del self.dl_busy[key]
            self.busy = u""

        def ok(ctype, body, self=self, f=f, tmp=tmp, path=path, then=then, done=done):
            f.close()
            done()
            try:
                if os.path.exists(path):
                    os.remove(path)
                os.rename(tmp, path)
            except:
                path = tmp
            hd = {}
            if self.breq_last is not None:
                hd = self.breq_last.headers
            self.redraw()
            then(path, ctype, hd)

        def bad(msg, self=self, f=f, tmp=tmp, done=done, fail=fail):
            f.close()
            done()
            try:
                os.remove(tmp)
            except:
                pass
            if fail is not None:
                fail(msg)
            else:
                appuifw_note(u"Could not download: " + to_u(msg), "error")
            self.redraw()
        self.busy = what + u"..."
        self.redraw()
        self.request(ep, params, ok, bad, sink, 1, 90, 0, 1)

    def save_media(self, m=None, then=None):
        if m is None:
            m = self.sel_msg()
        if m is None or rwproto.MEDIA_KINDS.find(m.kind) < 0 or m.id.find("local") == 0:
            appuifw_note(u"Select a photo, video, audio or document message first.", "info")
            return
        d = self.kind_dir(m.kind)
        base = d + rwproto.safe_name(m.id)

        def saved(path, ctype, hd, self=self, m=m, base=base, d=d, then=then):
            final = base + rwproto.media_ext(ctype, m.kind)
            name = hd.get("x-name")
            if m.kind == "d":
                if name:
                    name = to_u(rwproto.unquote(name))
                else:
                    name = m.document()[0]
                if name:
                    final = d + safe_file(name)
            try:
                if final != path:
                    if os.path.exists(final):
                        os.remove(final)
                    os.rename(path, final)
                path = final
            except:
                pass
            self.log("saved " + to_b(path))
            if then is not None:
                then(path)
            else:
                appuifw_note(u"Saved to " + to_u(path), "conf")
        self.download("media", [("id", m.id)], base + ".dl", u"Saving", saved, m)

    def open_in_phone(self, path):
        """Hands a saved file to the app the phone has registered for it."""
        try:
            import appuifw
            import e32
            lock = e32.Ao_lock()
            h = appuifw.Content_handler(lambda lock=lock: lock.signal())
            try:
                h.open_standalone(to_u(path))
            except AttributeError:
                h.open(to_u(path))
            self.opened.append(path)
            return 1
        except:
            self.log("open " + to_b(path) + ": " + str(sys.exc_info()[1]))
        appuifw_note(u"No app on this phone opens that file. It is saved in " + to_u(path),
                     "info")
        return 0

    def open_doc(self, m):
        self.save_media(m, self.open_in_phone)

    def play_video(self, m):
        path = self.kind_dir("v") + rwproto.safe_name(m.id) + ".3gp"
        if os.path.exists(path):
            self.open_in_phone(path)
            return

        def got(p, ctype, hd, self=self):
            self.open_in_phone(p)

        def bad(msg, self=self):
            if to_b(msg).find("413") >= 0:
                appuifw_note(u"This video is too big for the phone (over 8 MB).", "info")
            else:
                appuifw_note(u"Video failed: " + to_u(msg), "error")
        self.download("video", [("id", m.id)], path, u"Loading video", got, m, bad)

    def view_photo(self, m):
        self.viewer = {"img": None, "msg": u"", "caption": u"", "m": m}
        t = m.text
        if not (t[:1] == u"[" and t[-1:] == u"]"):
            self.viewer["caption"] = t
        self.show_view()
        path = self.cfg_dir() + "view.jpg"

        def got(p, ctype, hd, self=self, m=m):
            if self.viewer is None or self.viewer.get("m") is not m:
                return
            try:
                import graphics
                w, h = self.canvas.size
                img = graphics.Image.open(p)
                if img.size[0] > w or img.size[1] > h:
                    img = img.resize((w, h), keepaspect=1)
                self.viewer["img"] = img
            except:
                self.viewer["msg"] = u"Cannot show this picture"
            self.redraw()

        def bad(msg, self=self):
            if self.viewer is not None:
                self.viewer["msg"] = u"Download failed"
            self.redraw()
        self.download("media", [("id", m.id)], path, u"Loading picture", got, m, bad)

    # ------------------------------------------------------------ voice notes, audio

    def play_voice(self, m):
        pl = self.player
        if pl is not None and pl["id"] == m.id and pl.get("sound") is not None:
            self.toggle_voice()
            return
        self.stop_voice()
        path = self.cache_dir("voice") + rwproto.safe_name(m.id) + ".amr"
        if os.path.exists(path):
            self.start_voice(m, path)
            return

        def got(p, ctype, hd, self=self, m=m):
            self.start_voice(m, p)

        def bad(msg, self=self, m=m):
            # some phones cannot open AMR from a file: try 8 kHz WAV once
            p2 = self.cache_dir("voice") + rwproto.safe_name(m.id) + ".wav"

            def got2(p, ctype, hd, self=self, m=m):
                self.start_voice(m, p)
            self.download("audio", [("id", m.id), ("fmt", "wav")], p2, u"Loading voice note",
                          got2, m)
        self.download("audio", [("id", m.id), ("fmt", "amr")], path, u"Loading voice note",
                      got, m, bad)

    def start_voice(self, m, path):
        self.stop_voice()
        try:
            import audio
            s = audio.Sound.open(to_u(path))
        except:
            self.log("voice open: " + str(sys.exc_info()[1]))
            if path[-4:] == ".amr":
                try:
                    os.remove(path)
                except:
                    pass
            appuifw_note(u"Cannot play this voice note: " + to_u(str(sys.exc_info()[1])),
                         "error")
            return
        dur = m.seconds()
        try:
            d = s.duration()
            if d > 0:
                dur = d / 1000000.0
        except:
            pass
        self.player = {"id": m.id, "sound": s, "dur": dur, "pos": 0, "on": 0, "path": path,
                       "gen": 0}
        self.toggle_voice()

    def toggle_voice(self):
        pl = self.player
        if pl is None:
            return
        s = pl["sound"]
        try:
            import audio
            if pl["on"]:
                try:
                    pl["pos"] = s.current_position() / 1000000.0
                except:
                    pass
                s.stop()
                pl["on"] = 0
            else:
                s.play(1, 0, self.voice_state)
                if pl["pos"] > 0:
                    try:
                        s.set_position(int(pl["pos"] * 1000000))
                    except:
                        pass
                pl["on"] = 1
                self.voice_tick()
        except:
            self.log("voice play: " + str(sys.exc_info()[1]))
            pl["on"] = 0
        self.mark_lay(pl["id"])
        self.redraw()

    def voice_state(self, prev, cur, err):
        pl = self.player
        if pl is None:
            return
        try:
            import audio
            if cur == audio.EOpen and pl["on"]:
                pl["on"] = 0
                pl["pos"] = 0
                self.redraw()
        except:
            pass

    def voice_tick(self):
        pl = self.player
        if pl is None or not pl["on"]:
            return
        pl["gen"] = pl["gen"] + 1
        gen = pl["gen"]
        try:
            pl["pos"] = pl["sound"].current_position() / 1000000.0
        except:
            pass
        try:
            import audio
            if pl["sound"].state() != audio.EPlaying:
                pl["on"] = 0
                pl["pos"] = 0
        except:
            pass
        if self.screen in ("conv", "msgmenu"):
            self.redraw()

        def again(self=self, gen=gen):
            pl = self.player
            if pl is not None and pl["gen"] == gen:
                self.voice_tick()
        if pl["on"]:
            self.later(0.5, again)

    def stop_voice(self):
        pl = self.player
        self.player = None
        if pl is None:
            return
        s = pl.get("sound")
        if s is not None:
            try:
                s.stop()
            except:
                pass
            try:
                s.close()
            except:
                pass
        self.mark_lay(pl["id"])

    def mark_lay(self, mid):
        for o in self.msgs:
            if o.id == mid:
                o.lay = None

    # ------------------------------------------------------------ sending files

    def upload(self, path, kind, caption=u"", name=None):
        """POST /upload of a file to the open chat, shown at once as a local
        message with a progress bar. kind: image audio video document ptt."""
        if self.jid is None:
            return
        size = file_size(path)
        if size <= 0:
            appuifw_note(u"That file is empty or cannot be read.", "error")
            return
        if size > MAX_UPLOAD:
            appuifw_note(u"Files over 16 MB cannot be sent.", "info")
            return
        if name is None:
            name = base_name(path)
        mk = {"image": "i", "audio": "a", "ptt": "a", "video": "v", "document": "d"}[kind]
        jid = self.jid
        m = self.local_msg(mk, caption)
        if mk == "d":
            m.extra = to_b(name) + "," + str(size)
        m.prog = 0
        self.redraw()
        params = [("jid", jid), ("kind", kind), ("name", name), ("caption", caption)]
        if self.reply_to is not None:
            params.append(("quote", self.reply_to.id))
            m.qid = self.reply_to.id
            m.qtext = self.quote_text(self.reply_to)
            self.reply_to = None
        last = [0]

        def prog(sent, total, self=self, m=m, last=last):
            p = sent * 100 / max(total, 1)
            if p >= 100:
                p = 99
            if p - last[0] >= 5 or p == 99:
                last[0] = p
                m.prog = p
                self.busy = u"Sending %d%%" % p
                self.redraw()

        def ok(body, self=self, m=m):
            self.busy = u""
            good, v = rwproto.parse_ok(body)
            m.prog = -1
            if good:
                if v:
                    m.id = v
                m.status = 1
            else:
                m.status = 9
                self.flash(u"Not sent: " + to_u(v))
            m.lay = None
            self.redraw()

        def bad(msg, self=self, m=m):
            self.busy = u""
            m.prog = -1
            m.status = 9
            m.lay = None
            self.flash(u"Not sent: " + to_u(msg))
            self.redraw()
        self.busy = u"Sending..."
        self.request("upload", params, ok, bad, None, 0, 60, 0, 1, (path, size, prog))

    def attach(self):
        if self.jid is None:
            return
        items = [(u"Photo from gallery", lambda self=self: self.pick_file("photo")),
                 (u"Take a photo", self.start_cam),
                 (u"Record voice note", self.start_rec),
                 (u"Voice recording from a file", lambda self=self: self.pick_file("voice")),
                 (u"Video", lambda self=self: self.pick_file("video")),
                 (u"Document (any file)", lambda self=self: self.pick_file("any"))]
        if self.has_positioning():
            items.append((u"My location (GPS)", self.send_location))
        labels = []
        for l, f in items:
            labels.append(l)
        import appuifw
        i = appuifw.popup_menu(labels, u"Attach")
        if i is not None and i >= 0:
            items[i][1]()

    def picked(self, path, mode):
        """A file chosen in the picker for mode photo/voice/video/any."""
        import appuifw
        kind = {"photo": "image", "voice": "ptt", "video": "video", "any": "document"}[mode]
        name = base_name(path)
        size = file_size(path)
        title = to_u(name) + u" (" + rwproto.human_size(size) + u")"
        opts = [u"Send", u"Add a caption and send"]
        if mode == "voice":
            opts = [u"Send as voice note"]
        i = appuifw.popup_menu(opts, title[:40])
        self.back_to_conv()
        if i is None or i < 0:
            return
        cap = u""
        if i == 1:
            cap = appuifw.query(u"Caption", "text")
            if cap is None:
                return
        self.upload(path, kind, cap)

    # ------------------------------------------------------------ file picker

    def pick_file(self, mode):
        start = u""
        for d in QUICK_DIRS.get(mode, []):
            try:
                if os.path.isdir(d):
                    start = d
                    break
            except:
                pass
        self.fp = {"mode": mode, "path": start}
        self.fp_load(u"")

    def fp_drives(self):
        try:
            import e32
            ds = e32.drive_list()
        except:
            ds = [u"C:", u"E:"]
        out = []
        for d in ds:
            d = to_u(d)
            if d.upper() not in (u"Z:", u"D:"):
                out.append(d)
        return out

    def fp_load(self, select):
        fp = self.fp
        path = fp["path"]
        rows = []
        exts = PICK_EXT.get(fp["mode"])
        if path == u"":
            for d in self.fp_drives():
                lab = {u"C:": u"Phone memory", u"E:": u"Memory card"}.get(d.upper(), u"Drive")
                rows.append({"t": d.upper(), "s": lab, "icon": "drive", "path": d + SEP,
                             "dir": 1})
        else:
            try:
                names = os.listdir(path)
            except:
                names = []
            dirs = []
            files = []
            for n in names:
                n = to_u(n)
                if is_root(path) and n.lower() in HIDDEN:
                    continue
                full = path + n
                try:
                    isd = os.path.isdir(full)
                except:
                    continue
                if isd:
                    dirs.append((n.lower(), n, full + SEP))
                elif exts is None or ext_of(n) in exts:
                    files.append((n.lower(), n, full))
            dirs.sort()
            files.sort()
            for k, n, full in dirs:
                rows.append({"t": n, "s": u"Folder", "icon": "folder", "path": full, "dir": 1})
            for k, n, full in files:
                rows.append({"t": n, "s": rwproto.human_size(file_size(full)), "icon": "file",
                             "name": n, "path": full, "dir": 0})
        sel = 0
        i = 0
        for r in rows:
            if select and r["path"] == select:
                sel = i
            i = i + 1
        title = {"photo": u"Choose a photo", "voice": u"Choose a recording",
                 "video": u"Choose a video", "any": u"Choose a file"}[fp["mode"]]
        sub = path
        if not sub:
            sub = u"Drives"
        empty = u"No matching files here"
        self.show_list(title, rows, self.fp_select, self.fp_up, sub, None, empty,
                       [(u"Open", lambda self=self: self.fp_select(self.lst_row())),
                        (u"Up one folder", self.fp_up),
                        (u"Cancel", self.back_to_conv)], sel)
        self.lst["left"] = self.fp_up

    def fp_select(self, r):
        if r is None:
            return
        if r["dir"]:
            self.fp["path"] = r["path"]
            self.fp_load(u"")
        else:
            self.picked(r["path"], self.fp["mode"])

    def fp_up(self):
        p = self.fp["path"]
        if p == u"":
            self.back_to_conv()
            return
        self.fp["path"] = parent(p)
        self.fp_load(p)

    # ------------------------------------------------------------ recording

    def start_rec(self):
        if self.jid is None:
            return
        path = self.cfg_dir() + "voicenote.amr"
        try:
            if os.path.exists(path):
                os.remove(path)
        except:
            pass
        try:
            import audio
            if not hasattr(audio.Sound, "record"):
                raise RuntimeError("no recording in this Python")
            s = audio.Sound.open(to_u(path))
            s.record()
        except:
            self.log("record: " + str(sys.exc_info()[1]))
            import appuifw
            appuifw.note(u"Recording is not possible here (" + to_u(str(sys.exc_info()[1]))[:60] +
                         u"). Record with the phone's Recorder, then pick the file.", "info")
            self.pick_file("voice")
            return
        self.rec = {"sound": s, "path": path, "t0": time.time(), "secs": 0, "gen": 0}
        self.show_rec()
        self.rec_tick()

    def rec_tick(self):
        r = self.rec
        if r is None:
            return
        r["secs"] = time.time() - r["t0"]
        r["gen"] = r["gen"] + 1
        gen = r["gen"]
        if r["secs"] >= 180:
            self.stop_rec(1)
            return
        self.redraw()

        def again(self=self, gen=gen):
            if self.rec is not None and self.rec["gen"] == gen:
                self.rec_tick()
        self.later(1, again)

    def stop_rec(self, send):
        r = self.rec
        self.rec = None
        if r is None:
            return
        try:
            r["sound"].stop()
        except:
            pass
        try:
            r["sound"].close()
        except:
            pass
        self.back_to_conv()
        if send and time.time() - r["t0"] >= 1 and file_size(r["path"]) > 0:
            self.upload(r["path"], "ptt", u"", "voicenote.amr")
        elif send:
            self.flash(u"Voice note too short")

    # ------------------------------------------------------------ camera

    def start_cam(self):
        self.cam = {"frame": None, "err": u""}
        try:
            import camera
            self.camera = camera
        except:
            self.cam = None
            import appuifw
            appuifw.note(u"The camera cannot be used from here. Pick a photo instead.", "info")
            self.pick_file("photo")
            return
        self.show_cam()
        w, h = self.canvas.size
        try:
            self.camera.start_finder(self.cam_frame, 1, (w, w * 3 / 4))
        except:
            self.cam["err"] = u"Viewfinder failed"
            self.log("finder: " + str(sys.exc_info()[1]))
        self.redraw()

    def cam_frame(self, img):
        if self.cam is None or self.screen != "cam":
            return
        self.cam["frame"] = img
        self.redraw()

    def take_photo(self):
        cam = self.camera
        try:
            cam.stop_finder()
        except:
            pass
        path = self.cfg_dir() + "camera.jpg"
        ok = 0
        try:
            sizes = cam.image_sizes("JPEG_Exif")
            size = pick_size(sizes)
            data = cam.take_photo("JPEG_Exif", size)
            f = open(path, "wb")
            f.write(data)
            f.close()
            ok = 1
        except:
            self.log("jpeg photo: " + str(sys.exc_info()[1]))
        if not ok:
            try:
                img = cam.take_photo("RGB16", pick_size(cam.image_sizes("RGB16")))
                img.save(to_u(path), quality=80)
                ok = 1
            except:
                self.log("photo: " + str(sys.exc_info()[1]))
        self.stop_cam()
        if not ok:
            import appuifw
            appuifw.note(u"Could not take a photo.", "error")
            return
        import appuifw
        i = appuifw.popup_menu([u"Send", u"Add a caption and send"], u"Photo " +
                               rwproto.human_size(file_size(path)))
        if i is None or i < 0:
            return
        cap = u""
        if i == 1:
            cap = appuifw.query(u"Caption", "text")
            if cap is None:
                return
        if self.jid is None:
            self.photo_to_chat(path, cap)
            return
        self.upload(path, "image", cap, "photo.jpg")

    def photo_to_chat(self, path, cap):
        """A photo taken from the chat list: choose the chat to send it to."""
        chats = self.tab_cache.get("all") or self.chats
        rows = []
        for c in chats:
            rows.append({"t": c.name, "s": c.last, "av": c, "jid": c.jid})

        def pick(r, self=self, path=path, cap=cap):
            if r is None:
                return
            self.open_jid(r["jid"], r["t"])
            self.upload(path, "image", cap, "photo.jpg")
        self.show_list(u"Send photo to...", rows, pick, self.back_to_conv, u"Choose a chat")

    def stop_cam(self):
        if self.cam is not None:
            try:
                self.camera.stop_finder()
            except:
                pass
            try:
                self.camera.release()
            except:
                pass
        self.cam = None
        self.back_to_conv()

    # ------------------------------------------------------------ location

    def has_positioning(self):
        try:
            import positioning
            return 1
        except:
            return 0

    def send_location(self):
        import appuifw
        try:
            import positioning
            positioning.select_module(positioning.default_module())
            positioning.set_requestors([{"type": "service", "format": "application",
                                         "data": "RetroWA"}])
        except:
            appuifw.note(u"GPS is not available: " + to_u(str(sys.exc_info()[1])), "error")
            return
        jid = self.jid
        st = {"done": 0}
        self.busy = u"Finding your location..."
        self.redraw()

        def stop(st=st):
            st["done"] = 1
            try:
                positioning.stop_position()
            except:
                pass

        def cb(ev, self=self, jid=jid, st=st, stop=stop):
            if st["done"]:
                return
            try:
                p = ev["position"]
                lat = p["latitude"]
                lon = p["longitude"]
            except:
                return
            if lat != lat or lon != lon:      # NaN: no fix yet
                return
            stop()
            self.busy = u""
            self.later(0, lambda self=self, jid=jid, lat=lat, lon=lon:
                       self.send_location_to(jid, lat, lon))

        def give_up(self=self, st=st, stop=stop):
            if not st["done"]:
                stop()
                self.busy = u""
                self.flash(u"No GPS fix, location not sent")
        try:
            positioning.position(course=0, satellites=0, callback=cb, interval=1000000)
        except:
            self.busy = u""
            appuifw.note(u"GPS failed: " + to_u(str(sys.exc_info()[1])), "error")
            return
        self.later(90, give_up)

    def send_location_to(self, jid, lat, lon):
        import appuifw
        label = appuifw.query(u"Label (optional, e.g. Home)", "text")
        if label is None:
            label = u""

        def ok(body, self=self):
            good, v = rwproto.parse_ok(body)
            if good:
                self.flash(u"Location sent")
                self.load_new()
            else:
                self.flash(u"Not sent: " + to_u(v))
        self.request("location", [("jid", jid), ("lat", "%.6f" % lat), ("lon", "%.6f" % lon),
                                  ("label", label)], ok)


def pick_size(sizes):
    """640x480 if the camera offers it, else the smallest at least 640 wide,
    else the first size."""
    best = None
    for s in sizes:
        if tuple(s) == (640, 480):
            return (640, 480)
        if s[0] >= 640 and (best is None or s[0] < best[0]):
            best = tuple(s)
    if best is not None:
        return best
    if sizes:
        return tuple(sizes[0])
    return (640, 480)


def safe_file(name):
    """A file name the phone accepts, keeping the extension."""
    out = []
    for ch in to_u(name):
        if ch in u"\\/:*?\"<>|" or ord(ch) < 32:
            out.append(u"_")
        else:
            out.append(ch)
    n = u"".join(out).strip()
    if not n:
        n = u"file"
    return n[-80:]


def appuifw_note(text, kind):
    import appuifw
    appuifw.note(to_u(text), kind)
