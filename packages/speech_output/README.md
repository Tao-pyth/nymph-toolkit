# SO-02　LOCAL の模擬音声出力と検証記録

対象は [#351](https://github.com/Tao-pyth/nymph-toolkit/issues/351)（親 [#349](https://github.com/Tao-pyth/nymph-toolkit/issues/349)、v1.20.0）。[契約仕様1.0](https://github.com/Tao-pyth/nymph-toolkit/blob/3d14de011cae79213f7e61860ef1ed27fea30583/docs/adr/0082-speech-output-adapter.md#so-decisions) の D1〜D7 と [共通試験](https://github.com/Tao-pyth/nymph-toolkit/blob/3d14de011cae79213f7e61860ef1ed27fea30583/docs/adr/0082-speech-output-adapter.md#so-tests) に基づく。設計の正本は [#355](https://github.com/Tao-pyth/nymph-toolkit/pull/355)。統合前にその版と差分を再照合する。

## 接続する人へ

[共有型](src/ntk_speech_output/contract.py) と [模擬ホスト](src/ntk_speech_output/runtime.py) は開発用ソース。配布用の ZIP、実際のセッション照合、Windows の出力先検査は含まない。Core の既定値、公開契約一覧、既存の文字対話を変更しない。

1. 構成を検証するホストだけが `Host` を保持する。許可した構成と両実装の SHA-256、役割と ID、LOCAL 配置を `Plan` に固定する。`Host.startup()` の中で要求側 factory は `register_requester(context)`、出力側は `output_factory(context, config)` を呼ぶ。契約広告には `CONTRACT` を使い、要求側も Core へ稼働状態を通知する。試験構成はフレーム 65,536 bytes、一般 RPC 8 枠。
2. 起動成功後、ホストは実選択、同居コード、セッション、権限と期限、旧作業の安全確認を `seal` で照合する。構成の実測値は信頼済みホストから渡す。未確認の値を画面や通信引数から補わない。登録口は以後閉じる。初期状態はミュート。要求側は `Requester.connect()` で固定先を bind、prepare する。
3. 操作証明はホストの `issue` で発行し、受け取った引数を `Requester.send` で同名操作へ渡す。操作名は `capabilities`、`unmute`、`speak`、`status`、`cancel`、`mute`。解除には直近の禁止版が必要。発話だけはホストが架空例の確定表示を `present` に渡し、明示操作時に `select` で発行する。同一 UI イベントの ID と発生時の発話世代を維持する。表示、出典、用途、ロック、機器の変化はホストが先に `present`、`protect`、`observe` 等で通知する。
4. 返答不明なら同じ発話 ID を新しい証明で照会する。通信側が保持した結果は元の窓口の `collect` で確定後に解放する。古い照会応答は `revision` で識別する。要求側の終了時には `Requester.close()` を呼ぶ。切断だけで取消済みにしない。
5. 隔離からの復旧はローカル管理者の `recover` に限定する。旧 worker・ストリームの終了、固定経路の静止、資源回収の全証拠と、新エンジンでの再列挙が必要。旧結果は不明のまま残す。容量回復は別途、履歴破棄に同意した管理操作 `rotate` で行う。両方ともミュートから再開し、以前の発話を再送しない。

## エンジン実装者へ

[模擬エンジン](src/ntk_speech_output/mock.py) の `fixture` と `Clock` は SO-03 と共有する架空入力・単調時計。通常はホストとエンジンに同じナノ秒時計を渡す。音声 V、同名の機器 A と B を ID で区別する。発話本文を診断やイベントに写さない。

- `start` は無音の準備だけを引き受ける。待機しない。実行スレッドが音声、機器、ロックを再取得し、投入直前に `try_commit(job.key, fresh_probe)` を同期呼出しする。`allow_once` が返れば同じスレッドで直ちに一度だけ投入する。`deny` なら破棄し資源を返す。
- `emit` は発話世代、発話 ID、試行 ID の組ごとに 1 から連番を付ける。受付やキュー投入から出音を推定しない。自然完了には終了と静止の両証拠が要る。停止時は対象を再確認した新しい静止証拠が要る。停止原因の成立時刻から1,000 ms以内に受信し、エンジンが要求を受理した後に生成した証拠だけを採用する。同じ時計値でも受理後と確認できればよい。`request_stop` の戻り値、過去の静止、解放だけでは停止を確定できない。
- SO-03 の `Key`、`Event(key, seq, monotonic_ns, kind, reason=None)`、`request_stop(key)`、`emit(event)` の形は維持する。観測時に共有の `Event` を一度だけ生成し、配送時に作り直さない。LOCAL 内での生成順を保持するため、送信が遅れた過去の静止は停止確認に使えない。
- `requested` と `already_idle` の通常応答では、応答後に生成した静止通知で確認する。応答前に再照合を行う場合や、停止命令の結果が `uncertain` でも対象の受理を確認できる場合は、[模擬実装](src/ntk_speech_output/mock.py) と同様に、同期の `request_stop` 内で対象をラッチした時点の最終採番値を内部の `_accept_stop` に記録する。通知生成とこの記録を同じ短い排他区間で順序付ける。`emit` や機器操作は区間の外で行う。受理を裏付けられない場合は静止と対応付けず、解放だけで終了成功としない。
- [状態遷移](src/ntk_speech_output/_playback.py) と [認可台帳](src/ntk_speech_output/_authority.py) は一つの排他区間で更新する。エンジン側でその中から worker 終了や別スレッドの折返しを待つと停止が遅れる。監視タスクは 25 ms 周期で、試験では仮想時計の境界で明示的にも進める。実環境での最大遅延は未測定。
- `released` は保持した本文と作業参照を破棄した後に一度だけ返す。結果確定までと解放待ちの間は次の仕事を開始できない。終了時に `close` の結果が不明なら回収成功と報告しない。

## 検証記録

2026-12-18、Windows、CPython 3.15.2。基点 `cfb53f13ad1f3fd3e2e2c37c22ef50d80b34d3ac`。作業ツリーの `src` を `PYTHONPATH` に指定した。使用した試験は [音声出力](../../tests/adapters/test_speech_output.py)、[文字対話](../../tests/adapters/test_text_dialogue.py)、[Core 登録](../../tests/core/test_module_contracts.py)。

```powershell
python -S -X utf8 -W error -m unittest tests.adapters.test_speech_output
python -S -X utf8 -W error -m unittest tests.adapters.test_text_dialogue tests.core.test_module_contracts.RegistrationTests
```

| 条件 | 模擬試験で確認した結果 |
|---|---|
| T01〜T03 | 主体の自己申告、未確認出典、権限外の照会を拒否。同一要求 32 本で準備と投入は各 1 回。別内容・別 ID への差替えで追加投入なし |
| T04〜T06 | 開始前取消で投入 0、確定後は対象停止。別スレッドで開始と取消を競合。返答喪失、待機取消、保持結果の回収で自動再送なし |
| T07〜T09 | 停止確認 999 / 1,000 ms は取消確定、1,001 ms は隔離。二重禁止で巻戻しなし。511 / 512 bytes を許可し 513 を拒否。開始 4,999 ms は可、5,000 ms は不可 |
| T10〜T12 | 既定先へ代替せず、表示済みの対象文だけを選択。部分起動と終了を検証。模擬ジョブを回収し、一時保管先に本文・証明の一致なし |
| T13〜T15 | 実 Core の LOCAL で 6 操作を確認。別配置・不一致・二重登録を拒否。入場 1,999 / 2,000 ms、通知逆転、欠落、旧キー、解放遅延を照合 |
| T16〜T18 | 旧作業の安全未確認時は隔離を維持。1,024 組目を受付、1,025 組目を拒否。安全更新後は空台帳・ミュート。証明 56 / 64 個、通常 RPC 8 枠の飽和中も失効。29,999 ms で継続し 30,000 ms で停止要求 |

### 独立レビュー後の追加検証

初版 `18d9f4b1786f77b811d9cd0568ddd34ad5558384` の静的レビューで見つかった R1〜R3 は修正前に試験で再現した。R4 は測定条件を補った。

- R1　停止前に生成され、同じ時計値で停止後に届いた静止通知を保留した。後続の再確認でのみ取消を確定した。
- R2　再生上限と用途期限の各20 ms後にロックを通知し、停止命令より前の静止を除外した。先に到達した期限から1,001 msで隔離した。
- R3　同一の交換候補で復旧を重ね、照会は1回、採用済み候補の解放は0回で、新しい許可での投入を確認した。
- R4　仮想時計の29,999 msから監視周期25 msを進め、停止要求は30,024 ms、検知遅延は24 msだった。実Coreの一般RPCが8枠とも使用中に開始済みの発話を禁止し、999 ms後の再取消でも停止命令は計1回、1,000 msで静止確認した。

### 停止要求の受理と通常終了の再検証

`7312a57e3373666a40098c99a4e03fadba153309` の再レビューに基づき、T07・T12・T15 の試験を補った。修正前には、停止処理に入ってからエンジンが受理するまでに別スレッドで生成した静止が誤採用され、仮想時計が止まったままの通常終了は結果不明になることを再現した。

修正後は同じ時計値の二つの通知から受理後の証拠だけを採用した。開始確定と同じ 0 ns のまま終了しても停止確認と解放が各1回成立し、隔離なしで終了した。受理の裏付けがなく静止通知と解放だけが届く場合は隔離し、終了成功を返さない。R2〜R4 を含む音声出力の31件が成功した。

上記は模擬条件での確認。SAPI、実音声、物理的な静止、実 ZIP での信頼確立、画面結合、性能、配布受入は [#352](https://github.com/Tao-pyth/nymph-toolkit/issues/352)・[#353](https://github.com/Tao-pyth/nymph-toolkit/issues/353)・[#354](https://github.com/Tao-pyth/nymph-toolkit/issues/354) で別途確認する。
