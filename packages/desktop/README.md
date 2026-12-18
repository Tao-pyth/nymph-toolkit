# Desktop Adapter 0.1.0 検証用

Windows 11 x64で一般ユーザーの現在セッションだけを扱います。NTK 1.17.0開発候補と同じPython 3.12〜3.15で使用します。公式配布前の試験用です。対象外のOS、昇格済みプロセス、LOCAL配置では起動できません。

## 構成

`python tools/build_adapter_zip.py desktop` で生成したZIPの出所とハッシュを確認し、構成ルートの `adapters/inbox/` に置いてrefreshします。構成例は次の通りです。policyは利用者だけが管理する既存のローカルディレクトリ内で専用の絶対パスを指定してください。他の利用者や信頼できないPythonコードとは共有しません。

```toml
schema_version = 1

[adapters.desktop]
package = "ntk.desktop"
source = "official"
version = "0.1.0"
placement = "process"

[adapters.desktop.config]
policy = "D:/ntk-config/desktop.db"
```

常駐では活動管理と所有モジュールを登録済みの新しいグループを返すmake_groupを用意します。通常起動のstart_configurationとの併用はできません。以下の呼び出しを利用者側の非同期処理で実行します。利用者が停止を指示するまでコンテキストを保持してください。診断配信の停止は観測の停止になりません。

```python
from nymph_toolkit.adapter_packages import start_resident_configuration
from nymph_toolkit.contracts.desktop import DESKTOP_KEY
from nymph_toolkit.diagnostics import ConsoleQuery

queries = {"desktop": ConsoleQuery("Desktop", "desktop", DESKTOP_KEY,
                                  "status", ("run_id", "generation", "revision", "status"))}
async with start_resident_configuration(
    catalog, make_group, owner_id="requester",
    state_directory=catalog.root / "resident", queries=queries,
) as launcher:
    url = await launcher.open()
    await stop_requested.wait()
```

## 許可と撤回

初期状態は全拒否です。検査済みの同じZIPから管理用に取り出したpermissions.pyを使用します。次の例は管理用の展開先をカレントディレクトリにした場合です。最初にstatusで確認します。

```powershell
$cli = './src/nymph_toolkit_desktop/permissions.py'
$db = 'D:/ntk-config/desktop.db'
python $cli $db status
python $cli $db grant editor foreground 'D:/Apps/Editor.exe' --allow-lock-check --seconds 600
python $cli $db revoke editor foreground
```

- grantはアプリIDと項目の組ごとに指定します。foregroundは前景、presenceは可視トップレベル窓の有無です。合計16件まで。実行ファイルの絶対パスを正規化して照合します。Explorerはフォルダー窓だけです。照合には未許可窓の実行ファイル情報も一時的に使用します。識別に失敗した場合は不在を断定しません。
- --allow-lock-checkは収集停止に必要なセッション状態確認と復帰時の再照合に同意する指定です。期限は1〜31536000秒、未指定なら撤回・変更まで継続します。範囲を広げるときは追加許可が必要です。タイトル、入力内容、画像の取得、外部送信、PC操作、自動記憶は行いません。
- 診断配信を止めていてもrevokeできます。appliedは変更反映済み、pending（終了値2）は未確認です。statusのappliedが要求したrevision以上になるまで完了扱いにしません。異常終了時は常駐側の起動保留を解決し、同じDBで照合します。DBには許可と反映状態を置きます。実行中のDBや所有確認用ファイルを移動・差し替え・削除しないでください。
- 許可変更時は全履歴を破棄し、残った許可で再取得します。変更前に確定した応答の遅着に備え、利用側でもgrant_id、revision、expires_atを照合します。許可撤回で保存済みMemoryは削除されません。

## 読み取り契約

前景と可視窓の有無は、それぞれの取得直前に許可版と期限を確認します。取得途中で許可が切れたり、撤回・再許可で版が変わったりした場合は、残りの取得を中止し、その回の結果を破棄します。有効な項目は次回に取得し直します。

観測時刻と期限はUTCで返します。時計が戻っても、取得から15分経過した値や公開期限に達した値は返しません。途中の変化が先に失効した場合は、その変化までの履歴を捨てます。続きが読めない場合は `gap_detected` が返るので、`snapshot()` で有効な現在値とカーソルを取り直してください。

管理CLIのstatusは、許可版（revision）・反映版（applied）・有効な許可一覧を同一時点で読み取ります。取得中または応答確定時にロック解除を確認できない場合は、処理中の結果、現在値、履歴を破棄します。状態が回復したら新しいsnapshot()で再同期してください。

Coreが許可した接続からntk.desktop.observation/1のstatus()で起動ID・世代・許可版を確認し、snapshot()のobservationsとcursorを同時に取得します。read_events(cursor, limit=128)は変化だけを返します。応答のcursorから続けます。件数・容量・時間超過、許可変更、ロック・状態不明、復帰、再起動等でgap_detectedならsnapshot()を取り直します。保持はRAMに最大15分・4096件・16 MiBです。通知は最大256件で前景変化を再照会の合図に使います。短時間の全切替の記録は保証しません。window_idは起動内の一時識別子で、失効やWindows側のハンドル再利用をまたいだ同一性は保証しません。
