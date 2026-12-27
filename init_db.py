# init_db.py
"""从本地 Markdown 文件夹扫描 .md 文件并导入知识条目到数据库。

配置了 TURSO_DATABASE_URL 和 TURSO_AUTH_TOKEN 时写入 Turso 远程数据库，
否则写入项目根目录下的本地 qa.db。

用法：

    python init_db.py [md文件夹路径]

不带参数时，默认扫描项目根目录下的 md_docs 文件夹（递归包含子文件夹）。
也可以传入任意文件夹，例如：

    python init_db.py md_docs
    python init_db.py D:\\notes\\knowledge

切分规则：

1. 先按 Markdown 标题（# ~ ######）把每个文件切分成章节；
2. 每个章节再按空行分隔的段落 / 列表块切分成多条知识；
3. 超过 MAX_CHUNK_CHARS 个字符的长段落按固定长度二次切分；
4. 每条知识的 title 都保留来源 .md 文件名（含相对子目录），
   格式为 “文件名 - 章节标题（序号/总数）”，方便溯源。

数据库表结构保持不变：knowledge(id INTEGER PRIMARY KEY, title TEXT, content TEXT)。
重复运行时，title 与 content 完全相同的条目会自动跳过，不会重复插入。
"""

import os
import re
import sqlite3
import sys

import turso_serverless as turso
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

TURSO_URL = os.getenv("TURSO_DATABASE_URL", "").strip()
TURSO_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "").strip()
USE_TURSO = bool(TURSO_URL and TURSO_TOKEN)

DB_PATH = os.path.join(BASE_DIR, "qa.db")
DEFAULT_MD_FOLDER = "md_docs"
MAX_CHUNK_CHARS = 500

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def split_sections(markdown_text):
    """按 Markdown 标题切分文本，返回 [(heading, body), ...]。

    - 第一个标题之前的开场白，heading 为 None；
    - 代码围栏（``` 或 ~~~）内部出现的 # 行不当作标题；
    - 没有正文的空标题章节会被跳过。
    """
    sections = []
    heading = None
    body_lines = []
    in_fence = False
    fence_marker = ""

    def flush():
        body = "\n".join(body_lines).strip()
        if body:
            sections.append((heading, body))

    for raw_line in markdown_text.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()

        if stripped.startswith("```") or stripped.startswith("~~~"):
            marker = stripped[:3]
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = ""
            body_lines.append(line)
            continue

        if not in_fence:
            match = HEADING_RE.match(stripped)
            if match:
                flush()
                heading = match.group(2).strip()
                body_lines = []
                continue

        body_lines.append(line)

    flush()
    return sections


def split_paragraphs(body):
    """按空行把章节正文切成段落 / 列表块（列表内部无空行时保持为一整块）。"""
    blocks = re.split(r"\n[ \t]*\n", body)
    return [block.strip() for block in blocks if block.strip()]


def split_long_text(text, max_chars=MAX_CHUNK_CHARS):
    """段落不超长时原样返回；超长时按固定字符数切片，保证内容不丢失。"""
    if len(text) <= max_chars:
        return [text]
    return [
        text[start:start + max_chars]
        for start in range(0, len(text), max_chars)
    ]


def section_to_chunks(body):
    """把一个章节的正文切成若干条知识内容。"""
    chunks = []
    for paragraph in split_paragraphs(body):
        chunks.extend(split_long_text(paragraph))
    return chunks


def parse_markdown_file(path):
    """读取单个 .md 文件，返回 [(heading, content_chunk), ...]。"""
    with open(path, "r", encoding="utf-8-sig") as md_file:
        markdown_text = md_file.read()

    parsed = []
    for heading, body in split_sections(markdown_text):
        for chunk in section_to_chunks(body):
            parsed.append((heading, chunk))
    return parsed


def find_markdown_files(folder):
    """递归收集文件夹下全部 .md 文件（不区分大小写），返回排序后的路径列表。"""
    md_files = []
    for root, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for filename in sorted(filenames):
            if filename.lower().endswith(".md"):
                md_files.append(os.path.join(root, filename))
    return md_files


def collect_entries(folder):
    """扫描文件夹并切分全部 .md 文件，返回 (md_files, entries)。

    entries 为 [(title, content), ...]，title 中包含来源文件名与章节名。
    """
    md_files = find_markdown_files(folder)
    entries = []

    for path in md_files:
        relative_path = os.path.relpath(path, folder)
        if relative_path.lower().endswith(".md"):
            source_name = relative_path[:-3]
        else:
            source_name = relative_path
        # 统一用 / 展示相对路径，Windows 子目录也保持同样的溯源格式
        source_name = source_name.replace(os.sep, "/")

        parsed = parse_markdown_file(path)
        total = len(parsed)
        for index, (heading, content) in enumerate(parsed, start=1):
            section_name = heading.strip() if heading else "概述"
            base_title = f"{source_name} - {section_name}"
            if total == 1:
                title = base_title
            else:
                title = f"{base_title}（{index}/{total}）"
            entries.append((title, content))

    return md_files, entries


def connect_database(db_path=DB_PATH):
    """连接 Turso 远程库或本地 SQLite，并确保 knowledge 表存在。"""
    if USE_TURSO:
        conn = turso.connect(TURSO_URL, auth_token=TURSO_TOKEN)
    else:
        conn = sqlite3.connect(db_path)

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS knowledge (
            id INTEGER PRIMARY KEY,
            title TEXT,
            content TEXT
        )
        """
    )
    conn.commit()
    return conn


def insert_entries(conn, entries):
    """参数化写入知识条目；标题与内容完全相同的条目跳过，返回 (新插入, 跳过) 数量。"""
    inserted = 0
    skipped = 0

    for title, content in entries:
        existing = conn.execute(
            "SELECT 1 FROM knowledge WHERE title = ? AND content = ? LIMIT 1",
            (title, content),
        ).fetchone()
        if existing is not None:
            skipped += 1
            continue

        conn.execute(
            "INSERT INTO knowledge (title, content) VALUES (?, ?)",
            (title, content),
        )
        inserted += 1

    conn.commit()
    return inserted, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv

    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0

    folder = argv[0] if argv else DEFAULT_MD_FOLDER

    # 即使文件夹不存在，也先保证数据库表可用，避免阻断 Render 等启动流程
    conn = connect_database()

    if not os.path.isdir(folder):
        print(f"[警告] 找不到 Markdown 文件夹：{os.path.abspath(folder)}")
        print("已确保 knowledge 表存在，但本次没有导入任何知识条目。")
        print(
            "请创建 "
            f"{DEFAULT_MD_FOLDER} 文件夹并放入 .md 文件，"
            "或通过参数指定文件夹：python init_db.py <文件夹路径>"
        )
        conn.close()
        return 0

    md_files, entries = collect_entries(folder)
    inserted, skipped = insert_entries(conn, entries)
    conn.close()

    print(f"扫描文件夹：{os.path.abspath(folder)}")
    print(f"发现 {len(md_files)} 个 .md 文件，切分出 {len(entries)} 条知识条目。")
    print(f"新插入 {inserted} 条，跳过重复 {skipped} 条。")

    if md_files:
        print("文件清单：")
        for path in md_files:
            print("  -", os.path.relpath(path, folder))
    else:
        print("提示：该文件夹（含子文件夹）中没有找到 .md 文件。")

    if USE_TURSO:
        print(f"数据库已更新：Turso 远程数据库（{TURSO_URL}）")
    else:
        print(f"数据库已更新：本地 SQLite（{DB_PATH}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
