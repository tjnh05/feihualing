"""把 poems.json 嵌入 index.html 的 const DATA 行（第 2 步"同步进页面"的自动化）。

用法：
    python3 python/tools/embed_data.py            # 重新生成并写入 index.html
    python3 python/tools/embed_data.py --check    # 只比对不写入，报告是否已同步

数据链路：改源 → build_poems.py 产出 poems.json → 本脚本替换 DATA 行。
对象压成四元组 [句, 作者, 出处, 体裁]，键名不重复存储，运行时按位取值。
"""

import json
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # python/
DATA_FILE = os.path.join(BASE, "data", "poems.json")
HTML_FILE = os.path.join(os.path.dirname(BASE), "index.html")        # 仓库根/index.html

LINE_RE = re.compile(r"^const DATA = \[.*\];$", re.M)


def build_literal(poems):
    rows = [[p["句"], p["作者"], p["出处"], p["体裁"]] for p in poems]
    # separators 去空格；ensure_ascii=False 保持汉字原文，与现行为逐字节一致
    return "const DATA = " + json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + ";"


def main():
    check = "--check" in sys.argv
    with open(DATA_FILE, encoding="utf-8") as f:
        poems = json.load(f)
    literal = build_literal(poems)

    # 自检：写回前确认字面量可解析且逐条无损
    parsed = json.loads(literal[len("const DATA = "):-1])
    assert len(parsed) == len(poems), "条数不符"
    assert parsed == [[p["句"], p["作者"], p["出处"], p["体裁"]] for p in poems], "内容不符"

    with open(HTML_FILE, encoding="utf-8") as f:
        html = f.read()
    hits = LINE_RE.findall(html)
    if len(hits) != 1:
        sys.exit(f"异常：index.html 里匹配到 {len(hits)} 行 const DATA，应为恰好 1 行，未做任何修改")

    if hits[0] == literal:
        print(f"已同步：{len(poems)} 句，DATA 行与 poems.json 逐条一致（{len(literal.encode('utf-8'))} 字节）")
        return
    if check:
        print(f"未同步：poems.json 有 {len(poems)} 句，index.html DATA 行内容不同（--check 未写入）")
        sys.exit(1)

    new_html = html.replace(hits[0], literal, 1)
    with open(HTML_FILE, "w", encoding="utf-8") as f:
        f.write(new_html)
    print(f"已写入：{len(poems)} 句；index.html {len(html.encode('utf-8'))} → {len(new_html.encode('utf-8'))} 字节")
    print("建议随后浏览器打开实测一局，确认玩法不受影响")


if __name__ == "__main__":
    main()
