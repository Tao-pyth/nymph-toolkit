"""SO-03 の無音の事前照合。実 ID は worker 内でのみ扱う。"""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from typing import Protocol

from .contract import Job, Probe, ident, revision, valid_probe


@dataclass(frozen=True, repr=False)
class Inventory:
    """同じ列挙で得た Probe と対応表。重複を辞書化で消さない。"""

    probe: Probe
    # ローカル日本語と確認できた音声だけを列挙する。
    voices: tuple[tuple[str, str], ...]  # voice_id, SAPI token
    outputs: tuple[tuple[str, str, str], ...]  # device_id, SAPI token, endpoint ID


class Port(Protocol):
    def inventory(self) -> Inventory: ...

    def configure(self, voice_token: str, output_token: str) -> None: ...

    # 同じインスタンスから実際の音声・出力とその経路を取り直す。
    def readback(self) -> tuple[str, str, str]: ...


def _unique(rows, items, width):
    if type(rows) is not tuple or len(rows) != len(items):
        return False
    for row in rows:
        if type(row) is not tuple or len(row) != width:
            return False
        if any(type(s) is not str or not s or s.strip() != s or not s.isprintable() for s in row):
            return False
    # 公開 ID、トークン、endpoint の各列を独立に照合する。
    return ({row[0] for row in rows} == {item.id for item in items}
            and all(len(set(column)) == len(rows) for column in zip(*rows)))


def _resolve(job, inventory):
    p = inventory.probe
    if (not valid_probe(p) or p.locked or not p.usable
            or p.inventory_revision != job.inventory_revision
            or not _unique(inventory.voices, p.voices, 2)
            or not _unique(inventory.outputs, p.devices, 3)):
        return None
    voice = next((v for key, v in inventory.voices if key == job.voice_id), None)
    output = next(((t, e) for key, t, e in inventory.outputs if key == job.device_id), None)
    if voice and output:
        return (voice, *output)
    return None


def preflight(job: Job, selected: Inventory, port: Port) -> Probe | None:
    """照合失敗時は投入不可。成功時も直後の try_commit による許可が必要。"""
    if not (revision(job.inventory_revision) and ident(job.voice_id) and ident(job.device_id)):
        return None
    try:
        expected = _resolve(job, selected)
        if expected is None or _resolve(job, port.inventory()) != expected:
            return None
        voice, output, _ = expected
        port.configure(voice, output)
        actual = port.readback()
        if type(actual) is not tuple or not all(type(s) is str for s in actual) or actual != expected:
            return None
        # 設定中の抜去・再接続・ロックも、古い Probe で許可判定しない。
        current = port.inventory()
        if _resolve(job, current) == expected:
            return current.probe
    except Exception:
        # 機器やトークンの実 ID を含み得る例外は外部へ伝えない。
        return None
    return None
