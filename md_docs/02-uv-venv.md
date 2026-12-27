# uv 为什么要求虚拟环境

## 原因

uv 默认强制使用虚拟环境，是为了隔离项目依赖，避免不同项目的包版本互相冲突。

## 本项目常用命令

- `uv sync --frozen`：按照 `uv.lock` 创建或同步 `.venv` 并安装锁定版本的依赖。
- `uv run python init_db.py`：在项目虚拟环境中初始化数据库。
- `uv run python app.py`：在项目虚拟环境中启动 Flask 服务。
