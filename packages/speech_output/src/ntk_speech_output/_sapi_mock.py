"""SO-03 の無音 worker。許可は SO-02、通知は模擬エンジンの系列を使う。"""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import threading
from dataclasses import replace

from ._sapi_preflight import Port, preflight
from .mock import MockEngine


class PreflightMockEngine(MockEngine):
    def __init__(self, clock, port: Port):
        super().__init__(clock)
        self._port = port
        self._selected = None
        self._pending = None
        # 解放を通知した呼出しが戻る前に次のジョブが始まり得る。終了待ちだけで数える。
        self._in_flight = 0
        self._drained = threading.Event()

    async def probe(self):
        inventory = self._port.inventory()
        with self._sequence:
            if not self.closed and self.job is None:
                self._selected = inventory
        return inventory.probe

    def start(self, job, try_commit, emit):
        with self._sequence:
            if self._selected is None:
                return "rejected"
            if super().start(job, try_commit, emit) != "prepared":
                return "rejected"
            self._pending = self._selected
            return "prepared"

    def commit(self):
        with self._sequence:
            if self.closed or self.job is None or self._pending is None:
                return False
            # 同じジョブでは一度だけ照合に進む。次の受付は親の job 解放で決まる。
            selected, self._pending = self._pending, None
            self._in_flight += 1
        try:
            submitted = self._submit(selected)
            del selected
            # _submit のジョブ参照を落としてから解放する。
            if not submitted and not self.closed and self.job is not None:
                self.signal("released")
            return submitted
        finally:
            with self._sequence:
                self._in_flight -= 1
                finish = self.closed and self._in_flight == 0
            if finish:
                self._finish_close()

    def _submit(self, selected):
        job = self.job
        current = preflight(job, selected, self._port)
        if self.job is None or self.job.key != job.key:
            return False
        if current is None:
            self.signal("rejected_before_submit")
            return False
        # 台帳を取る折返しは排他外。許可後の模擬投入と close の先着をここで決める。
        if self.closed or self.try_commit(job.key, current) != "allow_once":
            return False
        with self._sequence:
            if self.closed:
                return False
            self.inventory = current
            self.commits += 1
            self.submissions.append(job.device_id)
            self.job = replace(job, text="")
            return True

    def _finish_close(self):
        # 終了受付時に空いていれば close、処理中なら最後に戻る worker が一度だけ実行。
        if self.job is not None and self.close_result == "released":
            self.signal("idle_confirmed", "released")
        self._drained.set()

    async def close(self, deadline_ns):
        loop = asyncio.get_running_loop()
        limit = loop.time() + (deadline_ns - self.clock()) / 1e9
        with self._sequence:
            finish = not self.closed and self._in_flight == 0
            self.closed = True
            self._selected = self._pending = None
        if finish:
            self._finish_close()

        # 共通時計の期限と、仮想時計が止まった場合の実待機上限を両方守る。
        while not self._drained.is_set():
            remaining = min((deadline_ns - self.clock()) / 1e9, limit - loop.time())
            if remaining <= 0:
                return "uncertain"
            await asyncio.sleep(min(remaining, .005))
        if self.clock() > deadline_ns or loop.time() > limit:
            return "uncertain"
        return self.close_result
