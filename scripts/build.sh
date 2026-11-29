#!/bin/sh
# 唯一のビルド手順（手元・CI 共通）。リポジトリルートで ./scripts/build.sh を実行する
set -eu

# 1. 検証: 公開ディレクトリ全体
uv run python -m wil.records

# 2. 生成
# --- pre-build generation: 後続 spec がここに生成コマンドを追加する ---

# 3. ビルド
uv run zensical build --clean --strict

# 4. 後処理と検査: リンク展開用メタ情報（失敗したら公開しない）
uv run python -m wil.preview

# 5. 付録: 実装の解説ページ（content/ の許可リストを広げずに公開するため、ビルド後にコピー）
# cp docs/implementation.html site/implementation.html
