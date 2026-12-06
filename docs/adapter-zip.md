# アダプタZIPの導入規格

v1.17の開発候補では、公式形式・自作・第三者のZIPを、構成ルートの `adapters/inbox/` へ置いて検査します。NTKを入れたPython環境で実行します。

```powershell
python -m nymph_toolkit.adapter_packages --root 'D:/ntk-config' refresh
```

JSONの `installed` に配布物ID、版、配布元を示す作者のラベル、ZIPのSHA-256、格納先、宣言が入ります。 `rejected` は対象ファイルと理由を返します。元のZIPはinboxに残ります。格納先は `adapters/packages/<package>/<version>/<sha256>/` です。後から同じZIPを入れ直すと同じハッシュを返します。

## 作者向けの最小例

ZIPに `adapter.toml` と `src/my_calendar/__init__.py` を入れます。 `src/` にはアダプタの実装・関連資産を置きます。任意の `README.md` と `LICENSE` はZIP直下に置けます。

[自作Calendarのソース](../examples/custom_calendar/src/my_calendar/__init__.py)と[対応する宣言](../examples/custom_calendar/adapter.toml)は以下の設定で動作します。ファクトリは設定を検証して `my.calendar.read/1` を登録し、初期化後に受付を公開します。作者は予定の取得元を差し替えられます。公開済みの操作名・非同期の呼出し方・結果形式を保ち、開いた資源は初期化失敗と停止の両方で回収してください。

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

公式Webは `ntk-web-1.18.0.zip` として同じinboxへ追加します。Documentと併用するときも、Memoryの接続先と許可originを個別に設定します。

```toml
[adapters.web]
package = "ntk.web"
source = "official"
version = "1.18.0"
placement = "process"

[adapters.web.dependencies]
memory_module_id = "memory_main"

[adapters.web.config]
allowed_origins = ["https://example.org", "http://127.0.0.1:8080"]
```

移行時は従来のWebモジュールID、Memory ID、許可originを保ちます。許可originは1〜32個の非空文字列で、各値を従来どおりscheme、host、portで照合します。[ADR 0070](adr/0070-v1.18-official-web-zip.md)・[検証](validation/v1.18-official-web-zip.md)

公式Text Interactionは `ntk-text-interaction-1.18.0.zip` として追加します。以前のText Interaction登録で使ったモジュールID、Memory/Cognitionの接続先、DBを引き継ぎます。Cognitionには学習と訂正の両契約を広告し、Webを選ばない構成でもTextを利用できます。

```toml
[adapters.text]
package = "ntk.text_interaction"
source = "official"
version = "1.18.0"
placement = "local"

[adapters.text.dependencies]
memory_module_id = "memory_main"
cognition_module_id = "cognition_main"
```

Web取得とText学習を組み合わせる場合は、両ZIPで同じMemory IDを指定します。取得しただけでは学習せず、Textの `learn` を明示して実行します。[Textの導入と移行](interaction.md#text-interaction-zip)・[ADR 0071](adr/0071-v1.18-official-text-interaction-zip.md)・[検証](validation/v1.18-official-text-zip.md)

公式Document・Web・Text Interaction・Input Candidate ZIPと公開索引を、開発候補のソースからまとめて生成できます。

```powershell
python tools/build_adapter_zip.py document web text-interaction input-candidate --out-dir dist/adapters --index
```

<a id="adapter-start"></a>

## 起動と前回の選択を再現する

基礎構成のファクトリは、Memoryなどの提供側を登録した未起動のHybridGroupを返します。選択されたアダプタを追加したRuntimeは、以下の入口で起動できます。

```powershell
python -m nymph_toolkit.adapter_packages --root 'D:/ntk-config' run --base-factory my_ntk_configuration:make_group
```

公式Documentと自作Calendarを組み合わせる[実行例](../examples/custom_adapter_demo.py)には、Memoryと要求元を登録する `base_group` も含まれています。v1.17の本体wheelをクリーン環境に導入し、同版のsdistを展開したディレクトリで実行します。

```powershell
python tools/build_adapter_zip.py document --out-dir dist/adapters
python examples/custom_adapter_demo.py --adapter-zip dist/adapters/ntk-document-1.17.0.zip
```

実行例は一時構成にDocumentを手動リフレッシュで導入し、自作ZIPをinboxへ追加します。次の起動で両者を選択し、UTCの予定を読み、合成文書をMemoryへ1件保存します。終了後のリフレッシュでも同じ2つの配布物を照合できます。

Pythonからは `async with start_configuration(catalog, make_group) as active:` を使います。 `active.group` と `active.runtime` を取得でき、終了時に協調停止と一時領域の回収を待ちます。

Runtimeの初期化を確認してから、構成ルートの `ntk.lock` に選択した版とZIPのSHA-256を保存します。異なるアダプタを選ぶには `ntk.toml` を編集して次の起動で適用します。直近の成功構成で起動するには `run --last-successful` またはPythonの `last_successful=True` を指定します。別の対応環境では、同じロック、元のZIP、必要な基礎構成・Python依存を用意します。ZIPや契約が不足していれば理由を返します。[判断](adr/0063-v1.17-adapter-composition-start.md)・[検証](validation/v1.17-adapter-composition-start.md)

## 登録したReleaseから互換候補を準備する

v1.18開発候補では、配布元と更新方針を `ntk.toml` に記録し、利用者がコマンドを実行したときだけ公開索引を照会します。更新欄を省略したアダプタは手動、既存選択に `sha256` を指定したアダプタは固定です。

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

選択中のZIPを同じRelease索引で照合し、現在のNTK版と上限版を満たす候補の契約、設定、依存、保存形式、SHA-256を確認します。最新Releaseが非対応なら過去Releaseも探索します。結果には準備済み、手動、固定、確認が必要、取得失敗を含めます。上限は索引64 KiB、Release一覧1 MiB、候補ZIP16 MiBで、超過応答は候補に保存しません。実行中の構成や成功ロックは変わりません。準備したZIPと構成指紋は `ntk.pending` に記録します。通常の次回起動はネットワークへ接続せず、同じ `ntk.toml` に対応する候補を再検査し、全アダプタの初期化が成功した場合だけ `ntk.lock` を更新します。構成を編集した場合は候補を適用しません。新規版で起動できないときは、`run --last-successful` で前回成功構成を明示起動できます。[ADR 0068](adr/0068-v1.18-adapter-release-index.md)・[ADR 0069](adr/0069-v1.18-apply-prepared-adapters.md)・[検証](validation/v1.18-adapter-update-application.md)


## Input Candidateの個別ZIP

開発候補の `ntk-input-candidate-1.19.0.zip` は `ntk.input.prepare/1` の実装を配布します。候補台帳・SQLite・Memoryは本体wheelに残ります。従来のwheel直登録から移行するときは、同じmodule ID、台帳DBパス、Memory接続を保ち、停止状態で構成を手動更新します。詳細は[Input Candidateの導入と移行](interaction.md#input-candidate-zip)・[ADR 0075](adr/0075-v1.19-official-input-candidate-zip.md)・[検証記録](validation/v1.19-input-candidate-zip.md)を参照してください。
