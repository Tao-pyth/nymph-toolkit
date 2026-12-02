# アダプタZIPの導入規格

v1.17の開発候補では、公式形式・自作・第三者のZIPを、構成ルートの `adapters/inbox/` へ置いて検査します。NTKを入れたPython環境で実行します。

```powershell
python -m nymph_toolkit.adapter_packages --root 'D:/ntk-config' refresh
```

JSONの `installed` に配布物ID、版、配布元を示す作者のラベル、ZIPのSHA-256、格納先、宣言が入ります。 `rejected` は対象ファイルと理由を返します。元のZIPはinboxに残ります。格納先は `adapters/packages/<package>/<version>/<sha256>/` です。後から同じZIPを入れ直すと同じハッシュを返します。

## 作者向けの最小例

ZIPに `adapter.toml` と `src/my_calendar/__init__.py` を入れます。 `src/` にはアダプタの実装・関連資産を置きます。任意の `README.md` と `LICENSE` はZIP直下に置けます。

```toml
schema_version = 1
package = "my.calendar"
version = "1.0.0"
source = "self"
factory = "my_calendar:factory"

[compatibility]
ntk = ["1.17.0"]
python = ["3.12", "3.13", "3.14", "3.15"]
platforms = ["win32", "linux"]

[[provides]]
id = "my.calendar.read"
version = "1"
operations = { list_schedule = "async" }

[config.time_zone]
type = "text"
required = true
```

ファクトリは既存の登録契約に従います。接続先を選ぶ必要がある場合は設定の役割名を `[dependencies.<役割名>]` で定義し、契約の `id` と `version` を指定します。設定に応じた提供またはPython依存には `when` でbooleanの設定名を使います。 `credential_ref` 型は資格情報への参照を宣言します。[モジュール登録と接続](module-contracts.md)・[定義の全項目](adr/0061-v1.17-adapter-zip-catalog.md)

検査はZIP最大16 MiB、展開サイズ32 MiB、512項目を扱います。ファイルを展開する前にパス、重複、設定型、ファクトリの所在、対応環境を検査します。リフレッシュでは宣言を読み、アダプタの実行は構成の適用時に扱います。[検証](validation/v1.17-adapter-zip-catalog.md)
