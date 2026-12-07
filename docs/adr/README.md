# ADR索引と更新方法

ADRは設計判断の根拠と履歴を保存する。初稿の記録日は2026年11月19日。元会話内での決定日は未確認である。R1〜R37の説明は[Docsの根拠表](../README.md)にある。

| ADR | 状態 | 根拠 |
|---|---|---|
| [0001 Coreと統合リポジトリ](0001-core-and-repository.md) | 基本構成は確定。独立性整理案のv0.3採用範囲は0016、配布方針は0009、ライセンスは0011で具体化 | R2・R3・R4・R6・R8・R13 |
| [0002 実行モデル](0002-execution-model.md) | ハイブリッドは確定、Python asyncio・軽量なメソッド呼び出しは方向性確定。配置・IPC・共通契約の後続判断は0022で採用 | R2・R5・R19 |
| [0003 通信経路](0003-communication-routing.md) | 当初判断の履歴。Core経由のみという制約と緩和の未採用状態は0015で置換 | R2・R4・R5・R12 |
| [0004 活動の決定権](0004-activity-authority.md) | 決定権の境界は確定。時間・優先度・変更操作の具体策は要決定 | R2・R4・R5 |
| [0005 初期実装の範囲](0005-initial-scope.md) | 確定。R5で適用段階と伝播機構の除外を補足 | R2・R3・R5 |
| [0006 v1.0.0のCore接続契約](0006-core-connection-contracts.md) | 目標は確定。詳細はR29・0026で具体化。初期配布は0009で採用 | R5・R6 |
| [0007 v1.x以降のリリース運用と開発順序](0007-v1-release-roadmap.md) | 提案・未採用。名称・順序・機能配分は暫定。配布方針の後続判断を0009へ参照 | R5・R6 |
| [0008 v1.xのSubsystem・Adapter責務案](0008-subsystem-adapter-boundaries.md) | 設計提案。R5の研究方針・責務境界を前提とし、R7の長期構想を補足 | R5・R7 |
| [0009 単一リポジトリと段階的な配布パッケージ分割](0009-package-distribution.md) | 採用。CoreとContractsを同梱して開始し、Subsystem・Adapterを必要に応じて分割。ライセンスは0011で採用 | R6・R8 |
| [0010 Nymphの最終ビジョンと実装範囲の区別](0010-project-vision.md) | 長期ビジョンとして採用。具体的な実装方式・時期・受入条件は後続判断。ライセンスは0011で採用 | R7・R8 |
| [0011 自作コード・Contracts・設計文書へのApache-2.0適用](0011-apache-2.0-license.md) | 採用。第三者成果物と個体データの条件は別途扱う | R8 |
| [0012 個人アカウントでのv0.1.0公開と参加方針](0012-v0.1-publication.md) | 採用。Tao-pyth配下で資料を中心にpublic公開し、参加方針・v0.1.0を整える | R9 |
| [0013 マイルストーン・親子Issueを前提とするコード変更](0013-milestone-issue-workflow.md) | 採用。マイルストーン、親Issue、対応単位の子Issue登録後にコード変更へ着手 | R10 |
| [0014 v0.2の開発環境と最小Runtime](0014-v0.2-runtime.md) | R11の実施に伴う実装判断として採用。Python・配布・Runtimeライフサイクル・失敗と後処理を具体化 | R11・#22 |
| [0015 Coreが許可する直接通信の採用](0015-core-authorized-direct-communication.md) | 採用。Coreが管理・許可した接続で直接通信を認める。許可範囲・API・解除時の動作等は要決定 | R12・#34 |
| [0016 v0.3のRegistryと複数対象のライフサイクル](0016-v0.3-registry.md) | R13の実施に伴う実装判断として採用。登録・スナップショット・必須依存・変更通知・ModuleGroupを具体化。稼働中実体着脱は延期 | R13・#27 |
| [0017 接続先の選定・固定とヘルスチェック](0017-connection-binding-and-health.md) | 方針として採用。固定・再審査省略・エラー回避を維持。選定担当・永続化・中断等の当時の未決事項は0018で具体化 | R14と追補・R15・#35・#4 |
| [0018 要求側の接続選定・稼働管理・履歴保存と救命措置](0018-connection-selection-health-and-recovery.md) | 方針として採用。要求側の選定、契約互換性、永続化、稼働通知、中断・待機、個別ヘルス、履歴・救命を具体化。R15時点ではAPI・形式・数値等は提案でConnections未実装。後続判断は0019 | R15・#36・#4 |
| [0019 v0.4のConnections実装判断](0019-v0.4-connections.md) | 採用。固定単位とバッファ上限なし・通常受付継続をユーザー回答で採用。契約型・接続・中断・ヘルス・非同期保存・救命を実装し、A04を確認 | R16・#37〜#44 |
| [0020 v0.5のTaskManager基本機能と活動判断の境界](0020-v0.5-task-manager.md) | 採用。到達時の継続、Nymphによる再登録・再開、過去時刻拒否、安全な区切りでの終了を回答で採用。D5〜D8の実装判断を記録し、A05の採用範囲を検証済み | R17・#45〜#51 |
| [0021 v0.6の活動変更の採用範囲と詳細設計](0021-v0.6-activity-changes.md) | 採用・実装。D1・D2はユーザーの範囲採用と個別回答、D3〜D10は委任に基づく時刻・制御・枠・競合・API・保存・受入・実装単位の判断。最終受入・公開は検証記録を参照 | R18・#6・#52〜#59 |
| [0022 v0.9までのハイブリッド実行・ストリーム・Core完成条件](0022-v0.7-v0.9-hybrid-and-completion.md) | 設計採用。v0.7の実装判断は0023、検証結果はvalidation/v0.7。A08はR22〜R23で検証・公開。A09はR24・0025で完成確認。1〜18は個別回答、19〜64は推奨設定の明示一括採用。受入IDへ全件対応 | R19・#60・親#7〜#9 |
| [0023 v0.7の実装契約](0023-v0.7-implementation-contracts.md) | R20の実施に伴う実装判断として採用。公開入口・通信・ストリーム・子管理・遠隔活動を具体化。実装とA07は各子Issueで追跡 | R20・#61〜#68、R21・#70のレビュー補足 |
| [0024 v0.8の統合・障害・負荷検証条件](0024-v0.8-integration-validation.md) | R22の実施に伴う検証条件として採用。A08の4配置・障害・保存・計測・30分負荷・通常配布を具体化。受入結果は別記 | R22・#72〜#78・#80 |
| [0025 v0.9のCore完成監査と配布前判定](0025-v0.9-core-completion.md) | R24の実施に伴う具体化として採用。64項目・既存受入・公開API・新規環境を照合。A09-04の公開後判定を分離。R25で停止競合#89・公開#88を追跡 | R24〜R25・#82〜#85・#87〜#89 |
| [0026 v1.0 Core接続契約・互換性境界](0026-v1.0-core-connection-contracts.md) | R29に基づく実装判断として採用。6契約・公開型・登録検証・必要なAPI整理・B00・移行。[v1.19以降の配布物別の採番基準](0026-v1.0-core-connection-contracts.md#distribution-version-policy)を追補 | R29・親#10・子#98〜#102、2026年12月3日のユーザー指示 |
| [0027 v1.1 Memoryの最小保存・取得](0027-v1.1-memory.md) | R31の実装判断。出典付き記録・3操作・SQLite・停止/失敗・B01。Coreの安定API維持 | R31・親#11・子#105〜#108 |
| [0028 v1.2 Document AdapterとMemory連携](0028-v1.2-document-adapter.md) | R33の実装判断。UTF-8文書・1記録・出典/hash・接続・失敗/取消・B02。Core/Memory既存契約維持 | R33・親#12・子#112〜#115 |
| [0029 v1.3 Cognitionの初期学習](0029-v1.3-cognition-learning.md) | 区切り/ラベル付き入力はR35補足回答で明示採用。語彙/語順/共起・Memory根拠・保存/失敗・B03の詳細は実装判断 | R35・親#13・子#119〜#122 |
| [0030 顧客資料を主要Docsとして同期](0030-customer-docs-as-primary.md) | R36で採用。Markdown/PDF/HTMLの同時更新・同期検査・必須CI生成と公開条件 | R36・親#13・子#124/#125 |
| [0031 v1.4対話・Web入力と注釈訂正](0031-v1.4-text-web-and-correction.md) | R37の委任に基づく実装判断。追加3契約・保存形式移行・上限・失敗/所有・B04。個別のユーザー承認と区別 | R37・親#14・子#126〜#130 |
| [0032 v1.5 Agencyの活動決定](0032-v1.5-agency-decisions.md) | R37の実装判断。根拠付き規則、活動/変更案、決定保存/照会、B05。適用はv1.6 | 親#15・子#132〜#136 |
| [0033 入力候補の共通契約と前処理アダプタ](0033-input-candidate-contract.md) | v1.11の開発範囲を採用。Web・文書・対話の入力候補、既定値補完型と模擬APIによるAI型の適合。標準発効は公開後確認後 | 2026年11月24日のユーザー提案 |
| [0034 v1.6 Agencyの活動循環](0034-v1.6-agency-execution.md) | R37の実装判断。明示有効化・観測/決定・Core適用・中断再開/結果不明・B06 | 親#16・子#138〜#142 |
| [0035 v1.7 Personaの特性と外部修正](0035-v1.7-persona.md) | R37の実装判断。特性/差分・版/ID・原子的保存/履歴・B07 | 親#17・子#144〜#148 |
| [0036 v1.8 PersonaとAgency](0036-v1.8-persona-agency.md) | R37の実装判断。任意参照/動機重み・保存互換/根拠・B08 | 親#18・子#151〜#155 |
| [0043 v1.14のローカル予定表と共通ユーザープロフィール](0043-calendar-roadmap.md) | NTK内の予定表を採用。共通プロフィール、Discordの紐付け、複数話者の対話は設計提案。B14-03〜04 | 2026年12月1日のユーザー指示・計画PR #184 |
| [0044 常駐運転のロードマップ配分](0044-resident-runtime-roadmap.md) | 提案。v1.17のWindows常駐基盤、v1.18〜v1.19の試験運用、v1.20のDesktop観測への接続。診断画面とRuntimeの寿命を分離 | v1.17先行とサインイン中の初期運転を選んだユーザー判断 |
| [0045 利用者が選ぶアダプタ構成とZIP配布](0045-user-adapter-composition.md) | ロードマップ反映を採用。v1.17候補にZIP導入、v1.18候補に任意の互換更新。全利用者向けアダプタをv1.17〜v1.20候補で順次個別配布へ移す計画 | 2026年12月2日のユーザー指示・計画PR #184 |
| [0068 v1.18 アダプタ公開索引と互換候補の準備](0068-v1.18-adapter-release-index.md) | 登録済み公開Releaseから互換候補を明示的に準備。設定・成功ロック・稼働中構成は更新操作だけで変更しない | 親#257・Issue #262・ADR 0061〜0062・計画PR #184 |
| [0069 v1.18 準備済みアダプタの次回起動適用](0069-v1.18-apply-prepared-adapters.md) | 同じ構成の次回起動で候補を再検査。全初期化の成功時だけロックを更新し、前回成功構成の明示回復を維持 | 親#257・Issue #264・ADR 0063・0068 |
| [0070 v1.18 公式Webの個別ZIP](0070-v1.18-official-web-zip.md) | B18-06で公式Web実装を個別ZIPへ移し、Documentと同じ構成・更新を利用 | 親#257・Issue #266・ADR 0031・0064・0069 |
| [0071 v1.18 公式Text Interactionの個別ZIP](0071-v1.18-official-text-interaction-zip.md) | B18-07でText Interactionを個別ZIPへ移し、Memory/Cognitionへの接続とWebからの明示学習を維持 | 親#257・Issue #268・ADR 0031・0070 |
| [0072 v1.18 Memory原本の明示改訂と論理忘却](0072-v1.18-memory-record-lifecycle.md) | 新規IDへの置換・論理失効・冪等な命令照会を追加し、取得と検索は有効原本を扱う | 親#257・Issue #269・ADR 0027・0066 |
| [0073 v1.18 Cognition/Sleepの保存済み根拠状態](0073-v1.18-derived-evidence-validity.md) | Memoryの原本状態を参照側で照会し、失効済み根拠による新規学習・Sleep周期を拒否。既存履歴は保持 | 親#257・Issue #271・ADR 0066・0072 |

## 記録方法

ADR 0022はR19に基づく64項目の採用記録である。0002の未決を具体化し、0016の構成固定と致命的障害時の停止を維持しつつ、Core停止時の期限超過に限る所有子の強制終了を追加採用する。0019〜0021の同一プロセス契約を維持する。19〜64を個別回答や未採用案と扱わず、設計採用を製品実装・受入・公開の完了と扱わない。

ADR 0019はR16・#37で具体化したv0.4の採用記録である。ADR 0018の未実装・未決という表記はR15反映時点を示す。現在の実装・A04の完了は別に確認する。ADR 0020はR17・#45でv0.5を具体化した。D1〜D4のユーザー回答とD5〜D8の実装判断を分け、後続の活動変更・IPC等を一括採用しない。

各ADRに背景、状態、決定、影響、未決事項、根拠を記載する。新しい判断は次の連番のファイルに記録し、関連する既存ADRから参照する。案の段階では「提案」または「要決定」と表記し、採用時に採用日・判断者・適用範囲を記録する。

採用済み判断を変更する場合は旧内容と根拠を残し、新しいADRへの置換関係を記録する。ADR 0003は当初の方針と緩和案の履歴を保持し、現在の採用判断はADR 0015に記録する。実装の都合で未決事項を採用済みとして扱わない。

ADR 0017のR14時点の未決事項は履歴として保持し、R15で解消した事項と残る実装提案は0018へ記録する。一問一答の途中で訂正されたCoreへの選定関数渡しを、最終採用内容に混在させない。

判断後はarchitecture、roadmap、acceptance、単一配布用引継ぎ書の該当箇所を更新する。実装上の選択も、その選択が公開APIや受入条件を変える場合は判断記録へ残す。

## R37のPersona

[ADR 0035](0035-v1.7-persona.md)はv1.7の実装判断。親#17・子#144〜#148を先行登録し、特性/外部修正/保存・B07を具体化した。ADR 0008の他の将来案は維持し、個別ユーザー承認や実装受入完了とは区別する。

[ADR 0036](0036-v1.8-persona-agency.md)は、Personaの保持/外部修正とAgencyの価値判断を接続するv1.8実装判断。旧設定は維持し、初期規則と保存形式・再評価の契機を明示する。実装受入・公開はB08の証拠と別工程で追跡する。

## v1.9の実装判断

| ADR | 状態 | 対応Issue |
|---|---|---|
| [0037 Sleep初期統合](0037-v1.9-sleep.md) | R37の実装判断。統合根拠/忘却・夢/人格案・保存とB09 | 親#19・子#157〜#161 |

Memory原本とCognition学習の削除、睡眠活動の循環、人格の自動適用を暗黙に含めない。実装受入と公開を区別する。

## v1.10の実装判断

[ADR 0038](0038-v1.10-sleep-cycle-and-voice.md)は親#20・子#163〜#168で先行記録した実装判断。睡眠活動と人格適用/照合、音声受信/ASR・同意・保持/削除・追加依存とB10を定義する。後続の#171で起動診断（D6）、#172で本文・IDを出さない明示実機検証（D7）を追加した。2026年11月28日の[ADR 0040](0040-discord-bot-acceptance.md)で、ユーザー指示により追加実機確認を不要とし、Discord Bot確認をクリアとした。実測履歴と受入判断は区別する。後続の入力候補と診断報告の設計は次節を参照。

## v1.11・v1.12の標準化

[ADR 0033](0033-input-candidate-contract.md)と[ADR 0039](0039-runtime-live-diagnostics-adapter-contract.md)の段階・適用範囲を[ロードマップ](../roadmap.md)へ反映した。標準はその対象機能の新設・関連改修に適用する。設計採用、実装受入、公開後の発効は別の記録とする。

[ADR 0041](0041-browser-runtime-launcher.md)は、v1.12の同一画面にRuntime起動と既存活動への明示操作を追加する判断。実装・受入を[#187](https://github.com/Tao-pyth/nymph-toolkit/issues/187)で追跡する。
[ADR 0042](0042-browser-runtime-stop-and-restart.md)は、同じ画面でのRuntime停止・再起動を追加する判断。実装・受入を[#188](https://github.com/Tao-pyth/nymph-toolkit/issues/188)で追跡する。

## v1.13の固定教材と独立評価

[ADR 0046](0046-v1.13-japanese-curriculum.md)は、親[#210](https://github.com/Tao-pyth/nymph-toolkit/issues/210)と子[#212](https://github.com/Tao-pyth/nymph-toolkit/issues/212)で、B13-01の教材版、学習・訂正・評価の分離、採点方法を具体化した。[基準結果](../validation/v1.13-curriculum.md)を起点とする。

[ADR 0047](0047-v1.13-japanese-segmentation.md)は、Cognitionの日本語教師注釈、分節候補と根拠照会、任意設定と保存形式を [#214](https://github.com/Tao-pyth/nymph-toolkit/issues/214) で具体化した。

[ADR 0048](0048-v1.13-teacher-input.md)は、教師入力の公開入口とJSON Linesの扱いを [#216](https://github.com/Tao-pyth/nymph-toolkit/issues/216) で具体化した。

## v1.14のローカル予定表

[ADR 0049](0049-v1.14-local-calendar.md)は、ローカル予定表の書込・読取契約と時刻・保存を [#220](https://github.com/Tao-pyth/nymph-toolkit/issues/220) で具体化した。

[ADR 0050](0050-v1.14-calendar-input.md)は、画面の登録と照会、Nymph役が空き時間を選んで既存TaskManagerを使う流れを [#222](https://github.com/Tao-pyth/nymph-toolkit/issues/222) で具体化した。

## v1.14の短文構造

[ADR 0051](0051-v1.14-japanese-structure.md)は、教師語彙と述語情報を使う短文の解釈と固定検証を [#224](https://github.com/Tao-pyth/nymph-toolkit/issues/224) で具体化した。

[ADR 0052](0052-v1.14-event-alignment.md)は、観測の明示保存と出典、教師が選んだ短文との照合を [#226](https://github.com/Tao-pyth/nymph-toolkit/issues/226) で具体化した。

## v1.15の短い日本語対話

[ADR 0053](0053-v1.15-japanese-dialogue.md)は、会話別の発話、根拠の参照、確認の手順を [#230](https://github.com/Tao-pyth/nymph-toolkit/issues/230) で具体化した。

## v1.16の教材候補

[ADR 0054](0054-v1.16-japanese-review.md)は、候補の提出と出典、教師の決定と教材更新、容量の扱いを [#232](https://github.com/Tao-pyth/nymph-toolkit/issues/232) で具体化した。

[ADR 0055](0055-v1.16-review-evaluation.md)は、教材の訂正対象、学習外、既習、却下を分けて比較する評価を [#234](https://github.com/Tao-pyth/nymph-toolkit/issues/234) で固定した。

## v1.17の入力候補の来歴

[ADR 0056](0056-v1.17-input-candidate-ledger.md)は、既存の準備契約を使う台帳で期限・明示採用・来歴を [#238](https://github.com/Tao-pyth/nymph-toolkit/issues/238) で具体化した。

[ADR 0057](0057-v1.17-document-pdf.md)は、テキストPDFのページ出典、抽出、明示取込を [#239](https://github.com/Tao-pyth/nymph-toolkit/issues/239) で具体化した。

[ADR 0058](0058-v1.17-diagnostic-reconnect.md)は、常駐運転に向けた診断配信の独立停止、途絶、再接続を [#242](https://github.com/Tao-pyth/nymph-toolkit/issues/242) で具体化した。

[ADR 0059](0059-v1.17-resident-owner.md)は、Windowsでの一台制御、起動記録、異常後の開始条件を [#243](https://github.com/Tao-pyth/nymph-toolkit/issues/243) で具体化した。

[ADR 0060](0060-v1.17-resident-signin.md)は、Windowsユーザーのサインイン設定と所有世代に結び付く操作コマンドを [#246](https://github.com/Tao-pyth/nymph-toolkit/issues/246) で具体化した。

[ADR 0061](0061-v1.17-adapter-zip-catalog.md)は、アダプタZIPの導入規格とマニフェスト、先行検証を [#247](https://github.com/Tao-pyth/nymph-toolkit/issues/247) で具体化した。

[ADR 0062](0062-v1.17-adapter-composition-plan.md)は、ユーザーの設定・依存先選択、起動前の構成と差分を [#249](https://github.com/Tao-pyth/nymph-toolkit/issues/249) で具体化した。

[ADR 0063](0063-v1.17-adapter-composition-start.md)は、選択構成での起動、成功ロック、固定構成の再現を [#251](https://github.com/Tao-pyth/nymph-toolkit/issues/251) で具体化した。

[ADR 0065](0065-v1.17-resident-control-sharing.md)は、Windows常駐JSONの共有拒否に対する有限再試行と、持続拒否時の状態・エラー境界を [#255](https://github.com/Tao-pyth/nymph-toolkit/issues/255) で具体化した。

## v1.19の音声候補

[ADR 0074](0074-v1.19-voice-consent-and-candidate-retention.md)は、音声・候補保持・Memory保存の同意分離、期限時/再起動時の候補消去、撤回後まで残す仮名化対応表を [#284](https://github.com/Tao-pyth/nymph-toolkit/issues/284) で採用した。B19-03のAPI・DB・失敗・競合の具体化は[#287](https://github.com/Tao-pyth/nymph-toolkit/issues/287)に記録してからコード変更へ進む。

## v1.20のDesktop観測案

[ADR 0078](0078-desktop-observation-proposal.md)は、Windows 11での観測・許可撤回・常駐時の再接続を [#290](https://github.com/Tao-pyth/nymph-toolkit/issues/290) で判断するための未採用の提案。

## v1.18のMemory根拠と配布

[ADR 0066](0066-v1.18-memory-search.md)は出典付き検索と固定評価、[ADR 0067](0067-v1.18-resident-continuity-validation.md)はWindows常駐の計測、[ADR 0068](0068-v1.18-adapter-release-index.md)・[ADR 0069](0069-v1.18-apply-prepared-adapters.md)は公開索引と互換更新、[ADR 0070](0070-v1.18-official-web-zip.md)・[ADR 0071](0071-v1.18-official-text-interaction-zip.md)は公式アダプタZIP、[ADR 0072](0072-v1.18-memory-record-lifecycle.md)はMemory原本の置換・論理忘却、[ADR 0073](0073-v1.18-derived-evidence-validity.md)はCognition/Sleepの保存済み根拠状態をそれぞれ記録する。

## v1.19のInput Candidate個別ZIP

[ADR 0075](0075-v1.19-official-input-candidate-zip.md)は、既存の `ntk.input.prepare/1` を公式ZIPで個別配布し、既存候補台帳と接続する契約を[#285](https://github.com/Tao-pyth/nymph-toolkit/issues/285)で具体化した。音声固有の同意・保持契約と候補連携の詳細はこのADRの前提にせず、それぞれの対応Issueで扱う。

[ADR 0077](0077-v1.19-discord-voice-zip.md)は、既存 `ntk.voice.observation/1` を保つDiscord Voice公式ZIPの境界、依存、モデル、資格情報、ZIP除外、受入条件を[#286](https://github.com/Tao-pyth/nymph-toolkit/issues/286)で具体化した。音声候補とMemoryの連携は[#287](https://github.com/Tao-pyth/nymph-toolkit/issues/287)に分ける。
