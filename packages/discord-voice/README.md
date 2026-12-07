# NTK Discord Voice

公式Discord Voiceアダプタの個別ZIPソースです。ZIPは既存の `ntk.voice.observation/1` だけを提供し、同意済みセッションの一時的な音声観測を行います。候補台帳、Memory保存、学習、外部AI送信は含みません。

ZIPにはNode bridge、固定依存manifest/lock、ASRモデルの識別manifestと準備コマンドを含みます。Bot token、Nodeの `node_modules`、Vosk本体、ASRモデル、利用者設定、音声・文字起こしは含めません。

## 依存を明示して準備する

Runtimeを起動するPython環境へ `vosk==0.3.45` を明示導入します。ZIPカタログはPython依存を自動導入せず、宣言した版が起動時に一致することを確認します。

この候補で動作を検証する構成はWindows x64とLinux x64です。Vosk 0.3.45の公式wheelにはWindows ARM64向けがなく、Linux ARM64はwheelがありますが、この候補では受入していません。アダプタZIPの互換metadataが宣言できるのはOS名までなので、その他のCPU構成を対応済みとは扱いません。

Node.js 24.17以上とpnpm 11.25.0を用意し、ZIP内の `src/nymph_toolkit_discord_voice/node/package.json` と `pnpm-lock.yaml` をコピーした外部ディレクトリで依存を明示導入します。

```powershell
pnpm install --frozen-lockfile
```

設定の `node_modules_path` には、その `package.json` と `node_modules/` を含むディレクトリを指定します。RuntimeやZIP導入がNode依存を取得することはありません。

モデル準備コマンドはZIPの展開先にある `src` をPython import pathへ加えて実行します。

```powershell
$env:PYTHONPATH = 'D:/ntk-config/adapters/packages/ntk.discord_voice/1.19.0/<zip-sha256>/src'
python -m nymph_toolkit_discord_voice.prepare_model --destination 'D:/ntk-data/vosk-model-small-ja-0.22'
Remove-Item Env:PYTHONPATH
```

このコマンドは公式配布元の `vosk-model-small-ja-0.22` のzipサイズ・SHA-256を確認し、展開後の全ファイルもmanifestと照合してから配置します。Runtimeはモデルを取得しません。

## 構成と資格情報

構成では `node_executable`、`node_modules_path`、`model_path` に絶対パスを指定します。 `guild_id` と `voice_channel_id` はDiscord IDの文字列、`bot_token_ref` は `credential:NTK_DISCORD_BOT_TOKEN` のような資格情報参照です。token値は構成へ書かず、参照名に対応する環境変数かNTK既定のユーザー資格情報ファイルへ登録します。環境変数が優先されます。

VoiceはRuntime起動だけではDiscordへ接続しません。`start_session` の明示要求とADR 0038に定める告知・参加者の同意が必要です。撤回・期限・停止時は保持中の音声と観測を破棄し、Adapter所有のhelperと処理資源を回収します。Bot tokenや音声本文を設定、診断、ログへ出しません。

旧wheelの `nymph_toolkit.adapters.discord_voice` は互換経路として残ります。ZIPへの移行は明示選択と手動設定で行い、旧設定や資格情報を自動コピーしません。
