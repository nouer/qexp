### Qiitaユーザ記事バックアップCLI

指定したQiitaユーザの記事を取得し、記事Markdownと記事内の画像をローカルへバックアップする **CLIツール**です。  
途中で停止・異常終了しても、進捗を記録して **再開**できる設計です。

参照（記事リストのイメージ）: [QiitaユーザのItemsページ](https://qiita.com/nouernet#items)

---

### できること（実装）
- **ユーザの記事一覧をページング込みで取得**してスナップショット（`items.json`）として保存
- 記事ごとにディレクトリを作成し、以下を保存
  - 記事Markdown（画像URLはローカル相対パスへ書き換え）
  - 画像ファイル（記事ディレクトリ配下の `images/`）
- **途中停止・異常終了から再開**（`state.json` に記事単位の完了状態を記録）
- 最後に、記事一覧のMarkdown（`articles.md`）を生成

---

### 出力ディレクトリ構造
`--out`（デフォルト: カレント）配下に、まずユーザ名ディレクトリを作成します。

```text
<out>/
  <user_id>/
    state.json
    items.json
    articles.md
    <item_id>_<slug>/
      article.md
      meta.json
      images/
        ...
```

---

### 再開仕様
- `items.json` に記事一覧（対象集合）を固定し、`state.json` に記事ごとの進捗（export済みフラグ等）を保存します。
- 途中で停止しても、未完了の記事のみ再処理できる前提です。

---

### 使い方
#### 全件エクスポート

```bash
qiita-backup nouernet --out ./backups --resume
```

#### 単一記事エクスポート（記事ID指定）
記事IDを渡して、1件だけエクスポートできます。

```bash
qiita-backup nouernet --item-id 790e1b3b07ea9545e436 --out ./backups --resume
```

#### 実行結果の表示
実行後に **成功/失敗の集計** と、記事ごとの **ローカル保存先**（および画像の成否）が表示されます。

#### 全件取得時の途中経過（進捗表示）
`[n/N] START/SKIP/OK/NG` の形式で **途中経過** を表示します。各行には **タイムスタンプ** が付きます。

#### 全件取得なのに件数が少ない場合（`--resume` の罠）
`--resume` は既存の `items.json`（記事一覧スナップショット）を使います。  
以前に単一記事モードで `items.json` が1件になっていると、全件実行でも1件だけになります。

その場合は **`--refresh-items`** を付けて記事一覧だけ再取得してください（`state.json` は保持されます）。

```bash
qiita-backup nouernet --out ./backups --resume --refresh-items
```

想定オプション（抜粋）:
- `--out PATH`
- `--resume / --no-resume`
- `--item-id <item_id>`
- `--refresh-items`
- `--per-page N`
- `--timeout SEC`
- `--sleep SEC`
- `--item-timeout-seconds SEC`
- `--item-retries N`

#### 長時間かかる記事の扱い（タイムアウト＋リトライ）
1記事の処理が **180秒（3分）** を超えた場合、その記事を中断してリトライします（デフォルト）。

- `--item-timeout-seconds`: 1記事あたりの制限秒（デフォルト: 180）
- `--item-retries`: リトライ回数（デフォルト: 2、合計試行回数は 1 + retries）
- `--overwrite`

#### verify / fix（未エクスポートの確認と修復）
- `--verify`: 未エクスポートや不整合（stateとファイルのズレ）を一覧表示します
- `--fix`: 失敗/欠損している記事だけ再実行し、最後に再度verifyして結果を表示します

```bash
qiita-backup nouernet --out ./backups --resume --verify
qiita-backup nouernet --out ./backups --resume --fix
```

---

### 開発（予定）
#### テスト
- `pytest` + `pytest-cov`
- **カバレッジ100%**を必須化（`--cov-fail-under=100`）

#### ドキュメント
- Docstringから `pdoc` 等で自動生成する想定

---

### セットアップ（開発用）
この環境はPEP 668の制約により、システムPythonへ直接 `pip install` できない場合があります。  
その場合は `venv` を使ってください。

```bash
sudo apt-get update -y
sudo apt-get install -y python3-pip python3-venv

python3 -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install -e '.[dev]'
pytest
```

### ドキュメント生成（pdoc）
```bash
. .venv/bin/activate
pdoc -o docs/api qiita_backup
```

---

### 設計書
詳細は以下を参照してください。
- `docs/qiita-backup-cli-basic-design.md`

