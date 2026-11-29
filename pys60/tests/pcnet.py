"""PC (Python 2.7) version of the app's callback network (PhoneNet): select()
loop with timers, driven by the test with run_until()."""
import errno
import heapq
import select
import socket
import time

_AGAIN = (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINPROGRESS, errno.EALREADY)


class Timer(object):
    def __init__(self):
        self.cancelled = False

    def cancel(self):
        self.cancelled = True


class Conn(object):
    def __init__(self, net, sock):
        self.net = net
        self.sock = sock
        self.on_data = None
        self.out = ""
        self.on_done = None
        self.on_err = None
        self.closed = False
        net.conns.append(self)

    def recv(self, on_data):
        if self.closed:
            self.net.later(0, lambda: on_data(""))
            return
        self.on_data = on_data

    def send(self, data, on_done, on_err):
        self.out = data
        self.on_done = on_done
        self.on_err = on_err

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self in self.net.conns:
            self.net.conns.remove(self)
        try:
            self.sock.close()
        except Exception:
            pass

    def do_read(self):
        try:
            data = self.sock.recv(8192)
        except socket.error as e:
            if e.args[0] in _AGAIN:
                return
            data = ""
        cb, self.on_data = self.on_data, None
        cb(data)

    def do_write(self):
        try:
            n = self.sock.send(self.out)
        except socket.error as e:
            if e.args[0] in _AGAIN:
                return
            cb, self.on_done, self.on_err = self.on_err, None, None
            cb(str(e))
            return
        self.out = self.out[n:]
        if not self.out:
            cb, self.on_done, self.on_err = self.on_done, None, None
            cb()


class SelectNet(object):
    def __init__(self):
        self.conns = []
        self.connecting = {}
        self.timers = []
        self.seq = 0
        self.errors = []

    def later(self, seconds, func):
        t = Timer()
        self.seq += 1
        heapq.heappush(self.timers, (time.time() + seconds, self.seq, func, t))
        return t

    def connect(self, host, port, on_ok, on_err):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setblocking(0)
        r = s.connect_ex((host, port))
        if r not in (0,) + _AGAIN:
            s.close()
            self.later(0, lambda: on_err("connect error %d" % r))
            return
        self.connecting[s] = (on_ok, on_err)

    def close_all(self):
        for c in self.conns[:]:
            c.close()

    def safe(self, f):
        try:
            f()
        except Exception:
            import traceback
            self.errors.append(traceback.format_exc())
            traceback.print_exc()

    def step(self, timeout=0.05):
        now = time.time()
        while self.timers and self.timers[0][0] <= now:
            due, seq, f, t = heapq.heappop(self.timers)
            if not t.cancelled:
                self.safe(f)
        rl = []
        wl = list(self.connecting)
        for c in self.conns:
            if c.on_data is not None:
                rl.append(c.sock)
            if c.on_done is not None:
                wl.append(c.sock)
        if not rl and not wl:
            time.sleep(timeout)
            return
        r, w, _ = select.select(rl, wl, [], timeout)
        bysock = {}
        for c in self.conns:
            bysock[c.sock] = c
        for s in w:
            if s in self.connecting:
                on_ok, on_err = self.connecting.pop(s)
                err = s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if err:
                    s.close()
                    self.safe(lambda: on_err("connect failed %d" % err))
                else:
                    c = Conn(self, s)
                    self.safe(lambda: on_ok(c))
            elif s in bysock and bysock[s].on_done is not None:
                self.safe(bysock[s].do_write)
        for s in r:
            if s in bysock and bysock[s].on_data is not None:
                self.safe(bysock[s].do_read)

    def run_until(self, pred, seconds=5.0):
        end = time.time() + seconds
        while time.time() < end:
            if pred():
                return True
            self.step()
        return pred()

    def run_for(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.step()
