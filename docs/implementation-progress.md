# v1.18.0までの実装・検証の進捗

R37（2026年11月24日）に定めたv1.10.0までの反復実装は履歴上の目標である。v1.18.0の実装・受入は親[#257](https://github.com/Tao-pyth/nymph-toolkit/issues/257)の統合候補をv1.17取り込み後のmain `cdab9af` から作成した。2026年12月16日に[#343](https://github.com/Tao-pyth/nymph-toolkit/pull/343)・[#344](https://github.com/Tao-pyth/nymph-toolkit/pull/344)を含むmain `18582c2` と統合した。続いて[#346](https://github.com/Tao-pyth/nymph-toolkit/pull/346)を含むmain `06cb991` の顧客資料手順を取り込んだ。OSスリープ・復帰の実測は未完了。

各段階で正常系だけでなく失敗・取消・停止・保存/再起動・契約互換性を確認する。顧客原稿・証跡と引継ぎ書も同時に更新し、[生成・公開前の受入](customer-guide-authoring.md)を別に確認する。テストや代替入力だけを、外部サービスで未確認の動作の証明に使わない。

| 対応 | 統合した実装・検証 |
|---|---|
| B18-01 [#258](https://github.com/Tao-pyth/nymph-toolkit/issues/258) | [#261](https://github.com/Tao-pyth/nymph-toolkit/pull/261) の出典付き検索、固定評価、参照棚卸し。[実測](validation/v1.18-memory-search.md) |
| B18-02 [#269](https://github.com/Tao-pyth/nymph-toolkit/issues/269)・[#271](https://github.com/Tao-pyth/nymph-toolkit/issues/271) | #273・#274の原本改訂・論理忘却と派生根拠照合に、#275の失効済み根拠を用いた学習・訂正の部分書き込み防止試験を含めた。[原本](validation/v1.18-memory-lifecycle.md)・[派生根拠](validation/v1.18-memory-derived-evidence.md) |
| B18-03 [#260](https://github.com/Tao-pyth/nymph-toolkit/issues/260) | #263の24時間実測で1,440件を照合し、診断再接続・協調停止・子回収を確認。実サインインはv1.17の[#246](https://github.com/Tao-pyth/nymph-toolkit/issues/246#issuecomment-7520188614)で完了。OSスリープ・復帰は独立して実測する。[連続運転の記録](validation/v1.18-resident-continuity.md) |
| B18-04 [#262](https://github.com/Tao-pyth/nymph-toolkit/issues/262) | #265の公開索引と候補準備に、#276の一覧・索引・ZIPの応答サイズ超過試験を統合。[検証](validation/v1.18-adapter-release-index.md) |
| B18-05 [#264](https://github.com/Tao-pyth/nymph-toolkit/issues/264) | #267の次回適用・前回成功構成の回復に、#277の固定版を併用した更新時のロック検証を統合。[検証](validation/v1.18-adapter-update-application.md) |
| B18-06 [#266](https://github.com/Tao-pyth/nymph-toolkit/issues/266) | #270で公式Webを個別ZIP化し、Documentとの併用を検証。公開factoryと共通基底に登録・接続・停止順の理由を記載。 |
| B18-07 [#268](https://github.com/Tao-pyth/nymph-toolkit/issues/268) | #272で公式Text Interactionを個別ZIP化。Webと独立した導入、観測保存・明示学習・訂正、再起動後の参照を検証。 |
| B18-08 [#310](https://github.com/Tao-pyth/nymph-toolkit/issues/310) | #311の回帰試験で同じ活動IDへの変更適用と停止後処理を待つ。 |

変更PRでは原稿・証跡・リンク・引継ぎ書を検査する。mainの開発プレビューは3暦日ごとの変更時と必要時に生成する。v1.18.0の正式公開前には最終SHAで全形式とPDF全ページを照合する。公開・匿名取得照合は未実施。[B18-01の検索検証](validation/v1.18-memory-search.md)

## v1.19 — 同意したDiscord音声から入力候補を作る

親[#283](https://github.com/Tao-pyth/nymph-toolkit/issues/283)の設計判断を[ADR 0074](adr/0074-v1.19-voice-consent-and-candidate-retention.md)へ記録した。#284はopenのままであり、Issue本文への判断・確認結果の紐付けが残る。ADRでは音声観測・候補保存・Memory採用を別許可とし、候補IDをUUIDv4、期限切れ印を別表で台帳リセットまで保持、撤回照会を30日、仮名化scope/Memory ID対応表を撤回成功まで保持する。本文・生の参加者ID・セッションIDは保持しない。対応表は匿名化ではなく、撤回が完了するまで同一scopeを関連付ける。音声起点の学習・外部送信、派生履歴の遡及削除、物理消去は範囲外。

B19-01 [#285](https://github.com/Tao-pyth/nymph-toolkit/issues/285)とB19-02 [#286](https://github.com/Tao-pyth/nymph-toolkit/issues/286)の個別ZIP候補はPush CI成功。B18の受入・統合は未完了で、#287の現在の本文には実装に必要なRPC・DB・失敗・受入詳細が不足している。ユーザーが選択した対応表保持期間はADR 0074に記録済みだが、Issue更新ができるまでB19-03のコード変更は開始しない。
