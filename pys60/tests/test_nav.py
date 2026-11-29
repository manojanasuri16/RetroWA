# Navigation tests for RetroWA (Python 2.7 + fake S60 modules + fake relay):
# walks every screen, presses every key, opens every Options item (and every
# item under More), every message's action list, and checks that
#   * nothing raises (no callback errors, no ERROR line in the log),
#   * every menu and popup has at most 6 top-level entries,
#   * no entry is offered that cannot work for that screen/message,
#   * Back (the right softkey) returns to where you came from, with the same
#     selection and scroll.
# Unexpected dialogs are cancelled (appuifw.auto_cancel), like a user pressing
# Back on every query.
#   sh tests/run.sh
import os, sys, subprocess, tempfile, urllib2, shutil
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
count = [0]


def check(c, what):
    count[0] += 1
    if not c:
        print("FAIL " + what)
        fails.append(what)


PORT = 18321
TMP = tempfile.mkdtemp()
rw.CFG_DIR = TMP + "/cfg/"
rw.MEDIA_DIRS = [TMP + "/media/"]
rw.LOG_DIRS = [TMP + "/"]
rw.ASSET_DIRS = [os.path.join(HERE, "..", "assets") + "/"]
os.makedirs(rw.CFG_DIR)
open(rw.CFG_DIR + "retrowa.cfg", "w").write("url=http://127.0.0.1:%d/\ntok=secret\n" % PORT)
relay = subprocess.Popen(["python3", os.path.join(HERE, "fake_relay.py"), "--port", str(PORT)],
                         stdout=subprocess.PIPE)
relay.stdout.readline()
KEYS = [("up", key_codes.EKeyUpArrow), ("down", key_codes.EKeyDownArrow),
        ("left", key_codes.EKeyLeftArrow), ("right", key_codes.EKeyRightArrow),
        ("select", key_codes.EKeySelect)]
DIGITS = [key_codes.EKey0, key_codes.EKey1, key_codes.EKey2, key_codes.EKey5, key_codes.EKey7,
          key_codes.EKey9]
SKIP = [u"Exit", u"Log out of WhatsApp"]        # would end the test run


def log_errors():
    try:
        t = open(TMP + "/retrowa_log.txt").read()
    except IOError:
        return 0
    return t.count("ERROR")


def where(app):
    """A snapshot of the current place: screen and selection."""
    s = app.screen
    if s == "chats":
        return (s, app.in_arch, app.tab, app.csel, app.cfocus)
    if s == "conv":
        m = app.sel_msg()
        return (s, app.jid, m and m.id or "input")
    if s == "list":
        return (s, app.lst["title"], app.lst["sel"])
    return (s,)


def menu_items(prefix=u""):
    """[(path, callback)] of the current Options menu, More flattened."""
    out = []
    for lab, v in appuifw.app.menu:
        if isinstance(v, tuple):
            for l2, f2 in v:
                out.append((lab + u" > " + l2, f2))
        else:
            out.append((lab, v))
    return out


def back(app):
    appuifw.app.exit_key_handler()
    net.run_for(0.15)
    net.run_until(lambda: not (app.screen == "conv" and app.loading), 2)
    net.run_for(0.1)


def settle(t=0.3):
    net.run_for(t)


def back_to(app, place, what, tries=5):
    """Presses Back until the screen matches place; checks the selection."""
    i = 0
    while i < tries and where(app) != place:
        if app.screen == "chats" and not app.in_arch and place[0] != "chats":
            break                       # Back here would exit the app
        back(app)
        i += 1
    if place[0] == "list" and where(app)[0] == "list" and app.lst["title"] != place[1]:
        back(app)
    check(where(app) == place, "%s: Back returns to %r (got %r)" % (what, place, where(app)))


def walk_menu(app, name, reopen):
    """Every Options item of the screen: run it, go back, compare."""
    check(len(appuifw.app.menu) <= 6, "%s: Options has %d <= 6 entries" % (name, len(appuifw.app.menu)))
    for lab, v in appuifw.app.menu:
        if isinstance(v, tuple):
            check(lab == u"More" or len(v) <= 6, "%s: submenu %s small" % (name, lab))
    paths = [p for p, f in menu_items()]
    for path in paths:
        if path.split(u" > ")[-1] in SKIP:
            continue
        reopen()
        place = where(app)
        items = dict(menu_items())
        if path not in items:
            check(0, "%s: item %s vanished" % (name, path))
            continue
        e0 = log_errors()
        items[path]()
        settle()
        if appuifw.app.exit_key_handler is None:
            print("no Back handler after", name, path, where(app))
        check(log_errors() == e0 and not net.errors, "%s: %s runs without error" % (name, path))
        back_to(app, place, "%s: %s" % (name, path))


def press_all(app, name, reopen):
    for kn, kc in KEYS + [("digit", d) for d in DIGITS]:
        reopen()
        e0 = log_errors()
        app.canvas.keys[kc]()
        settle(0.2)
        check(log_errors() == e0 and not net.errors, "%s: key %s without error" % (name, kn))


try:
    appuifw.auto_cancel[0] = 1
    net = SelectNet()
    app = rw.App(net)
    app.start()
    check(net.run_until(lambda: app.screen == "chats" and len(app.chats) == 5 and app.arch_n == 1, 5),
          "chat list loaded")
    settle(1)

    # ---------------------------------------------------------- chat list
    def to_chats():
        if app.screen != "chats" or app.in_arch or app.tab != 0:
            app.tab = 0
            app.bottom_tab(0)
            net.run_until(lambda: not app.chats_busy and len(app.chats) >= 5, 3)
        app.cfocus = None
    to_chats()
    check(len(appuifw.app.menu) <= 6, "chat list Options <= 6")
    labels = [l for l, v in appuifw.app.menu]
    check(labels[:2] == [u"New chat", u"Search"] and labels[-1] == u"More", "chat list Options: most used first, More last")
    check(not [l for l in labels if l.find(u"(") >= 0], "no key hints in menu labels")
    walk_menu(app, "chats", to_chats)
    press_all(app, "chats", to_chats)
    h = app.canvas.size[1]
    check(not [o for o in app.canvas.last.ops if o[0] == "text" and o[1][1] > h - 46 and
               o[2].isdigit()], "no digit hints drawn in the bottom bar")

    # Back keeps chip, selection and scroll
    to_chats()
    app.csel = 3
    app.redraw()
    place = where(app)
    app.canvas.keys[key_codes.EKeySelect]()
    net.run_until(lambda: app.screen == "conv" and app.msgs, 3)
    jid = app.jid
    back(app)
    check(where(app) == place, "chat list: Back from a chat keeps the selection (%r)" % (where(app),))
    for i in range(3):
        app.canvas.keys[key_codes.EKeyRightArrow]()
        net.run_until(lambda: not app.chats_busy, 3)
    app.csel = 0
    place = where(app)
    app.canvas.keys[key_codes.EKeySelect]()
    net.run_until(lambda: app.screen == "conv" and app.msgs, 3)
    back(app)
    net.run_until(lambda: not app.chats_busy, 3)
    check(where(app) == place and app.tab == 3, "Groups chip: Back keeps chip and selection")
    for i in range(3):
        app.canvas.keys[key_codes.EKeyLeftArrow]()
        net.run_until(lambda: not app.chats_busy, 3)

    # archived
    def to_arch():
        if not app.in_arch:
            to_chats()
            app.open_archived()
            net.run_until(lambda: not app.chats_busy and app.chats, 3)
    to_arch()
    walk_menu(app, "archived", to_arch)
    press_all(app, "archived", to_arch)
    to_arch()
    app.cfocus = None
    app.csel = 0
    app.canvas.keys[key_codes.EKeySelect]()
    net.run_until(lambda: app.screen == "conv", 3)
    if app.screen != "conv":
        print("not in conv:", where(app), [c.name for c in app.chats])
    back(app)
    check(app.screen == "chats" and app.in_arch, "Back from an archived chat: the archived list")
    back(app)
    check(app.screen == "chats" and not app.in_arch, "Back from Archived: the chat list")

    # ---------------------------------------------------------- conversations
    def to_conv(j):
        def go(j=j):
            if app.screen == "conv" and app.jid == j:
                return
            to_chats()
            app.csel = [c.jid for c in app.chats].index(j)
            app.open_chat()
            net.run_until(lambda: app.msgs and not app.loading, 4)
            settle(0.4)
        return go

    for j in ("15550001111@s.whatsapp.net", "15550002222@s.whatsapp.net", "120363000000001@g.us"):
        go = to_conv(j)
        go()
        check(len(appuifw.app.menu) <= 6, "chat Options <= 6 (%s)" % j)
        labels = [l for l, v in appuifw.app.menu]
        check(labels[0] == u"Write message" and labels[-1] == u"More", "chat Options: Write first, More last")
        check(u"Paste" not in [l for l, v in menu_items()] or app.clipboard, "no Paste without a copy")
        walk_menu(app, "chat " + j[:6], go)
        press_all(app, "chat " + j[:6], go)
        # every message: the action list fits it
        go()
        for i in range(len(app.msgs)):
            m = app.msgs[i]
            app.msel = i
            app.follow = 0
            app.mfit = 1
            app.redraw()
            n0 = len(appuifw.popups)
            app.canvas.keys[key_codes.EKeySelect]()
            check(len(appuifw.popups) == n0 + 1, "Select on message %s opens its action list" % m.id)
            items = appuifw.last_items[0] or []
            top, more = app.msg_actions(m)
            alln = [l for l, f in top + more]
            check(len(items) <= 6, "action list of %s has %d <= 6" % (m.id, len(items)))
            check(not (u"Edit" in alln and not (m.me and m.kind == "t")), "no Edit on %s" % m.id)
            check(not (u"Info" in alln and not m.me), "no Info on others' %s" % m.id)
            media = [u"View photo", u"Play voice note", u"Play video", u"Open document", u"Save to card"]
            check(not ([l for l in alln if l in media] and m.kind == "t"), "no media items on text %s" % m.id)
            if m.kind in "iavd" and not m.has("d"):
                check(items[0] in media, "media %s: the obvious action first (%s)" % (m.id, items[0]))
            elif not m.has("d"):
                check(items[:2] == [u"Reply", u"React"] or items[1:3] == [u"Reply", u"React"],
                      "%s: Reply, React near the top" % m.id)
            check(app.screen == "conv" and app.msel == i, "cancelling the list keeps the selection")
        # run every action once per message kind, then Back
        done = {}
        for i in range(len(app.msgs)):
            m = app.msgs[i]
            kind = m.kind + str(int(m.me)) + str(int(m.has("d")))
            if done.has_key(kind):
                continue
            done[kind] = 1
            top, more = app.msg_actions(m)
            for lab, f in top + more:
                go()
                if i >= len(app.msgs) or app.msgs[i] is not m:
                    break
                app.msel = i
                app.follow = 0
                app.mfit = 1
                app.redraw()
                place = where(app)
                e0 = log_errors()
                app.run_safe(f, lab)
                settle(0.4)
                check(log_errors() == e0 and not net.errors, "action %s on %s without error" % (lab, m.id))
                if app.screen != "conv" or app.jid != j:
                    back_to(app, place, "action %s on %s" % (lab, m.id))
                app.stop_voice()

    # Back from Chat info keeps the message selection and scroll
    go = to_conv("15550001111@s.whatsapp.net")
    go()
    app.canvas.keys[key_codes.EKeyUpArrow]()
    app.canvas.keys[key_codes.EKeyUpArrow]()
    app.canvas.keys[key_codes.EKeyUpArrow]()
    place = where(app) + (app.msel, app.mtop)
    dict(menu_items())[u"Chat info"]()
    net.run_until(lambda: app.screen == "list" and not app.lst.get("busy"), 3)
    back(app)
    app.redraw()
    check(where(app) + (app.msel, app.mtop) == place,
          "Back from Chat info keeps the message position and scroll")
    # input bar: Down to the bottom, Select writes; a number key writes too
    for i in range(10):
        app.canvas.keys[key_codes.EKeyDownArrow]()
    check(app.follow and app.msel == len(app.msgs), "Down ends on the input bar")
    q0 = len(appuifw.asked)
    app.canvas.keys[key_codes.EKeySelect]()
    check(appuifw.asked[q0:] and appuifw.asked[-1][0] == "query", "Select on the input bar writes")
    q0 = len(appuifw.asked)
    app.canvas.keys[key_codes.EKey4]()
    check(appuifw.asked[q0:] and appuifw.asked[-1][0] == "query", "a number key writes")
    app.canvas.keys[key_codes.EKeyLeftArrow]()
    app.canvas.keys[key_codes.EKeyRightArrow]()
    check(app.screen == "conv", "Left/Right do nothing in a chat")

    # a chat opened from a list goes back to that list, same row
    to_chats()
    appuifw.answers.append(u"n79")
    app.search()
    net.run_until(lambda: app.lst["rows"], 3)
    app.lst["sel"] = 1
    place = where(app)
    app.canvas.keys[key_codes.EKeySelect]()
    net.run_until(lambda: app.screen == "conv" and app.msgs, 3)
    back(app)
    check(where(app) == place, "Back from a chat opened in search: the results, same row")
    back(app)
    check(app.screen == "chats", "Back from search: the chat list")

    # ---------------------------------------------------------- list screens
    lists = [("settings", app.settings), ("updates", app.statuses), ("calls", app.calls_tab),
             ("my profile", app.my_profile), ("contacts", lambda: (appuifw.answers.append(u""),
                                                                    app.contacts())),
             ("group info", lambda: app.show_info("120363000000001@g.us")),
             ("contact info", lambda: app.show_info("15550002222@s.whatsapp.net"))]
    for name, opener in lists:
        def reopen(opener=opener, name=name):
            to_chats()
            opener()
            net.run_until(lambda: app.screen == "list" and not app.lst.get("busy"), 3)
            settle(0.3)
        reopen()
        check(app.screen == "list", "%s opens" % name)
        if app.lst["rows"]:
            app.lst["sel"] = min(1, len(app.lst["rows"]) - 1)
        walk_menu(app, name, reopen)
        press_all(app, name, reopen)
        reopen()
        back(app)
        check(app.screen == "chats", "%s: Back returns to the chat list" % name)

    # ---------------------------------------------------------- other screens
    go = to_conv("15550002222@s.whatsapp.net")
    others = [("grid", lambda: app.emoji_send()), ("recorder", lambda: app.start_rec()),
              ("camera", lambda: app.start_cam()),
              ("viewer", lambda: app.view_photo([m for m in app.msgs if m.id == "IMG2"][0])),
              ("story", lambda: (app.statuses(), net.run_until(lambda: app.lst["rows"], 3),
                                 app.status_pick(app.lst["rows"][0])))]
    for name, opener in others:
        def reopen(opener=opener):
            go()
            opener()
            settle(0.3)
        reopen()
        sc = app.screen
        check(len(appuifw.app.menu) <= 6, "%s Options <= 6" % name)
        e0 = log_errors()
        back(app)
        check(app.screen != sc and log_errors() == e0, "%s: Back leaves it (%s)" % (name, app.screen))
        press_all(app, name, reopen)

    # ---------------------------------------------------------- robustness
    go = to_conv("15550001111@s.whatsapp.net")
    go()
    def boom():
        raise RuntimeError("test failure in a menu item")
    e0 = log_errors()
    app.run_safe(boom, "boom")
    check(log_errors() == e0 + 1 and app.screen == "chats", "a failing menu item is logged, app back on the chat list")
    check(open(TMP + "/retrowa_log.txt").read().find("boom on screen conv") >= 0, "the log names the screen")
    old = app.chats_key
    app.chats_key = lambda k: boom()
    app.canvas.keys[key_codes.EKeyDownArrow]()
    app.chats_key = old
    check(app.key_busy == 0 and app.screen == "chats", "a failing key handler does not lock the keys")
    app.canvas.keys[key_codes.EKeyDownArrow]()
    check(app.csel >= 0, "keys work again afterwards")
    # double Select on a chat sends one request
    to_chats()
    app.csel = 0
    nreq = len(app.q)
    app.canvas.keys[key_codes.EKeySelect]()
    app.open_chat(app.chat)
    check(len([x for x in app.q if x[0] == "msgs"]) <= 1, "Select twice: one message request")
    net.run_until(lambda: app.msgs, 3)
    # the same action twice while the first is on its way: sent once
    m = app.msgs[-1]
    app.star(m, 1)
    app.star(m, 1)
    check(len([x for x in app.q if x[0] == "star"]) + int(app.req is not None and 1 or 0) <= 2 and
          len(app.acting) == 1, "repeated action is not sent twice")
    settle(0.5)
    check(not net.errors, "no callback errors")
finally:
    relay.terminate()
    relay.wait()
    if log_errors():
        print(open(TMP + "/retrowa_log.txt").read()[-3000:])
    shutil.rmtree(TMP, True)
print("navigation: %d checks, %d failure(s)" % (count[0], len(fails)))
sys.exit(1 if fails else 0)
