# 本地知识问答（local-ai-qa）

一个运行在网页上的小型 RAG 问答应用：知识条目保存在数据库中；提问时，程序先检索相关内容，再把这些内容作为上下文交给 DeepSeek 大模型，最后通过 SSE 流式输出把回答逐段显示在网页上。

当前版本支持两种数据库：

- **Turso 远程数据库（推荐用于 Render）**：数据保存在 Turso Cloud，Render 重启或重新部署后不会丢失。
- **本地 SQLite（默认回退方案）**：没有配置 Turso 环境变量时，使用项目目录下的 `qa.db`。

相关链接：

- 在线体验地址（Render 免费层）：<https://local-ai-qa.onrender.com/>
- 源代码仓库：<https://github.com/aisupeng/local-ai-qa>
- Turso 官方快速开始：<https://docs.turso.tech/quickstart>

> **分支说明**：本 README 按包含 Turso 改造的 `db` 分支整理。线上地址是否已经使用 Turso，取决于 Render 当前部署的分支/提交，以及是否在 Render 中配置了 Turso 环境变量。

> **它不是完全离线应用**：知识可以保存在 Turso 或本地 SQLite 中，但生成回答时需要联网调用 DeepSeek API，并使用有效的 API Key。

---

## 目录

1. [项目简介](#一项目简介)
2. [在线体验与 Render 部署配置](#二在线体验与-render-部署配置)
3. [本地运行步骤（零基础）](#三本地运行步骤零基础)
4. [Turso 远程数据库配置](#四turso-远程数据库配置)
5. [`.env` 配置说明](#五env-配置说明)
6. [使用方法与 3 个示例问题](#六使用方法与-3-个示例问题)
7. [常见问题](#七常见问题)
8. [接口一览（可选阅读）](#八接口一览可选阅读)
9. [已知限制与注意事项](#九已知限制与注意事项)
10. [项目结构](#十项目结构)

---

## 一、项目简介

### 它是怎么工作的

1. 你在网页输入问题并点击“提问”。
2. 后端从当前配置的主数据库（Turso 或本地 SQLite）读取知识条目，并检索最相关的 3 条内容。
3. 检索到的内容会作为上下文，连同本次问题和当前页面携带的对话历史一起发送给 DeepSeek 模型。
4. 模型回答通过 SSE（Server-Sent Events）持续返回，网页逐段显示，同时展示本次命中的参考来源标题。

### 检索是如何实现的

数据库中的知识表结构保持为：

```sql
knowledge(id INTEGER PRIMARY KEY, title TEXT, content TEXT)
```

由于 Turso 的 SQL over HTTP 接口不允许远程执行 `CREATE VIRTUAL TABLE ... USING fts5(...)`，当前检索流程是：

1. 通过统一连接函数从 Turso 或本地 SQLite 读取全部 `id/title/content`；
2. 在 Flask 进程内创建临时的内存 SQLite（`:memory:`）；
3. 在内存库中建立普通表和 FTS5 临时索引；
4. 沿用原来的中文二元片段、英文数字按词匹配、`OR` 召回、命中数量和 FTS 排序逻辑，每次取最相关的 3 条；
5. 查询结束后关闭内存连接。

内存 FTS 只用于本次检索，不会把临时虚表创建到 Turso 中。

### 当前已经实现的功能

1. **网页提问与流式回答**：回答逐字/逐段显示，无需等待整段生成完毕。
2. **Turso 远程持久化**：配置 `TURSO_DATABASE_URL` 和 `TURSO_AUTH_TOKEN` 后，初始化和网页新增的知识都写入 Turso。
3. **本地 SQLite 回退**：没有配置 Turso 时，自动使用项目目录下的 `qa.db`，方便离线开发。
4. **Markdown 知识库初始化**：`init_db.py` 递归扫描 [md_docs](md_docs) 中的 `.md` 文件，按标题、段落和长文本长度切分知识，并把来源文件名和章节写入标题。
5. **重复初始化跳过**：标题和内容完全相同的条目会自动跳过，Render 每次启动重复执行初始化命令也不会重复插入相同知识。
6. **中文关键词检索**：中文会拆成二元片段，英文数字按词匹配，用 `OR` 召回候选，再按关键词命中数量和 FTS 排序分数排序。
7. **显示参考来源**：命中知识时展示条目标题；未命中时显示“本地知识库中没有找到相关内容”的提示，模型仍会尝试基于常识回答。
8. **页面内对话历史**：回答结束后自动加入页面下方的“对话历史”，下一次提问会携带历史问答。历史只保存在当前页面内存中，**刷新页面后清空**。
9. **网页新增知识条目**：通过“新增知识库条目”表单调用 `POST /add` 写入当前主数据库，新条目立即参与检索，无需重启服务。

### 当前没有实现的功能

知识条目的编辑、删除和列表管理页面；用户登录与权限；文档/PDF 上传；向量语义检索；对话历史的数据库持久化；本地 `qa.db` 到 Turso 的自动迁移工具。本 README 不描述这些不存在的功能。

---

## 二、在线体验与 Render 部署配置

### 1. 直接体验

浏览器打开：<https://local-ai-qa.onrender.com/>

在线版部署在 Render 免费层，请注意：

- **长时间无人访问后服务会休眠**：再次打开链接时需要等待冷启动，首次响应可能要等几十秒，属于免费层正常现象。
- **配置 Turso 后知识数据可持久保存**：如果 Render 已部署包含 Turso 改造的代码，并正确配置 `TURSO_DATABASE_URL` 和 `TURSO_AUTH_TOKEN`，`init_db.py` 导入的 Markdown 知识和网页 `/add` 新增的知识都会保存在 Turso，Render 重启或重新部署后不会丢失。
- **未配置 Turso 时仍是临时本地库**：如果缺少任一 Turso 环境变量，程序会回退到 Render 实例本地的 `qa.db`；Render 免费实例文件系统可能在重启或重新部署后重置。
- 在线版需要配置 `DEEPSEEK_API_KEY` 才能正常调用模型回答。

### 2. Render 部署命令

仓库中**没有** `render.yaml` 等蓝图文件，部署配置在 Render 控制台新建 Web Service 时填写。连接 GitHub 仓库 <https://github.com/aisupeng/local-ai-qa> 后，使用以下配置：

**Build Command（构建命令）：**

```bash
uv sync --frozen && uv cache prune --ci
```

**Start Command（启动命令）：**

```bash
python init_db.py && gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 2 --timeout 120
```

`init_db.py` 现在是幂等的：它会确保 `knowledge` 表存在，扫描 `md_docs/` 并导入新的 Markdown 切分条目；完全相同的标题和内容会跳过。

### 3. Render 环境变量

在 Render 服务的 **Environment → Environment Variables** 中添加：

| 变量名 | 是否必填 | 值 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 必填 | 你自己的 DeepSeek API Key（通常以 `sk-` 开头） |
| `TURSO_DATABASE_URL` | 使用 Turso 时必填 | Turso 数据库的 `libsql://...` URL，数据库名为 `local-ai-qa` |
| `TURSO_AUTH_TOKEN` | 使用 Turso 时必填 | Turso 数据库访问 Token |

注意：

- `TURSO_DATABASE_URL` 和 `TURSO_AUTH_TOKEN` 必须**同时配置且非空**，程序才会启用 Turso；只配置其中一个会回退本地 SQLite。
- `$PORT` 由 Render 自动注入，不要手动写死。
- 仓库中的 [Procfile](Procfile) 只有 gunicorn 启动行，不含初始化步骤。如果 Render 读取 Procfile，请以控制台显式填写的上述 Start Command 为准。
- `.env` 已被 [.gitignore](.gitignore) 忽略，不会上传到 GitHub，因此 Render 上必须通过环境变量配置密钥。

### 4. 确认 Render 确实连接了 Turso

保存环境变量后，Render 会重新部署。打开部署日志，Start Command 中的初始化输出应类似：

```text
发现 3 个 .md 文件，切分出 7 条知识条目。
新插入 7 条，跳过重复 0 条。
数据库已更新：Turso 远程数据库（libsql://local-ai-qa-...）
```

如果最后一行显示的是“本地 SQLite”，请检查：

1. Render 部署的分支/提交是否包含当前 Turso 版本代码；
2. 两个 Turso 变量是否都已添加；
3. 变量值前后是否有多余空格、引号或换行；
4. 修改环境变量后是否触发了重新部署。

如果 Render 当前自动部署的是 `main` 分支，而 Turso 改造还只在本地或远端的 `db` 分支，需要先推送 `db` 分支，再把 Render 的 **Branch** 改为 `db`；或者先把 `db` 合并到 `main` 后再部署。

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
2. **DeepSeek API Key**：需要一个有效的 Key，配置方法见[第五节](#五env-配置说明)。
3. **Turso 配置（可选）**：如果希望本地开发也连接远程持久化数据库，按[第四节](#四turso-远程数据库配置)创建 Turso 数据库并配置环境变量；如果只想使用本地 `qa.db`，可以跳过 Turso。
4. **现代浏览器**：较新的 Edge、Chrome 等均可。

### 第 1 步：获取代码并进入正确的目录

方式一：从 GitHub 克隆：

```powershell
git clone https://github.com/aisupeng/local-ai-qa.git
cd local-ai-qa
```

方式二：如果你正在使用本机的 `d:\work\day1\local-ai-qa` 工作区，真正的 Flask 项目在它的嵌套子目录中，需要再进入一层：

```powershell
cd local-ai-qa
```

请在**包含 `app.py`、`init_db.py` 和 `md_docs/` 的目录**中运行初始化命令。虽然 `app.py` 会按自身文件位置查找 `.env` 和 `qa.db`，但 `init_db.py` 默认扫描当前终端目录下的 `md_docs/`，所以仍建议先 `cd` 到项目根目录。

### 第 2 步：安装依赖

项目使用 [pyproject.toml](pyproject.toml) 和 [uv.lock](uv.lock) 管理依赖，**没有 `requirements.txt`**。依赖包括：Flask、Flask-CORS、gunicorn、OpenAI Python SDK、python-dotenv 和 `turso-serverless`。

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
uv run python -c "import flask, flask_cors, openai, dotenv, turso_serverless; print('依赖检查通过')"
```

#### 方式 B：使用 Python 自带的 venv 和 pip

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install "flask>=3.1.3" "flask-cors>=6.0.5" "gunicorn>=27.0.1" "openai>=3.76.1" "python-dotenv>=1.2.5" "turso-serverless>=0.1.0"
```

说明：`gunicorn` 主要用于 Render/Linux 生产部署；Windows 本地运行使用下面的 `python app.py` 即可，不需要在 Windows 上启动 gunicorn。

> 当前工作区里已有的 `.venv` 是 uv 创建和管理的，其中可能没有 pip。遇到 `No module named pip` 时，请优先使用 uv 方式，或按方式 B 另建标准虚拟环境。

### 第 3 步：配置环境变量

请先参照[第四节：Turso 配置](#四turso-远程数据库配置)和[第五节：`.env` 配置说明](#五env-配置说明)创建 `.env`，然后继续。

- 配置了完整 Turso 变量：初始化和网站写入 Turso。
- 不配置 Turso 变量：初始化和网站写入本地 `qa.db`。

### 第 4 步：初始化知识库

在项目根目录执行：

```powershell
uv run python init_db.py
```

不使用 uv 时：

```powershell
.\.venv\Scripts\python.exe init_db.py
```

不带参数时，脚本默认递归扫描 `md_docs/`。当前仓库包含 3 个 Markdown 文件，正常输出类似：

```text
扫描文件夹：D:\...\local-ai-qa\md_docs
发现 3 个 .md 文件，切分出 7 条知识条目。
新插入 7 条，跳过重复 0 条。
文件清单：
  - 01-vibe-coding.md
  - 02-uv-venv.md
  - 03-flask-ask.md
数据库已更新：Turso 远程数据库（libsql://local-ai-qa-...）
```

如果没有配置 Turso，最后一行会显示本地 `qa.db` 的绝对路径。

再次运行同一命令时，完全相同的 `(title, content)` 会跳过，例如：

```text
新插入 0 条，跳过重复 7 条。
```

也可以导入其他 Markdown 文件夹：

```powershell
uv run python init_db.py D:\notes\knowledge
```

注意：当前去重依据是**标题和内容完全相同**。如果修改了已有 Markdown 的正文或标题，重新运行会把修改后的切片作为新条目插入，旧条目不会自动更新或删除。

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

## 四、Turso 远程数据库配置

### 1. 为什么需要 Turso

Render 免费 Web Service 的本地文件系统不是可靠的持久磁盘。只使用本地 `qa.db` 时，Render 重新部署、重启或实例迁移后，通过网页新增的知识可能丢失。

Turso 是兼容 SQLite 使用方式的云数据库。把知识表放到 Turso 后，Render 和本地开发可以连接同一个远程数据库，知识数据独立于 Render 实例生命周期保存。

### 2. 创建名为 `local-ai-qa` 的数据库

最简单的方式是使用 Turso 网页控制台：

1. 打开 <https://turso.tech/> 并注册/登录。
2. 进入 Turso Cloud 控制台，选择创建数据库（Create Database）。
3. 数据库名填写：`local-ai-qa`。
4. 按控制台引导选择区域并创建。
5. 进入数据库详情页，复制数据库 URL（Database URL），形式类似：

   ```text
   libsql://local-ai-qa-<your-org>.aws-<region>.turso.io
   ```

6. 在数据库的 Tokens/API Tokens 页面创建一个访问 Token，并立即复制保存。Token 通常只完整显示一次。

如果使用 macOS、Linux 或 WSL，也可以使用 Turso CLI：

```bash
turso auth signup     # 第一次使用；已有账号用 turso auth login
turso db create local-ai-qa
turso db show local-ai-qa --url
turso db tokens create local-ai-qa
```

Windows 原生环境更推荐使用网页控制台；Turso CLI 的官方快速开始中 Windows 方式主要对应 WSL。

### 3. 配置项目环境变量

在项目根目录的 `.env` 中加入：

```env
TURSO_DATABASE_URL=libsql://local-ai-qa-<your-org>.aws-<region>.turso.io
TURSO_AUTH_TOKEN=<粘贴你创建的 Token>
```

然后运行：

```powershell
uv run python init_db.py
```

看到最后一行是“数据库已更新：Turso 远程数据库”，说明初始化脚本已经成功连接并写入 Turso。

### 4. 程序如何选择数据库

[app.py](app.py) 和 [init_db.py](init_db.py) 都使用同一判断：

```python
TURSO_URL = os.getenv("TURSO_DATABASE_URL", "").strip()
TURSO_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "").strip()
USE_TURSO = bool(TURSO_URL and TURSO_TOKEN)
```

因此：

- 两个变量都非空：使用 Turso；
- 两个变量都未配置：使用本地 `qa.db`；
- 只配置一个：也会回退本地 `qa.db`，请检查变量名和值。

`USE_TURSO` 在进程启动时读取，修改 `.env` 或 Render 环境变量后需要重启服务/重新部署。

### 5. 从本地 `qa.db` 迁移数据的注意事项

配置 Turso 后，`init_db.py` 只会把 `md_docs/` 中的 Markdown 内容导入 Turso，**不会自动读取并迁移现有 `qa.db` 中通过网页手动新增的数据**。

如果你之前在本地 `qa.db` 中保存过手动知识，需要另行做一次性迁移。迁移前请先备份 `qa.db`，并按 `(title, content)` 去重，避免把测试数据或重复数据写入 Turso。当前仓库没有提供自动迁移脚本。

### 6. Turso 使用安全

- `TURSO_AUTH_TOKEN` 是数据库访问凭证，不要提交到 Git、不要发到聊天群或工单。
- [.gitignore](.gitignore) 已忽略 `.env`，但不会自动保护你手动分享出去的 Token。
- 如果 Token 泄露，应立即在 Turso 控制台吊销并重新生成。
- Turso 的免费额度、数据库数量、存储容量和流量限制以 Turso 官方当时的价格/限额说明为准。

---

## 五、`.env` 配置说明

### 1. 文件在哪里

在与 `app.py`、`init_db.py` **同一个目录**（项目根目录）中创建名为 `.env` 的文件。注意文件名就是 `.env`，不要保存成 `.env.txt`。

仓库提供了模板 [.env.example](.env.example)，可以复制后修改：

```powershell
Copy-Item .env.example .env
```

Git Bash：

```bash
cp .env.example .env
```

### 2. 完整文件内容

本地仅使用 SQLite 时，至少需要：

```env
DEEPSEEK_API_KEY=sk-在这里替换成你自己的DeepSeek密钥
```

使用 Turso 时，完整示例为：

```env
DEEPSEEK_API_KEY=sk-在这里替换成你自己的DeepSeek密钥
TURSO_DATABASE_URL=libsql://local-ai-qa-<your-org>.aws-<region>.turso.io
TURSO_AUTH_TOKEN=你的Turso Token
```

规则：

- 等号两边不需要空格；值通常不需要加引号。
- `DEEPSEEK_API_KEY` 用于调用 DeepSeek。
- `TURSO_DATABASE_URL` 和 `TURSO_AUTH_TOKEN` 是可选的 Turso 配置，但要启用远程库就必须同时填写。
- DeepSeek Key 可在 DeepSeek 开放平台申请（入口以 <https://platform.deepseek.com/> 当时的指引为准），接口地址是 `https://api.deepseek.com`。
- 当前本机工作区中可能已经存在 `.env`，如果其中的 Key 和 Turso 配置仍有效，可以直接使用；但**不要把它的内容发给别人或提交到 Git**。

### 3. 安全提醒

- [.gitignore](.gitignore) 已经忽略 `.env`、`*.db`、`.venv/` 等文件，正常情况下它们不会被提交。
- 不要把真实 `.env` 内容、截图、Turso Token 或 `qa.db` 公开发送到仓库、聊天群或工单。
- 修改 `.env` 后需要**重启 Flask 服务**才会生效。

### 4. 没有配置 DeepSeek Key 时会怎样

网站页面通常仍能正常打开，但点击“提问”后，回答区域会显示中文提示：“未配置 DeepSeek API Key。请在项目根目录的 .env 文件中填写 DEEPSEEK_API_KEY，保存后重启 Flask 服务。”补好 Key 并重启即可。

### 5. 在 Render 上配置

Render 不会读取你本地的 `.env`（它没有、也不应被提交）。请在 Render 控制台的服务环境变量中添加：

- `DEEPSEEK_API_KEY`
- `TURSO_DATABASE_URL`
- `TURSO_AUTH_TOKEN`（使用 Turso 时）

保存后 Render 会自动重新部署。

---

## 六、使用方法与 3 个示例问题

首页“试试”区域提供了三个快捷按钮，也可以手动输入以下问题。以下来源标题已按当前 `md_docs/` 切分结果核对：

1. `Vibe Coding 的核心循环是什么？`
   - 主要来源：`01-vibe-coding - 核心循环（1/2）`
   - 还可能命中：`01-vibe-coding - 实践要点（2/2）`

2. `uv 为什么要求虚拟环境？`
   - 主要来源：`02-uv-venv - 原因（1/2）`
   - 还可能命中：`02-uv-venv - 本项目常用命令（2/2）`

3. `Flask 的 /ask 接口应该返回什么？`
   - 可能命中：`03-flask-ask - 当前实现（2/3）`、`03-flask-ask - 早期约定（1/3）` 和 `03-flask-ask - 当前实现（3/3）`

第三个主题的 Markdown 同时保留了“早期 JSON 约定”和“当前 SSE 实现”。当前真实接口以 [app.py](app.py) 中的 SSE 代码为准，事件包括 `sources`、`delta`、`done`，异常时为 `error`。

模型生成的具体文字可能略有不同，但参考来源标题可以帮助判断检索是否命中。

---

## 七、常见问题

- **提示 `No module named flask`、`No module named turso_serverless` 等依赖缺失**：没有使用正确的虚拟环境或依赖尚未同步。请在项目目录执行 `uv sync --frozen`，并用 `uv run python app.py` 启动。
- **提示 `can't open file ... app.py` 或初始化时找不到 `md_docs`**：当前终端目录不对。先进入包含 `app.py`、`init_db.py` 和 `md_docs/` 的项目目录，再执行命令。
- **运行后仍然写入本地 `qa.db`，没有连接 Turso**：检查 `.env` 是否与 `app.py` 同目录；确认 `TURSO_DATABASE_URL` 和 `TURSO_AUTH_TOKEN` 都已填写且非空；修改后重启服务。可运行 `uv run python init_db.py`，通过最后一行的数据库目标确认当前模式。
- **Turso 连接或鉴权失败**：检查 URL 是否为 Turso 控制台复制的 `libsql://...` 地址，Token 是否完整、未过期或已被吊销；值前后不要误留空格。
- **出现 `SQL not allowed statement: CREATE VIRTUAL TABLE`**：当前版本只会在进程内的 `:memory:` SQLite 中创建 FTS5，不会向 Turso 创建虚表。如果 Render 出现该错误，请确认部署的是包含本次检索改造的最新代码，并重新执行 `uv sync --frozen`。
- **提问后提示“未配置 DeepSeek API Key”**：检查 `.env` 中变量名是否拼写正确；保存后重启服务。Render 环境则检查控制台环境变量。
- **提问后提示“DeepSeek 响应超时”**：程序调用模型的超时时间为 60 秒。请稍后重试或缩短问题；若反复出现，检查网络能否访问 `https://api.deepseek.com`，以及 Key 对应的账户余额是否充足。
- **页面提示本地知识库没有找到相关内容**：这是正常的检索未命中提示。可以换几个关键词，或在页面上新增知识条目；模型仍会尝试基于常识回答。
- **5000 端口被占用**：关闭占用端口的旧程序，或在确认影响后修改 [app.py](app.py) 最后一行的 `port=5000`。
- **Render 链接第一次打开很慢**：免费层休眠后的冷启动，等待几十秒后刷新即可；长时间不用再次访问仍会休眠。
- **在 Render 上新增的知识不见了**：先确认 Render 部署的是 Turso 版本代码，并且两个 Turso 环境变量都已配置。若程序回退到实例本地 `qa.db`，重启或重新部署后数据可能重置。
- **本地 `qa.db` 里的旧手动知识没有出现在 Turso**：当前初始化只导入 `md_docs/`，不会自动迁移 `qa.db`。需要按[第四节说明](#5-从本地-qadb-迁移数据的注意事项)另行迁移。

---

## 八、接口一览（可选阅读）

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

配置 Turso 时，该接口写入 Turso；未配置时写入本地 `qa.db`。

---

## 九、已知限制与注意事项

1. **Render 免费层会休眠**：长时间无访问后服务自动休眠，再次访问需要冷启动等待（可能几十秒），具体休眠策略以 Render 官方当前政策为准。
2. **持久化依赖 Turso 配置**：只有部署了 Turso 版本代码并配置完整的 Turso 环境变量，知识数据才独立于 Render 实例保存；否则仍回退到临时的本地 SQLite。Turso 本身的可用性、额度和限制以 Turso 官方服务为准。
3. **不会自动迁移旧 `qa.db`**：`init_db.py` 导入的是 `md_docs/` 中的 Markdown，不是现有 `qa.db` 的全部历史数据。
4. **Markdown 导入不是增量更新**：脚本会跳过标题和内容完全相同的条目，但修改 Markdown 后重新导入可能产生新版本条目；旧条目不会自动更新或删除。
5. **检索是关键词匹配，不是语义向量搜索**：使用 SQLite FTS5、中文字符拆分/二元片段和命中数量排序；错别字、同义词或完全不同的表达方式可能召回失败；每次问答固定取前 3 条结果。
6. **每次检索会读取知识全表并构建内存 FTS**：当前数据量较小时实现简单且足够快；如果知识量变得很大，全表传输和内存建索引的开销会增加，届时需要考虑数据库原生全文索引或其他检索方案。
7. **需要联网和 API 额度**：依赖 DeepSeek 云模型，不是完全本地离线问答，API 调用可能产生费用。
8. **对话历史不持久化**：历史只保存在当前页面的 JavaScript 内存中，刷新、关闭标签页或打开新页面后清空；没有用户账号和多设备同步。
9. **知识管理能力有限**：目前只能新增，没有编辑、删除、搜索管理或查看全部条目的页面。
10. **不适合直接暴露到公网而不加保护**：`/ask`、`/add` 没有登录认证，后端启用了宽松的 CORS，本地 `app.run(debug=True)` 是开发服务器。公网体验请使用配置了环境变量的 Render 部署，不要把本地 debug 服务直接暴露出去。
11. **敏感信息为明文保存**：`.env` 中的 DeepSeek Key、Turso Token 以及本地 `qa.db` 都是明文文件，请勿分享；它们已被 `.gitignore` 忽略。
12. **可配置项较少**：除环境变量外，DeepSeek 地址（`https://api.deepseek.com`）、模型名（`deepseek-flash`）、`temperature=0.3`、检索条数（3）、本地端口（5000）等均写死在 [app.py](app.py) 中，没有独立配置页面。
13. **Python 版本要求较新**：需要 Python 3.14+；项目没有 `requirements.txt`，依赖版本以 [pyproject.toml](pyproject.toml) 和 [uv.lock](uv.lock) 为准。
14. **没有正式自动化测试套件**：仓库未附带需要额外安装的测试命令。

---

## 十、项目结构

```text
local-ai-qa/
├── app.py                       # Flask 后端：数据库连接、检索、/ask（SSE）与 /add
├── init_db.py                   # 扫描 md_docs，切分并幂等导入 Turso 或本地 SQLite
├── md_docs/                     # Markdown 知识源（init_db.py 默认递归扫描）
│   ├── 01-vibe-coding.md
│   ├── 02-uv-venv.md
│   └── 03-flask-ask.md
├── templates/
│   └── index.html               # 单页前端：提问、来源、流式回答、历史、新增表单
├── src/
│   └── local_ai_qa/
│       └── __init__.py          # uv 项目脚手架示例模块（仅打印文本，不是网站入口）
├── .env.example                 # 环境变量模板（DeepSeek + Turso）
├── .gitignore                   # 忽略 .env、*.db、.venv 等
├── .python-version              # uv 使用的 Python 版本（3.14）
├── pyproject.toml               # 项目信息与依赖声明
├── uv.lock                      # uv 锁定的依赖版本
├── Procfile                     # Render/Heroku 风格的 gunicorn 启动声明
├── README.md                    # 本文件
├── .env                         # 本地密钥文件（自行创建，不随 Git 提交）
└── qa.db                        # 本地 SQLite（未配置 Turso 时使用，不随 Git 提交）
```

本地虚拟环境位于 `.venv/`（如已创建），同样不应复制或提交给别人。
