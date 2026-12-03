# ローカル予定表（v1.14の開発候補）

Calendar Subsystemは、利用者が明示した開始・終了時刻を予定IDとともにSQLiteへ保存します。利用者側は登録契約を使い、Nymph側の参照には読み取り契約を使います。予定はCalendarに保存し、活動登録と実行はCoreのTaskManagerが担当します。[ADR 0049](adr/0049-v1.14-local-calendar.md)

## 登録

`nymph_toolkit.subsystems.calendar:factory` を `ModuleKind.SUBSYSTEM` として登録します。設定は専用SQLiteファイルへの絶対パス `path` です。親フォルダーを先に用意してください。一つのDBファイルは一つの稼働モジュールが所有し、`max_frame_bytes` は65536以上とします。

起動時に既存DBの識別子・形式版・予定表スキーマ全体・整合性を検査します。不一致や破損があればCalendarの起動に失敗し、自動移行・再作成・上書きはしません。必要なデータを保全したうえで、対応するDBを戻してから再起動してください。

`nymph_toolkit.contracts.calendar` の `CALENDAR_READ_CONTRACT` と `CALENDAR_WRITE_CONTRACT` を広告し、利用者側とNymph側はそれぞれ選んだ契約に接続します。以下は接続を準備したときの例です。

```python
registered = await writer.acall(
    "register", "meeting-01",
    start="2026-12-03T09:00:00+09:00",
    end="2026-12-03T10:00:00+09:00",
    timeout=5,
)
window = await reader.acall(
    "query", "2026-12-03T00:00:00Z", "2026-12-03T01:00:00Z",
    after=0, limit=32, timeout=5,
)
```

IDは非空で128 UTF-8バイト以内です。前後空白やNULを含むIDは入力エラーになります。時刻はタイムゾーン付きRFC 3339で、開始より後に終了を指定します。結果はUTCの小数秒6桁で返ります。同じIDと同じ時点の登録は既存結果を返します。照会は半開区間が重なる予定を保存順で返し、続きの有無は `has_more` で確認します。続くページには同じ期間と戻り値の `after` を渡します。

| 結果 | 意味 |
|---|---|
| 空の `schedules` | その期間・ページに対象予定がない |
| `calendar.invalid` | 時刻、ID、期間、ページ条件が範囲外 |
| `calendar.conflict` | 同じIDが異なる区間で保存済み |
| `calendar.storage` | 保存または参照がSQLiteで失敗 |
| `TemporaryUnavailable` | 停止中または同時に別の操作を処理中 |

期限切れや通信取消後は同じ予定IDで照合します。入力画面、予定を使う活動選択、共通プロフィールは親課題の関連事項です。[検証](validation/v1.14-calendar.md)・[親Issue #219](https://github.com/Tao-pyth/nymph-toolkit/issues/219)
