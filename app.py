"""FastAPI 主服务 — 接收 GitHub Webhook 并触发代码审查。"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from pydantic_settings import BaseSettings

from agent.core import CodeReviewAgent
from agent.github_client import GitHubClient
from agent.llm_client import LLMClient, LLMConfig
from agent.rules import load_rules_from_yaml

# ── 加载 .env ────────────────────────────────────────────────────
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ── 配置 ─────────────────────────────────────────────────────────

class Settings(BaseSettings):
    # GitHub
    github_token: str = ""
    github_webhook_secret: str = ""

    # LLM
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o"
    llm_api_version: str | None = None
    azure_deployment_name: str | None = None

    # 应用
    host: str = "0.0.0.0"
    port: int = 8000

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()  # type: ignore[call-arg]

# ── 全局 Agent 实例（在 lifespan 中初始化）─────────────────────

agent: CodeReviewAgent | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global agent
    logger.info("正在初始化 PR Code Review Agent ...")

    # GitHub 客户端
    gh_client = GitHubClient(
        token=settings.github_token,
        webhook_secret=settings.github_webhook_secret,
    )

    # LLM 客户端
    llm_config = LLMConfig(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        api_version=settings.llm_api_version,
        azure_deployment=settings.azure_deployment_name,
    )
    llm_client = LLMClient(llm_config)

    # 规则加载
    rules_path = Path(__file__).parent / "config" / "rules.yml"
    rule_set = load_rules_from_yaml(rules_path)

    agent = CodeReviewAgent(github_client=gh_client, llm_client=llm_client, rule_set=rule_set)
    logger.info("Agent 初始化完成")

    yield

    logger.info("正在关闭 Agent ...")


app = FastAPI(
    title="PR Code Review Agent",
    description="基于 LLM 的自动化 PR 代码审查服务",
    version="1.0.0",
    lifespan=lifespan,
)


# ── Webhook 端点 ─────────────────────────────────────────────────

@app.post("/webhook")
async def webhook(request: Request):
    """接收 GitHub Webhook 事件，当 PR 创建或同步时触发审查。"""
    global agent
    if agent is None:
        raise HTTPException(503, "Agent 尚未初始化完成")

    # 1) 验签
    body = await request.body()
    sig = request.headers.get("x-hub-signature-256", "")
    if not agent._gh.verify_webhook_signature(body, sig):
        raise HTTPException(401, "签名验证失败")

    # 2) 判断事件类型
    event = request.headers.get("x-github-event", "")
    if event not in ("pull_request",):
        logger.info("忽略事件类型: %s", event)
        return {"status": "ignored", "event": event}

    # 3) 解析 payload
    payload = await request.json()
    action = payload.get("action", "")
    pr = payload.get("pull_request", {})

    if action not in ("opened", "synchronize"):
        logger.info("忽略 PR action: %s", action)
        return {"status": "ignored", "action": action}

    repo_full_name = (payload.get("repository") or {}).get("full_name", "")
    pr_number = pr.get("number", 0)

    if not repo_full_name or not pr_number:
        raise HTTPException(400, "无效的 payload: 缺少仓库名或 PR 编号")

    logger.info("收到审查请求: %s #%d (action=%s)", repo_full_name, pr_number, action)

    # 4) 异步执行审查（不阻塞 Webhook 响应）
    #    生产环境建议写入任务队列（Celery / Redis Queue）
    import asyncio
    asyncio.ensure_future(agent.review_and_post(repo_full_name, pr_number))

    return {
        "status": "accepted",
        "repo": repo_full_name,
        "pr": pr_number,
        "action": action,
    }


# ── 健康检查 ─────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok"}


# ── 启动入口 ─────────────────────────────────────────────────────

def main() -> None:
    import uvicorn
    uvicorn.run(
        "app:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    main()
