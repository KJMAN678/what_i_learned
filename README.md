# what_i_learned

日々の学習ログを GitHub Pages で公開するサイト。この README は `content/` の外にあるため公開されない。

## ログの書き方

- 置き場所: `content/logs/YYYY-MM-DD.md`（1 日 1 ファイル。例: `content/logs/2026-11-23.md`）
- ファイル名は暦上存在する日付の `YYYY-MM-DD.md` にする。文字コードは UTF-8
- 先頭に frontmatter を書く。`tags` は必須（1 個以上のリスト）、`summary` は任意（1 行）

```markdown
---
tags:
  - aws
  - lambda
summary: Lambda のコールドスタート対策を調べた
---

## 学んだこと

- SnapStart
  - Java 以外でも使える条件
```

- `tags` は単一の文字列では書けない（検証で不可になる）

```yaml
tags: aws        # 不可
tags: [aws]      # 可
```

- 見出しは `##` 以下を推奨（`#` を書くとページのタイトルが日付から置き換わる）

## 確認と公開

| 目的 | コマンド |
|------|----------|
| プレビュー | `uv run zensical serve` |
| ログの検証 | `uv run python -m wil.records [パス ...]`（省略時は `content/` 全体） |
| コミット前検査を全件に実行 | `uv run pre-commit run --all-files` |
| ビルド（検証込み、`site/` に出力） | `./scripts/build.sh` |
| リンク展開用メタ情報の検査のみ（`./scripts/build.sh` の後） | `uv run python -m wil.preview --check` |

(WIP) 実装の解説は `docs/implementation.html`。ビルド時に `site/` へコピーされ、https://kjman678.github.io/what_i_learned/implementation.html で公開される。

公開は `main` に push するだけ。GitHub Actions がテスト・ビルドのあと GitHub Pages にデプロイする。途中で失敗した場合、公開内容は前回のまま。

## リンク展開（プレビュー）の確認

ビルド時に、全ページのリンク展開用メタ情報（タイトル・説明文・画像・URL など）と共有用画像を自動で検査する（`./scripts/build.sh` の最後の段）。実際に Discord / Slack でどう表示されるかは、公開後に次の手順で確認する。

### 手順

1. `main` に取り込み、GitHub Actions のデプロイが成功したことを確認する
2. 次の URL を Discord と Slack にそれぞれ貼る（自分だけのチャンネルや DM でよい）
   - 最新のログ: `https://kjman678.github.io/what_i_learned/logs/YYYY-MM-DD/`
   - トップ: `https://kjman678.github.io/what_i_learned/`
3. 表示を確認する
   - タイトル: ページのタイトルが出ている
   - 説明文: `summary`（無ければ本文の冒頭）が出ていて、Markdown の記号が残っていない
   - 画像: 表示されている。日本語が欠けていない。ログでは日付が入っている。長いタイトルは末尾が「…」で省略されている
4. 結果を [`.kiro/specs/01-2-preview/manual-check.md`](.kiro/specs/01-2-preview/manual-check.md) に 1 行追記する

### 古い表示が残る場合

Discord と Slack は一度取得した表示をしばらく保持する。修正後に古い表示が出るときは次を試す。

- 末尾にクエリ文字列を付けた別の URL で確認する（例: `.../logs/2026-11-23/?v=2`）。各サービスからは新しい URL として扱われる
- Slack: 投稿したメッセージのプレビューを消して貼り直す。それでも古い場合は時間をおいて（キャッシュの期限切れ後に）再度貼る
- Discord: メッセージを削除して再投稿する。古い表示が続く場合は上記のクエリ文字列付き URL を使う

## オーナーの初回作業

1. 依存を入れる: `uv sync`
2. コミット前検査を有効にする: `uv run pre-commit install`
3. コミット前検査のフックを取得する（初回に 1 回）: `uv run pre-commit install-hooks`
4. GitHub のリポジトリ設定 → Pages → Source を「GitHub Actions」に切り替える
5. `scripts/build.sh` を実行権付きでコミットする。`git add` 後に `git ls-files -s scripts/build.sh` が `100755` で始まることを確認し、違えば `git update-index --chmod=+x scripts/build.sh`
