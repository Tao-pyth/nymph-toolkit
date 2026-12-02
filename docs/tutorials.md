# v1.13.0の22の実行例ガイド

対象は[インストール手順](getting-started.md)で導入したv1.13.0と同版sdistの実行例。1〜9でCore・Memory・文書取込を、10〜16で初期学習、対話/Web入力、AgencyとPersonaの連携を、17〜19でSleepの根拠統合、睡眠活動と合成PCMの特徴抽出を、20で入力候補の準備と明示保存、21でRuntimeライブ診断、22で教師入力を確認する。

## 共通の前提と実行方法

作業場所は導入手順で作った`ntk-v1.13.0`。`.venv`へwheelを通常インストールし、`nymph_toolkit-1.13.0/examples/`を展開する。通常の22例は固定の教材を使い、APIキー、Botトークン、外部サービスのデータは不要。ハイブリッド例は同じPCのループバックTCPとCore所有の子プロセスを使う。

順に22例を実行し、標準出力と標準エラーを`logs/`へ保存する。Runtime診断の例には`--seconds 2`を指定し、短時間だけ診断を有効にして後処理を確認する。失敗した例で止まり、原因を確認してから再実行する。既存の同名ログは上書きされるので、過去の結果を残す場合は先に別名で保管する。

PowerShell:

```powershell
New-Item -ItemType Directory -Path logs -Force | Out-Null
$demos = @('runtime', 'registry', 'connections', 'task_manager', 'activity_changes', 'hybrid', 'module_contract', 'memory', 'document', 'cognition', 'text_interaction', 'web', 'agency', 'agency_execution', 'persona', 'persona_agency', 'sleep', 'sleep_activity', 'voice_audio', 'input_candidate', 'runtime_diagnostics', 'teacher_input')
foreach ($demo in $demos) {
    $demoArgs = @()
    if ($demo -eq 'runtime_diagnostics') { $demoArgs = @('--seconds', '2') }
    & .\.venv\Scripts\python.exe -I -W error ".\nymph_toolkit-1.13.0\examples\${demo}_demo.py" @demoArgs 2>&1 |
        Tee-Object -FilePath ".\logs\${demo}.log"
    if ($LASTEXITCODE -ne 0) { throw "Demo failed: $demo" }
}
```

Bash:

```bash
set -e
set -o pipefail
mkdir -p logs
for demo in runtime registry connections task_manager activity_changes hybrid module_contract memory document cognition text_interaction web agency agency_execution persona persona_agency sleep sleep_activity voice_audio input_candidate runtime_diagnostics teacher_input; do
    demo_args=()
    if [[ "$demo" == runtime_diagnostics ]]; then demo_args=(--seconds 2); fi
    .venv/bin/python -I -W error "nymph_toolkit-1.13.0/examples/${demo}_demo.py" "${demo_args[@]}" 2>&1 |
        tee "logs/${demo}.log"
done
```

1例だけ動かす場合は、上のPythonに対象の`examples/<名前>_demo.py`を渡す。以下の`python`は導入した`.venv`のPythonを指す。開発用cloneでは`.venv`に開発版を入れ、スクリプトのパスを`examples/<名前>_demo.py`へ置き換える。検証対象の版とimport元を先に確認する。

## 1. Runtime：起動から後処理まで

ソース：[runtime_demo.py](../examples/runtime_demo.py)。前提は共通の導入だけ。

`DummyService`が`start`→`run`→`stop`を実行し、`Runtime.wait()`が返した値と停止状態を照合する。

```text
"state": "stopped"
"result": "dummy-result"
"events": ["start", "run", "stop"]
"remaining_tasks": 0
```

実際には1行のJSONで出力する。終了コード0で戻れば、この例の後処理と残存タスク0を確認できる。ファイル保存はしない。契約の詳細は[Runtime](runtime.md)を参照する。

## 2. Registry：登録依存とライフサイクル

ソース：[registry_demo.py](../examples/registry_demo.py)。前提は共通の導入だけ。

ダミー`document`が`memory`に依存する。依存不足から充足への変化を確認し、依存先から起動、逆順に停止する。停止後に登録を解除し、依存不足を観測して全登録を取り除く。

```text
registry and dependency changes: PASS
state: stopped remaining tasks: 0
```

間に表示される`module lifecycle`のstart順はmemory→document、stop順はdocument→memory。`results`に両者の`:done`がある。実行中の実体着脱や、依存先を外しても全機能が動き続けることを示す例ではない。ファイル保存はしない。詳細は[RegistryとModuleGroup](registry.md)。

## 3. Connections：選定・直接通信・保存済み接続

ソース：[connections_demo.py](../examples/connections_demo.py)。一時フォルダへの書込みが必要。

要求側が契約、言語属性、稼働・受付状況を見て提供先を選ぶ。同じ許可済み接続で同期／非同期の直接呼出しとCore経由呼出しを確認する。同じ一時保存先でCoreを2回起動し、2回目は検証された保存済み接続を再利用する。

```text
requester selection, direct/sync/async and mediated calls: PASS
persisted binding reused after restart, fresh module state: PASS
history drained, remaining tasks: 0
```

内部では未保存履歴0、起動IDが2つ、接続の初回保存が1回であることも照合する。停止・再起動の区切りを持つ接続再利用であり、失敗操作の自動再送ではない。詳細は[Connections](connections.md)。

## 4. TaskManager：予定到達の通知とNymphによる終了

ソース：[task_manager_demo.py](../examples/task_manager_demo.py)。一時フォルダへの書込みが必要。

Nymph役ダミーが調査を登録する。予定時間の到達後も活動が続くことを確認し、ダミーが終了要求を出す。Coreは実行側の安全な区切りと後処理を待つ。2回目のCore起動で履歴を読み、ダミーが新たな活動を登録する。

```text
run 1: previous activity records=0, active activities=0
run 1: planned time reached; activity continues (running)
run 1: Nymph requested finish; cleanup completed (stopped)
run 1: remaining tasks=0, unsaved history=0
```

run 2では過去履歴の件数が正になり、登録前の活動は0。その後も同じ通知・終了確認が続く。履歴件数を固定値と見なさない。Coreによる活動の価値判断、予定到達での自動終了、再起動後の自動活動復元は行わない。詳細は[活動管理](task-manager.md)。

## 5. 活動変更：予定・優先度・中断と再開

ソース：[activity_changes_demo.py](../examples/activity_changes_demo.py)。一時フォルダへの書込みが必要。

Nymph役ダミーが未開始の活動を即時開始へ変更し、優先度を指定する。中断中に期間を短縮して予定到達を通知させ、次に延長する。例では実行枠を1に設定し、別活動が枠を使う間は再開を待機させる。枠が空くと保持した同じ処理の続きから再開し、終了要求で後処理する。

```text
run 1: shortened deadline notified while paused; Nymph extended the plan
run 1: resumed once from retained position, cleanup complete
run 1: remaining tasks=0, unsaved history=0
```

run 1の`previous evidence`は0、run 2では正。両回とも`restored activities=0`を確認する。内部では実行関数の起動が1回、元の要求と変更後の要求が別に保持されることも照合する。優先度による自動中断や、Core再起動を越えた継続状態の復元は示していない。詳細は[活動変更の契約](task-manager.md)と[ADR 0021](adr/0021-v0.6-activity-changes.md)。

## 6. ハイブリッド：Core所有の子・RPC・ストリーム・活動

ソース：[hybrid_demo.py](../examples/hybrid_demo.py)、同じフォルダの[hybrid_dummy.py](../examples/hybrid_dummy.py)。2ファイルを一緒に置き、子プロセス起動とループバックTCPを利用できる環境で実行する。

親のLOCAL配置にNymph役、PROCESS配置にworkerを置く。直接RPCの結果のPIDが親と異なること、バイト列の送受信、遠隔活動の予定到達後の継続と明示終了を照合する。最後に通信窓口を閉じてCoreを止め、子の終了コード0・後処理確認済み・残存タスク0を確認する。

```text
PASS: direct RPC, stream, period notification, Nymph finish, child cleanup; remaining tasks=0
```

例はダミーのimport用に`examples/`を親・子へ渡す処理を含む。通常の機能はCoreと同じPython環境へインストールする。例の`PYTHONPATH`調整を製品共通の配置要件にはしない。詳細は[ハイブリッド実行](hybrid.md)。

## 7. 接続契約：Contractsだけを参照する機能

ソース：[module_contract_demo.py](../examples/module_contract_demo.py)と[contract_dummy.py](../examples/contract_dummy.py)。同じフォルダに置く。起動側が事前検証・登録し、公開ContractsだけをimportするSubsystem/Adapterが直接/Core経由RPC、byte stream、予定時間通知後の継続、Nymphの終了指示と後処理を確認する。

```text
PASS: public Contracts, Subsystem/Adapter, direct/Core RPC, stream, Nymph activity, cleanup
```

前の行にrpc/stream/activity/registrationの結果を表示する。初期化後のprovide拒否も確認する。恒久保存や本番機能の実装例ではない。[6契約](module-contracts.md)と[移行手順](migration-v1.md)を参照する。

## 8. Memory：出典付き記録と再起動後の取得

ソース：[memory_demo.py](../examples/memory_demo.py)と[memory_requester.py](../examples/memory_requester.py)。MemoryをPROCESS、要求側ダミーをLOCALへ配置し、Coreが許可した直接通信とCore経由でput/get/queryを実行する。経験/知識・出典の保存、同一IDの冪等・競合・未発見/不正入力、8件ページを確認する。同じ保存先で2回起動し、同じID・sequence・保存時刻が返ることを照合する。

```text
{'restored': False, 'routes': 'direct+core', 'page_count': 8}
{'restored': True, 'routes': 'direct+core', 'page_count': 8}
PASS: Memory persistence, provenance, direct/Core RPC, restart, cleanup
```

例の個別RPC期限は5秒、複数操作をまとめる全体RPC期限は30秒として分ける。Core履歴とMemoryのSQLiteを別の場所へ保存し、子の後処理と終了を確認する。例は一時ディレクトリを削除して終了するため、次のスクリプト実行へ記憶を保持する例ではない。保持する実利用では専用の絶対パスを指定する。[Memoryの契約・設定](memory.md)を参照する。記憶統合・忘却・学習は実装していない。

## 9. Document：文書取込とMemory連携

ソース：[document_demo.py](../examples/document_demo.py)と[document_requester.py](../examples/document_requester.py)。共通手順の通常wheelと同版sdistで実行する。

一時rootの自作Markdown→Document Adapter→Memoryを接続し、直接/Core経由の取込、冪等性、失敗/競合、再起動取得、後処理を確認する。最後に`PASS: Document text, provenance/hash, Memory commit/restart, direct/Core RPC, cleanup`を表示し、文書/DBを含む一時保存物を削除する。途中でdict以外の結果が出た場合は[Documentガイド](document.md)の失敗・結果不明を確認する。

## 保存物と確認の限界

| 対象 | この例での扱い |
|---|---|
| Runtime・Registry | FileStoreの履歴を作らない |
| Connections・TaskManager・活動変更・Hybrid・接続契約 | OSの一時フォルダにFileStoreを作る。通常終了時に例がフォルダを削除する |
| Connections等の2回起動 | 1回のスクリプト実行内で同じ一時保存先を使う。次回スクリプト実行は新しい一時保存先になる |
| Memory | 同じ一時保存先で2回起動。専用SQLiteとCore履歴を別保存し、通常終了時に削除 |
| Document | 同じ一時root・DBで取込と再起動取得を確認し、通常終了時に削除 |
| Runtimeライブ診断 | 一時保存先でRuntimeを起動し、診断を終了してから保存先を削除 |
| `logs/*.log` | 上のコマンドで保存した出力。例の終了後も作業フォルダに残る |
| 恒久保存先 | ライブラリ利用者がFileStore構築時に指定する。主・予備を分け、同じ主保存先を複数Coreで同時使用しない |

保持日数、バッチ件数、通知間隔、通信期限、実行枠、転送量などの例中の値はデモ用であり、ライブラリの既定値や性能保証ではない。ファイル保存の詳細は[Connectionsの保存契約](connections.md)を参照する。

各例の終了コードと期待出力を確認する。Tracebackや終了後の例外が出た場合は[トラブルシューティング](troubleshooting.md)へ進む。本版の配布と受入は[検証記録 #182](https://github.com/Tao-pyth/nymph-toolkit/issues/182)、公開後の取得・導入確認は[公開課題 #183](https://github.com/Tao-pyth/nymph-toolkit/issues/183)に記録する。

## Cognition（10番目）

同じ版のsdistの`cognition_demo.py`を実行する。Document→Memoryの文書を要求側の区切り/ラベルで学習し、頻度・局所語順・関連・出典区分・根拠、冪等/競合と再起動を照合する。最後に`PASS: Cognition learning, evidence, source separation, Memory/Document, restart, cleanup`と表示し、一時文書・DBを削除する。[Cognitionガイド](cognition.md)の能力の限界と失敗時動作を参照する。

## Text InteractionとWeb（11・12番目）

`python -I -W error nymph_toolkit-1.13.0/examples/text_interaction_demo.py`は観測・教師入力・訂正・根拠照会、`python -I -W error nymph_toolkit-1.13.0/examples/web_demo.py`はローカルHTTPのHTML取得・出典保存・明示学習を行い、PASSと後処理確認で終了する。一時データを削除し、外部Webサイトには接続しない。`python -I -W error nymph_toolkit-1.13.0/examples/text_interaction_demo.py --interactive --data-dir .local/text-session`でJSON-lines入力と永続データを利用できる。5操作・入力形式・EOF・DB移行・制約は[入力/訂正ガイド](interaction.md)を参照する。

## Agencyの活動決定（13番目）

`python -I -W error nymph_toolkit-1.13.0/examples/agency_demo.py`は実Memory/Cognitionへ接続し、未知語の調査→学習後の活用→睡眠圧による休息の決定を確認する。さらに再起動後、同じ決定IDから元の結果を読み、所有資源を回収して終了する。13番目の例。実行への適用循環はv1.6。[契約・入力](agency.md)を参照する。

## Agencyの活動循環（14番目）

14番目は`python -I -W error nymph_toolkit-1.13.0/examples/agency_execution_demo.py`。[活動循環ガイド](agency-execution.md)の契約で明示的に開始し、Agencyが選択したstudyでCognitionを学習させる。学習結果からapplyへ移り、睡眠圧の観測変更で休息へ切り替え、同じ活動を再開し、haltで安全に終了する。教材は教師情報付きで、一般的な会話やSleep本実装ではない。

## Persona（15番目）

`python -I -W error nymph_toolkit-1.13.0/examples/persona_demo.py`。初期curiosity=500/sociability=400を読み、外部差分で600/350へ更新し、両経路・同じIDの再要求・版競合・2回の起動で保存を確認する。最後にPASSを表示して後処理まで終了する。保存先は例の一時フォルダで、終了時に削除する。値と根拠は例の明示入力。[契約と保存](persona.md)、[検証範囲](validation/v1.7.md)を参照。

## PersonaとAgency（16番目）

`python -I -W error nymph_toolkit-1.13.0/examples/persona_agency_demo.py`。実Cognitionの学習後、同じ観測・目標を維持し、休息への特性だけを500→1000→500と外部更新する。Agencyが知識活用→休息→同じ継続の再開を選び、Coreへ適用する。2回の起動で特性/判断履歴と活動非復元を確認し、PASSを表示して後処理まで終了する。一時保存先は正常終了時に削除する。[連携と保存](persona-agency.md)・[検証範囲](validation/v1.8.md)。

## 17. Sleep：根拠統合・夢の失効・再起動

`python -I -W error nymph_toolkit-1.13.0/examples/sleep_demo.py`。実Memory/Cognition/Personaから根拠を取得し、出典別の統合・減衰/忘却・夢の失効を照合する。人格案は利用側が明示適用し、原本/学習は維持する。2回の起動で状態/履歴を確認し、PASSを表示して後処理する。一時保存先は正常終了時に削除する。[契約](sleep.md)・[検証](validation/v1.9.md)。

## 18・19. 睡眠活動と合成PCMの音響特徴

続けて`python -I -W error nymph_toolkit-1.13.0/examples/sleep_activity_demo.py`と`python -I -W error nymph_toolkit-1.13.0/examples/voice_audio_demo.py`を実行する。前者はAgencyの休息→実Sleep→Persona適用→次判断、後者は外部接続なしの合成PCM特徴を確認する。

`voice_capture.py`を使ってDiscordへ接続する場合は、告知/同意・資格情報・任意依存を用意する。[音声ガイド](voice.md)の設定に従う。実モデル/実サービスの確認状況は[B10](validation/v1.10.md)。

## 20. 入力候補の準備と明示保存

`python -I -W error nymph_toolkit-1.13.0/examples/input_candidate_demo.py` は、既定値補完型・模擬AI型でWeb・文書・対話由来の教材を準備し、候補の検証と実Memoryへの明示保存を実行する。実AI前処理を使う場合は、任意依存`[ai]`、モデル、APIキーと送信許可を設定する。[契約とResponses APIの設定](adr/0033-input-candidate-contract.md)

<a id="runtime-diagnostics-demo"></a>

## 21. Runtimeライブ診断

一括実行の`python -I -W error nymph_toolkit-1.13.0/examples/runtime_diagnostics_demo.py --seconds 2`は、ローカル画面のURLを表示し、2秒の待機後に診断とRuntimeを停止する。画面を操作する場合は`--seconds 60 --open`を指定し、固定天気、使用量、許可済みの状態照会を確認する。報告設定とLD-01〜09は[ADR 0039](adr/0039-runtime-live-diagnostics-adapter-contract.md)を参照する。

`python -I -W error nymph_toolkit-1.13.0/examples/runtime_diagnostics_demo.py --launcher --seconds 300 --open` で起動前の画面を開く。**Runtimeを起動**を押すと、サンプルのNymphが活動を登録する。「活動の予定と実績」で対象カードの**中断**、**再開**、**活動を終了**を使う。運用では `BrowserLauncher` に操作を許す要求元を設定し、既存の要求側APIで活動を登録する。 [ADR 0041](adr/0041-browser-runtime-launcher.md)

サンプル活動の終了後、**Runtimeを停止**を押すと後処理を経て「停止済み」になる。同じタブの**Runtimeを再起動**から新しいRuntimeを起動でき、最初のサンプル活動は新しい起動に登録されない。運用で再起動を許可する構成は `restart_factory` に新しい構成を組み立てる関数を渡す。 [ADR 0042](adr/0042-browser-runtime-stop-and-restart.md)

<a id="runtime-launcher-credentials"></a>

### ランチャーからBotトークン・APIキーを登録

対応するアダプタを登録した構成で、**アダプタの状態と出力**から対象を選び、**管理項目**の **設定を呼び出す** を押す。通常の設定値が表示される。資格情報は個別の **表示** を押したときに取得され、**隠す** や **設定を閉じる** で再び隠れる。各欄の **登録・更新** で保存でき、Runtimeの起動前にも使える。

この実行例でDiscord Voiceを登録するには `--launcher --voice-config LOCAL_CONFIG_JSON` を指定する。`discord-voice` の管理項目でサーバーIDと音声チャンネルIDを設定できる。変更はそのJSONに保存し、次のRuntime起動・再起動で適用する。**Discord Botトークン** の個別表示は `credentials_file` の保存値を参照する。環境変数による上書きは次の明示セッション開始時にも優先する。[保存先とDiscord側の設定](voice.md#voice-credentials-file)

<a id="runtime-launcher-autostart"></a>

長時間使う場合は `python -I -W error nymph_toolkit-1.13.0/examples/runtime_diagnostics_demo.py --launcher --stay-open --port 49744 --open` でサンプル構成のランチャーを開きます。URLは `http://127.0.0.1:49744/` です。ポートは省略するとOSが割り当てます。使用中のポートを指定した場合は起動が失敗します。ブラウザーを閉じてもランチャーは稼働し、同じURLを開き直せます。

Windowsのサインイン時に開く場合は、現在のユーザーのサインインをトリガーに、対話セッションで上のコマンドを実行するタスクを登録します。実行ファイルには導入済みPythonの絶対パス、開始場所には導入フォルダの絶対パスを指定します。タスクの実行時間制限を外し、多重起動は新しいインスタンスを開始しない設定にします。自動で開くのは画面までで、Runtimeは「Runtimeを起動」を押してから稼働します。自動起動を止めるときはタスクを無効化します。

## 22. Teacher Inputの教示・訂正・照会

`python -I -W error nymph_toolkit-1.13.0/examples/teacher_input_demo.py` は、一時フォルダーの原文で、教師注釈、訂正、短文の分節、基本形の根拠照会を実行します。成功時は `PASS: Teacher Input lesson, correction, segmentation and evidence` と表示し、Runtimeを停止します。[対話モードと既存原文の指定](interaction.md#japanese-teacher-input)

## v1.14開発候補の23番目の実行例

`python examples/calendar_demo.py` は、予定を登録し、Nymph役が空き時間を選び、TaskManagerで活動の実行を確認します。`--browser --data-dir` を指定すると、ローカルブラウザーから明示登録と期間照会ができます。[予定表の使い方](local-calendar.md)
