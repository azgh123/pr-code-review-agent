"""规则加载与匹配引擎 — 从 YAML 加载自定义审查规则。"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)


@dataclass
class ReviewRule:
    """单条审查规则的定义。"""
    id: str
    severity: str  # CRITICAL / WARNING / INFO
    title: str
    description: str
    pattern: str | None = None  # 正则匹配代码行
    file_pattern: str | None = None  # 匹配文件路径的 glob
    message: str = ""


@dataclass
class RuleSet:
    """一组规则的集合，支持基于文件和代码内容的匹配。"""
    rules: list[ReviewRule] = field(default_factory=list)

    def match(self, file_path: str, code_line: str) -> list[ReviewRule]:
        """对单行代码进行规则匹配，返回所有命中的规则。"""
        matched: list[ReviewRule] = []
        for rule in self.rules:
            # 文件过滤
            if rule.file_pattern and not re.search(rule.file_pattern, file_path):
                continue
            # 代码内容匹配
            if rule.pattern and re.search(rule.pattern, code_line):
                matched.append(rule)
        return matched


def load_rules_from_yaml(path: str | Path) -> RuleSet:
    """从 YAML 文件加载审查规则，返回 RuleSet。"""
    path = Path(path)
    if not path.exists():
        logger.warning("规则文件 %s 不存在，跳过规则加载", path)
        return RuleSet()

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not data or "rules" not in data:
        logger.warning("规则文件 %s 格式无效，缺少 'rules' 字段", path)
        return RuleSet()

    rules = []
    for item in data["rules"]:
        rules.append(
            ReviewRule(
                id=item.get("id", "UNKNOWN"),
                severity=item.get("severity", "INFO").upper(),
                title=item.get("title", ""),
                description=item.get("description", ""),
                pattern=item.get("pattern"),
                file_pattern=item.get("file_pattern"),
                message=item.get("message", ""),
            )
        )
    logger.info("已加载 %d 条自定义审查规则", len(rules))
    return RuleSet(rules=rules)


def merge_llm_and_rules_output(
    llm_review: str, rule_hits: list[tuple[str, str, list[ReviewRule]]]
) -> str:
    """将 LLM 审查结果与静态规则命中结果合并输出。"""
    parts: list[str] = []

    # 1) 静态规则命中
    if rule_hits:
        parts.append("## 📋 静态规则命中\n")
        for file_path, line, rules in rule_hits:
            for rule in rules:
                parts.append(
                    f"- **[{rule.severity}]** {rule.title}  —  `{file_path}`\n"
                    f"  _{rule.message}_  (匹配行: `{line.strip()}`)\n"
                )

    # 2) LLM 审查结果
    if llm_review:
        if parts:
            parts.append("\n---\n")
        parts.append("## 🤖 LLM 审查结果\n")
        parts.append(llm_review)

    return "\n".join(parts) if parts else "✅ 未发现任何问题。"
