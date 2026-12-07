# v1.19.0までの実装・検証の進捗

R37（2026年11月24日）に定めたv1.10.0までの反復実装は履歴上の目標である。v1.18.0の実装・受入は親[#257](https://github.com/Tao-pyth/nymph-toolkit/issues/257)とB18-01〜08で追跡し、v1.19.0の採用済み設計は親[#283](https://github.com/Tao-pyth/nymph-toolkit/issues/283)とADR 0074に記録する。公開版はv1.13.0で、v1.18.0とv1.19.0は開発候補である。各段階の具体値/APIは実装前にADRへ記録し、Nymph/Core境界と研究方針を維持する。Issue・PRが開いている間は実装・受入・公開を完了として扱わない。

| 段階 | 実施・確認する範囲 | 現在の証拠・残作業 |
|---|---|---|
| 基点v1.3 | Cognition/Memory・顧客主要Docs | PR #123 / 24f5917、385テスト・PR CI 9ジョブ成功 |
| v1.4 | Text Interaction・Web取込・学習訂正 | 親#14、子#126〜#130、ADR 0031。訂正・Text/Web・CLI・12例、Windows全411テスト・通常配布を確認。27ページ/16図の顧客資料を確認。6ace316 / PR #131、push/PR CI全成功、Linux顧客27ページ/16図の取得・全ページ照合済み。 |
| v1.5 | Agencyの活動計画・意思決定 | 親#15・子#132〜#136・ADR 0032。PR #137 / 30f2639、432テスト/通常配布/13例、9ジョブCI成功。顧客28ページ/17図の全表示・artifact照合済み。 |
| v1.6 | Agency/TaskManagerの実行・変更・状態把握 | 子#138〜#142・ADR 0034。PR #143 / d0f22eb、全450テスト/通常配布/14例・9ジョブCI成功。顧客29ページ/18図をWindows/Linuxで全表示・照合済み。 |
| v1.7 | Personaの保持・参照・外部更新 | 親#17・子#144〜#148/#150・ADR 0035。PR #149 / 2acecef、全469件/通常配布/15例・9ジョブCI成功。顧客30ページ/19図をWindows/Linuxで全表示・照合済み。 |
| v1.8 | Persona/Agencyの選択への反映 | 親#18・子#151〜#155・ADR 0036。任意設定/参照/根拠保存と16番目の実行例を実装。実装受入の485回帰、16例、通常配布、製品8環境とCustomer Docs CIが成功。公開工程は#201 |
| v1.9 | Sleepの経験統合・忘却・夢・人格修正 | 親#19・子#157〜#161、ADR 0037、PR #162。Sleepと17例を実装。#169で終了確認の制御再現と履歴修正を行い、確定コミットの全CIは[B09](validation/v1.9.md)、正式公開と匿名取得は[#203](https://github.com/Tao-pyth/nymph-toolkit/issues/203)で追跡 |
| v1.10 | 睡眠循環・Discord音声受信/ASR/音響特徴 | 親#20・子#163〜#168/#171/#172・ADR 0038、Draft PR #170/#173。721bcdd・9a779c0・21cc034の全560件/通常配布・8環境・音声依存2環境・顧客Docs CI成功。顧客36ページ/23図をWindows/Linuxで照合。11月28日の利用者ログで実受信/通常停止と、2件受信後の参加者変更停止・停止後観測0件・Bot退出を確認。**Discord Bot確認は[ADR 0040](adr/0040-discord-bot-acceptance.md)によりクリア、追加実機確認は不要**。#169の修正・#190の資格情報登録を統合し、[B10](validation/v1.10.md)で検証し、正式公開と匿名取得は[#205](https://github.com/Tao-pyth/nymph-toolkit/issues/205)で追跡 |

各段階で正常系だけでなく失敗・取消・停止・保存/再起動・契約互換性を確認する。顧客Markdown/PDF/HTMLと引継ぎ書も同時に更新する。テストや代替入力だけを、外部サービスで未確認の動作の証明に使わない。

## v1.11の公開とv1.12の受入

v1.11.0の入力候補は[B11](acceptance.md#b11-input-candidates)を通過して公開した。匿名取得、通常導入、20例、標準発効は[#179](https://github.com/Tao-pyth/nymph-toolkit/issues/179)に記録した。

v1.12の任意報告とローカル画面は親[#175](https://github.com/Tao-pyth/nymph-toolkit/issues/175)で追跡する。[LD-09](acceptance.md#ld-runtime-diagnostics)の単独Runtime本測定は全16比較が基準内で、同居ストレスでは処理件数低下の上限を超えた。配布・受入の証拠は[#182](https://github.com/Tao-pyth/nymph-toolkit/issues/182)、公開後確認と標準発効は[#183](https://github.com/Tao-pyth/nymph-toolkit/issues/183)に記録する。

同一タブのRuntime起動と既存活動の中断・再開・終了は[ADR 0041](adr/0041-browser-runtime-launcher.md)で追加した。実装・受入の対象と現行CIは[#187](https://github.com/Tao-pyth/nymph-toolkit/issues/187)で追跡する。
Runtime停止と再起動は[ADR 0042](adr/0042-browser-runtime-stop-and-restart.md)で採用し、同一画面での切替と検証を[#188](https://github.com/Tao-pyth/nymph-toolkit/issues/188)で追跡する。

v1.12の実AI前処理は[#197](https://github.com/Tao-pyth/nymph-toolkit/issues/197)に実装した。[#208](https://github.com/Tao-pyth/nymph-toolkit/issues/208)でResponses APIを公開範囲に採用し、Codex CLIを[後続 #207](https://github.com/Tao-pyth/nymph-toolkit/issues/207)へ移した。
[Responses APIの追加実測](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7329417444)は候補 `4280312` で15/21件合格。同条件の矛盾を一文で示す例を加えた `e9114e8` の[実測](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7330375808)は20/21件合格で、移行時だけ適用される例外を1件で矛盾と判定した。[#209](https://github.com/Tao-pyth/nymph-toolkit/issues/209)で全条件と明示例外を照合する指示を加え、追加実測を[#198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)で追跡する。

[候補 `72259ac` の実測](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7348126761)は17/21件合格だった。同一条件の矛盾の明記を3件、版の記載を1件で欠いた。[#211](https://github.com/Tao-pyth/nymph-toolkit/issues/211)で設定値と適用範囲の構造化抽出、NTKによる引用照合と候補本文の生成を実装した。構造化版の実サービス受入は[#198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)で追跡する。

固定の採点基準で構造化版の修正を反復した。[途中の20/21件](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7350065849)・[18/21件](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7350257951)を受け、版と設定プロファイルの区別、原文の適用範囲・出典の保持、値を含む節の照合を追加した。 `9f60823` をGPT-5.4の固定版で測定し、21/21件合格、重大な誤りと処理失敗は0件だった。確定版の配布・CIと公開後確認は対応課題に記録する。[最終実測 #198](https://github.com/Tao-pyth/nymph-toolkit/issues/198#issuecomment-7350527593)・[配布 #182](https://github.com/Tao-pyth/nymph-toolkit/issues/182)・[公開 #183](https://github.com/Tao-pyth/nymph-toolkit/issues/183)

## v1.13の日本語教材

[#212](https://github.com/Tao-pyth/nymph-toolkit/issues/212)でB13-01の教材版1と独立評価の基準を用意した。既存のMemory・Cognitionで学習12文、訂正2文と原文照合を確認し、独立評価10文の期待値を固定した。日本語の分節機能と教師入力は親[#210](https://github.com/Tao-pyth/nymph-toolkit/issues/210)で追跡する。[ADR 0046](adr/0046-v1.13-japanese-curriculum.md)・[教材の基準結果](validation/v1.13-curriculum.md)

[#214](https://github.com/Tao-pyth/nymph-toolkit/issues/214)で任意の日本語分節契約を実装し、学習・訂正による語彙の変化を比較した。固定評価10文では、訂正後に境界22/22、基本形28/28、未知語4/4が一致した。[分節の検証](validation/v1.13-segmentation.md)

[#216](https://github.com/Tao-pyth/nymph-toolkit/issues/216)で原文ID付きの教師入力、訂正、照会とJSON Linesの実行例を追加した。既存のText Interactionと同じ原文を利用し、両方の注釈を照合できる。[教師入力の検証](validation/v1.13-teacher-input.md)

統合受入、22例の通常配布、main `f276d6b` のCI成功を確認した。2026年12月3日にv1.13.0をこのSHAから公開し、タグとmain先端の一致、認証なしの8添付取得、SHA-256照合を確認した。公開後確認は親[#210](https://github.com/Tao-pyth/nymph-toolkit/issues/210)に記録して完了した。B13-03・04のアダプタ雛形は今回の公開範囲に含めず、採用には別途判断と対応Issueを要する。

## v1.14のローカル予定表

[#220](https://github.com/Tao-pyth/nymph-toolkit/issues/220)でローカル予定表の登録、UTC時刻の保存、期間照会を実装した。専用ブランチの作成時点はmain `4baec53`。v1.13.0公開後の `f276d6b` を正式受入の比較元にして #221 → #223 → #225 → #227 の順で統合し、受入・配布・Docsを[#228](https://github.com/Tao-pyth/nymph-toolkit/issues/228)で確認する。[検証](validation/v1.14-calendar.md)

[#222](https://github.com/Tao-pyth/nymph-toolkit/issues/222)で同じ予定表のローカル画面と、読み取りから空き時間を選んで活動を実行する例を追加した。[画面の受入](validation/v1.14-calendar-input.md)

## v1.14の短文構造

[#224](https://github.com/Tao-pyth/nymph-toolkit/issues/224)で行為者・対象・述語の基本形・否定・時制を照会する契約を追加した。独立13文の判定と、役割・行為の原文範囲を確認した。[B14-01の検証](validation/v1.14-japanese-structure.md)

[#226](https://github.com/Tao-pyth/nymph-toolkit/issues/226)で、短文の選択と観測の出典付き照合を追加した。一致、食い違い、観測なしと根拠不足を固定の合成観測で確認した。[B14-02の検証](validation/v1.14-event-alignment.md)

日本語文の解釈と観測の照合は親[#219](https://github.com/Tao-pyth/nymph-toolkit/issues/219)で追跡する。

## v1.14の統合受入

予定表・入力画面・短文構造・出典付き観測照合を公開タグv1.13.0のmain `f276d6b` と照合し、空でないSQLite初期化拒否とPROCESS配置の読取障害を回帰に追加した。main `c6dd115` の必須CIと独立レビュー、顧客PDF全43ページ、Release下書きの8添付とSHA-256は[#228の受入記録](https://github.com/Tao-pyth/nymph-toolkit/issues/228#issuecomment-7381732258)で確認できる。[統合受入記録](validation/v1.14.md)。共通プロフィールB14-04は提案のままで、この統合範囲に含めない。

## v1.15の文脈付きの短い日本語対話

[#233](https://github.com/Tao-pyth/nymph-toolkit/pull/233)で根拠に基づく応答と聞き返しをmainに取り込んだ。64会話のRuntime共有枠と、満杯時の既存会話継続を受入済み。v1.15.0のRelease下書きには検証済みの配布物8点を添付した。[配布記録](https://github.com/Tao-pyth/nymph-toolkit/issues/229#issuecomment-7412515904)・[B15-01の検証](validation/v1.15-text-dialogue.md)

## v1.16の教師による継続学習

[#232](https://github.com/Tao-pyth/nymph-toolkit/issues/232)で候補の出典付き登録、教師の承認と却下、承認と教材の原子的な更新を実装した。候補・教材の容量と状態を独立に確認する。比較評価・配布受入は [親 #231](https://github.com/Tao-pyth/nymph-toolkit/issues/231) で追跡する。[候補と容量の検証](validation/v1.16-japanese-review.md)

[#234](https://github.com/Tao-pyth/nymph-toolkit/issues/234)で固定評価版1を実行した。訂正の効果を、訂正対象と学習外の類似例でそれぞれ観測した。既習と却下対照の結果は変わらず、再起動後も評価と候補を照合できた。[評価の条件と結果](validation/v1.16-review-evaluation.md)

## v1.17の入力候補台帳

[#238](https://github.com/Tao-pyth/nymph-toolkit/issues/238)で文書・対話入力の候補期限、明示採用、出典とモデルの来歴、結果不明時の読取照会を実装した。文書形式の追加や常駐・個別配布は各対応単位で進める。[受入](validation/v1.17-candidate-ledger.md)・[親 #237](https://github.com/Tao-pyth/nymph-toolkit/issues/237)

[#239](https://github.com/Tao-pyth/nymph-toolkit/issues/239)でPDFのテキスト層をページ単位で読み、ページ番号とファイル指紋を含む出典を返す。候補台帳への受け渡しと明示Memory保存を照合する。[PDFの受入](validation/v1.17-document-pdf.md)

[#242](https://github.com/Tao-pyth/nymph-toolkit/issues/242)で、診断配信の独立停止と再接続を追加した。配信停止中の活動状態と報告を保持し、新しいHTTP子で同じ起動IDから読む。[再接続の検証](validation/v1.17-diagnostic-reconnect.md)

[#243](https://github.com/Tao-pyth/nymph-toolkit/issues/243)でWindowsの常駐所有と起動記録を追加した。正常停止、確認できたRuntime障害、所有側の異常終了による停止未確認を区別する。サインイン設定と実サインインの検証は別に進める。[所有側の検証](validation/v1.17-resident-owner.md)

[#246](https://github.com/Tao-pyth/nymph-toolkit/issues/246)でWindowsサインイン起動の登録・解除と、プロファイルを指定する常駐コマンドを追加した。隔離したレジストリキーとWindowsの別プロセスで登録の有無と配信・停止を確認した。実サインインの受入を追跡する。[コマンドの検証](validation/v1.17-resident-signin.md)

[#247](https://github.com/Tao-pyth/nymph-toolkit/issues/247)でアダプタZIPの規格初版と、コードを実行する前の宣言検査・対応環境照合・保管を追加した。ユーザー構成への適用とDocumentの独立配布は次の対応単位。[ZIPの検証](validation/v1.17-adapter-zip-catalog.md)

[#249](https://github.com/Tao-pyth/nymph-toolkit/issues/249)で利用者の `ntk.toml` からアダプタを選び、依存契約・設定・配置と差分を確認する計画を追加した。実際の起動と成功ロックへの保存は後続で照合する。[計画の検証](validation/v1.17-adapter-composition-plan.md)

[#251](https://github.com/Tao-pyth/nymph-toolkit/issues/251)で選択構成での起動と、初期化成功後の固定ロックを追加した。別プロセスのDocument形式と同一プロセスのCalendar形式を起動し、前回成功したハッシュから再現した。[起動の検証](validation/v1.17-adapter-composition-start.md)

[#253](https://github.com/Tao-pyth/nymph-toolkit/issues/253)で公式Documentを個別ZIPへ移した。通常wheelで公開契約を使い、ZIPを選んだ配置で既存Memoryの記録と新規取込を照合する。[配布・移行の検証](validation/v1.17-official-document-zip.md)

[#255](https://github.com/Tao-pyth/nymph-toolkit/issues/255)でWindowsの所有者・制御JSONを読むときのWinError 5/32だけを有限再試行し、上限後の持続拒否はエラーとして保つ修正を追加した。[PR #259](https://github.com/Tao-pyth/nymph-toolkit/pull/259)の最終候補 `87fab7f` は必須17件成功・12件スキップ・失敗0件。Windows実サインイン受入は[#246](https://github.com/Tao-pyth/nymph-toolkit/issues/246)に残り、統合・公開は未完了。[制御ファイルの共有](adr/0065-v1.17-resident-control-sharing.md)・[検証記録](validation/v1.17-resident-control-sharing.md)

## v1.18 — 根拠参照・連続運転・候補更新

親[#257](https://github.com/Tao-pyth/nymph-toolkit/issues/257)の子Issueはすべて未完了である。2026-12-07時点の実装・検証状況を示す。PRの合格CIは個別変更の証拠であり、統合・受入・公開の完了を意味しない。

| 対応 | 対象と現在の状態 |
|---|---|
| B18-01 [#258](https://github.com/Tao-pyth/nymph-toolkit/issues/258) | 固定評価データによる出典付きMemory検索を実装し、Calendarカスタム例の1.17/1.18互換修正も行った。旧head ccc2d4eのrun #47385192451は必須16件成功・任意診断3件skip。最新B17候補 efe1321を含むPR #261 head 848c07fのrun #704は成功。Issueはopenで、統合受入が残る。[検証記録](validation/v1.18-memory-search.md) |
| B18-02 [#269](https://github.com/Tao-pyth/nymph-toolkit/issues/269)・[#271](https://github.com/Tao-pyth/nymph-toolkit/issues/271) | #269はMemory原本の明示置換・論理失効と再起動後の命令照会を追加。#271はCognition/Sleepの保存根拠をMemoryの現在状態と照合し、失効後の新規処理を副作用なく拒否して、明示学習後の置換先利用と既存履歴保持を確認。PR #274 head a3b69e7のrun #730は成功。Windows/Python 3.12の関連19件とDocs/API/Contracts/completion checksが成功し、clean Customer Docsは50ページ・37図・最小間隔15 pxで全ページを確認、ページ16/20/42/50を拡大確認した。補助PR #275 head 2e80c83のrun #732は16成功・3任意skip・失敗0件で完了。B18統合受入、Release実取得、Windows実サインイン、OS sleep/resumeは未完了。[原本変更](validation/v1.18-memory-lifecycle.md)・[派生根拠](validation/v1.18-memory-derived-evidence.md) |
| B18-03 [#260](https://github.com/Tao-pyth/nymph-toolkit/issues/260) | 24時間合成run c8373f2d36aa4265812a0b940a81a1c4は86,400.004秒・1,440/1,440件で合格し、活動とMemoryをID/順序/出典で全件照合、診断停止・再接続と協調停止後の子PID回収を確認。PR #263の旧head cf7ae7c4はrun #622でWindows/Python 3.13が60分上限に達したが、最新head 0e92d7dのrun #706は成功。PR #270 run #684のdatabase is lockedとPR #277 run #690のalready_ownedは異なる観測で、根本原因は未特定。実サインインとOSスリープ/復帰は別受入。資源の一般上限は未定。[検証記録](validation/v1.18-resident-continuity.md) |
| B18-04 [#262](https://github.com/Tao-pyth/nymph-toolkit/issues/262) | 公開Release索引・互換候補を準備。初回run #566ではfixtureのPython minor不一致があり、修正後のrun #568でUbuntu側が成功した時点ではWindows matrix実行中・失敗なしだった。続くPR #265 head d151150のrun #708とPR #276 head b1d1d4eのrun #712も成功したが、いずれも現行の後続baseを含まない。公開Release実取得・現在baseの配布受入・B18統合受入が残る。[検証記録](validation/v1.18-adapter-release-index.md) |
| B18-05 [#264](https://github.com/Tao-pyth/nymph-toolkit/issues/264) | 次回起動への更新適用と前回成功構成の回復。旧Windows/Python 3.13失敗はrun #470で成功した旧head上の再確認がある。PR #267 head 6489019のrun #714はWindows/Python 3.15のsdist内Memory hybridでattempt 1がOutcomeUnknown、attempt 2は成功。PR #277 head fb3c936のrun #717も全8構成成功したが、再発しないことは根本原因修正の証明ではない。以前のWindows停止・already_owned観測も別経路として保持する。[検証記録](validation/v1.18-adapter-update-application.md) |
| B18-06 [#266](https://github.com/Tao-pyth/nymph-toolkit/issues/266) | Document併用の公式Web個別ZIP。PR #270 head 3591d0aは最新の#267 head 6489019を含み、Windows/Python 3.12の関連31件、clean wheelのDocument/Web ZIP fixtureとWeb例が成功。現head run #721は成功。旧head run #684のWindows/Python 3.15 database is lockedは解消を証明しておらず、別headの失敗として未解決扱いを維持する。公開Release実取得とB18統合受入が残る。 |
| B18-07 [#268](https://github.com/Tao-pyth/nymph-toolkit/issues/268) | Webに依存しない公式Text Interaction ZIP。PR #272 head 17c087eは#270 head 3591d0aを含み、Windows/Python 3.12の30関連テスト、3 ZIP/索引、Text-onlyとWeb+Text例が成功。旧run #723はWindows unit suite実行中のスナップショットで、その後の現head run #726は成功。clean Customer Docsは50ページ・37図で全ページ確認済み。統合・配布受入が残る。 |
| B18-08 [#310](https://github.com/Tao-pyth/nymph-toolkit/issues/310) | Agency状態待ちテストを決定的にする変更。旧Windows runではHTTP切断、Memory LOCAL→PROCESS結果不明、Cognition起動timeout、Hybrid停止timeoutなど異なる失敗が出て、共通原因は未確定。PR #311 head 1b2c411のrun #710は成功したが#262 base上のため、現行stackへの更新・再検証と#310受入が残る。以前の失敗は後続成功で遡及的に消さない。 |

v1.18.0の公開・匿名取得照合は未実施であり、B18全体の受入とDocs/CI同期後に判断する。[B18-01の検索検証](validation/v1.18-memory-search.md)

## v1.19 — 同意したDiscord音声から入力候補を作る

親[#283](https://github.com/Tao-pyth/nymph-toolkit/issues/283)の設計判断を[ADR 0074](adr/0074-v1.19-voice-consent-and-candidate-retention.md)へ記録した。#284はopenのままであり、Issue本文への判断・確認結果の紐付けが残る。ADRでは音声観測・候補保存・Memory採用を別許可とし、候補IDをUUIDv4、期限切れ印を別表で台帳リセットまで保持、撤回照会を30日、仮名化scope/Memory ID対応表を撤回成功まで保持する。本文・生の参加者ID・セッションIDは保持しない。対応表は匿名化ではなく、撤回が完了するまで同一scopeを関連付ける。音声起点の学習・外部送信、派生履歴の遡及削除、物理消去は範囲外。

B19-01 [#285](https://github.com/Tao-pyth/nymph-toolkit/issues/285)の製品コード候補はcommit `9c9baed`（base `a3b69e7`）。PR Actions run #736 attempt 2で8/8 OS/Python構成が成功した。attempt 1ではWindows/Python 3.12のsdist回帰中に既存Calendarブラウザーのinvalid-Origin応答でWinError 10053が一度発生したが、同じコードhead・変更なしのattempt 2では733件すべて成功した。文書のみの追補commit `197be07`・`9a672ea`を含むrun #738も16 job成功・任意3 job skip・失敗0件で、全8構成のsource/sdist回帰、Customer Docs、Document PDF両OSが成功した。既存Calendar例は認証拒否時にHTTP本文を読まず応答するため、タイミング競合の可能性を#285の修正済み事項とはせず、必要なら専用Issueへ分離する。PRはDraft、Issueはopenであり、機能受入・統合・公開完了とは区別する。B19-02 [#286](https://github.com/Tao-pyth/nymph-toolkit/issues/286)は個別ZIP候補のPush CI成功。B18全体の受入・統合は未完了。#287のRPC・DB・失敗・受入詳細が整うまでB19-03のコード変更は開始しない。
