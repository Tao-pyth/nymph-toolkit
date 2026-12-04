# v1.10.0までの実装・検証の進捗

R37（2026年11月24日）の目標は、既存ロードマップに沿ってv1.10.0まで実装と検証を反復すること。途中版の完成を全体の達成としない。v1.3〜v1.8の成果は[v1.8.0](https://github.com/Tao-pyth/nymph-toolkit/releases/tag/v1.8.0)に収録する。[公開課題 #201](https://github.com/Tao-pyth/nymph-toolkit/issues/201)で確定コミットの検証と配布を追跡する。各段階の具体値/APIは実装前にADRへ記録する。Nymph/Core境界と研究方針を維持し、マージ/公開済みと開発候補を区別する。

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

## v1.14のローカル予定表

[#220](https://github.com/Tao-pyth/nymph-toolkit/issues/220)でローカル予定表の登録、UTC時刻の保存、期間照会を用意した。入力画面と活動への反映、日本語文の解釈と観測の照合は [親 #219](https://github.com/Tao-pyth/nymph-toolkit/issues/219) で追跡する。[検証](validation/v1.14-calendar.md)

[#222](https://github.com/Tao-pyth/nymph-toolkit/issues/222)で同じ予定表のローカル画面と、読み取りから空き時間を選んで活動を実行する例を追加した。[画面の受入](validation/v1.14-calendar-input.md)

## v1.14の短文構造

[#224](https://github.com/Tao-pyth/nymph-toolkit/issues/224)で行為者・対象・述語の基本形・否定・時制を照会する契約を追加した。独立13文の判定と、役割・行為の原文範囲を確認した。[B14-01の検証](validation/v1.14-japanese-structure.md)

[#226](https://github.com/Tao-pyth/nymph-toolkit/issues/226)で、短文の選択と観測の出典付き照合を追加した。一致、食い違い、観測なしと根拠不足を固定の合成観測で確認した。[B14-02の検証](validation/v1.14-event-alignment.md)

## v1.15の文脈付きの短い日本語対話

[#230](https://github.com/Tao-pyth/nymph-toolkit/issues/230)で、会話ID、短文の引用に基づく応答、複数候補の聞き返しを実装した。固定の学習外発話で、行為者・対象・時制・否定と会話の分離を照合する。配布と受入の進捗は [親 #229](https://github.com/Tao-pyth/nymph-toolkit/issues/229) で追跡する。[B15-01の検証](validation/v1.15-text-dialogue.md)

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

[#255](https://github.com/Tao-pyth/nymph-toolkit/issues/255)でWindowsの状態照会と常駐制御ファイル更新の競合を再現した。CIの全体回帰2本で`owner.json`読込時のアクセス拒否が再発したため、状態誤認を避ける有限再試行と一時/持続エラーの回帰を追加した。修正後のWindows全体回帰を確認中。[制御ファイルの共有](adr/0065-v1.17-resident-control-sharing.md)・[検証記録](validation/v1.17-resident-control-sharing.md)

## v1.18 — 根拠参照・連続運転・候補更新

親[#257](https://github.com/Tao-pyth/nymph-toolkit/issues/257)でB18-01〜07を追跡する。[#258](https://github.com/Tao-pyth/nymph-toolkit/issues/258)で出典付き検索を追加し、固定の問い合わせで原本と同じ出典を返すかを既存DB・2配置で照合する。原本改訂・忘却、実機24時間運転、互換更新、WebとText InteractionのZIPは別の受入単位とする。[検索の検証](validation/v1.18-memory-search.md)

[#260](https://github.com/Tao-pyth/nymph-toolkit/issues/260)でWindows常駐の計測手順を用意した。合成活動を同じ起動内で実行し、保存済み完了履歴、Memoryの出典、診断再接続を照合する。[測定と受入](validation/v1.18-resident-continuity.md)

[#262](https://github.com/Tao-pyth/nymph-toolkit/issues/262)で公開Releaseの索引、登録済み配布元の照合、検証済み互換ZIPの準備を追加した。[索引の受入](validation/v1.18-adapter-release-index.md)

[#264](https://github.com/Tao-pyth/nymph-toolkit/issues/264)で準備済みZIPを次の起動に反映し、成功時の版・出典と、失敗時の前回成功構成を照合した。[適用と回復の検証](validation/v1.18-adapter-update-application.md)

[#266](https://github.com/Tao-pyth/nymph-toolkit/issues/266)で公式Webを個別ZIPへ移し、Documentと同じ構成で動かす。ZIPを2件添えた索引からWebだけを更新し、許可originからの取込と非許可originの拒否を照合する。[Web個別配布の検証](validation/v1.18-official-web-zip.md)

[#268](https://github.com/Tao-pyth/nymph-toolkit/issues/268)で公式Text Interactionを個別ZIPへ移す。Webを選ばない構成で観測・学習・訂正・再照会を行い、同じCognitionへの必須契約も起動前に照合する。[Text個別配布の検証](validation/v1.18-official-text-zip.md)

[#269](https://github.com/Tao-pyth/nymph-toolkit/issues/269)でMemory原本の明示置換と論理失効を追加した。従来の取得・検索に有効状態を反映し、変更命令を再起動後も照会する。学習・Sleepの派生参照は[#271](https://github.com/Tao-pyth/nymph-toolkit/issues/271)で扱う。[原本変更の検証](validation/v1.18-memory-lifecycle.md)

## v1.18 B18-02 Cognition/Sleep根拠の現在性

[#271](https://github.com/Tao-pyth/nymph-toolkit/issues/271)・[ADR 0073](adr/0073-v1.18-derived-evidence-validity.md)で、Memoryの原本状態、Cognitionの学習履歴、Sleepの周期履歴を区別した。LOCAL/PROCESSの4配置と再起動で、原本置換・論理忘却後のstatus照会、失効IDでの新規学習・Sleep周期の拒否、明示学習後に置換先を使う周期、過去履歴の保持を確認する。[検証記録](validation/v1.18-memory-derived-evidence.md)

## v1.19 — 同意したDiscord音声から入力候補を作る

親[#283](https://github.com/Tao-pyth/nymph-toolkit/issues/283)の子[#284](https://github.com/Tao-pyth/nymph-toolkit/issues/284)で、同意・撤回・保持の設計期待表照合を完了した。[ADR 0074](adr/0074-v1.19-voice-consent-and-candidate-retention.md)には音声観測・候補保存・Memory採用の別許可に加え、ユーザー判断でUUIDv4候補ID、4096件上限外のID/status tombstone、30日間の最小撤回照会、候補TTL後も撤回まで残す仮名化scope/Memory ID対応を記録した。生の本文・参加者ID・セッションIDはTTL後の候補行や対応表に残さない。対応表のfingerprintは匿名化ではなく、撤回成功まで関連性を保持する。

2026-12-04 22:23 JST時点でB18-03の24時間測定は847/1440サンプル、連番欠落0、計測プロセス稼働中。24時間完了・受入は未達。B19-01 #285とB19-02 #286のPush CIはそれぞれ#496/#500成功だが、親B18の受入と統合PRは未完了。#284ブランチのCI #518はresident._control._update_fileのImportErrorで失敗した。B18-05 #264の更新ブランチは呼出しを_retry_sharing_conflictへ直し、PR #267 CI #470は成功しているため、B19統合枝はこの依存を取り込んでから再検証する。

B19連携の公開RPC・DB・失敗条件を#287へ反映する更新はGitHub連携から403で拒否されたため、#287のIssue本文が更新されるまでコード着手を止める。ユーザー判断と具体契約はADR 0074へ先に記録した。音声起点学習と外部送信は範囲外であり、Cognition/Sleep履歴と物理消去には既知の限界がある。
