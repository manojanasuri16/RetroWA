# PC tests for RetroWA (Python 2.7 with fake S60 modules). Starts the fake
# relay (Python 3) and drives the real app code against it.
#   sh tests/run.sh
import os, sys, subprocess, time, tempfile, urllib2, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "fake_s60"))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.retrowa_test = 1
import appuifw, graphics, key_codes, audio
import rwproto as rp
import retrowa as rw
from pcnet import SelectNet

fails = []


def check(c, what):
    print(("ok   " if c else "FAIL ") + what)
    if not c:
        fails.append(what)


# ---- protocol parsing --------------------------------------------------------
check(rp.unesc("a\\tb\\nc\\\\d") == "a\tb\nc\\d", "unescape tab, newline, backslash")
check(rp.unesc("plain") == "plain", "unescape plain")
check(rp.parse_status("open\t15550009999\n") == ("open", "15550009999"), "status open")
check(rp.parse_status("qr\t\n") == ("qr", ""), "status qr with empty detail")
check(rp.parse_ok("ok\tABCD1234\n") == (1, "ABCD1234") and rp.parse_ok("err\tbad\n") == (0, "bad"),
      "ok/err answers")
cs = rp.parse_chats("a@s.whatsapp.net\tSam\t2\t1700000000\thi \\t there\t0\n"
                    "g@g.us\tClub\\\\One\t0\t1700000001\tx\t1\nshort\tline\n")
check(len(cs) == 2 and cs[0].name == u"Sam" and cs[0].unread == 2 and cs[0].last == u"hi \t there"
      .replace(u"\t", u" ") and not cs[0].group, "chat rows parse (tab in text becomes a space)")
check(cs[1].group and cs[1].name == u"Club\\One", "group row and escaped backslash")
ms = rp.parse_msgs("id1\t1\t1700000000\t3\t\tt\thello\\nworld\nid2\t0\t1700000100\t0\tLeo\ti\t[image]\n")
check(len(ms) == 2 and ms[0].me and ms[0].status == 3 and ms[0].text == u"hello\nworld",
      "message rows parse with newline")
check(ms[1].kind == "i" and ms[1].sender == u"Leo" and not ms[1].me, "image message with sender")
head, evs = rp.parse_poll("head\t42\n41\tmsg\tj@s\tid9\t\n42\tcall\tj@s\tc1\tSam\n")
check(head == 42 and len(evs) == 2 and evs[1].type == "call" and evs[1].extra == "Sam", "poll parse")
check(rp.parse_poll("head\t7\n")[1] == [], "empty poll")
try:
    rp.parse_poll("garbage\n")
    check(0, "poll without head rejected")
except ValueError:
    check(1, "poll without head rejected")
check(rp.quote(u"h\u00e9 &") == "h%C3%A9%20%26", "quote utf-8")
check(rp.make_url("http://h:1/", "msgs", [("jid", "a@b"), ("n", "30")], "t k") ==
      "http://h:1/msgs?jid=a%40b&n=30&k=t%20k", "url builder")
check(rp.split_url("http://1.2.3.4:8080/x/") == ("1.2.3.4", 8080, "/x/"), "split url")
# emoji: one '?' per emoji, joiners and skin tones vanish, known scripts kept
check(rp.clean_text(u"ok \U0001F44D") == u"ok ?", "emoji becomes ?")
check(rp.clean_text(u"\U0001F468\u200d\U0001F469\u200d\U0001F467 fam") == u"? fam", "ZWJ family is one ?")
check(rp.clean_text(u"\U0001F44D\U0001F3FD") == u"?", "skin tone dropped")
check(rp.clean_text(u"\u2764\ufe0f") == u"?", "variation selector dropped")
check(rp.clean_text(u"\U0001F1EE\U0001F1F3!") == u"?!", "flag is one ?")
check(rp.clean_text(u"Caf\u00e9 \u041f\u0440\u0438\u0432\u0435\u0442 \u0928\u092e") ==
      u"Caf\u00e9 \u041f\u0440\u0438\u0432\u0435\u0442 \u0928\u092e", "Latin, Cyrillic, Devanagari kept")
check(rp.clean_text("\xf0\x9f\x98\x80 utf8 bytes") == u"? utf8 bytes", "utf-8 bytes decoded")
check(rp.clean_text(u"\ud83d\ude00 narrow") == u"? narrow", "surrogate pair (narrow build) is one ?")
W = lambda t: len(t) * 7
F = lambda t, w: w // 7
check(rp.wrap(u"one two three four five", 70, W, F) == [u"one two", u"three four", u"five"], "wrap words")
check(rp.wrap(u"abcdefghijklmnopqrstuvwxyz", 70, W, F) == [u"abcdefghij", u"klmnopqrst", u"uvwxyz"],
      "wrap breaks long words")
check(rp.wrap(u"a\nb", 70, W, F) == [u"a", u"b"], "wrap keeps newlines")
check(rp.ellipsize(u"a long chat name", 70, W, F) == u"a long ch\u2026", "ellipsize")
t0 = 1700000000
check(rp.hhmm(t0, 0) == u"22:13" and rp.hhmm(t0, 19800) == u"03:43", "hh:mm with offset")
check(rp.short_time(t0, t0 + 60, 0) == u"22:13", "today shows time")
check(rp.short_time(t0, t0 + 86400, 0) == u"Yesterday", "yesterday")
check(rp.short_time(t0, t0 + 86400 * 30, 0) == u"14/11/23", "old date")
a = rp.parse_msgs("m1\t0\t10\t1\t\tt\ta\nm2\t0\t20\t1\t\tt\tb\n")
b = rp.parse_msgs("m2\t0\t20\t3\t\tt\tb\nm3\t0\t30\t1\t\tt\tc\nm0\t0\t5\t1\t\tt\tz\n")
mm, n = rp.merge_msgs(a, b)
check(n == 2 and [m.id for m in mm] == ["m0", "m1", "m2", "m3"] and mm[2].status == 3,
      "merge by id keeps order and updates status")
check(rp.media_ext("image/jpeg", "i") == ".jpg" and rp.media_ext("", "a") == ".ogg", "media extension")
wav = rw.beep_wav()
check(wav[:4] == "RIFF" and wav[8:12] == "WAVE" and len(wav) > 1000, "beep wav built")

# ---- against the fake relay ----------------------------------------------------
PORT = 18301
TMP = tempfile.mkdtemp()
rw.CFG_DIR = TMP + "/cfg/"
rw.MEDIA_DIRS = [TMP + "/media/"]
rw.LOG_DIRS = [TMP + "/"]
os.makedirs(rw.CFG_DIR)
open(rw.CFG_DIR + "retrowa.cfg", "w").write("url=http://127.0.0.1:%d/\ntok=secret\n" % PORT)
relay = subprocess.Popen(["python3", os.path.join(HERE, "fake_relay.py"), "--port", str(PORT)],
                         stdout=subprocess.PIPE)
relay.stdout.readline()
BASE = "http://127.0.0.1:%d/" % PORT


def relay_get(path):
    return urllib2.urlopen(BASE + path).read()


def relay_log():
    return relay_get("_log").split("\n")


def texts(app):
    return app.canvas.last.texts()


try:
    net = SelectNet()
    app = rw.App(net)
    app.start()
    check(net.run_until(lambda: app.screen == "chats" and len(app.chats) == 5, 5), "connects and loads 5 chats")
    check(appuifw.app.screen == "full", "chat list uses the full screen (0.3: WhatsApp layout)")
    tx = texts(app)
    check(u"Sam Carter" in tx and u"Retro Phone Club" in tx, "chat names drawn")
    check(u"See you at 6? ?" in tx, "emoji in last text drawn as ?")
    check(u"2" in tx and u"5" in tx, "unread badges drawn")
    app.csel = 4          # 0.3: taller WhatsApp rows, scroll to the last chat first
    app.redraw()
    check(any(t.startswith(u"Dev Team") for t in texts(app)), "tab in name shown as space")
    app.csel = 0
    app.redraw()
    check(app.chats[1].group and not app.chats[0].group, "group flag")
    check(net.run_until(lambda: app.since > 0, 3), "first poll took the head (%d)" % app.since)

    # scrolling and opening a chat
    app.canvas.keys[key_codes.EKeyDownArrow]()
    check(app.csel == 1, "down moves the selection")
    app.canvas.keys[key_codes.EKeyUpArrow]()
    app.canvas.keys[key_codes.EKeySelect]()
    check(app.screen == "conv" and app.jid == "15550001111@s.whatsapp.net", "select opens the chat")
    check(net.run_until(lambda: len(app.msgs) == 30, 5), "30 newest messages loaded")
    check(app.msgs[-1].text == u"See you at 6? ?" and app.msel == 30,
          "newest at the bottom, input bar selected (0.4)")
    check(net.run_until(lambda: [l for l in relay_log() if l.startswith("read jid=15550001111")], 3),
          "chat marked read on the relay")
    tx = texts(app)
    check(u"Sam Carter" in tx and [t for t in tx if t.startswith(u"Are we still")], "conversation drawn")
    lay = app.msgs[-2].lay
    check(lay is not None and lay[0] <= 240 * 4 / 5, "bubble fits 80% of the width")
    check(any(len(app.msgs[i].lay[2]) > 1 for i in app.vis), "long messages wrap over lines")

    # load older
    for i in range(40):
        app.canvas.keys[key_codes.EKeyUpArrow]()
        if app.older_busy or len(app.msgs) > 30:
            break
    check(net.run_until(lambda: len(app.msgs) == 42 and not app.older_busy, 5),
          "up at the top loads older messages (%d)" % len(app.msgs))
    check([l for l in relay_log() if l.find("before=") >= 0], "older page asked with before=")
    check(app.msgs[0].text.startswith(u"Message number 0"), "oldest message first")

    # reply (0.4: Down to the input bar, then Select writes)
    for i in range(60):
        if app.follow:
            break
        app.canvas.keys[key_codes.EKeyDownArrow]()
    appuifw.answers.append(u"Hello from the N79 \u00e9")
    app.canvas.keys[key_codes.EKeySelect]()
    check(app.msgs[-1].me and app.msgs[-1].status == 0, "reply shown at once as pending")
    check(net.run_until(lambda: app.msgs[-1].status >= 1 and not app.msgs[-1].id.startswith("local"), 5),
          "reply sent, gets the relay id")
    check([l for l in relay_log() if l.startswith("send ") and l.find("Hello from the N79") >= 0],
          "relay got the text")
    check(app.follow and app.msel == len(app.msgs), "view follows the newest message")
    n0 = len(app.msgs)
    check(net.run_for(1.0) or len(app.msgs) == n0, "own message not duplicated by the poll event")

    # incoming message in the open chat
    plays = audio.plays[0]
    relay_get("_inject?type=msg&jid=15550001111@s.whatsapp.net&text=Incoming%20now")
    check(net.run_until(lambda: app.msgs[-1].text == u"Incoming now", 5), "incoming message appears")
    check(net.run_until(lambda: audio.plays[0] > plays, 2), "beep on a new message")

    # typing indicator
    relay_get("_inject?type=typing&jid=15550001111@s.whatsapp.net&extra=1")
    check(net.run_until(lambda: app.typing, 3) and u"typing..." in texts(app), "typing shown in header")

    # incoming call
    appuifw.answers.append(0)
    relay_get("_inject?type=call&jid=15550002222@s.whatsapp.net&id=CALL7&extra=Mia%20Chen")
    check(net.run_until(lambda: [l for l in relay_log() if l.startswith("rejectcall id=CALL7")], 5),
          "call popup, Reject calls /rejectcall")
    check([a for a in appuifw.asked if a[1].find(u"Mia Chen") >= 0], "popup names the caller")

    # message in another chat: notification
    notes0 = app.notes
    relay_get("_inject?type=msg&jid=120363000000001@g.us&text=Group%20news&sender=Leo")
    check(net.run_until(lambda: app.notes > notes0 and app.toast.find(u"Group news") >= 0, 5),
          "toast for a message in another chat")

    # back, group chat, thumbnails and saving media
    appuifw.app.exit_key_handler()
    check(app.screen == "chats", "Back (right softkey) goes back to the chat list")
    net.run_until(lambda: not app.chats_busy, 3)
    app.csel = [c.jid for c in app.chats].index("120363000000001@g.us")
    app.open_chat()
    check(net.run_until(lambda: app.thumbs.has_key("IMG1"), 5), "image thumbnail fetched")
    tx = texts(app)
    check(u"Mia" in tx and u"Leo" in tx, "sender names drawn in group")
    check([o for o in app.canvas.last.ops if o[0] == "blit"], "thumbnail blitted")
    app.msel = [m.id for m in app.msgs].index("IMG1")
    app.follow = 0
    appuifw.answers.extend([("label", u"More"), ("label", u"Save to card")])
    app.canvas.keys[key_codes.EKeySelect]()
    path = rw.MEDIA_DIRS[0] + "IMG1.jpg"
    check(net.run_until(lambda: os.path.exists(path), 5), "media saved as IMG1.jpg")
    check(net.run_until(lambda: appuifw.notes and appuifw.notes[-1][1].find(u"Saved to") == 0, 3),
          "saved note")
    check(os.path.getsize(path) == 256 * 300 + 4, "saved file complete")

    # linking: state goes to qr
    relay_get("_ctl?state=qr")
    check(net.run_until(lambda: app.screen == "link" and app.qr is not None, 5), "status event -> link screen with QR")
    check(appuifw.app.screen == "full" and app.qr.size == (240, 240), "QR shown full width on full screen")
    tx = texts(app)
    check(u"Link a device" in tx and any(t.find(u"Linked devices") >= 0 for t in tx), "QR instructions drawn")
    appuifw.answers.append(u"+1 555 000 9999")
    app.canvas.keys[key_codes.EKeySelect]()
    check(net.run_until(lambda: app.pair_code == "ABCD1234", 5), "pairing code received")
    check(u"ABCD-1234" in texts(app), "pairing code drawn big")
    check([l for l in relay_log() if l.startswith("pair phone=15550009999")], "digits only sent")
    relay_get("_ctl?state=open&detail=15550009999")
    check(net.run_until(lambda: app.screen == "chats", 5), "back to chats once linked")

    # relay goes away and comes back
    relay.terminate(); relay.wait()
    check(net.run_until(lambda: app.lost, 40), "poll failure noticed")
    check(u"Relay unreachable, retrying..." in texts(app), "header says unreachable")
    relay = subprocess.Popen(["python3", os.path.join(HERE, "fake_relay.py"), "--port", str(PORT)],
                             stdout=subprocess.PIPE)
    relay.stdout.readline()
    check(net.run_until(lambda: not app.lost and len(app.chats) == 5, 40), "reconnects by itself")

    # wrong token
    net2 = SelectNet()
    open(rw.CFG_DIR + "retrowa.cfg", "w").write("url=http://127.0.0.1:%d/\ntok=wrong\n" % PORT)
    app2 = rw.App(net2)
    app2.start()
    check(net2.run_until(lambda: app2.screen == "setup", 5), "wrong token -> setup screen")
    check([x for x in appuifw.notes if x[1].find(u"token") >= 0], "token error note")
    app2.running = 0

    # first run: setup asks for the relay and token
    os.remove(rw.CFG_DIR + "retrowa.cfg")
    net3 = SelectNet()
    app3 = rw.App(net3)
    appuifw.answers.extend([u"127.0.0.1:%d" % PORT, u"secret"])
    app3.start()
    check(net3.run_until(lambda: app3.screen == "chats" and app3.chats, 5), "first-run setup then connected")
    check(open(rw.CFG_DIR + "retrowa.cfg").read().find("url=http://127.0.0.1") == 0, "settings saved")
    check(not net.errors and not net2.errors and not net3.errors, "no callback errors")
    log = open(TMP + "/retrowa_log.txt").read()
    check(log.find("secret") < 0, "token never written to the log")
    check(log.find("ERROR") < 0, "no errors in the log")
    if log.find("ERROR") >= 0:
        print(log[log.find("ERROR"):][:2000])

    # ================================================================ RW/2 (0.2.0)
    import rwemoji, camera, e32
    ASSETS = os.path.join(HERE, "..", "assets") + "/"
    THUMBS_UP = "\xf0\x9f\x91\x8d"
    check(rw.VERSION == u"0.4.0", "version 0.4.0")

    # parsing of the RW/2 fields
    rm = rp.parse_msgs("a1\t0\t5\t3\tLeo\tt\thi\tq9\tSam: hello\t" + THUMBS_UP + "2 \xe2\x9d\xa41\tsef\t\n"
                       "a2\t0\t6\t3\t\ta\t[audio]\t\t\t\t\t12\n"
                       "a3\t0\t7\t3\t\tl\t[location]\t\t\t\t\t1.5,2.5,Home, sweet\n")
    check(rm[0].qid == "q9" and rm[0].quote() == (u"Sam", u"hello"), "quote id and text parsed")
    check([n for e, n in rm[0].reacts] == [2, 1], "reactions with counts parsed")
    check(rm[0].has("s") and rm[0].has("e") and rm[0].has("f") and not rm[0].has("d"), "flags parsed")
    check(rm[1].seconds() == 12 and rm[2].location() == (u"1.5", u"2.5", u"Home, sweet"),
          "voice duration and location extra")
    rc = rp.parse_chats("j@s\tAl\t0\t1\tx\t0\tpmo\tdraft text\n")[0]
    check(rc.has("p") and rc.has("m") and rc.has("o") and rc.draft == u"draft text", "chat flags and draft")
    d, mem = rp.parse_kv("name\tClub\nmembers\t2\nmember\ta@s\tAna\tadmin\nmember\tb@s\tBo\t\n")
    check(d["name"] == "Club" and mem == [("a@s", u"Ana", "admin"), ("b@s", u"Bo", "")], "chatinfo parsed")
    check(rp.parse_search("chat\tj@s\tSam\nmsg\tj@s\tM1\t5\tsnip\n") ==
          ([("j@s", u"Sam")], [("j@s", "M1", 5, u"snip")]), "search parsed")
    check(rp.unquote("report%20final.pdf") == "report final.pdf", "X-Name percent decoding")
    check(rp.utf8_of(0x1F44D) == THUMBS_UP and rw.emoji_utf8(0x2764) == "\xe2\x9d\xa4\xef\xb8\x8f",
          "emoji to UTF-8 (with VS16 for the heart)")

    # emoji pictures
    check(rwemoji.load(ASSETS) > 400, "emoji index loaded (%d)" % len(rwemoji.codes()))
    pua = rp.clean_text("ok " + THUMBS_UP + "\xf0\x9f\x8f\xbd!")
    check(len(pua) == 5 and ord(pua[3]) >= 0xE000 and pua[-1] == u"!", "known emoji becomes a sheet character")
    img = graphics.Image.new((240, 40))
    rwemoji.txt(img, 0, 20, pua, 0, "text", "w")
    check([o for o in img.ops if o[0] == "blit"] and u"ok " in img.texts(), "emoji drawn as a sheet blit")
    check(rwemoji.width(img, pua, "text") == rwemoji.width(img, u"ok ", "text") + rwemoji.EMW +
          rwemoji.width(img, u"!", "text"), "emoji width counted as EMW")

    def blits(a):
        return [o for o in a.canvas.last.ops if o[0] == "blit"]

    rw.ASSET_DIRS = [ASSETS]
    net4 = SelectNet()
    open(rw.CFG_DIR + "retrowa.cfg", "w").write("url=http://127.0.0.1:%d/\ntok=secret\n" % PORT)
    app = rw.App(net4)
    app.start()
    check(net4.run_until(lambda: app.screen == "chats" and len(app.chats) == 5, 5), "0.2: chats loaded")
    net4.run_for(0.5)
    sam = app.chats[0]
    check(sam.jid == "15550001111@s.whatsapp.net" and sam.has("p") and sam.has("o"), "pinned + online flags")
    check([o for o in blits(app) if o[2].size == (320, 352)], "emoji in the chat list drawn as pictures")
    check([c for c in app.chats if c.draft], "draft shown from /chats")
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("avatar ")], 3), "avatars fetched")
    check(net4.run_until(lambda: os.path.exists(rw.CFG_DIR + "av/" + rp.safe_name(sam.jid) + ".jpg"), 3),
          "avatar cached on disk")

    # 0.3: filter chips, Archived row, bottom tabs
    check(net4.run_until(lambda: app.arch_n == 1, 3), "archived count loaded")
    check(u"Archived" in texts(app) and u"WhatsApp" in texts(app) and u"Search" in texts(app),
          "WhatsApp top bar, search pill and Archived row drawn")
    check(u"Favourites" in texts(app) and u"Updates" in texts(app) and u"Calls" in texts(app),
          "chips and bottom navigation drawn")
    check(not [t for t in texts(app) if t.find(u"+1555") >= 0], "no phone number in the top bar")
    app.canvas.keys[key_codes.EKeyRightArrow]()
    check(app.tab == 1 and net4.run_until(lambda: [l for l in relay_log() if l.find("filter=unread") >= 0]
                                         and not app.chats_busy, 3), "right moves to the Unread chip")
    check(len(app.chats) == 2 and u"Archived" not in texts(app), "unread chip lists 2 chats, no Archived row")
    app.canvas.keys[key_codes.EKeyRightArrow]()
    check(net4.run_until(lambda: app.tab == 2 and not app.chats_busy and len(app.chats) == 1 and
                         app.chats[0].name == u"Sam Carter", 3), "Favourites chip (pinned chats)")
    app.canvas.keys[key_codes.EKeyRightArrow]()
    check(net4.run_until(lambda: app.tab == 3 and not app.chats_busy and len(app.chats) == 1 and
                         app.chats[0].group, 3), "Groups chip")
    app.canvas.keys[key_codes.EKeyRightArrow]()
    check(app.tab == 3 and app.screen == "chats", "right on the last chip stays there (0.4)")
    for i in range(3):
        app.canvas.keys[key_codes.EKeyLeftArrow]()
    check(net4.run_until(lambda: app.tab == 0 and not app.chats_busy and len(app.chats) == 5, 3),
          "left back to All")
    app.canvas.keys[key_codes.EKeyLeftArrow]()
    check(app.tab == 0, "left on the first chip stays there")
    app.canvas.keys[key_codes.EKeyUpArrow]()
    check(app.cfocus == "arch", "up from the first chat selects the Archived row")
    app.canvas.keys[key_codes.EKeyUpArrow]()
    check(app.cfocus == "search", "up again selects the search bar")
    app.canvas.keys[key_codes.EKeyDownArrow]()
    app.canvas.keys[key_codes.EKeySelect]()
    check(net4.run_until(lambda: app.in_arch and not app.chats_busy and app.chats and
                         app.chats[0].name == u"Old Landlord", 3), "Archived row opens the archived chats")
    check(u"Archived" in texts(app) and u"Updates" not in texts(app), "archived list has its own header")
    appuifw.app.exit_key_handler()
    check(net4.run_until(lambda: not app.in_arch and not app.chats_busy and len(app.chats) == 5, 3),
          "Back leaves Archived")
    app.statuses()
    check(net4.run_until(lambda: app.screen == "list" and app.btab == 1 and len(app.lst["rows"]) == 2, 3),
          "Options > Updates lists statuses")
    check(u"Status" in texts(app) and u"Updates" in texts(app), "Updates tab drawn")
    app.calls_tab()
    check(app.btab == 2 and app.lst["title"] == u"Calls" and
          [t for t in texts(app) if t.find(u"not supported") >= 0], "Options > Calls says calls are unsupported")
    appuifw.app.exit_key_handler()
    check(app.screen == "chats" and app.btab == 0, "Back from Calls: the chat list")
    net4.run_until(lambda: not app.chats_busy, 3)
    # ticks for our own last message in the list
    check(net4.run_until(lambda: app.lastinfo.has_key("120363000000001@g.us"), 4), "last message info fetched")

    # typing in the chat list
    relay_get("_inject?type=typing&jid=15550002222@s.whatsapp.net&extra=1")
    check(net4.run_until(lambda: app.is_typing("15550002222@s.whatsapp.net") and u"typing..." in texts(app), 3),
          "typing shown in the chat-list row")

    # conversation: quote, reactions
    app.csel = 0
    app.open_chat()
    check(net4.run_until(lambda: len(app.msgs) == 30, 5), "0.2: chat opened")
    last = app.msgs[-1]
    check(last.reacts and last.has("s") and last.lay[7]["chips"], "reaction chips laid out")
    check(app.msgs[-2].lay[7]["quote"] is not None and u"Sam Carter" in texts(app), "quote drawn in the bubble")
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("presence jid=15550001111")], 3),
          "presence subscribed")

    # 0.4: Up from the input bar selects the newest message; Select opens its action list
    app.canvas.keys[key_codes.EKeyUpArrow]()
    check(app.msel == len(app.msgs) - 1 and app.sel_msg() is last, "up selects the newest message")
    appuifw.answers.append(("label", u"React"))
    app.canvas.keys[key_codes.EKeySelect]()
    check(appuifw.last_items[0][:5] == [u"Reply", u"React", u"Copy", u"Forward", u"Delete"] and
          appuifw.last_items[0][-1] == u"More", "action list: Reply, React, Copy, Forward, Delete, More")
    top, more = app.msg_actions(last)
    labels = [i[0] for i in more]
    check(u"Unstar" in labels and u"Star" not in labels and u"Edit" not in labels and u"Info" not in labels,
          "More fits the message (no Edit/Info on theirs)")
    check(app.screen == "grid" and app.grid["cells"][0] == rwemoji.index_of(0x1F44D), "React: quick reactions first")
    app.canvas.keys[key_codes.EKeySelect]()
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("react ") and
                                  l.find(THUMBS_UP.decode("utf-8").encode("utf-8")) >= 0], 3),
          "quick reaction sent")
    check(net4.run_until(lambda: [e for e, n in app.msgs[-1].reacts if n == 1] and
                         len(app.msgs[-1].reacts) == 1, 4), "reaction refreshed from the relay")
    check(app.screen == "conv" and app.msel == len(app.msgs) - 1, "back in the chat on the same message")

    # reply with quote
    appuifw.answers.extend([("label", u"Reply"), u"Yes, 6 is fine"])
    app.canvas.keys[key_codes.EKeySelect]()
    check(app.msgs[-1].me and app.msgs[-1].qtext.find(u"See you") >= 0, "reply shows the quote at once")
    check(app.follow and app.msel == len(app.msgs), "after sending the view sticks to the newest")
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("send ") and
                                  l.find("quote=" + last.id) >= 0], 3), "reply sent with &quote=")
    check(net4.run_until(lambda: not app.msgs[-1].id.startswith("local"), 3), "reply got its id")
    mine = app.msgs[-1]

    # edit, star, copy + paste, info, forward, delete
    appuifw.answers.append(u"Yes, 6:30 is fine")
    app.edit(mine)
    check(net4.run_until(lambda: mine.has("e") and mine.text == u"Yes, 6:30 is fine", 3), "edit own message")
    app.star(mine, 1)
    check(net4.run_until(lambda: mine.has("s"), 3), "star")
    app.copy_text(mine)
    check(app.clipboard == u"Yes, 6:30 is fine", "copy text")
    app.show_conv()
    check([m for m in appuifw.app.menu if m[0] == u"More" and [x for x in m[1] if x[0] == u"Paste"]],
          "Paste in Options > More after copying")
    appuifw.answers.append(lambda p: u"pasted")
    app.paste()
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("send ") and l.find("text=pasted") >= 0],
                         3), "paste sends")
    app.msg_info(mine)
    check(net4.run_until(lambda: app.screen == "list" and len(app.lst["rows"]) == 2, 3), "message info list")
    app.list_back()
    check(app.screen == "conv", "back from message info")
    app.forward(mine)
    check(app.screen == "list" and app.lst["title"] == u"Forward to...", "forward picker")
    app.lst["sel"] = [r["jid"] for r in app.lst["rows"]].index("15550002222@s.whatsapp.net")
    app.canvas.keys[key_codes.EKeySelect]()
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("forward ") and
                                  l.find("jid=15550002222") >= 0], 3), "forwarded")
    appuifw.answers.append(1)                     # Delete for everyone
    app.delete(mine)
    check(net4.run_until(lambda: mine.has("d"), 3), "delete for everyone marks the message")
    app.redraw()
    check(u"This message was deleted" in texts(app), "deleted placeholder drawn")
    n0 = len(app.msgs)
    appuifw.answers.append(0)
    app.delete(app.msgs[-2])
    check(net4.run_until(lambda: len(app.msgs) == n0 - 1, 3), "delete for me removes it")

    # sending a file (POST /upload in chunks)
    fdir = TMP + "/files/"
    os.makedirs(fdir)
    open(fdir + "notes.txt", "wb").write("x" * 30000)
    open(fdir + "pic.jpg", "wb").write("\xff\xd8" + "p" * 20000 + "\xff\xd9")
    app.upload(fdir + "notes.txt", "document")
    up = app.msgs[-1]
    check(up.kind == "d" and up.prog == 0, "upload shown at once with progress")
    check(net4.run_until(lambda: not up.id.startswith("local") and up.prog < 0, 5), "upload done, id received")
    check(relay_get("_uploads").split()[-1] == "30000", "relay got the whole file (Content-Length)")
    check([l for l in relay_log() if l.startswith("upload ") and l.find("kind=document") >= 0 and
           l.find("name=notes.txt") >= 0], "upload kind and name")
    # file picker
    app.fp = {"mode": "photo", "path": fdir}
    app.fp_load(u"")
    check(app.screen == "list" and [r["t"] for r in app.lst["rows"]] == [u"pic.jpg"], "picker filters photos")
    appuifw.answers.append(1)
    appuifw.answers.append(u"My N79")
    app.canvas.keys[key_codes.EKeySelect]()
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("upload ") and
                                  l.find("kind=image") >= 0 and l.find("caption=My N79") >= 0], 5),
          "photo from the picker sent with a caption")
    # voice note recording
    app.start_rec()
    check(app.screen == "rec", "recorder screen")
    net4.run_for(1.2)
    app.canvas.keys[key_codes.EKeySelect]()
    check(audio.recorded and net4.run_until(lambda: [l for l in relay_log() if l.startswith("upload ") and
                                                     l.find("kind=ptt") >= 0], 5), "voice note recorded, sent as ptt")
    audio.fail_record[0] = 1
    nn = len(appuifw.notes)
    app.start_rec()
    check(len(appuifw.notes) > nn and app.screen == "list" and app.lst["title"] == u"Choose a recording",
          "no recording -> pick a recording file")
    audio.fail_record[0] = 0
    app.back_to_conv()
    # camera
    app.start_cam()
    check(app.screen == "cam" and app.cam["frame"] is not None, "camera viewfinder")
    appuifw.answers.append(0)
    app.canvas.keys[key_codes.EKeySelect]()
    check(camera.taken and camera.taken[-1] == ("JPEG_Exif", (640, 480)), "photo taken at 640x480 JPEG")
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("upload ") and
                                  l.find("name=photo.jpg") >= 0], 5), "camera photo sent")
    check(u"My location (GPS)" not in [i[0] for i in app.attach_items()], "no GPS item (removed in 0.4)")

    # media in Mia's chat
    app.back()
    net4.run_until(lambda: not app.chats_busy, 3)
    app.csel = [c.jid for c in app.chats].index("15550002222@s.whatsapp.net")
    app.open_chat()
    check(net4.run_until(lambda: len(app.msgs) >= 13, 5), "media chat opened")
    ids = [m.id for m in app.msgs]
    voice = app.msgs[ids.index("VOICE1")]
    plays0 = audio.plays[0]
    app.play_voice(voice)
    check(net4.run_until(lambda: app.player is not None and app.player["on"], 4), "voice note downloaded and playing")
    check(audio.plays[0] > plays0 and [l for l in relay_log() if l.startswith("audio ") and l.find("fmt=amr") >= 0],
          "voice note fetched as AMR")
    app.msel = ids.index("VOICE1")
    app.follow = 0
    app.mfit = 1
    app.redraw()
    check([t for t in texts(app) if t.find(u"/ 0:07") >= 0], "voice bubble shows position and length")
    app.play_voice(voice)
    check(app.player is not None and not app.player["on"], "select again pauses")
    app.stop_voice()
    app.msel = ids.index("STK1")
    app.mfit = 1
    app.redraw()
    check(net4.run_until(lambda: app.thumbs.has_key("STK1"), 4), "sticker fetched from /sticker")
    check([l for l in relay_log() if l.startswith("sticker id=STK1")], "sticker endpoint used")
    vid = app.msgs[ids.index("VID1")]
    app.play_video(vid)
    check(net4.run_until(lambda: appuifw.opened and appuifw.opened[-1].endswith(u"VID1.3gp"), 4),
          "video downloaded as 3GP and opened in the phone's player")
    app.open_doc(app.msgs[ids.index("DOC1")])
    check(net4.run_until(lambda: appuifw.opened[-1].endswith(u"report-final.pdf"), 4),
          "document saved with its X-Name and opened")
    app.view_photo(app.msgs[ids.index("IMG2")])
    check(app.screen == "view" and net4.run_until(lambda: app.viewer and app.viewer["img"] is not None, 4),
          "photo viewer")
    app.close_view()
    loc = app.msgs[ids.index("LOC1")]
    check(loc.lay[7]["card"] == "loc" and app.msgs[ids.index("CON1")].lay[7]["card"] == "contact",
          "location and contact cards")
    app.show_location(loc)
    check(appuifw.notes[-1][1].find(u"Berlin Hbf") >= 0, "location shown")
    check([m for m in app.msgs if m.has("p") and m.lay[7]["card"] == "poll"], "poll shown read-only")
    check([m for m in app.msgs if m.lay[7]["link"] == u"https://example.com/n79"], "link found in text")
    lk = [m for m in app.msgs if m.lay[7]["link"]][0]
    check(u"Copy link" in [i[0] for i in app.msg_actions(lk)[1]], "link: Copy link under More")
    app.copy_link(u"https://example.com/n79")
    check(app.clipboard == u"https://example.com/n79", "link copied")

    # emoji grid: send an emoji
    app.emoji_send()
    check(app.screen == "grid" and blits(app), "emoji grid drawn")
    app.canvas.keys[key_codes.EKeyRightArrow]()
    app.canvas.keys[key_codes.EKeySelect]()
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("send ") and
                                  l.find(rp.utf8_of(rwemoji.code_of(1))) >= 0], 3),
          "emoji sent from the grid")

    # chat options
    app.back()
    net4.run_until(lambda: not app.chats_busy, 3)
    app.csel = [c.jid for c in app.chats].index("15550003333@s.whatsapp.net")
    appuifw.answers.extend([0, 0])            # Mute... -> 8 hours
    app.chat_menu()
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("chatctl a=mute") and
                                  l.find("v=8") >= 0], 3), "mute for 8 hours")
    appuifw.answers.append(1)                 # Archive
    app.chat_menu(app.find_chat("15550003333@s.whatsapp.net"))
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("chatctl a=archive")] and
                         not app.chats_busy and len(app.chats) == 4, 3), "archive hides the chat from All")

    # group info
    app.show_info("120363000000001@g.us")
    check(net4.run_until(lambda: app.screen == "list" and len(app.lst["rows"]) == 5, 3), "group info members")
    tags = [r.get("r") for r in app.lst["rows"]]
    check(tags.count(u"Admin") == 2 and u"You" in [r["t"] for r in app.lst["rows"]], "admin marks")
    check(u"Retro Phone Club" in texts(app) and [t for t in texts(app) if t.find(u"members") >= 0],
          "group header drawn")
    app.lst["sel"] = 2
    appuifw.answers.append(1)                 # Make group admin
    app.canvas.keys[key_codes.EKeySelect]()
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("group a=promote")], 3), "promote member")
    app.group_invite("120363000000001@g.us")
    check(net4.run_until(lambda: app.clipboard.find(u"chat.whatsapp.com/AbCdEf123") >= 0, 3), "invite link")
    appuifw.answers.append(u"Retro Phones")
    app.group_text("120363000000001@g.us", "subject")
    check(net4.run_until(lambda: [l for l in relay_log() if l.startswith("group a=subject")], 3), "rename group")
    app.list_back()
    app.my_profile()
    check(net4.run_until(lambda: app.lst["head"]["name"] == u"Retro Fan", 3), "own profile from /me")
    appuifw.answers.append(u"Still on Symbian")
    app.set_me("about")
    check(net4.run_until(lambda: app.lst["head"].get("about") == u"Still on Symbian", 3), "set about")
    app.lst_stack = []
    app.list_back()

    # search, contacts, new chat
    appuifw.answers.append(u"meetup")
    app.search()
    check(net4.run_until(lambda: app.screen == "list" and app.lst["rows"], 3), "search results")
    if not app.lst or not app.lst["rows"]:
        print(app.screen, app.lst and app.lst["title"], relay_log()[-4:], appuifw.answers)
    app.canvas.keys[key_codes.EKeySelect]()
    check(net4.run_until(lambda: app.screen == "conv" and app.msgs and
                         app.msgs[app.msel].text.find(u"meetup") >= 0, 4), "search hit opens the message")
    appuifw.answers.append(u"zoe")
    app.contacts()
    check(net4.run_until(lambda: len(app.lst["rows"]) == 1 and app.lst["rows"][0]["t"] == u"Zoe Park", 3),
          "contacts search")
    app.list_back()
    appuifw.answers.extend([1, u"+1 555 000 6666"])
    app.new_chat()
    check(net4.run_until(lambda: app.jid == "15550006666@s.whatsapp.net" and app.screen == "conv", 3),
          "new chat by number")
    appuifw.answers.append(u"meetup")
    app.search_chat()
    check(net4.run_until(lambda: app.screen == "list", 3), "search in chat")
    app.back_to_conv()

    # statuses
    app.back()
    app.statuses()
    check(net4.run_until(lambda: len(app.lst["rows"]) == 2, 3), "status list")
    app.lst["sel"] = [r["jid"] for r in app.lst["rows"]].index("15550002222@s.whatsapp.net")
    app.canvas.keys[key_codes.EKeySelect]()
    check(net4.run_until(lambda: app.screen == "story" and len(app.story["items"]) == 2, 3), "status items")
    app.canvas.keys[key_codes.EKeyRightArrow]()
    check(net4.run_until(lambda: app.story["i"] == 1 and app.story["img"] is not None, 3),
          "photo status loaded")
    app.story_back()
    app.list_back()

    # settings
    app.settings()
    check(app.screen == "list" and [r for r in app.lst["rows"] if r["k"] == "notify"], "settings screen")
    app.lst["sel"] = [r["k"] for r in app.lst["rows"]].index("beep")
    app.canvas.keys[key_codes.EKeySelect]()
    check(open(rw.CFG_DIR + "retrowa.cfg").read().find("beep=0") >= 0, "beep off saved")
    app.lst["sel"] = [r["k"] for r in app.lst["rows"]].index("notify")
    appuifw.answers.append(2)
    app.canvas.keys[key_codes.EKeySelect]()
    check(app.notify_mode() == 2 and open(rw.CFG_DIR + "retrowa.cfg").read().find("notify=2") >= 0,
          "notifications: popup")
    app.lst["sel"] = [r["k"] for r in app.lst["rows"]].index("font")
    app.canvas.keys[key_codes.EKeySelect]()
    check(rwemoji.FONTS["text"][1] == 17, "font size large")
    app.canvas.keys[key_codes.EKeySelect]()
    check(rwemoji.FONTS["text"][1] == 13, "font size small")
    app.canvas.keys[key_codes.EKeySelect]()
    import rwui
    dark_bg = rwui.C["bg"]
    app.lst["sel"] = [r["k"] for r in app.lst["rows"]].index("theme")
    app.canvas.keys[key_codes.EKeySelect]()
    check(rwui.C["bg"] == 0xFFFFFF and rwemoji.THEME[0] == "l" and
          open(rw.CFG_DIR + "retrowa.cfg").read().find("theme=l") >= 0, "theme switched to light and saved")
    check([r for r in app.lst["rows"] if r["k"] == "theme" and r["s"] == u"Light"], "theme row says Light")
    app.canvas.keys[key_codes.EKeySelect]()
    check(rwui.C["bg"] == dark_bg and rwemoji.THEME[0] == "d", "back to the dark theme")
    app.list_back()
    app.bottom_tab(0)          # 0.4: Back returned to the last chat; go to the list
    net4.run_until(lambda: not app.chats_busy, 3)
    n0 = len(appuifw.notes)
    relay_get("_inject?type=msg&jid=15550001111@s.whatsapp.net&text=Popup%20please")
    check(net4.run_until(lambda: [x for x in appuifw.notes[n0:] if x[1].find(u"Popup please") >= 0], 5),
          "popup notification")
    # call alert still there
    appuifw.answers.append(1)
    relay_get("_inject?type=call&jid=15550002222@s.whatsapp.net&id=CALL8&extra=Mia")
    check(net4.run_until(lambda: app.calls.has_key("CALL8"), 4), "call alert popup kept")
    check(not net4.errors, "0.2: no callback errors")
    log = open(TMP + "/retrowa_log.txt").read()
    check(log.find("ERROR") < 0, "0.2: no errors in the log")
    if log.find("ERROR") >= 0:
        print(log[log.find("ERROR"):][:3000])
finally:
    relay.terminate()
    shutil.rmtree(TMP, True)
print("%d failure(s)" % len(fails))
sys.exit(1 if fails else 0)
