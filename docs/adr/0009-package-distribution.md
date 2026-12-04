# ADR 0009 単一リポジトリと段階的な配布パッケージ分割

## 状態

採用。採用日2026年11月20日。判断者はプロジェクト所有者（R6のユーザー明示指示）。適用範囲はNTKの初期配布構成と、将来のSubsystem・Adapterの分割方針。

ADR 0001の統合リポジトリ方針を具体化し、ADR 0006の接続契約の初期配置と、ADR 0007で未決だった配布単位の方針を補う。既存ADRの全面置換なし。個別の分割対象とバージョン管理方式は後続判断とする。

## 背景

Core先行開発を進めながら、将来のSubsystem・Adapterごとの依存関係、独立した公開・更新の必要性に対応する。フォルダ構成案の検討を経て、CoreとContractsを一つの配布パッケージから始め、拡張は必要に応じて分割する方針が採用された。

## 決定

- GitHubの単一リポジトリ `nymph-toolkit` でCore・Contracts・Subsystem・Adapterを管理する。
- 初期の配布パッケージはCoreとContractsを含む一つとする。実装上は `core/` と `contracts/` に責務を分ける。
- Subsystem・Adapterは依存関係、独立更新、単独配布の必要性に応じて、同じリポジトリ内で別の配布パッケージへ分割する。
- 実装と配布に必要な段階でフォルダと設定を追加する。v0.xではCoreと検証用ダミーを先行させる。

ここで配布パッケージはインストール・配布する単位を指す。Pythonのimportに使う名前と、リポジトリ内のフォルダはそれぞれ区別して設計する。配布パッケージの正式名称は未決である。

## 配置の具体化

初期配置はルートの `pyproject.toml` で一つの配布物を定義し、`src/nymph_toolkit/core/` と `src/nymph_toolkit/contracts/` を含める構成とする。Contractsはv0.xで必要なものから追加し、v1.0.0で公開接続契約として体系化する。

将来、同梱するSubsystem・Adapterは `src/nymph_toolkit/subsystems/` と `src/nymph_toolkit/adapters/`、別配布にするものは `packages/<配布ディレクトリ>/` に配置する案をarchitectureに示す。後者には対象の `pyproject.toml` とソース・テストを置く案とする。これらの将来配置例と個別名称は、対象の分割判断時に具体化する。

## 分割時に確認すること

依存ライブラリ・対応OSの違い、Coreと異なる更新頻度、利用者が単独導入する必要性を確認する。分割対象、理由、Core・Contractsの対応バージョン、依存宣言、公開import名、テスト・配布手順を後続ADRへ記録する。依存追加だけが目的の場合は、任意依存による同梱も比較対象とする。

## 影響

初期のCoreとContractsは同じ配布物としてビルド・検証する。拡張を分割した場合は、それぞれの配布物とCore・Contractsの組み合わせを検証する。

R8・[ADR 0011](0011-apache-2.0-license.md)で、自作コード・Contracts・設計文書へのApache-2.0適用を採用した。将来分割する自作Subsystem・Adapterも各配布物にLICENSEと必要な表示を含める。第三者成果物の条件は別途扱う。

責務分離の設計案として、Core・Subsystem・Adapterが公開Contractsを参照し、Contractsを具体的な実装から独立させる依存方向を用いる。配布単位とは別に、同一・別プロセスの実行配置はADR 0002、許可する通信経路はADR 0015と後続判断で管理する。

## 未決事項

後続判断：v0.2の配布名 `nymph-toolkit`、Hatchlingによるビルド、GitHub Releaseでのwheel・sdist配布は[ADR 0014](0014-v0.2-runtime.md)で具体化した。PyPI公開と将来の分割方針の詳細は今回の対象外である。

配布パッケージの正式名称、配布先、ビルドツール、個別の分割対象・時期、任意依存の構成、分割後の公開import名・名前空間、バージョンを同期するか独立させるか、リポジトリのリリースと配布物の対応。契約のAPI・型・必須項目はADR 0006、直接通信の許可範囲はADR 0003の履歴を引き継いだ[ADR 0015](0015-core-authorized-direct-communication.md)と後続判断に従う。

## 根拠

R6の「単一リポジトリでCoreとContractsを一つの配布パッケージから始め、Subsystem・Adapterは必要に応じて分割する」採用指示。[Docsの根拠表](../README.md)

## R31のMemory配置

[ADR 0027](0027-v1.1-memory.md)により、追加外部依存のないMemoryを`src/nymph_toolkit/subsystems/memory/`へ同梱する。共通宣言は`contracts/memory.py`。個別の独立配布は採用せず、必要時の分割方針を維持する。

## 2026年12月2日の後続計画

[ADR 0045](0045-user-adapter-composition.md)に、公式・自作・第三者のアダプタを同じZIP形式で導入し、利用者が起動構成を選ぶ方針を記録した。v1.17候補にZIP導入と利用者構成、v1.18候補に任意の互換更新を配分する。公式ZIPは同じリポジトリのReleaseへ添付できる。同日の追加指示によって全利用者向けアダプタを順次分割する。v1.17候補のDocumentを先行とし、Web、Text Interaction、入力候補、Discord Voiceを経てv1.20候補の棚卸しで完了する計画とする。配布名と独立採番の具体仕様は対象の設計時に決める。 [切り替え順](0045-user-adapter-composition.md#adapter-distribution-sequence)

2026年12月3日、v1.19以降は本体に同梱する機能を本体版に含め、個別配布に移ったアダプタなどは配布物ごとに独立採番する方針を採用した。 [ADR 0026の採番基準](0026-v1.0-core-connection-contracts.md#distribution-version-policy)
