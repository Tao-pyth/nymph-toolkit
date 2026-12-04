# NTK Input Candidate

公式入力候補アダプタのソースです。対応環境、公開契約、設定は `adapter.toml` に記載しています。

リポジトリのルートから `python tools/build_adapter_zip.py input-candidate` で個別ZIPを生成します。ZIPは `ntk.input.prepare/1` だけを提供します。候補台帳とそのSQLiteデータはNTK本体側に残ります。

`method` は `defaults`、`mock_ai`、`ai` のいずれかです。AI方式はResponses APIに固定し、各要求に `{"destination":"responses","fields":["content"]}` の明示許可がある場合だけ本文を送信します。資格情報欄には実値でなく `credential:OPENAI_API_KEY` のような参照を保存します。

既存のwheel直登録から移る場合は、従来の設定値を `[adapters.<module_id>.config]` に移し、接続先と配置は同じテーブルの `dependencies` と `placement` へ明示します。自動設定移行は行いません。
