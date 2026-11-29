"""リンク展開用メタ情報の後処理と検査。"""

import html
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from wil.records import FENCE, HEADING, Record

DESCRIPTION_MAX = 120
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


def describe(record: Record) -> str | None:
    """summary があればそれ、無ければ本文冒頭から作る。使える本文が無ければ None。"""
    if record.summary and record.summary.strip():
        return record.summary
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
    text = " ".join(lines)
    # インラインコードの中身は残す。< はタグとして消されないよう直後に空白を入れる
    text = _CODE.sub(lambda m: _TAG_START.sub("< ", m[2]), text)
    while (linked := _LINK.sub(r"\1", text)) != text:  # 画像を囲むリンクに対応
        text = linked
    text = _INLINE_MARKS.sub("", _TAG.sub("", text))
    # ここまでで残ったタグの開始やリンク記法は、空白を入れて書式に見えなくする
    text = _TAG_START.sub("< ", text).replace("](", "] (")
    text = " ".join(text.split())
    if not text:
        return None
    if len(text) > DESCRIPTION_MAX:
        return text[:DESCRIPTION_MAX].rstrip() + "…"
    return text


def patch_site(
    site_dir: Path, records: Sequence[Record], site_description: str
) -> list[PreviewError]:
    """summary の無いログの og:description / twitter:description を describe の結果に差し替える。"""
    errors: list[PreviewError] = []
    for record in records:
        if record.summary and record.summary.strip():
            continue  # レイアウトが summary を出力済み
        description = describe(record)
        if description is None:
            continue  # site_description のまま（check_site が確認する）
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
