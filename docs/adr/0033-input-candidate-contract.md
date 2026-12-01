# ADR 0033 入力候補の共通契約と前処理アダプタ

## 状態

2026年11月24日の提案をもとに、2026年11月28日にv1.11.0の開発範囲と標準化方針を採用した。親[#174](https://github.com/Tao-pyth/nymph-toolkit/issues/174)、設計[#176](https://github.com/Tao-pyth/nymph-toolkit/issues/176)、実装[#177](https://github.com/Tao-pyth/nymph-toolkit/issues/177)。配布・受入・公開後確認は別に追跡する。

## 背景

Webと文書は取得元ごとに本文と出典を組み立て、対話の観測は要求側から記録を受け取る。これらの経路で、既定値の補完やAI APIによる変換を共通の形式で検証し、採用できるようにする。入力経路と記録区分は独立させる。たとえば、発言があった事実は対話の観測、その発言が伝える外部の出来事は伝聞として扱える。[ADR 0027](0027-v1.1-memory.md) · [ADR 0028](0028-v1.2-document-adapter.md) · [ADR 0031](0031-v1.4-text-web-and-correction.md)

## 決定案

### 取得から保存まで

入力元アダプタが取得済み本文と出典を組み立て、要求側が選んだ前処理アダプタの `prepare(request)` に渡す。前処理の返却を共通検証し、要求側が採用した候補を既存の `records/1` に明示的に保存する。学習は保存IDを使う別操作とする。Coreは接続と実行を管理し、候補の採否と次の操作はNymphまたは明示的に操作する要求側が決める。

### 必須項目と結果

| 項目 | 契約 |
|---|---|
| `record_id` | 要求側が指定する保存用ID。前処理で固定する |
| `input.input_type` | `web` / `document` / `conversation` |
| `input.content` | 取得・抽出済みの非空本文 |
| `input.source` | 入力元が確定した出典参照。取得元と根拠を追える非空文字列 |
| `input.acquisition` | 取得処理の識別子と版。対話本文の受け渡しにも付与する |
| `fields` | 明示指定の `kind`、`source_kind`、`occurred_at` を持つオブジェクト。指定がなければ空 |

すべての結果に前処理の方式IDと設定版を含める。AI API方式では選択したモデルIDも含める。項目の由来は `explicit`（要求側指定）、`input`（取得済み入力）、`default`（設定）、`ai`（AI出力）で表す。

| 状態 | 結果 |
|---|---|
| `ready` | `record_id`、`kind`、`content`、`source_kind`、`source`、`occurred_at` と各項目の由来。要求側が保存に渡せる候補 |
| `needs_input` | 確定に必要な項目と理由。AIが未指定の区分を推定した場合は確認用の提案値を添える |
| `failed` | 失敗した段階とコード。例は `invalid_input`、`external_processing_failed`、`too_large` |

取り直せる必須値の欠落は要求を組み立てる側で `needs_input` とする。取得・解析の失敗や与えられた値の形式違反は `failed` とする。共通検証は明示値と出典の保持、Memoryの列挙値、RFC 3339時刻、正規化した6項目のJSONの上限（4096 bytes）を確認する。超過は拒否し、切り捨てや自動分割を行わない。候補の付帯情報は6項目の外側で返す。[ADR 0027](0027-v1.1-memory.md)

### 差し替え条件

1. 両方式は同じ要求・結果形式、明示値の優先順位、共通検証に従う。入力元の取得方法や出典形式に依存してアダプタを選び直す必要はない。方式の選択と設定版は処理開始時に確定する。Coreの管理接続に載せる場合は、提供先の選択と稼働中の固定に既存の接続契約を適用する。[ADR 0019](0019-v0.4-connections.md)
2. 既定値補完型は明示された設定で、省略された区分のみ補う。本文を保持する。出来事時刻の欠落は要求側に確認し、取得時刻やファイル更新時刻を代用しない。
3. AI API連動型は要求側が送信先と送信範囲を明示的に許可した場合に呼び出す。要約・抽出を選んだ場合は変換結果を候補本文に入れる。未指定の区分は提案として返し、要求側が明示指定するまで `needs_input` とする。両方式ともID・出典・明示値を保持する。
4. AI APIの拒否、期限超過、不正応答または送信許可の欠落は `failed` を返す。方式の再選択は要求側が新たな準備要求で行う。各方式は準備中に保存や学習を行わない。同じ保存IDで内容の異なる候補を保存した場合は既存の `memory.conflict` に従う。

### 入出力例

例中の `H_web` と `H_doc` は、それぞれ取得・読込した元バイト列の64桁のSHA-256に置き換える。時刻は要求側が指定した架空の値。出力の6項目は表記順に `record_id`、`kind`、`content`、`source_kind`、`source`、`occurred_at` を示す。

#### Web

- 取得入力は `https://example.org/info`。抽出本文は「図書室は月曜休館です。火曜は10時に開館します。」。取得処理は `web.text/1`。出典 `S_web` は文字列 `{"url":"https://example.org/info","final_url":"https://example.org/library","sha256":"H_web"}`。
- 準備入力はID `web-1`、取得済み入力（`web`、抽出本文、`S_web`、`web.text/1`）、明示値 `knowledge` / `reported` / `2026-11-24T00:00:00Z`。
- 既定値補完型（設定版1）は `ready` を返す。出力は `web-1`、`knowledge`、抽出本文、`reported`、`S_web`、`2026-11-24T00:00:00Z`。本文・出典の由来は `input`、他は `explicit`。
- 同じ入力を、本文送信を許可したAI API連動型（設定版1、モデルIDは設定値）に渡す例では、本文が「月曜休館、火曜10時開館。」の候補を `ready` で返す。本文の由来は `ai`、ほかの5項目と由来は上記と同じ。

#### 文書

- 取得入力は設定ルート内の `hours.md`。本文は「受付は17時まで。」。取得処理は `document.utf8/1`。出典 `S_doc` は `file:///D:/ntk-input/hours.md#sha256=H_doc`。
- 準備入力はID `doc-1`、取得済み入力（`document`、本文、`S_doc`、`document.utf8/1`）、明示値 `occurred_at=2026-11-24T00:30:00Z`。
- 文書を知識・伝聞として取り込む既定値補完型（設定版1）は `ready` を返す。出力は `doc-1`、`knowledge`、「受付は17時まで。」、`reported`、`S_doc`、`2026-11-24T00:30:00Z`。区分は `default`、本文・出典は `input`、ID・時刻は `explicit`。

#### 対話

- 取得入力は発言「窓口で申請しました。」と、要求側が渡した出典 `conversation:session-7/turn-12`。取得処理は `conversation.text/1`。
- 準備入力はID `talk-1`、取得済み入力（`conversation`、発言本文、出典、`conversation.text/1`）、明示値 `occurred_at=2026-11-24T01:00:00Z`。時刻は発言があった時刻。
- 発言自体を記録する対話用の既定値補完型（設定版1）は `ready` を返す。出力は `talk-1`、`experience`、「窓口で申請しました。」、`observed`、`conversation:session-7/turn-12`、`2026-11-24T01:00:00Z`。区分は `default`、本文・出典は `input`、ID・時刻は `explicit`。
- 申請という外部の出来事を記録する場合は、要求側が `reported` と対象に対応する時刻を指定する。その時刻が不明なら `needs_input` とする。

## 影響と検証

現行Web・文書の取込と対話の `observe` は保存まで行う。採用時は取得と準備の入口を追加する方法を検討し、既存入口の結果と失敗の意味を維持する。共通検証では、同じWeb入力の方式差し替え、文書と対話の設定補完、明示値の優先、AI区分提案の確認待ち、外部送信の未許可、API障害、時刻不足、サイズ超過、保存IDの競合を確かめる。

## 未決事項

- 一時的な候補の寿命と、採用後に項目の由来・設定版・モデルIDを追跡する保存先
- 変換前の本文を永続保存する場合の記録IDと派生候補との関連付け。出典のハッシュは取得元を識別し、要約の正しさの保証には使えない
- AI APIの提供先・送信設定・期限と、公開契約の登録方法

## 根拠

2026年11月24日のユーザー提案と、Web・文書・対話での共通化および既定値補完型・AI API連動型の差し替えを具体化する依頼に基づく。外部モデルの導入は現行v1.4の採用範囲より後の判断とする。[ADR 0031](0031-v1.4-text-web-and-correction.md)

## v1.11実装判断と受入

公開識別子は `ntk.input.prepare/1`、操作は非同期の `prepare(request)`。新規入力入口として提供し、既存のWeb/文書 `ingest` と対話 `observe` は同じ結果と失敗契約を維持する。方式は起動時の固定設定とし、AI型の初版は許可された本文だけを非ネットワークの模擬APIに渡す。AIの操作は要約または抽出。模擬設定のモデルIDを結果に付け、応答全体の期限は設定した有限秒数で制限する。外部サービス・資格情報は扱わない。候補や変換前後の原文は応答の外に永続化しない。音声・保存・学習は扱わない。

Memoryと同じ検証規則をContracts内部で共有し、候補が通るかを既存の正規化・4096 bytes判定で検査する。応答は明示時刻の表記を保ち、永続記録のUTC正規化はMemoryで行う。同じ接続を処理中に切り替えない。

B11は3種の教材の方式差し替え、出典・明示値・項目の由来、時刻不足、明示許可なしのAI非呼出し、期限・不正応答、4096 bytes境界、保存前の取得失敗と実Memoryでの明示保存/競合、4配置と両経路、旧入口の回帰、通常配布および主要Docsを確認する。標準の発効は公開後確認[#179](https://github.com/Tao-pyth/nymph-toolkit/issues/179)で記録する。

`ntk.input.prepare/1` の開発候補のB11結果は[受入記録](../acceptance.md#b11-input-candidates)を参照する。新しい候補生成・利用と関連改修で本契約を適用し、現行入口の移行時は関連Issueで互換性と適用範囲を確認する。実AIサービス接続とDiscord音声の候補化は後続の判断とする。

### v1.11の追加インターフェイス

方式の構成は `method`（`defaults` または `mock_ai`）と正の整数 `configuration_version` を共通とする。前者は入力種別別の区分設定、後者は模擬応答、モデルID、処理種別 `summarize` または `extract`、0秒超60秒以下の有限秒の期限を要求する。AI型の要求には `permission={"destination":"mock","fields":["content"]}` を明示する。模擬APIの呼出し引数は本文と処理種別に限定する。必須の取得情報・時刻が不足した場合は先に補完を求める。

`ready` の `record` は既存の6項目、`provenance` は各項目の由来、`acquisition` は入力の取得処理である。`needs_input` は `missing`、`reason` と存在する場合のみ `proposals` を返す。`failed` は `stage`・`code` を返す。各応答で `method_id`・`configuration_version`、AI型では `model_id` も返す。設定・要求・応答の誤りを別に扱い、例外本文は外部応答失敗に含めない。

## v1.12の実AI連携計画

2026年11月29日の指示に基づき、v1.12の資格情報設定・アダプタ管理と並行して実AI連携を進める。既定値補完型とAI API連動型は共通の `prepare(request)` 契約に従い、候補の組み立てと検証を共有する。実サービス向けのAI API連動型は一つとし、CodexとOpenAI Responses APIの呼び出し部を設定で差し替える。呼び出し部は許可された入力と変換指示を送り、応答または失敗を返す。

補助経路を使う要求側が、原文を保持して区分を補う場合は既定値補完型、要約・抽出や区分提案を求める場合はAI API連動型の設定を選ぶ。AI設定には呼び出し先、モデル、処理内容、送信範囲、期限を含める。明示許可を確認し、方式・設定版・呼び出し先を処理開始時に確定する。失敗後に切り替える場合は要求側が設定を選び直し、新たな `prepare` を行う。実装の順序と受入は[v1.12の作業工程](../roadmap.md#v112-adapter-integration)で追跡する。

実サービスの比較では、設定付き技術文書の7ケースを用いる。通常値・検証値・省略値、説明と例の同条件での矛盾、条件別の設定例、版境界で変わる既定値、移行構成の例外、版番号の不明、同じ版・条件での矛盾を確認する。両方式に同じ本文・指示と、`content` を必須文字列とする共通JSON Schemaを渡す。値と条件の対応、矛盾と確定不能の表記、原文にない値や版の追加を同じ採点表で確認する。

### v1.12の実装前判断

設計は[#196](https://github.com/Tao-pyth/nymph-toolkit/issues/196)、実装は[#197](https://github.com/Tao-pyth/nymph-toolkit/issues/197)、統合検証は[#198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)で追跡する。いずれも親#175・v1.12.0。直接取込を標準とし、既存の `defaults`・`mock_ai` と `ntk.input.prepare/1` の要求・結果の形を維持する。

- **構成**。実連動型を `method: ai` とし、`configuration_version`、`provider`（`codex` / `responses`）、`model_id`、`operation`（`summarize` / `extract`）を必須とする。`timeout` は省略時30秒、指定時は有限の0秒超60秒以下。要求側が選んだ構成を起動時に固定する。同じ `prepare` 内の再送・別の呼び出し先への切替は行わない。構成が不正なら起動前に拒否する。
- **送信許可**。`permission` は `destination` に設定済みの `provider`、`fields` に `["content"]` を指定する。欠落・過剰・不一致は `failed`（`permission` / `send_not_permitted`）。本文と変換指示だけを送信し、出典、保存ID、時刻、明示区分をローカルに保持する。送信前に本文のUTF-8を64 KiBまでとし、超過は `failed`（`validation` / `too_large`）。既存のMemory候補4096バイト検証も適用する。
- **資格情報と管理画面**。Codexは `CODEX_API_KEY`、Responses APIは `OPENAI_API_KEY` を使う。環境変数を優先し、未設定・空なら #191 のユーザー別confから解決する。選択した呼び出し先の項目だけを #193 の管理項目として宣言し、画面は #195 の明示呼出しと既存の項目照合を用いる。キー値は候補、通常ログ、診断、履歴に含めない。起動や設定の表示・更新だけでは外部へ送信しない。
- **呼び出し部**。Responses APIは公式の `POST /v1/responses` を `store: false`、同期・非ストリーミング、ツールなしで使う。Codexは明示設定した絶対パスのCLIで、新規の `codex exec` を使う。本文は標準入力、結果は `--output-schema` とイベント出力で扱い、セッションを保存しない。専用の空の作業領域とユーザー設定を読み込まない構成を使い、ワークスペース、個人ファイル、外部ツールを参照できない状態を検証する。隔離を成立させられない環境ではCodexを有効化せず、隔離違反またはツール実行イベントがあれば候補を返さない。[Codex非対話モード](https://learn.chatgpt.com/docs/non-interactive-mode)・[Responses APIのデータ制御](https://developers.openai.com/api/docs/guides/your-data)
- **応答と停止**。通常の実連携では `content`、`kind`、`source_kind` の3キーを必須とし、追加キーを拒否する。`content` は非空文字列、区分提案は既存のMemory列挙値または `null` とする。`null` は提案なしとして共通検証へ渡す。明示値は維持し、採用に必要な区分は `needs_input` で要求側に確認する。資格情報不足、拒否、期限超過、接続・応答・隔離の失敗は例外本文なしの `failed`（`preparation` / `external_processing_failed`）。取消・停止では処理を中断し、所有する通信・子プロセスを回収して遅延結果を破棄する。
- **検証**。通常CIはオフラインで4配置・両経路、3入力元、直接経路、既定値補完・模擬AI、失敗と後処理を確認する。実サービス比較は明示許可を得た合成教材で各ケースを各方式3回、方式名を伏せて採点する。全必須項目一致かつ重大な誤りなしを出力ごとの合格とし、設定値・条件・バージョンの誤った対応と、矛盾する値の断定を重大な誤りに数える。処理失敗、モデル、設定、応答時間は別に記録する。結果は#182へ合流する。

2026年12月2日の[Responses API実測](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7315520565)では、同じ版・条件の両値を保持した6件で矛盾の明記が欠けた。[#206](https://github.com/Tao-pyth/nymph-toolkit/issues/206)では、要約と抽出の共通指示に、同一条件の矛盾を `content` に明記し、競合する記述と原文上の条件を保持するよう追記した。実測の15/21件合格は、変更前の候補 `119b8e3` の結果である。修正後の出力品質は #198 で追跡する。

<a id="ai-comparison"></a>

### 実サービス比較の採点手順（#198）

比較には[固定教材と比較ツール](../../tools/compare_input_ai.py)を使う。通常のオフラインCIでは、外部通信を模擬した公開契約経由の検証で、42回の割り当て、記録と採点を照合する。実サービスでの品質は別途測定する。

```console
python -I tools/compare_input_ai.py cases
```

実送信を明示許可した場合は、比較対象とする各方式のモデルID、隔離条件を満たすLinuxのCodex CLI絶対パスと、両方式の資格情報を用意する。設定は同じ `extract` ・設定版1・30秒期限を使う。次のコマンドは固定の合成技術文書だけを各方式へ21回送る。引数に資格情報は渡さない。

```console
python -I tools/compare_input_ai.py collect --confirm-synthetic-send --codex-model MODEL --responses-model MODEL --codex-path /absolute/path/to/codex --output .local/ai-comparison
```

Responses API側だけを先に実測するときは、Windowsでも `OPENAI_API_KEY` と対応モデルIDを使って21回を収集できる。こちらも合成教材の実送信を明示許可した場合に実行する。

```console
python -I tools/compare_input_ai.py collect --provider responses --confirm-synthetic-send --responses-model MODEL --output .local/ai-comparison-responses
```

集計の `comparison_complete` は両方式の収集と採点が揃った場合に真になる。Responses API単独の結果は偽として出力し、#198の両方式比較は引き続き追跡する。

採点者は `review-blind.json` の各結果を教材と照合する。各IDに対し、満たした必須項目の番号（先頭が1）を `matched` 配列、重大な誤りの数を `critical_errors` に記録する。採点が終わってから、方式とモデルを記録した `run-private.json` を使って集計する。未完了の比較は集計対象にしない。

```console
python -I tools/compare_input_ai.py summarize .local/ai-comparison/run-private.json .local/ai-comparison/scores.json
```

### v1.12候補の導入と利用

Responses APIを使う場合は、任意依存を `python -m pip install "nymph-toolkit[ai]"` または対象wheelに `[ai]` を指定して導入する。以下はアダプタに渡す設定例。モデルには利用者が選んだ対応モデルIDを使う。

```json
{"method":"ai","configuration_version":1,"provider":"responses","model_id":"<対応モデルID>","operation":"extract"}
```

要求には `permission: {"destination":"responses","fields":["content"]}` を明示する。Codexではproviderとdestinationを `codex` にし、設定に実行可能なCLIの絶対パス `codex_path` を追加する。CLIはLinux（WSL上のLinuxを含む）と `/usr/bin/bwrap` が利用できる場合に、隔離の確認後に実行する。本文やキーを渡す前に、隔離領域内のファイルが読めることと、外の検証ファイルが見えないことを確かめる。確認が通らない環境では候補生成を失敗として返す。ローカル試験はこの失敗経路とイベント判定を含む。

管理画面には設定済みの呼び出し先のキーだけを表示する。環境変数を優先し、未設定・空なら既存のユーザー別 `credentials.conf` を参照する。通常の画面操作だけでは外部処理を開始しない。推定区分は候補への明示指定を置き換えない。

取消、停止または期限切れでは、この呼出しで使った接続・子プロセスを後処理し、遅着した候補を採用しない。オフライン試験の結果と、実サービスの比較は[#198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)で区別する。
