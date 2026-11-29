"""Fake e32 for PC tests (the app gets its timers from the test's net)."""
import threading
inactivity = [0]


class Ao_lock(object):
    def __init__(self):
        self._e = threading.Event()

    def wait(self):
        self._e.wait()
        self._e.clear()

    def signal(self):
        self._e.set()


class Ao_timer(object):
    def after(self, sec, cb=None):
        raise AssertionError("tests use the SelectNet timers")

    def cancel(self):
        pass


def ao_yield():
    pass


def reset_inactivity():
    inactivity[0] += 1


def drive_list():
    return [u'C:', u'E:']


s60_version_info = (3, 2)
pys60_version = '1.4.5 final'

started = []


def start_exe(exe, cmd=u"", wait=0):
    started.append((exe, cmd))
