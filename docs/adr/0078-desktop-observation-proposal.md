# ADR 0078 Desktop Adapterの初期観測契約

## 2026年12月16日の初回採用

計画の実施指示により、[設計判断 #290](https://github.com/Tao-pyth/nymph-toolkit/issues/290#issuecomment-7740739358)の最小範囲を採用した。以前の提案と重なる場合はこの節を優先する。[実装・検証 #291](https://github.com/Tao-pyth/nymph-toolkit/issues/291#issuecomment-7740742944)で実機受入を追跡する。

- Windows 11 x64の一般ユーザーが選んだアプリの前景と可視トップレベル窓の有無を、Core所有PROCESSのctypesで観測する。初回試験はメモ帳とエクスプローラー（フォルダー窓）。前景はWinEventと5秒照合、有無は10秒照合。対象消失時に失敗したAPIの出力PIDは破棄する。ロック中・判定不能時は観測を保留する。アイドルとロック・電源の公開は第2段階。生タイトル・入力内容・外部送信・自動記憶は含めない。
- 公開は下記の3操作。利用者がローカルCLIからアプリ・項目ごとに許可する。初期全拒否。専用SQLiteには許可設定・版と反映確認だけを置く。同じアカウントの信頼したコードでの協調を前提とする。期限到達・撤回で旧版を遮断し、対象データの消去を確認してから完了。応答確定と許可変更を直列化する。診断停止中もCLIで撤回できる。[権限方針](0081-adapter-capability-and-action-policy.md)
- 通知256件、変化履歴はRAMで15分・4,096件・16 MiBまで、照会128件まで。履歴欠落は現在状態から再同期する。監査・統計の永続化、下記の性能値は評価案。実測で判断する。
- 初回検証用に独立版0.1.0のZIPを本体候補1.17.0で試す。構成と実行の分離、起動成功後のロック記録、単一所有者と起動保留は既存契約に従う。B18・B19の統合後に対応版を再照合する。操作採否は観測の実機結果を待つ。

## 2026年12月4日時点の提案と比較材料

常駐側が単一Runtimeを所有し、Coreが管理する子プロセスで、利用者が許可したOSの状態と変化を観測する。観測の意味付け、Memoryへの明示保存、Cognitionでの学習、Nymphの行動判断はそれぞれの利用側が担う。[親課題 #289](https://github.com/Tao-pyth/nymph-toolkit/issues/289)・[ロードマップ](../roadmap.md#desktop-observation-roadmap)

## 観測の範囲と方式

初回は全拒否とする。利用者は前景、対象アプリのウィンドウの有無、入力アイドル区分、セッションロック、システム電源を個別に選び、前景とウィンドウの有無には許可アプリを指定する。メモ帳とエクスプローラーを実機試験の第一候補とし、必要に応じてVS Code等の複数ウィンドウで再現する。

| 項目 | 取得・照合方法の案 | 公開できる事実 |
|---|---|---|
| 前景と対象ウィンドウ | `SetWinEventHook(EVENT_SYSTEM_FOREGROUND)` と5秒ごとの `GetForegroundWindow`。対象ウィンドウの有無は10秒ごとの `EnumWindows`。PIDから実行ファイルを照合する。 | 登録済みの `app_id`、起動内の不透明な `window_id`。存在判定は対象トップレベルウィンドウを確認した時点の `appeared/disappeared`。列挙失敗時は消失と判定しない。 |
| 入力アイドル | `GetLastInputInfo` を2秒間隔で照会し、経過時間を30秒未満、5分未満、15分未満、それ以上に区分する。 | 現在のセッションの入力間隔。32 bit tickの周回を考慮し、逆行や復帰後の不整合を解消できない場合は `unknown`。 |
| ロックと電源 | 現セッションのWTS通知と `WTSQuerySessionInformationW(WTSSessionInfoEx)` の `SessionFlags`、電源通知と `GetSystemPowerStatus` を併用。起動・復帰時と60秒間隔で照合する。 | ロック、解除、サスペンド・復帰の通知、電源供給状態。バッテリー非搭載と取得不明を区別する。 |

実行ファイルの正規化パスは照合だけに使い、パス・PID・HWNDを観測結果や診断へ出力しない。許可対象外への切替は `out_of_scope` とし、アクセス拒否や照会中の対象消失とは区別する。Explorerではフォルダーウィンドウとシェルを区別する基準を実機で決める。タイトルにはファイル名やURLが入りうるため、生タイトルは初版延期を推奨する。タイトル、ウィンドウ一覧、ディスプレイ電源は別権限の追加候補とする。入力内容、画面画像、アプリ内部の文字列、外部送信は提案範囲外。[EnumWindows](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumwindows)・[GetLastInputInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo)

追加ネイティブ依存のないPython標準の `ctypes` を第一候補とし、型定義、コールバックの寿命、ハンドルの回収を維持できるか確認する。代替はpywin32。専用スレッドのメッセージループに `WINEVENT_OUTOFCONTEXT` を登録し、コールバックから上限付きキューへ渡す。電源のブロードキャストを受ける非表示のトップレベルウィンドウを用い、通常の停止と部分初期化失敗の両方で通知・フック・スレッドを回収する。[SetWinEventHook](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwineventhook)・[ウィンドウの種類](https://learn.microsoft.com/en-us/windows/win32/winmsg/window-features#message-only-windows)・[WM_POWERBROADCAST](https://learn.microsoft.com/en-us/windows/win32/power/wm-powerbroadcast)

## 権限と公開契約

一般観測の契約案は `ContractKey("ntk.desktop.observation", "1")`。factoryからstart完了までに、ASYNCの `status`（稼働・許可・取得可否）、`snapshot`（現在状態）、`read_events`（期限付き履歴のカーソル照会）を登録する。提供経路はCore許可済みの直接通信またはCore経由、値はJSON互換とする。観測権限の管理は利用者用のローカル経路に限定する。#290で操作主体の確認方法、許可を明示・撤回する手段、診断配信停止中も使える撤回経路、保存失敗時の扱いを決める。ZIPの信頼性と、同一ユーザーで動くプロセスの権限も別途確認する。[Core公開契約](../module-contracts.md)

候補フィールドは `observation_id`、`kind`、`observed_at`（UTCの取得時刻）、`expires_at`、`source`（module_id、package_id、run_id、generation、API・方式）、`sequence`、適用した許可のID・範囲・revision、品質、許可済みデータ。ModuleContextの `generation` は文字列で、常駐所有者の `run_id` を渡す経路は#290で定める。カーソルは起動・世代・連番に束縛し、期限・上限超過や再起動で続きが読めない場合は欠落を返し、現在状態を再取得する。OSが確認した時刻だけの観測を、行為者・行為・発生時刻の揃ったMemory記録として自動保存しない。[ModuleContextProtocol](../../src/nymph_toolkit/contracts/modules.py)・[既存の観測入力](0052-v1.14-event-alignment.md)

拒否、撤回、OSのアクセス拒否、対象消失、非対応、一時取得不能、期限切れ、連続性欠落を照会結果で識別する。通信の `LinkFailure`、`OutcomeUnknown` 等は既存契約に従う。利用者の許可には対象アプリ・項目・期限・revisionを持たせ、範囲拡大時には再承認を求める。撤回・失効は次の境界で検証する。

1. 許可の無効化と応答の返却確定を同じ排他区間で順序付ける。キュー投入時の許可版を保持し、公開直前に照合する。
2. 対象の収集を停止し、待機中の通知、現在状態、対象履歴を消去してから撤回完了を返す。残りの許可は継続する。再許可の前後に旧許可版の観測が混入しないことを確認する。
3. 完了後にAdapterが確定する旧許可版の新規公開は0件とする。すでに返却を確定した通信中の応答・RPCの一時結果には利用側でも許可版と期限を照合する。未採用候補の失効と、明示保存済みMemoryの扱いは各利用側の契約に従う。

ロック状態を前景等の収集条件に使うことを許可画面に明示し、内部での判定とロック情報の公開を分ける。ロック中・状態不明時は前景・ウィンドウ・アイドルの取得と現況表示を止める。解除・復帰後は許可・ロック状態を再照合し、取得し直した状態だけを現在値として返す。復帰時に欠落を報告し、スリープ通知が届かなかった区間を推定で埋めない。[WTSのSessionFlags](https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/ns-wtsapi32-wtsinfoex_level1_w)・[常駐時の起動・停止](0044-resident-runtime-roadmap.md)

## 保持と実機測定の候補値

次の値は#290で比較・採否判断する初期案で、B20の実測結果は未取得。

| 対象 | 試験に使う候補値・測り方 |
|---|---|
| 保持と容量 | 生通知はRAMに最大256件、正規化済みの変化はRAMに最大15分・4,096件・16 MiB。各上限のうち最初に達した条件で古い値を消去する。1回の履歴応答は128件までとし、JSON化した応答が通信フレーム上限に収まるよう分割する。 |
| 永続化 | 許可設定は撤回・変更まで。内容を含まない許可監査は30日、障害・負荷統計は7日を上限案とする。タイトルを将来許可する場合の試案はRAMで60秒、256文字まで。 |
| 負荷 | アイドル時の平均CPU 0.2%以下、通常作業時0.5%以下、追加メモリ64 MiB以下。PCの全論理CPU容量を100%とし、AdapterのCPU・ワーキングセットと、同一構成で無効にした場合のRuntime全体との差を記録する。 |
| 遅延と継続 | 前景P95 500 ms以内、ロックP95 1秒以内、アイドル閾値3秒以内、ウィンドウの有無12秒以内、撤回完了1秒以内。24時間の連続運転とOSスリープ復帰は別試験とし、正常停止後の所有子は0とする。 |

## 配布と判断の順序

#290で対象範囲、出力・許可経路、保持と性能の合否条件を記録する。#291では合意した契約を通常NTK wheelと公式の個別ZIPで導入し、同一Runtimeで画面・診断配信停止中の観測と再接続を試す。配布物ID候補は `ntk.desktop`。対応NTK版、独立した配布版、OS・Python範囲を明示し、manifestの `win32` に加えてWindows 11 x64での動作条件を検証する。異常終了・停止未確認時は既存の起動保留に従う。[個別配布](0045-user-adapter-composition.md)・[受入案](../acceptance.md#desktop-observation-acceptance)・[実機受入 #291](https://github.com/Tao-pyth/nymph-toolkit/issues/291)

移行期間の同梱分と全アダプタ・公式サンプルの棚卸しはそれぞれ#292、#293で扱う。#294は観測の実機受入結果を根拠にPC操作の採用・延期・見送りを判断する。採用する場合は操作専用の承認と実装子Issueを別に定める。[同梱分の移行 #292](https://github.com/Tao-pyth/nymph-toolkit/issues/292)・[全配布物の照合 #293](https://github.com/Tao-pyth/nymph-toolkit/issues/293)・[操作の採否 #294](https://github.com/Tao-pyth/nymph-toolkit/issues/294)
