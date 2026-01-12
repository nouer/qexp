### Qiitaユーザ記事バックアップCLI 基本設計書

#### 目的
- 指定したQiitaユーザの**記事一覧（ページング込み）を取得**し、ローカルへバックアップする。
- 各記事ごとにディレクトリを作成し、以下を保存する:
  - 記事Markdown（記事内画像URLはローカル相対パスに書き換え）
  - 画像ファイル（記事ディレクトリ配下の `images/` に保存）
- 最上位に「ユーザ名」ディレクトリを作成する。
- **途中停止・異常終了しても再開可能**（どこまでエクスポート済みかを記録）。
- 最後に、記事一覧のMarkdown（インデックス）を生成する。
- **ユニットテスト100%カバレッジ**、**コメント/Docstringから自動ドキュメント生成**を行う。

---

### 前提・取得元
- 対象ユーザのItemsページ（例）: [QiitaユーザのItemsページ](https://qiita.com/nouernet#items)
- Itemsページはページングになっている想定。

---

### 取得方式（推奨アーキテクチャ）
#### 第一候補: Qiita API v2
HTML構造変更の影響を受けにくく、ページング取得が安定するため、Qiita API v2を第一候補とする。

- 記事一覧取得: `users/{user_id}/items?page=&per_page=`
- 記事メタ取得（単一記事モード）: `items/{item_id}`
- 記事本文（Markdown）:
  - 記事URLの末尾に **`.md`** を付けて取得（例: `https://qiita.com/<user>/items/<id>.md`）

#### 代替手段: HTMLスクレイピング（将来の切替余地）
API制限や仕様差異がある場合に備え、実装は取得方式を差し替え可能な構造にする。

---

### 出力ディレクトリ設計
出力先ルートを `--out`（デフォルト: カレントディレクトリ）とし、以下を作成する。

```text
<out>/
  <user_id>/
    state.json                # 再開用の進捗・取得済み情報（最重要）
    items.json                # 取得した記事メタ一覧（固定のキャッシュ）
    articles.md               # 記事一覧Markdown（最終成果物）
    <safe_slug_or_item_id>/   # 記事ごとのディレクトリ（衝突しない命名）
      article.md              # 画像URLを書き換え済みMarkdown
      meta.json               # 記事メタ（title/url/created/updated等）
      images/
        xxxx.png
        yyyy.jpg
```

#### 記事ディレクトリ命名
- 原則: `<item_id>_<slug>`
  - `slug` はタイトルから生成（危険文字除去、長さ制限）
  - `slug` が空でも `item_id` を含めて一意性を担保する
- 衝突時も `item_id` を含めることで必ず分離できる設計とする。

---

### コンポーネント設計（モジュール分割案）
#### `cli.py`
- 引数解析（ユーザ名、出力先、再開、上書き、並列度、待機時間、ログレベル等）
- 終了コードの統一

#### `qiita_client.py`
- HTTPアクセス（タイムアウト、リトライ、User-Agent、レート制御）
- 記事一覧取得（ページング）
- 記事本文（Markdown）取得

#### `state_store.py`
- `state.json` の読み書き（**原子的更新**: 一時ファイルへ書込み→リネーム）
- 再開ロジック（未完了記事のみ処理対象）

#### `exporter.py`
- 記事単位のエクスポート手順
  - 記事ディレクトリ作成
  - `meta.json` 保存
  - Markdown加工
  - 画像ダウンロード

#### `markdown_assets.py`
- Markdown内画像リンク抽出・正規化・置換
- 画像ファイル名決定（重複回避、クエリ除去、拡張子推定）

#### `index_writer.py`
- `articles.md` 生成（ローカルへの相対リンク、タイトル、日付、元URL）

#### `models.py`
- `dataclass`/型定義（Item, State, ImageAsset等）

#### `errors.py`
- 例外クラス（ネットワーク、パース、I/O、整合性）

---

### 処理フロー（再開可能設計）
#### 1) 初期化
- `<out>/<user_id>/` を作成する
- `state.json` が存在する場合:
  - `--resume` なら読み込んで続きから再開
  - `--no-resume`（または未指定）なら新規作成（上書き/退避方針はCLIで制御）
- `items.json` が存在しない場合のみ、ページングで記事一覧を取得し保存する
  - **記事一覧のスナップショットを先に固定**することで、途中停止しても対象集合がぶれない。

#### 2) 記事エクスポート（1件ずつ、都度state更新）
各記事について以下を実施する。
- 記事ディレクトリ作成
- `meta.json` 保存
- Markdown取得 → 画像抽出 → 画像ダウンロード → Markdown内URLを `images/<file>` に置換 → `article.md` 保存
- 完了したら `state.json` を更新
  - 記事単位で `exported=true`
  - 画像一覧（source URL / local path / status）等も記録する

追加（実装済み）:
- **進捗ログ**: `[n/N] START/SKIP/OK/NG` をタイムスタンプ付きで出力する
- **記事単位のタイムアウト＋リトライ**:
  - 1記事が一定秒数（デフォルト180秒）を超えた場合、その記事を中断してリトライする
  - リトライ回数は指定可能（デフォルト2回、合計試行回数は 1 + retries）

**重要**: `state.json` は「最後に完了した記事番号」ではなく「記事IDごとの完了フラグ」を持つ。順序変更・部分成功に強くなる。

#### 3) 最終インデックス生成
- `items.json` + `state.json` を参照して `articles.md` を生成する
- 出力内容例:
  - タイトル
  - 日付（作成/更新）
  - ローカルMarkdownへのリンク
  - 元Qiita URL

---

### Markdown画像リンクの書き換え仕様
#### 対象（最低限）
- インライン画像: `![alt](URL "title")`
- 参照形式: `![alt][id]` + `[id]: URL "title"`（可能なら対応）

#### 処理方針
- `http://` / `https://` のみダウンロード対象とする
- ファイル名決定:
  - URLのbasenameを基本
  - 同名衝突や不正文字は回避（連番付与、またはURL由来の短縮ハッシュ）
  - 拡張子が無い場合は `Content-Type` から推定（例: `.png`）
- Markdown置換後の参照は、記事ディレクトリからの相対パスで `images/<filename>` に統一する

---

### 進捗記録（`state.json`）データ案
- `version`: 状態フォーマットバージョン
- `user_id`
- `items`:
  - `item_id`:
    - `title`
    - `url`
    - `exported`（bool）
    - `article_dir`
    - `markdown_file`
    - `images`: [{`source_url`, `local_path`, `status`}]
    - `last_error`（失敗時の要約。再開時の判断材料）

---

### CLI仕様案
#### コマンド例
- `qiita-backup nouernet --out ./backups --resume`

#### 単一記事エクスポート（記事ID指定）
- `qiita-backup nouernet --item-id 790e1b3b07ea9545e436 --out ./backups --resume`

#### オプション案
- `--out PATH`
- `--resume / --no-resume`
- `--item-id <item_id>`
- `--refresh-items`（`--resume` 時でも記事一覧を再取得して `items.json` を更新）
- `--per-page N`
- `--timeout SEC`
- `--sleep SEC`（レート抑制）
- `--overwrite`（記事ディレクトリを再生成する扱い）
- `--item-timeout-seconds SEC`（1記事の処理がこの秒数を超えたら中断しリトライ）
- `--item-retries N`（1記事あたりのリトライ回数）
- `--verify`（未エクスポートや不整合を検証して表示）
- `--fix`（失敗/欠損している記事だけ再実行して修復）

#### 終了コード
- `0`: 全件成功
- `1`: 一部失敗（stateに残す。再開可能）
- `2`: 致命的エラー（初期化不能など）

---

### テスト設計（100%カバレッジ）
#### 方針
- `pytest` + `pytest-cov` を使用し、`--cov-fail-under=100` を必須化する
- 外部I/Oは完全モック化する
  - HTTP: `responses` または `requests-mock`
  - ファイル: `tmp_path`（必要に応じて `pyfakefs`）

#### 重点テスト観点
- ページング取得が全件を収集できること
- `state.json` による再開（途中まで `exported=true` のケース）
- 画像URL抽出・置換（クエリ付き、同名衝突、拡張子無し等）
- 原子的state更新（temp→renameの順序で壊れないこと）
- `articles.md` の生成内容（リンク・順序・メタ情報）

---

### ドキュメント自動生成
#### 方針
- 各公開関数/クラスにDocstring（引数・戻り値・例外）を付与する
- `pdoc` 等でHTMLドキュメントを生成し、`docs/` 配下へ出力できるようにする

---

### 非機能要件（最低限）
- タイムアウト、リトライ、指数バックオフ（過剰実装は避けつつ、失敗耐性を確保）
- 文字コードはUTF-8固定
- ログで進捗を可視化（タイムスタンプ、何件目/総数、現在の記事、画像DL結果）

