# NTK Input Candidate

公式入力候補アダプタのソースです。対応環境、公開契約、設定は `adapter.toml` に記載しています。

リポジトリのルートから `python tools/build_adapter_zip.py input-candidate` で個別ZIPを生成します。ZIPは `ntk.input.prepare/1` だけを提供します。候補台帳とそのSQLiteデータはNTK本体側に残ります。

`method` は `defaults`、`mock_ai`、`ai` のいずれかです。AI方式はResponses APIに固定し、各要求に `{"destination":"responses","fields":["content"]}` の明示許可がある場合だけ本文を送信します。資格情報欄には実値でなく `credential:OPENAI_API_KEY` のような参照を保存します。

既存のwheel直登録からの移行では、準備Adapterの直接登録だけを外し、台帳の `preparation_module_id` と同じモジュールIDを `[adapters.<module_id>]` で選びます。従来の設定値は `[adapters.<module_id>.config]` へ手動で写し、接続先と配置は同じテーブルの `dependencies` と `placement` に明示します。AI方式は旧 `provider = "responses"` を除き、`enable_ai = true` と資格情報参照 `api_key_ref = "credential:OPENAI_API_KEY"` を設定します。旧 `provider = "codex"` の設定はこのResponses API専用ZIPへ移行せず、従来wheelの直接登録を維持します。台帳AdapterとSQLiteのパス、準備モジュールIDは維持し、移行前の候補を `get_candidate` で確認してから必要な候補だけ採用します。自動設定・台帳移行は行いません。停止、バックアップ、起動後の照合を含む手順は[移行ガイド](../../docs/interaction.md#input-candidate-zip)を参照してください。
