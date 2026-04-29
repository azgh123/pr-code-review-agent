# PR Code Review Agent — 使用指南

## 目录

1. [环境准备](#1-环境准备)
2. [获取 GitHub Token](#2-获取-github-token)
3. [获取 LLM API Key](#3-获取-llm-api-key)
4. [配置与启动](#4-配置与启动)
5. [内网穿透（本地开发）](#5-内网穿透本地开发)
6. [配置 GitHub Webhook](#6-配置-github-webhook)
7. [提交 PR 触发审查](#7-提交-pr-触发审查)
8. [自定义审查规则](#8-自定义审查规则)
9. [切换到 Azure OpenAI](#9-切换到-azure-openai)
10. [生产部署](#10-生产部署)
11. [故障排查](#11-故障排查)

---

## 1. 环境准备

### 系统要求

| 项目 | 要求 |
|------|------|
| Python | 3.10 或更高版本 |
| 操作系统 | Windows / macOS / Linux |
| 网络 | 能访问 github.com 和 LLM API |

### 验证 Python 版本

```bash
python --version
# 输出示例: Python 3.12.0
```

### 安装项目依赖

```bash
# 进入项目目录
cd pr-code-review-agent

# 安装依赖
pip install -r requirements.txt
```

> 建议使用虚拟环境：
> ```bash
> python -m venv venv
> # Windows
> venv\Scripts\activate
> # macOS / Linux
> source venv/bin/activate
> pip install -r requirements.txt
> ```

---

## 2. 获取 GitHub Token

Agent 需要 GitHub Token 来读取 PR diff 和发布评论。

### 创建步骤

1. 登录 GitHub，点击右上角头像 → **Settings**
2. 左侧导航点击 **Developer settings** → **Personal access tokens** → **Tokens (classic)**
3. 点击 **Generate new token** → **Generate new token (classic)**
4. 填写以下信息：

   | 字段 | 值 |
   |------|-----|
   | Note | `PR Code Review Agent` |
   | Expiration | 按需选择（建议 90 天） |
   | Scopes | 勾选 `repo`（Full control） |

   > 如果仓库属于组织（Organization），可能需要组织管理员审批。

5. 点击 **Generate token**
6. **立即复制 Token**（页面刷新后将不再显示）

### 验证 Token

```bash
# 替换为你的 Token
curl -H "Authorization: Bearer ghp_xxxxxxxxxxxx" \
     https://api.github.com/user
```

如果返回 JSON 中包含你的用户名，说明 Token 有效。

---

## 3. 获取 LLM API Key

### 选项 A：OpenAI

1. 访问 https://platform.openai.com/api-keys
2. 点击 **Create new secret key**
3. 复制生成的 `sk-...` 密钥
4. 推荐模型：`gpt-4o`（平衡效果与成本）或 `gpt-4o-mini`（低成本）

### 选项 B：兼容 OpenAI 接口的国内服务

如果无法直接访问 OpenAI，可使用兼容服务（如 DeepSeek、通义千问等）：

```ini
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
LLM_API_KEY=sk-xxxxxxxx
```

> 只要 API 格式与 OpenAI 兼容，`LLMClient` 即可正常工作。

---

## 4. 配置与启动

### 创建 `.env` 文件

```bash
cp .env.example .env
```

用编辑器打开 `.env`，填写真实信息：

```ini
# GitHub
GITHUB_TOKEN=ghp_your_github_personal_access_token
GITHUB_WEBHOOK_SECRET=your_webhook_secret_for_verification

# LLM
LLM_API_KEY=sk-your_api_key_here
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o

# 应用
HOST=0.0.0.0
PORT=8000
```

> `GITHUB_WEBHOOK_SECRET` 是一个你自己定的密码，用来验证 Webhook 来源，后面配置 GitHub 时需要填同一个值。

### 启动服务

```bash
python app.py
```

看到如下输出说明启动成功：

```
INFO:     Started server process [12345]
INFO:     Waiting for application startup.
INFO:     PR Code Review Agent 正在初始化 ...
INFO:     Agent 初始化完成
INFO:     Uvicorn running on http://0.0.0.0:8000
```

### 验证服务运行

新开一个终端：

```bash
curl http://localhost:8000/health
# 返回: {"status":"ok"}
```

---

## 5. 内网穿透（本地开发）

GitHub 需要能访问到你的服务。本地开发推荐使用 **ngrok**。

### 安装 ngrok

- **Windows**: 下载 https://ngrok.com/download
- **macOS**: `brew install ngrok`
- **Linux**: `snap install ngrok` 或下载二进制

### 启动隧道

```bash
ngrok http 8000
```

输出示例：

```
Forwarding  https://abc123.ngrok.io -> http://localhost:8000
```

记下 `https://abc123.ngrok.io` 这个地址，下一步配置 Webhook 时要用。

> ngrok 免费版每次启动 URL 会变，生产环境请使用固定域名或部署到云服务器。

---

## 6. 配置 GitHub Webhook

### 分步操作

1. 打开你要审查的 GitHub 仓库
2. 点击 **Settings** → **Webhooks** → **Add webhook**
3. 填写以下字段：

   | 字段 | 值 |
   |------|-----|
   | **Payload URL** | `https://abc123.ngrok.io/webhook`（替换为你的 ngrok 地址） |
   | **Content type** | `application/json` |
   | **Secret** | 与 `.env` 中的 `GITHUB_WEBHOOK_SECRET` 保持一致 |
   | **Which events?** | 选择 **Let me select individual events**，勾选 **Pull requests** |
   | **Active** | 勾选 |

4. 点击 **Add webhook**

### 验证 Webhook 配置

添加成功后，GitHub 会发送一个 `ping` 事件到你的服务。观察服务端日志：

```
收到 ping 事件，配置正确
```

在 Webhook 设置页面，绿色勾号 `✔` 表示连接成功，红色 `✘` 表示配置有误。

---

## 7. 提交 PR 触发审查

### 测试流程

1. 在配置了 Webhook 的仓库中创建一个新的 Pull Request
2. Webhook 触发后，服务端日志会显示：

   ```
   收到审查请求: owner/repo #1 (action=opened)
   开始审查 owner/repo #1 (PR 标题)
   正在调用 LLM (model=gpt-4o) 进行代码审查 ...
   Token 用量: prompt=1234 completion=567 total=1801
   审查完成: rule_hits=2, llm_output_len=3421, has_issues=True
   评论已发布到 owner/repo #1
   ```

3. 打开 PR 页面，在底部评论区可以看到 Agent 自动发布的审查报告

### 审查报告示例

![审查报告在 PR 中的样子]

```
## 🔍 PR 代码审查报告

## 📋 静态规则命中

- **[CRITICAL]** 检测硬编码密钥/密码  —  `config.py`
  _检测到疑似硬编码凭据，请使用环境变量或密钥管理服务。_ (匹配行: `API_KEY = "sk-1234567890abcdef"`)

---

## 🤖 LLM 审查结果

### CRITICAL
- **文件**: `app.py:42` — 使用了 eval() 执行用户输入，存在严重安全风险
  **建议**: 使用 ast.literal_eval() 替代

### WARNING
- **文件**: `utils.py:88` — 函数体超过 80 行，建议拆分为小函数
...
```

### 触发时机

| 操作 | 是否触发审查 |
|------|------------|
| 创建新 PR (opened) | ✅ |
| 推送新 commit 到 PR (synchronize) | ✅ |
| 关闭 PR | ❌ |
| 合入 PR | ❌ |
| 编辑 PR 标题/描述 | ❌ |

---

## 8. 自定义审查规则

### 规则文件位置

`config/rules.yml`

### 规则结构

```yaml
rules:
  - id: RULE001               # 唯一 ID，必填
    severity: CRITICAL         # CRITICAL / WARNING / INFO，必填
    title: 规则标题            # 必填
    description: 规则描述       # 备选
    pattern: regex_pattern     # 正则匹配代码行，必填
    file_pattern: \.py$        # 可选，限制文件类型
    message: 命中时提示消息    # 必填
```

### 编写技巧

**检查 Python 中使用了 `assert`：**

```yaml
- id: STY003
  severity: WARNING
  title: assert 用于测试而非业务逻辑
  description: assert 语句在 `python -O` 下会被跳过，不应作为业务校验
  pattern: \bassert\s+
  file_pattern: \.py$
  message: 建议使用 if + raise 替代 assert 做业务校验
```

**检查 JavaScript 中的 `console.log` 残留：**

```yaml
- id: STY004
  severity: INFO
  title: console.log 调试残留
  pattern: console\.log\(
  file_pattern: \.(js|ts|jsx|tsx)$
  message: 请移除调试用的 console.log
```

**检查硬编码 IP 地址：**

```yaml
- id: SEC004
  severity: WARNING
  title: 硬编码 IP 地址
  pattern: \b(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b
  message: 检测到硬编码 IP 地址，建议提取到配置文件中
```

### 重新加载规则

修改 `rules.yml` 后**重启服务**即可生效：

```bash
# 按 Ctrl+C 停止服务，然后重新启动
python app.py
```

---

## 9. 切换到 Azure OpenAI

### 前提条件

- 已开通 Azure OpenAI 服务
- 已完成模型部署（如 gpt-4o）

### 修改 `.env`

```ini
# 注释或删除之前的 OpenAI 配置
# LLM_BASE_URL=https://api.openai.com/v1

# 启用 Azure 配置
LLM_API_KEY=your-azure-api-key
LLM_BASE_URL=https://your-resource.openai.azure.com
LLM_API_VERSION=2024-08-01-preview
AZURE_DEPLOYMENT_NAME=your-gpt4-deployment-name
```

> `AZURE_DEPLOYMENT_NAME` 是你在 Azure OpenAI Studio 中部署时填写的部署名称，不是模型名。

### 验证

启动服务后，Azure 模式的日志会显示：

```
使用自定义 prompt 调用 LLM (model=your-gpt4-deployment-name)
```

---

## 10. 生产部署

### 方案一：直接部署到云服务器

```bash
# 以 Ubuntu 为例
sudo apt update && sudo apt install python3-pip nginx -y

git clone <repo-url> /opt/pr-code-review-agent
cd /opt/pr-code-review-agent
pip install -r requirements.txt

# 使用 systemd 管理进程
sudo tee /etc/systemd/system/pr-reviewer.service << 'EOF'
[Unit]
Description=PR Code Review Agent
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/pr-code-review-agent
ExecStart=/usr/bin/python3 /opt/pr-code-review-agent/app.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now pr-reviewer.service
```

配置 Nginx 反向代理 + SSL（推荐使用 certbot 自动申请证书）。

### 方案二：Docker 部署（推荐）

在项目根目录创建 `Dockerfile`：

```dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -r requirements.txt

EXPOSE 8000
CMD ["python", "app.py"]
```

构建并运行：

```bash
docker build -t pr-review-agent .
docker run -d \
  --name pr-reviewer \
  --restart always \
  -p 8000:8000 \
  --env-file .env \
  pr-review-agent
```

### 生产注意事项

| 关注点 | 建议 |
|--------|------|
| **任务队列** | 大型 PR 的 LLM 审查耗时较长，建议引入 Celery / Redis Queue 做异步任务，避免 Webhook 超时 |
| **LLM 超时** | 默认 OpenAI 调用可能在 30s+，建议设置 `httpx.Timeout(120.0)` |
| **GitHub 限流** | 免费 GitHub Token 每小时 5000 次请求，大型仓库注意用量 |
| **日志** | 配置日志轮转，避免磁盘写满 |
| **监控** | 添加 `/health` 端点的外部监控（如 UptimeRobot） |

---

## 11. 故障排查

### 问题：Webhook 返回 401

```
症状: GitHub Webhook 页面显示红色 ✘，服务端日志 "签名验证失败"
原因: WEBHOOK_SECRET 不匹配
解决:
  1. 检查 .env 中的 GITHUB_WEBHOOK_SECRET
  2. 检查 GitHub Webhook 设置页面的 Secret 字段
  3. 确保两端完全一致（包括大小写和特殊字符）
```

### 问题：评论未发布

```
症状: 日志显示 "评论已发布"，但 PR 中看不到
原因:
  - Token 没有 repo 权限
  - Token 过期
  - Token 对私有仓库无访问权限
解决:
  1. 重新生成 Token 并勾选 repo 权限
  2. 如果审查私有仓库，Token 所属账号需要有仓库访问权限
```

### 问题：LLM 审查为空

```
症状: 审查报告中 LLM 部分为空
原因:
  - LLM_API_KEY 无效
  - LLM_BASE_URL 配置错误
  - 网络无法访问 LLM API
解决:
  1. 用 curl 测试 LLM API 连通性
  2. 检查代理/防火墙设置
  3. 查看服务端完整日志获取错误详情
```

### 问题：ngrok 连接不稳定

```
症状: Webhook 偶发超时
原因: ngrok 免费版有限速和连接限制
解决:
  1. 减少同时触发的 PR 数量
  2. 升级 ngrok 付费版
  3. 使用 frp 或 Cloudflare Tunnel 替代
```

### 日志查看

```bash
# 前端启动时日志会直接打印到终端
# 如需保存到文件，可以重定向输出
python app.py > app.log 2>&1 &

# 实时查看日志
tail -f app.log
```

---

## 常见问题 FAQ

**Q：Agent 能审查私有仓库吗？**

可以。GitHub Token 需要有对应私有仓库的访问权限，Token 创建时勾选 `repo`（Full control）即可。

**Q：审查一个 PR 大概需要多长时间？**

- 小 PR（< 100 行 diff）：约 5-15 秒（规则扫描几乎瞬时，主要是 LLM 调用时间）
- 大 PR（> 1000 行 diff）：约 30-60 秒

**Q：每次 PR 更新都会触发审查，会不会重复评论？**

目前每次 synchronize 事件都会发布新的评论。如果需要去重，可以扩展 `core.py` — 在发布前检查是否已有该 Agent 的评论。

**Q：支持哪些 LLM 模型？**

任何兼容 OpenAI Chat Completion API 的模型都支持，包括：
- OpenAI: GPT-4o, GPT-4o-mini, GPT-4-turbo
- Anthropic: 通过 API 代理转换
- DeepSeek, Moonshot, Qwen 等国产模型
- 本地部署的 vLLM / Ollama（需暴露 OpenAI 兼容接口）

**Q：如何修改审查提示词？**

编辑 `agent/llm_client.py` 中的 `REVIEW_SYSTEM_PROMPT` 常量，修改后重启服务生效。
