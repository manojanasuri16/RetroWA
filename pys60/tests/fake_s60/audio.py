"""Fake audio: counts plays, records to a fake AMR file, tracks position."""
import os
ENotReady = 0
EOpen = 1
EPlaying = 2
ERecording = 3
plays = [0]
recorded = []
opened = []
fail_record = [0]


class Sound(object):
    def __init__(self, path):
        self.path = path
        self._state = EOpen
        self.pos = 0

    @staticmethod
    def open(path):
        if os.path.exists(path):
            head = open(path, "rb").read(6)
            assert head[:4] == "RIFF" or head == "#!AMR\n", repr(head)
        opened.append(path)
        return Sound(path)

    def state(self):
        return self._state

    def play(self, times=1, interval=0, callback=None):
        plays[0] += 1
        self._state = EPlaying

    def record(self):
        if fail_record[0]:
            raise RuntimeError("recording not supported")
        self._state = ERecording

    def stop(self):
        if self._state == ERecording:
            open(self.path, "wb").write("#!AMR\n" + "\x3c" * 3200)
            recorded.append(self.path)
        self._state = EOpen

    def close(self):
        pass

    def duration(self):
        return 7000000

    def current_position(self):
        return self.pos

    def set_position(self, p):
        self.pos = p
