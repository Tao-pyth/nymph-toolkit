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

## 2026-12-15 Discord同意とアダプタ権限の設計方針

[PR #343](https://github.com/Tao-pyth/nymph-toolkit/pull/343) の対象はv1.17.0開発候補のガイドと公開版v1.13.0。18I・18Kの観測と一般入力の経路を照合し、18Y・図38に、今後の候補保持と保存に必要な許可、撤回後の利用停止、削除確認と派生データの制約をまとめた。[ADR 0080](../adr/0080-discord-consent-and-data-policy.md)・[ADR 0081](../adr/0081-adapter-capability-and-action-policy.md) の方針を記載し、製品実装やB19の受入とは区別した。

Windows・Python 3.15・Node.js 24・Edgeで原稿から生成し、Markdown・HTML・PDFの同期を検査した。全51ページ・38図で範囲外0件、本文とフッターの最小間隔15 px。PDFの全ページ画像を確認し、図38は矢印と条件が重ならないように条件を枠内へ移した。変更した28・30・44ページでは本文・表・図の計55項目がHTMLとPDFの抽出結果に含まれることも照合した。コミット後の再生成とCIの結果は同PRに記録する。

## 2026-12-16 Desktopの取得と保持期限

[PR #347](https://github.com/Tao-pyth/nymph-toolkit/pull/347) の18Z・図39を[合成試験の結果](v1.20-desktop.md)と照合した。前景と可視窓の各取得前に許可とロック状態を確認し、途中で許可が失効した場合の中断と再取得、時計が戻っても延長しない保持上限、欠落後の現在状態の取り直しを説明した。検証用ZIPと公開版の区別を維持した。

Windows・Python 3.15・Node.js 24・EdgeでMarkdownからHTMLとPDFを生成し、同期検査に合格した。全52ページ・39図で範囲外0件、フッターとの最小間隔15 px。全ページの画像を一覧で確認し、45ページを拡大して図39の矢印・条件と表・本文の配置を確認した。

## 2026-12-21 独立した資料担当による初回の原稿照合

[定期検査の停止箇所](https://github.com/Tao-pyth/nymph-toolkit/actions/runs/50700578627/job/156448248698)で報告された74件を、[前回の証跡を作成した版](https://github.com/Tao-pyth/nymph-toolkit/commit/89b7cda8fae0d14263dd20e76ec91838b4a16d94)の入力ハッシュと照合した。[mainへの取り込み](https://github.com/Tao-pyth/nymph-toolkit/commit/ea9bbccede05e395300347fbd491c48d6b782cd2)時点ですでに58件が異なったため、取り込み後の差分だけに限定しなかった。[今回の基準](https://github.com/Tao-pyth/nymph-toolkit/commit/173ab7f86676dc3aabe870e88613d05afa107a60)では新たにCHANGELOG.mdも対象になった。計75件のうち既存入力の変更は21件、新規対象は54件。今回の原稿自体の改訂はこの件数に含めない。

| 照合対象 | 件数 | 顧客への影響と判断 |
|---|---:|---|
| [担当分離](https://github.com/Tao-pyth/nymph-toolkit/pull/357)で対象になった技術検証記録 | 45 | Core・導入・旧版・Windows終了の23件と、B13〜B17・Desktopの22件を照合。過去の試験結果は当時の版と環境に限る。開発候補の受入を公開の根拠にせず、18M〜18Z・24の版と制約を確認した。 |
| 作業指示、開発・配布手順、ADR 0030、pyproject.tomlなど | 11 | 原稿の確認責任と開発候補のソース配布に含める資料の見直し。公開済みwheelの導入方法や製品APIに変更はなく、製品の操作としては追記しない。 |
| [Desktopの取得と履歴](https://github.com/Tao-pyth/nymph-toolkit/pull/347) | 2 | 18Z・図39で許可の失効と個々の値の保持期限を区別した。時計を戻しても失効した許可は復活しない。[実機確認](https://github.com/Tao-pyth/nymph-toolkit/issues/291#issuecomment-7827151767)は未完了。 |
| [発話の設計](https://github.com/Tao-pyth/nymph-toolkit/pull/355)・[期限と根拠の判断](https://github.com/Tao-pyth/nymph-toolkit/pull/359)に関するADR・索引・受入・手順・検証記録 | 9 | [合成検証](candidate-expiry-dialogue-evidence.md)に合わせ、18T・図33に期限後の保存と取消時の注意、18Rに会話外の経験を参照する際の方針を記載。待機後の期限判定、許可の世代の照合、選択した根拠の再確認は未実装。発話の設計と実装範囲は18AAで区別した。 |
| [発話の模擬実装と手順](https://github.com/Tao-pyth/nymph-toolkit/pull/358) | 7 | 18AA・図40にミュート、表示中の返答ごとの許可、同じ発話IDでの照会を追加。実音声出力や配布用ZIPは含まない。 |
| [索引追加](https://github.com/Tao-pyth/nymph-toolkit/pull/361)に伴う変更履歴 | 1 | 判断・試験の参照先が増えた。ADR索引は上の9件に含めた。製品挙動と採用範囲に追加変更はない。 |

[公開版v1.15.0](https://github.com/Tao-pyth/nymph-toolkit/releases/tag/v1.15.0)と[タグの実行例](https://github.com/Tao-pyth/nymph-toolkit/tree/2bdc5341573f7e9d5cf6e211be4522754ff8286c/examples)を確認した。表紙・同梱範囲・18O〜18S・19〜20・24で、予定表・観測照合・短い対話を含む公開版の23例と、教材審査以降の開発内容を区別した。対象は引き続きv1.17.0開発候補。

今回はMarkdown原稿と証跡の照合のみ。原稿は改ページで53区画、Mermaid図は40点。専用検査の結果はこの変更のPRに記録する。PDF・HTMLはmain反映後の定期プレビューに委ね、生成物の表示と一致は未確認。過去の表示確認は今回の証跡に流用しない。
