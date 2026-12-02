# ADR 0045 利用者が選ぶアダプタ構成とZIP配布

## 状態

ロードマップ反映を採用。2026年12月2日のユーザー指示に基づき、利用者がアダプタを組み合わせて自分のNTKを構築する方針を記録する。v1.17・v1.18は候補版への配分案。設定キー、公開仕様、検証結果と公開は各段階で確定する。 [計画PR #184](https://github.com/Tao-pyth/nymph-toolkit/pull/184)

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

## 実施順と残る判断

v1.13候補の外部アダプタ雛形で、記述項目を試作する。v1.17候補でZIP導入・利用者構成・手動更新・構成再現を扱い、v1.18候補で配布元からの取得と任意の互換更新を検証する。常駐運転の起動・停止と組み合わせる場合も、稼働中の構成固定と、異常後の利用者による再起動の方針に従う。 [配分](../roadmap.md#user-adapter-roadmap) · [受入案](../acceptance.md#user-adapter-acceptance) · [常駐運転の配分](0044-resident-runtime-roadmap.md)

形式の具体仕様と互換性の判定材料、ZIPの展開・依存ライブラリの扱い、配布元の登録規則、旧版の保存期間、同梱アダプタごとの分割時期は対象段階で決める。コード変更前に、対象版のマイルストーン・親Issue・同じマイルストーンの子Issueを用意し、実装範囲と検証を記録する。 [Issue運用](../issue-workflow.md)
