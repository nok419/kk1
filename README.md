# mac_pipeline

macOS向けのYouTubeコメント収集・ベクトル化パイプラインです。

## 基本的な使い方（環境構築から実行まで）

1) 仮想環境を作成して依存をインストール

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r mac_pipeline/requirements.txt
```

2) APIキーを用意

- `mac_pipeline/data_collection/api.txt` にキー文字列を1行で保存  
  もしくは `YOUTUBE_API_KEY` 環境変数を設定

3) ターゲットを確認

- `mac_pipeline/config/target.csv` にチャンネルハンドルやIDを記載  
  （同梱のサンプルは適宜編集してください）

4) 実行

```bash
python -m mac_pipeline.main --config mac_pipeline/config/pipeline_config.yaml
```

出力は `mac_pipeline/data/dump/` に単一のダンプとして蓄積されます。

## APIキー・埋め込みモデルの変更

- APIキー
  - `mac_pipeline/data_collection/api.txt` を書き換える
  - もしくは `YOUTUBE_API_KEY` 環境変数を設定

- 埋め込みモデル
  - `mac_pipeline/config/pipeline_config.yaml` の `vectorization.model_name` を変更  
  - 例: `cl-nagoya/ruri-v3-310m`

※ 初回はモデルのダウンロードが行われるため、ネットワーク接続が必要です。

## オプション設定

`mac_pipeline/config/pipeline_config.yaml` で主に以下を調整できます。

- `input.targets`
  - `mode: csv | ranking | [csv, ranking]`
  - `csv.path`: ターゲットCSV（同梱の `config/target.csv` を参照）
  - `ranking.path`: ランキングCSV（必要時のみ）
- `collection`
  - `videos_per_channel`: チャンネルあたりの動画数
  - `sort_by`: `date` / `popularity`
  - `include_replies`: 子コメントを含めるか
  - `max_comments_per_video`: 動画あたりの上限コメント数
  - `max_replies_per_thread`: スレッドあたりの返信上限
- `filters.videos`
  - `min_view_count` / `max_view_count`
  - `min_comment_count`
  - `published_after` / `published_before`
  - `require_comments`
- `filters.comments`
  - `min_like_count`
  - `min_length`
- `output`
  - 出力先ディレクトリとファイル名
- `vectorization`
  - `enabled`: 埋め込み実行の有無
  - `batch_size` / `chunk_size`
  - `device`: `auto` / `cpu` / `cuda`

## 簡易コードマップ

- `mac_pipeline/main.py`  
  エントリーポイント。設定読み込み → 収集 → ダンプ → ベクトル化。

- `mac_pipeline/collectors/youtube_collector.py`  
  YouTube Data API からチャンネル/動画/コメントを取得。返信収集とフィルタ適用。

- `mac_pipeline/target_selector.py`  
  `target.csv` / `ranking.csv` から収集対象を選定。

- `mac_pipeline/persistence/dump_writer.py`  
  `channels.csv` / `videos.csv` / `comments.csv` を単一のダンプとして追記。

- `mac_pipeline/vectorization/vectorizer.py`  
  `comment_embeddings.feather` を生成し、同一コメントの重複を除外。

- `mac_pipeline/config/pipeline_config.yaml`  
  収集・フィルタ・出力・ベクトル化の設定。
