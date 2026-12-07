#!/usr/bin/env python3
"""把简单的 Markdown 文档转成排版好的 HTML，再调 Chrome 无头打印成 PDF。

仅用标准库；支持的语法是仓库文档实际用到的那些：# 标题、> 引用块、
- 无序列表（含两层缩进）、1. 有序列表、| 表格 |、--- 分隔线、
**粗体**、`行内代码`、<https://…> 自动链接。不追求通用 CommonMark。

用法：python3 python/tools/md2pdf.py docs/软件设计与使用说明.md [输出.pdf]
输出默认与输入同名、扩展名换 .pdf。
"""
import html
import re
import subprocess
import sys
from pathlib import Path

CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

CSS = """
@page { size: A4; margin: 20mm 18mm; }
* { box-sizing: border-box; }
body { font-family: "Songti SC", "PingFang SC", serif; color: #2a2118;
       font-size: 11.5pt; line-height: 1.75; max-width: 172mm; margin: 0 auto; }
h1 { font-size: 19pt; letter-spacing: 1px; margin: 0 0 14pt; text-align: center; }
h2 { font-size: 15pt; margin: 22pt 0 8pt; padding-bottom: 4pt;
     border-bottom: 2px solid #b23a2e; color: #8f2f25; }
h3 { font-size: 12.5pt; margin: 14pt 0 6pt; }
p { margin: 6pt 0; }
blockquote { margin: 8pt 0; padding: 6pt 12pt; border-left: 3px solid #b8862f;
             background: #faf6ec; color: #4a3f33; }
blockquote p { margin: 2pt 0; }
ul, ol { margin: 6pt 0; padding-left: 2em; }
li { margin: 3pt 0; }
code { font-family: "SF Mono", Menlo, monospace; font-size: 90%;
       background: #f3eee4; border: 1px solid #e3dbc9; border-radius: 3px; padding: 0 3px; }
table { border-collapse: collapse; width: 100%; margin: 8pt 0; font-size: 10.5pt; }
th, td { border: 1px solid #d8cfbc; padding: 4pt 8pt; text-align: left; vertical-align: top; }
th { background: #f3eee4; }
hr { border: none; border-top: 1px solid #d8cfbc; margin: 16pt 0; }
a { color: #8f2f25; text-decoration: none; }
h2, h3 { page-break-after: avoid; }
table, blockquote, li { page-break-inside: avoid; }
"""


def inline(s: str) -> str:
    """行内语法：先转义，再还原粗体/行内码/自动链接。"""
    out = html.escape(s, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(
        r"&lt;(https?://[^&\s]+)&gt;",
        r'<a href="\1">\1</a>',
        out,
    )
    return out


def md_to_body(md: str) -> str:
    lines = md.splitlines()
    parts: list[str] = []
    i, n = 0, len(lines)
    while i < n:
        raw = lines[i]
        line = raw.strip()
        if not line:
            i += 1
            continue
        # 分隔线
        if re.fullmatch(r"-{3,}|\*{3,}", line):
            parts.append("<hr>")
            i += 1
            continue
        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            lv = len(m.group(1))
            parts.append(f"<h{lv}>{inline(m.group(2))}</h{lv}>")
            i += 1
            continue
        # 引用块（连续 > 行合成一段，行间 <br>）
        if line.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                t = lines[i].strip().lstrip(">").strip()
                if t:
                    buf.append(inline(t))
                i += 1
            parts.append("<blockquote><p>" + "<br>".join(buf) + "</p></blockquote>")
            continue
        # 表格
        if line.startswith("|") and i + 1 < n and re.fullmatch(r"\|[\s:|-]+\|", lines[i + 1].strip()):
            head = [c.strip() for c in line.strip("|").split("|")]
            rows = []
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            thead = "".join(f"<th>{inline(c)}</th>" for c in head)
            tbody = "".join(
                "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows
            )
            parts.append(f"<table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>")
            continue
        # 列表（无序/有序，支持一层两空格缩进嵌套）
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", raw)
        if m:
            ordered = m.group(2)[0].isdigit()
            tag = "ol" if ordered else "ul"
            items = []  # (indent, text)
            while i < n:
                mm = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", lines[i])
                if not mm:
                    break
                items.append((len(mm.group(1)), mm.group(3)))
                i += 1

            # 只支持一层嵌套（仓库文档最深就是一层）：
            # 每个顶层条目连同其后更深缩进的子条目切成一组
            blocks, j = [], 0
            while j < len(items):
                k = j + 1
                while k < len(items) and items[k][0] > items[j][0]:
                    k += 1
                blocks.append(items[j:k])
                j = k
            lis_html = []
            for b in blocks:
                if len(b) == 1:
                    lis_html.append(f"<li>{inline(b[0][1])}</li>")
                else:
                    sub = "ol" if re.match(r"^\d+\.", b[1][1]) else "ul"
                    inner = "".join(f"<li>{inline(t)}</li>" for _, t in b[1:])
                    lis_html.append(f"<li>{inline(b[0][1])}<{sub}>{inner}</{sub}></li>")
            parts.append(f"<{tag}>" + "".join(lis_html) + f"</{tag}>")
            continue
        # 普通段落（聚到空行）
        buf = [line]
        i += 1
        while i < n and lines[i].strip() and not re.match(
            r"^(#{1,4}\s|>|\s*[-*]\s|\s*\d+\.\s|\|)", lines[i]
        ) and not re.fullmatch(r"-{3,}|\*{3,}", lines[i].strip()):
            buf.append(lines[i].strip())
            i += 1
        parts.append("<p>" + "<br>".join(inline(b) for b in buf) + "</p>")
    return "\n".join(parts)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1]).resolve()
    dst = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else src.with_suffix(".pdf")
    title = re.sub(r"^#\s+", "", src.read_text(encoding="utf-8").splitlines()[0])
    body = md_to_body(src.read_text(encoding="utf-8"))
    tmp = dst.with_suffix(".tmp.html")
    tmp.write_text(
        "<!doctype html><html lang=zh-CN><head><meta charset=utf-8>"
        f"<title>{html.escape(title)}</title><style>{CSS}</style></head>"
        f"<body>{body}</body></html>",
        encoding="utf-8",
    )
    if not CHROME.exists():
        sys.exit(f"未找到 Chrome：{CHROME}\nHTML 已生成：{tmp}")
    subprocess.run(
        [str(CHROME), "--headless", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={dst}", tmp.as_uri()],
        check=True, capture_output=True,
    )
    tmp.unlink()
    print(f"已导出：{dst}")


if __name__ == "__main__":
    main()
