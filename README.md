# 本地知识问答（local-ai-qa）

一个运行在网页上的小型问答应用：知识条目保存在本地 SQLite 数据库中；提问时，程序先从本地知识库检索相关内容，再把这些内容作为上下文交给 DeepSeek 大模型，最后通过流式输出把回答逐段显示在网页上。

- 在线体验地址（Render 免费层）：<https://local-ai-qa.onrender.com/>
- 源代码仓库：<https://github.com/aisupeng/local-ai-qa>

> **它不是完全离线应用**：知识条目和对话历史主要保存在本地或浏览器中，但生成回答时需要联网调用 DeepSeek API，并使用有效的 API Key。

---

## 目录

1. [项目简介](#一项目简介)
2. [在线体验与 Render 部署配置](#二在线体验与-render-部署配置)
3. [本地运行步骤（零基础）](#三本地运行步骤零基础)
4. [`.env` 配置说明](#四env-配置说明)
5. [使用方法与 3 个示例问题](#五使用方法与-3-个示例问题)
6. [常见问题](#六常见问题)
7. [接口一览（可选阅读）](#七接口一览可选阅读)
8. [已知限制与注意事项](#八已知限制与注意事项)
9. [项目结构](#九项目结构)

---

## 一、项目简介

### 它是怎么工作的

1. 你在网页输入问题并点击“提问”。
2. 后端在本地 `qa.db` 知识库中检索最相关的 3 条内容（SQLite FTS5 全文检索）。
3. 检索到的内容会作为上下文，连同本次问题和当前页面携带的对话历史一起发送给 DeepSeek 模型。
4. 模型回答通过 SSE（Server-Sent Events）持续返回，网页逐段显示，同时展示本次命中的参考来源标题。

### 当前已经实现的功能

1. **网页提问与流式回答**：回答逐字/逐段显示，无需等待整段生成完毕。
2. **本地知识库检索**：使用 SQLite FTS5 临时索引；中文会拆成二元片段、英文数字按词匹配，用 `OR` 召回候选，再按关键词命中数量和 FTS 排序分数排序，每次取最相关的 3 条。
3. **显示参考来源**：命中知识时展示条目标题；未命中时显示“本地知识库中没有找到相关内容”的提示，模型仍会尝试基于常识回答。
4. **页面内对话历史**：回答结束后自动加入页面下方的“对话历史”，下一次提问会把历史问答一起发送给后端，支持连续追问。历史只保存在当前页面内存中，**刷新页面后清空**。
5. **网页新增知识条目**：通过“新增知识库条目”表单（标题 + 内容）调用 `POST /add` 写入 SQLite，新条目立即参与检索，无需重启服务。

### 当前没有实现的功能

知识条目的编辑、删除和列表管理页面；用户登录与权限；文档/PDF 上传；向量语义检索；对话历史的数据库持久化。本 README 不会描述这些不存在的功能。

---

## 二、在线体验与 Render 部署配置

### 1. 直接体验

浏览器打开：<https://local-ai-qa.onrender.com/>

在线版部署在 Render 免费层，请注意：

- **长时间无人访问后服务会休眠**：再次打开链接时需要等待冷启动，首次响应可能要等几十秒，属于免费层正常现象。
- **在线版数据不持久**：Render 免费实例的文件系统是临时的，重新部署或服务重启后，通过网页新增的知识不会保留；每次启动都会由 `init_db.py` 重新创建数据库并写入 3 条内置示例知识。
- 在线版同样需要在 Render 后台配置 `DEEPSEEK_API_KEY` 环境变量才能正常回答（配置方法见下文）。

### 2. Render 部署命令（自行部署或重新部署时填写）

仓库中**没有** `render.yaml` 等蓝图文件，部署配置在 Render 控制台新建 Web Service 时填写。连接 GitHub 仓库 <https://github.com/aisupeng/local-ai-qa> 后，使用以下配置：

**Build Command（构建命令）：**

```bash
uv sync --frozen && uv cache prune --ci
```

**Start Command（启动命令）：**

```bash
python init_db.py && gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 2 --timeout 120
```

**环境变量：**

在 Render 服务的 **Environment → Environment Variables** 中添加：

| 变量名 | 值 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 你自己的 DeepSeek API Key（`sk-` 开头） |

说明：

- Start Command 会先执行 `python init_db.py` 创建 `qa.db` 并写入 3 条示例知识，再用 gunicorn 启动 Flask 应用；`$PORT` 由 Render 自动注入，不要手动写死。
- 仓库中的 [Procfile](Procfile) 内容只有 gunicorn 启动行（不含初始化步骤）。如果 Render 尝试读取 Procfile，请以在控制台显式填写的上述 Start Command 为准。
- `.env` 文件已被 [.gitignore](.gitignore) 忽略，不会上传到 GitHub，因此 **Render 上必须通过环境变量配置 Key**，不能依赖 `.env` 文件。

---

## 三、本地运行步骤（零基础）

以下步骤以 **Windows + PowerShell** 为主。使用 Git Bash 时，把路径分隔符从 `.\.venv\Scripts\...` 换成 `./.venv/Scripts/...` 即可。

### 第 0 步：准备环境

1. **Python 3.14 或更高版本**：[pyproject.toml](pyproject.toml) 声明 `requires-python = ">=3.14"`，[.python-version](.python-version) 内容为 `3.14`。
   - 检查版本：

     ```powershell
     py --version
     ```

   - 如果提示找不到 `py`，可改用 `python --version`；都没有的话，到 Python 官网下载安装包，安装时勾选 **Add python.exe to PATH**。
   - 如果使用下面推荐的 uv 方式，uv 可以自动下载并管理所需的 Python 版本，不要求手动安装 3.14。
2. **DeepSeek API Key**：需要一个有效的 Key（配置方法见[第四节](#四env-配置说明)）。
3. **现代浏览器**：较新的 Edge、Chrome 等均可。

### 第 1 步：获取代码并进入正确的目录

方式一：从 GitHub 克隆（推荐）：

```powershell
git clone https://github.com/aisupeng/local-ai-qa.git
cd local-ai-qa
```

方式二：如果你正在使用本机的 `d:\work\day1\local-ai-qa` 工作区，真正的 Flask 项目在它的**嵌套子目录**中，需要再进入一层：

```powershell
cd local-ai-qa
```

请始终在**包含 `app.py` 的目录**中运行 Python 命令。程序使用相对路径连接 `qa.db`，在错误目录启动可能会新建一个空的 `qa.db`。

### 第 2 步：安装依赖

项目使用 [pyproject.toml](pyproject.toml) 和 [uv.lock](uv.lock) 管理依赖，**没有 `requirements.txt`**。依赖包括：Flask、Flask-CORS、gunicorn、OpenAI Python SDK、python-dotenv。

#### 方式 A：使用 uv（推荐，与 Render 构建方式一致）

如果还没有安装 uv，按官方文档安装：<https://docs.astral.sh/uv/getting-started/installation/>

也可以在已安装 Python 和 pip 的情况下尝试：

```powershell
py -m pip install uv
```

然后在项目目录执行：

```powershell
uv sync --frozen
```

该命令会严格按照 `uv.lock` 创建或同步 `.venv` 虚拟环境并安装全部依赖。完成后可检查：

```powershell
uv run python -c "import flask, flask_cors, openai, dotenv; print('依赖检查通过')"
```

#### 方式 B：使用 Python 自带的 venv 和 pip

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install "flask>=3.1.3" "flask-cors>=6.0.5" "gunicorn>=27.0.1" "openai>=3.76.1" "python-dotenv>=1.2.5"
```

说明：`gunicorn` 主要用于 Render/Linux 生产部署；Windows 本地运行使用下面的 `python app.py` 即可，不需要在 Windows 上启动 gunicorn。

> 当前工作区里已有的 `.venv` 是 uv 创建和管理的，其中可能没有 pip。遇到 `No module named pip` 时，请优先使用 uv 方式，或按方式 B 另建标准虚拟环境。

### 第 3 步：配置 `.env`

请先参照[第四节：`.env` 配置说明](#四env-配置说明)创建并填写 Key，然后再继续。

### 第 4 步：初始化数据库（仅首次需要）

- 如果项目目录中**已经存在 `qa.db`**（例如当前本机工作区）且数据可用，**可以跳过本步，不要删除现有数据库**。
- 如果是全新克隆、目录中还没有 `qa.db`，执行一次：

```powershell
uv run python init_db.py
```

不使用 uv 时：

```powershell
.\.venv\Scripts\python.exe init_db.py
```

成功时输出：

```text
qa.db 初始化完成，已插入 3 条知识
```

该脚本会创建 `knowledge` 表（如不存在）并插入 3 条内置示例知识。

> **不要重复运行 `init_db.py`**：它每次运行都会无条件执行 INSERT，不做重复检查。重复运行会导致相同示例条目被反复插入。它只适合在全新的空数据库上运行一次。

### 第 5 步：启动服务

使用 uv：

```powershell
uv run python app.py
```

或直接使用虚拟环境中的 Python：

```powershell
.\.venv\Scripts\python.exe app.py
```

启动成功后终端会显示类似：

```text
Running on http://127.0.0.1:5000
```

在浏览器打开：

```text
http://127.0.0.1:5000/
```

也可以尝试 <http://localhost:5000/>。

停止服务：在运行服务的终端按 `Ctrl + C`。

### 第 6 步：第一次使用

1. 在问题输入框中输入问题（或点击“试试”示例按钮）。
2. 点击“提问”，先看到参考来源，再看到逐段流出的回答。
3. 回答结束后，页面下方“对话历史”出现本轮问答；继续提问会自动携带历史。
4. 如需补充知识，在“新增知识条目”表单填写标题和内容并提交，看到“新增成功”后即可在后续提问中检索到。

---

## 四、`.env` 配置说明

### 1. 文件在哪里

在与 `app.py` **同一个目录**（项目根目录）中创建名为 `.env` 的文件。注意文件名就是 `.env`，不要保存成 `.env.txt`。

仓库提供了模板 [.env.example](.env.example)，可以复制后修改：

```powershell
Copy-Item .env.example .env
```

Git Bash：

```bash
cp .env.example .env
```

### 2. 文件内容

```env
DEEPSEEK_API_KEY=sk-在这里替换成你自己的DeepSeek密钥
```

规则：

- 等号两边不需要空格，密钥通常不需要加引号。
- `.env` 中只有 `DEEPSEEK_API_KEY` 会被程序读取。
- 密钥可在 DeepSeek 开放平台申请（入口以 DeepSeek 官网 <https://platform.deepseek.com/> 当时的指引为准），调用接口的地址是 `https://api.deepseek.com`。
- 当前本机工作区中已经存在 `.env`，如果其中的 Key 仍有效，可以直接使用，无需重新创建；但**不要把它的内容发给别人或提交到 Git**。

### 3. 安全提醒

- [.gitignore](.gitignore) 已经忽略 `.env`、`*.db`、`.venv/` 等文件，正常情况下它们不会被提交。
- 不要把真实 `.env` 内容、截图或 `qa.db` 公开发送到仓库、聊天群或工单。
- 修改 `.env` 后需要**重启 Flask 服务**才会生效。

### 4. 没有配置 Key 时会怎样

网站页面通常仍能正常打开，但点击“提问”后，回答区域会显示中文提示：“未配置 DeepSeek API Key。请在项目根目录的 .env 文件中填写 DEEPSEEK_API_KEY，保存后重启 Flask 服务。”补好 Key 并重启即可。

### 5. 在 Render 上配置

Render 不会读取你本地的 `.env`（它没有、也不应被提交）。请在 Render 控制台的服务环境变量中添加 `DEEPSEEK_API_KEY`，保存后 Render 会自动重新部署。

---

## 五、使用方法与 3 个示例问题

首页“试试”区域提供了三个快捷按钮，也可以手动输入以下与内置知识对应的问题：

1. `Vibe Coding 的核心循环是什么？`
2. `uv 为什么要求虚拟环境？`
3. `Flask 的 /ask 接口应该返回什么？`

正常情况下，前两个问题会分别优先命中“Vibe Coding 的核心循环”和“uv 为什么要求虚拟环境”两条知识；第三个问题对应第 3 条内置示例知识。

> **关于第 3 个问题的说明**：数据库中第 3 条示例知识的文字描述的是早期“`/ask` 返回 JSON，包含 `answer` 和 `sources` 两个字段”的接口形式；而当前代码中的 `/ask` 已经改为 SSE 流式响应，事件包括 `sources`、`delta`、`done`，异常时为 `error`。如果模型引用了这条旧知识，回答可能与当前代码的真实行为不完全一致。可以通过网页表单新增一条更正后的知识；本 README 不会自动修改数据库内容。

模型生成的具体文字可能略有不同，但参考来源标题可以帮助判断检索是否命中。

---

## 六、常见问题

- **提示 `No module named flask` 等依赖缺失**：没有使用正确的虚拟环境。请在项目目录执行 `uv sync --frozen`，并用 `uv run python app.py` 启动。
- **提示 `can't open file ... app.py`**：当前终端目录不对。先执行 `cd local-ai-qa`，确认当前目录能看到 `app.py`。
- **提问后提示“未配置 DeepSeek API Key”**：检查 `.env` 是否与 `app.py` 同目录、变量名是否拼写正确；保存后重启服务。Render 环境则检查控制台环境变量。
- **提问后提示“DeepSeek 响应超时”**：程序调用模型的超时时间为 60 秒。请稍后重试或缩短问题；若反复出现，检查网络能否访问 `https://api.deepseek.com`，以及 Key 对应的账户余额是否充足。
- **页面提示本地知识库没有找到相关内容**：这是正常的检索未命中提示。可以换几个关键词，或在页面上新增知识条目；模型仍会尝试基于常识回答。
- **5000 端口被占用**：关闭占用端口的旧程序，或在确认影响后修改 [app.py](app.py) 最后一行的 `port=5000`。
- **Render 链接第一次打开很慢**：免费层休眠后的冷启动，等待几十秒后刷新即可；长时间不用再次访问仍会休眠。
- **在 Render 上新增的知识不见了**：免费层文件系统不持久，重新部署或重启后数据重置，这是预期行为，详见下一节。

---

## 七、接口一览（可选阅读）

如果只使用网页，可以跳过本节。

### `GET /`

返回 [templates/index.html](templates/index.html) 单页界面。

### `POST /ask`

请求体 JSON：

```json
{
  "question": "你的问题",
  "history": [
    { "question": "上一轮问题", "answer": "上一轮完整回答" }
  ]
}
```

- `question` 为空时直接返回 HTTP 400 和中文错误信息；`history` 可省略或传空数组。
- 返回 `text/event-stream; charset=utf-8`，事件顺序通常为：
  1. `event: sources`：本次检索到的来源（未命中时附带 `notice` 提示）；
  2. 若干个 `event: delta`：回答片段，数据形如 `{"content": "..."}`；
  3. `event: done`：回答正常结束；
  4. 模型调用异常时发送 `event: error`，数据中包含中文或原始错误信息。

### `POST /add`

支持 JSON（`{"title": "知识标题", "content": "知识内容"}`），也支持普通表单提交。标题或内容为空时返回 HTTP 400；写入成功返回 HTTP 201，响应包含新条目的 `id`、`title`、`content`。

---

## 八、已知限制与注意事项

1. **Render 免费层会休眠**：长时间无访问后服务自动休眠，再次访问需要冷启动等待（可能几十秒），具体休眠策略以 Render 官方当前政策为准。
2. **在线版数据不持久化**：Render 免费实例没有持久磁盘（或本项目未挂载持久磁盘），重新部署、重启后 `qa.db` 及通过网页新增的知识会恢复为启动时 `init_db.py` 写入的 3 条示例。本地运行时 `qa.db` 是普通文件，会保留在你的电脑上，但它被 `.gitignore` 忽略，不会随 Git 仓库上传。
3. **需要联网和 API 额度**：依赖 DeepSeek 云模型，不是完全本地离线问答，API 调用可能产生费用。
4. **检索是关键词匹配，不是语义向量搜索**：使用 SQLite FTS5、中文字符拆分/二元片段和命中数量排序；错别字、同义词或完全不同的表达方式可能召回失败；每次问答固定取前 3 条结果。
5. **对话历史不持久化**：历史只保存在当前页面的 JavaScript 内存中，刷新、关闭标签页或打开新页面后清空；没有用户账号和多设备同步。
6. **知识管理能力有限**：目前只能新增，没有编辑、删除、搜索管理或查看全部条目的页面。
7. **不适合直接暴露到公网**：`/ask`、`/add` 没有登录认证，后端启用了宽松的 CORS，本地 `app.run(debug=True)` 是开发服务器。公网体验请使用配置了环境变量的 Render 部署，不要把本地 debug 服务直接暴露出去。
8. **初始化脚本可能产生重复数据**：`init_db.py` 不做幂等检查，重复运行会重复插入示例条目；项目没有数据库迁移工具。
9. **敏感信息为明文本地保存**：`.env` 中的 API Key 和 `qa.db` 都是明文文件，请勿分享；它们已被 `.gitignore` 忽略。
10. **可配置项较少**：除 `DEEPSEEK_API_KEY` 外，DeepSeek 地址（`https://api.deepseek.com`）、模型名（`deepseek-flash`）、`temperature=0.3`、检索条数（3）、本地端口（5000）等均写死在 [app.py](app.py) 中，没有独立配置页面。
11. **Python 版本要求较新**：需要 Python 3.14+；项目没有 `requirements.txt`，依赖版本以 [pyproject.toml](pyproject.toml) 和 [uv.lock](uv.lock) 为准。
12. **内置示例知识可能滞后于代码**：如第五节所述，第 3 条示例仍描述早期 JSON 接口，当前真实接口以 `app.py` 中的 SSE 实现为准。
13. **没有正式自动化测试套件**：仓库未附带需要额外安装的测试命令。

---

## 九、项目结构

```text
local-ai-qa/
├── app.py                       # Flask 后端：检索逻辑、/ask（SSE 流式）与 /add
├── init_db.py                   # 首次创建 qa.db 并插入 3 条示例知识
├── templates/
│   └── index.html               # 单页前端：提问、来源、流式回答、历史、新增表单
├── src/
│   └── local_ai_qa/
│       └── __init__.py          # uv 项目脚手架示例模块（仅打印文本，不是网站入口）
├── .env.example                 # 环境变量模板（复制为 .env 后填写 Key）
├── .gitignore                   # 忽略 .env、*.db、.venv 等
├── .python-version              # uv 使用的 Python 版本（3.14）
├── pyproject.toml               # 项目信息与依赖声明
├── uv.lock                      # uv 锁定的依赖版本
├── Procfile                     # Render/ Heroku 风格的 gunicorn 启动声明
├── README.md                    # 本文件
├── .env                         # 本地密钥文件（自行创建，不随 Git 提交）
└── qa.db                        # SQLite 数据库（init_db.py 生成，不随 Git 提交）
```

本地虚拟环境位于 `.venv/`（如已创建），同样不应复制或提交给别人。
