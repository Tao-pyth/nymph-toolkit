# 出典付き観測と短文の照合（v1.14開発候補）

教師はMemoryの原文IDと観測のIDを指定して照合します。観測入力は出典・発生時刻・観測内容をMemoryへ保存し、Cognitionが行為者、対象、行為、否定を比較します。[ADR 0052](adr/0052-v1.14-event-alignment.md)

| 機能 | factoryと設定 | 契約 |
|---|---|---|
| 観測入力 | `nymph_toolkit.adapters.event_observation:factory` と `memory_module_id` | `ntk.event.observation/1` |
| Cognitionの照合 | 既存のCognitionに述語設定と `enable_observation_alignment: true` | `ntk.cognition.japanese.observation_alignment/1` |
| 教師の照合入口 | `nymph_toolkit.adapters.teacher_input:alignment_factory` と `memory_module_id`、`observation_module_id`、`cognition_module_id` | `ntk.teacher.event_alignment/1` |

契約定義は `nymph_toolkit.contracts.event_observation` から取得できます。各機能を広告し、Coreが管理する接続を選択します。[Cognitionの述語設定](cognition.md#japanese-structure)

通常のwheelを導入した環境で、同版のソース配布に含まれる次の例を実行できます。一時フォルダーでMemory、述語を設定したCognition、教師入力、観測入力、照合入口を登録します。合成原文を保存・教示し、出典付きの観測を保存して照合した後にRuntimeを停止します。

```powershell
python examples/teacher_input_demo.py --event-alignment
```

自作の入力画面では、観測値の取得元と教師が選ぶIDを変更できます。原文と観測にはそれぞれの出典と時刻を付けます。Cognitionの述語設定と提供契約を一致させ、照合入口の設定でMemory・観測入力・Cognitionの提供先を指定してください。[登録例](../examples/interaction_setup.py)・[照合の実行例](../examples/teacher_input_demo.py)

まず、利用者が記録ID、発生時刻、出典を指定して観測を保存します。ここでは接続済みの `observations` と `teacher` を使います。

```python
observed = await observations.acall(
    "record", "event-001",
    event={"actor": "犬", "target": "魚", "action": "食べる", "negated": False},
    source="fixture:events/001",
    occurred_at="2026-12-03T09:10:00+09:00",
    timeout=5,
)
# 保存の応答が途切れたときも、この読取で同じIDの出典・時刻・内容を確かめる。
current = await observations.acall("get_observation", "event-001", timeout=5)
result = await teacher.acall("compare", "text-001", "event-001", timeout=20)
```

保存後の応答を受け取れなかった場合、書込みは確定していることがあります。上の `get_observation` は読取専用です。受け取ったID・出典・発生時刻・観測内容を提出内容と照合します。明示的に同じIDを再登録すると、既存内容と一致する場合はその記録が返り、未登録なら保存されます。通信・保存の失敗は呼出元で確認できます。

照合の原文IDは、Memoryに保存した短い日本語文のIDを使います。観測は行為者・対象・基本形・否定を含み、発生時刻はMemoryのUTC表記で返ります。照合では、原文と観測の記録ID、出典、fingerprintと、食い違いがあるときはその項目を取得できます。文の時制と発生時刻はそれぞれ参照できます。

| 結果 | 意味 |
|---|---|
| `matches` | 4項目が一致 |
| `differs` | 食い違う項目と両方の値 |
| `missing_observation` | 指定した観測記録が見つからない |
| `insufficient_evidence` | 文の語彙や構造がこの照合の条件を満たさない |
| 業務・通信結果 | 原文不在、観測形式違い、ストレージ障害、処理中などの照合結果 |

照合結果は明示した二つのIDに対して返ります。Memoryの原文と観測の出典は保持します。観測の実機取得は別の工程で確認します。[B14-02の検証](validation/v1.14-event-alignment.md)
