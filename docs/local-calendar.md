# ローカル予定表（v1.14の開発候補）

Calendar Subsystemは、利用者が明示した開始・終了時刻を予定IDとともにSQLiteへ保存します。利用者側は登録契約を使い、Nymph側の参照には読み取り契約を使います。予定はCalendarに保存し、活動登録と実行はCoreのTaskManagerが担当します。[ADR 0049](adr/0049-v1.14-local-calendar.md)

## 登録

`nymph_toolkit.subsystems.calendar:factory` を `ModuleKind.SUBSYSTEM` として登録します。設定は専用SQLiteファイルへの絶対パス `path` です。親フォルダーを先に用意してください。一つのDBファイルは一つの稼働モジュールが所有し、`max_frame_bytes` は65536以上とします。

起動時に既存DBの識別子・形式版、`schedules` テーブルの定義と必須列を照合し、SQLiteの `quick_check` で整合性を検査します。不一致や破損があればCalendarの起動に失敗し、自動移行・再作成・上書きはしません。必要なデータを保全したうえで、対応するDBを戻してから再起動してください。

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

期限切れや通信取消後も登録が確定していることがあります。登録した時間帯を `query` で照会し、`has_more` と `after` で各ページをたどって同じ予定ID・開始・終了を確かめます。同じID・区間を明示的に再登録すると、保存済みなら既存結果が返り、未登録ならこの操作で保存します。共通プロフィールは親課題で追跡します。[検証](validation/v1.14-calendar.md)・[親Issue #219](https://github.com/Tao-pyth/nymph-toolkit/issues/219)

## ローカル画面

v1.14の開発候補の実行例で、予定表をブラウザーから登録・照会できます。データフォルダーは利用者が選び、同じ予定表を使うときは次の起動でも同じフォルダーを指定します。

```powershell
python examples/calendar_demo.py --browser --data-dir calendar-work
```

出力されたループバックURLを開きます。開始と終了に秒とタイムゾーンまで入力し、予定IDとともに保存します。「期間を照会」で対象の開始・終了を指定すると、保存した時刻をUTCで確認できます。終了するときは実行した端末でCtrl+Cを使います。

通常の実行例は、一時フォルダーへ合成の予定を保存します。Nymph役は空き時間を選び、その時刻で既存TaskManagerに活動を登録し、終了と結果を照合します。

```powershell
python examples/calendar_demo.py
```

両方の実行例は同じ公開Calendar契約を利用します。[画面と時間帯の利用例の検証](validation/v1.14-calendar-input.md)
