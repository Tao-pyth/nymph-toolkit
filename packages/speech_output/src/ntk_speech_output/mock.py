"""無音・非永続。試験側が開始と事実通知を個別に進める。"""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace

from ._authority import Display, Source
from .contract import MS, OBSERVATIONS, Event, Item, Probe, fresh


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now

    def advance(self, ms):
        self.now += ms * MS


def fixture(until_ns):
    sources = tuple(Source("dialogue", "C", turn, until_ns, True, True) for turn in (1, 2))
    return Display("dialogue", "cognition", "C", 2, 1, "answered",
                   "発話では「魚を犬が食べた」と述べています。", sources, 1)


class MockEngine:
    name = "mock"

    def __init__(self, clock, revision=1):
        self.clock = clock
        self.a, self.b, self.voice = fresh(), fresh(), fresh()
        self.inventory = Probe(revision, (Item(self.a, "機器"), Item(self.b, "機器")),
                               (Item(self.voice, "V"),), OBSERVATIONS, False, True)
        self.commits = self.starts = self.stops = self.releases = 0
        self.submissions = []
        self.stop_times_ns = []
        self.job = None
        self.reject = False
        self.stop_result = "requested"
        self.close_result = "released"
        self.closed = False

    async def probe(self):
        return self.inventory

    def start(self, job, try_commit, emit):
        if self.reject or self.job or self.closed:
            return "rejected"
        self.job, self.try_commit, self.emit = job, try_commit, emit
        self.seq = 0
        self.starts += 1
        return "prepared"

    def commit(self):
        job = self.job
        if job and self.try_commit(job.key, self.inventory) == "allow_once":
            self.commits += 1
            self.submissions.append(job.device_id)
            self.job = replace(job, text="")
            return True
        return False

    def event(self, kind):
        self.seq += 1
        return Event(self.job.key, self.seq, self.clock(), kind)

    def signal(self, *kinds):
        for kind in kinds:
            event = self.event(kind)
            emit = self.emit
            if kind == "released":
                self.job = self.emit = self.try_commit = None
                self.releases += 1
            emit(event)

    def request_stop(self, key):
        if self.job and self.job.key == key:
            self.stops += 1
            self.stop_times_ns.append(self.clock())
            self.job = replace(self.job, text="")
            return self.stop_result
        return "already_idle"

    async def close(self, deadline_ns):
        if not self.closed and self.job and self.close_result == "released":
            self.signal("idle_confirmed", "released")
        self.closed = True
        return self.close_result
