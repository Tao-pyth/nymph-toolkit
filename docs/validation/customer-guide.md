# 顧客向け契約・利用ガイドの検証記録

## v1.18候補・B18-02のbase更新（#271 / PR #274）

2026年12月4日、PR #273の共有ファイル更新helper修正をPR #274候補へ取り込み、`_state_files.py` が resident の共有拒否再試行helperを呼ぶことを照合した。Memory referencesを現在状態の正本として扱い、Cognition/Sleepの履歴を維持する18Kの説明と図、公開v1.12.0・候補v1.18.0の区別を確認した。顧客資料の297入力を再レビューし、引継ぎ書169収録元、Markdown 169件・リンク2,126件を照合した。

Windows / CPython 3.15.2で `tests.adapters.test_adapter_state_files` と `tests.subsystems.test_memory_lifecycle_evidence` が成功した。`tools/check_api.py`、`tools/check_contracts.py`、`tools/check_completion.py`、`tools/check_docs.py` も成功した。Customer Docsの候補プレビューは50ページ・37図で、Markdown/PDF/HTMLとページ寸法・本文検査が一致した。全50ページのレンダーをコンタクトシートで目視し、1・42・50ページを拡大した。42・50ページの上下端も別レンダーで照合し、ヘッダーとフッターを確認した。

これはmerge候補のプレビューであり、配布証跡ではない。commit後にcleanな作業ツリーから再生成し、manifestの参照SHA・clean状態・全ページ画像ハッシュを再照合する。PR #274 / #275の最新CI結果は候補の反映後に記録する。

## v1.12.0配布用スナップショット（#183）

公開版の表紙・ヘッダー、同梱機能、Responses APIの合成文書21件合格、Runtime診断、導入時の版と21例を対応する本文と図に照合した。WindowsとEdgeでMarkdown・PDF・HTMLの一致を確認した。全38ページを再描画してヘッダーを確認し、本文が変わった1、2、18、30〜34、38ページを目視した。残る29ページの本文は前候補と同じ表示だった。タグと同じ成果物の照合は[公開課題 #183](https://github.com/Tao-pyth/nymph-toolkit/issues/183)に記録する。

## v1.12候補の数量表記と引用照合（#211）

18Kを、数値の前後を含む原文の数量表記、引用照合、同条件の矛盾と例外の表示に照合した。WindowsとEdgeでMarkdown・PDF・HTMLの一致を確認した。PDF全38ページを再描画し、1ページの版表示・日付と30ページの本文・図を目視した。他の36ページは確認済みの前候補と本文表示が一致し、日付を更新した。

照合できない補足を候補に知らせる変更も18Kへ反映した。3形式の一致とPDF全38ページを再度確認し、変更箇所の30ページを目視した。他37ページは前候補と表示が一致した。

照合できない記載箇所も候補に知らせる説明を18Kに追加した。3形式の一致とPDF全38ページを確認し、変更した30ページを目視した。他37ページは前候補と表示が一致した。

設定の適用条件が抽出されなかったときに原文の記載を示す説明を18Kへ反映した。3形式の一致とPDF全38ページを照合し、30ページを目視した。他37ページは前候補と表示が一致した。

版の裏付けを確認する動作と、記載箇所が抽出されない場合の原文表示を18Kで確認した。PDFは全38ページを再描画し、30ページの本文と図を目視した。他37ページは前候補と表示が一致した。

## v1.12候補の構造化抽出と矛盾判定（#211）

18Kを設定値・版・適用条件・根拠引用の抽出、NTKでの引用照合、矛盾・例外・版不明の候補表示に照合した。図24の準備・候補確認・明示保存の経路を確認した。WindowsとEdgeでMarkdown・PDF・HTMLの一致を確認し、全38ページを再描画した。変更した30ページを目視し、他の37ページは確認済みの前候補と表示が一致した。公開v1.11.0と開発候補v1.12.0を区別し、構造化版の実サービス受入は[受入 #198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)で追跡する。

## v1.12候補の明示例外の扱い（#209）

18Kを、同一条件の矛盾を明記し、明示された例外を適用条件とともに保持する共通指示に照合した。WindowsとEdgeで原稿・PDF・HTMLの一致を確認した。PDF全38ページを再描画し、30ページの本文・図・余白を目視した。他の37ページは検証済み表示と一致した。[実測と検証状況 #198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)

## v1.12候補の公開範囲と矛盾の記載（#208・#209）

18Kと24を[公開範囲 #208](https://github.com/Tao-pyth/nymph-toolkit/issues/208)と[共通指示 #209](https://github.com/Tao-pyth/nymph-toolkit/issues/209)に照合した。Responses APIへの明示送信と原文照合を説明し、図24は候補準備から明示保存までを示す。公開v1.11.0と開発候補v1.12.0を確認した。

2026年12月2日にWindowsとEdgeで原稿・PDF・HTMLを照合し、38ページ・25図の全ページの表示と配置を確認した。30・38ページは拡大表示を確認し、その他36ページのレンダリング結果は前回と一致した。実サービス品質の確認は[受入 #198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)で追跡する。

## v1.12候補の実AI前処理（#206）

[共通指示の修正 #206](https://github.com/Tao-pyth/nymph-toolkit/issues/206)に合わせ、18Kで要約・抽出時の矛盾の扱いと保存前の原文照合を説明した。図24は候補準備、要求側の確認、明示保存の経路を表す。表紙は公開v1.11.0と開発候補v1.12.0を示す。

2026年12月2日にWindowsとEdgeでMarkdown・PDF・HTMLを生成し、38ページ・25図の形式間の一致、本文、ページ寸法、配置を検査した。全ページのPNGと18Kの拡大表示を確認した。変更前の実測と修正後に残る検証は[受入 #198](https://github.com/Tao-pyth/nymph-toolkit/issues/198)を参照する。

## R36の主要Docs化（v1.3候補）

2026年11月23日、親#13・子#124/#125、ADR 0030で現在の原稿と必須同期/生成を更新した。25ページ・図14点にCoreの6契約とMemory/Document/Cognitionを収録し、公開v1.2と候補v1.3を区別する。

- Windows / Node 24.22.3 / pnpm 11.25.0 / EdgeでA4 PDF・HTML・原稿コピー・生成JSONを生成。25ページ・SVG図14点、全ページの本文とタイトル、A4寸法、配置、ハッシュの検査が成功した。CJKフォントが等価な部首文字で抽出される場合はNFKCで比較する。
- PDF全25ページをPNG化して目視し、表・図・コード・日本語・フッターを確認した。密なページ10・15・17・22も拡大して確認。保存HTMLはHTTP/HTTPSを遮断しても25ページ・図14点を表示し、外部要求0・スクリプト0・実行エラー0だった。
- 同期対象119ファイル。原稿はCore/API/共通接続契約、Memory・Document・Cognitionの各ガイドと実装を照合した。原稿/公開状態と既知課題#94の説明を更新し、採用済みと将来機能を区別した。
- 同期検査の回帰7件を追加。実装の追加/変更/削除、ADR変更、版/公開状態、古い表紙、改変した生成物・原稿、別コミットの配布物、日本語正規化を確認した。証跡の更新で本文レビューを代替しない。
- Windows / CPython 3.15.2、警告をエラーとする全385テストが158.276秒で成功。製品src・公開契約・pyprojectは今回変更していない。
- 78収録元の引継ぎ書、78 Markdown・1,370ローカルリンク・UTF-8/LF・LICENSE、Core 15/Contracts 98、v1契約基準、64項目/7群/299テスト参照を照合した。これらの件数は今回のローカル確認時点。

生成物はcleanな最終コミットで再生成する。最終SHA、Linux ChromiumでのCustomer Docs CIと製品8環境CI、通常wheel/sdistの結果、artifact取得の確認は[#125](https://github.com/Tao-pyth/nymph-toolkit/issues/125)と[PR #123](https://github.com/Tao-pyth/nymph-toolkit/pull/123)へ記録する。CIの自動検査は意味・可読性の人手確認を完全には代替しない。旧版の公開済み添付は変更しない。

Linuxの初回CIでは生成/配置は成功したが、pypdfがNotoの中黒U+30FBをU+2027として抽出し、表紙タイトル照合が失敗した。調査用artifactを取得し、表示とPDFiumによる原文どおりの抽出を確認した。ページ数/寸法はpypdf、タイトル/本文はPDFiumで照合するよう修正し、タイトル検査を維持する。失敗artifactは配布用と別名で7日間だけ保存する。

生成入力のmjs/CSSも.gitattributesでLFへ統一した。Windowsの自動CRLF変換によりLinux生成物の入力ハッシュが別環境で不一致になるのを防ぐ。実行内容やレイアウトの変更ではない。

以下はR27の旧v0.9版の記録であり、現在の未実装・未修正の一覧ではない。

## R27の初版記録（履歴）

確認日：2026年11月22日。対象は[customer-guide.md](../customer-guide.md)と任意のPDF生成ツール。親[#90](https://github.com/Tao-pyth/nymph-toolkit/issues/90)、文書子[#95](https://github.com/Tao-pyth/nymph-toolkit/issues/95)、生成・同期子[#96](https://github.com/Tao-pyth/nymph-toolkit/issues/96)で追跡する。成果は[PR #93](https://github.com/Tao-pyth/nymph-toolkit/pull/93)に含める。

## 対象と根拠

説明対象は公開v0.9.0。導入担当者と開発担当者の両方を読者とするR27に対応した。顧客資料の「契約」は入力・結果・状態・失敗・責任分界の意味であり、保証や新しい製品仕様を採用するものではない。

| 本文の対象 | 照合元 |
|---|---|
| 全体像・配置・起動停止 | [Architecture](../architecture.md)、[Runtime](../runtime.md)、[Hybrid](../hybrid.md)、Runtime／ModuleGroup／HybridGroup実装 |
| 登録・宣言・候補選択・固定接続 | [Registry](../registry.md)、[Connections](../connections.md)、ADR 0016・0019、Registry／Connections実装 |
| 呼出し・ストリーム・期限・結果保持 | [Core API](../core-api.md)、[Hybrid](../hybrid.md)、ADR 0022〜0024、ハイブリッド通信・転送実装 |
| 活動の計時・変更・中断再開・終了 | [TaskManager](../task-manager.md)、ADR 0020〜0023、TaskManager／HybridTaskManager実装 |
| 障害・保存・再起動 | [Connections](../connections.md)、[Core API](../core-api.md)、FileStore実装、[A08](v0.8.md)・[A09](v0.9.md)記録 |
| 設定値・公開名・型 | [API一覧](../api-reference.md)、実装の型・既定値・検証処理 |
| 通常導入・6実行例・適用限界 | [導入ガイド](../getting-started.md)、[実行例](../tutorials.md)、[既存の実行確認](docs-onboarding.md)、公開Release・既知課題#94 |

設計判断・ADR・採用64項目・製品API・ソース・既存実行例・版番号は変更しない。R27は資料作成と読者の確認を記録するもので、新規ADRは作成しない。文書生成用のNode依存は別ディレクトリへ分離する。

## 配布物の確認

- Windows上のNode.js 24.22.3、pnpm 11.25.0、ローカルMicrosoft Edgeで生成。依存版はpackage.jsonとlockに固定。実際のブラウザー版と本文SHA-256は出力JSONに記録する。
- 同じMarkdownからA4のPDF20ページ、SVG図10点を含むHTMLを生成。Mermaid描画・横幅・フッターとの余白の自動検査を通過した。
- pypdfで実ページ数20と各ページの本文抽出を確認し、pypdfium2で全20ページをPNG化して表示を確認した。表・コード・図がページ外へはみ出さず、日本語と矢印を読めることを確認した。
- 保存したHTMLには外部スクリプトがなく、HTTP要求を遮断したブラウザーでも10点のSVG図を表示できた。参照文書へのリンクはGitHub上の生成時参照先へ変換する。
- 本文の最小Runtimeコードを公開v0.9.0 wheelの独立venvで実行。`completed`を出力し、終了コード0、標準エラーなし。元の6実行例の確認は[先行記録](docs-onboarding.md)にある。
- 引継ぎ書は62収録元と一致。62 Markdown・1,129ローカルリンク・UTF-8/LF・LICENSEの検査、Core 14件／Contracts 92件のAPI一覧、採用64項目・既存受入7群・製品293テスト参照の照合が成功した。動作試験の代わりには扱わず、最終コミットとCIの結果を#95・#96へ記録する。

PDF・HTML・JSONは`output/pdf/`に生成し、Gitには含めない。再生成方法は[作成手順](../customer-guide-authoring.md)を参照。原稿の版とPDFの参照コミットが一致するよう、コミット後に最終配布物を生成する。公開済みv0.9.0 Releaseや添付の差替えは行わない。

## 限界と残課題

PDF生成は今回のWindows・Edge・日本語フォント環境で確認した。Linuxや別のフォント／ブラウザーで同じページ配置になることは未確認。HTMLは固定A4幅の配布用レイアウトで、スマートフォン用の専用レイアウトではない。

図は責任・代表的な経路の説明であり、全ての拒否条件や状態遷移を網羅しない。省略範囲を本文・図の説明へ記載し、正確な契約への参照を設けた。公開APIのv1.0以降の互換性や本番Subsystemの完成を保証しない。

Windows／Python 3.15の終了時通信切断・後処理未確認は[#94](https://github.com/Tao-pyth/nymph-toolkit/issues/94)で調査を継続する。先行Docs CIで一度観測され、再実行と手元10反復では再現しなかったが原因は未確定。今回の文書で修正済みと扱わず、製品の試験条件も変更しない。30分負荷試験はv0.8の特定コミットの記録であり、本資料や全環境の新しい測定とは扱わない。

## R37・v1.4候補の更新

27ページ・16図にText/Web入力と注釈訂正/保存移行を追加した。原稿と全PDF/HTMLの同期検査・全ページ画像確認を行い、Cognitionの旧対象版表記を訂正した。Windows生成・同一コミットのclean再生成・CIの実施状況は[B04記録](v1.4.md)へ集約する。公開v1.2、未マージv1.3、v1.4候補と将来の範囲を区別する。

## R37：v1.5候補

Agencyの初期判断・根拠・決定保存・実行との境界を18C節/図17へ追加し、対象v1.5開発候補と公開v1.2を維持した。本文・表・実行例は[Agencyガイド](../agency.md)とADR 0032に対応する。全28ページ/17図の生成・表示/最終コミット・CI取得は[B05記録](v1.5.md)と子#136で追跡する。

## v1.18候補のB18-01 CI状況同期（2026-12-04）

`docs/README.md`と`docs/implementation-progress.md`へPR #261の実装SHA `1c9ea848c8c4e3a4772cb6b57a16796deda1d833`の成功CIと未完了状態を追記した。公開v1.12.0・開発候補v1.18.0の機能、契約、導入、制約、公開状態は変わらないと照合したため、顧客ガイド本文・図は変更せず、確認日だけを2026-12-04へ同期した。

Windows・Chromium 151.0.7922.34でMarkdownからHTML/PDFを生成し、`check_customer_docs.py --artifacts output/pdf --render-dir output/pdf/pages`が50ページ・37図で成功した。配置検査・Markdown/HTML/PDF整合性が成功し、全50ページをPNG化して目視した。表紙、詰まりの大きいページ3・47、最終ページ50は拡大して確認し、欠け・重なり・文字化けはなかった。生成時はcommit `c1edd304e2cab79e4288f22573a9966c6a449629`、working tree clean。公開版のRelease添付は変更しない。

## 2026-12-04 v1.18候補Docs統合の再確認

PR #261の最新Docs commit e9a84beをPR #263のv1.18候補へ取り込み、実機計測とCIの途中結果を検証記録・進捗表へ反映した。2026-12-04の追加確認で24時間計測が1,303/1,440サンプル後に終端イベントなしで中断している事実も反映した。公開v1.12.0と開発候補v1.18.0を区別し、CIのWinError 5再発と未完了計測は開発候補の未解決事項として扱った。顧客ガイドの機能説明・契約・図は変更していない。

Windows・Node.js 24・Chromium 151.0.7922.34で同一MarkdownからHTML/PDFを生成し、280入力レビュー、Markdown/PDF/HTML一致、50ページ・37図・配置検査が成功した。全ページをPNG化し、前回レビュー済み画像と照合したところ49ページは一致し、差分のあった42ページは全サイズで表示確認した。常駐所有情報・起動記録の節と図に欠け、重なり、判読不能はなかった。公開v1.12.0のRelease添付は変更しない。コミット `fb9c5ffc3111a9c09726a2837fffd88c1ee3b8f8` 後にclean再生成し、`--require-clean` が成功した。生成JSONは同コミットを参照し、`working_tree_dirty=false`、50ページ・37図を記録する。

## 2026-12-04 v1.18候補B18-04資料レビュー

子Issue #262・ADR 0068・実装と照合し、顧客ガイド18Xと[アダプタZIP利用ガイド](../adapter-zip.md)へ公開索引64 KiB、Release一覧1 MiB、候補ZIP16 MiBの各上限と超過時に候補・構成・成功ロックへ部分保存しない条件を反映した。公開v1.12.0と開発候補v1.18.0は区別し、公開Release添付に変更はない。

Windows / Node.js 24.22.3 / Chromium 151.0.7922.34でpreviewを生成し、284入力の照合、Markdown・HTML・PDF整合、50ページ・37図、配置検査が成功した。前回確認済みのPR #275最終画像と50ページを比較し、46ページはPNGのSHA-256まで一致した。異なる4ページ（16・20・21・43）は全体を表示確認し、欠け、重なり、判読不能はなかった。ページ43の最終変更後も改めて表示を確認した。

commit `3b9665396a90b5429b9acaae91598aa38eee6ece` からclean再生成し、`--require-clean`、284入力の照合、50ページ・37図、Markdown/PDF/HTML一致が成功した。JSONは同commitを参照し、`working_tree_dirty=false`を記録する。50ページの最終画像はレビュー済みpreview画像とすべてPNG単位で一致した。

## 2026-12-04 v1.18候補 B18-04 / B18-05統合preview

PR #267の別worktreeでB18-04 head `63d2e7e`を統合し、索引の64 KiB・Release一覧の1 MiB・ZIPの16 MiB上限と、準備済み更新の次回起動適用・成功ロック・失敗時の明示回復を顧客ガイド本文・図・アダプタ利用手順と照合した。Windows / Node.js 24.22.3 / Chromium 151.0.7922.34で生成し、286入力の照合、Markdown/HTML/PDF一致、50ページ・37図、配置検査が成功した。50ページすべてをPNG一覧で確認し、42・43・50ページを拡大確認した。欠け・重なり・文字化けはない。

この生成はbase-refreshとヘルパー名修正を含む未コミットの作業ツリーでのpreviewで、配布用ではない。最終コミット後に同一コミット参照のclean生成と`--require-clean`を確認する。

## 2026-12-04 v1.18候補 B18-04〜06統合preview

PR #270をPR #267 head `1b1f35e`へ追従させる作業中のpreviewで、B18-04の公開索引・サイズ上限、B18-05の次回起動更新と回復、B18-06の公式Web個別ZIP・origin制限・Document併用を、実装・ADR・利用手順と顧客ガイド本文/図で照合した。公開v1.12.0と開発候補v1.18.0を区別した。

Windows / Node.js 24.22.3 / pnpm 11.25.0 / Playwright ChromiumでMarkdownからHTML/PDFを生成した。290入力、Markdown/HTML/PDF整合、配置検査、50ページ・37図を確認。全ページを5枚の接触シートで目視し、Web Adapterの21ページ、ZIP宣言の43ページ、導入手順の44ページ、適用範囲の50ページを全体表示で再確認した。欠け・重なり・文字化け・ページ外要素はない。プレビューはまだ未コミットで、clean再生成とCustomer Docs CIは別途確認する。公開版Release添付は変更しない。

## 2026-12-04 v1.18候補 B18-04〜07統合preview

PR #272を更新済みPR #270 head `b4e0922`へ追従させる作業中のpreviewで、Text Interaction単独ZIPとWebを含む構成、B18-04の公開索引・上限、B18-05の次回起動更新と回復、B18-06/07の個別ZIPを実装・ADR・ガイドと照合した。公開v1.12.0と開発候補v1.18.0を区別した。

Windows / Node.js 24.22.3 / pnpm 11.25.0 / Playwright ChromiumでMarkdownからHTML/PDFを生成し、50ページ・37図、配置、Markdown/HTML/PDFの整合を確認した。全ページを5枚の接触シートで目視し、本文差分があったText Interactionの20ページと3種のZIP構成を説明する43ページ、導入手順44ページ、最終ページ50を全体表示で確認した。欠け・重なり・文字化け・ページ外要素はない。これは未コミットpreviewで、clean再生成とCustomer Docs CIは別途確認する。公開版Release添付は変更しない。

## 2026-12-04 v1.18候補 B18-02 / B18-04〜07統合preview

PR #273のB18-02 Memory原本ライフサイクルを更新済みPR #272 head `1668e37`へ追従させる作業中previewで、B18-02の有効原本・命令ID照会と、B18-04〜07のRelease索引・更新適用・Web/Text個別ZIPを実装・ADR・利用手順と照合した。顧客ガイド本文では、失効済み原本を読取り・検索から除外し、明示的な命令結果照会を説明する16ページが前回previewから変わった。公開v1.12.0と開発候補v1.18.0は区別した。

Windows / Node.js 24.22.3 / pnpm 11.25.0 / Playwright Chromiumで生成し、296入力、Markdown/HTML/PDF整合、配置検査、50ページ・37図を確認した。全ページを5枚の接触シートで確認し、差分のあった16ページのほか、Text ZIPの20ページ、Webの21ページ、3種のZIP構成の43ページ、最終ページ50を拡大確認した。欠け・重なり・文字化け・ページ外要素はない。これは未コミットpreviewで、最終commit参照のclean再生成とPR CIは別途確認する。公開版Release添付は変更しない。
