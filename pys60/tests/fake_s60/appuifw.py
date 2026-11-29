"""Fake appuifw for PC tests: scripted answers, recorded notes and dialogs."""
notes = []
asked = []            # (kind, prompt) of every query/popup
answers = []          # queue for query() / popup_menu()


class _App(object):
    def __init__(self):
        self.title = u''
        self.body = None
        self.menu = []
        self.exit_key_handler = None
        self.screen = 'normal'


app = _App()


def note(text, kind="info", glob=0):
    assert isinstance(text, unicode), repr(text)
    notes.append((kind, text))


def _answer(kind, prompt):
    assert isinstance(prompt, unicode), repr(prompt)
    asked.append((kind, prompt))
    if not answers:
        raise AssertionError("unexpected %s: %r" % (kind, prompt))
    a = answers.pop(0)
    if callable(a):
        return a(prompt)
    return a


auto_cancel = [0]          # 1: an unexpected dialog is cancelled instead of failing


def query(prompt, kind, initial=None):
    if auto_cancel[0] and not answers:
        asked.append(("query", prompt))
        return None
    return _answer("query", prompt)


last_items = [None]
popups = []                # (title, items) of every popup


def popup_menu(items, title=u""):
    for i in items:
        assert isinstance(i, unicode), repr(i)
    last_items[0] = list(items)
    popups.append((title, list(items)))
    if auto_cancel[0] and not answers:
        asked.append(("popup_menu", title))
        return None
    a = _answer("popup_menu", title)
    if isinstance(a, tuple) and a[0] == "label":
        return list(items).index(a[1])
    return a


class Canvas(object):
    def __init__(self, redraw_callback=None, event_callback=None):
        self.keys = {}
        self.blits = 0
        self.last = None

    def _size(self):
        if app.screen == 'full':
            return (240, 320)
        if app.screen == 'large':
            return (240, 292)
        return (240, 234)
    size = property(_size)

    def bind(self, code, cb):
        self.keys[code] = cb

    def blit(self, img, **k):
        self.blits += 1
        self.last = img


opened = []


class Content_handler(object):
    def __init__(self, cb=None):
        pass

    def open(self, path):
        assert isinstance(path, unicode)
        opened.append(path)

    def open_standalone(self, path):
        self.open(path)
