"""SO-03 の無音 worker。投入とイベント配送は SO-02 の模擬エンジンを使う。"""

# SPDX-License-Identifier: Apache-2.0
from ._sapi_preflight import Port, preflight
from .mock import MockEngine


class PreflightMockEngine(MockEngine):
    def __init__(self, clock, port: Port):
        super().__init__(clock)
        self._port = port
        self._selected = None
        self._pending = None

    async def probe(self):
        inventory = self._port.inventory()
        if self.job is None:
            self._selected = inventory
        return inventory.probe

    def start(self, job, try_commit, emit):
        if self._selected is None or super().start(job, try_commit, emit) != "prepared":
            return "rejected"
        # 引受け時の対応表を固定。機器操作は commit を進める worker だけで行う。
        self._pending = self._selected
        return "prepared"

    def commit(self):
        with self._sequence:
            job, selected = self.job, self._pending
            self._pending = None
        if job is None or selected is None:
            return False

        current = preflight(job, selected, self._port)
        if self.job is None or self.job.key != job.key:
            return False
        if current is None:
            self.signal("rejected_before_submit", "released")
            return False
        # 親の commit が try_commit を一度だけ呼び、allow_once のときだけ投入する。
        self.inventory = current
        if super().commit():
            return True
        self.signal("released")
        return False
