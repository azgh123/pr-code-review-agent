"""核心审查逻辑 — 协调 GitHub 客户端、LLM 客户端和规则引擎。"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from agent.github_client import GitHubClient
from agent.llm_client import LLMClient
from agent.rules import ReviewRule, RuleSet, merge_llm_and_rules_output

logger = logging.getLogger(__name__)


@dataclass
class ReviewContext:
    """一次审查请求的上下文。"""
    repo_full_name: str
    pr_number: int
    pr_title: str = ""
    pr_description: str = ""
    commit_id: str = ""
    diff: str = ""
    files: list[dict] = field(default_factory=list)


@dataclass
class ReviewResult:
    """一次审查的结果。"""
    summary: str = ""
    rule_hits: list[tuple[str, str, list[ReviewRule]]] = field(default_factory=list)
    raw_llm_output: str = ""
    has_issues: bool = False


class CodeReviewAgent:
    """PR 代码审查 Agent — 编排整个审查流程。"""

    def __init__(
        self,
        github_client: GitHubClient,
        llm_client: LLMClient,
        rule_set: RuleSet | None = None,
    ) -> None:
        self._gh = github_client
        self._llm = llm_client
        self._rules = rule_set or RuleSet()

    # ── 流程编排 ──────────────────────────────────────────────────

    async def review_pull_request(
        self, repo_full_name: str, pr_number: int
    ) -> ReviewResult:
        """对指定 PR 执行完整审查。"""
        ctx = await self._collect_context(repo_full_name, pr_number)
        logger.info(
            "开始审查 %s #%d (%s)", ctx.repo_full_name, ctx.pr_number, ctx.pr_title
        )

        # 1) 静态规则扫描
        rule_hits = self._scan_with_rules(ctx)
        if rule_hits:
            logger.info("静态规则命中 %d 条", len(rule_hits))

        # 2) LLM 审查
        llm_output = ""
        if ctx.diff.strip():
            llm_output = await self._llm.review_diff(ctx.diff)
        else:
            logger.warning("PR diff 为空，跳过 LLM 审查")

        # 3) 合并结果
        final_report = merge_llm_and_rules_output(llm_output, rule_hits)
        has_issues = bool(rule_hits) or ("未发现问题" not in llm_output)

        result = ReviewResult(
            summary=final_report,
            rule_hits=rule_hits,
            raw_llm_output=llm_output,
            has_issues=has_issues,
        )

        logger.info(
            "审查完成: rule_hits=%d, llm_output_len=%d, has_issues=%s",
            len(rule_hits), len(llm_output), has_issues,
        )
        return result

    async def review_and_post(
        self, repo_full_name: str, pr_number: int
    ) -> ReviewResult:
        """执行审查并将结果发布为 PR 评论。"""
        # 先获取 commit_id（为发评论做准备）
        meta = await self._gh.fetch_pr_metadata(repo_full_name, pr_number)
        commit_id = (meta.get("head", {}) or {}).get("sha", "")

        result = await self.review_pull_request(repo_full_name, pr_number)

        await self._gh.post_issue_comment(
            repo_full_name,
            pr_number,
            self._format_comment_body(result),
        )
        logger.info("评论已发布到 %s #%d", repo_full_name, pr_number)
        return result

    # ── 内部方法 ──────────────────────────────────────────────────

    async def _collect_context(
        self, repo_full_name: str, pr_number: int
    ) -> ReviewContext:
        """收集审查所需的上下文数据。"""
        meta = await self._gh.fetch_pr_metadata(repo_full_name, pr_number)
        diff = await self._gh.fetch_pr_diff(repo_full_name, pr_number)
        files = await self._gh.fetch_pr_files(repo_full_name, pr_number)

        head = meta.get("head", {}) or {}
        return ReviewContext(
            repo_full_name=repo_full_name,
            pr_number=pr_number,
            pr_title=meta.get("title", ""),
            pr_description=meta.get("body", ""),
            commit_id=head.get("sha", ""),
            diff=diff,
            files=files,
        )

    def _scan_with_rules(
        self, ctx: ReviewContext
    ) -> list[tuple[str, str, list[ReviewRule]]]:
        """对 PR 变更文件逐行执行静态规则匹配。"""
        hits: list[tuple[str, str, list[ReviewRule]]] = []
        for file_info in ctx.files:
            file_path = file_info.get("filename", "")
            patch = file_info.get("patch", "")
            if not patch:
                continue
            for line in patch.splitlines():
                # 只审查新增或修改的行（diff 中以 + 开头但非 +++）
                if not (line.startswith("+") and not line.startswith("+++")):
                    continue
                matched = self._rules.match(file_path, line)
                if matched:
                    hits.append((file_path, line, matched))
        return hits

    @staticmethod
    def _format_comment_body(result: ReviewResult) -> str:
        """将审查结果格式化为 GitHub Markdown 评论。"""
        if not result.has_issues:
            return "## ✅ 代码审查完成\n\n本次审查未发现问题，代码质量良好。"

        header = "## 🔍 PR 代码审查报告\n\n"
        body = result.summary
        footer = (
            "\n\n---\n"
            "*🤖 本审查由 PR Code Review Agent 自动生成*"
        )
        return header + body + footer
