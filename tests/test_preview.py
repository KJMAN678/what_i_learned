import dataclasses
from datetime import date
from pathlib import Path

import pytest

from wil.preview import (
    DESCRIPTION_MAX,
    FORMAT_RESIDUE,
    PreviewError,
    describe,
    patch_site,
)
from wil.records import Record


def make(body: str, summary: str | None = None) -> Record:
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
    assert describe(make(REAL_LIKE, summary="技術書を読んだ")) == "技術書を読んだ"


@pytest.mark.parametrize("summary", [None, "", "   "])
def test_missing_or_empty_summary_falls_back_to_body(summary):
    assert describe(make("本文です\n", summary=summary)) == "本文です"


def test_excerpt_from_real_like_body():
    full = (
        "データ指向アプリケーションデザイン 第2版 "
        "1章 データシステム・アーキテクチャにおけるトレードオフを読んだ "
        "Web技術の基本 第２版 112〜146 を読んだ ソフトウェアデザイン "
        "2026年11月 落ちないWebアプリケーションの作り方 を読んだ"
    )
    assert len(full) > DESCRIPTION_MAX
    assert describe(make(REAL_LIKE)) == full[:DESCRIPTION_MAX] + "…"


def test_removes_code_blocks_emphasis_and_inline_code():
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
    result = describe(make("あ" * (DESCRIPTION_MAX + 1)))
    assert result == "あ" * DESCRIPTION_MAX + "…"
    assert len(result) == DESCRIPTION_MAX + 1


def test_exactly_max_is_not_truncated():
    assert describe(make("あ" * DESCRIPTION_MAX)) == "あ" * DESCRIPTION_MAX


def test_removes_nested_fences_html_comments_and_closing_hashes():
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
    result = describe(make(body))
    assert result == expected
    assert FORMAT_RESIDUE.search(result) is None


def test_no_space_before_ellipsis():
    body = "あ" * (DESCRIPTION_MAX - 1) + " いいい"
    assert describe(make(body)) == "あ" * (DESCRIPTION_MAX - 1) + "…"


def test_removes_rules_task_lists_quoted_lists_and_indented_headings():
    body = "---\n- [ ] 未完\n- [x] 完了\n> - 引用内\n  ## 字下げ見出し\n"
    assert describe(make(body)) == "未完 完了 引用内 字下げ見出し"


# 実出力（1.2 で控えた書式）に合わせた最小のログページ
def page(description: str) -> str:
    return (
        "<html><head>\n"
        f'<meta property="og:description" content="{description}" />\n'
        f'<meta property="twitter:description" content="{description}" />\n'
        "</head></html>\n"
    )


def write_page(site: Path, record: Record, html: str) -> Path:
    path = site / record.url_path / "index.html"
    path.parent.mkdir(parents=True)
    path.write_text(html, encoding="utf-8")
    return path


def on(day: int, body: str, summary: str | None = None) -> Record:
    return dataclasses.replace(
        make(body, summary),
        date=date(2026, 11, day),
        url_path=f"logs/2026-11-{day:02d}/",
    )


@pytest.mark.parametrize("summary", [None, "", "   "])
def test_patch_replaces_both_tags_with_escaped_description(tmp_path, summary):
    record = on(23, 'A & B "C" 本文\n', summary)
    path = write_page(tmp_path, record, page("最初の段落"))
    assert patch_site(tmp_path, [record], "共通の説明文") == []
    assert path.read_text(encoding="utf-8") == page("A &amp; B &quot;C&quot; 本文")


def test_patch_keeps_log_with_summary_unchanged(tmp_path):
    record = on(23, "本文\n", "技術書を読んだ")
    path = write_page(tmp_path, record, page("技術書を読んだ"))
    assert patch_site(tmp_path, [record], "共通の説明文") == []
    assert path.read_text(encoding="utf-8") == page("技術書を読んだ")


def test_patch_keeps_log_without_usable_body(tmp_path):
    record = on(23, "```\ncode\n```\n")
    path = write_page(tmp_path, record, page("共通の説明文"))
    assert patch_site(tmp_path, [record], "共通の説明文") == []
    assert path.read_text(encoding="utf-8") == page("共通の説明文")


def test_patch_is_idempotent(tmp_path):
    record = on(23, REAL_LIKE)
    path = write_page(tmp_path, record, page("最初の段落"))
    patch_site(tmp_path, [record], "共通の説明文")
    first = path.read_text(encoding="utf-8")
    assert patch_site(tmp_path, [record], "共通の説明文") == []
    assert path.read_text(encoding="utf-8") == first
    assert first == page(describe(record))


def test_patch_reports_missing_tags_and_pages(tmp_path):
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
