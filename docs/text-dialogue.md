# 文脈付きの短い日本語対話

v1.15の開発候補では、テキスト対話アダプタが入力を受け、設定で選んだCognitionが同じ会話内の発話から根拠を選びます。Cognitionには教師が教えた分節語彙と述語の基本形・時制・否定を用意します。[短文構造の設定](cognition.md#japanese-structure)・[教師入力](interaction.md)

## 最小の実行例

`python examples/teacher_input_demo.py --dialogue` を実行すると、一時ディレクトリにMemoryとCognitionを用意し、「犬が魚を食べた」を明示教示します。対話には「魚を犬が食べた」を送り、次の「何をした？」が最初のターンを引用することを確認します。最後にRuntimeが停止し、一時データが片付きます。[実行例](../examples/teacher_input_demo.py)

## 構成と呼出し

1. Cognitionの既存設定に `japanese_path`、`japanese_predicates`、`enable_japanese_dialogue: true` を設定し、日本語分節の `COGNITION_JAPANESE_CONTRACT`、短文構造の `COGNITION_STRUCTURE_CONTRACT`、対話の `COGNITION_DIALOGUE_CONTRACT` を広告します。短文構造を導入済みの構成では、既存の広告に対話契約を追加します。
2. Adapterのファクトリに `nymph_toolkit.adapters.text_dialogue:factory` を指定します。設定は `{"cognition_module_id": "cognition"}`、広告は `TEXT_DIALOGUE_CONTRACT`、依存先には選定したCognitionのIDを設定します。両契約は `nymph_toolkit.contracts.text_dialogue` から取得できます。
3. 運用側のモジュールがAdapterの `TEXT_DIALOGUE_KEY` を選んで接続します。会話IDとターン番号は運用側が指定します。

```python
await client.bind(TEXT_DIALOGUE_KEY, "dialogue", timeout=5)
link = await client.prepare(TEXT_DIALOGUE_KEY, timeout=5)
try:
    first = await link.acall(
        "submit_turn", "session-1", turn=1, text="虫を猫が食べた", timeout=10,
    )
    answer = await link.acall(
        "submit_turn", "session-1", turn=2, text="何をした？", timeout=10,
    )
finally:
    await link.close()
```

この例で発話を解釈できる構成では、`first["status"]` は `acknowledged`、`answer["status"]` は `answered` です。 `evidence` は原文、元のターン番号、行為者・対象・行為・否定・時制を含みます。

自作側では入力画面や会話IDの割当を変更できます。提供する操作の署名と広告をそろえ、初期化中に `context.provide` で登録します。受付中の処理が終わってから接続を閉じると、停止直前に受理したターンの処理を完了できます。指定したCognitionに空きがなければ一時利用不可を返します。[モジュール契約とライフサイクル](module-contracts.md)

## 入力と応答

| 入力 | 応答 |
|---|---|
| 「何をした？」「何をする？」 | 同じ会話の過去・非過去に該当する発話を参照 |
| 「その人は何をした？」「誰がそれをした？」 | 直近で確定した行為者または対象に絞って参照 |
| 該当する発話が複数 | `clarify` で番号・行為者・対象・原文を返し、確認を待つ |
| 「2番」などの確認 | `answered` で選ばれた発話の原文と根拠を返す |
| 未知語・対応外の構造・根拠なし | `insufficient_evidence` と理由を返す |

対象は4種類の質問と番号による確認です。会話IDは128 UTF-8バイト以内、本文は空白なしの64 UTF-8バイト以内です。1起動につき64会話、1会話につき24ターンで、ターンは1から連続します。停止・再起動すると会話を開始し直します。教師語彙は既存の保管を利用します。

複数のCognitionを使う場合も、LOCALとPROCESSを合わせて同じRuntimeの64枠を共有します。選定した提供元が会話IDと根拠を管理します。別の提供元で同じIDを使って新しい会話を始めると、もう1枠を使います。別のRuntimeにはそれぞれ64枠があります。

受理済みの最終ターンと同じ番号・本文を送ると同じ結果を取得できます。古い番号、同じ番号の異なる本文、番号の飛びは `dialogue.turn_conflict`、会話数の上限は `dialogue.capacity`、入力値の不正は `dialogue.invalid` です。通信の取消や応答喪失で受理の有無が分からないときは、同じRuntimeで次のターンを送る前に、呼出元が同じ会話ID・番号・本文を明示して送れます。すでに受理されていれば保存した応答が返り、未受理ならそのターンを初めて適用します。再起動後には以前の受領結果を取得できません。[判断と検証](adr/0053-v1.15-japanese-dialogue.md)

自作の対話アダプタは、最小例と同様に指定した提供元へ転送します。Cognitionに代わる対話提供元を自作する場合、任意能力 `context.runtime_slots` の型は `nymph_toolkit.contracts.runtime_slots.RuntimeSlots` です。広告した契約と上限64を指定し、空き確認後に初回応答を準備します。`claim` が成功してから受領結果を返します。最後の1枠で競合したら仮の応答を破棄し、取得結果が不明なら同じ不透明なトークンを `owns` で照会します。既存会話の照会・継続では追加の枠を使いません。

## 今後の経験参照

現在の番号選択は同じ会話の発話を参照します。将来、過去の経験を選べるようにするときは、選んだ根拠だけを回答前に確認します。元の記録が改訂・忘却された場合や見つからない場合は、別の記録に置き換えずに聞き直します。[ADR 0053の追補](adr/0053-v1.15-japanese-dialogue.md)で採用した設計で、現行の対話には未実装です。
