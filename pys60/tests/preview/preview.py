# Drives RetroWA against the fake relay and records each screen's drawing
# (Python 2.7). Run via preview.sh, which renders the PNGs.
import sys, os, json, time, tempfile, subprocess, urllib2
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "fake_s60"))
sys.path.insert(0, os.path.join(HERE, "rec"))      # recording graphics wins
sys.path.insert(0, os.path.join(HERE, "..", ".."))
sys.retrowa_test = 1
import appuifw, graphics, key_codes
import retrowa as rw
from pcnet import SelectNet

OUT = os.environ["RW_OUT"]
PORT = 18311
TMP = tempfile.mkdtemp()
rw.CFG_DIR = TMP + "/cfg/"
rw.MEDIA_DIRS = [TMP + "/media/"]
rw.LOG_DIRS = [TMP + "/"]
rw.ASSET_DIRS = [os.path.join(HERE, "..", "..", "assets") + "/"]
os.makedirs(rw.CFG_DIR)
open(rw.CFG_DIR + "retrowa.cfg", "w").write("url=http://127.0.0.1:%d/\ntok=secret\n" % PORT)
relay = subprocess.Popen(["python3", os.path.join(HERE, "..", "fake_relay.py"), "--port", str(PORT),
                          "--thumb", os.environ["RW_PHOTO"], "--avatar", os.environ["RW_AVATAR"],
                          "--sticker", os.environ["RW_STICKER"]], stdout=subprocess.PIPE)
relay.stdout.readline()
screens = []


def grab(name, app):
    app.redraw()
    img = app.canvas.last
    screens.append({"name": name, "size": list(img.size), "ops": img.ops})


def rget(p):
    return urllib2.urlopen("http://127.0.0.1:%d/%s" % (PORT, p)).read()


def keys(app, *ks):
    for k in ks:
        app.canvas.keys[getattr(key_codes, k)]()


try:
    net = SelectNet()
    app = rw.App(net)
    app.start()
    net.run_until(lambda: app.screen == "chats" and app.chats, 5)
    rget("_inject?type=typing&jid=15550004444@s.whatsapp.net&extra=1")
    net.run_for(1.5)
    keys(app, "EKeyDownArrow", "EKeyUpArrow")
    grab("01-chats-tabs", app)
    keys(app, "EKeyRightArrow")
    net.run_until(lambda: not app.chats_busy, 3)
    net.run_for(0.5)
    grab("02-tab-unread", app)
    keys(app, "EKeyLeftArrow")
    net.run_until(lambda: not app.chats_busy, 3)
    app.csel = 0
    keys(app, "EKeySelect")
    net.run_until(lambda: len(app.msgs) >= 30, 5)
    net.run_for(0.3)
    grab("03-conv-quote-reactions", app)
    keys(app, "EKeyRightArrow")
    grab("04-action-menu", app)
    keys(app, "EKeyDownArrow", "EKeyDownArrow")
    grab("05-action-menu-list", app)
    app.close_msgmenu()
    app.reply_to = app.msgs[-1]
    rget("_inject?type=typing&jid=15550001111@s.whatsapp.net&extra=1")
    net.run_for(0.5)
    grab("06-reply-bar", app)
    app.reply_to = None
    app.react_grid(app.msgs[-1])
    grab("07-react-grid", app)
    app.show_conv()
    keys(app, "EKeyLeftArrow")
    net.run_until(lambda: not app.chats_busy, 3)
    app.csel = [c.jid for c in app.chats].index("15550002222@s.whatsapp.net")
    app.open_chat()
    net.run_until(lambda: len(app.msgs) >= 13, 5)
    ids = [m.id for m in app.msgs]
    app.follow = 0
    app.msel = ids.index("VOICE1")
    app.mfit = 1
    app.redraw()
    net.run_until(lambda: app.thumbs.has_key("STK1") or 0, 3)
    app.play_voice(app.msgs[ids.index("VOICE1")])
    net.run_until(lambda: app.player is not None and app.player["on"], 4)
    app.player["sound"].pos = 3000000
    app.player["pos"] = 3.0
    app.mfit = 1
    grab("08-voice-sticker", app)
    app.stop_voice()
    app.msel = ids.index("LOC1")
    app.mfit = 1
    net.run_until(lambda: app.thumbs.has_key("VID1"), 4)
    grab("09-doc-video-location", app)
    app.msel = len(app.msgs) - 1
    app.mfit = 1
    net.run_until(lambda: app.thumbs.has_key("IMG2"), 4)
    grab("10-poll-deleted-link", app)
    app.show_info("120363000000001@g.us")
    net.run_until(lambda: app.lst and len(app.lst["rows"]) == 5, 3)
    net.run_for(0.5)
    grab("11-group-info", app)
    app.list_back()
    app.show_info("15550001111@s.whatsapp.net")
    net.run_until(lambda: not app.lst.get("busy"), 3)
    net.run_for(0.5)
    grab("12-contact-info", app)
    app.list_back()
    app.settings()
    grab("13-settings", app)
    app.list_back()
    app.fp = {"mode": "any", "path": u""}
    app.fp_load(u"")
    grab("14-file-picker", app)
    app.back_to_conv()
    app.start_rec()
    app.rec["t0"] = time.time() - 14
    app.rec_tick()
    grab("15-recording", app)
    app.stop_rec(0)
    app.upload(os.path.join(HERE, "preview.py"), "document")
    app.msgs[-1].prog = 45
    app.msgs[-1].lay = None
    grab("16-upload-progress", app)
    net.run_until(lambda: app.msgs[-1].prog < 0, 4)
    app.back()
    net.run_until(lambda: not app.chats_busy, 3)
    app.statuses()
    net.run_until(lambda: app.lst["rows"], 3)
    net.run_for(0.4)
    grab("17-status-list", app)
    app.lst["sel"] = [r["jid"] for r in app.lst["rows"]].index("15550002222@s.whatsapp.net")
    keys(app, "EKeySelect")
    net.run_until(lambda: app.screen == "story" and app.story["items"], 3)
    grab("18-status-text", app)
    app.story_back()
    app.list_back()
    rget("_inject?type=msg&jid=120363000000001@g.us&text=Group%20news%20%F0%9F%8E%89&sender=Leo")
    net.run_until(lambda: app.banner is not None, 5)
    grab("19-banner", app)
    rget("_ctl?state=qr")
    net.run_until(lambda: app.screen == "link" and app.qr is not None, 5)
    grab("20-link-qr", app)
    appuifw.answers.append(u"15550009999")
    keys(app, "EKeySelect")
    net.run_until(lambda: app.pair_code, 5)
    grab("21-pair-code", app)
    app.show_setup()
    grab("22-setup", app)
finally:
    relay.terminate()
json.dump(screens, open(os.path.join(OUT, "screens.json"), "w"))
print("recorded %d screens" % len(screens))
