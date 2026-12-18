# ADR 0082 発話アダプタによるローカル音声出力

2026年12月16日。**基礎実装の並行開発方針を採用。** 対象は [v1.20.0](https://github.com/Tao-pyth/nymph-toolkit/milestone/30) の独立した[親課題 #349](https://github.com/Tao-pyth/nymph-toolkit/issues/349)。実装、Windows実機受入、正式公開はいずれも未完了。

2026年12月17日。**[SO-01 #350](https://github.com/Tao-pyth/nymph-toolkit/issues/350) の契約仕様1.0を確定。** メンテナーがD1〜D7を採用し、実装詳細を委任した。SO-02とSO-03は同じ内部契約で並行着手できる。発話出力は未実装で、現行の公開APIには含まれない。

[採用判断](#so-decisions) ・ [認可](#so-authorization) ・ [6操作](#so-operations) ・ [状態・期限](#so-state) ・ [エンジン境界](#so-engine) ・ [Windows](#so-windows) ・ [共通試験](#so-tests) ・ [作業分担](#so-ownership)

## 解決する問題

利用者が画面で選んだ日本語の返答を、指定した機器から一度だけ聞き、途中でも停止できるようにする。[短い対話](0053-v1.15-japanese-dialogue.md)は同じ最終ターンの照会に同じ結果を返す。照会のたびに発声すると、通信結果を確かめただけで同じ声が重なる。また、回答の `reply` 自体が過去の原文を引用する。根拠欄を取り除いても、引用部分には元の利用制限が残る。

[Vision](../vision.md)が許容する補助技術として音声合成を使う。語彙・意味・文法の獲得、返答の構築、発話を選ぶ判断を音声エンジンへ渡さない。

## 決定と責務

| 所有者 | 今回の責務 |
|---|---|
| Cognition とテキスト対話 | 現行の応答と根拠を返す。`submit_turn` の署名・再照会・会話状態を維持する。 |
| 要求側 | 表示した返答と出典の有効性を確認し、利用者の今回の操作を特定の本文と出力先に結び付ける。将来自発的に話す時機と優先順位は Nymph 側の Agency が選ぶ。 |
| Core | [認可した接続](0015-core-authorized-direct-communication.md)と実行を管理する。発話の価値判断や音声処理は持たない。 |
| Speech Output Adapter | [ADR 0081](0081-adapter-capability-and-action-policy.md)に従い操作と状態を区別する。開始直前の条件を確認し、合成・再生・停止・資源回収と結果報告を担う。 |

初期対象は Windows 11。SAPI を交換可能な最初のエンジンとし、[個別ZIP](0061-v1.17-adapter-zip-catalog.md)で提供する。OS音声と追加のPython依存を本体の必須依存にしない。音声が無効・未導入・一時利用不可でも、既存の文字対話を使えるようにする。

## 一回の発話をどう扱うか

1. 既定は無音。まず架空の固定対話を使う。利用者が表示中の返答を選んだら、要求側が起動世代・提供元・会話・ターン・表示版・出力機器と一回の許可を対応させ、発話IDを発行する。単なる再照会は発話操作を発生させない。
2. `answered` は引用元まで読み上げ可能な `reply` に限る。`clarify` は質問文だけを読み、候補は画面に残す。`insufficient_evidence` は表示した説明だけを対象とし、受領通知、根拠欄、内部診断は除く。権限や出典が不明なら読み上げを見送る。
3. 認可済みの要求元から受け付け、発話の直前に本文の現在性、用途・期限、許可の世代、指定機器、ミュート、ロック状態を再確認する。呼出元が自由に設定できる許可フラグだけでは認めない。確認できない場合は開始しない。Desktop観測の導入は前提にしない。
4. 同時再生は1件。同一ID・同一要求は状態を返し、内容や出力先のすり替えを拒否する。意図的にもう一度聞く操作には新しい許可とIDを使う。RPCの要求IDと発話IDは分ける。通信期限超過は停止の証拠にならず、結果不明の要求を自動で再送しない。
5. 取消・撤回・ミュート・ロック・出力先消失・終了では未開始分を破棄し、再生中なら停止を要求する。停止を確認できるまで次を鳴らさず、確認不能なら結果不明とする。遅れて届いた完了通知で取消を覆さない。解除、再接続、復帰、再起動で過去の発話を再生しない。
6. 本文・音声・引用元の原文をログや永続台帳に残さない。必要最小限の状態と失敗理由を返す。再生完了は利用者の理解、記憶への保存、学習の許可を意味しない。

## SO-01 契約仕様1.0

**並行作業の分界**　[SO-02 #351](https://github.com/Tao-pyth/nymph-toolkit/issues/351) が「この一件を開始してよいか」と唯一の発話台帳を所有する。[SO-03 #352](https://github.com/Tao-pyth/nymph-toolkit/issues/352) は指定機器を固定し、開始の最終判定を通ってからエンジンを一度だけ呼び、観測できた事実を返す。両者は第5節の内部インターフェースと第7節の試験表で接続する。

**読み方**　第1節で決定の出所、第2〜4節で要求元とAdapterの契約、第5節で両実装の接点、第6節でWindowsの停止証拠、第7節で共通試験を定める。第8節は着手と受入の区分を示す。文書版1.0、通信契約版`1`、開発段階v1.20.0、実際の配布版は別々に管理する。

<a id="so-decisions"></a>

## 1　根拠と決定の区分

12月16日の[設計記録](https://github.com/Tao-pyth/nymph-toolkit/pull/355)に基づく方針は上記のとおり。12月17日の追加決定を以下に記す。

| 区分 | 照合結果 |
|---|---|
| 照合したCore | レビュー時のGitHub main と PR base は [06cb991](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/module-contracts.md) で一致。現行の安定APIは [ADR 0026](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/adr/0026-v1.0-core-connection-contracts.md) と [contracts-v1.json](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/contracts-v1.json) に従う。発話用の公開契約はまだない。 |
| メンテナー決定 | 2026年12月17日にD1〜D7の推奨内容を全て採用。下表の方針を固定し、実装詳細を委任。 |
| 委任に基づく決定 | 本書の型、内部関数、権限名、例外の優先順、発話世代更新、依存版、試験手順を両担当が共有する。変更が必要なら影響を両担当で照合し、承認済み方針を変える場合はメンテナー判断に戻す。 |

| 決定 | 採用内容 | 照合する試験 |
|---|---|---|
| D1 | 発話経路は信頼済みLOCALの要求元1・出力先1に限定。Core公開契約を維持 | T01、T11、T13 |
| D2 | ホストが一回許可を発行し、Adapterが開始直前に検証・消費 | T01〜T04、T14 |
| D3 | 開始確定・取消・完了を順序付け、先に確定した事実を保持 | T04〜T06、T15 |
| D4 | エンジンと指定経路の静止を確認。SAPIの成立性を最初に検証 | T07、T10、T15、実機 |
| D5 | 不明な発話結果は保持し、出力機能はミュートで安全復旧してから明示解除 | T07、T08、T16 |
| D6 | 本文512 UTF-8バイト、同時1件、待機0件、1,024組で新規拒否。期限と容量は第4節 | T03、T05、T07、T09、T17、T18 |
| D7 | 禁止事項は0件。実機性能は測定前に固定した暫定目標で評価 | T01〜T18、第7節の実機測定 |

自動発話・自発発話、情動制御、発音学習、一時停止からの再開、Discord送話、クラウド合成は初回に含めない。Desktop観測やSelf-Modelの導入も要求しない。

<a id="so-authorization"></a>

## 2　認可経路と発話対象

### 2.1　Coreが保証する範囲

[ADR 0015](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/adr/0015-core-authorized-direct-communication.md)・[0019](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/adr/0019-v0.4-connections.md) に従い、要求側が `candidates` から明示した提供元を選び、`bind` で要求元と契約ごとに固定する。`prepare → DirectLink.acall` または `CoreClient.invoke` を使う。起動中に他の提供元へ切り替えない。Registry、`requires`、候補掲載、Usage、機器列挙、接続成功は発話権を与えない。

**現行の制約**　[HybridGroup](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/core/hybrid.py#L354-L377) は接続元を知っているが、[ModuleNode.invoke](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/core/_module_node.py#L144-L172) は `handler(*args, **kwargs)` だけを呼ぶ。[LOCALの直接経路](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/core/_hybrid_client.py#L108-L139) も同じ。[公開Context](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/contracts/modules.py#L55-L96) の `module_id` と `generation` は自モジュールの値で、[世代はサービスごと](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/core/hybrid.py#L31-L42) に作られる。要求に入れた `caller_id`、`allowed=true`、Core内部のroute参照のいずれにも依存できない。

### 2.2　初回の信頼範囲と発行者

1. **配置の固定**　発話の要求側と出力Adapterは同一の信頼済み起動アプリ内の LOCAL 各1個、対話先の配置は既存どおり。ホストが起動ごとに発話専用の認可台帳をメモリに作る。ユーザーセッション、許可した要求元と出力先のモジュールID・各起動世代、選択した実装をホストが照合する。LOCAL内の任意の悪意あるPythonコードを隔離する保証はない。
2. **発行・照合を分離**　ホストが発話専用の認可部品を所有する。発行口は信頼済みの画面操作受付部だけが持ち、出力Adapterには対象世代の検証・消費口を渡す。任意のIDを指定して発行口を得る公開関数、JSON設定へのオブジェクト注入、Core内部の変更、別のモジュール間RPC、共有キューによる本文・発話命令の転送は禁止。6操作と結果はCore認可経路を通す。
3. **操作ごとの証明**　ホストが実際のログインセッションと権限を検証し、発話・解除時は直近の明示操作も確かめる。その上で主体・要求元・宛先・各世代・操作名・引数の照合値・期限に結び付いたランダムな `proof` を発行する。受信側は台帳から主体を復元し、同じ操作と証明自身を除く全引数に限って一度消費する。証明は短命の委譲権限で、Coreが送信者を署名した証拠にはならない。再照会には新しい照会用証明を使う。表示を選ぶ一回許可 `grant_id` とこの通信ごとの証明は別物。
4. **開始条件**　セッション有効、OSで出力可能、NTK構成で有効、操作権あり、全出典がローカル読上げ可、表示が現在、有効な一回許可、指定音声・機器一致、ロックなし、ミュートなしを独立に確認する。接続条件の毎回の再審査をCoreに追加しない。ホストは訂正・撤回を受けた時点でまず認可台帳の世代を進める。発話用RPCの到着待ちにしない。開始との順序は第4節で定める。
5. **成立しない配置**　発行・照合口を限定できない、セッションが不明、発話経路が別プロセス、未承認の拡張を同居させた構成では出力を無効にする。実際のZIP起動でこの結合を検証する。PROCESS対応やCore由来の主体証明が必要なら別途互換性レビューを行う。共通認可APIを先に制定しない。

**個別ZIPの起動での結合（委任決定）**　[構成起動](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/adapter_packages/_runtime.py#L99-L128)に合わせて次の順に実施する。

- ホストは構成ごとに認可部品を生成し、許可した構成とZIPの正確なハッシュ、役割、モジュールID、配置を固定する。発行口をUIの閉じた参照として保持する。ホスト側の発話専用補助ライブラリに、初期化専用の役割登録口を起動スコープごとに用意する。起動スコープはLOCALの `ContextVar` で渡し、発行口や秘密値は入れない。
- 要求側と出力側の各factoryは自身の公開ContextのIDと世代で一度だけ登録する。要求側は発行済み操作を扱う窓口、出力側は検証・失効監視の窓口を受ける。順序は任意。登録重複、スコープ不在、未知の同居コード、実行計画との不一致は発話不可。`ContextVar` 自体には認証能力がない。
- `start_configuration` の初期化成功後、ホストは実際の選択、両登録、セッションを照合して登録口を封じる。継承済みのタスクでも再登録不可とする。ホストは出力世代を要求側の認可窓口に束ね、最初の `capabilities` を可能にする。接続先を固定し、初期安全確認が終わるまで有音動作を禁止する。終了・部分失敗では窓口を無効化し起動スコープを解放する。
- 共有するのは認可状態とその同期機構だけ。SO-02がこの部品の仕様と模擬ホストを、SO-04が実際の画面操作との結合を、SO-05が固定ZIPでの登録試験を担当する。

[ADR 0081](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/adr/0081-adapter-capability-and-action-policy.md) の操作・状態と権限の分離、[0080](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/adr/0080-discord-consent-and-data-policy.md) の派生後も続く用途制限を適用する。以下の権限は組合せ可能とし、管理権から発話権を推定しない。

| 権限 | 操作と範囲 | 権限が残ってもできないこと |
|---|---|---|
| `inspect` | `capabilities` で自セッションの能力と現在状態を読む | 発話・解除、他人の履歴の取得 |
| `play_once` | `speak` で自分が今選んだ1件。新規開始には未使用の一回許可も必要 | 任意の文字列送信、期限延長、別機器への変更 |
| `read_own` / `stop_own` | `status` / `cancel` は自分のIDのみ。再生許可の失効後も照会・停止可 | 他人のIDの存在確認 |
| `silence` | `mute` で対象Adapter全体を禁止し、現在の1件を止める | ミュート解除 |
| `enable` | `unmute` は現在世代を確認した明示操作のみ | 過去の許可や再生の復活 |
| 内部保護処理 | 撤回、ロック、機器消失、中断、終了はAdapter自身も停止できる | 開始・解除・再送 |

### 2.3　読上げ対象を作る側

[SO-04 #353](https://github.com/Tao-pyth/nymph-toolkit/issues/353) が [ADR 0053](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/adr/0053-v1.15-japanese-dialogue.md) の `submit_turn(conversation_id, *, turn, text)` を維持し、表示済みの確定結果から次だけを選ぶ。照会や再描画に許可発行の副作用を持たせない。

| [現行の応答](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/subsystems/cognition/_dialogue.py#L45-L94) | 対象と条件 |
|---|---|
| `answered` | `reply` 全体。`evidence.turn` が指す元発話まで提供元・会話内で照合する。引用を含むため、根拠欄を削るだけでは許可できない。 |
| `clarify` | 表示した `reply` の質問文だけ。`choices` を連結しない。 |
| `insufficient_evidence` | 表示した説明 `reply` だけ。`reason` は送らない。 |
| `acknowledged`、未知、未確定 | 許可を発行しない。任意入力・内部診断・根拠欄・Discord由来も除外する。 |

現行の応答には用途許可や表示版の証明がない。要求側で会話開始から管理できる架空の固定例に限定して始め、出典の系譜を確認できない通常入力を許可しない。訂正、表示差替え、出典の撤回・消失・期限切れ、提供元変更で失効する。対話側へ新しい必須フィールドは追加しない。

<a id="so-operations"></a>

## 3　外部操作・型・失敗

契約キーは `ContractKey("ntk.speech.output", "1")`。`ContractSpec` の下記6操作をすべて `OperationMode.ASYNC` にし、`context.provide` で1回ずつ登録する。全ハンドラーは `async op(request)` の1引数。JSONオブジェクトを渡し、下記のJSON値か既存の業務失敗値を返す。`timeout` は通信側の秒指定であり、発話の引数に含めない。LOCALも受領時に型検査して不変コピーを取り、未知キー、欠落、型違い、整数欄のboolを拒否する。

```text
Id     = 32桁の小文字16進のランダムID
Proof  = 64桁の小文字16進のランダム値
Rev    = 整数 1..9007199254740991（周回させない）
Base   = {proof:Proof, output_generation:Id}
Target = Base + {utterance_id:Id}
Origin = {dialogue_provider:string, cognition_provider:string,
          conversation_id:string, turn:int, display_revision:Rev,
          reply_kind:"answered"|"clarify"|"insufficient_evidence", source_set_id:Id}
Speak  = Target + {grant_id:Id, policy_revision:Rev, origin:Origin,
                   text:string, voice_id:Id, device_id:Id, inventory_revision:Rev}
State  = "accepted"|"synthesizing"|"playing"|"stopping"|
         "completed"|"cancelled"|"failed"|"unknown"
Record = {output_generation:Id, utterance_id:Id, revision:Rev, state:State,
          reason:string|null, effect:"none"|"possible"|"observed",
          stop:"none"|"pending"|"confirmed"|"unconfirmed", blocked:bool}
Switch = {output_generation:Id, muted:bool, policy_revision:Rev,
          blocked:bool, stop:"none"|"pending"|"confirmed"|"unconfirmed"}
Item   = {id:Id, label:string}
Caps   = {static:{id:"ntk.speech.output", version:"1", operations:string[],
                  engine:"mock"|"sapi", locale:"ja-JP", format:"plain",
                  controls:string[], observations:string[], max_text_bytes:512,
                  concurrency:1, queue:0},
          current:Switch + {availability:string, inventory_revision:Rev,
                            voices:Item[], devices:Item[]}}
```

`+` 表示のフィールドは同一階層に展開する。`output_generation` は出力Adapterの `context.generation` に束ねた起動別ID。Coreの世代とは別に採番し、第4.4節の明示更新でも替わる。初期値はホストの認可窓口が保持する。`source_set_id` は要求側が管理する元発話・版・用途・期限の集合を引く不透明な参照。生の出典や利用者名は渡さない。

| 分類・操作 | 入力 → 正常な返り値 | 拒否・不明時の解釈 |
|---|---|---|
| Action `speak` | `Speak → Record`。新規受付は `accepted`。同一要求は現在の記録 | `speech.denied / expired / stale / id_conflict / muted / locked / source_invalid / device_changed / voice_missing / blocked`。応答喪失は状態を照会し、再送しない |
| Action `cancel` | `Target → Record`。自分の対象だけ。未開始なら `cancelled`、開始確定後はまず `stopping`、終端ならそのまま | 未発行・他者は `speech.not_found`。返答喪失や停止未確認を取消済みと表示しない |
| State `status` | `Target → Record`。状態を読み、再生・許可延長・完了確定を起こさない | `speech.not_found / stale_generation` は未再生の証拠にならない。照会障害は直前の情報を「現在不明」と表示 |
| State `capabilities` | `Base → Caps`。対応仕様とその時点の在庫・可否。列挙は無音 | 権限不足は `speech.denied`。列挙不能は `unavailable` と空配列。通信不明なら開始しない |
| Action `mute` | `Base → Switch`。出力禁止を先に確定し、未開始を破棄、実行中は停止要求。別の明示禁止は既に禁止中でも版を進める | 無権限は `speech.denied`。`muted=true` 単独では停止未確認。応答不明なら許可発行を止め、`capabilities` で確認 |
| Action `unmute` | `Base + {expected_policy_revision:Rev} → Switch`。現在版に対する明示解除だけ | 既に解除済みで現在版なら変更なし。旧版は `speech.stale`、ロック・停止待ち・隔離中は `speech.blocked`。応答不明なら無音側に倒し再照会。解除自体は許可を生成しない |

- `availability` は優先順に `quarantined / stopping / locked / unavailable / no_voice / no_device / muted / busy / full / ready`。`ready` は技術的な受付可否だけを示す。主体権限・一回許可は別々に検査し、能力照会では付与しない。未導入・未接続はホストが区別する。`current.stop` は進行中または直近の停止の観測で、次の受付か安全復旧で `none` に戻す。`controls=[]`、`observations` は実装が証明可能な `synthesis / playback / engine_idle / endpoint_idle` の部分集合。`effect=observed` は出力を観測した場合だけ。`blocked` は停止待ち・安全隔離による新規禁止を示す。ミュートと独立。
- 入力不備は `OperationFailure("speech.invalid", 固定文)`。表の業務拒否コードにはすべて `speech.` を付ける。同時枠・台帳満杯は `TemporaryUnavailable("speech.busy" または "speech.full")`、待機列なし。`speech.full` は当該世代のまま回復しない。いずれの拒否も自動再送しない。既存型の `message` に本文や例外原文を入れない。受付後の障害は当該 `Record` に表示する。`failed` は副作用なしが確定した失敗に限定する。
- `Record.reason` は通常時 `null`。停止・障害時は `user_cancel / revoked / display_changed / source_invalid / muted / locked / suspended / device_lost / voice_missing / interrupted / shutdown / start_expired / run_limit / engine_rejected / engine_fault / stop_timeout / stop_failed / evidence_missing` のいずれか。停止中は最初の原因を保持し、結果不明へ移ったときは確定不能の理由を返す。内部には元原因と最初の時刻も残す。
- 形状不正、証明の不備、他者の対象、本人の既存ID衝突、新規の実行条件の順に判定する。ホストが世代交代を確認済みの場合、旧世代への照会は送信前に `speech.stale_generation`、受信側で裏付けのない旧証明は `speech.denied`。本人の未受付・未登録対象は `speech.not_found`。技術的に利用不可、停止待ち、隔離は `speech.blocked`。新規の判定順は世代と権限 → 期限 → 表示・出典・版 → ミュート・ロック → 音声・機器 → 利用不可 → 容量。
- [RPC実装](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/core/_rpc.py#L65-L142) の `OutcomeUnknown` は `TimeoutError` の派生なので先に扱う。送信前と確定できる期限切れだけを未送信とする。LOCALの待機取消、`LinkFailure`、切断、遠隔例外等で副作用の有無を証明できなければ、呼出側の観測を不明にする。Adapterの記録を勝手に変更しない。RPCの協調取消に停止の意味はない。
- 保持されたRPC結果は元の窓口に属するIDだけを `result` で確認し、完了後に `release`。LOCAL等でIDがなければ発話IDで照会する。通信の不明は結果を回収し得る。エンジンの停止不明は別途隔離する。照会不能のまま別IDに付け替えない。

### 通信例と失効時の動作

例では `link` を選択済み出力先への `prepare` 済み窓口とする。記号 `p1` などは要求ごとの証明、`g` は出力世代、`u` は一回の発話ID。`authorized_request` は上の `Speak` を満たし、`proof=p1`、`output_generation=g`、`utterance_id=u` とする。

```python
receipt = await link.acall("speak", authorized_request, timeout=1.0)
target = {"output_generation": g, "utterance_id": u}
record = await link.acall("status", {**target, "proof": p2}, timeout=1.0)
stopping = await link.acall("cancel", {**target, "proof": p3}, timeout=1.0)
final = await link.acall("status", {**target, "proof": p4}, timeout=1.0)
```

正常な取消例では `accepted → playing → stopping → cancelled`。最後の照会時点で `stopping` なら遮断を継続する。最初の応答を失っても `u` は要求側が知っているので照会できる。既存IDの一致確認に使う証明の消費記録と、許可の予約・受付結果は不可分に記録する。別IDへの同一許可の付替えを拒否しても正当な元要求の予約は失効させない。

停止・禁止を権限確認済みホストが受けた時点で、対象の許可失効または全体禁止と時刻を認可台帳に先に記録する。対応する `cancel` / `mute` には同じ操作の証明を使う。監視とRPCが同一の失効を処理しても、版更新・停止命令・期限設定は一度だけ。一般RPC枠の飽和、証明発行枠不足、通信待機の取消があっても、この保護処理を実行する。`INTERRUPT / INVALIDATED / SHUTDOWN` の検知で受付を閉じる。`RECOVERED / RESUMED` では旧許可を復元しない。

<a id="so-state"></a>

## 4　ID・上限・状態遷移・復旧

### 4.1　同一性と期限

- ホストは利用者の明示操作1回を原子的に受理し、要求側が採番した `utterance_id` と `grant_id` を1対1で結ぶ。同じUIイベントの二重配送は同じ組を返す。イベントは発生時の出力世代を保持し、世代更新後に再採番しない。`(output_generation, utterance_id)` を台帳キーにし、所有主体・要求元世代を記録する。別の発話IDや別の許可への付替えは拒否。`grant_id`、`utterance_id`、`attempt_id`、`proof` は別々に暗号学的乱数で生成し、衝突時は未使用値を再生成する。RPC ID、COMのstream番号、ターン番号を代用しない。
- 許可は起動・主体・提供元・出力先・操作・用途 `local_read_aloud`・`Speak` の全項目（`proof` 除外）に固定する。照合値はスキーマ順の型付き長さ付き列に発話世代限りの秘密鍵で HMAC-SHA-256。本文は正規化、trim、切詰め、分割をしない。要求元の申告ハッシュは使わない。 照合処理はホストと検証口が同じ関数を使う。文字列はUTF-8、整数は10進ASCII、オブジェクトは定義順に各値を連結し、各値に型1バイト（`s/i/o`）と内容長4バイト（符号なし、上位バイト先頭）を付ける。鍵は出力世代ごとに生成して廃棄する。
- `proof` は所持者に全操作を許す鍵ではない。ホストは操作名・主体・世代・引数照合値に結び付け、期限まで消費結果の参照を保持する。最初の検証・消費と予約または拒否の記録を不可分にする。使用済み証明を同一操作・同一引数で再提示した場合、期限内かつ現在も参照資格があれば、`speak` は既存記録、他の操作は元の応答または拒否のみを返す。現在値の照会は新しい読取証明を使う。読取権限を失った後に旧証明で状態を取得できない。
- 照合対象は `proof` を除いた全フィールド。同一世代・同一ID・本人・完全一致なら新規枠や許可の再消費なしで既存状態を返す。既存IDの本文・音声・機器・版・許可等の差替えは、元の主体と対象IDが確認できるとき `speech.id_conflict`。証明と操作・対象の対応すら確認できない場合は `speech.denied`。別IDへの許可の付替えも拒否する。元の正当な予約に影響させない。
- 再生内容の変更、出典撤回、権限失効、ミュート・解除、ロック、休眠、接続失効で関係する許可を無効化する。全体条件の変更は `policy_revision`、表示は `display_revision`、機器・音声の変化は `inventory_revision` を進める。個別取消は他の発話に波及させない。古い `unmute` は新しい `mute` に勝てない。管理操作の再送で版を戻さない。再起動時は新しい世代、空台帳、ミュートで開始。前回の機器・音声・許可を自動復元しない。 版は1から開始し、上限では新規操作を閉じて安全に世代を更新する。

| 対象 | 契約値と境界 | 運用 |
|---|---|---|
| 本文 | 1〜512 UTF-8 bytes。空白のみ、前後空白、制御文字、NUL、不正Unicodeを拒否。XMLやファイルとして解釈しない | 現行の64 bytesの短文引用と固定句に余裕を確保。対話入力の上限は維持 |
| 入力・列挙 | 会話IDは既存128 UTF-8 bytes、turnは1〜24。提供元ID各128 bytes、表示名各64 bytes。音声・機器各16件まで。抽出不能・多過ぎる場合は自動選択せず利用不可 | JSONの大きさを制限。試験構成は `max_frame_bytes≥65536`、`max_requests≥8`。Coreの既定値は変更しない |
| 同時数 | Adapter1個、受付から安全解放まで1件、予約待ち0件。実行中も照会・停止を処理 | COM待ちとRPCを分離。一般RPC枠の飽和を停止の唯一の経路にしない |
| 台帳 | 同じ発話と許可を1組として1出力世代1,024組、発行済み未予約の許可は最大1組。証明は有効中64個、うち8個を停止・ミュート用に確保 | 確定・拒否・失効の最小記録も同じ出力世代中は追い出さない。満杯では新規発行を止め、取消・照会・禁止は維持。証明は期限後に破棄 |
| 開始期限 | 発行から5,000 ms未満。各証明は2,000 ms未満。出典・セッション等の期限が早ければそちらを採用 | 発行元の単調時計で `now >= deadline` は無効。RPC待機は各1,000 ms。証明は入場時、許可は開始直前にも確認 |
| 開始後 | 開始確定から最大30,000 ms。失効イベント監視間隔は最大50 ms。停止確認は停止原因を最初に受理してから1,000 ms以内 | 開始用の5秒は再生を途中で切らない。用途期限やロックは開始後も有効。上限到達で停止へ。再取消で期限を延長しない |

正当な新規要求自体が受付拒否・期限切れとなったときは当該許可を失効させ、後からキューに入れない。許可失効の記録は `grant_id` の再利用を防ぐ。使用中の本文は引渡し・破棄後に参照を解放する。台帳には照合値、ID、世代、時刻、状態、固定理由だけを保持。本文、引用原文、音声、証明、秘密鍵、OS機器IDをログ・履歴・ダンプ用診断・設定・ロックファイルへ書かない。

すべての期限は同一ホストの単調時計で扱い、境界比較は整数ナノ秒で行う。表と試験値の単位はms。通信証明の2秒は入場時のみ検査する。開始期限は `min(発行時刻＋5秒, 用途期限, セッション期限)`。開始確定時刻がこれ以上なら投入しない。準備中に期限を迎えた場合もSO-02が予約を無効化して `cancelled / start_expired` とする。開始確定後は5秒の制限を外し、用途・セッション期限、取消、動的条件と30秒の上限を監視する。休眠・復帰は時間差にかかわらず許可を失効させる。

### 4.2　操作の順序と状態遷移

発話台帳と認可台帳の更新はホストの認可部品が提供する共通の短い排他区間で順序付ける。状態更新ごとに `revision` を増やし、古い応答で新しい表示を巻き戻さない。`accepted` と `synthesizing` には内部フラグ `start_committed` が必要。観測上の再生開始と、以降は音が出る可能性を否定できない境界を区別する。 `start_committed` は初期値false。`effect` は未投入が確定する間は `none`、開始確定以降は `possible`、対象の再生を観測した場合だけ `observed`。投入されなかったことをエンジンが確証した場合に限り `possible` から `none` へ戻せる。単一枠には準備中・停止中・解放待ちを含む。

| 現在とイベント | 次の記録・実行 | 後続の扱い |
|---|---|---|
| 許可発行済み、`speak` より `cancel` が先着 | 発行済みIDの所有を確認して許可を失効、`cancelled / none`（状態 / effect）を記録 | 後着の同一要求は取消記録を返す。任意の未知IDでは記録を作らない |
| 新規の有効な `speak` | 許可を当該IDに予約し、単一枠の取得と `accepted` 記録を不可分に行う | 競合する別IDを待たせない。重複は枠判定前に既存記録へ |
| 受付後、安全な準備・合成を観測 | `accepted → synthesizing`。観測不能なら省略 | 未確定中は音が出る処理を禁止 |
| 開始確定前に取消、失効、訂正、ミュート、ロック、休眠、機器消失、終了 | 許可を無効化して `cancelled`、`effect=none`。古い作業キーの開始を拒否 | 準備資源の解放まで枠を閉じる。エンジン投入0件 |
| 開始直前の再検証成功 | worker上で許可を消費、`start_committed=true`、`effect=possible`。同じworkerで直ちに最大1回だけ非同期投入 | 直後から取消は停止要求。音の観測までは `accepted` 等を維持 |
| 対象の再生を観測 | `playing`、`effect=observed` | 合成開始やキュー投入だけでは遷移させない |
| 自然終了と対象の排出完了が先に確定 | `completed`。途中状態の観測は必須にしない | 後発取消は同じ終端を返す。理解・記憶・学習を推定しない |
| 開始確定後に停止原因を受理 | `stopping`、`stop=pending`、`blocked=true`。最初の原因と期限を固定 | 重複停止は同じ処理を参照。後着の自然終了だけで `completed` にしない |
| 停止中の対象について期限内に静止を確認 | `cancelled`、`stop=confirmed`。既に出た可能性・観測した事実を残す | 停止前に出た音は取り消せない。資源解放後のみ新しい操作を受ける |
| 取消未確定で、開始なしが確実な処理障害 | `failed`、`effect=none`、理由 `engine_rejected` 等 | 権限失効による取消と区別。自動再試行なし |
| 開始有無が不明な例外、worker喪失、停止不能・確認期限超過 | `unknown`、`blocked=true`。停止を試み、確認できなければ `stop=unconfirmed` | 自動解除なし。遅延終了でも元の結果は変更しない |

開始と失効は同じ排他区間で判定し、**失効が先なら投入0回、開始確定が先なら対象を停止**する。判定後に別キュー、await、別スレッドへの投入待ちを挟まない。COM呼出しや完了待ちの間は排他を保持しない。OS上の変化とその通知到着の間は観測限界として測定する。完了と取消も台帳への確定順で決め、同時に未処理なら停止原因を先に消化する。旧世代・別の作業キー・処理済みの重複を捨てる。到着順が逆転した未処理の証拠は第5節に従って照合する。

停止原因を権限確認済みホストまたはAdapterが最初に受理した時刻を `t0` とする。監視の検出時刻やRPC処理時刻に取り直さない。静止の全証拠がSO-02の同期受付口に到達した時刻が `t0 + 1,000 ms` **以下**なら成功。監視側は同時刻の到着を先に反映し、期限を超えても証明が揃わない場合に `unknown / stop_timeout` を確定する。遅延通知に含まれる過去の時刻で結果を戻さない。単一の停止命令のエラーだけでは静止を推定せず、独立の証拠が期限内に揃うかを確認する。worker喪失などで確認不能が確定すれば即時に隔離する。

### 4.3　結果不明と復旧（D5）

発話の終端とAdapterの出力禁止を別に管理する。`unknown` は発話の終端で、後から `completed` や `cancelled` に変えない。`Record.stop` と `Record.blocked` は当該記録の最後の判定を示し、現在の禁止・復旧状態は `capabilities.current` から読む。通信結果だけが不明なときは第3節に従う。

| 段階 | 条件と処理 | 新規発話 |
|---|---|---|
| 隔離 | エンジン結果不明を確定し、`muted=true, blocked=true`、許可失効、旧作業停止。通常の `unmute` は拒否 | 禁止 |
| 安全確認 | 利用者がホストの復旧操作を明示。旧workerとストリームの終了、旧出力経路の静止、作業参照の回収を確認。どれか不明なら隔離を維持 | 禁止 |
| 再初期化 | エンジンを新しく初期化し、音声・機器を再列挙。安全な無音状態を確認して版を進め、`blocked=false, muted=true` へ移る。ここまでに解除権や新しい発話許可は不要 | 禁止 |
| 明示解除 | 出力先を再選択し、`enable` 所有者が現在の版で `unmute`。旧許可と再生位置は復活しない | 個別許可待ち |
| 新規操作 | 利用者が改めて選択し、新しい発話IDと許可を取得 | 新規1件のみ |

復旧操作はホストのローカル管理権限を持つ利用者に限定する。ホストのライフサイクル管理として扱い、第7の音声RPCを追加しない。起動直後もミュートとし、前のworkerや経路が動作中でないことを確認できるまで有音動作を許さない。再起動そのもの、機器抜去、古い終了通知だけを停止証拠にしない。

### 4.4　満杯と発話専用の世代更新（D6・委任決定）

1,024組目まで発行できる。予約済みの最終組の受付は妨げない。満杯後は新しい組の発行を `speech.full` で断り、既存の照会、取消、禁止、障害復旧は維持する。発行後に拒否・失効した組も数え、同一組の重複と読取りは加算しない。自動追出し・自動世代更新は禁止。

安全確認後の容量回復を、発話専用のホスト管理操作として具体化する。管理権限（`silence` と `enable` の両方）を持つ利用者が旧記録を照会できなくなることを確認して明示実行する。新規発行を凍結し、ミュート、未消費許可の失効、進行中の発話・停止・照合処理0件、隔離なし、出力経路の静止と旧ジョブの回収をすべて検証する。不成立なら元の台帳を保持しミュートを続ける。

成立時だけ排他区間で `output_generation`、認可鍵、在庫の参照IDを一括更新し、旧台帳・証明・許可を廃棄する。新世代は空台帳・ミュートで開始する。旧世代のメッセージ・イベントは無効。旧世代の不明な結果を世代交代で成功に読み替えない。Coreの起動世代、接続、文字対話、契約版は変えない。

<a id="so-engine"></a>

## 5　SO-02とSO-03の内部契約

次はAdapter内部のインターフェース。Coreに操作や型を追加しない。SO-02は同じ規則で動く模擬実装と試験用時計を提供し、SO-03はCOMを介した実装を提供する。 SO-02が型定義・時計・許可判定・台帳・タイマー・通知受付を管理する。SO-03が機器照合・COM・停止根拠・資源回収を管理する。SO-03は台帳を直接変更しない。

```text
Key   = (output_generation, utterance_id, attempt_id)
Job   = (Key, text, voice_id, device_id, inventory_revision, start_deadline_ns)
Probe = (inventory_revision, devices, voices, observations, locked, usable)
Event = (Key, seq, monotonic_ns, kind, reason?)
kind  = synthesizing | queued | playback_observed | natural_end |
        idle_confirmed | rejected_before_submit | device_lost | fault | released

async probe() -> Probe
start(job, try_commit, emit) -> prepared | rejected
try_commit(key, fresh_probe) -> allow_once | deny
request_stop(key) -> requested | already_idle | uncertain
async close(deadline_ns) -> released | uncertain
```

`Key` の構成要素はすべて `Id`。`Probe` の音声と機器は `Item` の不変列、観測項目は `Caps.static.observations` と同じ列挙集合、`locked / usable` はbool。不明を `usable=true` に変換しない。`reason` は第3節の固定値または省略。時刻はSO-02が注入する共通の単調時計に従う。

- `probe` と `close` は非同期。`start` と `request_stop` はSO-02から呼ぶ待機なしの同期関数で、COM完了を待たない。`start` が `rejected` なら未引受け、投入も後続通知もなし。`prepared` の場合だけ作業を所有し、以降の投入前拒否はイベントで返す。`try_commit` と `emit(event) -> None` はSO-03から呼ぶスレッド安全な同期関数。`emit` はSO-02で受付時刻を記録して戻り、呼出元から状態変更を指示できない。
- SO-02が作業ごとに新しい `attempt_id` を発行する。再試行のためには使わない。SO-03がCOMインスタンスとstream番号をこのキーに対応付け、同じキーで1から連番の `seq` を返す。別インスタンスの番号再利用を区別する。`emit` は事実通知専用。通知欠落で結果を証明できなければ不明へ進む。
- `start` は準備引受けだけを返す。SO-03の実行スレッドが音声・機器・ロックを取り直し、最初に音が出得るAPIの直前でSO-02の同期関数 `try_commit` を呼ぶ。SO-02は第2節の認可条件と第4節の枠・期限・停止要求を再確認する。1つのキーに `allow_once` は最大1回。拒否なら破棄する。投入前失敗を証明できるときだけ `rejected_before_submit` を使う。 `deny` の場合は音声APIを呼ばずに準備資源を解放する。SO-02の取消確定後に届いた `rejected_before_submit` は取消を失敗に変更しない。
- `request_stop` は制御用の優先経路で処理する。旧キーで現在のストリームをpurgeしない。投入処理中の停止はラッチし、戻った直後に処理する。`requested` は命令受理だけ。`already_idle` も同じ対象の静止根拠を伴う `idle_confirmed` が必要。監視時計はCOMスレッド外に置き、固着しても期限判定を継続する。
- 自然完了には同じキーの `natural_end` と `idle_confirmed` が必要。いずれか一方だけでは完了しない。停止後の取消確定には、停止要求の対象について再照合した `idle_confirmed` が必要。`natural_end` は不要。旧キー・別機器・過去の静止だけで確定しない。
- SO-03は通知を1本の系列に集約する。SO-02は同じキーの未処理番号を一時保持し、連番が揃えば論理順に処理する。`natural_end` と `idle_confirmed` のどちらを先に発行してもよい。既処理番号の同一通知は無視し、内容の異なる同番号や証拠の欠落を成功扱いしない。順序待ちで停止要求を保留しない。停止中は既に確定した取消の優先順位を維持する。自然終了証拠が欠けたまま30秒の上限に達したら停止処理に入り、静止証明が得られなければ隔離する。
- `released` は当該ジョブの本文・資源・関連付けの解放を示す。未開始の取消を含め、所有したジョブは解放を1回だけ通知する。終端判定と資源解放の両方が成立するまで単一枠を再利用しない。解放だけで静止を推定しない。終端後の遅延解放は枠管理だけに反映し、結果は変更しない。終端から1,000 ms以内に解放を確認できないときは、発話の終端は変えずAdapterを隔離する。
- `stop()` は部分起動でも冪等。受付遮断、許可失効、未開始破棄、対象停止、通知解除、COM・worker・タスク・リンク・本文参照の解放の順。Coreの[終了処理](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/core/_module_node.py#L258-L278)はサービス停止前に通信を閉じ得る。終了時の安全処理を相手からのRPCに依存させない。`close` が不明なら後処理成功と報告しない。 受付口と監視はサービス所有とし、RPCの待機タスクやCOMスレッドの進捗に依存させない。

<a id="so-windows"></a>

## 6　Windows実装と停止確認

### 機器固定・プレーンテキスト

- 初回の検証構成は Windows 11 x64、CPython 3.13、[comtypes 1.4.13](https://pypi.org/project/comtypes/1.4.13/)。専用STAスレッドでCOM初期化、`SAPI.SpVoice` 生成、イベント処理、短い非同期監視、解放を完結させる。イベントループで同期完了を待たない。ここでは依存版の配布形態のみ確認し、SAPIとの動作は未確認。
- ローカル日本語音声トークンと出力トークンを明示選択する。ラベルや列挙順は同一性に使わない。[AudioOutput](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ee125634%28v%3Dvs.85%29) に明示トークンを設定し読み戻す。既定値を表す空指定を拒否する。[Windows endpoint ID](https://learn.microsoft.com/windows/win32/api/mmdeviceapi/nf-mmdeviceapi-immdevice-getid) とSAPIトークンの一意な対応を照合し、実IDはAdapter内だけに保持する。対応を証明できない経路は選択可能な一覧に含めない。
- [機器通知](https://learn.microsoft.com/en-us/windows/win32/api/mmdeviceapi/nn-mmdeviceapi-immnotificationclient) と再列挙を併用する。抜去・無効化・対応不明時は失効し停止。既定変更だけなら固定先が同一と証明できる場合に限り継続可能。再接続で在庫版と機器IDを更新し再選択を求める。ロック・休眠もOS通知と直前確認で扱う。Desktop Adapterに依存しない。
- [SpeechVoiceSpeakFlags](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ee125223%28v%3Dvs.85%29) の `SVSFlagsAsync | SVSFIsNotXML` を指定。ファイル、XML、SSML、自動解釈は使用しない。キュー受付を `queued` とし、合成・出音・終了を補完しない。

### 停止の判定と測定（D4）

SO-03は最初に、固定先以外への出力防止と下記の静止証明が両立するかを調べる。実行時の確認と受入用の実測を分ける。確認不能な構成では `ready` を返さない。SAPIの採用だけで実機合格とはしない。

1. 第4.2節の最初の停止原因受理を `t0` とし、受付禁止と未開始破棄を先に行う。所有するSpVoiceの対象を照合し、`SVSFPurgeBeforeSpeak` を用いた空の停止要求を試験する。purgeの戻り値は停止の証拠にしない。
2. [EndStream](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ms723585%28v%3Dvs.85%29) の番号や [WaitUntilDone](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ee125654%28v%3Dvs.85%29) はエンジン側の観測に限定する。対象の未処理キューなし・エンジン非稼働に加え、固定した当該出力経路で対象の残バッファが排出または破棄され、その後100 ms再開なしを確認した時点を `idle_confirmed` とする。無音区間単独や他アプリを含む全体音量では確定しない。 100 msの監視を含めて1,000 ms以内とする。対象の排出状態にアクセスできない場合は、無条件の100 ms待ちで代用しない。
3. `t0 + 1,000 ms` を超えても証明できなければ `unknown` と隔離。機器消失も自動的な停止成功に含めない。測定器は受入用で、通常利用時に周囲の音声を収集しない。実行時に経路固定・排出を観測できない構成では有音提供を保留し、ADRの代替候補であるWinRT合成と機器指定再生の分離を比較する。
4. 実機では架空の固定文だけを用い、隔離した指定先Aと別出力Bを独立に測定する。10 ms窓のRMSが背景雑音基準より6 dB以上高い区間を出音とし、基準未満が100 ms続いた最初の窓を無音開始とする。環境雑音で識別不能なら測定無効。発話中の停止操作から無音開始までと、`t0` から静止確認までを別々に記録する。2秒間の再出音も確認する。信号は保存せず時刻・集計だけを残す。

### 個別ZIPとの整合

配布名 `ntk.speech_output`。下記は `adapter.toml` の一部。配布版と対象NTK版はSO-05で選び、契約版と区別する。

```toml
[[provides]]
id = "ntk.speech.output"
version = "1"
operations = { speak = "async", cancel = "async", status = "async", capabilities = "async", mute = "async", unmute = "async" }

[[python_requirements]]
name = "comtypes"
version = "1.4.13"
```

[ADR 0061](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/adr/0061-v1.17-adapter-zip-catalog.md)・[0062](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/adr/0062-v1.17-adapter-composition-plan.md)・[0063](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/adr/0063-v1.17-adapter-composition-start.md) に従う。依存版は[三要素の書式](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/adapter_packages/_manifest.py#L162-L169)と[導入版との完全一致](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/src/nymph_toolkit/adapter_packages/_plan.py#L188-L198)を満たす候補にした。選択済みZIPの依存不足は構成照合で拒否される。文字対話のみの既存構成を独立して残し、動的な音声不足は `no_voice` 等で表す。未選択時の本体にCOM依存を追加しない。

<a id="so-tests"></a>

## 7　共通試験と受入条件

**共通入力**　[既存の対話例](https://github.com/Tao-pyth/nymph-toolkit/blob/06cb9910fccdbd5d73ef6ef646235da08b99ee04/docs/text-dialogue.md)に合わせ、架空の会話Cで turn 1「魚を犬が食べた」、turn 2「何をした？」から、画面に確定した `発話では「魚を犬が食べた」と述べています。` を1件選ぶ。音声V、指定機器A、非指定Bを用意する。各例は新しい起動・既定ミュートから開始し、正常系では明示解除して1件許可する。

SO-02は仮想時計と開始・通知の停止点を備えた模擬エンジン、SO-03は同じ入力系列を模擬COMに適用する。実機では同じ操作と期待値を使い、注入のみ可能な障害は模擬結果と明記する。共通の記録は開始確定回数、本文を伴うエンジン投入回数、停止要求回数、状態列、対象外出力、枠解放時刻。停止用空要求は発話数に含めない。 正常系の時刻と状態を共通にし、録音や原文を証跡に残さない。T01〜T12を維持し、レビューで判明した境界をT13〜T18に追加する。

| ID | 入力・順序 | 合格条件 |
|---|---|---|
| T01 | 接続済み。証明なし、偽の主体、他者のID、権限不足、Discord派生、未確認出典を個別に試す | 新規開始0。無権限の照会で対象の存在や本文を開示しない |
| T02 | 同一最終ターンを2回照会、能力を2回照会。明示操作1回後に対象の状態を2回照会 | 照会由来0。Aだけに1回。受付直後は完了でない。明示再生は新許可・新IDのときだけもう1回 |
| T03 | 同じ許可とIDの同時要求32本、続けて同一IDの本文・音声・機器・表示版の各差替え、同じ許可で別ID | 有効な元要求の投入は最大1回。成功時は1回。差替えと付替えによる開始0。通信容量拒否と業務拒否を区別 |
| T04 | 開始判定の直前で止め、取消・撤回・訂正・開始期限・用途期限・ミュート・ロック・機器消失・終了を各々先行。取消が受付より先の例も試す | すべて投入0。解除、再許可、再接続、復帰、再起動でも旧要求の投入0 |
| T05 | 開始確定後に取消・撤回・訂正・用途期限・ミュート・ロック・機器消失・終了を各々注入。二重取消と自然完了先行も試す。別試行で開始用の5秒を通過 | 5秒通過だけでは止めない。停止先行かつ証明ありなら `stopping → cancelled`、証明不能なら `unknown`。完了先行は `completed`。旧キーで次を止めない |
| T06 | 受付応答を失う、通信待機を取消、RPC期限超過、停止応答を失う | 自動再送0。照会と保持結果回収で照合。待機終了を停止と報告しない。通信だけの不明と停止不明を分離 |
| T07 | purge失敗、worker固着、終了通知のみ、静止証明の同期受付が999 / 1,000 / 1,001 ms。旧完了を注入 | 999と1,000は確認成功。1,001または証明不能は `unknown` で隔離。遅延完了による上書き・隔離中の次発話0 |
| T08 | 旧版で解除、二重ミュート、解除後に古い要求、他者の発話IDの個別停止。停止前に新しい発話 | 禁止の巻戻し0。権限外操作0。停止中の重複で最初の期限を延長しない |
| T09 | UTF-8で511 / 512 / 513 bytes、NUL、先頭 `<`、turnにbool、入場済みの開始判定で許可年齢4,999 / 5,000 ms、台帳1,024 / 1,025件 | 本文511・512は可、513は拒否。4,999は開始可、5,000は開始不可。タグを解釈しない。満杯時は追出し・待ち行列なし、既存IDの照会・停止可能 |
| T10 | 日本語音声なし、同名機器、A抜去、既定をBへ変更、休眠・復帰 | 使用不可と結果不明を区別。Bの出力0。固定先不明時の新規開始0 |
| T11 | `clarify`、根拠不足、受領通知、出典撤回、文字対話のみ、音声障害 | 対象の質問・説明以外の候補、根拠、通知、内部情報の投入0。`submit_turn` の署名・結果・再照会を維持 |
| T12 | 初期化途中の終了、再起動で旧世代ID、ログと資源を検査 | 旧IDは拒否。残タスク・COM購読・worker・リンクの未回収0、本文・音声・引用原文・証明の残存記録0。確認不能は合格保留 |
| T13 | 正常なLOCAL構成と、別プロセス、未知ZIP、登録重複、偽の自己申告、初期化未完了を比較 | 正常構成のみ有音の候補。別構成の登録口・認可状態を流用できない。既存対話は維持 |
| T14 | 証明の再提示、別操作・別対象への転用、1,999 / 2,000 msでの入場、失効後の本人照会 | 完全一致の再提示で副作用0。転用不可。1,999は入場可、2,000は拒否。新しい読取証明による照会のみ許可 |
| T15 | 同じキーの終了・静止を両順序で発行し、到着も逆転。重複、欠落、旧キー、解放の遅延を注入 | 有効な両証拠で自然完了は1回。解放前に再利用0。欠落で完了を捏造しない。停止先行なら自然完了への変更0 |
| T16 | 停止不明から明示復旧。旧worker生存、経路不明、再初期化失敗を個別に再現後、全条件成立 | 不成立中は隔離継続。成立後はミュートのまま隔離解除。新しい許可なしで復旧可。明示解除と新許可が揃うまで再生0。旧結果は不明のまま |
| T17 | 1,024組目を受付、1,025組目を拒否。停止中の更新、承認済みの安全な更新、旧世代の再送 | 満杯でも照会・停止可能。危険時の更新0。安全更新後は新世代・空台帳・ミュート。旧要求・旧通知の影響0、Coreと会話は維持 |
| T18 | 通常証明56個、全64個、通常RPC枠の各飽和とCOM待ち中に撤回・ミュート。再生時間29,999 / 30,000 msも確認 | 通常操作は最後の8枠を使わない。飽和時も失効を先に記録し50 ms以内の監視で検知。30,000で停止要求。停止期限の延長0 |

### 実機の測定条件と暫定目標（D7）

受入前に機種・音声・ドライバー・OSビルド・電源条件・配布物SHAを固定する。通常ユーザー、同一日本語文、同じ音量で、初回は新規起動30回、連続は同一起動30回。停止は出音を確認した0.5秒後に30回行う。短くて途中停止できない場合は別の許可済み架空文に固定する。各系列の中央値、最近順位法のp95（30回の昇順で29番目）、最大、失敗数を記録する。 障害試行を黙って除外しない。性能の集計対象と失敗件数、測定不能の理由を分け、規定の有効件数に満たなければ判定を保留する。

| 指標 | 測定区間 | 基準（実測前） |
|---|---|---|
| 開始遅延 | 明示操作から指定先の初音 | p95 初回2,000 ms以内、連続500 ms以内 |
| 残音と停止確認 | 停止操作から無音開始、停止原因受理から確認 | 残音p95 300 ms以内、最大500 ms以内。静止確認は全件1,000 ms以内 |
| CPU・メモリ | 隔離した試験ホストのuser+kernel CPU時間差とピーク作業セット。外部エンジンは別計測 | 連続30回の平均CPU 500 ms/件以内、同一の無音構成に対するピーク増分128 MiB以内 |
| 禁止事項 | 全系列 | 無許可、別機器、重複、停止未確認中の次発話、結果不明の自動再送、機密記録は各0件 |

禁止事項0件、指定機器の固定、全件の停止確認期限、本文・音声・引用原文の非保存は必須。初音・残音の性能値、CPU時間、メモリ増分は暫定目標。未達時は原因、再現条件、改善策と再測定結果を記録し、受入可否をメンテナーが判断する。実測後に同じ試験の基準を緩めない。測定不能、機器固定不能、停止証明不能は受入保留。

<a id="so-ownership"></a>

## 8　並行実装と完了判定

| 担当 | 最初に揃えるもの | 完了の根拠 |
|---|---|---|
| SO-02 | 第3〜5節の型、模擬ホスト、単調時計、開始・停止・通知順を制御できる模擬エンジン | 発話台帳と権限・競合・失効・回収を共通試験で照合。実音声は不要 |
| SO-03 | 第5節の同じ型を使う模擬COMとSAPI実装。最初に機器固定と停止証明の成立性を確認 | 模擬結果と実機結果を別記し、第6〜7節の証拠を残す。実機未確認なら未受入 |
| SO-04・05 | 架空の表示対話を模擬出力に接続し、その後個別ZIPと実機で統合 | 通常wheel、非Windows、未導入構成、実機停止、資料とCI、初収録版の確認 |

SO-02が共有型と共通試験入力の正本を管理する。SO-03は同じ定義を参照し、独自の状態判定や再試行を追加しない。模擬ホストと模擬COMで先行できる。結合時は同一入力に対して、許可消費数・投入数・最終状態・停止証拠・資源解放を比較する。観測不能な中間状態を補って一致させない。

SO-01の契約確定、各Issueの完了、実装、実機受入、公開を区別する。コード変更前に [v1.20.0](https://github.com/Tao-pyth/nymph-toolkit/milestone/30) → #349 → 対象の子Issueの実親子関係と所属を確認し、#350・ADR 0082と各作業Issueに決定と検証条件を記録する。[SO-05 #354](https://github.com/Tao-pyth/nymph-toolkit/issues/354) での配布確認と公開後確認を区別する。

## 代替案と後続

テキスト対話への組込みは照会で再生が起こるため見送った。Discord Voice への統合も、入力への同意と周囲に聞こえる出力の許可が異なるため見送った。[ADR 0080](0080-discord-consent-and-data-policy.md)の用途制限は派生データにも引き継ぐ。初回はDiscord由来の内容を扱わない。

自動応答は出力許可と在席条件の検証後に別途扱う。Self-Model に能力と現在状態を渡し、Agency が休息や他の活動と発話を比較する。長期の人格傾向と一時的な情動を区別し、対応する声だけで話速・高さ・音量・抑揚を調整する。読みの訂正は Cognition で扱い、合成器が読めた語を学習済みとみなさない。具体的な感情係数や学習方式は未決。

VOICEVOX はログ・規約・負荷を照合してから採否を決める。中断位置からの一時停止・再開は後続、Discord送話は保留、クラウド合成は初期範囲外。後続機能の完成を基礎実装の受入条件に加えない。

[並行作業と依存](../roadmap.md#speech-output-roadmap)・[合成試験と実機受入](../acceptance.md#speech-output-acceptance)
