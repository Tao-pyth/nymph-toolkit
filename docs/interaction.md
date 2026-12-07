# Text Interaction・Web入力と学習訂正

R37・[ADR 0031](adr/0031-v1.4-text-web-and-correction.md)でText/Web入力と注釈訂正を実装し、v1.8.0へ同梱した。v1.18開発候補では[Text Interaction](#text-interaction-zip)と[Web](#web-adapter-zip)、v1.19開発候補では[Input Candidate](#input-candidate-zip)を個別ZIPで導入する。初期の検証範囲は[B04記録](validation/v1.4.md)、後続の進捗は[実装記録](implementation-progress.md)を参照する。

## 観測から訂正まで

```mermaid
flowchart LR
    U["利用者の文章・教師注釈・訂正"] --> T["Text Interaction"]
    H["許可originのHTTP文書"] --> W["Web Adapter"]
    T -->|"observe / put"| M["Memory：出典付き原本"]
    W -->|"ingest / put"| M
    T -->|"learn / correct / inspect"| C["Cognition：注釈と集計"]
    C -->|"get：原本と照合"| M
```

矢印はCoreが管理・許可した契約の呼出し。Core経由も利用できる。取得・保存・学習は別操作であり、文章を保存しただけでは学習しない。教師が語の区切り・概念ラベルを指定する。自然な自由会話、未分割文の自律学習、完全な意味理解を提供するものではない。

## 登録と配置

| 機能 | factory | 設定 | 提供する契約 |
|---|---|---|---|
| Text Interaction | `nymph_toolkit_text_interaction:factory`（開発候補のZIP） | `memory_module_id`・`cognition_module_id` | `ntk.text.interaction/1` |
| Web | `nymph_toolkit_web:factory`（開発候補のZIP） | `memory_module_id`・`allowed_origins` | `ntk.web.import/1` |
| Cognitionの訂正 | `nymph_toolkit.subsystems.cognition:factory` | 既存設定に`enable_revision: true` | 既存learning/1に加え`ntk.cognition.revision/1` |

Contractsはそれぞれ`nymph_toolkit.contracts.text_interaction`、`.web`、`.cognition_revision`から`*_KEY`・`*_CONTRACT`をimportする。TextはMemoryとCognition、WebはMemoryへの必須依存をModuleSpecに記載する。Cognitionには両契約を広告する。完全な構成例は[interaction_setup.py](../examples/interaction_setup.py)。全操作はASYNC、LOCAL/PROCESSとも同じ意味を持ち、frame上限は65536 bytes以上。

提供先IDは要求側の設定値。候補の契約と稼働状況を確認して初回にbindし、同一起動内で相手を固定する。満杯はTemporaryUnavailable。自動選定し直し・再送・定期healthを追加しない。

## Text Interactionの操作

| 操作 | 引数 | 結果・担当 |
|---|---|---|
| observe | `record` | Memory putのreceipt。Memoryの6項目と4096 JSON bytes制限に従う |
| learn | `record_id, *, tokens, concepts` | Cognition learnのreceipt。原本と注釈を照合 |
| inspect | `token, *, source_kind=None, after=0, limit=8` | 頻度・隣接語順・概念関連と根拠 |
| get_revision | `record_id` | 現在の注釈・根拠・revision |
| correct | `record_id, *, command_id, expected_revision, tokens, concepts` | 訂正命令のreceipt |

入力はJSON値。受付時に複製し、ローカル呼出側の後からの変更を取り込まない。各提供先の入力検証と業務エラーを維持し、保存成功を学習成功とは扱わない。これはAPIの利用窓口であり、活動の価値判断をしない。

<a id="text-interaction-zip"></a>

### Text Interactionの個別ZIPと従来設定の移行

公式 `ntk-text-interaction-1.18.0.zip` を構成ルートのinboxへ置き、以前の `nymph_toolkit.adapters.text_interaction:factory` 登録で使ったモジュールIDを引き継ぎます。Memory・CognitionのDBパスと接続先IDを維持し、Cognitionで注釈の訂正契約を有効にします。

```toml
[adapters.text]
package = "ntk.text_interaction"
source = "official"
version = "1.18.0"
placement = "local"

[adapters.text.dependencies]
memory_module_id = "memory"
cognition_module_id = "cognition"
```

Text Interactionのみを選ぶ構成で、文章観測、明示学習、注釈の訂正と照会を使えます。Webも選ぶと取得した文書を同じMemoryに保存し、任意の時点で学習を指示できます。[起動構成](adapter-zip.md#adapter-configuration)・[個別配布の判断](adr/0071-v1.18-official-text-interaction-zip.md)

## 訂正契約と保存形式

初回学習のrevisionは0。訂正で注釈が変わると1増え、同じ注釈なら`no_change`で同じrevisionを返す。成功は`record_id`・`command_id`・`revision`・`status`（`applied`または`no_change`）のdict。同じ命令IDと入力は過去receiptを返すため、その後に別の訂正があっても再適用しない。現在値が必要ならget_revisionを呼ぶ。

command_idはCognition内で一意、非空・前後空白なし・UTF-8 128 bytes以下。expected_revisionは0〜2^63−2のintでbool不可。語の区切り・ラベルの上限は[初期学習](cognition.md)と同じ。Memory本文・fingerprint・出典区分を再照合し、Memoryは編集しない。訂正後に古いlearnを送って巻き戻すことはできない。

| 業務失敗 | 意味・次の操作 |
|---|---|
| cognition.invalid | 不正な注釈・命令ID・版、原本と注釈の不一致 |
| cognition.not_found | 未学習。必要ならlearnを明示する |
| cognition.revision_conflict | 古い版。get_revisionで確認して利用者が判断する |
| cognition.command_conflict | 同じ命令IDに異なる入力。新しい操作か再照会かを判断する |
| cognition.conflict | 根拠または既存学習との不一致 |
| cognition.history_full | 最大4096訂正命令に到達。過去命令を消さず拒否する |
| cognition.storage | 保存障害。状態を確認するまで成功とも未適用とも断定しない |

学習例の最大256件と訂正命令4096件は別。訂正は現在注釈・revision・変更前後とreceiptを一つのSQLiteトランザクションで保存する。

`enable_revision`を省略するとfalse。trueで既知の形式1を検証してから形式2へトランザクション移行する。未知形式・破損・異なるMemory IDは上書きしない。**移行前に停止したDBのバックアップを運用側で取得する。形式2は旧v1.3バイナリで読めない。** 新コードでは訂正を無効化しても形式2のlearn/inspectを利用できる。これは個体の複製・移植機構ではない。

## Webの操作と取得条件

`ingest(request)`は`url`・`record_id`・`kind`・`source_kind`・`occurred_at`の5文字列を受ける。区分・ID・時刻はMemoryの制約に従い、取得前に検証する。成功はMemory putのreceipt。同じIDでも本文・取得出典が変わればMemory側で競合になる。

- `allowed_origins`例：`["https://example.org", "http://127.0.0.1:8080"]`。scheme/host/portを照合し、path/queryは指定しない。
- URLはHTTP(S)のみ、最大2048文字。userinfo・fragment・空白・制御文字・不正ポート・backslashを拒否する。URLはASCIIで渡し、非ASCII pathはpercent-encode、hostはIDNAを用いる。
- GETのみ。環境proxy・cookie・認証を使わず、HTTPSは既定の証明書検証を維持。最大3回のredirectは各遷移でoriginを確認する。
- 非圧縮のUTF-8 text/plainまたはtext/html、取得上限65536 bytes。読込予算3秒・個々のblocking操作は最大2秒。進行中のblockingやOSのDNS解決を予算時刻に強制終了する保証ではない。
- HTMLはscript/style/head/noscript/template/iframe/objectを除き、本文区切り・文字参照を処理する。CSS可視性・JS生成DOM・ブラウザー表示の再現ではない。
- sourceは`url`・`final_url`・取得bytesの`sha256`を持つJSON文字列。取得原文と、保存した抽出文章を区別する。
- Memoryの正規化後4096 JSON bytes上限を超えたら保存せず`web.too_large`。切捨て・自動分割・巡回・暗黙の学習はしない。

`web.invalid/origin/redirect/unsupported/too_large/http/read/timeout`は取得前後の業務失敗で、この場合Memory putを呼ばない。putに進んだ後はMemoryの結果を返す。origin制限は運用上の取得許可であり、敵対的DNSや機能を隔離する境界ではない。

<a id="web-adapter-zip"></a>

### Webの個別ZIPと従来設定の移行

公式 `ntk-web-1.18.0.zip` を構成ルートのinboxへ置き、[起動構成](adapter-zip.md#adapter-configuration)に追加します。以前の `nymph_toolkit.adapters.web:factory` 登録で使用したWebのモジュールID、Memory ID、許可originを引き継ぎます。MemoryのDBパスは既存の基礎構成で指定します。

```toml
[adapters.web]
package = "ntk.web"
source = "official"
version = "1.18.0"
placement = "process"

[adapters.web.dependencies]
memory_module_id = "memory_main"

[adapters.web.config]
allowed_origins = ["https://example.org", "http://127.0.0.1:8080"]
```

Documentと同じ `ntk.toml` に選択できます。許可originは1〜32個の非空文字列です。各originは従来どおりscheme、host、portで照合します。[個別配布の判断](adr/0070-v1.18-official-web-zip.md)・[検証](validation/v1.18-official-web-zip.md)

<a id="input-candidate-zip"></a>

### Input Candidateの個別ZIPと従来設定の移行

v1.19開発候補の公式 `ntk-input-candidate-1.19.0.zip` は、既存の `ntk.input.prepare/1` だけを提供します。既存の候補台帳AdapterとSQLiteは本体wheel側に残します。従来の準備アダプタ設定を同じモジュールIDの `[adapters.<module_id>.config]` へ写し、台帳側の `preparation_module_id` にそのIDを指定すると、保存済み候補と台帳DBを引き続き利用できます。自動設定移行はしません。

移行時はNTKを停止し、`ntk.toml`・存在する場合は `ntk.lock`・候補台帳SQLiteをバックアップします。CoreのGroup factoryから、従来の `nymph_toolkit.adapters.input_candidate:factory` による準備Adapter登録だけを外します。台帳・Memoryと、そのモジュールID、台帳DBの `path`、保持設定は維持します。ZIP選択テーブルの名前には、台帳の `preparation_module_id` と同じ既存の準備用モジュールIDを使います（例 `prepare`）。従来のmethod・既定値・モデル・操作・期限を新しい `[adapters.prepare.config]` へ手動で写します。AI方式では旧設定の `provider = "responses"` を削除し、`enable_ai = true` を追加します。新ZIPはResponses APIに固定です。旧設定が `provider = "codex"` の場合は公式ZIPへ移行できません。公式wheelもResponses API専用であり、Codex CLI経路は後続課題 [#207](https://github.com/Tao-pyth/nymph-toolkit/issues/207) に残っています。独自のCodex実装を使う場合は、その実装側の登録・移行手順を維持してください。公式wheelの直接登録でCodexを継続できるとは案内していません。資格情報は実値を写さず `api_key_ref = "credential:OPENAI_API_KEY"` のような参照へ置き換えます。台帳の `preparation_module_id` は変更しません。

別配布物の `nymph-toolkit-input-candidate` wheelとZIPは、同じPython import名を使うため同じ環境に同時インストールした状態ではZIPを選べません。wheelを使っていた場合は、NTKを起動するPython環境でZIPへ切り替える前に個別wheelを外します。本体wheelに含まれる旧 `nymph_toolkit.adapters.input_candidate` 実装や候補台帳SQLiteは削除しません。

```powershell
python -m pip uninstall nymph-toolkit-input-candidate
```

起動後は `ntk.lock` の選択ZIPとSHA-256を確認し、台帳の `get_candidate` で移行前の候補IDが同じ本文・出典で取得できることを照合します。Memoryには自動保存されません。必要な候補だけ、従来どおり明示的に `adopt` します。SQLiteの形式変更やレコード再作成はありません。

```toml
[adapters.prepare]
package = "ntk.input_candidate"
source = "official"
version = "1.19.0"
placement = "process"

[adapters.prepare.config]
method = "defaults"
configuration_version = 1
enable_ai = false
defaults = { document = { kind = "knowledge", source_kind = "reported" }, web = { kind = "knowledge", source_kind = "reported" }, conversation = { kind = "experience", source_kind = "observed" } }
```

マニフェスト上の `defaults` は `mock_ai` / `ai` でも選択できるよう省略可能ですが、`method = "defaults"` の実設定にはJSON objectの `defaults` が必要です。`defaults = {}` も有効で、その場合は各要求の `kind`・`source_kind` と必須の `occurred_at` を明示します。ラベルが不足すると `needs_input` が返ります。`mock_ai` / `ai` では `defaults` を設定せず、それぞれの方式固有項目を使います。

`method` は `defaults`、`mock_ai`、`ai` から選びます。実AI方式はResponses APIに固定します。AI方式では、NTKを起動するPython環境へ `httpx==0.28.1` を事前に導入してください。ZIP導入機能は依存を自動インストールせず、起動時に不足または版違いを検出して停止します。

```powershell
python -m pip install httpx==0.28.1
```

起動時に `model_id`・`operation`・`timeout` と `api_key_ref = "credential:OPENAI_API_KEY"` を設定します。設定・ロックにAPIキーそのものは保存しません。各要求で `permission = {"destination":"responses","fields":["content"]}` が完全一致した場合だけ本文を送ります。明示値・出典・記録ID・時刻は送信しません。候補をMemoryへ保存するかは、既存台帳への採用操作で要求側が明示します。[判断](adr/0075-v1.19-official-input-candidate-zip.md)・[検証](validation/v1.19-input-candidate-zip.md)

## 取消・終了・連携エラー

各Adapterは同時受付1件。所有worker/taskと窓口の後処理が終わるまでstopは待つ。受付済み処理の呼出側を取り消しても、処理は保存まで進む場合があるため、未保存保証とはしない。結果不明・期限切れでも自動再送しない。Memory IDで原本を取得し、訂正後の現在版は原文IDで照会する。

LinkFailureでは窓口close、要求元の中断完了報告、対象のhealth申請を行う。新しい明示要求から再接続し、元の操作を再実行しない。後処理やusage報告が重ねて失敗しても、元のOutcomeUnknownを通常の保存失敗へ置換しない。

## 実行例とJSON-linesコンソール

開発候補の例は本体を導入し、同版のsdistにあるソースからZIPを生成して使う。公開版v1.12.0の実行例は[公開版の手順](tutorials.md)を参照する。

```powershell
python tools/build_adapter_zip.py text-interaction web --out-dir dist/adapters
python examples/text_interaction_demo.py --adapter-zip dist/adapters/ntk-text-interaction-1.18.0.zip
python examples/web_demo.py --adapter-zip dist/adapters/ntk-web-1.18.0.zip --text-adapter-zip dist/adapters/ntk-text-interaction-1.18.0.zip
python examples/text_interaction_demo.py --adapter-zip dist/adapters/ntk-text-interaction-1.18.0.zip --interactive --data-dir .local/text-session
```

最初の2例は一時データを使いPASSで終了する。Web例は所有するローカルHTTPサーバーを使用し、インターネットへ接続しない。対話モードは1行1JSON指示・1行1JSON結果で、EOFで後処理して終了する。Windows端末はCtrl+Z→Enter、通常のUnix端末はCtrl+D。Ctrl+CもRuntimeの停止を待つ。`--data-dir`は対話モード専用で、未指定は終了時にデータを削除する。

```json
{"operation":"observe","args":[{"record_id":"lesson","kind":"experience","content":"猫 は 眠る","source_kind":"reported","source":"console:user","occurred_at":"2026-11-24T00:00:00Z"}]}
{"operation":"learn","args":["lesson"],"kwargs":{"tokens":["猫","は","眠る"],"concepts":["wrong"]}}
{"operation":"correct","args":["lesson"],"kwargs":{"command_id":"fix-1","expected_revision":0,"tokens":["猫","は","眠る"],"concepts":["sleep"]}}
{"operation":"inspect","args":["猫"]}
```

保存・学習・訂正のreceiptと、最後にsleepへの関連・根拠付き集計を返す。OperationFailure等の値には`type`を添えてJSON化し、不正コマンドや例外は`error`・`message`で返す。入力待ちはCoreのイベントループを止めない。自由文へ自動返答するチャットではない。

<a id="japanese-teacher-input"></a>

## v1.13開発候補の教師入力

Teacher Input Adapterは、利用者の教示、訂正、分節、根拠照会をCognitionに渡します。`nymph_toolkit.adapters.teacher_input:factory` で登録し、`nymph_toolkit.contracts.teacher_input` の `TEACHER_INPUT_CONTRACT` を広告します。設定の `cognition_module_id` に `ntk.cognition.japanese/1` を提供する機能を指定します。[日本語分節の登録手順](cognition.md#japanese-segmentation)

| 操作 | 引数 |
|---|---|
| teach | `record_id, *, annotation` |
| correct | `record_id, *, command_id, expected_revision, annotation` |
| get_annotation | `record_id` |
| segment | `text, *, limit=3`。容量のため下位候補を省いた場合は `truncated: true` |
| inspect_form | `surface, base_form, *, after=0, limit=8` |

先に既存のMemoryかText Interactionのobserveで原文を保存します。次に同じ原文IDと教師注釈を提出します。受領結果と現在の注釈はCognitionが保持します。タイムアウトや取消後は、原文IDで現在の注釈と版を確認してください。既存Text Interactionの5操作はそのまま使えます。[ADR 0048](adr/0048-v1.13-teacher-input.md)

自作の入力画面では、原文IDと注釈の集め方を変更できます。[構成例](../examples/interaction_setup.py)の `enable_teacher=True` は、Cognitionの `japanese_path` と提供契約を合わせて登録します。Teacher Inputのfactoryは初期化中に5操作を登録し、最初の要求時に設定されたID・提供契約・空き容量を照合します。入力を受け付けたらJSON値を複製し、同一プロセスの呼出元が後から注釈を書き換えても提出内容を保ちます。

自作側で長い結果を返す場合は `nymph_toolkit.contracts.framing.result_frame_budget(value)` でNTK符号化後の返信予算を求め、`context.settings.max_frame_bytes` と照合できます。分節結果には、容量のために候補を省いた場合だけ `truncated: true` が付きます。

処理中に呼出元が待機を取り消した場合、書き込みは完了し得ます。`get_annotation` で現在版・注釈を確認し、訂正を改めて実行する意思がある場合は、元と同じ命令ID・版・注釈で明示的に再提出します。保存済みなら同じ受領結果が返り、未受付で版が一致すればこの提出で初めて適用されます。停止時は受付を閉じ、処理中の要求を待ってから接続を解放します。[Teacher Inputの実装](../src/nymph_toolkit/adapters/teacher_input/__init__.py)・[Coreの登録契約](module-contracts.md)

通常例は一時フォルダーに合成原文を作り、教示、訂正、分節、出典照合を行います。

```powershell
python examples/teacher_input_demo.py
```

対話モードは、既存の `memory.db` を使う明示フォルダーで起動します。先に[Text InteractionのJSON Lines例](#text-interaction-zip)を動かし、同じ `--data-dir` に原文を登録して終了します。同じフォルダーは一度に一つのRuntimeで開いてください。

```powershell
python examples/teacher_input_demo.py --interactive --data-dir lesson-work
```

UTF-8のJSONを一行ずつ送ります。下の行は `dog-ran` が原文「犬が走った」の記録IDの場合です。

```json
{"operation":"teach","args":["dog-ran"],"kwargs":{"annotation":[["犬","犬"],["が","が"],["走った","走る"]]}}
```

各行に一つのJSON結果が返ります。入力を閉じるとRuntimeが停止し、次回起動時に教示・訂正を照会できます。[B13-02の検証](validation/v1.13-teacher-input.md)

v1.14の開発候補では、原文IDと観測IDを選んで行為の照合を求める教師用の操作も使えます。[観測照合](event-alignment.md)

v1.15の開発候補では、学習済みの短文構造を使って会話内の根拠を参照できます。運用側は会話IDと連続するターン番号を渡し、候補が複数の場合は提示された番号で確認します。[テキスト対話](text-dialogue.md)

v1.16の開発候補では、教師入力の別構成で、未知語や誤った注釈を原文ID付きの候補として保留し、承認する教材を選べます。[教材候補と教師の判断](japanese-review.md)
