# Windowsの常駐Runtime所有

v1.17の開発候補では、プロファイルの絶対ディレクトリごとに `ResidentHost` が一つのRuntimeを所有します。Windowsの排他ロックとSQLiteの起動記録を使います。サインイン時の起動設定は別の実装・検証で扱います。

## 所有して起動する

Windowsで `nymph_toolkit.resident.ResidentHost` に状態ディレクトリと、未起動の `BrowserLauncher(reconnectable=True)` を作る呼出し可能オブジェクトを渡します。

```python
async with ResidentHost(profile_directory, make_launcher) as host:
    launcher = await host.start()
    url = await launcher.open()
    # 所有側の処理を続ける。コンテキスト終了時に協調停止する。
```

同じ場所が所有中なら `ResidentBusy` を返します。前回が異常終了・停止未確認の場合は `ResidentStartBlocked` の `previous` または `host.status()["run"]` を確認し、明示的に再開する場合は `host.start(acknowledge=previous["run_id"])` を使います。既存活動の再登録と再開はNymphの判断に従います。

## 起動記録と診断配信

| 記録 | 意味 |
|---|---|
| `starting` / `running` | 起動を受付／Runtimeから初期化完了を確認 |
| `stopped` | 協調停止または正常終了を確認。完了時刻を記録 |
| `failed` | Runtimeが失敗を返して終了。完了時刻を記録 |
| `unconfirmed` | 新しい所有側が、前回の開始・実行中の記録を発見。終了時刻は不明 |

状態ディレクトリには `owner.lock` と `runs.db` ができます。診断配信の `available`、`stopped`、`disconnected` は、起動記録とは別に照会できます。診断配信は [既存の再接続操作](adr/0058-v1.17-diagnostic-reconnect.md) を使います。

[判断](adr/0059-v1.17-resident-owner.md)・[Windowsでの検証](validation/v1.17-resident-owner.md)
