# PR Code Review Agent

基于 LLM 的自动化 PR 代码审查 Agent，监听 GitHub Webhook 事件，自动获取 diff，调用 LLM 进行规范与安全审查，并将评论回写到 PR 中。

## 功能特性

- **Webhook 监听** — 接收 GitHub `pull_request` 事件（opened / synchronize）
- **签名验证** — HMAC-SHA256 Webhook 签名校验
- **静态规则扫描** — YAML 配置的正则规则，快速发现密钥泄露、SQL 注入等常见问题
- **LLM 审查** — 支持 OpenAI / Azure OpenAI 兼容接口，覆盖正确性、安全性、性能、可维护性
- **自动评论** — 审查结果以 Issue Comment 形式发布到 PR
- **异步处理** — Webhook 请求不阻塞，审查在后台执行

## 快速开始

### 前置条件

- Python 3.10+
- GitHub Personal Access Token（具有 `repo` 权限）
- LLM API Key（OpenAI / Azure OpenAI）

### 安装

```bash
# 克隆项目
git clone <repo-url> && cd pr-code-review-agent

# 安装依赖
pip install -r requirements.txt

# 复制环境变量模板并填写
cp .env.example .env
```

### 配置 `.env`

```ini
GITHUB_TOKEN=ghp_your_github_token
GITHUB_WEBHOOK_SECRET=your_webhook_secret
LLM_API_KEY=sk-your_openai_api_key
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o
```

### 启动服务

```bash
python app.py
```

服务默认监听 `0.0.0.0:8000`。

### 配置 GitHub Webhook

1. 进入仓库 Settings → Webhooks → Add webhook
2. **Payload URL**: `https://your-server:8000/webhook`
3. **Content type**: `application/json`
4. **Secret**: 与 `.env` 中 `GITHUB_WEBHOOK_SECRET` 一致
5. **Events**: 勾选 `Pull requests`
6. **Active**: 勾选

> 本地开发可使用 [ngrok](https://ngrok.com/) 暴露本地服务：`ngrok http 8000`

## 项目结构

```
pr-code-review-agent/
├── app.py                 # FastAPI 主服务，接收 Webhook
├── agent/
│   ├── __init__.py
│   ├── core.py            # 核心审查逻辑（长链推理 + 多 Agent 协作）
│   ├── github_client.py   # GitHub API 封装
│   ├── llm_client.py      # LLM 调用封装（支持 OpenAI/Azure）
│   └── rules.py           # 规则加载与匹配
├── config/
│   └── rules.yml          # 自定义审查规则（示例）
├── .env.example           # 环境变量模板
├── requirements.txt       # 依赖列表
└── README.md              # 部署说明
```

## 自定义规则

编辑 `config/rules.yml` 添加或修改规则。每条规则包含：

```yaml
- id: SEC001              # 规则唯一标识
  severity: CRITICAL       # CRITICAL / WARNING / INFO
  title: 检测硬编码密钥    # 规则标题
  description: ...         # 规则说明
  pattern: regex_pattern   # 匹配代码内容的正则
  file_pattern: \.py$      # 可选，限定文件名模式
  message: 提示消息        # 命中时的输出
```

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/webhook` | GitHub Webhook 接收端点 |
| GET  | `/health` | 健康检查 |

## 生产部署

- **任务队列**：建议将审查任务写入 Celery / Redis Queue，避免长时间阻塞
- **超时控制**：LLM 调用建议设置合理的超时和重试
- **速率限制**：注意 GitHub API 速率限制，建议为大型 PR 做增量 diff
- **Docker 部署**：提供 Dockerfile 可一键容器化部署

## License

MIT
