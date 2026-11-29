# Design Document

## Overview
公開サイトの全ページに、Discord / Slack のリンク展開が使うメタ情報（`og:*` / `twitter:*`）と、ページごとの共有用画像（1200×630 PNG）を付ける。メタ情報と画像の生成は Zensical 0.1.1 内蔵の `social` プラグインに任せ、本機能が持つのは次の 3 つだけである。

- 説明文・日付・サイト名・言語を制御するカスタムカードレイアウト 1 ファイル
- ログの説明文（`summary` 優先、無ければ本文冒頭 120 文字）をビルド後に差し込む処理
- 生成物に必要なメタ情報と画像が揃っていることの検査（ビルドと手元の両方で実行）

**Purpose**: リンクを貼るだけで内容が伝わる状態にする。**Users**: サイトのオーナー（共有する側）と、リンクを受け取る閲覧者。**Impact**: 01-daily-log-page のビルド手順に後処理を 1 段、設定に `social` プラグインを追加する。ログの書式と公開コンテンツは変えない。

### Goals
- 全公開ページで、要件 1 のメタ情報が絶対 URL つきで出る（1.1–1.6）
- ログの説明文が `summary`、無ければ本文冒頭から決まる（2.1–2.6）
- 日本語のタイトル・日付・サイト名入りの画像がページごとに公開される（3.1–3.9）
- 欠落があれば公開前にビルドが失敗する（5.1–5.5）

### Non-Goals
- テーマ・配色の改良（04-site-design）。画像は既定色（indigo）のまま
- Discord / Slack のキャッシュ制御、表示の自動確認（手動手順のみ。6.1–6.3）
- ログ書式の変更、`title` frontmatter の追加（書き手の手間を増やさない。1.6）
- 通常の `<meta name="description">` の補正（リンク展開は `og:description` を使うため対象外）

## Boundary Commitments

### This Spec Owns
- `social` プラグインの設定、サイト共通の説明文（`site_description`）
- カードレイアウト（`layouts/wil.yml`）: 出力する `og:*` / `twitter:*` の種類、画像の構成
- 説明文の決定規則 `describe(record)`（120 文字、書式除去、省略記号）
- 出力 HTML に対する後処理（ログの説明文の差し込み）と検査
- 公開後の手動確認手順（README と確認記録）

### Out of Boundary
- ログのパース・検証・データモデル（01 の `wil.records`。読むだけ）
- ページタイトルの決め方（01 が定義。タイトルを書かないログは日付由来の表示になる）
- 生成ページ（log-index 等）の内容。メタ情報の付与だけを共通の仕組みで行う
- 画像の配色・書体の改良（04）

### Allowed Dependencies
- `wil.records`（`Record`, `load_records`）。逆方向の依存は作らない
- Zensical 0.1.1 の `social` / `meta-descriptions` プラグインと、ビルド時の Google Fonts 取得
- 01 のビルド手順 `scripts/build.sh`、公開ワークフロー（ワークフローは変更しない）
- 標準ライブラリのみ（新規の Python 依存を追加しない）

### Revalidation Triggers
- `Record` の `body` / `summary` / `date` / `url_path` の形の変更（05・06・07 も同じものを読む）
- Zensical のバージョン変更（レイアウト仕様・`og:*` の出力書式・フォント取得方法）
- `site_url` またはベースパスの変更（絶対 URL の検査が変わる）
- `scripts/build.sh` の段構成の変更（後処理の位置）
- 他 spec が追加する生成ページの URL 形式の変更（検査対象の走査規則）

## Architecture

### Existing Architecture Analysis
- ビルドは `scripts/build.sh` の 3 段（検証 → 生成 → `zensical build --clean --strict`）。出力は `site/`。`docs_dir = "content"`、`site_url` 設定済み、プラグインは `tags` のみ
- Zensical に hooks と任意プラグインは無く、HTML 出力の書き換え手段は公式には提供されていない。本設計の後処理は Zensical の外（ビルド完了後）に置く
- ログは `wil.records` が唯一の読み取り口。本機能も再実装せず使う

### Architecture Pattern & Boundary Map
```mermaid
graph TB
    Logs[content logs] --> Records[wil records]
    Logs --> Zensical[zensical build]
    Layout[layouts wil yml] --> Zensical
    Config[zensical toml] --> Zensical
    Zensical --> Site[site html and png]
    Records --> Preview[wil preview]
    Site --> Preview
    Preview --> Site
    Preview --> Result[exit status]
```

- **採用パターン**: 「内蔵機能で生成 → 小さな後処理で補正 → 同じ規則で検査」。説明文の規則は `describe` に 1 か所だけ置き、補正と検査が共有する
- **依存方向**: `wil.preview` → `wil.records`。`scripts/build.sh` → `wil.preview`。Zensical は `wil` を import しない
- **Steering 準拠**: 追加依存なし、ビルド後の処理は純粋関数＋単体テスト、LLM 不使用

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| サイト生成 | Zensical 0.1.1（固定済み） | `social` プラグインでメタ情報と画像を生成 | `meta-descriptions` も有効化（ログ以外の説明文） |
| 後処理・検査 | Python 3.14 標準ライブラリ（`re`, `html`, `pathlib`） | 説明文の差し込み、検査 | 追加依存なし |
| フォント | Noto Sans JP（Google Fonts、ビルド時取得） | 画像の日本語描画 | `.cache/plugin/social` にキャッシュ（gitignore 済み） |
| 配信 | 既存の GitHub Actions → Pages | 変更なし | build ジョブは既にネットワーク接続あり |

## File Structure Plan

### Directory Structure
```
layouts/
└── wil.yml                 # カードレイアウト（既定の複製を改変: 出力タグ・画像構成）
src/wil/
└── preview.py              # describe / patch_site / check_site / main
tests/
└── test_preview.py         # describe・patch・check の単体テスト
```

### Modified Files
- `zensical.toml` — `site_description`、`[project.plugins.social]`（`cards_layout = "wil"`、フォント指定）、`[project.plugins.meta-descriptions]` を追加
- `scripts/build.sh` — `zensical build` の後に `uv run python -m wil.preview` を追加（段 4）
- `README.md` — 公開後の手動確認手順（Discord / Slack）を追加
- `.kiro/specs/01-2-preview/manual-check.md` — 手動確認の結果を日付つきで追記する場所（新規）

> `layouts/` は公開コンテンツ（`content/`）の外にあるためサイトには出ない（4.2、4.3）。

## System Flows
```mermaid
sequenceDiagram
    participant B as build sh
    participant Z as zensical build
    participant P as wil preview
    B->>B: validate logs
    B->>Z: build with social plugin
    Z-->>B: site html and png
    B->>P: run
    P->>P: patch og description for logs without summary
    P->>P: check every page
    P-->>B: exit 0 or list of problems
```

- 後処理は冪等（2 回実行しても同じ結果）。差し込み対象のタグが見つからなければ失敗として報告する
- 検査は全ページを走査してから結果をまとめて報告する（最初の問題で止まらない。5.3）
- 失敗時は `build.sh` が非 0 で終了し、`upload-pages-artifact` 以降へ進まない（5.2、3.8）

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1 | 全ページに必要なメタ情報 | CardLayout, SocialConfig | レイアウト `tags` | ビルド |
| 1.2 | 絶対 URL | SocialConfig（`site_url`）, PreviewChecker | `check_site` | 検査 |
| 1.3 | タイトル一致 | CardLayout, PreviewChecker | `og:title` と `<title>` の照合 | 検査 |
| 1.4 | 日本語宣言 | CardLayout（`og:locale`）, PreviewChecker | `<html lang>` の照合 | 検査 |
| 1.5 | 新ページへ自動付与 | SocialConfig（全ページ対象） | — | ビルド |
| 1.6 | frontmatter 追加不要 | CardLayout, DescriptionResolver | — | — |
| 2.1 | summary を説明文に | CardLayout | レイアウト変数 | ビルド |
| 2.2, 2.3 | 本文冒頭 120 文字、省略記号 | DescriptionResolver, PreviewPatcher | `describe`, `patch_site` | 後処理 |
| 2.4 | 本文が無ければ共通説明文 | SocialConfig（`site_description`）, DescriptionResolver | `describe` が `None` を返す | ビルド |
| 2.5 | ログ以外の説明文 | SocialConfig（`meta-descriptions`, `site_description`） | — | ビルド |
| 2.6 | 書式が残らない | DescriptionResolver, PreviewChecker | `describe`, 残留検査 | 検査 |
| 3.1 | 全ページに専用画像 | SocialConfig | — | ビルド |
| 3.2, 3.3 | タイトル・サイト名・日付 | CardLayout | レイアウト `layers` | ビルド |
| 3.4 | 日本語の描画 | SocialConfig（フォント） | `font_family` | ビルド、手動確認 |
| 3.5 | 長いタイトルの省略 | CardLayout | 文字列スライス＋「…」 | ビルド、手動確認 |
| 3.6, 3.7 | 比率・容量 | SocialConfig（既定 1200×630）, PreviewChecker | 画像サイズ検査 | 検査 |
| 3.8 | 生成失敗で公開しない | build.sh（`set -e`） | 終了コード | ビルド |
| 3.9 | LLM・秘密情報なし | 全体（外部送信はフォント取得のみ） | — | — |
| 4.1, 4.2, 4.3 | 公開済み情報のみ使用 | CardLayout, DescriptionResolver | 入力は `Record` とページ情報のみ | — |
| 5.1, 5.2, 5.3, 5.4 | 自動検査 | PreviewChecker | `check_site`, `main` | 検査 |
| 5.5 | 手元で実行 | PreviewChecker | `python -m wil.preview --check` | — |
| 6.1, 6.2, 6.3 | 手動確認手順と記録 | ManualCheckDoc | README、`manual-check.md` | — |

## Components and Interfaces

| Component | Domain | Intent | Req Coverage | Key Dependencies | Contracts |
|-----------|--------|--------|--------------|------------------|-----------|
| SocialConfig | 設定 | プラグインとサイト共通説明文の設定 | 1.2, 1.5, 2.4, 2.5, 3.1, 3.4, 3.6 | Zensical（P0） | Config |
| CardLayout | 設定 | 出力タグと画像の構成 | 1.1, 1.3, 1.4, 2.1, 3.2, 3.3, 3.5, 4.1 | Zensical social（P0） | Layout |
| DescriptionResolver | ロジック | ログの説明文の決定 | 2.2, 2.3, 2.4, 2.6 | `wil.records`（P0） | Service |
| PreviewPatcher | 後処理 | 説明文の差し込み | 2.2, 2.3 | DescriptionResolver（P0） | Batch |
| PreviewChecker | 検査 | 生成物の検査と報告 | 1.2–1.4, 2.6, 3.6, 3.7, 5.1–5.5 | DescriptionResolver（P0） | Batch |
| ManualCheckDoc | 文書 | 実表示の確認手順と記録 | 6.1–6.3 | なし | — |

`SocialConfig`、`CardLayout`、`ManualCheckDoc` は設定・文書で、`wil.preview`（DescriptionResolver、PreviewPatcher、PreviewChecker）に新しい境界を持たせる。

### 設定

#### SocialConfig（`zensical.toml`）
- `site_description`: サイト共通の説明文（トップの導入文と同趣旨の 1 文）
- `[project.plugins.social]`: `cards_layout = "wil"`、`cards_layout_options = { font_family = "Noto Sans JP" }`
- `[project.plugins.meta-descriptions]`: ログ以外のページの説明文を最初の段落から補う
- `site_url` は設定済み（絶対 URL の前提）。変更しない

#### CardLayout（`layouts/wil.yml`）
既定レイアウト（MIT、著作権表示を保持）を複製し、次を変更する。

- `tags`: `og:description` / `twitter:description` を「`summary` → `description` → `site_description`」の順で決める。`og:site_name`（サイト名）と `og:locale`（`ja_JP`）を追加する
- `layers`: ページタイトル層に省略（14 文字を超えたら先頭 13 文字＋「…」。字数は実画像で調整した値）を適用する。サイト名の x 座標をロゴ無しの位置（64）にする。説明文の層は外す（後処理の説明文と食い違わせない）。`logs/YYYY-MM-DD/` のページだけ、下部に日付の層を追加する
- 入力は `page` と `config`（公開済みの情報）のみで、ファイルを読まない（4.1、4.2）

### ロジック

#### DescriptionResolver（`wil.preview.describe`）
```python
DESCRIPTION_MAX = 120

def describe(record: Record) -> str | None:
    """summary（書式を除く）があればそれ、無ければ本文冒頭から作る。使える本文が無ければ None。"""

def log_description(record: Record, site_description: str) -> str:
    """describe(record) or site_description。後処理の書き込み値と検査の期待値を兼ねる。"""
```
- 規則: ① `summary` からインラインの書式（コード・リンク・HTML タグ・強調）を除き、空でなければ採用（長さは切らない）。② 無ければ `record.body` から、フェンス付きコードブロックを除外し、見出しの `#`、リンク記法（文字列のみ残す）、強調・インラインコードの記号、箇条書きの記号を除去して連結し、空白を 1 つにまとめる。③ 120 文字を超えたら 120 文字で切って「…」を付ける（合計 121 文字）。④ 空なら `None`（呼び出し側が `site_description` を使う）
- Preconditions: `record` は `wil.records` が検証済み
- Postconditions: 戻り値（`summary` 由来を含む）に HTML タグ、`` ` ``、`**`、`](` を含まない
- `summary` が無い場合・空文字列・空白だけ・書式を除くと空になる場合は同じ扱い（本文から作る）
- Invariants: 純粋関数。ファイル・時刻に依存しない

### 後処理・検査

#### PreviewPatcher（`wil.preview.patch_site`）
```python
@dataclass(frozen=True)
class PreviewError:
    path: Path
    reason: str

def patch_site(
    site_dir: Path, records: Sequence[Record], site_description: str
) -> list[PreviewError]:
    """全ログの og:description / twitter:description を log_description の値に差し替える。"""
```
- Trigger: `zensical build` の後、`main` から呼ぶ
- 対象: 全ログの `site/logs/<YYYY-MM-DD>/index.html`。レイアウトの出力（`summary` の書式、frontmatter の `description`）に左右されないよう、常に `log_description` の値で上書きする。CardLayout は空白だけの `summary` を無しとして扱う（social プラグインは値が空白だけのタグを出力しないため）
- 出力: 2 つのタグの `content` を `html.escape` した値で置換。タグが見つからなければ `PreviewError`
- Idempotency: 同じ値への置換のみで、再実行しても結果が変わらない

#### PreviewChecker（`wil.preview.check_site` / `main`）
```python
def check_site(
    site_dir: Path, records: Sequence[Record], site_description: str,
    *, site_name: str | None = None,
) -> list[PreviewError]: ...

def main(argv: Sequence[str] | None = None) -> int:
    """既定: 後処理して検査。--check: 検査のみ。問題があれば全件表示して 1、無ければ 0。"""
```
- 入力の取得: `--site-dir`（既定 `site`）、`--content-dir`（既定 `content`。`load_records` に渡す）、`--config`（既定 `zensical.toml`。`tomllib` で `site_description` と `site_name` を読む）。単体テストは一時ディレクトリを渡す
- 設定ファイルから読むのはサイト名と共通説明文だけで、どちらも公開ページに出る値である（4.2 の「公開コンテンツ外のファイルから取り込まない」に当たらない）
- 走査: `site/**/index.html`（`404.html` は対象外）
- 各ページの検査項目:
  - `og:title`, `og:description`, `og:image`, `og:url`, `og:type`, `og:site_name`, `og:locale`, `twitter:card` が存在し空でない（1.1）
  - `og:url` と `og:image` が `https://kjman678.github.io/what_i_learned/` で始まる（1.2）
  - `og:title` と `<title>` の文字列が、どちらも末尾の「 - {site_name}」を除いた上で一致（1.3）。トップページは `og:title` がサイト名のみ、`<title>` が「サイト名 - サイト名」になるため、除去後に比べる。`<html lang="ja"`（1.4）
  - `og:image` が指す `site/` 内のファイル（URL はパーセントエンコードを戻して解決。`site/` の外を指すものは無いものとする）が存在し、8MB 未満（3.7、5.1）。PNG の幅・高さ（IHDR）が 1200×630（3.6）
  - 全ページの `og:description` に、HTML タグ（`<` の直後が英字か `/`）、`` ` ``、`**`、`](` が残っていない（2.6）。ログは後処理で書式を除いた値になる。`#` は「C#」などを誤検出するため対象外
  - ログページは `og:description` が `describe(record)`（`None` なら `site_description`）と一致（2.1–2.4）
- 複数の問題は全件まとめて `path: reason` で表示（5.3）。すべて通れば 0 で終了（5.4）

### 文書

#### ManualCheckDoc
- README に、公開後に Discord と Slack で実際に URL（新しい日付のログ、トップ）を貼って、タイトル・説明文・画像が出ることを確認する手順を書く。過去の表示が残る場合の対処（クエリ文字列を付けた別 URL で確認、Slack の再取得、Discord の再投稿）を含める（6.1、6.2）
- 確認結果は `.kiro/specs/01-2-preview/manual-check.md` に日付・確認した URL・結果を追記する（6.3）

## Error Handling
- フォントや画像生成の失敗: Zensical がエラーでビルドを止める → `build.sh` が失敗 → 公開されない（3.8）。実行ログに失敗の理由が出る
- 後処理・検査の問題: `PreviewError(path, reason)` を全件表示して終了コード 1（5.2、5.3）。タグの書式が変わって差し込み先が見つからない場合も同じ経路で失敗する（黙って成功させない）
- `site_description` が空: 設定の不備として検査が失敗する（2.4 の「空にしない」を保証）

## Testing Strategy

### Unit Tests（`tests/test_preview.py`）
- `describe`: `summary` 優先、`summary` 無しで見出し・箇条書き・リンク・強調・コードブロックを含む本文（実在ログ `2026-11-23.md` 相当）から 120 文字以内・記号なしで作る、121 文字以上で「…」、空の本文で `None`（2.1–2.4、2.6）
- `patch_site`: 2 タグが `log_description` の値に差し替わる（`summary` の書式除去、本文が無ければ `site_description`）、再実行で変化しない、タグ欠落でエラー（2.2）
- `check_site`: 正常な最小サイトで空、`og:image` 欠落・相対 URL・存在しない画像・サイズ超過・タイトル不一致・`lang` 違い・説明文に記号残り・複数ページの問題を全件報告（1.1–1.4、2.6、3.6、3.7、5.1–5.3）
- `main`: 問題があれば 1、無ければ 0、`--check` は書き換えない（5.4、5.5）

### Integration Tests
- 実ビルド（`./scripts/build.sh`）の出力に対し、`python -m wil.preview --check` が成功し、`site/assets/images/social/logs/<日付>.png` がログごとに存在する（3.1、5.1）。フォント取得にネットワークが必要なため、CI と手元の通常ビルドで確認し、単体テストには含めない
- `summary` 無しのログ・見出しだけのログ・長い日本語タイトルのログを置いてビルドし、`og:description` と画像を確認する（2.2–2.4、3.5）

### E2E / 手動（要件 6）
- 公開後に Discord と Slack で、ログ・トップ・一覧の URL を貼り、タイトル・説明文・画像（日本語、日付、省略記号）を目視する。結果を `manual-check.md` に記録する（3.4、3.5、6.1–6.3）

## Security Considerations
- 画像とメタ情報は公開済みページの情報だけから作る。`content/` 外のファイルは読まない（4.1、4.2）
- ビルド時の外部通信は Google Fonts へのフォント取得のみで、ページ内容・秘密情報・トークンは送らない（3.9）。公開サイトの実行時に外部通信は増えない
- 公開ワークフローの権限分離（build ジョブは読み取りのみ、deploy ジョブはコードを実行しない）は変更しない

## Performance & Scalability
- 画像は 1 ページあたり約 12KB、生成は数秒（実測: 3 ページで約 3 秒）。ログが増えると画像生成は線形に増える。`.cache/plugin/social` のキャッシュは手元では効くが、CI では毎回空なので全件生成になる。数百ページまでは許容範囲とし、問題が出たら CI にキャッシュを入れる
