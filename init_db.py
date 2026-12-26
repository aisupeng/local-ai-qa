# init_db.py
import sqlite3

conn = sqlite3.connect("qa.db")
conn.execute("""
CREATE TABLE IF NOT EXISTS knowledge (
    id INTEGER PRIMARY KEY,
    title TEXT,
    content TEXT
)
""")

entries = [
    ("Vibe Coding 的核心循环",
     "描述需求，让 AI 生成代码，运行验证，把现象或报错反馈给 AI，做最小修改，再验证。"),
    ("uv 为什么要求虚拟环境",
     "uv 默认强制使用虚拟环境，是为了隔离项目依赖，避免不同项目的包版本互相冲突。"),
    ("Flask 的 /ask 接口应该返回什么",
     "返回 JSON，包含 answer 和 sources 两个字段。sources 是本次检索到的本地条目，方便用户核对。"),
]

conn.executemany(
    "INSERT INTO knowledge (title, content) VALUES (?, ?)", entries
)
conn.commit()
conn.close()
print("qa.db 初始化完成，已插入", len(entries), "条知识")