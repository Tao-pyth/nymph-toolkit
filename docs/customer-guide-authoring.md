# 顧客向け主要Docsの更新・同期・配布

[ADR 0030の後続決定](adr/0030-customer-docs-as-primary.md)・[#356](https://github.com/Tao-pyth/nymph-toolkit/issues/356)に従う。導入担当者・開発担当者向けの[Markdown原稿](customer-guide.md)（本文・表・Mermaid図・表紙）と[確認証跡](customer-guide.sources.json)が正本。PDF・HTMLは同じ原稿から作る。対象版と公開済み版は表紙と証跡で区別する。将来の採用方針は、利用できる機能と区別して記載する。

## 資料専用タスクで更新する

通常の開発、一般CI、ローカル検証では原稿・証跡・生成物に触れない。製品Issue・採用ADR・技術検証記録に残る仕様や事実を、資料担当が以下の手順で取り込む。

1. 3暦日ごとの対象日に、前回の証跡を反映したmain上のコミットから今回のSHAまでの変更を調べる。専用ワークフローのログに基点と統合履歴が出る。対応するPR・Issue、前回以降のIssue上の判断、ADR、`docs/validation/` の技術記録、公開記録を確認する。初回や履歴が不足する場合は全履歴を取得して検査する。Issueのみの判断も資料担当が照合する。
2. 専用担当が本文・表・図・表紙を確認し、必要な訂正を専用の変更にまとめる。機能、契約、利用、失敗時の動作、制約、版や公開状態を実装と照合する。表紙の版行は3行目、改ページは `<!-- pagebreak -->` とする。対象版・状態・公開版・確認日を証跡と揃える。
3. 入力が変わったら、照合した章・図、参照Issueや判断、反映箇所または変更不要の理由を記録する。例の理由を実際の内容に置き換える。ハッシュだけの承認はしない。専用の変更をコミットした後、履歴のあるクリーンなcheckoutで専用検査を行う。

```powershell
python tools/check_customer_docs.py --write --review-note '参照Issue、照合した章・図、変更内容または変更不要の理由'
```

未同期なら定期処理は生成前に停止する。原稿の改訂・確認は人が担い、Actionsに書き込み権限を与えない。照合対象はpyproject、ルートMarkdown、技術文書・ADR・技術検証記録、契約基準、src・examples・packages、顧客原稿と生成入力。生成引継ぎ書と顧客資料の検証履歴は循環を避けて除く。移行初回は新たに対象となった技術記録も照合する。

`python -m tools.customer_preview --check` は専用の回帰試験、顧客文書の書式とリンク、原稿・証跡、前回の証跡からの理由変更を検査する。定期の対象日・手動・タグでは専用ワークフローが実行する。同じコミットと条件で成功済みなら繰り返さない。意味の確認と生成時の表示確認は専用の作業記録に残す。

## 開発プレビューを取得する

[Customer document builds](https://github.com/Tao-pyth/nymph-toolkit/actions/workflows/customer-docs.yml)は日次の06時17分JSTを起動予定とし、run作成日の日本時間で2026年12月15日からの経過日数が3の倍数ならmainの確定SHAを比較する。月末でも間隔は変わらない。実行されなかった枠は次の対象日に比較する。

- 前回生成に成功した定期runのSHA・入力ハッシュ・試行番号付きartifactが有効で、今回の入力と一致すれば生成を省く。生成なしの回は比較基準を進めない。初回、前回失敗、中断、成果物の欠落・失効、履歴から比較不能の場合は生成する。
- 原稿検査が一時的な障害で失敗し、同じコミットで再試行するときは、失敗したrunを[再実行する](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)。再実行には元のSHAとrefが使われる。原稿・証跡・検査を修正して新しいコミットを作ったときは、修正後のrefで `preview` を新規実行するか、修正をmainに反映して次の対象日を待つ。
- 比較には本文・図・表紙（確認日だけ除外）、版と公開状態、生成・検査コード、CSS、依存と生成環境の定義を含める。理由や確認対象ハッシュだけの更新では再生成しない。生成したJSONとリンクはその生成時のSHAを維持する。
- レイアウト・生成コード・フォント・ブラウザーの変更時などは、ActionsのRun workflowで対象ブランチを選び `preview` を指定する。差分と日付にかかわらず生成し、表示を確認する。手動実行は定期比較の基準に含めない。既定ブランチにワークフローが入る前は下記のローカル手順を使う。

成功runの `customer-preview-…` を取得する。開発プレビューは各ページとJSONに用途を表示する。定期実行はRelease、タグ、Pagesを変更しない。

## 専用担当が必要な場合だけローカル生成する

Node.js 24、pnpm 11.25.0、日本語フォント、Chromiumを使う。Linux CIはPlaywrightの `install --with-deps chromium` とfonts-noto-cjkを使う。

```powershell
pnpm --dir tools/customer-docs install --frozen-lockfile
pnpm --dir tools/customer-docs exec playwright install chromium
python -m pip install -r tools/customer-docs/requirements.txt
node tools/customer-docs/build.mjs
python tools/check_customer_docs.py --artifacts output/pdf --render-dir output/pdf/pages
```

必要なら生成時に `--python .venv/Scripts/python.exe` や `--browser 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'` を付ける。未コミットのローカル出力もプレビュー扱いとする。

## 正式公開前の受入

[正式公開手順](release.md)で確定したタグの解決先または最終コミットの40桁SHAを独立に取得する。3日周期を待たない。タグpushでは専用のCustomer document buildsが公開用の生成と検査を行う。タグ作成前はRun workflowで対象refと `release` を選び、同じSHAを `release_sha` に入力する。refが進んだ場合は不一致で停止する。いずれも公開操作は行わない。

成功した該当runの `customer-release-<SHA>-<試行番号>` またはタグ検査の `customer-docs-<SHA>-<試行番号>` を取得する。保持は最長90日。試行・SHAと有効期限を確認し、同じクリーンなcheckoutで再検査する。新規に生成する場合のみ次のnode行を実行し、再利用時は取得した一式を空の出力先に展開する。

```powershell
$target = git rev-parse --verify '対象タグまたは確定SHA^{commit}'
python -m tools.customer_preview --check
node tools/customer-docs/build.mjs --release-sha $target
python tools/check_customer_docs.py --artifacts output/pdf --release-sha $target --render-dir output/pdf/pages
```

コマンドが失敗したら停止する。別SHA、dirty、開発プレビュー、診断用（7日保持）、期限切れ、未合格の成果物は使用しない。失効時は同じSHAから生成し直す。ハッシュ検査だけで公開しない。

1. Markdown・PDF・HTMLで版、公開状態、本文、表、図、参照先を照合する。PDFiumで再描画した全ページを表示し、文字欠け、重なり、図の可読性、余白を確認する。
2. 公開Issueに最終SHA、CI・生成元、検証日時と環境、ページ数、図数、全ページの確認結果、各ファイルのSHA-256を残す。再利用は同一SHA・同一ハッシュでこれらの検証を確認できる場合に限る。
3. `output/pdf/NTK-v<対象版>-Customer-Guide-ja` の.md・.pdf・.html・.jsonの4点をチェックサムに含める。JSONは参照SHA、原稿・証跡・生成入力・出力のハッシュ、生成日時、用途、ブラウザー、配置検査を記録する。PNGは確認用。HTMLにはCSSと描画済みSVGを含める。生成物はGitへ追加せず、公開済みのタグと添付を保持する。

新運用を含まない既存PR・公開候補には当時の検査と受入記録を使う。旧形式のJSONを新しい形式に書き換えず、公開対象SHAと実物の一致、全形式・全ページの確認を必須とする。
