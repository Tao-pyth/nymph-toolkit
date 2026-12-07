# Docsの読み方と根拠

初稿の文書整備日は2026年11月19日。公開v1.13.0のCore・接続契約、Memory/Document、Cognition、日本語分節・教師入力、Text/Web、Agency、Persona、Sleep、音声観測、入力候補、Runtime診断と実AI前処理を扱う。[公開機能の一覧](../README.md)と[公開手順](release.md)を参照する。

R31のv1.1 Memoryは[利用ガイド](memory.md)・[ADR 0027](adr/0027-v1.1-memory.md)・[B01結果](validation/v1.1.md)を参照する。v1.1.0の公開後確認は[#110](https://github.com/Tao-pyth/nymph-toolkit/issues/110)で追跡する。

v1.2のDocument Adapterは[利用ガイド](document.md)・[ADR 0028](adr/0028-v1.2-document-adapter.md)・[B02結果](validation/v1.2.md)を参照する。R34のレビュー・公開後確認は[#117](https://github.com/Tao-pyth/nymph-toolkit/issues/117)で追跡する。

## 目的別の読み順

**v1.0.0の接続契約と導入資料を整備した。** 実装・受入は[B00記録](validation/v1.0.md)、公開後の取得確認と完了は[#104](https://github.com/Tao-pyth/nymph-toolkit/issues/104)で追跡する。v0.9.0のCore完成・公開後確認は[#88](https://github.com/Tao-pyth/nymph-toolkit/issues/88#issuecomment-7067230161)の記録を保持する。

| 目的 | 読み順 |
|---|---|
| 導入担当者・開発担当者へ説明する | [Architecture](architecture.md) → [共通接続契約](module-contracts.md) → [Memory](memory.md)・[Document](document.md)・[Cognition](cognition.md) |
| 最新実装の顧客向け図解を読む・配布する | [顧客向け契約・利用ガイド](customer-guide.md) → [PDF/HTML取得・必須同期](customer-guide-authoring.md) |
| まず試す | [通常導入](getting-started.md) → [22の実行例](tutorials.md) |
| v1.0へ機能を接続する | [6契約](module-contracts.md) → [移行手順](migration-v1.md) → [B00結果](validation/v1.0.md) |
| 機能を接続する | [Architecture](architecture.md) → [Core API](core-api.md) → 対象のRuntime／Registry／Connections／TaskManager／HybridのDocs |
| アダプタの診断報告を設計する | [Runtimeライブ診断のアダプタ契約案](adr/0039-runtime-live-diagnostics-adapter-contract.md) → 報告形式・更新規則・受入試験 |
| 開発する | [参加方針](../CONTRIBUTING.md) → [Issue運用](issue-workflow.md) → [開発手順](development.md) |
| 問題を調べる | [トラブルシューティング](troubleshooting.md) → 対象機能のDocs・検証記録 |
| 判断を追う | [ADR索引](adr/README.md) → [採用64項目](adr/0022-v0.7-v0.9-hybrid-and-completion.md) → [証拠対応表](validation/core-coverage.md) |

導入・実行例と顧客向けMarkdown/PDF/HTMLは公開v1.13.0に対応する。Memoryはv1.1から、Core接続契約はv1.0から維持している。Runtime等の見出しにあるv0.2〜v0.7は主な導入時点を示す。各版のvalidationとR番号の説明は当時の検証・判断の記録であり、後続の判断と公開結果を併せて読む。[Vision](vision.md)は長期目標、v1.xの名称・配分は[ロードマップ](roadmap.md)の採用状態に従う。

## 文書一覧と格納場所

| 文書 | 用途 |
|---|---|
| [ルートREADME](../README.md) | プロジェクト概要と現在の実装状況 |
| [CONTRIBUTING](../CONTRIBUTING.md) | Issue・Pull Requestによる参加と設計判断の扱い |
| [AGENTS.md](../AGENTS.md) | Codexなどの開発エージェントが守る着手前・完了時のルール |
| [単一配布用の引継ぎ書](NTK-Core-v0.1-Handoff-ja.md) | 以下のDocs・ADRを一つに収録したスナップショット |
| [customer-guide.md](customer-guide.md) | 主要Docs。対象コミットのCore・実機能・契約・利用を図解 |
| [customer-guide.sources.json](customer-guide.sources.json) | 対象版/状態と本文レビュー済み入力のハッシュ。更新漏れ検知 |
| [customer-guide-authoring.md](customer-guide-authoring.md) | 同じ原稿からPDF・HTMLを再生成し、表示と同期を確認する手順 |
| [validation/customer-guide.md](validation/customer-guide.md) | 顧客資料の契約照合・PDF表示・実行例・同期の検証範囲 |
| [validation/windows-shutdown.md](validation/windows-shutdown.md) | #94のWindows終了時エラーの原因・内部修正・制御再現・回帰 |
| [validation/v1.18-memory-derived-evidence.md](validation/v1.18-memory-derived-evidence.md) | B18-02のCognition/Sleep履歴・失効原本・LOCAL/PROCESS配置の統合確認 |
| [getting-started.md](getting-started.md) | v1.8.0の通常導入・checksum・版とimport元・最初の実行 |
| [tutorials.md](tutorials.md) | 16実行例の目的・コマンド・期待結果・終了・保存物 |
| [troubleshooting.md](troubleshooting.md) | 症状別の確認・対処・回復確認と報告方法 |
| [validation/docs-onboarding.md](validation/docs-onboarding.md) | D01〜D04・D09の検証結果、対象版、確認範囲 |
| [validation/docs-current.md](validation/docs-current.md) | v1.3候補までの実装・資料・公開状態の点検、訂正箇所と確認範囲 |
| [sleep.md](sleep.md) | v1.9の統合根拠/忘却・夢・人格修正案と保存 |
| [sleep-activity.md](sleep-activity.md) | 睡眠活動・人格案適用・結果照合 |
| [voice.md](voice.md) | 音声導入・同意・契約・保持/削除 |
| [validation/v1.10.md](validation/v1.10.md) | B10の試験と未検証範囲 |
| [validation/v1.18-memory-search.md](validation/v1.18-memory-search.md) | B18-01固定評価データ・出典付き検索・PR/push CI結果と未完了範囲 |
| [validation/v1.18-memory-lifecycle.md](validation/v1.18-memory-lifecycle.md) | B18-02 Memory原本の明示改訂・論理忘却・照会の検証 |
| [validation/v1.18-memory-derived-evidence.md](validation/v1.18-memory-derived-evidence.md) | B18-02 Cognition/Sleepの保存済み根拠状態・再起動・4配置の検証 |
| [validation/v1.18-adapter-release-index.md](validation/v1.18-adapter-release-index.md) | B18-04公開Release索引・互換候補・サイズ境界の検証 |
| [validation/v1.18-adapter-update-application.md](validation/v1.18-adapter-update-application.md) | B18-05次回起動への更新適用・成功ロック・明示回復の検証 |
| [validation/v1.18-official-web-zip.md](validation/v1.18-official-web-zip.md) | B18-06公式Web個別ZIP・origin制限・Document併用の検証 |
| [validation/v1.18-official-text-zip.md](validation/v1.18-official-text-zip.md) | B18-07公式Text Interaction個別ZIP・明示学習/訂正・Web併用の検証 |
| [validation/v1.18-resident-continuity.md](validation/v1.18-resident-continuity.md) | B18-03 Windows常駐の24時間連続計測条件・実行記録・受入範囲 |
| [validation/v1.19-input-candidate-zip.md](validation/v1.19-input-candidate-zip.md) | B19-01公式Input Candidate ZIP、互換性、既存台帳・Memory連携のローカル確認 |
| [validation/v1.19-discord-voice-zip.md](validation/v1.19-discord-voice-zip.md) | B19-02公式Discord Voice ZIP、外部依存、bridge/ASR・除外・配布回帰のローカル確認 |
| [validation/v1.14.md](validation/v1.14.md) | B14-01〜03の統合候補・配布・CI・顧客資料の確認状況 |
| [validation/v1.17-resident-control-sharing.md](validation/v1.17-resident-control-sharing.md) | Windows常駐JSONの共有拒否、有限再試行、CI再発の検証記録 |
| [validation/v1.9.md](validation/v1.9.md) | B09の確認状況 |
| [persona-agency.md](persona-agency.md) | v1.8の人格特性と活動選択・保存互換・再評価 |
| [validation/v1.8.md](validation/v1.8.md) | B08の確認状況 |
| [persona.md](persona.md) | v1.7候補の人格特性・外部差分・原子的保存/履歴 |
| [validation/v1.7.md](validation/v1.7.md) | B07の局所/統合・回帰/配布/CI/主要Docsの確認状況 |
| [agency-execution.md](agency-execution.md) | v1.6候補の明示有効化・観測・活動循環・Core適用・停止 |
| [agency.md](agency.md) | v1.5の判断・根拠・決定保存/照会 |
| [interaction.md](interaction.md) | v1.4候補の対話/Web・訂正、契約・移行・CLI |
| [validation/v1.4.md](validation/v1.4.md) | B04の実装受入、回帰・配布・CI・資料確認 |
| [implementation-progress.md](implementation-progress.md) | R37のv1.10までの残作業と証拠 |
| [cognition.md](cognition.md) | 開発候補v1.3の初期学習・根拠・運用・能力の限界 |
| [validation/v1.3.md](validation/v1.3.md) | B03のモデル/Memory連携・回帰・配布・CI結果 |
| [document.md](document.md) | v1.2の文書取込・Memory連携・上限と失敗時動作 |
| [validation/v1.2.md](validation/v1.2.md) | B02の実装・回帰・配布・公開後確認の参照先 |
| [memory.md](memory.md) | v1.1の保存/取得・出典・運用・実行例 |
| [validation/v1.1.md](validation/v1.1.md) | B01の実装・回帰・配布・CI結果 |
| [vision.md](vision.md) | 人工人格Nymphの最終ビジョン・研究方針・長期評価領域 |
| [architecture.md](architecture.md) | Coreの責務、境界、フォルダ構成、未決事項 |
| [runtime.md](runtime.md) | v0.2の実装済みRuntime・Contractsの使い方と制約 |
| [registry.md](registry.md) | v0.3のRegistry・ModuleGroup契約、着脱・依存管理の境界 |
| [connections.md](connections.md) | v0.4の接続API、操作・中断・ヘルス・保存の使い方と制約 |
| [task-manager.md](task-manager.md) | v0.5基本操作・v0.6変更要求・中断再開・優先度・履歴の契約 |
| [hybrid.md](hybrid.md) | v0.7の配置・CoreClient・直接通信・ストリーム・遠隔活動と制約 |
| [validation/v0.7.md](validation/v0.7.md) | A07・回帰・配布・CIの検証記録 |
| [validation/v0.8.md](validation/v0.8.md) | A08・統合障害・競合・保存・負荷・配布の検証記録 |
| [core-api.md](core-api.md) | 実装済み公開入口の入力・結果・失敗・所有と配置差 |
| [api-reference.md](api-reference.md) | v1.0のCore 15件・Contracts 98件の生成API一覧 |
| [module-contracts.md](module-contracts.md) | v1.0で確立し現行でも維持する6区分の共通接続契約 |
| [migration-v1.md](migration-v1.md) | v0.9からv1.0への移行差分 |
| [validation/v1.0.md](validation/v1.0.md) | B00の契約・回帰・配布・公開後確認の参照先 |
| [validation/core-coverage.md](validation/core-coverage.md) | 採用64項目と製品テストへの証拠参照。Windows専用回帰の実行／skipは結果記録を参照 |
| [validation/v0.9.md](validation/v0.9.md) | A09の完成監査・通常配布・公開前後の判定 |
| [ADR索引](adr/README.md) | 判断履歴と採用状態 |
| [ADR 0022](adr/0022-v0.7-v0.9-hybrid-and-completion.md) | v0.9までの64項目の採用記録と受入ID対応。v0.7の具体化は0023 |
| [roadmap.md](roadmap.md) | 各段階の着手条件、作業、成果物、完了条件 |
| [acceptance.md](acceptance.md) | バージョン別の検証シナリオと結果の記録方法 |
| [validation/v0.2.md](validation/v0.2.md) | v0.2の受入結果、環境・再現手順、制約 |
| [validation/v0.3.md](validation/v0.3.md) | v0.3のA03、回帰・配布検証、後続へ残す範囲 |
| [validation/v0.4.md](validation/v0.4.md) | v0.4のA04、ダミーと実ファイルの検証、配布・性能と制約 |
| [validation/v0.5.md](validation/v0.5.md) | v0.5のA05要件別の証拠・制約と公開後確認の参照先 |
| [validation/v0.6.md](validation/v0.6.md) | v0.6のA06・変更と中断再開の証拠・制約・公開確認 |
| [development.md](development.md) | Git、環境構築、日常開発、文書更新 |
| [issue-workflow.md](issue-workflow.md) | マイルストーン・親子Issueによるコード変更の前提と登録済み課題 |
| [release.md](release.md) | 公開前の判断欄、GitHub公開、タグ・リリースの手順 |
| [LICENSE](../LICENSE) | 自作コード・Contracts・設計文書に適用するApache-2.0の公式本文 |

## 根拠と確認範囲

| 根拠ID | 資料 | 確認できる範囲 |
|---|---|---|
| R1 | 会話「構想整理」の提示プレビュー。会話ID `6afe67b5-b89c-83ec-af64-a9eb8bc285d6` | ユーザーのPC状況取得Adapterへの言及、リポジトリに関する質問、引継ぎ資料の依頼。アシスタントの本文は参照記号のみで、会話全文は未取得 |
| R2 | 本チャットの最初の引継ぎ依頼 | 確定方針、通信経路の採用履歴、Coreだけの初期実装とダミー検証、統合リポジトリ名の明示 |
| R3 | 本チャットの追加依頼と実装指定された計画 | 公開準備とGitの用意、V0.1＝GitHub公開、V0.9＝Core機能完成、Docs・ADRの配置、段階別ロードマップの作成 |
| R4 | 本チャットで提示された「NTK Coreロードマップの整合性レビュー」 | 意思決定と実行管理の境界の再確認、通信経路の解釈、時間・優先度・活動変更・Subsystem独立性の明確化案。個々の機能の実装採用は未確定 |
| R5 | 本チャットの「Codex編集依頼書：NTK v1.0.0以降の開発ロードマップ案」 | v1.0.0の接続契約整備という目標と既存方針の維持、v1.1.0〜v1.10.0の推奨配分、暫定名称、研究方針・責務境界、リリース運用案の明示 |
| R6 | 本チャットの配布方針の採用・資料反映指示 | 単一リポジトリでCoreとContractsを一つの配布パッケージから始め、Subsystem・Adapterは必要に応じて分割する方針を明示的に採用 |
| R7 | 添付「Project Vision — 人工人格Nymphの最終到達目標」と反映指示 | 添付本文全16節とVision Statementを確認。最終ビジョンは同内容に沿う。完成像・研究方針として扱い、各能力を確定した実装要件へ一括追加しない |
| R8 | 本チャットのApache-2.0採用・資料反映指示 | 自作コード・Contracts・設計文書へのApache-2.0適用、LICENSE追加、README・ADR・公開準備資料・引継ぎ書への反映を明示的に指示 |
| R9 | 本チャットの個人アカウントでのpublic公開指示 | `Tao-pyth/nymph-toolkit` を資料中心にpublic公開し、簡潔な参加方針とv0.1.0タグ・リリースを整える方針を採用 |
| R10 | 本チャットのコード変更に先立つ課題管理の指示 | バージョン別マイルストーン、親Issue、対応単位の子Issue登録の順に整備してから対応することを、コード変更の前提として採用 |
| R11 | 本チャットの「v0.2までの作業」指示 | 登録済みのv0.2課題を設計判断・環境構築・実装・受入・公開の順に進める実施指示。具体的な実装判断はADR 0014へ記録し、過去に確定済みだった仕様と区別する |
| R12 | 本チャットの「直接通信の緩和は採用ください」という指示 | Coreが管理・許可した接続で直接通信を認める既存の緩和案を採用。許可対象・API・解除時の動作などの詳細は今回の指示では未決 |
| R13 | 本チャットの「v 0.3まで進行してください」という実施指示 | 登録済みのv0.3課題を設計・実装・受入・公開まで進める。具体的な実装判断はADR 0016へ記録し、過去の確定事項と区別する |
| R14 | 本チャットの接続選定・保存・継続利用・ヘルスチェック方針と固定範囲の補足回答 | 機能要求をCoreへ照会し、条件による候補選定と利用情報保存を行う。確立後の利用ごとの再審査を省き、起動時・ヘルスチェック時に存在とバージョンを確認して失効を扱う。稼働中の初回追加は認め、確定済み接続先は変更しない。連携エラーは処理を中断してヘルスチェックを申請する |
| R15 | 本チャットの接続管理に関する一問一答、途中の訂正、資料反映と計画実施の指示 | 要求側による候補選定、属性・稼働状況、契約互換性、接続の永続化、協調的中断と期限付き待機、ヘルス申請の個別処理、履歴保存・Core内蔵の救命措置を具体化。Coreへの選定関数渡しは訂正済み。前の計画のAPI・保存形式・バッファ数値等は採用済み回答と区別 |
| R16 | 本チャットのv0.4着手指示と、接続先固定単位・バッファ受付方針への回答 | v0.4の設計・実装・検証へ着手する。要求元＋契約ID・版につき1接続、バッファ上限なしで新規受付継続を明示採用。保存失敗時の受付停止は維持。具体的な実装判断はADR 0019へ記録し、R15時点の未採用案との違いを明示する |
| R17 | 本チャットのv0.5実施指示と、時間到達・再起動・過去時刻・終了指示への回答 | 時間到達時は通知して継続し、Nymphが判断する。再起動時は履歴を返してNymphが再登録・再開を決める。過去時刻は開始せず返し、終了要求は実行側の安全な区切りを待つ。API等の実装判断はADR 0020へ区別して記録 |
| R18 | 本チャットの「①の全てを決定する」、続く一問一答、最後の「よい　全体想定回答で決め打ちして良い」 | 全4項目の範囲採用と、開始時刻・期間・通知・安全な中断再開・計時・優先度の個別回答をADR 0021 D1・D2へ記録。残事項の判断委任を受け、D3〜D10をCodexの設計判断として採用。設計の採用を製品コード・受入・公開の完了と扱わない |
| R19 | 本チャットのv0.9までの一問一答、確認事項1〜64の一覧、「19〜64はすべて推奨設定で採用してください。決定済みの1〜18と合わせて、ADR・ロードマップ・受入基準・引継ぎ書に反映してください。」 | 1〜18は個別回答、19〜64は推奨案から明示一括採用。ADR 0022で番号と採用内容を維持し、v0.7〜v0.9の配置・IPC・ストリーム・活動管理・保存・受入・完成条件を記録。今回の設計反映は製品実装・受入合格・公開を意味しない |
| R20 | 本チャットの資料GitHub反映・v0.7実装指示 | 資料をmainへ反映し、#61〜#68を子Issueとして先に登録。ADR 0022に沿って実装・検証し、詳細判断は0023へ記録。R20の範囲は新規Release作成を含めない |
| R21 | 本チャットのPR #69レビュー・マージ・v0.7.0公開指示 | 問題解消後のマージと公開をユーザーが明示承認。コード変更前に修正#70・公開#71を親#7・v0.7.0の子Issueとして登録。採用済み64項目と既存公開物は維持 |
| R22 | 本チャットのv0.8統合・障害・負荷検証の実施指示 | 親#8配下へ対応単位の子Issueを先に登録し、ADR 0022・A08に従って実装・検証。#72〜#77を先行登録し、再現した不具合#78・#80を各製品修正前に追加。詳細試験条件はADR 0024。新規ReleaseとA09判定を含めない |
| R23 | 本チャットのPR #79レビュー・マージ・v0.8.0公開指示 | 問題がなければマージと公開まで進める明示指示。公開#81を親#8・v0.8.0配下へ先に登録し、公開状態の文書・生成ヘッダー、最終検証・タグ・Release・匿名取得を追跡。R22の非公開範囲は当時の履歴として維持 |
| R24 | 本チャットのv0.9実装・検証・資料整備の指示 | 親#9配下へ子#82〜#85をコード変更前に登録。ADR 0022とA09を根拠に64項目・公開API・通常配布を照合。実施の具体化はADR 0025。公開後判定は別工程 |
| R25 | 本チャットのPR #86レビュー・マージ・v0.9.0公開・親#9とマイルストーン完了の指示 | 公開#88を先に登録し、レビューで再現した停止競合の修正#89も変更前に登録。最終CI・マージ・タグ・Release・4添付の匿名取得でA09-04を確認後、親#9とマイルストーンを完了する |
| R26 | Docs充実の要件整理と「まずD01〜D04を整備し、D09に従って引継ぎ書の同期と検証まで」の実施指示 | v0.9.0の利用導線・通常導入・6実行例・トラブルシューティングを整える。生成ツール変更前にv1.0.0準備の親#90・子#91/#92を同じマイルストーンへ登録。製品仕様・API・版は維持し、D05〜D08の全面整備と新規公開は含めない |
| R27 | 顧客向けに現時点の契約・利用を図示する依頼と、読者は導入担当者・開発担当者の両方という回答 | 現行v0.9.0の本文・API付録、PDF/HTML、生成手順と検証・同期を追加。生成変更前に親#90・子#95/#96を同じマイルストーンへ登録。新しい製品仕様の採用は行わない |
| R28 | 既知課題#94のWindows／Python 3.15終了時エラーの原因調査・修正・再現・回帰指示 | 親#10・v1.0.0配下の#94へ範囲・完了条件・内部修正判断をコード変更前に記録。公開API・採用64項目・版・公開物を維持し、未リリースの修正と検証を記録する |

初稿作成時の環境では `read_thread` が利用できず、元会話全文との照合は未実施である。確定事項の記述はR2・R3の明示指示を根拠にし、R4で責務境界の説明と判断対象を補う。R4のレビュー本文が述べる過去の経緯と、元会話の直接確認は確認範囲を区別する。既存稿だけにある断定は根拠として採用しない。原文確認後に追加する場合は、発言と採用状況を照合してからADRへ記録する。

R31の根拠は本書末尾のv1.1実施記録に記す。

R5は今回の明示的な編集根拠として扱う。v1.0.0で接続契約を大きく形作る目標は確定事項として追加する。契約詳細、Subsystem・Adapterの正式名称・実装順序・機能配分、奇数・偶数マイナーとパッチの運用は提案・要決定として記録する。R5が指定した研究方針と責務境界を各提案の前提にする。

R6の配布方針はADR 0009で採用として記録する。前段で提示されたフォルダ構成案のうち、将来の個別パッケージ名や分割対象、Capability照合の担当などは引き続き具体化する事項として扱う。

R7の最終ビジョンはvisionに収録し、ADR 0010で長期ビジョンとして採用する。元の本文にある具体的な構想は長期目標として位置付け、現行バージョンへの割当や受入条件は後続判断へ残す。本文には現在の通信方針、ロードマップの採用状態、公開準備の状態を補って既存資料と整合させる。

R8によりApache-2.0を採用し、ADR 0011に適用範囲を記録する。R7反映時点では未決だったライセンス選定は解消済みである。第三者成果物と個体データの条件、公開先・公開範囲の判断は別途扱う。

R9により公開先を個人アカウント `Tao-pyth`、公開範囲をpublicへ確定し、ADR 0012へ記録する。公開の判断と作業の完了は区別し、実際の状態はreleaseで管理する。

R10の着手前ルールはADR 0013へ採用として記録する。既存の各段階をマイルストーンと親Issueへ展開し、コード変更は対応単位の子Issueを登録してから行う。課題への登録を仕様採用と混同しない。

R11に伴うv0.2のPython・配布・Runtimeの実装判断はADR 0014に記録する。残りのバージョンの機能配分案や通信緩和案を採用する指示ではない。

R12による後続判断で直接通信の緩和を採用し、ADR 0015へ記録する。ADR 0003のCore経由のみという旧判断は履歴として保持する。Coreが管理・許可した経路での直接通信とCore経由の通信を認め、具体的な許可範囲・接続契約は実装前に判断する。採用判断と通信機能の実装状況を区別する。

R13に伴うv0.3の登録・依存・着脱・Runtime連携の判断はADR 0016に記録する。v0.4以降の通信契約・活動管理・IPCや本番Subsystem・Adapterを先行採用する指示とは扱わない。

R14の接続管理方針は[ADR 0017](adr/0017-connection-binding-and-health.md)へ採用として記録した。この時点で未決だった選定担当、永続化、互換性、ヘルスチェック・中断の範囲は、後続のR15・ADR 0018で具体化する。前のアシスタント回答にある毎回の許可証検証は未採用の提案であり、必須要件にしない。方針の採用とConnectionsの実装を区別する。

R14追補として、失効はエラー回避を目的とし、「参照して欲しくないのに参照する」状況を想定しないというユーザーの説明を記録する。ADR 0017・受入案にあった利用停止の検討を、協調する機能間の記録・通知・処理の整合へ明確化し、強制的な参照遮断を実装要件にしない。

R15の最終回答は[ADR 0018](adr/0018-connection-selection-health-and-recovery.md)のD1〜D7へ記録する。候補選定の途中回答より後の訂正を優先し、Coreに条件関数を渡す案は採用しない。容量不足への即時応答とヘルス確認中の期限付き待機、元の失敗処理とその後の新規要求、接続設定と現在の稼働状態の復元を区別する。履歴の退避はCoreの運用上の救命措置であり、Nymphの個体データの複製・移植を採用したものではない。

資料作成者が提示したJSON/JSON Lines、接続の識別キー、初回要求の競合規則、バッファ件数・書込間隔等は0018の実装提案として分離する。具体的な公開API・設定値等は未決。R15への回答と資料反映指示の確認範囲を根拠とし、取得していない元会話の全文を照合済みとは扱わない。

## 状態の読み方

R16のv0.4作業は[ADR 0019](adr/0019-v0.4-connections.md)で段階的に具体化する。#37〜#44を親Issue #4・v0.4.0配下へ先に登録した。API・保存等の実装判断は採用した節と未決の節を分け、方針・実装・受入・公開をそれぞれ記録する。

R17のv0.5作業は[ADR 0020](adr/0020-v0.5-task-manager.md)へ記録する。#45〜#51を親Issue #5・v0.5.0配下へコード変更前に登録した。D1〜D4はユーザー回答、D5〜D8は今回の実装判断である。最初の期間起点の選択肢を採用したことにしない。再起動時の自動再実行を追加せず、履歴をNymphへ渡す。実装の進捗とA05全体の完了は[検証記録](validation/v0.5.md)で分けて扱う。

| 表記 | 扱い |
|---|---|
| 確定・採用 | R2・R3の設計・開発目標、R5のv1.0.0目標、R6の配布方針、R8のApache-2.0、R9の公開・参加方針、R10のコード変更前の課題登録、R12の直接通信、R14・R15の接続管理等、明示的に決めた事項 |
| 方向性確定 | 技術の方向が採用済み。具体的なAPI・内部方式は要設計 |
| 提案 | 実装順、検証方法、責務の詳細整理などの案 |
| 要決定 | 対象の実装や公開に先立ち、判断を記録する事項 |
| 長期ビジョン | R7で示された最終到達目標・研究方針。具体的な実装要件・時期・合格基準は段階ごとに判断する |
| 初期スコープ外 | 今回計画するCore初期開発の対象から除く事項 |

計画の整備を依頼されたことと、計画内の製品仕様案が採用されたことは、それぞれ状態を記録する。v0.2はR11・ADR 0014、v0.3はR13・ADR 0016、v0.4はR16・ADR 0019で具体化した。v0.5はR17・ADR 0020で採用範囲を具体化した。後続の未決部分を実装仕様として扱わない。v0.6はR18・ADR 0021で範囲・詳細契約・受入条件を設計採用した。D1・D2の個別回答とD3〜D10の委任に基づく判断、実装の完了と最終受入・公開を区別し、[v0.6受入記録](validation/v0.6.md)に証拠を残す。v0.7〜v0.8への機能配分はR18時点では提案であり、R19・ADR 0022で開発計画として採用した。

R4で列挙された時間・優先度の変更、中断・再開、取消・終了は採否を判断する対象として追記する。Subsystemの機能的依存と独立性の整理案のうち、v0.3の採用範囲はR13・ADR 0016で具体化した。Coreが扱う機械的な実行順序と、Nymphが決める活動の価値・優先度の境界を明示し、優先度機能とその作用、任意実行枠はR18・ADR 0021で設計採用した。過去の採否検討と、その後の採用判断を区別する。

既存のV0.1〜V0.9という表記はv0.1.0〜v0.9.0の節目を指す。v1.xの名称・配分の変更時には、roadmap、architecture、関連ADR、acceptance、releaseと単一配布用引継ぎ書を照合する。

## R27による顧客向け契約・利用ガイド

顧客向けに現時点の契約・利用を図示した資料を作成する依頼と、主な読者を「導入担当者と開発担当者の両方」とする回答をR27として記録する。本文・設定・運用の説明と開発者向け付録を一つにまとめ、Markdown原稿から配布用PDF・HTMLを作成する。対象は公開v0.9.0で、v1.0以降の提案や製品仕様の採用状態を変更しない。

親#90の範囲を拡張し、本文・図解を[#95](https://github.com/Tao-pyth/nymph-toolkit/issues/95)、任意の生成ツール・引継ぎ書同期・検証を[#96](https://github.com/Tao-pyth/nymph-toolkit/issues/96)で管理する。コード変更前にGitHubの親子関係とv1.0.0マイルストーンへの所属を確認した。R26で先送りした契約・運用説明のうち、今回求められた顧客資料の範囲を追加する。新規ADRや新規Releaseは作らず、結果は[顧客資料の検証記録](validation/customer-guide.md)へ記載する。

## R26による利用者向けDocs整備

2026年11月22日の指示により、D01は現状と目的別の入口、D02は公開wheelの通常導入、D03は既存6例の解説、D04は問題切り分け、D09は同期・検証として実施する。親[#90](https://github.com/Tao-pyth/nymph-toolkit/issues/90)、文書子[#91](https://github.com/Tao-pyth/nymph-toolkit/issues/91)、生成・検証子[#92](https://github.com/Tao-pyth/nymph-toolkit/issues/92)を既存v1.0.0マイルストーンに置く。これは次段階の準備作業の管理先であり、ガイド対象は公開済みv0.9.0である。製品仕様の新たな採用はなく、新規ADRは作らない。

実行例は公開版のまま使い、ガイドとソースの一致を確認する。結果と未実施範囲は[文書整備の検証記録](validation/docs-onboarding.md)へ分離する。v0.9.0の公開は完了しており、以下のR24・R25の経過を現在の公開待ちという意味に読み替えない。

## R24によるv0.9の完成確認

2026年11月22日の実施指示をR24として記録する。#82〜#85を親#9・v0.9.0のsub-issueとして先に登録した。[ADR 0025](adr/0025-v0.9-core-completion.md)で完成監査と配布前判定を具体化し、64項目と既存受入の証拠、APIの意味と生成一覧、通常配布物の再現を整える。v0.8.0は公開済み。v0.9の実装・受入結果は[検証記録](validation/v0.9.md)へ分離し、A09-04の公開後照合を完了前に合格としない。

## R23によるv0.8.0レビュー・公開

2026年11月22日の「PR #79をレビューし、問題がなければマージしてv0.8.0の公開まで進めてください。」をR23として記録する。公開子Issue [#81](https://github.com/Tao-pyth/nymph-toolkit/issues/81)を親#8・同じマイルストーンへ登録し、生成ヘッダー変更前に親子関係を確認した。RPC・保持・送信境界・統合試験・測定記録・配布をレビューし、製品コードに追加の修正を必要とする問題は見つからなかった。最終CI・マージ・タグ・4添付・公開後の匿名取得を追跡し、[release](release.md)と[v0.8検証記録](validation/v0.8.md)へ対応を記載する。公開済みタグ・添付と採用済み64項目を維持する。

## R22によるv0.8の統合検証

2026年11月22日のv0.8実施指示をR22として記録する。親#8・マイルストーンv0.8.0へ子#72〜#77をコード変更前に登録し、[ADR 0024](adr/0024-v0.8-integration-validation.md)で試験条件を具体化する。統合・障害・競合・保存・測定・30分の継続負荷・8環境CI・通常配布を検証し、結果は[v0.8検証記録](validation/v0.8.md)へ分離する。実施開始と受入合格・マージ・公開は区別する。新規Release作成とA09判定を含めない。

## R21によるレビューとv0.7.0公開

R21は2026年11月21日の「PR #69をレビューし、問題がなければマージしてv0.7.0の公開まで進めてください。」である。レビューで見つかった境界不具合を子Issue #70で修正・検証し、#71で最終CI・マージ・タグ・Release・添付・匿名取得を追跡する。両Issueはコード変更と生成ヘッダー更新の前に、親#7と同じマイルストーンへ登録しGitHubの親子関係を確認した。公開を含めないR20時点の範囲は履歴として残し、今回の明示指示を現在の実施根拠とする。A08・A09やv1.xの追加採用は行わない。

## R20によるv0.7の実施

R20は2026年11月21日の「今回の資料変更をGitHubへ反映し、v0.7の実装を進めてください。着手前に対応単位の子Issueを登録し、ADR 0022に沿って実装・検証してください。」である。資料コミットc3f0868をGitHub mainへ反映し、親#7・マイルストーンv0.7.0配下に#61〜#68を登録してから着手した。具体的なAPI・通信・プロセス・ストリーム・遠隔活動は[ADR 0023](adr/0023-v0.7-implementation-contracts.md)へ実装判断として記録する。R19の採用済み64項目を再決定せず、新規Release作成とは区別する。

## R19によるv0.9までの採用

2026年11月21日のR19を[ADR 0022](adr/0022-v0.7-v0.9-hybrid-and-completion.md)に記録する。1〜18の個別回答と19〜64の明示一括採用を区別し、全64項目をA07〜A09へ対応付ける。v0.7〜v0.8の機能配分はこの後続判断で開発計画として採用し、理由を記録した再配分を認める。前節の提案・未決という記述はR18以前の判断範囲を示す。v1.xの名称・順序・配分案は今回採用しない。

設計子Issue [#60](https://github.com/Tao-pyth/nymph-toolkit/issues/60)を親#7・マイルストーンv0.7.0配下へ登録し、引継ぎ書生成ヘッダー変更前にGitHubの親子関係を確認した。API名・型・フレーム・具体的設定値などの実装詳細は後続の対応単位で記録し、採用済みの64項目を再質問しない。これはR19時点の状態である。R20によるv0.7の実装・A07確認は[検証記録](validation/v0.7.md)で追跡し、A08は後続R22で実施し、[v0.8検証記録](validation/v0.8.md)で追跡する。A09は後続R24・ADR 0025で実施し、現在の判定は[検証記録](validation/v0.9.md)へ分離する。

## 文書の更新

顧客向けMarkdown・PDF・HTMLも主要Docsとし、実装・契約・利用・制約を変えるPRで同時に更新する。check_customer_docs.pyの確認証跡、Customer Docs CI、全ページの表示確認を[更新手順](customer-guide-authoring.md)に従って完了する。判断履歴は個別ADR、実装状況はルートREADME、実装手順と検証条件は各Docsで管理する。矛盾を見つけた場合は根拠表と後続の採用記録を確認し、関係する文書を同じ変更で整合させる。

単一配布用の引継ぎ書は、ルートREADME、CONTRIBUTING、AGENTS、本書、customer-guide、customer-guide-authoring、getting-started、tutorials、troubleshooting、vision、architecture、runtime、registry、connections、task-manager、hybrid、core-api、api-reference、module-contracts、migration-v1、ADR索引と各ADR、roadmap、acceptance、validation配下の記録、development、issue-workflow、release、CHANGELOG、LICENSEの順に全文を収録する。再作成時はMarkdown文書の見出しを一段下げ、ローカルリンクを表示名とリポジトリ直下からのパス表記へ展開する。LICENSEは原文を変更せずtextコードブロックに収録する。収録元のファイル名を各章に付ける。

Python 3.12以上で `python tools/build_handoff.py` を実行して再生成し、`python tools/check_docs.py` で本文一致・ローカルリンク・文字コード・改行・LICENSEを確認する。[再生成ツール](../tools/build_handoff.py)と[文書確認ツール](../tools/check_docs.py)はCIでも使用する。

新しいトップレベルDocsを追加する場合は、`sources()`の収録一覧も更新する。そのツール変更には着手前の親子Issue登録が必要である。APIの説明は`python tools/check_api.py`、採用64項目と証拠参照は`python tools/check_completion.py`でも照合する。コマンド・期待出力を変える場合は実行例と照らし合わせ、使用版・OS・結果・未検証範囲を記録する。外部URLの到達性とMarkdownの画面表示は`check_docs.py`の検査対象には含まれない。

リポジトリ内の引継ぎ書は最新の資料へ同期し、公開済みReleaseの添付とタグはその時点のスナップショットとして保持する。v0.1.0以降の更新内容はCHANGELOGの未リリース欄で区別する。

## R29のv1.0 Core接続契約

親#10と既存ADRを確認し未決・受入を整理して設計・実装・検証・資料整備を行う指示、および「必要な破壊的API整理も今回に含める」という回答を根拠とする。子#98〜#102をコード変更前に登録し、同じv1.0.0マイルストーンと実親子関係を確認した。公開型・補助・安定対象・B00は[ADR 0026](adr/0026-v1.0-core-connection-contracts.md)のCodex実装判断。過去会話で個別採用された仕様とは区別する。[6契約](module-contracts.md)・[移行](migration-v1.md)・[結果](validation/v1.0.md)を全文収録する。

## R30のv1.0レビュー・公開

ユーザーのPR #103レビュー、問題解消後のマージ・v1.0.0公開、公開後確認と対応済み子/親#10/マイルストーン終了の指示を根拠とする。公開子#104を同じマイルストーン・実親子関係へ登録し、引継ぎ書ヘッダー更新前に範囲・完了条件を記録した。R29の「PRまで」という範囲を今回の公開まで拡張する。採用64項目とADR 0026の契約は変更しない。公開後の最終証拠は#104・Releaseへ記録し、公開済みタグ/添付は差し替えない。

## R31のv1.1 Memory開発

ユーザーの「v1.1.0のMemory Subsystem開発、親Issue・ADR確認、初期スコープ/未決/受入整理、コード変更前の子Issue登録、設計・実装・検証・資料整備」という明示指示を根拠とする。子#105〜#108を親#11・マイルストーン11へ実親子関係付きで先行登録した。ADR 0027の具体的API・SQLite・上限等は今回のCodex実装判断であり、過去の会話で個別採用された仕様とは区別する。未決だったMemoryの最小範囲を具体化し、残りのSubsystem/Adapter案・長期ビジョンとCoreの安定契約は維持する。レビュー用PRまでを今回の範囲とし、タグ/Release・公開後確認は別段階とする。

## R32のv1.1レビュー・公開

PR #109のレビュー、問題がなければマージ・v1.1.0公開、公開後確認、対応済み子#105〜#108と親#11・マイルストーン終了という明示指示を根拠とする。子[#110](https://github.com/Tao-pyth/nymph-toolkit/issues/110)を同じマイルストーン・実親子関係へ先に登録し、公開用資料・生成ヘッダー・最終CI・公開後取得を追跡する。R31のPRまでという範囲を公開まで拡張する。契約や延期事項の新たな採用はなく、最終SHA・公開後結果は#110・Releaseへ記録する。

## R33：v1.2 Document Adapter

本チャットのv1.2.0開発・Memory連携・設計/実装/検証/資料整備指示をR33とする。親#12・子#112〜#115をコード変更前に登録し、実親子関係と同じマイルストーンを確認した。[ADR 0028](adr/0028-v1.2-document-adapter.md)のAPI・形式・具体値は今回の指示を具体化するCodexの実装判断で、過去に個別採用された仕様とは区別する。

[Document利用ガイド](document.md)で設定・取込・失敗/取消と図解、[B02結果](validation/v1.2.md)で検証を追う。公開済みv1.1の導入/8例と区別し、開発候補には9番目のDocument例を追加する。新規Release・公開後確認・親/マイルストーン終了を含めない。引継ぎ書へ新規Docs/ADR/検証記録を収録する。

## R34：v1.2レビュー・公開

PR #116のレビュー、問題解消後のマージ・v1.2.0公開、公開後確認と子#112〜#115・親#12・マイルストーン終了という明示指示を根拠とする。公開子[#117](https://github.com/Tao-pyth/nymph-toolkit/issues/117)とレビュー修正子[#118](https://github.com/Tao-pyth/nymph-toolkit/issues/118)をコード/生成ヘッダー変更前に同じマイルストーン・実親子関係へ登録した。R33のPRまでという範囲を公開まで拡張する。結果不明保持の修正はADR 0028へ追記し、最終SHA・CI・公開後結果は#117へ記録する。過去のタグ・Release添付を変更しない。

## R35：v1.3 Cognition開発

Cognition開発・親/ADR確認・未決/初期スコープ/受入整理・子Issue先行登録・Memory連携の設計/実装/検証/資料整備というユーザーの指示を根拠とする。親#13とマイルストーンv1.3.0を確認し、子#119〜#122をコード変更前に実親子関係付きで登録した。着手時はCodexの初期実装判断として具体化したが、2026年11月23日の補足回答で「区切り・概念ラベル付きの学習例から始める」をユーザーが明示採用した。[ADR 0029](adr/0029-v1.3-cognition-learning.md)に履歴を残し、アルゴリズム・API・具体値の個別承認とは区別する。

入力の区切り/ラベル付き推奨案を提示し、回答がない時点ではその前提で進める旨を明示した。[Cognitionガイド](cognition.md)と[B03検証記録](validation/v1.3.md)で、能力の限界・未採用事項・実装と確認済み結果を追う。開発候補1.3.0・10番目の例と、公開v1.2の導入/9例を区別し、今回の範囲はレビュー用PRまでとする。

## R36：顧客資料を主要Docsとして同期

ユーザーが顧客向けMarkdown・PDF・HTMLも主要Docsとし、常に最新版と同様にすることを明示指示した。[ADR 0030](adr/0030-customer-docs-as-primary.md)で採用し、R27の任意生成・v0.9固定の運用を更新する。親#13・v1.3.0に文書#124・生成/CI#125をコード変更前に登録した。最新とは対象ブランチ/コミットの実装であり、公開候補を公開済みと扱わず、過去のタグ/Release添付を置換しない。本文・図・全形式を同期し、ハッシュ検査に加えて内容・表示をレビューする。

## R37：v1.10までの段階的な実装・検証

v1.10全体の目標を維持し、最初のv1.4を親#14・子#126〜#130とADR 0031で具体化した。基点は未マージPR #123。具体API・数値をユーザーが個別承認したとは扱わず、実装前のCodex判断として記録する。実装受入・主要Docs・レビュー用候補とマージ/公開を区別する。[進捗](implementation-progress.md)・[B04](validation/v1.4.md)を参照する。

v1.5は親#15・子#132〜#136を先行登録し、[ADR 0032](adr/0032-v1.5-agency-decisions.md)で具体化した。[Agencyガイド](agency.md)→[B05記録](validation/v1.5.md)の順に読む。学習状況と内部状態からの決定・保存・照会を実装し、適用循環はv1.6で扱う。詳細な規則/API/上限はCodexの実装判断であり、ユーザー個別承認と区別する。

## R37のv1.6具体化

親#16と子#138〜#142を先に登録し、ADR 0034でAgencyの明示有効化・実行状態を使う継続判断・公開Coreへの適用とB06を具体化した。基点v1.5 PR #137は30f2639の全9ジョブCI・432テスト・顧客28ページ/17図を確認済み。v1.6自身の最終受入は[検証記録](validation/v1.6.md)へ分離する。ADR 0033はこの時点では提案。後続v1.11で扱う。

## R37のv1.8具体化

親#18・子#151〜#155を先行登録し、ADR 0036を設計子#151へ実装前に記録した。人格特性の参照・初期重み付け・保存形式2・再評価とB08を具体化したCodex判断であり、個々の規則/値のユーザー承認とは区別する。[連携ガイド](persona-agency.md)・[検証記録](validation/v1.8.md)を引継ぎ書へ全文収録する。

## R37のv1.9具体化

親#19・子#157〜#161とADR 0037でSleep初期範囲/B09を具体化した。一般的な意味理解や全記憶の削除へ広げず、統合状態・夢・人格修正案を扱うCodex判断として記録する。[Sleepガイド](sleep.md)・[B09記録](validation/v1.9.md)を引継ぎ書へ全文収録する。

## R37のv1.10具体化

親#20・子#163〜#168をコード変更前に実親子関係付きで登録し、ADR 0038で睡眠活動・音声観測・依存/モデル識別・B10を具体化した。APIや数値はCodex判断として記録し、実装受入と個別ユーザー承認を区別する。2026年11月28日のユーザー指示を[ADR 0040](adr/0040-discord-bot-acceptance.md)へ記録し、Discord Bot確認はクリア、追加実機確認は不要とした。実測履歴とこの受入判断を分け、先行#169と全体の最終確認は別途残す。睡眠活動・音声ガイド・新ADRを引継ぎ書へ全文収録する。

## v1.11以降の標準化

2026年11月28日の指示を根拠に、[ロードマップ](roadmap.md)にv1.11の入力候補とv1.12のRuntime診断報告を配分した。設計と標準化は[ADR 0033](adr/0033-input-candidate-contract.md)・[ADR 0039](adr/0039-runtime-live-diagnostics-adapter-contract.md)および親#174/#175で追跡する。旧未確定事項の照合結果と版未割当の依存関係はロードマップに収録する。

## v1.19 B19-02 Discord Voice公式ZIP

マイルストーン[#29 v1.19.0](https://github.com/Tao-pyth/nymph-toolkit/milestone/29)、親[#283](https://github.com/Tao-pyth/nymph-toolkit/issues/283)、子[#286](https://github.com/Tao-pyth/nymph-toolkit/issues/286)の実親子関係と同じマイルストーン所属を確認して着手した。既存の `ntk.voice.observation/1` を個別ZIPでも提供し、旧wheel経路を維持する。Node/Vosk/モデル・資格情報はZIP外で明示準備し、候補台帳・Memory連携は#287へ分離する。互換metadataのplatformはOS名のみのため、現候補の動作検証範囲はWindows x64/Linux x64と記載し、Windows ARM64はVosk公式wheelがないこと、Linux ARM64は未検証であることを明示する。[ADR 0077](adr/0077-v1.19-discord-voice-zip.md)・[検証記録](validation/v1.19-discord-voice-zip.md)を引継ぎ書へ収録する。
