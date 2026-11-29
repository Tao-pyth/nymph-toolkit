# ADR 0041 v1.12のブラウザーランチャー

状態は2026年11月29日のユーザー指示に基づく採用。[実装・受入 #187](https://github.com/Tao-pyth/nymph-toolkit/issues/187)

## 判断

- `BrowserLauncher(group, owner_id=..., slots=..., queries=...)` を明示して使う。構成済みのHybridGroup、活動管理、登録済みの要求元を渡す。ランチャーがRuntimeを1台所有し、`open()` で起動前からローカル画面を開ける。`runtime` は利用側が状態と終了を確認する入口、`diagnostics` は報告設定の入口、`close()` は所有Runtimeと画面の終了を待つ入口とする。
- ライブ診断と同じタブの操作欄からRuntimeを一度起動する。活動カードに中断・再開・終了を出す範囲は、構成した単一要求元の既存活動に限る。ブラウザーは活動IDと表示時のrevisionを送り、親側が固定要求元でキーを作り直して現在値を照合する。起動・中断・再開・終了は利用者の明示指示で、実行と後処理は既存のRuntimeとTaskManagerが担う。活動登録の入口は既存のNymph側APIを使う。
- 操作は固定の別経路、ループバック・Host・Origin・画面固有の別トークンで受け付ける。応答は受付または拒否を表し、実行状態はライブ診断から読む。結果不明では画面で確認し、再読込・通信エラーからの自動再送は行わない。診断だけを開く場合は従来の状態照会を使う。状態照会の公開契約と診断報告の版は[ADR 0039](0039-runtime-live-diagnostics-adapter-contract.md)を維持する。

同一タブで起動前・実行中・中断・再開・終了を検証し、要求元の範囲外、古いrevision、重複、再読込、終了回収を確認する。標準の発効はv1.12の公開後確認で記録する。

[ADR 0042](0042-browser-runtime-stop-and-restart.md)で、同じランチャーに協調停止と新しいRuntimeへの明示再起動を追加した。

## アダプタの資格情報（#191の当初実装）

ユーザーの指示を受け、[#191](https://github.com/Tao-pyth/nymph-toolkit/issues/191)で「アダプタの各種設定」を追加する。Discord Botトークンは `NTK_DISCORD_BOT_TOKEN`、APIキーは利用者が指定した名前で保存する。値はマスクして入力し、明示送信時に欄を空にする。同じ名前で指定した値を更新する。

保存用のPOSTはランチャー有効時に限り、既存のループバック、Host、Origin、ランチャートークン検査を適用する。画面配信プロセスがCLIと同じ既定のユーザー別confを更新する。既存値やパスの取得、診断・Runtime間通信への値の転送、自動再送を追加しない。Runtime操作や活動の状態とは独立した設定で、Discord側の読取条件は[ADR 0038 D8](0038-v1.10-sleep-cycle-and-voice.md#voice-credential-decision)に従う。

## アダプタが宣言する管理項目（#193）

ユーザー指示により、[#193](https://github.com/Tao-pyth/nymph-toolkit/issues/193)で固定メニューを廃止し、「アダプタの状態と出力」の選択に連動させる。ランチャーは登録済みのアダプタを一覧にし、アダプタfactoryの任意の `management_fields(config)` を構成時と再起動時に読む。factory自体の実行やアダプタへの定期照会は行わない。宣言は最大16項目のタプルで、初期型 `nymph_toolkit.contracts.diagnostics.CredentialField(id, label, file, key)` は表示名とconf内の書込先を持つ。Discord Voiceは自分の設定に `credentials_file` があるときだけ、そこで指定されたファイルと `token_env` のキー名で項目を返す。

画面は現に選んだアダプタの項目ID・表示名・型を使う。秘密の値・ファイル・キー名を配信しない。書込は既存のローカル保護を使い、起動ID・アダプタID・項目IDを照合してから宣言済みの宛先へ原子的に保存する。値は非表示入力し、送信時に消す。Coreの公開契約および診断報告の入口は従来どおり。診断専用画面は既存の状態・出力の表示を維持する。
