# Windowsの常駐Runtime所有

v1.17の開発候補では、プロファイルの絶対ディレクトリごとに `ResidentHost` が一つのRuntimeを所有します。Windowsの排他ロックとSQLiteの起動記録を使います。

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

<a id="resident-commands"></a>

## 常駐コマンドとサインイン設定

プロファイルはJSONで用意します。 `launcher_factory` には、同じPython環境にインストール済みで `BrowserLauncher(reconnectable=True)` を返す関数を指定します。

```json
{
  "state_directory": "D:/ntk-data/resident",
  "launcher_factory": "my_ntk_configuration:create_launcher",
  "diagnostics": true,
  "port": 0
}
```

```powershell
python -m nymph_toolkit.resident --profile 'D:/ntk-data/profile.json' run
python -m nymph_toolkit.resident --profile 'D:/ntk-data/profile.json' status
python -m nymph_toolkit.resident --profile 'D:/ntk-data/profile.json' diagnostics off
python -m nymph_toolkit.resident --profile 'D:/ntk-data/profile.json' diagnostics on
python -m nymph_toolkit.resident --profile 'D:/ntk-data/profile.json' stop
```

`run` は所有を続けます。状態の照会や停止は別のシェルから実行できます。操作の受付後は `status` で結果を照会します。異常または停止未確認が出た場合は、結果を確認し、次の起動に `run --acknowledge 前回起動ID` を使います。

Windowsのサインイン時に起動するには `autostart enable`、設定の照会には `autostart status`、解除には `autostart disable` を指定します。同じユーザーに別のプロファイルが登録されていると競合を返します。Runの260文字制限を超える場合は、Python環境またはプロファイルを短いパスにします。

サインイン時の処理に使う登録照会と起動経路はWindowsの隔離環境で確認済みです。実際のサインインでの起動は受入記録で追跡します。[操作の判断](adr/0060-v1.17-resident-signin.md)・[検証](validation/v1.17-resident-signin.md)

Windowsで状態照会または制御ファイルの置換・撤回が共有競合に遭った場合、JSONの読込と対象ファイル操作に限り、WinError 5・32を短い上限付きで再試行します。競合が続く読込はアクセスエラーとして返し、所有者不在・停止中へ読み替えません。Runtime起動や命令を再実行することもありません。[共有競合の判断と検証](adr/0065-v1.17-resident-control-sharing.md)・[検証記録](validation/v1.17-resident-control-sharing.md)

## v1.18の長時間計測

専用フォルダーに合成教材を保存し、活動完了、同じRuntimeへの診断再接続、協調停止と履歴保存を確認します。所有側とMemory子のCPU・ワーキングセット、履歴サイズを記録します。条件付きの24時間運転、OSスリープ・復帰、実サインインはそれぞれの記録で照合します。[測定手順と合否](validation/v1.18-resident-continuity.md)
