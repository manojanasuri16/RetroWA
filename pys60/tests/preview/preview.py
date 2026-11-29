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
    screens.append({"name": name, "size": list(img.size), "ops": list(img.ops)})


def rget(p):
    return urllib2.urlopen("http://127.0.0.1:%d/%s" % (PORT, p)).read()


def keys(app, *ks):
    for k in ks:
        app.canvas.keys[getattr(key_codes, k)]()


try:
    import rwui
    net = SelectNet()
    app = rw.App(net)
    app.start()
    net.run_until(lambda: app.screen == "chats" and app.chats and app.arch_n, 5)
    rget("_inject?type=msg&jid=120363000000001@g.us&text=See%20you%20all%20there&from_me=1")
    rget("_inject?type=typing&jid=15550002222@s.whatsapp.net&extra=1")
    rget("_inject?type=call&jid=15550002222@s.whatsapp.net&id=C1&extra=Mia%20Chen")
    appuifw.answers.append(1)
    net.run_for(2.5)
    grab("01-chats", app)
    keys(app, "EKeyRightArrow")
    net.run_until(lambda: not app.chats_busy, 3)
    net.run_for(0.5)
    grab("02-chip-unread", app)
    keys(app, "EKeyLeftArrow")
    net.run_until(lambda: not app.chats_busy, 3)
    keys(app, "EKeyUpArrow", "EKeyUpArrow")
    grab("03-search-focus", app)
    keys(app, "EKeyDownArrow", "EKeySelect")
    net.run_until(lambda: app.in_arch and app.chats and not app.chats_busy, 3)
    net.run_for(0.3)
    grab("04-archived", app)
    appuifw.app.exit_key_handler()
    net.run_until(lambda: not app.chats_busy, 3)
    app.csel = 0
    keys(app, "EKeySelect")
    net.run_until(lambda: len(app.msgs) >= 30, 5)
    net.run_for(0.5)
    grab("05-conv", app)
    keys(app, "EKeyUpArrow", "EKeyUpArrow")
    grab("06-message-selected", app)
    for i in range(4):
        keys(app, "EKeyDownArrow")
    app.reply_to = app.msgs[-1]
    grab("07-reply-bar", app)
    app.reply_to = None
    app.react_grid(app.msgs[-1])
    grab("08-emoji-grid", app)
    app.show_conv()
    appuifw.app.exit_key_handler()
    net.run_until(lambda: not app.chats_busy, 3)
    app.csel = [c.jid for c in app.chats].index("15550002222@s.whatsapp.net")
    app.open_chat()
    net.run_until(lambda: len(app.msgs) >= 13, 5)
    ids = [m.id for m in app.msgs]
    net.run_until(lambda: app.thumbs.has_key("IMG2"), 4)
    net.run_for(0.3)
    grab("09-conv-image", app)
    app.follow = 0
    app.msel = ids.index("VOICE1")
    app.mfit = 1
    app.redraw()
    net.run_until(lambda: app.thumbs.has_key("STK1"), 4)
    app.play_voice(app.msgs[ids.index("VOICE1")])
    net.run_until(lambda: app.player is not None and app.player["on"], 4)
    app.player["sound"].pos = 3000000
    app.player["pos"] = 3.0
    app.mfit = 1
    grab("10-voice-sticker", app)
    app.stop_voice()
    app.msel = ids.index("LOC1")
    app.mfit = 1
    app.redraw()
    net.run_until(lambda: app.thumbs.has_key("VID1"), 4)
    grab("11-doc-video-location", app)
    app.msel = ids.index("IMG2") - 1
    app.mfit = 1
    grab("12-poll-deleted-link", app)
    app.show_info("120363000000001@g.us")
    net.run_until(lambda: app.lst and len(app.lst["rows"]) == 5, 3)
    net.run_for(0.5)
    grab("13-group-info", app)
    app.list_back()
    appuifw.answers.append(u"n79")
    app.search()
    net.run_until(lambda: app.lst["rows"], 3)
    net.run_for(0.3)
    grab("14-search", app)
    app.list_back()
    app.settings()
    grab("15-settings", app)
    app.list_back()
    app.back()
    net.run_until(lambda: not app.chats_busy, 3)
    app.statuses()
    net.run_until(lambda: app.lst["rows"], 3)
    net.run_for(0.4)
    grab("16-updates", app)
    app.calls_tab()
    net.run_for(0.4)
    grab("17-calls", app)
    app.bottom_tab(0)
    net.run_until(lambda: not app.chats_busy, 3)
    rget("_inject?type=msg&jid=120363000000001@g.us&text=Group%20news%20%F0%9F%8E%89&sender=Leo")
    net.run_until(lambda: app.banner is not None, 5)
    grab("18-banner", app)
    # light theme
    app.cfg["theme"] = "l"
    rwui.set_theme("l")
    app.theme_changed()
    app.toast = u""
    app.banner = None
    net.run_for(0.3)
    grab("19-light-chats", app)
    app.csel = 0
    app.open_chat()
    net.run_until(lambda: len(app.msgs) >= 30, 5)
    net.run_for(0.4)
    grab("20-light-conv", app)
    app.settings()
    grab("21-light-settings", app)
    app.list_back()
    rwui.set_theme("d")
    app.theme_changed()
    app.back()
    rget("_ctl?state=qr")
    net.run_until(lambda: app.screen == "link" and app.qr is not None, 5)
    grab("22-link-qr", app)
    appuifw.answers.append(u"15550009999")
    keys(app, "EKeySelect")
    net.run_until(lambda: app.pair_code, 5)
    grab("23-pair-code", app)
    app.show_setup()
    grab("24-setup", app)
finally:
    relay.terminate()
json.dump(screens, open(os.path.join(OUT, "screens.json"), "w"))
print("recorded %d screens" % len(screens))
