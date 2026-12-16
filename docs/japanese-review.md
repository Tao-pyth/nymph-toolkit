# 日本語教材候補と教師の判断

v1.16の開発候補では、提出者が未知語、曖昧な解釈、誤った注釈を教材候補として登録します。候補の出典は既存Memoryの原文です。教師は内容と想定版を読んで、承認または却下します。

## 構成

1. Cognitionに基本の `path`・`memory_module_id` と別DBの `japanese_path`、`enable_japanese_review: true` を設定します。基本の `COGNITION_CONTRACT` に加え、日本語用の `COGNITION_JAPANESE_CONTRACT` と審査用の `COGNITION_REVIEW_CONTRACT` を広告します。他に有効な機能の広告も維持します。
2. 教師入力を `nymph_toolkit.adapters.teacher_input:review_factory` で登録します。設定は `{"cognition_module_id": "cognition"}`、広告は `TEACHER_REVIEW_CONTRACT`、依存先は設定と同じCognitionのIDです。両契約は `nymph_toolkit.contracts.japanese_review` にあります。
3. 操作するモジュールは設定した教師入力のIDを選び、`TEACHER_REVIEW_KEY` に接続します。

## 操作と結果

`python examples/teacher_input_demo.py --review` を実行すると、一時環境のMemoryに「猫が紙をきる」を保存します。「きる」の基本形を「切る」とする読みを提案し、保留中は未教示であること、明示承認後に受領結果と教材の指紋が一致することを確認します。終了時にRuntimeが停止します。[最小動作例](../examples/teacher_input_demo.py)

| 操作 | 入力と効果 |
|---|---|
| `propose` | `candidate_id, record_id, *, reason, annotation, expected_revision`。候補を保留として保存 |
| `get_candidate` | `candidate_id`。保留、承認、却下と出典・注釈・学習結果を照会 |
| `decide` | `candidate_id, *, decision`。 `approve` で教材へ反映、`reject` で却下を記録 |

`annotation` は教師入力と同じ表層形・基本形の組です。 `reason` は `unknown_word`、`ambiguous`、`teacher_correction` のいずれかです。 `expected_revision` は新規教示では `None`、訂正では現在の注釈版を指定します。注釈版は [既存の教師入力](interaction.md) で照会できます。

v1.18では保留中の候補を承認する際に原本を再取得します。置換・論理忘却された原本では `memory.inactive`、提出時と指紋が異なる原本では `review.conflict` を返します。どちらも候補は保留のまま、教材と訂正履歴は変わりません。却下と決定済みの判断の再送は、原本が失効した後も可能です。

同じ候補IDと同じ内容を提出すると現在の結果が返ります。決定済みの候補に同じ判断を指定すると、その時に保存した結果を取得できます。候補が存在しない、別の判断が確定済み、教材の版が進んだ、容量に達した場合はそれぞれのエラーを返します。結果が不明な場合は `get_candidate` で確認します。承認の途中で保存に失敗すると、候補は保留のままで教材と訂正履歴の更新は取り消されます。

教材の上限は256例、訂正履歴は4096件、候補は判定済みを含め512件です。前の記録を保持します。原文や対象の抽出は利用者が明示し、対話から教材候補へ移す際も原文IDを指定します。[ADR 0054](adr/0054-v1.16-japanese-review.md)

自作側では候補の表示、入力画面、教師の判断を集める方法を変更できます。起動時の登録に使う契約と3操作の署名をそろえ、設定したCognitionに接続します。応答を失った場合は元の候補IDで照会し、停止時は受け付けた転送を待ってからリンクを閉じます。Cognitionは保存した受領結果と教材・訂正履歴が食い違うDBの起動を拒否し、記録を保全します。
