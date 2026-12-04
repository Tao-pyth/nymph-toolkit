# Nymph Toolkit（NTK）

Nymph Toolkit（NTK）は、人間との継続的な交流や外部環境での経験を通じて、知識・言語・行動能力・人格を発達させる人工人格「Nymph」を構築するためのソフトウェア基盤です。Apache-2.0で開発資料を公開し、オープンソースでの実装を進めます。GitHubの統合リポジトリは [Tao-pyth/nymph-toolkit](https://github.com/Tao-pyth/nymph-toolkit) です。

**Nymphは、経験から言葉と世界を学び、記憶を積み重ね、自ら考え、行動し、成長する人工人格を目指します。** 限定的な能力から「赤ちゃんを育てるような感覚」で成長を支え、自然な日本語で交流し、権限の範囲でPC環境を観測・操作できる姿を最終目標とします。

基本機構と経験から獲得する知識を区別し、言語獲得そのものを研究します。既存LLMを言語理解・文章生成の中核にする方式は採らず、音声認識などの補助技術は利用できます。記憶・自己理解・自律活動・人格・睡眠の長期構想と評価領域は[Project Vision](docs/vision.md)にまとめています。最終的な完成を特定のバージョンに固定せず、各段階で実装範囲と到達基準を具体化します。

構成は、Nymphが決めた活動を実行管理するCoreを中心に、Subsystem・Adapterを着脱するPython基盤です。

配布方針は、単一リポジトリでCoreとContractsを一つの配布パッケージから始め、Subsystem・Adapterを必要に応じて分割するものです。個別の分割は依存関係・独立更新・単独配布の必要性に基づいて判断します。[採用した配布方針](docs/adr/0009-package-distribution.md)

## 現在使える機能と公開状態

公開版 **v1.13.0** は、日本語教材に基づくCognitionの分節・基本形・未知語の照会と、教師入力による注釈・訂正・根拠照会を追加します。22の実行例で試せます。Runtimeライブ診断、Responses APIによる任意の実AI前処理、共通入力候補、Sleepの活動循環、Discord音声観測も収録しています。[v1.13.0 Release](https://github.com/Tao-pyth/nymph-toolkit/releases/tag/v1.13.0)

| 機能 | 実装した範囲・操作 | 利用できる版・資料 |
|---|---|---|
| Core・Contracts | Runtime / Registry / Connections / TaskManager、LOCALと子プロセスの併用、6区分の共通接続契約 | v1.8.0に同梱。[Core API](docs/core-api.md)・[接続契約](docs/module-contracts.md) |
| Memory Subsystem | 出典付き記録のSQLite保存、`put` / `get` / `query`（`ntk.memory.records/1`） | v1.1.0から同梱。[Memory](docs/memory.md) |
| Document Adapter | ローカルUTF-8 txt/mdを1記録としてMemoryへ保存、`ingest`（`ntk.document.import/1`） | v1.2.0から同梱。[Document](docs/document.md) |
| Cognition Subsystem | 区切り・概念ラベル付き例の統計学習と根拠照会、`learn` / `inspect`（`ntk.cognition.learning/1`）、日本語短文の分節・基本形・未知語 | 基本学習はv1.8.0、日本語分節はv1.13.0から同梱。[Cognition](docs/cognition.md) |
| Text Interaction・Cognition訂正 | 観測・教師情報・照会の5操作、revisionと命令ID付き注釈訂正 | v1.8.0に同梱。[入力・訂正ガイド](docs/interaction.md) |
| Teacher Input Adapter | 原文ID付き教示、注釈訂正、結果照会（`ntk.teacher.input/1`） | v1.13.0から同梱。[ADR 0048](docs/adr/0048-v1.13-teacher-input.md) |
| Web Adapter | 許可originのHTTP文章取得・HTML本文抽出・Memory保存 | v1.8.0に同梱。[入力・訂正ガイド](docs/interaction.md) |
| Agency | 根拠と内部状態からの決定・保存、Coreへの適用と活動循環 | v1.8.0に同梱。[判断](docs/agency.md)・[実行](docs/agency-execution.md) |
| Persona | 長期特性の参照、外部差分、現在値/修正履歴の原子的保存 | v1.8.0に同梱。[Persona](docs/persona.md) |
| Sleep | 根拠の統合/減衰・現在夢の再結合/失効・人格修正案 | v1.9で追加。[Sleep](docs/sleep.md) |
| 睡眠活動の実行側 | 周期・人格案適用・永続結果照合、協調中断/再開 | v1.10.0から同梱。[睡眠活動](docs/sleep-activity.md) |
| Discord Voice | 明示同意の受信・ASR・音響特徴・期限付き観測。既存実測とユーザー判断によりBot確認はクリア | v1.10.0から同梱。[音声](docs/voice.md)・[受入判断](docs/adr/0040-discord-bot-acceptance.md) |
| 入力候補 | Web・文書・テキスト対話の共通準備、既定値補完・模擬AI・Responses API、明示保存 | 共通準備はv1.11.0、実AI前処理はv1.12.0から同梱。[ADR 0033](docs/adr/0033-input-candidate-contract.md) |
| Runtimeライブ診断 | 実行状態、任意報告、状態照会。同じローカル画面からRuntime起動・停止・再起動と既存活動の中断・再開・終了 | v1.12.0から同梱。[ランチャー](docs/adr/0041-browser-runtime-launcher.md)・[停止と再起動](docs/adr/0042-browser-runtime-stop-and-restart.md) |

Agencyの初期決定・保存・照会に加え、v1.6段階で活動登録・変更・中断再開・結果を使う継続判断を実装しています。Personaの保持・参照・外部修正をv1.7段階で追加しました。v1.8ではPersonaの特性をAgencyの選択へ反映します。睡眠活動の循環とDiscord Voiceはv1.10で追加しました。Desktop Adapterは後続です。v1.5の実装受入は[B05記録](docs/validation/v1.5.md)、各版の検証状況は[進捗](docs/implementation-progress.md)へ記録します。将来案と各段階の採用範囲は[ロードマップ](docs/roadmap.md)にあります。

## v1.19.0開発候補 — 同意した入力から候補を作る

最新の採用済み段階はv1.19.0ですが、公開版はv1.12.0のままです。B19-01では `ntk.input.prepare/1` を公式個別ZIPへ移し、既存候補台帳とMemoryへの明示採用を維持します。ZIP・Responses API設定・既存台帳の連携は実装とローカル検証中で、v1.19全体の受入・公開を完了した状態ではありません。[進捗](docs/implementation-progress.md)・[B19-01の判断](docs/adr/0075-v1.19-official-input-candidate-zip.md)・[検証](docs/validation/v1.19-input-candidate-zip.md)

## v1.19.0開発候補 — 同意した入力から候補を作る

最新の採用済み段階はv1.19.0ですが、公開版はv1.12.0のままです。B19-01では `ntk.input.prepare/1` を公式個別ZIPへ移し、既存候補台帳とMemoryへの明示採用を維持します。ZIP・Responses API設定・既存台帳の連携は実装とローカル検証中で、v1.19全体の受入・公開を完了した状態ではありません。[進捗](docs/implementation-progress.md)・[B19-01の判断](docs/adr/0075-v1.19-official-input-candidate-zip.md)・[検証](docs/validation/v1.19-input-candidate-zip.md)

## v1.18.0開発候補 — 出典を確認するMemory検索

言い換えをグループで指定してMemoryの本文を検索し、原本IDと出典を確認できます。既存の検索対象を出典区分で絞り、元の記録を照会できます。[Memory検索の設定と利用](docs/memory.md#memory-search)

公式Document・Web・Text Interactionを個別ZIPから導入できます。Webの取得とTextでの学習は必要に応じて組み合わせます。[Webの移行](docs/interaction.md#web-adapter-zip)・[Textの移行](docs/interaction.md#text-interaction-zip)

## v1.17.0開発候補 — 入力候補の期限と来歴

入力候補台帳は、文書や会話から作った候補の期限・出典・設定版を記録します。明示採用した候補をMemoryに保存し、採用の結果、元の本文を保持する設定、派生記録との関係を照会できます。[入力候補台帳](docs/candidate-ledger.md)・[親Issue #237](https://github.com/Tao-pyth/nymph-toolkit/issues/237)

PDF対応を有効にすると、テキスト層のあるPDFからページを選び、出典付きの入力候補に使うか、明示取込でMemoryに保存できます。[Document PDF](docs/document.md#pdf)

再接続を有効にした診断画面では、Runtimeと活動を続けながら診断配信を停止し、同じ起動IDの状態を再表示できます。[診断の再接続](docs/adr/0058-v1.17-diagnostic-reconnect.md)

Windowsの常駐所有側は、同じプロファイルの二重起動を防ぎ、前回の正常停止・異常終了・停止未確認を起動IDで照会できます。[Windows常駐所有](docs/resident-runtime.md)

常駐コマンドでは利用者がサインイン起動を設定し、Runtimeの開始・協調停止と、診断配信の開始・停止を操作できます。[Windows常駐コマンド](docs/resident-runtime.md#resident-commands)

アダプタZIPのリフレッシュで、導入済みの配布物、対応環境、提供契約、設定と依存先の宣言を確認できます。[ZIP導入規格](docs/adapter-zip.md)

`ntk.toml` で選んだアダプタは、依存先や配置を起動前に確認し、前回の構成との差分を照会できます。[利用者構成](docs/adapter-zip.md#adapter-configuration)

起動できた選択は `ntk.lock` に保存され、同じZIPとSHA-256で前回の構成を指定して起動できます。[構成の起動と再現](docs/adapter-zip.md#adapter-start)

公式Documentは個別ZIPで導入できます。本体はDocument/PDFの公開契約を提供します。これまで使っていたDocumentのID、接続先のMemoryとDB、入力rootを引き継げます。[導入と移行](docs/document.md)

## v1.16.0開発候補 — 教師が確認する日本語教材候補

原文IDと注釈から教材候補を提出し、教師が承認した場合に教示または訂正を反映します。候補の出典、想定した注釈版、判断結果を再起動後に照会できます。[教材候補の利用ガイド](docs/japanese-review.md)・[親Issue #231](https://github.com/Tao-pyth/nymph-toolkit/issues/231)

## v1.15.0受入済み・Release下書き — 文脈付きの短い日本語対話

テキスト対話アダプタは、会話ごとの発話をCognitionへ渡します。決められた短い質問に原文と根拠ターンを返し、候補が複数の場合は番号で確認します。起動中の会話を分離し、教材と訂正には教師入力を使います。[短い対話の利用ガイド](docs/text-dialogue.md)・[親Issue #229](https://github.com/Tao-pyth/nymph-toolkit/issues/229)

## v1.14.0開発候補 — 短文の構造とローカル予定表

Calendarが予定の開始・終了時刻をUTCで保存し、再起動後も指定期間と重なる予定を照会できるようにしました。利用者側の登録とNymph側の読み取りは別の契約です。ローカル画面で予定を登録・照会でき、実行例ではNymph役が空き時間を選びTaskManagerで活動を実行します。[予定表](docs/local-calendar.md)・[親Issue #219](https://github.com/Tao-pyth/nymph-toolkit/issues/219)

短文の構造契約では、教師語彙と助詞に基づいて行為者・対象・行為・時制・否定を照会できます。[構造契約の使い方](docs/cognition.md#japanese-structure)

教師が原文と観測のIDを選ぶと、行為者・対象・行為・否定を照合し、出典、発生時刻、食い違った項目を確認できます。[出典付き観測の利用ガイド](docs/event-alignment.md)

## v1.13.0 — 日本語教材と分節

版付き教材で学習・訂正・独立評価を分け、Cognitionが教師語彙を使って短文の候補、基本形、未知範囲、原文の根拠を照会できます。Teacher Input Adapterでは、原文IDを指定して注釈・訂正・根拠を照会できます。[利用ガイド](docs/cognition.md#japanese-segmentation)・[公開と公開後確認 #210](https://github.com/Tao-pyth/nymph-toolkit/issues/210)

## v1.12.0 — Runtimeライブ診断と実AI前処理

ローカル画面で構成、活動、接続、アダプタを確認し、明示設定した操作を実行できます。入力候補の任意の実AI方式では、要求側が送信を許可した本文をResponses APIで要約・抽出します。固定の合成文書7ケースの抽出は、GPT-5.4で各3回、21件すべて合格しました。[Runtime診断](docs/acceptance.md#ld-runtime-diagnostics)・[実測 #198](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7350527593)

## v1.11.0 — 入力候補の共通準備

取得済みのWeb・文書・対話を、固定設定の既定値補完型または模擬AI型へ渡します。要求側は候補と出典を確認し、採用する内容をMemoryへ明示保存できます。[準備契約](docs/adr/0033-input-candidate-contract.md)

## v1.10.0 — 睡眠活動と音声観測

Agencyの睡眠活動からSleep周期とPersona適用を接続し、結果不明を照会する実行側を追加しました。音声側は明示同意・期限付き観測・日本語ASR・所有helper/workerの後処理を実装しています。2026年11月28日の利用者提供ログで、実Discord受信と通常停止に加え、2件受信後の参加者変更停止・停止後の観測0件・Bot退出・後処理を確認しました。追加の実機確認は不要とするユーザー判断により、Discord Bot確認をクリアとしました。実測結果と受入判断は区別します。[各実行の結果と限界](docs/validation/v1.10.md#live-voice-followup)

[睡眠活動](docs/sleep-activity.md)・[音声導入/契約](docs/voice.md)・[ADR 0038](docs/adr/0038-v1.10-sleep-cycle-and-voice.md)・[B10記録](docs/validation/v1.10.md)。音声は任意依存です。v1.9で見つかった終了確認の修正と先行受入も[#169](https://github.com/Tao-pyth/nymph-toolkit/issues/169)とB09の証拠へ記録します。

2026年11月28日の明示指示を[ADR 0040](docs/adr/0040-discord-bot-acceptance.md)へ記録し、**Discord Bot確認はクリア**としました。追加の話者照合等を利用者へ依頼する必要はありません。[ケース別検証ツール](docs/voice.md#voice-live-acceptance)は任意の診断用として保持します。未実施の試験を実行済みとせず、製品の同意・保持・停止契約を維持します。

## v1.9で追加 — Sleepの初期統合

Memory原本とCognitionの教師注釈から根拠を統合し、使わない根拠を成功周期ごとに減衰させます。夢の再結合/失効と、初めて評価する実経験から小さな人格修正案を生成します。忘却対象はSleepの現在統合状態で、Memory原本/Cognitionの学習は保持します。Personaへの適用は利用側の明示操作です。

[Sleepガイド](docs/sleep.md)・[ADR 0037](docs/adr/0037-v1.9-sleep.md)・[B09記録](docs/validation/v1.9.md)を参照してください。規則/保存/サービスと実4配置/両経路/再起動、17番目の実行例を確認。正式公開と配布後の照合は[公開課題 #203](https://github.com/Tao-pyth/nymph-toolkit/issues/203)に記録しました。

## v1.8.0 — PersonaとAgencyの連携

任意のpersona設定で、人格特性を活動の得点へ反映し、どの版・値・規則で選んだかを判断履歴へ残します。特性の外部更新後に再観測すると、Agencyが選択を見直し、Coreへ中断・切替・再開を依頼します。設定省略時は旧動作を維持し、有効時は別のAgency DB形式2を使用します。

[連携ガイド](docs/persona-agency.md)・[ADR 0036](docs/adr/0036-v1.8-persona-agency.md)・[B08記録](docs/validation/v1.8.md)を参照してください。485件の回帰、16実行例、通常配布、製品8環境とCustomer Docs CIを実装受入で確認しました。

## v1.7で追加したPersonaの人格特性

業務契約は`ntk.persona.traits/1`（get/apply/get_update/history）。初期値を再起動で再適用せず、未知形式・破損・設定違いを拒否します。

1〜32の名前付き特性を整数0〜1000で保持し、外部からの差分を観測版・命令ID・根拠付きで適用します。現在値と修正履歴を同一トランザクションで保存し、再起動後も照会できます。Persona自身は更新を開始しません。

[Personaガイド](docs/persona.md)・[ADR 0035](docs/adr/0035-v1.7-persona.md)・[B07記録](docs/validation/v1.7.md)を参照してください。PR #149 / 2acecefで開始競合の修正を含む全469件・通常配布/15例・9ジョブCI、顧客30ページ/19図の全形式/表示を確認済みです。

## 前段v1.6.0 — AgencyとTaskManagerの活動循環

Agencyが観測と学習根拠から活動を選び、Coreへ登録・変更・中断/再開・終了を依頼します。実行状態と予定到達を使って継続判断し、明示有効化前や再起動直後には活動を開始しません。14番目の例では実際のCognition学習と、休息への切替・元の活動の再開を確認できます。

[活動循環ガイド](docs/agency-execution.md)・[ADR 0034](docs/adr/0034-v1.6-agency-execution.md)・[B06記録](docs/validation/v1.6.md)で範囲と検証進捗を追います。PR #143 / d0f22ebは全450テスト・通常配布/14例・9ジョブCIが成功。顧客29ページ/18図をWindows/Linuxで確認済みです。

## 前段v1.5.0 — Agencyの活動決定

内部状態・目標とMemory/Cognitionの根拠から活動内容・時刻・期間・優先度・変更案を選び、専用SQLiteへ決定を保存します。同じ決定IDは元の結果を返し、学習後の再評価には新しいIDを使います。[Agencyガイド](docs/agency.md)・[ADR 0032](docs/adr/0032-v1.5-agency-decisions.md)・[B05検証記録](docs/validation/v1.5.md)を参照してください。`python examples/agency_demo.py`が13番目の例です。

v1.5は決定・保存・照会まで。PR #137 / 30f2639は全432テスト・通常配布/13例・9ジョブCI成功、顧客28ページ/17図を確認済みです。TaskManager適用は後続v1.6で具体化しました。

## v1.4.0から継承 — 対話・Web入力と学習訂正

R37・[ADR 0031](docs/adr/0031-v1.4-text-web-and-correction.md)で初期範囲を具体化し、親#14・子#126〜#130をコード変更前に登録しました。出典付き観測と明示学習を分け、Memory原本を維持した注釈訂正、命令の重複適用防止、DB形式1→2の移行を追加しています。Web取得は許可origin・UTF-8・上限付きGETです。自由会話や未分割文の自律学習は含みません。

Windows/Python 3.15.2で全411テスト、通常wheel導入・12例・sdist再構築が成功しました。Core API/契約基準と顧客資料27ページ・16図も確認済みです。6ace316の8環境CIとCustomer Docsは全9ジョブ成功し、Linux生成の27ページ/16図も照合しました。[B04記録](docs/validation/v1.4.md)と親#14で追跡します。

## 前段v1.3.0 — Cognition Subsystem

R35により、Memoryの記録へ語の区切りと概念ラベルを添え、語彙頻度・例内の隣接語順・語とラベルの関連を学ぶ最小機構を実装しました。[利用ガイド](docs/cognition.md)、[ADR 0029](docs/adr/0029-v1.3-cognition-learning.md)、[B03検証記録](docs/validation/v1.3.md)に初期スコープ・未採用範囲・結果をまとめています。親[#13](https://github.com/Tao-pyth/nymph-toolkit/issues/13)に子#119〜#122をコード変更前に登録しました。 Cognition実装時に全378テスト・10例・8環境CI・通常wheel/sdistを確認し、[PR #123](https://github.com/Tao-pyth/nymph-toolkit/pull/123)でレビューします。最終SHAと結果は[#122](https://github.com/Tao-pyth/nymph-toolkit/issues/122)に記録します。

v1.3の初期実装を公開v1.8.0へ継承しています。`python examples/cognition_demo.py`が10番目の開発用例です。根拠ID/hash・出典区分を保持し、専用SQLiteで最大256例を保存、再起動後に同じ統計を再現します。区切りとラベルは要求側の教師情報であり、未分割日本語の分節・完全な構文/意味理解・自律的な概念形成・会話生成は含めません。Core/Memory/Documentの既存契約は維持します。v1.3〜v1.7の変更はv1.8.0にまとめて公開します。

## 公開済みv1.2.0 — Document Adapter

R33により、ローカルUTF-8テキスト/Markdownの取込とMemory連携を実装しました。[Document利用ガイド](docs/document.md)、[ADR 0028](docs/adr/0028-v1.2-document-adapter.md)、[B02検証記録](docs/validation/v1.2.md)に契約・範囲・結果をまとめています。親[#12](https://github.com/Tao-pyth/nymph-toolkit/issues/12)・子#112〜#115をコード変更前に登録しました。R34の[PR #116](https://github.com/Tao-pyth/nymph-toolkit/pull/116)レビューで二重障害時の結果不明保持を修正し、全357テスト・9例・8環境CI・通常wheel/sdistを確認して公開しました。最終SHAと公開後確認は[#117](https://github.com/Tao-pyth/nymph-toolkit/issues/117)に記録済みです。

初回公開版は1.2.0です。`python examples/document_demo.py`が9番目の実行例です。1ファイルを1記録に保存し、Memory上限超過は保存せず返します。PDF・URL・分割取込・学習は含めません。[v1.2.0 Release](https://github.com/Tao-pyth/nymph-toolkit/releases/tag/v1.2.0)から取得できます。

## v1.1.0で追加したMemory Subsystem

R31により経験・知識と出典の最小保存/取得を実装しました。[Memory利用ガイド](docs/memory.md)に3操作・設定・障害時の扱い、[ADR 0027](docs/adr/0027-v1.1-memory.md)に今回の設計判断、[B01記録](docs/validation/v1.1.md)に検証結果をまとめています。親[#11](https://github.com/Tao-pyth/nymph-toolkit/issues/11)、コード変更前に登録した子#105〜#108で追跡します。

全334テスト、8例、Windows/Linux × Python 3.12〜3.15のCI、通常wheel/sdistを確認しました（LinuxはWindows専用6件skip）。Memoryは同じ配布物に同梱し、専用SQLiteへ保存します。v1のCore APIは維持します。学習・記憶統合・忘却・Document Adapterは含めません。8番目の実行例`python examples/memory_demo.py`で保存・再起動取得を試せます。公開先は[v1.1.0 Release](https://github.com/Tao-pyth/nymph-toolkit/releases/tag/v1.1.0)、公開後確認の記録は[#110](https://github.com/Tao-pyth/nymph-toolkit/issues/110)です。

## Core接続契約と動作基盤

CoreとSubsystem・Adapterをつなぐ6区分の[接続契約](docs/module-contracts.md)を整備しました。公開ContractsのProtocol、登録前検証、安定API基準、両種別・4配置の契約試験を提供します。v0.9から必要なAPI整理を含むため、[移行手順](docs/migration-v1.md)を確認してください。[ADR 0026](docs/adr/0026-v1.0-core-connection-contracts.md)に判断を記録しています。

配布物はwheel、sdist、引継ぎ書、顧客ガイド一式とSHA256SUMSです。CPython 3.12以上で通常導入できます。Discord VoiceとResponses APIは任意の依存を使います。[v1.13.0 Release](https://github.com/Tao-pyth/nymph-toolkit/releases/tag/v1.13.0)・[公開課題 #210](https://github.com/Tao-pyth/nymph-toolkit/issues/210)

22の実行例で起動・接続・活動・別プロセス実行・文書取込・初期学習・対話入力・活動判断・人格特性連携・睡眠活動・入力候補の準備・Runtime診断・教師入力を試せます。Text例は明示指示を受けるJSON-linesモードも備えています。通常の実行例は後処理を終えると終了します。会話相手としてのNymphと常駐の自律実行は今後の開発項目です。

| 実装済みの責務 | 主な機能 |
|---|---|
| Runtime | 起動・実行・停止、失敗と後処理の管理 |
| Registry | 機能の登録・識別・依存確認。ModuleGroupで複数機能を実行 |
| Connections | 契約に合う候補の照会、要求側が選んだ接続の管理、直接／Core経由通信、FileStoreによる保存 |
| TaskManager | Nymphが指定する活動の時刻・期間・変更・実行状態の管理 |

HybridGroup・HybridTaskManagerにより、同一PC・同じPython環境でLOCAL／Core所有の子プロセスを組み合わせられます。機能の構成は起動前に決め、稼働中は固定します。接続の初回追加はできますが、確定済みの接続先は稼働中に変更しません。

**Nymphが活動内容・時刻・期間・優先度・変更を決め、Coreが実行を管理します。** 予定時間に達すると通知して活動を継続し、終了指示後は実行側の安全な区切りと後処理を待ちます。再起動後の活動の再登録・再開もNymphが判断します。

通信はCoreが管理・許可した直接接続とCore経由を利用できます。Coreは候補・属性・稼働情報を返し、要求側が利用先を選びます。採用した契約は[Core API](docs/core-api.md)、判断履歴は[ADR索引](docs/adr/README.md)で確認できます。

## 目的から読む

| やりたいこと | 最初に読む資料 | 確認できること |
|---|---|---|
| 導入・接続の全体像を説明する | [顧客向け契約・利用ガイド](docs/customer-guide.md) → [PDF/HTMLの取得・同期手順](docs/customer-guide-authoring.md) | Core・6契約・Memory・Document・Cognition・Text/Web・訂正・Agencyの図解と利用手順 |
| 公開版を試す | [インストールと最初の実行](docs/getting-started.md) → [22の実行例](docs/tutorials.md) | Windows/Linuxの通常導入、期待出力、正常終了、ログ |
| 機能を接続する | [Architecture](docs/architecture.md) → [Core API](docs/core-api.md) | 責務と配置、現在の契約、各機能Docsへの入口 |
| 開発に参加する | [参加方針](CONTRIBUTING.md) → [Issue運用](docs/issue-workflow.md) → [開発手順](docs/development.md) | 着手前の課題管理、editable環境、テストと配布検証 |
| 問題を調べる | [トラブルシューティング](docs/troubleshooting.md) | 症状からの確認・対処・回復確認、報告に必要な情報 |
| 設計と経緯を追う | [Docs索引](docs/README.md) → [ADR](docs/adr/README.md)・[ロードマップ](docs/roadmap.md) | 採用済み事項、提案、過去の判断と受入 |
| 一つの文書で引き継ぐ | [日本語引継ぎ書](docs/NTK-Core-v0.1-Handoff-ja.md) | 現在のREADME・Docs・ADR・検証記録の全文 |

通常導入は公開wheelを使います。開発手順の `pip install -e .` は作業ツリーを読む開発用導入です。wheelには実行例が入っていないため、導入ガイドでは同じ版のsdistから例を取得します。

## 検証結果と今後の範囲

v1.0.0は316テスト（製品304件＋検査12件）、7実行例、全8環境CI、通常wheelとsdistの再現を確認しています。LinuxではWindows専用6件をskipします。[B00検証記録](docs/validation/v1.0.md)と[採用64項目](docs/validation/core-coverage.md)を参照してください。最終コミット・マージ後CI・タグ・公開添付の照合結果は[#104](https://github.com/Tao-pyth/nymph-toolkit/issues/104)で追跡します。

30分の負荷測定はv0.8の特定コミットに対する結果です。後続修正の検証範囲とともに[v0.8検証記録](docs/validation/v0.8.md)へ記録しており、現在の全環境で同じ長時間性能を保証するものではありません。

v0.1.0はGitHub公開、v0.9.0は合意したCore機能完成の節目です。v1.0.0はCoreとSubsystem・Adapterの接続契約整備の節目です。v1.1 MemoryはR31・ADR 0027で初期範囲を具体化しました。v1.2はR33・ADR 0028でDocumentの初期範囲を具体化しました。v1.3はR35・ADR 0029で初期学習の範囲を具体化しました。v1.4はR37・ADR 0031で範囲を具体化しました。v1.5はADR 0032、v1.6はADR 0034、v1.7はADR 0035で具体化しました。v1.8はADR 0036、v1.9のSleepはADR 0037で具体化しました。各版の採用範囲と後続の提案はロードマップで確認できます。最終ビジョンと各版の実装範囲を区別します。

将来のPC全体の状況取得はAdapterが担当します。Desktop Adapterはv1.10.0までの配分に含めず将来課題とし、複製・移植・伝播機構は初期スコープ外です。

顧客向けMarkdown・PDF・HTMLも主要Docsとして、対象コミットの実装と同時に更新します。[ADR 0030](docs/adr/0030-customer-docs-as-primary.md)に基づき、同期検査・CI生成・表示確認を必須にしました。最新コミットの一式は[Customer Docsの取得手順](docs/customer-guide-authoring.md)を参照してください。公開済みタグ・Release添付は当時の記録として保持します。過去の変更は[CHANGELOG](CHANGELOG.md)にあります。

## ライセンス

NTKの自作コード、Contracts、設計文書には **Apache License 2.0（SPDX: `Apache-2.0`）** を適用します。設計文書にはREADME、Docs・ADR、配布用引継ぎ書を含みます。将来の自作Subsystem・Adapterにもこの方針を適用し、パッケージ分割後も各配布物にライセンスを含めます。

ライセンス本文は[LICENSE](LICENSE)、採用理由と適用範囲は[ADR 0011](docs/adr/0011-apache-2.0-license.md)を参照してください。第三者のコード・依存ライブラリ・モデル・文書・音声などは各権利者の条件に従います。Nymphの会話・記憶・人格データへ、このソフトウェアライセンスを一律に適用するものではありません。
