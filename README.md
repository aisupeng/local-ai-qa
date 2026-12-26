# 本地知识问答（local-ai-qa）

这是一个运行在自己电脑上的 Flask 网页小项目。你可以把知识条目保存在本地 SQLite 数据库中；提问时，程序先从本地知识库检索相关内容，再把这些内容作为上下文交给 DeepSeek 模型，最后把回答以流式方式显示在网页上。

> **它不是完全离线应用**：知识条目和对话历史主要保存在本地或浏览器中，但生成回答时需要联网调用 DeepSeek API，并使用有效的 API Key。

---

## 一、这个项目能做什么

当前版本已经实现：

1. **网页提问与流式回答**
   - 在首页文本框输入问题，点击“提问”。
   - 后端通过 SSE（Server-Sent Events）持续返回模型生成的内容，页面会逐段显示回答。

2. **本地知识库检索**
   - 知识保存在 `qa.db` 的 `knowledge` 表中。
   - 检索使用 SQLite FTS5 临时索引。
   - 问题会被拆成英文/数字词和中文二元片段，用 `OR` 召回候选，再按命中关键词数量和 FTS 排序分数排序。
   - 每次问答默认取最相关的 3 条知识作为模型上下文。

3. **显示参考来源**
   - 命中知识时，回答区上方会显示参考条目的标题。
   - 没有命中时，页面会提示“本地知识库未命中，以下为模型常识回答”。

4. **页面内对话历史**
   - 一次完整回答结束后，问题和回答会加入页面下方的“对话历史”列表。
   - 下一次提问时，页面会把当前历史问答一起发送给后端，后端将它们按 `user` / `assistant` 消息加入模型请求。
   - 历史只保存在当前页面的 JavaScript 内存中，**刷新页面后会清空**。

5. **在网页上新增知识条目**
   - 首页提供“新增知识库条目”表单，包含标题和内容。
   - 提交后调用 `POST /add` 写入 SQLite。
   - 新条目会立即参与检索，不需要重建数据库索引或重启服务。

当前版本**没有**实现：知识条目的编辑、删除、列表管理页面，用户登录与权限，文档/PDF 上传，向量语义检索，以及对话历史的数据库持久化。

---

## 二、需要准备的环境

### 1. 操作系统

以下步骤以 **Windows + PowerShell** 为主。使用 Git Bash 时，把路径写法从 `.\.venv\Scripts\python.exe` 换成 `./.venv/Scripts/python.exe` 即可。

### 2. Python

- `pyproject.toml` 声明需要 **Python 3.14 或更高版本**。
- 当前项目自带的 `.venv` 使用的是 Python 3.14.8。
- 如果需要自行安装 Python，可从 Python 官网下载安装包；安装时建议勾选 **Add python.exe to PATH**。

检查 Python 版本：

```powershell
py --version
```

如果 `py` 命令不可用，也可以尝试：

```powershell
python --version
```

### 3. SQLite 与 FTS5

项目使用 Python 自带的 `sqlite3` 模块和 FTS5 全文检索能力。常见的 Windows Python 安装包已包含所需能力。当前开发环境中的 SQLite 版本为 3.53.1，并已启用 FTS5。

### 4. DeepSeek API Key

你需要一个有效的 DeepSeek API Key。项目启动时会从 `.env` 文件读取 `DEEPSEEK_API_KEY`。

调用模型会访问：

```text
https://api.deepseek.com
```

并使用 `app.py` 中当前写死的模型名 `deepseek-flash`。如果 Key 无效、余额不足或网络不通，问答区域会显示错误信息。

### 5. 浏览器

使用较新的 Edge、Chrome 或其他支持 `fetch`、`ReadableStream` 和 SSE 解析的现代浏览器即可。

---

## 三、项目目录与命令运行位置

实际的 Flask 项目目录是：

```text
d:\work\day1\local-ai-qa\local-ai-qa
```

如果你打开的是外层工作区 `d:\work\day1\local-ai-qa`，需要先进入嵌套的项目目录：

```powershell
cd local-ai-qa
```

请始终在包含 `app.py` 的目录中运行 Python 命令，因为程序使用相对路径连接 `qa.db`。如果在错误目录运行，可能会创建一个新的空 `qa.db`。

当前主要文件如下：

```text
local-ai-qa/
├── app.py                         # Flask 后端、检索逻辑、/ask 和 /add 接口
├── init_db.py                     # 首次创建 qa.db 并插入 3 条示例知识
├── qa.db                          # SQLite 数据库文件（当前已存在）
├── .env                           # 保存 DEEPSEEK_API_KEY，请勿公开
├── pyproject.toml                 # 项目信息和 Python 依赖声明
├── uv.lock                        # uv 锁定的依赖版本
├── .python-version                # uv 使用的 Python 版本
├── README.md                      # 本文件
├── templates/
│   └── index.html                 # 单页前端：提问、来源、历史、新增表单
└── src/
    └── local_ai_qa/
        └── __init__.py            # 普通 Python 示例模块；其中 main 只打印文本，不是网站启动文件
```

本地虚拟环境通常位于 `.venv/`。它可能已经存在于当前文件夹中，但一般不应复制或提交给别人。

---

## 四、安装依赖

项目提供了 `pyproject.toml` 和 `uv.lock`，**推荐使用 uv 安装依赖**。

### 方式 A：使用 uv（推荐，已在当前项目验证）

如果电脑上还没有 uv，可以先按照 uv 官方文档安装：

```text
https://docs.astral.sh/uv/getting-started/installation/
```

如果已经安装了 Python 和 pip，也可以尝试：

```powershell
py -m pip install uv
```

进入项目目录后执行：

```powershell
cd local-ai-qa
uv sync --frozen
```

该命令会根据 `uv.lock` 创建或同步 `.venv`，并安装以下依赖：

- Flask
- Flask-CORS
- OpenAI Python SDK
- python-dotenv

同步完成后，可以用下面的命令检查依赖是否可导入：

```powershell
uv run python -c "import flask, flask_cors, openai, dotenv; print('依赖检查通过')"
```

### 方式 B：使用标准 Python 虚拟环境和 pip

如果你不想使用 uv，可以在一个全新的项目副本中使用 Python 自带的 `venv`：

```powershell
cd local-ai-qa
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install "flask>=3.1.3" "flask-cors>=6.0.5" "openai>=3.76.1" "python-dotenv>=1.2.5"
```

> **注意**：当前文件夹中的 `.venv` 是 uv 创建和管理的，里面可能没有安装 `pip`。因此在现有 `.venv` 中执行 `python -m pip` 可能提示 `No module named pip`。这种情况下优先使用上面的 `uv` 方式，或者新建另一个标准虚拟环境。

项目目前没有 `requirements.txt`，依赖版本以 `pyproject.toml` 和 `uv.lock` 为准。

---

## 五、配置 `.env`

在与 `app.py` 同一个目录中找到或创建名为 `.env` 的文件。注意文件名就是 `.env`，不要写成 `.env.txt`。

文件内容格式为：

```env
DEEPSEEK_API_KEY=sk-在这里替换成你自己的DeepSeek密钥
```

配置说明：

- 等号两边不需要加空格。
- 密钥通常不需要加引号。
- 当前工作区中已经存在 `.env`，如果里面的 Key 仍有效，可以直接使用，不需要重新创建。
- `.env` 中只有 `DEEPSEEK_API_KEY` 会被当前代码读取。
- `DEEPSEEK_BASE_URL`、模型名、端口号和检索条数目前没有做成环境变量或配置文件，它们写在 `app.py` 中。

**安全提醒：**

- 不要把真实的 `.env` 内容、截图或 `qa.db` 公开发送到代码仓库或聊天群。
- 当前项目目录中没有 `.gitignore`。如果你使用 Git 管理代码，请手动把 `.env` 加入 `.gitignore`，避免泄露 API Key。

如果 `.env` 不存在、当前运行目录不对，或者文件中没有 `DEEPSEEK_API_KEY`，网站通常仍能打开；点击“提问”后，回答区域会显示中文配置提示。补好 `.env` 后，需要重启 Flask 服务。

---

## 六、初始化数据库

当前文件夹中已经包含 `qa.db`，并且可能已经有你通过页面新增的知识条目。**如果 `qa.db` 已存在且数据可用，可以跳过本步骤，不要删除现有数据库。**

只有在全新环境中第一次运行、且还没有 `qa.db` 时，才需要执行初始化脚本：

```powershell
uv run python init_db.py
```

如果不使用 uv，也可以直接调用虚拟环境中的 Python：

```powershell
.\.venv\Scripts\python.exe init_db.py
```

成功时会看到：

```text
qa.db 初始化完成，已插入 3 条知识
```

该脚本会：

1. 创建 `knowledge` 表（如果表还不存在）；
2. 插入 3 条内置示例知识。

### 重要：不要重复运行 `init_db.py`

`init_db.py` 每次运行都会执行 INSERT，**不会检查示例知识是否已经存在**。因此重复运行会导致相同的示例条目被重复插入。它适合在一个全新的空数据库上运行一次；当前已有数据的 `qa.db` 不需要再次初始化。

---

## 七、启动项目

### 1. 启动 Flask 服务

使用 uv 时：

```powershell
uv run python app.py
```

也可以直接使用虚拟环境中的 Python：

```powershell
.\.venv\Scripts\python.exe app.py
```

在 Git Bash 中对应为：

```bash
./.venv/Scripts/python.exe app.py
```

启动成功后，终端通常会显示：

```text
Running on http://127.0.0.1:5000
```

### 2. 打开网页

在浏览器中访问：

```text
http://127.0.0.1:5000/
```

也可以尝试：

```text
http://localhost:5000/
```

### 3. 停止服务

在运行 Flask 的终端中按：

```text
Ctrl + C
```

### 4. 零基础使用流程

1. 打开首页。
2. 在“输入问题”文本框中输入问题。
3. 点击“提问”，等待参考来源和流式回答出现。
4. 回答完成后，在页面下方“对话历史”中可以看到本轮问答。
5. 如需新增知识，在“新增知识库条目”中填写标题和内容，点击“添加到知识库”；看到“已新增：……”后即可在后续提问中检索到它。

### 5. 常见启动问题

- **提示 `No module named flask` 或其他依赖缺失**：说明没有使用正确的虚拟环境。请在项目目录执行 `uv sync --frozen`，并使用 `uv run python app.py` 启动。
- **提示 `can't open file ... app.py`**：当前终端目录不对。先执行 `cd local-ai-qa`，确保当前目录能看到 `app.py`。
- **提问后提示“未配置 DeepSeek API Key”**：检查 `.env` 是否位于 `app.py` 同目录、变量名是否拼写正确；保存后重启 Flask 服务。
- **提问后提示 DeepSeek 响应超时**：先稍后重试，或缩短问题；如果反复出现，检查网络是否能访问 `https://api.deepseek.com`。
- **页面提示本地知识库没有找到相关内容**：这是正常的检索未命中提示。可以换几个关键词，或在页面下方新增知识条目；模型仍会尝试基于常识回答。
- **5000 端口被占用**：关闭占用 5000 端口的旧程序，或在确认影响后修改 `app.py` 最后一行的 `port=5000`。

---

## 八、三个示例问题

可以直接使用下面三个与内置知识对应的问题：

1. `Vibe Coding 的核心循环是什么？`
2. `uv 为什么要求虚拟环境？`
3. `Flask 的 /ask 接口应该返回什么？`

正常情况下，前两个问题应分别优先命中“Vibe Coding 的核心循环”和“uv 为什么要求虚拟环境”两条知识。第三个问题对应数据库中的第 3 条示例知识。

> **数据说明**：第 3 条内置知识的文字仍描述早期“返回 JSON，包含 answer 和 sources 两个字段”的接口形式；当前代码中的 `/ask` 已经改为 SSE 流式响应，事件包括 `sources`、`delta`、`done` 和异常时的 `error`。如果模型引用了这条旧知识，其回答可能与当前代码的真实行为不完全一致。你可以通过页面表单新增一条更正后的知识，但本 README 不会自动修改现有数据库内容。

模型生成的具体文字可能随模型状态和上下文略有不同，但参考来源标题可以帮助判断检索是否命中。

---

## 九、接口概览（供想了解实现的用户参考）

如果只使用网页，可以跳过本节。

### `GET /`

返回 `templates/index.html` 页面。

### `POST /ask`

请求体为 JSON：

```json
{
  "question": "你的问题",
  "history": [
    {
      "question": "上一轮问题",
      "answer": "上一轮完整回答"
    }
  ]
}
```

- `history` 可以省略或传空数组。
- 返回内容类型为 `text/event-stream; charset=utf-8`。
- 事件顺序通常为：
  1. `event: sources`：本次检索到的来源；
  2. 若干个 `event: delta`：流式回答片段；
  3. `event: done`：回答正常结束；
  4. 如果模型调用异常，则发送 `event: error`。

### `POST /add`

支持 JSON：

```json
{
  "title": "知识标题",
  "content": "知识内容"
}
```

也支持普通表单提交。标题或内容为空时返回 HTTP 400；写入成功后返回 HTTP 201 和新条目的 `id`、`title`、`content`。

---

## 十、已知限制与注意事项

1. **需要联网和 API 额度**：本项目依赖 DeepSeek 云模型，不是完全本地离线问答；API 调用可能产生费用。
2. **Python 版本较新**：`pyproject.toml` 要求 Python 3.14+。项目没有 `requirements.txt`，依赖以 `pyproject.toml` 和 `uv.lock` 为准。
3. **现有 `.venv` 不带 pip**：当前虚拟环境由 uv 管理。安装依赖优先使用 `uv sync`，不要假设 `.venv` 中一定有 pip。
4. **配置项较少**：DeepSeek 地址、模型名、服务端口、检索条数和 `temperature` 目前写在 `app.py` 中，没有独立配置页面或完整的环境变量配置。
5. **检索是关键词匹配，不是语义向量搜索**：当前使用 FTS5、字符级拆分、中文二元片段和命中数量排序。错别字、同义词或完全不同的表达方式可能召回失败；每次问答固定使用默认的前 3 条结果。
6. **对话历史不持久化**：历史只存在于当前页面内存，刷新、关闭标签页或打开新页面后不会保留；也没有用户账号和多设备同步。
7. **知识管理能力有限**：目前只能新增，没有编辑、删除、搜索管理或查看全部条目的页面。
8. **仅限本地可信使用**：`/add` 和 `/ask` 没有登录认证，并且后端启用了宽松的 CORS 配置。`app.run(debug=True)` 是开发服务器，不建议直接暴露到公网或用于生产环境。
9. **数据库初始化脚本可能产生重复数据**：`init_db.py` 不做幂等检查，重复运行会重复插入示例条目；项目也没有数据库迁移工具。
10. **数据库和密钥以明文本地保存**：`qa.db` 是普通 SQLite 文件，`.env` 中的 API Key 是明文，请勿分享这些文件。
11. **相对路径依赖启动目录**：必须在包含 `app.py` 和 `qa.db` 的项目目录中启动，否则程序可能在其他位置创建空的 `qa.db`。
12. **内置知识可能滞后于代码**：如第八节所述，第 3 条示例知识仍包含早期 `/ask` 返回 JSON 的描述，当前真实接口以 `app.py` 中的 SSE 实现为准。
13. **仓库中没有正式自动化测试套件**：当前验证主要通过临时内联脚本和手动浏览器操作完成，没有需要额外安装的测试命令。
