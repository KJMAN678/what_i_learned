"""リンク展開用メタ情報の後処理と検査。"""

import re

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
