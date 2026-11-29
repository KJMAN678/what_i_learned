import dataclasses
import html
import struct
from datetime import date
from pathlib import Path

import pytest

from wil.preview import (
    DESCRIPTION_MAX,
    FORMAT_RESIDUE,
    IMAGE_MAX_BYTES,
    PreviewError,
    check_site,
    describe,
    main,
    patch_site,
)
from wil.records import Record


def make(body: str, summary: str | None = None) -> Record:
    """テスト用の Record を作る（日付・タグは固定。本文と summary だけ指定する）。"""
    return Record(
        date=date(2026, 11, 23),
        path=Path("content/logs/2026-11-23.md"),
        url_path="logs/2026-11-23/",
        tags=("技術書",),
        summary=summary,
        body=body,
        sections=(),
    )


# 実在ログ content/logs/2026-11-23.md と同じ形（見出し・リンク・箇条書きのみ）
REAL_LIKE = """
## [データ指向アプリケーションデザイン 第2版](https://www.oreilly.co.jp/books/9784814401802/)

- 1章 データシステム・アーキテクチャにおけるトレードオフを読んだ

## [Web技術の基本 第２版](https://amzn.asia/d/048Mz8ih)

-  112〜146 を読んだ

## ソフトウェアデザイン

- [2026年11月 落ちないWebアプリケーションの作り方](https://gihyo.jp/magazine/SD/archive/2026/202611) を読んだ
"""


def test_summary_is_used_as_is():
    """summary が書かれていれば、本文より優先してそのまま説明文になる。"""
    assert describe(make(REAL_LIKE, summary="技術書を読んだ")) == "技術書を読んだ"


def test_summary_markdown_is_removed():
    """summary の中の Markdown 書式（コード・強調・リンク）も除かれ、書式の残りが無い（要件 2.6）。"""
    got = describe(make(REAL_LIKE, summary="`uv` の **使い方** を [学んだ](https://x)"))
    assert got == "uv の 使い方 を 学んだ"
    assert FORMAT_RESIDUE.search(got) is None


def test_summary_of_marks_only_falls_back_to_body():
    """summary が記号だけで、書式を除くと空になるときは、本文から説明文を作る。"""
    assert describe(make("本文です\n", summary="**")) == "本文です"


@pytest.mark.parametrize("summary", [None, "", "   "])
def test_missing_or_empty_summary_falls_back_to_body(summary):
    """summary が無い・空・空白だけのときは、どれも同じく本文から説明文を作る。"""
    assert describe(make("本文です\n", summary=summary)) == "本文です"


def test_excerpt_from_real_like_body():
    """実在ログと同じ形の本文（見出し・リンク・箇条書き）から、記号を除いた 120 文字の抜粋＋「…」を作る。"""
    full = (
        "データ指向アプリケーションデザイン 第2版 "
        "1章 データシステム・アーキテクチャにおけるトレードオフを読んだ "
        "Web技術の基本 第２版 112〜146 を読んだ ソフトウェアデザイン "
        "2026年11月 落ちないWebアプリケーションの作り方 を読んだ"
    )
    assert len(full) > DESCRIPTION_MAX
    assert describe(make(REAL_LIKE)) == full[:DESCRIPTION_MAX] + "…"


def test_removes_code_blocks_emphasis_and_inline_code():
    """コードブロック・強調・インラインコード・番号付き/星の箇条書き・引用・画像・HTML タグの記号を除く。"""
    body = (
        "## 学んだこと\n\n"
        "**太字** と *斜体* と `uv run` を使った。\n\n"
        "```python\n# コメント\nprint('x')\n```\n\n"
        "~~~\n```\n中身\n~~~\n"
        "1. 番号付き\n"
        "* 星の箇条書き\n"
        "> 引用\n"
        "![図](img.png) と <b>タグ</b>\n"
    )
    result = describe(make(body))
    assert result == (
        "学んだこと 太字 と 斜体 と uv run を使った。 番号付き 星の箇条書き 引用 図 と タグ"
    )
    for mark in ("`", "**", "](", "<", "#"):
        assert mark not in result


def test_truncates_over_max_with_ellipsis():
    """上限（120 文字）を超えたら 120 文字で切り、末尾に「…」を付ける（合計 121 文字）。"""
    result = describe(make("あ" * (DESCRIPTION_MAX + 1)))
    assert result == "あ" * DESCRIPTION_MAX + "…"
    assert len(result) == DESCRIPTION_MAX + 1


def test_exactly_max_is_not_truncated():
    """ちょうど上限の長さなら、切らず「…」も付けない。"""
    assert describe(make("あ" * DESCRIPTION_MAX)) == "あ" * DESCRIPTION_MAX


def test_removes_nested_fences_html_comments_and_closing_hashes():
    """箇条書きの下の字下げされたコードブロック、複数行の HTML コメント、見出し末尾の `##` を除く。"""
    body = (
        "## 手順 ##\n"
        "- 実行した\n"
        "  ```bash\n"
        "  uv run x\n"
        "  ```\n"
        "<!-- 非公開の\nメモ -->\n"
        "終わり\n"
    )
    assert describe(make(body)) == "手順 実行した 終わり"


@pytest.mark.parametrize("body", ["", "\n\n", "```\ncode\n```\n", "##\n- \n"])
def test_no_usable_body_returns_none(body):
    """空・空白だけ・コードブロックだけ・記号だけの本文では、使える文章が無いので None を返す。"""
    assert describe(make(body)) is None


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        # インラインコード内の < は残すが、タグに見えないよう直後に空白を入れる
        ("`if a<b:` を学んだ\n", "if a< b: を学んだ"),
        # コード内の Vec<T> は残す。コード外の <T> は HTML タグとして表示されないので消す
        ("`Vec<T>` と Vec<T>\n", "Vec< T> と Vec"),
        ("a<b を比較\n", "a< b を比較"),
        ("`x](y` の形\n", "x] (y の形"),
        # 画像を囲むリンク
        ("[![badge](img.png)](https://example.com) 本文\n", "badge 本文"),
        # リンク文字列の中の角括弧（1 段まで）
        ("[配列 [0] の話](https://example.com)\n", "配列 [0] の話"),
    ],
)
def test_no_format_residue(body, expected):
    """`<`・`](`・入れ子のリンクなど紛らわしい本文でも、出力に書式（FORMAT_RESIDUE）が残らない。"""
    result = describe(make(body))
    assert result == expected
    assert FORMAT_RESIDUE.search(result) is None


def test_no_space_before_ellipsis():
    """120 文字目の直後が空白でも、「…」の前に空白を残さない。"""
    body = "あ" * (DESCRIPTION_MAX - 1) + " いいい"
    assert describe(make(body)) == "あ" * (DESCRIPTION_MAX - 1) + "…"


def test_removes_rules_task_lists_quoted_lists_and_indented_headings():
    """区切り線・タスクリスト・引用内の箇条書き・字下げした見出しの記号を除く。"""
    body = "---\n- [ ] 未完\n- [x] 完了\n> - 引用内\n  ## 字下げ見出し\n"
    assert describe(make(body)) == "未完 完了 引用内 字下げ見出し"


# 実出力（1.2 で控えた書式）に合わせた最小のログページ
def page(description: str) -> str:
    """後処理（patch_site）のテスト用に、説明文の 2 タグだけを持つ最小のページ HTML を作る。"""
    return (
        "<html><head>\n"
        f'<meta property="og:description" content="{description}" />\n'
        f'<meta property="twitter:description" content="{description}" />\n'
        "</head></html>\n"
    )


def write_page(site: Path, record: Record, html: str) -> Path:
    """Record の URL に対応する位置（logs/日付/index.html）にページを書き出し、そのパスを返す。"""
    path = site / record.url_path / "index.html"
    path.parent.mkdir(parents=True)
    path.write_text(html, encoding="utf-8")
    return path


def on(day: int, body: str, summary: str | None = None) -> Record:
    """日付だけ変えた Record を作る（同じ月の別の日のログを並べたいとき用）。"""
    return dataclasses.replace(
        make(body, summary),
        date=date(2026, 11, day),
        url_path=f"logs/2026-11-{day:02d}/",
    )


@pytest.mark.parametrize("summary", [None, "", "   "])
def test_patch_replaces_both_tags_with_escaped_description(tmp_path, summary):
    """summary が無い・空・空白だけのログは、og/twitter の説明文が本文の抜粋（HTML エスケープ済み）に置き換わる。"""
    record = on(23, 'A & B "C" 本文\n', summary)
    path = write_page(tmp_path, record, page("最初の段落"))
    assert patch_site(tmp_path, [record], "共通の説明文") == []
    assert path.read_text(encoding="utf-8") == page("A &amp; B &quot;C&quot; 本文")


def test_patch_keeps_log_with_summary_unchanged(tmp_path):
    """書式の無い summary があるログは、説明文が summary のままで変わらない。"""
    record = on(23, "本文\n", "技術書を読んだ")
    path = write_page(tmp_path, record, page("技術書を読んだ"))
    assert patch_site(tmp_path, [record], "共通の説明文") == []
    assert path.read_text(encoding="utf-8") == page("技術書を読んだ")


def test_patch_cleans_markdown_in_summary(tmp_path):
    """summary に Markdown 書式があるログは、書式を除いた値で上書きされる。"""
    record = on(23, "本文\n", "`uv` を学んだ")
    path = write_page(tmp_path, record, page("`uv` を学んだ"))  # レイアウトの出力
    assert patch_site(tmp_path, [record], "共通の説明文") == []
    assert path.read_text(encoding="utf-8") == page("uv を学んだ")


# 空白だけの summary（レイアウトは空白を出す）や frontmatter の description
# （レイアウトはそれを出す）でも、使える本文が無ければサイト共通の説明文にそろえる
@pytest.mark.parametrize(
    ("summary", "shown"), [(None, "共通の説明文"), ("   ", "   "), (None, "補足")]
)
def test_patch_writes_site_description_without_usable_body(tmp_path, summary, shown):
    """使える本文が無いログは、レイアウトが出した値（空白・description）に関係なくサイト共通の説明文になる。"""
    record = on(23, "```\ncode\n```\n", summary)
    path = write_page(tmp_path, record, page(shown))
    assert patch_site(tmp_path, [record], "共通の説明文") == []
    assert path.read_text(encoding="utf-8") == page("共通の説明文")


def test_patch_is_idempotent(tmp_path):
    """後処理を 2 回実行しても結果が変わらない。"""
    record = on(23, REAL_LIKE)
    path = write_page(tmp_path, record, page("最初の段落"))
    patch_site(tmp_path, [record], "共通の説明文")
    first = path.read_text(encoding="utf-8")
    assert patch_site(tmp_path, [record], "共通の説明文") == []
    assert path.read_text(encoding="utf-8") == first
    assert first == page(describe(record))


def test_patch_reports_missing_tags_and_pages(tmp_path):
    """タグが欠けたページとページ自体が無いログを問題として返し、欠けたページは書き換えず、他のページは処理を続ける。"""
    no_twitter, no_og, no_page, ok = (on(d, "本文\n") for d in (23, 24, 25, 26))
    og_only = '<meta property="og:description" content="x" />\n'
    twitter_only = '<meta property="twitter:description" content="x" />\n'
    p1 = write_page(tmp_path, no_twitter, og_only)
    p2 = write_page(tmp_path, no_og, twitter_only)
    p4 = write_page(tmp_path, ok, page("x"))
    errors = patch_site(tmp_path, [no_twitter, no_og, no_page, ok], "共通の説明文")
    assert all(isinstance(e, PreviewError) for e in errors)
    assert [e.path for e in errors] == [
        p1,
        p2,
        tmp_path / no_page.url_path / "index.html",
    ]
    assert "twitter:description" in errors[0].reason
    assert "og:description" in errors[1].reason
    # 欠けたページは途中まで書き換えない。そろったページは他に問題があっても差し替える
    assert p1.read_text(encoding="utf-8") == og_only
    assert p4.read_text(encoding="utf-8") == page("本文")


# 検査用: 実出力（1.2 で控えた書式）と同じ形の 1 ページ
SITE = "https://kjman678.github.io/what_i_learned/"
NAME = "What I Learned"
COMMON = "日々の学習で学んだことを、1 日 1 ページで記録している学習ログです。"


def full_page(path: str, og_title: str, description: str, **overrides: str) -> str:
    """検査（check_site）のテスト用に、実出力と同じ書式の 1 ページを作る。overrides でタグを上書き・削除（None）できる。"""
    tags = {
        "og:type": "website",
        "og:title": og_title if path else NAME,
        "og:description": description,
        "og:image": f"{SITE}assets/images/social/{path.rstrip('/') or 'index'}.png",
        "og:url": SITE + path,
        "og:site_name": NAME,
        "og:locale": "ja_JP",
        "twitter:card": "summary_large_image",
        "twitter:description": description,
    } | overrides
    lang = tags.pop("lang", "ja")
    # トップは <title> だけ「サイト名 - サイト名」になる（1.2）
    head = tags.pop("title", og_title if path else f"{NAME} - {NAME}")
    metas = "".join(
        f'<meta property="{k}" content="{v}" />\n'
        for k, v in tags.items()
        if v is not None
    )
    # アイコンの SVG にも <title> がある（最初の <title> だけが文書のタイトル）
    return (
        f'<!doctype html>\n<html lang="{lang}" class="no-js">\n<head>\n'
        f"<title>{head}</title>\n{metas}</head>\n"
        "<body><svg><title>icon</title></svg></body></html>\n"
    )


def write_png(path: Path, width: int = 1200, height: int = 630) -> Path:
    """シグネチャと IHDR の先頭だけを持つ PNG（検査が読むのはここまで）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I4sII", 13, b"IHDR", width, height)
        + b"\x08\x06\x00\x00\x00"
    )
    return path


LOG_IMAGE = "assets/images/social/logs/2026-11-23.png"


def build_site(tmp_path: Path, top: dict | None = None, log: dict | None = None):
    """トップ・ログ・404 と画像 2 枚を持つ、検査を通る最小のサイトを作る。top / log でタグを上書きして壊せる。"""
    record = on(23, "本文です\n")
    write_png(tmp_path / "assets/images/social/index.png")
    write_png(tmp_path / LOG_IMAGE)
    (tmp_path / "index.html").write_text(
        full_page("", NAME, COMMON, **(top or {})), encoding="utf-8"
    )
    write_page(
        tmp_path,
        record,
        full_page(
            record.url_path, "2026 11 23 - What I Learned", "本文です", **(log or {})
        ),
    )
    (tmp_path / "404.html").write_text("<html><head></head></html>", encoding="utf-8")
    return record


def reasons(errors: list[PreviewError], tmp_path: Path) -> list[tuple[str, str]]:
    """問題の一覧を（site からの相対パス, 理由）の組にして比べやすくする。"""
    return [(e.path.relative_to(tmp_path).as_posix(), e.reason) for e in errors]


def test_check_ok_site_has_no_errors(tmp_path):
    """正常な最小サイトでは問題が 0 件。"""
    record = build_site(tmp_path)
    assert check_site(tmp_path, [record], COMMON) == []


@pytest.mark.parametrize("value", [None, "", "  "])
def test_check_reports_missing_or_empty_tag(tmp_path, value):
    """必須タグが無い・空・空白だけのページを、該当ページと理由つきで報告する（要件 1.1）。"""
    record = build_site(tmp_path, log={"og:image": value})
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "logs/2026-11-23/index.html"
    assert "og:image" in reason


@pytest.mark.parametrize("name", ["og:url", "og:image"])
def test_check_reports_relative_url(tmp_path, name):
    """og:url と og:image が公開 URL で始まらない（相対 URL）ページを報告する（要件 1.2）。"""
    record = build_site(tmp_path, top={name: "/what_i_learned/"})
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "index.html"
    assert name in reason


def test_check_reports_title_mismatch(tmp_path):
    """og:title と <title> が一致しないページを報告する（要件 1.3）。"""
    record = build_site(tmp_path, log={"title": "別のタイトル - What I Learned"})
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "logs/2026-11-23/index.html"
    assert "タイトル" in reason


def test_check_compares_unescaped_title(tmp_path):
    """タイトルは HTML の実体参照（&amp; など）を戻してから比べる。"""
    record = build_site(
        tmp_path, log={"og:title": "A &amp; B - What I Learned", "title": "A &amp; B"}
    )
    assert check_site(tmp_path, [record], COMMON) == []


def test_check_reports_non_japanese_lang(tmp_path):
    """文書の言語が ja でないページを報告する（要件 1.4）。"""
    record = build_site(tmp_path, top={"lang": "en"})
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "index.html"
    assert "言語" in reason


@pytest.mark.parametrize(
    "summary",
    ["**太字**", "`code`", "[a](b)", "&lt;b&gt;x&lt;/b&gt;"],
)
def test_check_reports_format_residue_in_summary(tmp_path, summary):
    """説明文に書式（`**`・バッククォート・`](`・タグ）が残るページを報告する（要件 2.6）。"""
    record = dataclasses.replace(on(23, "本文\n"), summary=html.unescape(summary))
    build_site(tmp_path, log={"og:description": summary})
    got = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert {p for p, _ in got} == {"logs/2026-11-23/index.html"}
    assert any("書式" in r for _, r in got)


def test_check_allows_hash_in_description(tmp_path):
    """説明文の `#`（例: C#）は書式の残りとして扱わない。"""
    record = build_site(tmp_path, top={"og:description": "C# を学んだ"})
    assert check_site(tmp_path, [record], COMMON) == []


def test_check_reports_log_description_mismatch(tmp_path):
    """ログの説明文が期待値（summary または本文の抜粋）と違うページを報告する。"""
    record = build_site(tmp_path, log={"og:description": "最初の段落"})
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "logs/2026-11-23/index.html"
    assert "説明文" in reason


def test_check_compares_unescaped_description(tmp_path):
    """説明文は HTML の実体参照を戻してから期待値と比べる。"""
    record = on(23, "A & B\n")
    build_site(tmp_path, log={"og:description": "A &amp; B"})
    assert check_site(tmp_path, [record], COMMON) == []


def test_check_uses_site_description_for_log_without_body(tmp_path):
    """使える本文が無いログでは、サイト共通の説明文が期待値になる。"""
    record = on(23, "```\ncode\n```\n")
    build_site(tmp_path, log={"og:description": COMMON})
    assert check_site(tmp_path, [record], COMMON) == []


def test_check_reports_empty_site_description(tmp_path):
    """サイト共通の説明文が空なら問題として報告する。"""
    record = build_site(tmp_path)
    errors = check_site(tmp_path, [record], " ")
    assert any("共通の説明文" in e.reason for e in errors)


def test_check_reports_missing_log_page(tmp_path):
    """ログ（記録）に対応するページが生成物に無ければ報告する。"""
    record = build_site(tmp_path)
    missing = on(24, "本文\n")
    [(path, reason)] = reasons(
        check_site(tmp_path, [record, missing], COMMON), tmp_path
    )
    assert path == "logs/2026-11-24/index.html"
    assert "ページがありません" in reason


def test_check_reports_all_problems_of_all_pages(tmp_path):
    """最初の問題で止めず、複数ページの問題をすべて報告する（要件 5.3）。"""
    record = build_site(
        tmp_path,
        top={"og:url": "/", "lang": "en"},
        log={"og:site_name": None, "og:description": "**違う**"},
    )
    got = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert [p for p, _ in got] == ["index.html"] * 2 + [
        "logs/2026-11-23/index.html"
    ] * 3


def test_check_reports_missing_image(tmp_path):
    """og:image が指す画像ファイルが無ければ報告する（要件 5.1）。"""
    record = build_site(tmp_path)
    (tmp_path / LOG_IMAGE).unlink()
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "logs/2026-11-23/index.html"
    assert "画像がありません" in reason
    assert LOG_IMAGE in reason


def test_check_reports_image_url_pointing_to_directory(tmp_path):
    """og:image がディレクトリを指している場合も、画像が無いものとして報告する。"""
    record = build_site(tmp_path, top={"og:image": SITE + "assets/"})
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "index.html"
    assert "画像がありません" in reason


def test_check_decodes_percent_encoded_image_url(tmp_path):
    """URL でパーセントエンコードされた日本語のファイル名を戻して、画像を探す。"""
    write_png(tmp_path / "assets/images/social/日本語.png")
    url = SITE + "assets/images/social/%E6%97%A5%E6%9C%AC%E8%AA%9E.png"
    record = build_site(tmp_path, top={"og:image": url})
    assert check_site(tmp_path, [record], COMMON) == []


def test_check_rejects_image_outside_site_dir(tmp_path):
    """`../` で出力ディレクトリの外を指す画像は、無いものとして報告する。"""
    site = tmp_path / "site"
    write_png(tmp_path / "outside.png")
    record = build_site(site, top={"og:image": SITE + "../outside.png"})
    [(path, reason)] = reasons(check_site(site, [record], COMMON), site)
    assert path == "index.html"
    assert "画像がありません" in reason


def sparse(path: Path, size: int) -> None:
    """ディスクを使わずにファイルサイズだけを広げる（先頭の PNG ヘッダは残る）。"""
    with path.open("r+b") as f:
        f.truncate(size)


def test_check_reports_image_of_max_bytes_or_more(tmp_path):
    """画像が 8MB 以上なら報告する（要件 3.7）。"""
    record = build_site(tmp_path)
    sparse(tmp_path / LOG_IMAGE, IMAGE_MAX_BYTES)
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "logs/2026-11-23/index.html"
    assert "8MB" in reason


def test_check_allows_image_just_under_max_bytes(tmp_path):
    """上限より 1 バイト小さい画像は問題としない（境界）。"""
    record = build_site(tmp_path)
    sparse(tmp_path / LOG_IMAGE, IMAGE_MAX_BYTES - 1)
    assert check_site(tmp_path, [record], COMMON) == []


@pytest.mark.parametrize("size", [(1200, 600), (630, 1200), (2400, 1260)])
def test_check_reports_wrong_image_size(tmp_path, size):
    """画像の幅・高さが 1200×630 でなければ、実際の寸法つきで報告する（要件 3.6）。"""
    record = build_site(tmp_path)
    write_png(tmp_path / LOG_IMAGE, *size)
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "logs/2026-11-23/index.html"
    assert f"{size[0]}×{size[1]}" in reason


@pytest.mark.parametrize("data", [b"", b"GIF89a" + bytes(18), b"\x89PNG\r\n\x1a\n"])
def test_check_reports_non_png_image(tmp_path, data):
    """空・別形式・ヘッダーが途切れたファイルは、PNG ではないものとして報告する。"""
    record = build_site(tmp_path)
    (tmp_path / LOG_IMAGE).write_bytes(data)
    [(path, reason)] = reasons(check_site(tmp_path, [record], COMMON), tmp_path)
    assert path == "logs/2026-11-23/index.html"
    assert "PNG" in reason


def test_check_reports_site_name_different_from_config(tmp_path):
    """設定のサイト名を渡すと、og:site_name が違うページを報告する。渡さなければ照合しない。"""
    record = build_site(tmp_path)
    assert check_site(tmp_path, [record], COMMON, site_name=NAME) == []
    [(path, reason), _] = reasons(
        check_site(tmp_path, [record], COMMON, site_name="別の名前"), tmp_path
    )
    assert path == "index.html"
    assert "og:site_name" in reason


# main 用: 一時ディレクトリに site / content / zensical.toml をそろえる
LOG = "---\ntags:\n  - 技術書\n---\n\n本文です\n"
CONFIG = f'[project]\nsite_name = "{NAME}"\nsite_description = "{COMMON}"\n'


def project(tmp_path: Path, **site: dict) -> list[str]:
    """main 用に、一時ディレクトリへ site・content・設定ファイルをそろえ、コマンドライン引数を返す。"""
    build_site(tmp_path / "site", **site)
    (tmp_path / "content/logs").mkdir(parents=True)
    (tmp_path / "content/logs/2026-11-23.md").write_text(LOG, encoding="utf-8")
    (tmp_path / "zensical.toml").write_text(CONFIG, encoding="utf-8")
    return [
        f"--site-dir={tmp_path / 'site'}",
        f"--content-dir={tmp_path / 'content'}",
        f"--config={tmp_path / 'zensical.toml'}",
    ]


@pytest.mark.parametrize("check", [[], ["--check"]])
def test_main_ok_site_exits_0(tmp_path, capsys, check):
    """正常なサイトでは、既定でも --check でも終了コード 0 で、標準エラーに何も出さない。"""
    assert main(project(tmp_path) + check) == 0
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("check", [[], ["--check"]])
def test_main_prints_every_problem_and_exits_1(tmp_path, capsys, check):
    """問題があれば終了コード 1 になり、全問題を「パス: 理由」で 1 行ずつ標準エラーに出す（要件 5.2、5.3）。"""
    args = project(tmp_path, top={"og:image": None}, log={"lang": "en"})
    record = on(23, "本文です\n")
    errors = check_site(tmp_path / "site", [record], COMMON)
    assert len(errors) >= 2
    assert main(args + check) == 1
    assert capsys.readouterr().err.splitlines() == [
        f"{e.path}: {e.reason}" for e in errors
    ]


def test_main_check_does_not_rewrite_html(tmp_path, capsys):
    """--check は HTML を書き換えず検査だけを行い、既定の実行は後処理してから検査して通る。"""
    args = project(tmp_path, log={"og:description": "最初の段落"})
    page_path = tmp_path / "site/logs/2026-11-23/index.html"
    before = page_path.read_bytes()
    assert main(args + ["--check"]) == 1
    assert "説明文が期待と一致しません" in capsys.readouterr().err
    assert page_path.read_bytes() == before
    # 既定では後処理してから検査するので通る
    assert main(args) == 0
    assert page_path.read_bytes() != before


def test_main_handles_summary_markdown_and_frontmatter_description(tmp_path):
    """summary の書式や、本文の無いログの frontmatter description があっても、既定の実行でビルドが通る。"""
    args = project(tmp_path, log={"og:description": "`uv` を学んだ"})
    log = '---\ntags:\n  - 技術書\nsummary: "`uv` を学んだ"\n---\n\n本文です\n'
    (tmp_path / "content/logs/2026-11-23.md").write_text(log, encoding="utf-8")
    assert main(args) == 0
    # description を書いた本文の無いログも、共通の説明文にそろえて通る
    log = "---\ntags:\n  - 技術書\ndescription: 補足\n---\n\n```\nx\n```\n"
    (tmp_path / "content/logs/2026-11-23.md").write_text(log, encoding="utf-8")
    page_path = tmp_path / "site/logs/2026-11-23/index.html"
    page_path.write_text(
        full_page("logs/2026-11-23/", "2026 11 23 - What I Learned", "補足"),
        encoding="utf-8",
    )
    assert main(args) == 0


def test_main_uses_defaults_relative_to_cwd(tmp_path, monkeypatch):
    """引数なしでは、カレントディレクトリの site・content・zensical.toml を使う。"""
    project(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert main([]) == 0


def test_main_fails_on_invalid_records(tmp_path, capsys):
    """ログの検証エラーがあれば終了コード 1 で、一部のログだけで後処理や検査をしない。"""
    args = project(tmp_path)
    (tmp_path / "content/logs/2026-02-30.md").write_text(LOG, encoding="utf-8")
    page_path = tmp_path / "site/logs/2026-11-23/index.html"
    before = page_path.read_bytes()
    assert main(args) == 1
    [line] = capsys.readouterr().err.splitlines()
    assert line.startswith(f"{tmp_path / 'content/logs/2026-02-30.md'}: ")
    assert page_path.read_bytes() == before  # 一部のログだけで後処理しない


@pytest.mark.parametrize(
    "config",
    [
        None,
        "[project\n",
        "site_name = 1\n",
        f'[project]\nsite_name = "{NAME}"\n',
        f'[project]\nsite_name = 1\nsite_description = "{COMMON}"\n',
    ],
)
def test_main_fails_on_bad_config(tmp_path, capsys, config):
    """設定ファイルが無い・壊れている・必要な値が無いときは、黙って成功せず終了コード 1 で報告する。"""
    args = project(tmp_path)
    path = tmp_path / "zensical.toml"
    if config is None:
        path.unlink()
    else:
        path.write_text(config, encoding="utf-8")
    assert main(args) == 1
    [line] = capsys.readouterr().err.splitlines()
    assert line.startswith(f"{path}: ")


@pytest.mark.parametrize("name", ["site", "content"])
def test_main_fails_when_directory_is_missing(tmp_path, capsys, name):
    """site や content が見つからないときは、何も検査せずに成功せず、終了コード 1 になる。"""
    args = project(tmp_path)
    (tmp_path / name).rename(tmp_path / f"{name}-moved")
    assert main(args) == 1
    [line] = capsys.readouterr().err.splitlines()
    assert line.startswith(f"{tmp_path / name}: ")


def test_main_checks_site_name_from_config(tmp_path, capsys):
    """設定ファイルの site_name が、ページの og:site_name と照合される。"""
    args = project(tmp_path)
    config = (tmp_path / "zensical.toml").read_text(encoding="utf-8")
    (tmp_path / "zensical.toml").write_text(
        config.replace(NAME, "別の名前"), encoding="utf-8"
    )
    assert main(args + ["--check"]) == 1
    assert "og:site_name が設定と一致しません" in capsys.readouterr().err
