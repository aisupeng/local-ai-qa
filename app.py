# app.py
import json
import os
import re
import sqlite3
from flask import Flask, request, jsonify, render_template, Response
from flask_cors import CORS
from openai import OpenAI, APITimeoutError
from dotenv import load_dotenv
import turso_serverless as turso

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
DB_PATH = os.path.join(BASE_DIR, "qa.db")

app = Flask(__name__)
CORS(app)  # 本地前端跨域访问需要[reference:3]

EMPTY_QUESTION_MESSAGE = "请先输入问题，再点击“提问”。"
MISSING_API_KEY_MESSAGE = (
    "未配置 DeepSeek API Key。请在项目根目录的 .env 文件中填写 "
    "DEEPSEEK_API_KEY，保存后重启 Flask 服务。"
)
DEEPSEEK_TIMEOUT_MESSAGE = (
    "DeepSeek 响应超时，可能是网络较慢或服务繁忙。请稍后重试，或缩短问题后再试。"
)
NO_KNOWLEDGE_RESULT_MESSAGE = (
    "本地知识库中没有找到相关内容。你可以换几个关键词，或在页面下方新增知识条目；"
    "接下来将尝试由模型基于常识回答。"
)

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
client = None


TURSO_URL = os.getenv("TURSO_DATABASE_URL", "").strip()
TURSO_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "").strip()
USE_TURSO = bool(TURSO_URL and TURSO_TOKEN)


def get_db_connection():
    """配置了 Turso 就连接远程持久化数据库，否则回退本地 SQLite。"""
    if USE_TURSO:
        conn = turso.connect(TURSO_URL, auth_token=TURSO_TOKEN)
        conn.row_factory = turso.Row
        return conn

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def row_to_dict(row):
    """同时兼容 sqlite3.Row 与 turso_serverless.Row。"""
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    return {key: row[key] for key in row.keys()}


def get_deepseek_client():
    global client
    if client is not None:
        return client
    if not DEEPSEEK_API_KEY:
        raise RuntimeError(MISSING_API_KEY_MESSAGE)

    client = OpenAI(
        api_key=DEEPSEEK_API_KEY,
        base_url="https://api.deepseek.com",  # DeepSeek 的 OpenAI 兼容端点[reference:4]
        timeout=60.0,
    )
    return client

def search_knowledge(query, top_k=3):
    terms = []
    for match in re.finditer(
        r"[A-Za-z0-9]+(?:[._+#/-][A-Za-z0-9]+)*|[\u4e00-\u9fff]+",
        query.lower(),
    ):
        term = match.group(0)
        if re.fullmatch(r"[\u4e00-\u9fff]+", term):
            if len(term) == 1:
                terms.append(term)
            else:
                terms.extend(term[index:index + 2] for index in range(len(term) - 1))
        else:
            terms.append(term)

    terms = list(dict.fromkeys(terms))
    if not terms:
        return []

    # Turso 的 SQL over HTTP 接口不允许 CREATE VIRTUAL TABLE，因此先从
    # Turso/本地主库取出全部知识，再在进程内内存 SQLite 中构建临时 FTS。
    source_conn = get_db_connection()
    try:
        knowledge_rows = source_conn.execute(
            "SELECT id, title, content FROM knowledge"
        ).fetchall()
    finally:
        source_conn.close()

    if not knowledge_rows:
        return []

    fts_conn = sqlite3.connect(":memory:")
    fts_conn.row_factory = sqlite3.Row
    try:
        fts_conn.execute(
            "CREATE TABLE knowledge ("
            "id INTEGER PRIMARY KEY, title TEXT, content TEXT)"
        )
        fts_conn.executemany(
            "INSERT INTO knowledge (id, title, content) VALUES (?, ?, ?)",
            [
                (row["id"], row["title"], row["content"])
                for row in knowledge_rows
            ],
        )
        fts_conn.execute(
            "CREATE VIRTUAL TABLE knowledge_fts USING fts5(title, content)"
        )
        fts_conn.executemany(
            "INSERT INTO knowledge_fts(rowid, title, content) VALUES (?, ?, ?)",
            [
                (
                    row["id"],
                    " ".join(row["title"] or ""),
                    " ".join(row["content"] or ""),
                )
                for row in knowledge_rows
            ],
        )

        fts_phrases = [
            '"' + " ".join(term.replace('"', " ")) + '"'
            for term in terms
        ]
        match_query = " OR ".join(fts_phrases)
        haystack = (
            "lower(COALESCE(k.title, '') || char(10) || "
            "COALESCE(k.content, ''))"
        )
        hit_count_expression = " + ".join(
            f"CASE WHEN instr({haystack}, ?) > 0 THEN 1 ELSE 0 END"
            for _ in terms
        )

        rows = fts_conn.execute(
            f"""
            SELECT k.title, k.content
            FROM knowledge_fts
            JOIN knowledge AS k ON k.id = knowledge_fts.rowid
            WHERE knowledge_fts MATCH ?
            ORDER BY ({hit_count_expression}) DESC, knowledge_fts.rank
            LIMIT ?
            """,
            (match_query, *terms, top_k),
        ).fetchall()
        return [row_to_dict(row) for row in rows]
    finally:
        fts_conn.close()

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/add", methods=["POST"])
def add_knowledge():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = request.form

    title = str(data.get("title") or "").strip()
    content = str(data.get("content") or "").strip()
    if not title or not content:
        return jsonify({"error": "标题和内容不能为空"}), 400

    conn = get_db_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO knowledge (title, content) VALUES (?, ?)",
            (title, content),
        )
        conn.commit()
        item = conn.execute(
            "SELECT id, title, content FROM knowledge WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        item = row_to_dict(item)
    finally:
        conn.close()

    return jsonify({"message": "新增成功", "item": item}), 201

@app.route("/ask", methods=["POST"])
def ask():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}

    question = str(data.get("question") or "").strip()
    if not question:
        return jsonify({"error": EMPTY_QUESTION_MESSAGE}), 400

    history_messages = []
    raw_history = data.get("history") or []
    if isinstance(raw_history, list):
        for item in raw_history:
            if not isinstance(item, dict):
                continue

            previous_question = str(item.get("question") or "").strip()
            previous_answer = str(item.get("answer") or "").strip()
            if previous_question and previous_answer:
                history_messages.append(
                    {"role": "user", "content": previous_question}
                )
                history_messages.append(
                    {"role": "assistant", "content": previous_answer}
                )

    sources = search_knowledge(question)

    if sources:
        context = "\n\n".join(
            f"【{s['title']}】\n{s['content']}" for s in sources
        )
        system_prompt = (
            "你是一个基于本地知识库的助手。请优先使用下面提供的本地内容回答问题，"
            "如果本地内容不足以回答，可以基于常识补充，但要说明“本地知识库中没有直接记载”。\n\n"
            f"本地知识：\n{context}"
        )
    else:
        system_prompt = "你是一个助手。本地知识库中没有检索到相关内容，请基于常识回答。"

    sources_payload = {"sources": sources}
    if not sources:
        sources_payload["notice"] = NO_KNOWLEDGE_RESULT_MESSAGE

    def generate():
        yield (
            "event: sources\n"
            f"data: {json.dumps(sources_payload, ensure_ascii=False)}\n\n"
        )

        try:
            deepseek_client = get_deepseek_client()
            stream = deepseek_client.chat.completions.create(
                model="deepseek-flash",  # 当前可用的模型名[reference:5]
                messages=[
                    {"role": "system", "content": system_prompt},
                    *history_messages,
                    {"role": "user", "content": question},
                ],
                temperature=0.3,
                stream=True,
            )

            for chunk in stream:
                if not chunk.choices:
                    continue

                delta = chunk.choices[0].delta
                content = getattr(delta, "content", None)
                if content:
                    yield (
                        "event: delta\n"
                        f"data: {json.dumps({'content': content}, ensure_ascii=False)}\n\n"
                    )

            yield "event: done\ndata: {}\n\n"
        except APITimeoutError:
            yield (
                "event: error\n"
                f"data: {json.dumps({'error': DEEPSEEK_TIMEOUT_MESSAGE}, ensure_ascii=False)}\n\n"
            )
        except Exception as exc:
            yield (
                "event: error\n"
                f"data: {json.dumps({'error': str(exc)}, ensure_ascii=False)}\n\n"
            )

    return Response(
        generate(),
        content_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )

if __name__ == "__main__":
    app.run(debug=True, port=5000)