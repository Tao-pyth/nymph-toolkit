# ADR 0045 利用者が選ぶアダプタ構成とZIP配布

## 状態

ロードマップ反映を採用。2026年12月2日のユーザー指示に基づき、利用者がアダプタを組み合わせて自分のNTKを構築する方針を記録する。同日の追加指示により、全利用者向けアダプタを順次個別配布へ移すことを採用する。v1.17〜v1.20は候補版への配分案。設定キー、公開仕様、検証結果と公開は各段階で確定する。 [計画PR #184](https://github.com/Tao-pyth/nymph-toolkit/pull/184)

## 利用者が選ぶ起動構成

公式・自作・第三者のアダプタを、同じZIP形式と取り込み手順で導入する。現在の同梱構成は検証用のサンプルとして扱う。利用者が選んだ `ntk.toml` が起動構成の正本となり、その構成に追加したアダプタが次回起動で有効になる。 [既存の配布方針](0009-package-distribution.md)

| ファイル | 管理する主体と内容 |
|---|---|
| ZIP内の `adapter.toml` | 配布者が形式版、配布物ID、実装版、対応NTK・Python・OS、factory、提供契約、必須依存と設定項目を宣言する。 |
| 利用者の `ntk.toml` | 利用者が使用するアダプタ、構成内のモジュールID、依存先、設定、実行配置、許容する版、更新元と更新方針を決める。 |
| `ntk.lock` | 起動側が実際に起動できた構成の各アダプタの版、配布元とZIPのハッシュを記録する。同じ構成を別の対応環境で再現し、前回成功した構成を選び直すときに使用する。 |

### 構成例

公式のDocumentと自作Calendarを選ぶ例。`memory_main` は利用者が別途構成したMemoryのモジュールID。項目名と版の指定は案。

```toml
schema_version = 1

[sources.official]
repository = "Tao-pyth/nymph-toolkit"

[adapters.document]
package = "ntk.document"
source = "official"
version = ">=1.2,<2"
update = "auto-compatible"
placement = "process"

[adapters.document.dependencies]
memory_module_id = "memory_main"

[adapters.document.config]
root = "D:/Documents/Nymph"

[adapters.calendar]
package = "my.calendar"
source = "local"
version = "0.3.1"
update = "manual"
placement = "process"
```

`ntk.document` は配布物ID、`document` は構成内のモジュールID。起動側は、指定された `memory_main` を `ModuleSpec.requires` とDocumentのfactory設定に反映し、解決した構成を検証して既存の `register_module()` に渡す。Coreは依存順に起動し、通信の接続は要求側が既存の公開契約に沿って確立する。配布物の版と通信の契約版は別に照合する。 [公開登録契約](../module-contracts.md) · [現行のDocument登録例](../../examples/document_demo.py)

## 導入・適用・更新

- **ZIPの導入**。利用者が所定の場所へ置いたZIPと、登録済みの配布元から取得したZIPを、同じ手順で検証する。ZIP内の Info ファイルを、アダプタのコードを読み込まずに解析する。ZIPの整合性、展開先、対応環境を確認し、一時領域で展開してからID・版ごとに格納する。リフレッシュで導入済み一覧と次回起動の追加・更新・取り外しを表示し、設定や必須依存の不足、依存元への影響を示す。
- **資格情報**。構成に置くのは利用者が登録した資格情報への参照。実値はCoreの履歴に記録される `config` とロックの外で管理する。v1.12のランチャーと資格情報設定を先行条件とする。 [資格情報設定 #191](https://github.com/Tao-pyth/nymph-toolkit/issues/191) · [現行の構成記録](../../src/nymph_toolkit/core/hybrid.py)
- **適用と復旧**。追加・更新・取り外しは次回起動で反映する。選んだ構成の全登録対象の初期化が成功した時点で `ntk.lock` を更新し、前回成功した構成と対応するZIPも保持する。起動失敗や取得・検証の失敗を記録し、前回の成功構成を選べるようにする。データ移行を伴う場合は、実装の版を戻す操作と保存データの復元条件を定める。 [稼働中の構成固定](0022-v0.7-v0.9-hybrid-and-completion.md) · [保存形式の移行例](../interaction.md)
- **配布元と更新方針**。手動を既定とする。`auto-compatible` を明示したアダプタは、登録済みの配布元から、利用者の指定範囲と動作環境に適合し、既存の契約・設定・保存形式と互換な上位版だけを取得・検証し、次回起動に備える。互換性を確認できない版や移行を伴う版は確認対象として表示する。公式ZIPは同じGitHub Releaseへアダプタ別に添付できる。利用者が更新元を指定した自作・第三者のZIPも同じ仕組みで扱う。更新索引は配布物ID・版・対応条件・添付・ハッシュを対応付け、最新Releaseに適合版がない場合も対象の公開版を特定できるようにする。 [GitHub Releaseの添付API](https://docs.github.com/en/rest/releases/assets#list-release-assets)


<a id="adapter-distribution-sequence"></a>

## 個別配布への切り替え順

公開v1.11.0の利用者向けアダプタはDocument、Web、Text Interaction、入力候補、Discord Voiceの5件。公開v1.12.0の実AI前処理も入力候補のfactory設定として扱う。診断ランチャー内部の報告受信口と、例・試験だけで使うダミーは、それぞれの実装・試験が所有する。 [公開v1.11のアダプタ実装](https://github.com/Tao-pyth/nymph-toolkit/tree/v1.11.0/src/nymph_toolkit/adapters) · [実AI前処理 #197](https://github.com/Tao-pyth/nymph-toolkit/issues/197)

- **v1.17候補**で、外部サービスを必要とせず、Memoryへの公開契約で取込を照合できるDocumentを最初に移す。ZIP取り込み、旧構成との対応、単独導入、同梱終了の手順をここで確かめる。
- **v1.18候補**では、MemoryにつながるWebを先に、MemoryとCognitionにつながるText Interactionを次に移す。Web・Text Interaction・入力候補が共有する実装と資格情報経路の配置を設計時に照合し、他のアダプタの非公開実装へ依存しない配布構成を選ぶ。
- **v1.19候補**では、入力候補を先に移し、音声の候補化で再利用できるようにする。続いてDiscord Voiceを移し、Nodeブリッジと固定依存、Python音声依存、モデルの明示準備を個別配布で照合する。受信・同意・停止・保持の既存契約に従う。 [音声の依存と運用](../voice.md) · [Discord Botの受入判断](0040-discord-bot-acceptance.md)
- **v1.20候補**までに、導入基盤の公開前に追加で同梱したものを棚卸しし、採用・製品化された教師入力、出来事入力、別パッケージとしてのテキスト対話の順で移す。その他に増えた同梱アダプタも対象として受入表に記録する。v1.17以降に新設するアダプタは初回から個別ZIPとし、v1.20候補のDesktopで新設時の配布を確認する。 [各版への配分](../roadmap.md#adapter-distribution-roadmap) · [切り替え受入案](../acceptance.md#adapter-distribution-acceptance)

各アダプタの公式ZIP、対応するNTK・Python・OS、導入手順、既存設定から `ntk.toml` への移行例を揃える。従来のモジュールID、提供契約と既存データを利用する構成で再現し、公開factoryのimport名を変更する場合は移行手順を明記する。対象を本体の通常wheelから外した配布候補で、対象ZIPを入れた構成と未導入の構成を確認する。受入後は新しいReleaseで個別配布へ切り替え、以前のReleaseは当時の導入方法を再現するために保持する。利用者が公式サンプル構成を選ぶ場合も同じZIPと `ntk.toml` を使う。 [同一リポジトリでの配布](0009-package-distribution.md) · [接続の起動時照合](0019-v0.4-connections.md)

### 教師入力の個別配布（2026年12月22日採用）

[B20-01の採用記録（#292）](https://github.com/Tao-pyth/nymph-toolkit/issues/292#issuecomment-7983169329)に従い、教師入力の三つの入口を独立した公式ZIPに分ける。基本教示だけを使う構成では、出来事照合と教材レビューの導入を求めない。旧IDは[公式構成例](../../examples/interaction_setup.py)の値で、利用者が選んだモジュールID・実行配置・接続先を維持する。

| ZIP | 旧ID | 提供契約 | 必須の接続先 |
|---|---|---|---|
| [基本教示](0048-v1.13-teacher-input.md) | `teacher` | `ntk.teacher.input/1` | `ntk.cognition.japanese/1` を提供するCognition |
| [出来事照合](0052-v1.14-event-alignment.md) | `alignment` | `ntk.teacher.event_alignment/1` | Memory、観測提供元、照合を有効にしたCognition |
| [教材レビュー](0054-v1.16-japanese-review.md) | `review` | `ntk.teacher.japanese_review/1` | `ntk.cognition.japanese.review/1` を提供するCognition |

出来事照合は原文と観測を読み取り専用で照合する。観測を保存する出来事入力は別の移行対象とする。Memoryの原文・出典・観測と、Cognitionの教材・訂正履歴・レビュー候補・判断を既存の保存先で維持する。

B18・B19の統合後に共通部品・同梱状況・ビルド・配布索引を再照合する。最初に基本教示だけを移し、ほかの二つの旧入口は各移行まで残す。選択したZIPや必須契約が欠ける構成は起動前に理由を示して拒否し、旧実装へ自動で切り替えない。

旧構成と通常wheel＋選択ZIPで同じ合成例を比較する。実装の重複、旧ID・契約・接続先の不一致、再起動後の注釈や根拠を含む保存データの差異、未選択機能の必須化、依存不足の見逃しがあれば移行を止める。移行実装・受入・公開は未完了。

<a id="adapter-standard-decisions"></a>

## 作者向け規格と配布規格を決める時期

2026年12月3日のユーザー指示により、第三者が公開資料と雛形でアダプタを作成・配布できることを各候補版の目標に加える。公式の開発元は同一リポジトリの `packages/<配布ディレクトリ>/` とし、自作者は自分のリポジトリで試せる。開発元の `pyproject.toml`・`src/<import名>/`・`tests/` の構成と、利用者に渡すZIPの構成は別々に説明する。 [ソース配置案](../architecture.md) · [作者向けの受入案](../acceptance.md#adapter-development-acceptance)

| 判断する候補版 | 試案と採用判断の根拠 |
|---|---|
| **v1.13 草案** | ZIP直下に `adapter.toml` を1個置き、利用者は構成ルートの `adapters/inbox/` にZIPを置く案を、ローカル文書・模擬HTTPの2例で試す。定義から環境・提供契約・必須依存・設定をコード実行前に読み取れるかを確かめ、採用候補と課題を残す。この時点のパスと設定キーは試案とする。 |
| **v1.17 導入規格の初版** | 2例の結果とDocumentの移行を根拠に、ZIP内の実装・資産・定義の配置、受付・保管場所、3ファイルの項目・型、依存ライブラリの準備と旧版の保持条件を定める。利用者がZIPを置き、選択した構成を次回起動で再現するまでを手順にする。 |
| **v1.18 更新規格** | 複数ZIPを添付したReleaseで、配布元の登録規則、索引の項目、版・契約・設定・保存形式の互換性を示す情報を決める。版固定や移行が必要な組み合わせを使い、更新対象の判定を検証する。 |
| **v1.19〜v1.20 各対象での適用** | 外部送信・音声処理など、特定の能力で必要になる権限・資格情報・追加資産・後処理を該当する開発ガイドにまとめる。各配布名・import名と移行例を切り替え時に確定し、全利用者向けアダプタと公式サンプルを棚卸しする。 |

各段階の採用判断、受入結果、配布日はそれぞれ記録する。実装へ進む際は対象版のマイルストーン・親Issue・同じマイルストーンの子Issueを用意する。常駐中の構成固定と異常後の再起動は既存方針に従う。 [切り替え順](../roadmap.md#adapter-distribution-roadmap) · [常駐運転の配分](0044-resident-runtime-roadmap.md) · [Issue運用](../issue-workflow.md)

2026年12月3日、v1.19以降の個別配布アダプタは、各ZIPの直前の公開版からの変更で独立採番することを採用した。対応NTK版と提供契約は配布版とは別に宣言する。 [ADR 0026の採番基準](0026-v1.0-core-connection-contracts.md#distribution-version-policy)
