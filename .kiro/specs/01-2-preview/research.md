# Research & Design Decisions

## Summary
- **Feature**: `01-2-preview`
- **Discovery Scope**: Extension（01-daily-log-page のビルド手順への追加。外部依存は Zensical 内蔵機能の実機検証）
- **Key Findings**:
  - Zensical 0.1.1 は `social` プラグインを内蔵し、`og:*` / `twitter:*` のメタ情報と 1200×630 の PNG をページごとに生成する。実機で `https://kjman678.github.io/what_i_learned/assets/images/social/logs/2026-11-23.png` の絶対 URL が出ることを確認した
  - 既定の `site_description` が無いと説明文は出ない。説明文は `page.meta.description` だけを見るため、`summary` は拾われない（カスタムレイアウトで解決できる）
  - 画像生成は **ビルド時に Google Fonts（`fonts.google.com`）からフォントを取得する**。既定は Roboto で日本語が出ない。`font_family = "Noto Sans JP"` で日本語が描画される
  - 日本語タイトルは単語区切りが無いため折り返されず、1 行で切れる（省略記号なし）
  - テンプレート（MiniJinja）に `striptags` が無く、レイアウト内で本文から抜粋を作れない。`meta-descriptions` プラグインは「見出しより前の最初の段落」しか使わず、見出し・箇条書き主体のログには効かない

## Research Log

### Zensical の OGP / ソーシャルカード対応
- **Context**: 要件 1・3 を、自前実装と内蔵機能のどちらで満たすか
- **Sources Consulted**: https://zensical.org/docs/compatibility/mkdocs/plugins/ （social の節、since 0.0.67）、インストール済み `zensical` 0.1.1 のパッケージ（`config.py`、ネイティブ拡張内に埋め込まれた既定レイアウト）、実機ビルド
- **Findings**:
  - 設定は `[project.plugins.social]`。キーは `cards`, `cards_dir`, `cards_layout`, `cards_layout_dir`, `cards_layout_options`, `cards_include`, `cards_exclude`, `cache`, `cache_dir`
  - 既定レイアウトは Jinja テンプレートを含む YAML（MIT、Martin Donath）。`tags:` に `og:title` / `og:description` / `og:image*` / `og:url` / `twitter:*` を持ち、`layers:` に画像の構成を持つ。`cards_layout_dir`（既定 `layouts`、プロジェクト直下）に同名でないレイアウトを置いて `cards_layout` で選べる
  - `site_url` 未設定では「カードは生成されるがメタ情報にリンクされない」警告が出る（本プロジェクトは設定済み）
  - 実機: `og:image` は絶対 URL、`og:image:width/height` は 1200/630、`twitter:card` は `summary_large_image`
  - `og:site_name` と `og:locale` は既定では出ない
- **Implications**: 画像生成は自前実装せず内蔵プラグインを採用する。レイアウトを自前の 1 ファイルに差し替えて、説明文・日付・サイト名・言語を制御する

### 日本語フォントとビルド時のネットワーク
- **Context**: 要件 3.4（日本語の文字化けなし）と 3.9（外部送信なし）
- **Findings**: フォントは `fonts.google.com` から取得される（失敗時は `failed to fetch font family` でビルド失敗）。`Noto Sans JP` で日本語が欠落なく描画されることを実機で確認。取得はビルド時のみで、公開サイトの実行時には発生しない。ページ内容や秘密情報は送られない
- **Implications**: 要件 3.9 の原文は「外部サービスを呼ばない」で、この採用と衝突する。意図（LLM を使わない、秘密情報を送らない。tech.md / roadmap の制約）に合わせ、3.9 を「LLM を用いず、秘密情報を外部へ送らずに」へ修正した。フォントは `.cache/plugin/social`（gitignore 済み）にキャッシュされる。取得に失敗した場合はビルドが失敗し、要件 3.8 のとおり公開は行われない（fail-closed）

### 説明文の決定（summary 優先、無ければ本文冒頭）
- **Findings**:
  - レイアウトの `page.meta.get("summary")` は参照できる（実機で `summary: 技術書を読んだ` が `og:description` に出た）
  - `striptags` は使えない。`meta-descriptions` は段落のみ対象で、実在ログ（`2026-11-23.md`）のように見出しと箇条書きだけの本文では生成されない
  - ビルド前生成（content を書き換える）方式は、手書きログの frontmatter を触るため採らない
- **Implications**: 「本文冒頭から 120 文字」は Zensical の機能だけでは満たせない。`wil.records` の `Record.body` から抜粋を作り、ビルド後に該当 3 タグを差し替える後処理を 1 つだけ持つ。同じ関数が検査（要件 5）にも使われるので、後処理が効いていることを検査で保証できる

### 画像のタイトル省略と日付
- **Findings**: タイトルは `line.amount: 3` でも日本語では 1 行で切れる。日付はレイアウト内で `page.url[5:15]` から取れる（`logs/YYYY-MM-DD/` のページだけ）。ロゴが無いとサイト名の位置が 160px に寄る（既定レイアウトの座標）
- **Implications**: レイアウトで `truncate` により字数を制限して「…」を付ける。文字数は実装時に実画像で調整する。サイト名の x 座標をロゴ無しの 64 に直す。日付は下部に 1 層追加する

## Architecture Pattern Evaluation

| Option | Description | Strengths | Risks / Limitations | Notes |
|--------|-------------|-----------|---------------------|-------|
| A. 内蔵 social + カスタムレイアウト + 小さな後処理（採用） | メタ情報と画像は Zensical、本文抜粋だけ Python で差し替え・検査 | 画像生成を自前で持たない。追加依存なし | ビルド時に Google Fonts へ依存。後処理は出力 HTML の書式に依存 | 検査が書式変化を検出する |
| B. 全部自前（Pillow + 同梱フォント + テンプレート上書き） | 画像もメタ情報も Python で生成 | ネットワーク依存なし | 依存追加、フォント同梱（数 MB）、実装量大 | 簡素さの方針に反する |
| C. 内蔵 social のみ（本文抜粋なし） | 設定だけ | 最小 | summary 無しログの説明文が空（要件 2.2 未達） | ユーザーが本文冒頭を選択済み |

## Design Decisions

### Decision: 画像・メタ情報は Zensical 内蔵 social を採用する
- **Context**: 要件 1、3、4
- **Alternatives Considered**: 上表 B、C
- **Selected Approach**: 上表 A
- **Rationale**: tech.md の「Zensical 組み込み機能を優先、依存を増やさない」に合致。画像生成の実装と保守を持たずに済む
- **Trade-offs**: ビルド時のネットワーク依存と、Zensical 0.1.x（pre-1.0）の仕様変更への追随
- **Follow-up**: Zensical のバージョンを上げるときは、検査が通ること・画像を目視することを再確認する

### Decision: 後処理は「説明文の差し替え」と「検査」だけに限定する
- **Context**: 要件 2.2 / 5。Zensical に hooks は無い
- **Selected Approach**: `wil.preview` の 1 モジュール。`describe(record)` を差し替えと検査の双方が使い、ログ以外のページは検査のみ
- **Rationale**: 出力 HTML を書き換える箇所を、説明文の 2 タグ（`og:description`、`twitter:description`）に絞ることで、書式変化に対して壊れたときにビルドが失敗する範囲を小さくする
- **Follow-up**: 差し替え対象のタグが見つからない場合は黙って成功させず、失敗として報告する

### Decision: 共有画像にはタイトル・サイト名・ログの日付のみ載せる（説明文は載せない）
- **Rationale**: 説明文を画像に入れると、後処理で差し替えた説明文と画像が食い違う。要件 3.2 / 3.3 は説明文を求めていない

## Risks & Mitigations
- Google Fonts に到達できずビルドが失敗する — fail-closed（公開されない）。再実行で回復。恒常的に問題なら要件 3.9 の方針ごと再検討
- Zensical の更新で `og:*` の書式やレイアウト仕様が変わる — 検査（要件 5）が欠落を検出して失敗する。バージョンは固定済み
- 日本語タイトルの省略位置が不自然 — 実画像の目視確認を手順書（要件 6）に含める
- Discord / Slack が古い表示をキャッシュする — 手順書に別 URL での確認と再取得方法を記載

## References
- [Zensical: plugins（social, meta-descriptions）](https://zensical.org/docs/compatibility/mkdocs/plugins/) — social の設定キー、`site_url` 要件
- [Zensical: customization](https://zensical.org/docs/customization/) — `extrahead`、`custom_dir`（本設計では使わない）
- インストール済み `zensical` 0.1.1 の既定ソーシャルカードレイアウト（MIT）— レイアウトの変数・構造の根拠
