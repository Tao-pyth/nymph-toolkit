# NTK Document

公式Documentアダプタのソースです。対応するNTK、配置、依存と提供契約は `adapter.toml` に記載しています。

利用者向けの個別ZIPは、リポジトリのルートから `python tools/build_adapter_zip.py document --out-dir dist/adapters` で生成できます。導入と移行は[Documentの使い方](../../docs/document.md)を参照してください。

独立Pythonパッケージは直接登録の移行確認や単体試験に利用できます。ZIPとして起動する環境では、同名のPythonパッケージを別途インストールせず、NTKにより選択されたZIPを使用します。
