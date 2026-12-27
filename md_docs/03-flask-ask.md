# Flask 的 /ask 接口应该返回什么

## 早期约定

早期版本的 `/ask` 返回 JSON，包含 `answer` 和 `sources` 两个字段。`sources` 是本次检索到的本地条目，方便用户核对。

## 当前实现

当前项目的 `/ask` 已经改为 SSE 流式响应，返回 `text/event-stream`，事件依次为：

1. `sources`：本次检索到的知识来源；
2. 若干个 `delta`：流式回答片段；
3. `done`：回答正常结束；
4. 异常时发送 `error` 事件。
