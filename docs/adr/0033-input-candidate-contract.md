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

## v1.12の実AI連携

2026年11月29日の計画では、資格情報設定・アダプタ管理と並行して実AI連携を進め、Codex CLIとResponses APIを比較する方針を採用した。[設計 #196](https://github.com/Tao-pyth/nymph-toolkit/issues/196)・[初期実装 #197](https://github.com/Tao-pyth/nymph-toolkit/issues/197)。

2026年12月2日の利用者指示で、**v1.12.0の実AI方式はResponses API**とした。Codex CLIの実装・Linux隔離・実測を[後続 #207](https://github.com/Tao-pyth/nymph-toolkit/issues/207)に移し、[初期の両方式候補 `4280312`](https://github.com/Tao-pyth/nymph-toolkit/commit/4280312a4ea9ea41636945e017fccf0ef840b502)を引継ぎ元とする。公開範囲の反映は[#208](https://github.com/Tao-pyth/nymph-toolkit/issues/208)、実測は[#198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)、公開は[#183](https://github.com/Tao-pyth/nymph-toolkit/issues/183)で追跡する。

- **構成**。実連動型は `method: ai`、`configuration_version`、`provider: responses`、`model_id`、`operation`（`summarize` / `extract`）を使用する。 `timeout` は省略時30秒、指定時は有限の0秒超60秒以下。起動時に構成を検証・固定する。直接取込、既定値補完型と模擬AI型も利用できる。
- **送信許可**。 `permission` の `destination` を `responses`、`fields` を `["content"]` にする。欠落・過剰・不一致は `failed`（`permission` / `send_not_permitted`）。許可した本文と変換指示を送信し、出典・保存ID・時刻・明示区分はローカルに保持する。本文はUTF-8で64 KiBまで受理する。超過は `failed`（`validation` / `too_large`）。既存のMemory候補4096バイト検証も適用する。
- **資格情報と管理画面**。 `OPENAI_API_KEY` の環境変数を優先し、未設定・空なら #191 のユーザー別confから解決する。 #193 の管理項目と #195 の明示呼出しを使う。キー値の取扱いは既存の管理項目契約に従う。外部送信は許可を照合した候補準備でのみ実行する。
- **通信と結果**。 `POST /v1/responses` を `store: false`、同期・非ストリーミング、ツールなしで1回使う。内部の構造化応答は `content`、`kind`、`source_kind`、`settings`、`notes` を使う。候補本文に変換し、区分提案には既存のMemory列挙値または `null` を使う。明示値を保持し、採用に必要な区分は `needs_input` で要求側に確認する。資格情報不足・拒否・期限超過・接続や応答の失敗は例外本文なしの `failed`（`preparation` / `external_processing_failed`）。取消・停止時は通信を回収し、遅延結果を破棄する。[Responses APIのデータ制御](https://developers.openai.com/api/docs/guides/your-data)

[初回実測 `119b8e3`](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7315520565)と[追加実測 `4280312`](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7329417444)はいずれも15/21件合格だった。各回とも2種類の矛盾ケース各3件で両値と条件が保持され、矛盾の明記が欠けた。[#206](https://github.com/Tao-pyth/nymph-toolkit/issues/206)では共通指示に矛盾の明記を加えた。

独立した書式例を加えた[再測定 `e9114e8`](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7330375808)は20/21件合格だった。移行例外を同条件の矛盾と判定した1件を重大な誤りとした。[#209](https://github.com/Tao-pyth/nymph-toolkit/issues/209)では、版・モード・構成を含む適用条件全体の照合と、明示された例外・優先関係の保持を共通指示に加えた。[再測定 `72259ac`](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7348126761)は17/21件合格で、同条件の本文と例の矛盾の未記載が3件、版の欠落が1件だった。

[#211](https://github.com/Tao-pyth/nymph-toolkit/issues/211)では、設定名、版または版範囲、適用条件、値と単位、記載箇所、根拠引用を構造化して抽出する。版・条件の不明は `null`、追加条件がない既知範囲は `[]` で受け取る。NTKは引用と記載事項が原文にあること、値と単位がその引用にあることを確認する。抽出事実と適用範囲の対応や抽出漏れは原文との照合で確認する。

[初回の構造化候補](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7349360635)は11/21件合格で、10件が処理失敗だった。単位は数値の前後に置かれるため、値を単位込みの連続した原文表記として受け取る。引用を照合できた原文範囲を候補に使い、和文の表記上の空白差と連続空白の差を許容する。別のASCII語や数字をつなげない。原文から数値を一意に取り出せる場合は、数値と前後の単位を比較に使う。記載箇所のラベルは対応する引用にも含める。比較時は `版2.4`、`2.4` のような接頭辞だけの差を揃え、未満・以降の境界を保持する。

NTKは、設定名・版・条件が一致する既知の範囲で、比較できる値に差があり明示の優先規則がなければ、各値と記載箇所を示して矛盾と確定不能を明記する。条件が異なる例外は版・条件と組にして示す。版や条件が不明な場合や値を比較できない場合は、不明・要確認と記す。明示の優先規則は原文を添える。設定を含む候補の補足には原文からの引用を使い、設定のない文書は通常の要約または抽出を行う。公開 `prepare` の結果は既存の候補本文・区分・由来を使う。実測は[#198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)で追跡する。

[数量表記を修正した実測](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7349701878)は11/21件合格で、処理失敗7件のうち6件が補足引用の照合だった。照合済みの値は保持し、照合できない補足は候補で確認を求める。数値から始まる数量はNTKでも数値として判別する。同じ設定と版で、原文内の一意の位置の値が複数の条件に割り当てられた場合、その値がある文に適用を限定する表現があり、文内に一つの条件組だけがそろうときに重複した割り当てを除く。別の位置にも根拠がある割り当てや、限定が示されない場合の割り当ては保持する。

[補足を見直した実測](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7349906108)は17/21件合格、重大誤り0件で、処理失敗4件は記載箇所のラベル照合だった。引用に記載箇所がなければ、値の原文位置が一意になる場合に限り、値を含む節でラベルを確認する。それでも照合できない記載箇所は原文確認を求め、確認済みの値を残す。排他条件の判定はセミコロンで区切った別の節に及ぼさない。単位を持たない明示リテラルの先頭ゼロは比較時も保持する。

[記載箇所を見直した実測](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7350065849)は20/21件合格、重大誤り・処理失敗とも0件だった。抽出で標準構成の条件が1件欠落した。版が分かり、一つの値について条件の抽出が空または不明で、原文の位置が一意の場合は、設定名と値がある原文の文を候補に使う。こうして原文に示された適用条件を、項目の抽出結果にない場合も保持する。

[原文の条件を残した実測](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7350257951)は18/21件合格、重大誤り1件、処理失敗1件だった。移行条件は3件とも保持できた。版の識別子と版を示す文脈を裏付けられない場合は版を未特定とし、原文の条件を保持する。出典ラベルを欠いた比較候補は、設定名と値を含む原文の記載を使える場合に示す。設定名または出典を含む引用の位置を一意に特定し、同じ節で一つの数量が引用につながる場合に、その節で引用と値の対応を検証する。補正後の実地検証は追加許可を得た候補で行う。

[最終実測 `9f60823`](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7350527593)は、同じ7教材を各3回、 `gpt-5.4-2026-03-05`、 `extract`、30秒、構成版1で21/21件合格、重大な誤りと処理失敗は0件だった。抽出された21件を2系統で原文照合し、判定は一致した。変更前と比較してコードとモデルの両方が変わっている。実測は固定された文書の抽出を対象とし、公開版のその他の経路は統合試験とオフライン回帰で照合する。

<a id="ai-comparison"></a>

### Responses API実測の採点手順（#198）

[固定教材と測定ツール](../../tools/compare_input_ai.py)を使う。通常値・検証値・省略値、本文と例の矛盾、条件別設定、版境界、移行例外、版不明、同条件の表の矛盾という7ケースを各3回実施する。通常CIは外部通信を模擬し、4配置・両経路、3入力元、通常取込、各方式の候補準備と失敗時の後処理を確認する。

```console
python -I tools/compare_input_ai.py cases
```

実送信を明示許可した場合に、 `OPENAI_API_KEY` と対象モデルIDを用意する。Windowsでも実行できる。固定教材だけを `extract`・設定版1・30秒期限で21回送る。資格情報には既存の登録経路を使う。

```console
python -I tools/compare_input_ai.py collect --provider responses --confirm-synthetic-send --responses-model MODEL --output .local/ai-comparison-responses
```

採点者は `review-blind.json` を教材と照合する。各IDごとに満たした必須項目の番号（先頭は1）を `matched`、重大な誤りの数を `critical_errors` へ記録する。値・条件・版の誤った対応、矛盾値の断定、原文にない値や版を重大な誤りとする。全必須項目を満たし、重大な誤りが0件の出力を合格とする。モデル、設定、処理失敗、所要時間も記録する。Responses API単独の集計は `comparison_complete: false` とし、両方式比較の記録を後続 #207 で扱う。

合成データの測定では、処理失敗行に引用・適用範囲・応答形式・通信などの固定理由を付ける。例外本文・資格情報・APIの生応答は記録しない。採点用ファイルは教材と候補本文を使う。

```console
python -I tools/compare_input_ai.py summarize .local/ai-comparison-responses/run-private.json .local/ai-comparison-responses/scores.json
```

### v1.12候補の導入と利用

取得したwheelに `[ai]` を付けて任意依存を導入する。たとえば `python -m pip install "./nymph_toolkit-1.12.0-py3-none-any.whl[ai]"` を使う。次の設定例は、合成文書の抽出で受入を通ったモデルを指定する。

```json
{"method":"ai","configuration_version":1,"provider":"responses","model_id":"gpt-5.4-2026-03-05","operation":"extract"}
```

要求に `permission: {"destination":"responses","fields":["content"]}` を明示する。保存前に候補本文と出典を原文に照合する。保存と学習は要求側が既存契約で個別に実行する。
