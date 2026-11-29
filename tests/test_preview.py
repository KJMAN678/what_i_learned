from datetime import date
from pathlib import Path

import pytest

from wil.preview import DESCRIPTION_MAX, FORMAT_RESIDUE, describe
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
