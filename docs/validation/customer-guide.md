# 顧客向け契約・利用ガイドの検証記録

## 生成時期の分離（#345）

v1.17開発候補の表紙、19章の導入、21章の契約と機能図を照合した。製品の機能・制約・公開版に変更はない。初回候補 6a1e1bb のクリーンなWindows環境でPlaywright Chromiumから開発プレビューと公開検証用を別々に生成した。各50ページ・37図について原稿、HTML、PDF、ハッシュと配置の検査、全ページのPNG出力が成功した。開発プレビューと異なる対象SHAを公開検査で拒否した。最終SHAの表示レビュー・CIと定期実行の状態は[追跡Issue](https://github.com/Tao-pyth/nymph-toolkit/issues/345)に記録する。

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

## 2026-12-05 v1.18候補B18-04資料レビュー

Issue #262とADR 0068の範囲に合わせ、顧客ガイド18XとアダプタZIP利用ガイドへ、登録配布元から利用者が明示操作で互換候補を準備する流れ、64 KiB/1 MiB/16 MiBの上限、起動中の構成と成功ロックを変えないことを反映した。次回起動での適用はB18-05へ分け、最新#263の常駐検証状況は保持した。公開v1.13.0の契約・機能・添付は変更しない。

Windows / Node.js 24.22.3 / Chromium 151.0.7922.34でローカルcommit `42e97e603e81abcb2eb38cac954dae864c95a7fb`からclean生成した。295入力の照合、Markdown/HTML/PDF一致、50ページ・37図、全ページの配置検査が成功した。`--require-clean`も成功し、manifestは`working_tree_dirty=false`と同commitの参照を記録する。ページPNG 50枚を目視確認し、18Xの43ページも拡大して文字・図・表の欠けや重なりがなく本文が収まることを確認した。配置の最小余白は15 px。公開v1.13.0のRelease添付は変更しない。

## 2026-12-05 B18-04 HTTP応答切断の照合

HTTPの途中切断を候補単位の失敗結果に変換する修正を確認した。顧客ガイド18Xと`docs/adapter-zip.md`は既に取得失敗の結果、上限、`ntk.toml`・成功ロックを変更しない契約を説明しているため、本文・図の変更は不要と判断し、顧客資料の入力SHA-256を更新した。公開v1.13.0と開発候補v1.18.0の表示は維持する。

Windows / Python 3.12.10で16件のアダプタ関連試験が成功し、`check_customer_docs.py`と`check_docs.py`で入力ハッシュ・文書同期を確認した。顧客本文・PDFページ構成は変更していないため、以前の全50ページ表示確認を維持する。後続PR run #566ではCustomer Docsが成功し、Ubuntu/Python 3.13〜3.15で回帰fixtureの不一致が失敗した。詳細を下記に記録する。

## 2026-12-05 v1.18候補のB18-03進捗同期

2026-12-05 05:17:46 JSTの読み取り専用snapshot（49/1,440、sequence 49、offset 2,880秒、`resident-0048`）を検証記録・進捗表へ同期した。24時間計測は未完了であるため、顧客ガイドの「受入未完了」表示を維持し、途中件数を利用者向け説明へ追加しない。`docs/implementation-progress.md`がCustomer Docsの入力であるため、291入力のSHA-256を更新し、review noteでこの照合理由を記録した。本文・図の契約変更はない。

Windows・Node.js 24.22.3・Chromium 151.0.7922.34でコミット`b51ae6e9539bf7c83fa3ed94e6a4703974ad7aab`からclean再生成した。`check_customer_docs.py --artifacts output/pdf --render-dir output/pdf/pages-b51`と`--require-clean`が成功し、Markdown/HTML/PDF一致、50ページ・37図を確認した。全50ページを5枚のコンタクトシートで目視し、前回確認済みPNGとのSHA-256比較では49ページが一致、差分は常駐説明の42ページのみだった。同ページを拡大して並べ、追記がページ内に収まり、文字欠け・重なり・図の判読性に問題がないことを確認した。最小余白は15 px。生成JSONは同コミットを参照し、`working_tree_dirty=false`。公開v1.13.0の既存Release添付は変更しない。

## 2026-12-05 B18-04 CI fixture follow-up

PR run #566のCustomer Docs jobは成功した。Ubuntu/Python 3.13〜3.15で失敗した箇所は製品の更新動作ではなくIncompleteRead回帰fixtureのPython版不一致で、顧客向けの契約・動作説明は変わらない。fixture修正後のPR run #568ではCustomer Docs、PDFジョブ、Ubuntu/Python 3.12〜3.15が成功し、Windows matrixを再確認中。#263最新head bbbb9ceの取り込み後に新headのCIを照合する。顧客向け資料は変更不要とレビューし、既存ガイドの取得失敗・設定/成功ロック不変の説明を維持する。公開v1.13.0のRelease添付は変更しない。

## 2026-12-05 B18-05 parent refresh follow-up

旧公開PR #267 head `1b1f35e` のCI run #47252263278（#470）は必須jobとCustomer Docsが成功した。#265最終head `0e2abbd4`上のcandidate `62e04f6`からclean worktreeでHTML/PDFを再生成し、`--require-clean`が成功した。Markdown/HTML/PDF一致、50ページ・37図、全ページ配置検査も成功した。旧clean候補`2fead843`との全50ページPNG SHA-256比較は全件一致。全ページの最小余白は15 px、ページ43は70 pxで、拡大表示に欠け・重なりはない。新PR #267 headのCIは別途確認する。公開v1.13.0のRelease添付は変更しない。


## 2026-12-07 v1.18 B18-05 current-base guide review

PR #267を最新PR #265 head `d1511501325c84bd43702d4d8f9127d396198982`へ統合したclean commit `32282600b03c87461f7c31d2dc5b54f091c527fc`から、Windows / Node.js 24.22.3 / Chromium 151.0.7922.34で顧客資料を生成した。297入力、Markdown/HTML/PDF一致、50ページ、37図、全ページの配置検査が成功し、`--require-clean`も通過した。生成JSONは同commitを参照し、`working_tree_dirty=false`を記録する。

PDFページ画像を、cleanな#265 head `d151150`で確認済みの50ページPNGと比較したところ、49ページがSHA-256一致し、差分はB18-05の次回起動適用を説明する43ページのみだった。43ページは全体を拡大して確認し、図・表・本文・フッターに欠けや重なりはなく、文字を判読できた。他の49ページは確認済み画像と完全一致する。公開v1.13.0の既存添付は変更しない。
## 2026-12-07 B18-03受入状況の顧客ガイド同期

Issue #260と`validation/v1.18-resident-continuity.md`の同一wheel/sdistによる24時間runを照合し、`docs/customer-guide.md`の18Wへ86,400.004秒・1,440/1,440サンプル、活動履歴/Memory記録の全件照合、診断停止・再接続、協調停止、子プロセス回収の結果を反映した。OSスリープ/復帰と実サインインは別の受入ゲートとして維持し、一般的な性能保証は追加していない。

最新#267 baseの顧客ガイドに完了段落がなかった。merge `2c1aec2`では第1親にあった18Wの合格段落がmerge結果に含まれていない。別の候補系列のcommit `9736b6f`にも同じ受入結果が記録されている。Customer Docs生成、`check_docs.py`、`check_customer_docs.py`は入力ハッシュ・リンク・Markdown/HTML/PDFの同期を検証するが、ガイドの受入説明と別の実機検証記録の意味的な照合はしないため、この不一致は検出されなかった。段落・review note・入力ハッシュを同期した。Windows 11 / Node.js 24.22.3 / Playwright Chromiumで、clean detached commit `38c6d9903662b3001809a9a6194b109ed5c7940b`からPDF/HTMLを生成し、`check_customer_docs.py --artifacts output/pdf --render-dir output/pdf/pages --require-clean`が成功した。301入力、Markdown/HTML/PDF一致、50ページ・37図、配置検査が合格し、manifestは同commit参照・`working_tree_dirty=false`。生成した50枚を10枚のコンタクトシートで全ページ表示確認し、18Wの42ページを拡大して追記の収まりも確認した。欠け・重なり・判読不能な図は見つからず、配置の最小余白は15 pxだった。

## 2026-12-07 current Text ZIP base preview

PR #272の作業ブランチへPR #270 head `3591d0a`を取り込み、24時間runの結果を18Wへ同期した顧客ガイドを含めた。305入力の照合、Markdown/HTML/PDF一致、50ページ・37図と全ページ配置検査が成功した。50ページすべてを7枚のコンタクトシートで目視確認し、表紙・42ページ・50ページを拡大した。追記の42ページは本文・図・表・フッター内に収まり、欠け・重なり・判読不能な図は見つからなかった。最小配置余白は15 px。これは未コミットpreviewであり、Push後の同一コミットをclean worktreeから再生成・`--require-clean`照合し、CI artifactと差し替わっていないことを確認する。

## Exact-head clean artifact for b0d9c48 (2026-12-07)

After the branch commit and push, the exact head `b0d9c48c24ba3f3a81951a2501ed7fa642990120` was rebuilt from a clean worktree. `check_customer_docs.py --artifacts output/pdf --require-clean --render-dir output/pdf/pages` passed: 305 reviewed inputs, Markdown/PDF/HTML synchronization, 50 pages, 37 diagrams, 15 px minimum layout gap, and `working_tree_dirty=false`. All 50 page images were checked in seven contact sheets; pages 1, 42, and 50 were enlarged. No clipping, overlap, missing diagram, or unreadable text was found. The PDF SHA-256 is `5516c6aeddf90ad35b9d73f5ae89093e0efee5bf1be2e02144a89614f3b89f1e`. This evidence is exact for b0d9c48; a later Docs commit requires a fresh clean build.

## 2026-12-07 Memory lifecycle on the refreshed Text stack

Reviewed the merged customer guide against ADR 0072, the Memory lifecycle API, and the storage migration behavior. The guide continues to describe explicit replacement with a new source ID, logical expiration with result lookup, retained history, and the separate scope for Cognition/Sleep derived references; it does not imply physical deletion or automatic downstream rewriting. The current Text Interaction stack also restores the B18-03 24-hour acceptance summary while retaining OS sleep/resume and real sign-in as separate gates. The release labels remain v1.13.0 published and v1.18.0 development candidate. Exact-commit build and full-page review results are recorded in the PR validation summary; earlier previews remain historical evidence.

## 2026-12-05 B18-02 Memory原本ライフサイクルの資料レビュー

ADR 0072、Memory lifecycle公開契約・保存形式、検索と従来取得の有効状態、顧客ガイドの操作・移行説明を照合した。顧客ガイドでは改訂先に新規IDを使い、論理失効と保持中の照会を示し、派生学習/Sleep記録の自動削除とは扱わない。Text ZIPの導入説明を含む統合後PDFはローカル生成せず、PR Customer Docs CIでページ数・HTML/PDF一致・配置検査を確認する。全ページの視覚比較は常駐計測負荷がなくなった後に行う。

## 2026-12-05 B18-02 Cognition/Sleep根拠状態の資料レビュー

ADR 0073、Cognitionの学習履歴とMemory現在状態の照合、Sleep周期での拒否・明示再利用・既存履歴保持を確認した。顧客ガイドは原本の失効で派生履歴まで削除されると説明せず、Memory・Cognition・Sleepの保存物を分けている。統合版Customer DocsのローカルPDF生成・全ページ視覚比較は24時間run中のため実行せず、PR Customer Docs CIを確認し、全ページの視覚比較は計測後に行う。

## 2026-12-05 B18-03 計測状況とCustomer Docs作業の重複記録

進捗表とB18-03検証記録を06:34 JSTの読み取り専用snapshotへ更新した。旧validatorも同一マシンで稼働していたこと、#270のローカル作業と#285のCustomer Docs clean build/PNG reviewが測定中に重なったことを記録し、影響を除外できない旨を明示した。顧客ガイドの機能・契約・利用説明には変更がなく、24時間受入未完了の扱いを維持する。ローカルPDF生成・PNG表示確認は追加せず、このDocs変更後のCustomer Docs CIで生成と表示検査を確認し、全ページの視覚レビューは測定後に行う。

## 2026-12-07 B18-02 Cognition/Sleep derived evidence review

Reviewed the guide against ADR 0073 and the Memory/Cognition/Sleep contracts. It distinguishes the immutable saved learning and Sleep history from Memory's current `references` state, describes rejection of new work for inactive sources, and requires explicit teaching for a replacement ID before new learning or a Sleep cycle. It does not imply physical deletion, automatic transfer, or history rewriting. Exact-head Customer Docs build and visual-review evidence will be recorded with PR #274 after the final clean build.

## 2026-12-15 Discord同意とアダプタ権限の設計方針

[PR #343](https://github.com/Tao-pyth/nymph-toolkit/pull/343) の対象はv1.17.0開発候補のガイドと公開版v1.13.0。18I・18Kの観測と一般入力の経路を照合し、18Y・図38に、今後の候補保持と保存に必要な許可、撤回後の利用停止、削除確認と派生データの制約をまとめた。[ADR 0080](../adr/0080-discord-consent-and-data-policy.md)・[ADR 0081](../adr/0081-adapter-capability-and-action-policy.md) の方針を記載し、製品実装やB19の受入とは区別した。

Windows・Python 3.15・Node.js 24・Edgeで原稿から生成し、Markdown・HTML・PDFの同期を検査した。全51ページ・38図で範囲外0件、本文とフッターの最小間隔15 px。PDFの全ページ画像を確認し、図38は矢印と条件が重ならないように条件を枠内へ移した。変更した28・30・44ページでは本文・表・図の計55項目がHTMLとPDFの抽出結果に含まれることも照合した。コミット後の再生成とCIの結果は同PRに記録する。
