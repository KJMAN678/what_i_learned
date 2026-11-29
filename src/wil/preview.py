"""リンク展開用メタ情報の後処理と検査。"""

import argparse
import html
import re
import struct
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from wil.records import (
    CONTENT_DIR,
    FENCE,
    HEADING,
    Record,
    RecordsInvalid,
    load_records,
)

DESCRIPTION_MAX = 120
SITE_URL = "https://kjman678.github.io/what_i_learned/"
# 共有用画像の上限（未満であること）と寸法（3.6、3.7）。MB の解釈が割れても通るよう 10 進で取る
IMAGE_MAX_BYTES = 8_000_000
IMAGE_SIZE = (1200, 630)
# リンク展開に必要なタグ（1.1）
REQUIRED_TAGS = (
    "og:title",
    "og:description",
    "og:image",
    "og:url",
    "og:type",
    "og:site_name",
    "og:locale",
    "twitter:card",
)
# 説明文に残ってはならない書式（HTML タグ・バッククォート・強調・リンク記法）
FORMAT_RESIDUE = re.compile(r"<[A-Za-z/]|`|\*\*|\]\(")

# 区切り線（--- / *** / ___）
_RULE = re.compile(r"[ \t]*([-*_])(?:[ \t]*\1){2,}[ \t]*")
# 行頭の引用記号（複数段）と、続く箇条書き記号（番号付き・タスクリストを含む）
_LINE_MARKS = re.compile(
    r"[ \t]*(?:>[ \t]*)*"
    r"(?:(?:[-*+]|\d+[.)])(?=[ \t]|$)[ \t]*(?:\[[ xX]\](?=[ \t]|$)[ \t]*)?)?"
)
_CODE = re.compile(r"(`+)(.+?)\1")
# リンク文字列の中に 1 段までの角括弧を許す
_LINK = re.compile(r"!?\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\([^)]*\)")
_TAG = re.compile(r"<!--.*?-->|</?[A-Za-z][^>]*>")  # 行は空白で連結済み
_INLINE_MARKS = re.compile(r"\*\*|__|~~|[*`]")
_TAG_START = re.compile(r"<(?=[A-Za-z/])")
# 差し込み先。social プラグインの実出力の書式（1.2）に合わせる
_DESCRIPTION_TAGS = {
    name: re.compile(rf'(<meta property="{name}" content=")[^"]*(" />)')
    for name in ("og:description", "twitter:description")
}


@dataclass(frozen=True)
class PreviewError:
    path: Path
    reason: str


def _strip_inline(text: str) -> str:
    """インラインの書式（コード・リンク・HTML タグ・強調）を除き、空白をまとめる。"""
    # インラインコードの中身は残す。< はタグとして消されないよう直後に空白を入れる
    text = _CODE.sub(lambda m: _TAG_START.sub("< ", m[2]), text)
    while (linked := _LINK.sub(r"\1", text)) != text:  # 画像を囲むリンクに対応
        text = linked
    text = _INLINE_MARKS.sub("", _TAG.sub("", text))
    # ここまでで残ったタグの開始やリンク記法は、空白を入れて書式に見えなくする
    text = _TAG_START.sub("< ", text).replace("](", "] (")
    return " ".join(text.split())


def describe(record: Record) -> str | None:
    """summary（書式を除く）があればそれ、無ければ本文冒頭から作る。使える本文が無ければ None。"""
    summary = _strip_inline(record.summary or "")
    if summary:
        return summary
    lines: list[str] = []
    fence = ""  # 開いているフェンスの記号列。空なら外側（wil.records と同じ規則）
    for line in record.body.splitlines():
        f = FENCE.match(line.lstrip())  # 箇条書きの下の字下げされたフェンスも対象
        if f:
            if not fence:
                fence = f[1]
            elif f[1][0] == fence[0] and len(f[1]) >= len(fence):
                fence = ""
            continue
        if fence or _RULE.fullmatch(line):
            continue
        rest = _LINE_MARKS.sub("", line, count=1)
        h = HEADING.fullmatch(rest)
        lines.append((h[2] or "") if h else rest)
    text = _strip_inline(" ".join(lines))
    if not text:
        return None
    if len(text) > DESCRIPTION_MAX:
        return text[:DESCRIPTION_MAX].rstrip() + "…"
    return text


def log_description(record: Record, site_description: str) -> str:
    """ログページの説明文。後処理で書き込み、検査で期待値として使う唯一の規則。"""
    return describe(record) or site_description


def patch_site(
    site_dir: Path, records: Sequence[Record], site_description: str
) -> list[PreviewError]:
    """全ログの og:description / twitter:description を log_description に差し替える。

    レイアウトの出力（summary の書式・空白だけの summary・frontmatter の description）に
    左右されないよう、ログは常に同じ規則の値で上書きする。
    """
    errors: list[PreviewError] = []
    for record in records:
        description = log_description(record, site_description)
        path = site_dir / record.url_path / "index.html"
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as e:
            errors.append(PreviewError(path, f"ページを読み取れません（{e.strerror}）"))
            continue
        value = html.escape(description, quote=True)
        missing = False
        for name, tag in _DESCRIPTION_TAGS.items():
            text, count = tag.subn(lambda m, v=value: m[1] + v + m[2], text)
            if not count:
                errors.append(PreviewError(path, f"{name} のタグが見つかりません"))
                missing = True
        if not missing:
            path.write_text(text, encoding="utf-8")
    return errors


class _Head(HTMLParser):
    """<html lang>、最初の <title>、<meta property> を集める（値は実体参照を戻した後）。"""

    def __init__(self) -> None:
        super().__init__()
        self.lang: str | None = None
        self.title: str | None = None
        self.meta: dict[str, str] = {}
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title" and self.title is None:
            self.title, self._in_title = "", True  # アイコンの SVG 内の <title> は無視
        elif tag == "meta" and a.get("property"):
            self.meta.setdefault(a["property"], a.get("content") or "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data


def _check_image(site_dir: Path, url: str) -> list[str]:
    """og:image が指す site_dir 内の PNG を検査し、問題の理由を返す（3.6、3.7、5.1）。"""
    rel = unquote(urlsplit(url.removeprefix(SITE_URL)).path)
    image = site_dir / rel
    # site_dir の外（../ や / 始まり）は公開されないので、無いのと同じ扱いにする
    if not image.resolve().is_relative_to(site_dir.resolve()) or not image.is_file():
        return [f"og:image の画像がありません: {rel}"]
    try:
        size = image.stat().st_size
        with image.open("rb") as f:
            head = f.read(24)  # シグネチャ 8 + IHDR の長さ・種別 8 + 幅・高さ 8
    except OSError as e:
        return [f"og:image の画像を読み取れません: {rel}（{e.strerror}）"]
    problems = []
    if size >= IMAGE_MAX_BYTES:
        problems.append(f"og:image の画像が 8MB 以上です: {rel}（{size} バイト）")
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        problems.append(f"og:image の画像が PNG ではありません: {rel}")
    elif (wh := struct.unpack(">II", head[16:24])) != IMAGE_SIZE:
        problems.append(
            f"og:image の画像が 1200×630 ではありません: {rel}（{wh[0]}×{wh[1]}）"
        )
    return problems


def _check_page(
    site_dir: Path, path: Path, expected: str | None, site_name: str | None
) -> list[PreviewError]:
    """1 ページ分の検査。expected はログページの期待する説明文（ログ以外は None）。"""
    parser = _Head()
    parser.feed(path.read_text(encoding="utf-8"))
    meta = parser.meta
    errors = [
        PreviewError(path, f"{name} が無いか空です")
        for name in REQUIRED_TAGS
        if not meta.get(name, "").strip()
    ]
    for name in ("og:url", "og:image"):
        value = meta.get(name, "").strip()
        if value and not value.startswith(SITE_URL):
            errors.append(
                PreviewError(path, f"{name} が {SITE_URL} で始まりません: {value}")
            )
    # 欠落・相対 URL は上で報告済みなので、公開 URL の画像だけを検査する
    image = meta.get("og:image", "").strip()
    if image.startswith(SITE_URL):
        errors += [PreviewError(path, r) for r in _check_image(site_dir, image)]
    page_name = meta.get("og:site_name", "")
    if site_name is not None and page_name.strip() and page_name != site_name:
        errors.append(
            PreviewError(
                path, f"og:site_name が設定と一致しません: {page_name} / {site_name}"
            )
        )
    og_title = meta.get("og:title", "")
    if page_name.strip() and og_title.strip():
        suffix = f" - {page_name}"
        title = (parser.title or "").strip()
        if og_title.strip().removesuffix(suffix) != title.removesuffix(suffix):
            errors.append(
                PreviewError(
                    path, f"og:title とタイトルが一致しません: {og_title} / {title}"
                )
            )
    if parser.lang != "ja":
        errors.append(
            PreviewError(path, f"文書の言語が日本語ではありません: {parser.lang}")
        )
    description = meta.get("og:description", "")
    if description.strip():
        if FORMAT_RESIDUE.search(description):
            errors.append(
                PreviewError(path, f"説明文に書式が残っています: {description}")
            )
        if expected is not None and description != expected:
            errors.append(
                PreviewError(
                    path, f"説明文が期待と一致しません: {description} / {expected}"
                )
            )
    return errors


def check_site(
    site_dir: Path,
    records: Sequence[Record],
    site_description: str,
    *,
    site_name: str | None = None,
) -> list[PreviewError]:
    """site_dir 配下の全ページ（404 を除く）のメタ情報を検査し、問題を全件返す。

    site_name を渡すと、各ページの og:site_name がそれと一致することも確かめる。
    """
    errors: list[PreviewError] = []
    if not site_description.strip():
        errors.append(PreviewError(site_dir, "サイト共通の説明文が空です"))
    expected = {
        site_dir / r.url_path / "index.html": log_description(r, site_description)
        for r in records
    }
    for path in sorted(site_dir.rglob("index.html")):
        try:
            errors += _check_page(site_dir, path, expected.pop(path, None), site_name)
        except (OSError, UnicodeDecodeError) as e:
            errors.append(PreviewError(path, f"ページを読み取れません（{e}）"))
    errors += [PreviewError(path, "ログのページがありません") for path in expected]
    return errors


def main(argv: Sequence[str] | None = None) -> int:
    """既定: 後処理して検査。--check: 検査のみ。問題があれば全件表示して 1、無ければ 0。"""
    parser = argparse.ArgumentParser(
        prog="python -m wil.preview", description="リンク展開用メタ情報の後処理と検査"
    )
    parser.add_argument("--check", action="store_true", help="書き換えずに検査だけ行う")
    parser.add_argument("--site-dir", type=Path, default=Path("site"))
    parser.add_argument("--content-dir", type=Path, default=CONTENT_DIR)
    parser.add_argument("--config", type=Path, default=Path("zensical.toml"))
    args = parser.parse_args(None if argv is None else list(argv))

    def fail(path: Path, reason: str) -> int:
        print(f"{path}: {reason}", file=sys.stderr)
        return 1

    # 設定から読むのはサイト名と共通説明文だけ（どちらも公開ページに出る値）
    try:
        with args.config.open("rb") as f:
            project = tomllib.load(f).get("project")
    except OSError as e:
        return fail(args.config, f"サイト設定を読み取れません（{e.strerror}）")
    except tomllib.TOMLDecodeError as e:
        return fail(args.config, f"サイト設定を解釈できません（{e}）")
    if not isinstance(project, dict):
        return fail(args.config, "[project] がありません")
    site_name, site_description = (
        project.get(k) for k in ("site_name", "site_description")
    )
    if not isinstance(site_name, str) or not isinstance(site_description, str):
        return fail(
            args.config,
            "project.site_name と site_description を文字列で設定してください",
        )
    # 実行場所や指定が違うと何も検査せずに成功してしまうので、失敗にする
    for d in (args.site_dir, args.content_dir):
        if not d.is_dir():
            return fail(d, "ディレクトリが見つかりません")
    try:
        records = load_records(args.content_dir)
    except RecordsInvalid as e:
        for err in e.errors:
            print(err, file=sys.stderr)
        return 1  # 一部のログだけで後処理・検査をしない
    errors = []
    if not args.check:
        errors += patch_site(args.site_dir, records, site_description)
    errors += check_site(args.site_dir, records, site_description, site_name=site_name)
    for e in errors:
        print(f"{e.path}: {e.reason}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
