# 入力候補の期限・明示採用・来歴

v1.17の開発候補では、既存の前処理で作った候補を台帳に置きます。採用前の候補には期限があり、利用者が採用したときに派生したレコードをMemoryに保存します。[既存の入力準備](adr/0033-input-candidate-contract.md)

## 構成

ファクトリは `nymph_toolkit.adapters.input_candidate:ledger_factory`、広告には `nymph_toolkit.contracts.input_candidate.INPUT_LEDGER_CONTRACT` を加えます。台帳の構成例です。

```json
{
  "path": "D:/ntk-data/candidate-ledger.db",
  "preparation_module_id": "prepare",
  "memory_module_id": "memory",
  "ttl_seconds": 300,
  "retain_original": false
}
```

`path` は専用SQLiteの絶対パスです。準備とMemoryには既存のファクトリを使い、台帳の依存先と設定のIDを揃えます。TTLは1〜86400秒で、候補準備後の保存時点から進みます。

## 操作

| 操作 | 入力と結果 |
|---|---|
| `stage` | 候補IDと既存の `prepare` 要求。準備が成功した場合は `staged`、期限・来歴・採用予定のレコードを取得 |
| `get_candidate` | 候補ID。状態、来歴、保持した原文、採用後のMemory IDを照会 |
| `adopt` | 候補ID。期限内の候補のMemory保存を明示実行し、採用済みの結果を取得 |

要求の許可は既存の準備契約に従います。台帳に保存する来歴は方式、設定版、モデルID、取得方式、出典、各項目の由来、入力本文・派生レコードのハッシュを含みます。 `retain_original=true` なら変換前本文を候補IDで照会できます。採用後の派生本文は返却されたMemory IDで取得します。

同じ候補IDと同一要求は現在の状態を返し、異なる要求の場合は競合になります。期限を過ぎた保留候補は次の参照時に `expired` となり、本文を削除します。期限切れの来歴は確認できます。採用中の応答が不明なら、`get_candidate` でMemoryとの一致を確認できます。結果が見つからない間は `adopting` を返し、同じ書込を繰り返しません。

候補IDは128 UTF-8バイト以内、要求は正規JSONで32768バイト以内、台帳は4096件までです。期限切れや採用済みの来歴も含みます。[具体的な判断](adr/0056-v1.17-input-candidate-ledger.md)

## 自作アダプタから利用する

同版のsdistから `python examples/input_candidate_demo.py --ledger` を実行します。[最小例](../examples/input_candidate_demo.py)は合成文書1件とオフラインの準備先を使い、`stage` で準備し、`adopt` の明示操作で保存して、同じ候補IDで受領結果を照合します。

自作側は準備元・Memory・保持期間・原文保持を設定できます。Coreへの広告とハンドラ登録は同じ契約に揃え、依存IDは設定と起動順で一致させます。台帳の初期化後に受付を公開し、停止時は受付済みの処理と接続を回収します。応答が途絶えたら候補IDで照会します。保存した本文・派生記録と指紋が食い違うと `candidate.storage` を返し、当該候補を保持します。

## 期限をまたぐ書き込み待ち

現行版では採用要求が期限内でも、書き込み待ちの間に期限が過ぎてから採用される場合があります。呼び出しの取消だけでは、受け付けた登録や採用が取り消されたと判断できません。候補IDで結果を確認してください。

[ADR 0056の追補](adr/0056-v1.17-input-candidate-ledger.md)で、すべての候補について待機後に期限を判定し直す方針を採用しました。実装と受入はこれからです。
