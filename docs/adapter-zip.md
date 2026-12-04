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
ntk = ["1.17.0", "1.18.0"]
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

v1.19開発候補は入れ子の設定用に `json` 型を追加します。設定値はJSON互換型のみ、rootを1とする深さ16以内、合計4096ノード以内、キー順・空白なし・UTF-8の正規JSONで32 KiB以内です。マニフェストの資格情報欄には最大80文字の表示ラベルを付けられ、構成とロックには資格情報の実値でなく参照だけを保存します。[ADR 0075](adr/0075-v1.19-official-input-candidate-zip.md)

検査はZIP最大16 MiB、展開サイズ32 MiB、512項目を扱います。ファイルを展開する前にパス、重複、設定型、ファクトリの所在、対応環境を検査します。リフレッシュでは宣言を読み、アダプタの実行は構成の適用時に扱います。[検証](validation/v1.17-adapter-zip-catalog.md)

<a id="adapter-configuration"></a>

## 構成を選ぶ

構成ルートに `ntk.toml` を置き、起動するモジュールを名前付きで選びます。 `memory_main` は利用者が既存の構成に登録したMemoryのIDです。

```toml
schema_version = 1

[adapters.document]
package = "ntk.document"
source = "official"
version = "1.18.0"
placement = "process"

[adapters.document.dependencies]
memory_module_id = "memory_main"

[adapters.document.config]
root = "D:/Documents"
enable_pdf = false
```

同じ配布元・ID・版で複数のZIPが見つかった場合は `sha256` を指定します。資格情報型の設定は `credential:名前` で参照します。既存Subsystemの広告を渡して `plan_configuration(catalog, existing=advertisements)` を呼ぶと、依存順と追加・変更・取外しを取得できます。実際の起動と成功した構成の確定は別の操作です。[構成の判断](adr/0062-v1.17-adapter-composition-plan.md)

この例に使う公式配布物は `ntk-document-1.18.0.zip` です。以前の同梱Documentから移す場合は、既存のモジュールID、Memory ID、入力rootとDBを引き継ぎます。[Documentの導入・移行](document.md)

<a id="adapter-start"></a>

## 起動と前回の選択を再現する

基礎構成のファクトリは、Memoryなどの提供側を登録した未起動のHybridGroupを返します。選択されたアダプタを追加したRuntimeは、以下の入口で起動できます。

```powershell
python -m nymph_toolkit.adapter_packages --root 'D:/ntk-config' run --base-factory my_ntk_configuration:make_group
```

Pythonからは `async with start_configuration(catalog, make_group) as active:` を使います。 `active.group` と `active.runtime` を取得でき、終了時に協調停止と一時領域の回収を待ちます。

Runtimeの初期化を確認してから、構成ルートの `ntk.lock` に選択した版とZIPのSHA-256を保存します。異なるアダプタを選ぶには `ntk.toml` を編集して次の起動で適用します。直近の成功構成で起動するには `run --last-successful` またはPythonの `last_successful=True` を指定します。別の対応環境では、同じロック、元のZIP、必要な基礎構成・Python依存を用意します。ZIPや契約が不足していれば理由を返します。[判断](adr/0063-v1.17-adapter-composition-start.md)・[検証](validation/v1.17-adapter-composition-start.md)

<a id="adapter-updates"></a>

## 互換版を準備する

v1.18開発候補では、更新するアダプタごとに配布元と上限版を指定します。更新欄の省略時は手動、既存選択に `sha256` を指定した場合は固定です。

```toml
[sources.official]
repository = "Tao-pyth/nymph-toolkit"

[updates.document]
source = "official"
policy = "auto-compatible"
before = "1.19.0"
```

```powershell
python -m nymph_toolkit.adapter_packages --root 'D:/ntk-config' prepare-updates
```

指定リポジトリの公開Releaseで基準ZIPの版とSHA-256を照合し、同じ契約・設定・依存と保存形式を宣言した上位版を探します。最新Releaseが未対応なら過去Releaseも調べます。準備できた版、確認が必要な理由、取得失敗が結果に入ります。ZIPをカタログへ保存し、準備した更新を `ntk.pending` に記録します。

公開索引は64 KiB、Release一覧は1 MiB、候補ZIPは16 MiBが上限です。いずれかを超える応答は拒否し、候補データ・`ntk.toml`・成功ロックへ部分保存しません。

配布者は複数ZIPと一緒に `ntk-adapter-index.json` を一件添付し、配布物ID・版・添付名・SHA-256・対応NTK・保存形式・移行の有無を宣言します。[索引の契約](adr/0068-v1.18-adapter-release-index.md)・[検証](validation/v1.18-adapter-release-index.md)

公式Document・Web・Text Interaction・Input CandidateのZIPと索引は、開発候補のソースから `python tools/build_adapter_zip.py document web text-interaction input-candidate --out-dir dist/adapters --index` で生成できます。Webの `allowed_origins` には `text_list` 型を使用します。Text Interactionのように同じ接続先が複数契約を提供する必要がある場合は、依存宣言の `also` に追加契約のIDと版を指定します。[Webの導入と移行](interaction.md#web-adapter-zip)・[Textの導入と移行](interaction.md#text-interaction-zip)・[Input Candidateの導入と移行](interaction.md#input-candidate-zip)

通常の次回起動では、同じ `ntk.toml` に対応する準備を再検査して適用します。全部の初期化に成功すると、新しい版とSHA-256、取得元とReleaseを `ntk.lock` に確定します。構成を編集した場合は編集後の選択が優先されます。

新規版の初期化に失敗した場合は、前回の成功ロックを使う `run --last-successful` で以前の版を明示起動できます。準備済みZIPを失った場合は、エラーに示された配布物・版とハッシュを確認します。[適用と回復の判断](adr/0069-v1.18-apply-prepared-adapters.md)・[検証](validation/v1.18-adapter-update-application.md)
