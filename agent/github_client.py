"""GitHub API 封装 — 获取 PR diff、发布审查评论"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Sequence

import httpx

logger = logging.getLogger(__name__)


class GitHubClient:
    """对 GitHub REST API 的轻量封装，用于 PR 代码审查场景。"""

    API_BASE = "https://api.github.com"

    def __init__(self, token: str, webhook_secret: str = "") -> None:
        self._token = token
        self._webhook_secret = webhook_secret
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github.v3.diff",
            "User-Agent": "pr-code-review-agent/1.0",
        }

    # ── Webhook 验签 ──────────────────────────────────────────────

    def verify_webhook_signature(self, payload_body: bytes, signature_header: str) -> bool:
        """验证 GitHub Webhook 的 HMAC-SHA256 签名。"""
        if not self._webhook_secret:
            logger.warning("WEBHOOK_SECRET 未配置，跳过签名验证")
            return True
        expected = "sha256=" + hmac.new(
            self._webhook_secret.encode(), payload_body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature_header)

    # ── PR Diff ───────────────────────────────────────────────────

    async def fetch_pr_diff(self, repo_full_name: str, pr_number: int) -> str:
        """获取指定 PR 的 unified diff 内容。"""
        url = f"{self.API_BASE}/repos/{repo_full_name}/pulls/{pr_number}"
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, headers=self._headers, follow_redirects=True)
            resp.raise_for_status()
            return resp.text

    async def fetch_pr_files(
        self, repo_full_name: str, pr_number: int
    ) -> list[dict]:
        """获取 PR 变更的文件列表及其 patch。"""
        url = f"{self.API_BASE}/repos/{repo_full_name}/pulls/{pr_number}/files"
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, headers={**self._headers, "Accept": "application/vnd.github.v3+json"}, follow_redirects=True)
            resp.raise_for_status()
            return resp.json()

    async def fetch_pr_metadata(self, repo_full_name: str, pr_number: int) -> dict:
        """获取 PR 元信息（标题、描述、提交列表等）。"""
        url = f"{self.API_BASE}/repos/{repo_full_name}/pulls/{pr_number}"
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                url,
                headers={**self._headers, "Accept": "application/vnd.github.v3+json"},
                follow_redirects=True,
            )
            resp.raise_for_status()
            return resp.json()

    # ── 发布评论 ──────────────────────────────────────────────────

    async def post_review_comment(
        self,
        repo_full_name: str,
        pr_number: int,
        body: str,
        commit_id: str,
        comments: Sequence[dict] | None = None,
    ) -> dict:
        """创建 PR Review — 既可以提交全局评论，也可以附带行级评论。

        comments 格式（与 GitHub API 一致）:
          [{"path": "file.py", "position": 10, "body": "issue description"}]
        """
        url = f"{self.API_BASE}/repos/{repo_full_name}/pulls/{pr_number}/reviews"
        payload: dict = {
            "body": body,
            "event": "COMMENT",
            "commit_id": commit_id,
        }
        if comments:
            payload["comments"] = list(comments)

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                url,
                headers={**self._headers, "Accept": "application/vnd.github.v3+json"},
                json=payload,
            )
            if resp.status_code == 422:
                logger.error("评论发布失败(422): %s", resp.text)
            resp.raise_for_status()
            return resp.json()

    async def post_issue_comment(
        self, repo_full_name: str, pr_number: int, body: str
    ) -> dict:
        """在 PR 中发布一条普通评论（非 Review）。"""
        url = f"{self.API_BASE}/repos/{repo_full_name}/issues/{pr_number}/comments"
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                url,
                headers={**self._headers, "Accept": "application/vnd.github.v3+json"},
                json={"body": body},
            )
            resp.raise_for_status()
            return resp.json()
