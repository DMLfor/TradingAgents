import questionary
from typing import List, Optional, Tuple, Dict

from rich.console import Console

from cli.models import AnalystType

console = Console()

ANALYST_ORDER = [
    ("市场分析师", AnalystType.MARKET),
    ("社交媒体分析师", AnalystType.SOCIAL),
    ("新闻分析师", AnalystType.NEWS),
    ("基本面分析师", AnalystType.FUNDAMENTALS),
]


def get_ticker() -> str:
    """Prompt the user to enter a ticker symbol."""
    ticker = questionary.text(
        "请输入要分析的股票代码:",
        validate=lambda x: len(x.strip()) > 0 or "请输入有效的股票代码。",
        style=questionary.Style(
            [
                ("text", "fg:green"),
                ("highlighted", "noinherit"),
            ]
        ),
    ).ask()

    if not ticker:
        console.print("\n[red]未提供股票代码。退出中...[/red]")
        exit(1)

    return ticker.strip().upper()


def get_analysis_date() -> str:
    """Prompt the user to enter a date in YYYY-MM-DD format."""
    import re
    from datetime import datetime

    def validate_date(date_str: str) -> bool:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
            return False
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
            return True
        except ValueError:
            return False

    date = questionary.text(
        "请输入分析日期 (YYYY-MM-DD):",
        validate=lambda x: validate_date(x.strip())
        or "请输入有效的 YYYY-MM-DD 格式日期。",
        style=questionary.Style(
            [
                ("text", "fg:green"),
                ("highlighted", "noinherit"),
            ]
        ),
    ).ask()

    if not date:
        console.print("\n[red]未提供日期。退出中...[/red]")
        exit(1)

    return date.strip()


def select_analysts() -> List[AnalystType]:
    """Select analysts using an interactive checkbox."""
    choices = questionary.checkbox(
        "选择您的 [分析师团队]:",
        choices=[
            questionary.Choice(display, value=value) for display, value in ANALYST_ORDER
        ],
        instruction="\n- 按空格键选择/取消选择分析师\n- 按 'a' 全选/取消全选\n- 完成后按回车键",
        validate=lambda x: len(x) > 0 or "您必须至少选择一名分析师。",
        style=questionary.Style(
            [
                ("checkbox-selected", "fg:green"),
                ("selected", "fg:green noinherit"),
                ("highlighted", "noinherit"),
                ("pointer", "noinherit"),
            ]
        ),
    ).ask()

    if not choices:
        console.print("\n[red]未选择任何分析师。退出中...[/red]")
        exit(1)

    return choices


def select_research_depth() -> int:
    """Select research depth using an interactive selection."""

    # Define research depth options with their corresponding values
    DEPTH_OPTIONS = [
        ("浅层 - 快速研究，较少的辩论和策略讨论回合", 1),
        ("中层 - 中等程度，适度的辩论回合和策略讨论", 3),
        ("深层 - 全面研究，深入的辩论和策略讨论", 5),
    ]

    choice = questionary.select(
        "选择您的 [研究深度]:",
        choices=[
            questionary.Choice(display, value=value) for display, value in DEPTH_OPTIONS
        ],
        instruction="\n- 使用方向键导航\n- 按回车键选择",
        style=questionary.Style(
            [
                ("selected", "fg:yellow noinherit"),
                ("highlighted", "fg:yellow noinherit"),
                ("pointer", "fg:yellow noinherit"),
            ]
        ),
    ).ask()

    if choice is None:
        console.print("\n[red]未选择研究深度。退出中...[/red]")
        exit(1)

    return choice


def select_shallow_thinking_agent(provider) -> str:
    """Select shallow thinking llm engine using an interactive selection."""

    # Define shallow thinking llm engine options with their corresponding model names
    # Ordering: medium → light → heavy (balanced first for quick tasks)
    # Within same tier, newer models first
    SHALLOW_AGENT_OPTIONS = {
        "openai": [
            ("GPT-5 Mini - 平衡速度、成本和能力", "gpt-5-mini"),
            ("GPT-5 Nano - 高吞吐量，简单任务", "gpt-5-nano"),
            ("GPT-5.4 - 最新前沿模型，1M 上下文", "gpt-5.4"),
            ("GPT-4.1 - 最智能的非推理模型", "gpt-4.1"),
        ],
        "anthropic": [
            ("Claude Sonnet 4.6 - 最佳的速度和智能平衡", "claude-sonnet-4-6"),
            ("Claude Haiku 4.5 - 快速，几乎即时响应", "claude-haiku-4-5"),
            ("Claude Sonnet 4.5 - 代理和代码能力", "claude-sonnet-4-5"),
        ],
        "google": [
            ("Gemini 3 Flash - 下一代快速模型", "gemini-3-flash-preview"),
            ("Gemini 2.5 Flash - 平衡，稳定", "gemini-2.5-flash"),
            ("Gemini 3.1 Flash Lite - 最具成本效益", "gemini-3.1-flash-lite-preview"),
            ("Gemini 2.5 Flash Lite - 快速，低成本", "gemini-2.5-flash-lite"),
        ],
        "xai": [
            ("Grok 4.1 Fast (非推理) - 速度优化，2M 上下文", "grok-4-1-fast-non-reasoning"),
            ("Grok 4 Fast (非推理) - 速度优化", "grok-4-fast-non-reasoning"),
            ("Grok 4.1 Fast (推理) - 高性能，2M 上下文", "grok-4-1-fast-reasoning"),
        ],
        "openrouter": [
            ("NVIDIA Nemotron 3 Nano 30B (免费)", "nvidia/nemotron-3-nano-30b-a3b:free"),
            ("Z.AI GLM 4.5 Air (免费)", "z-ai/glm-4.5-air:free"),
        ],
        "poe": [
            ("GPT-5.4-PRO - 能力最强", "GPT-5.4-PRO"),
            ("GPT-5.4 - 前沿模型", "GPT-5.4"),
            ("GPT-4o-Mini - 快速响应", "GPT-4o-Mini"),
            ("Claude-Opus-4.6 - 能力最强", "Claude-Opus-4.6"),
            ("Gemini-3.1-Flash - 下一代快速模型", "Gemini-3.1-Flash"),
            ("Gemini-2.5-Flash - 平衡，稳定", "Gemini-2.5-Flash"),
        ],
        "moonshot (kimi)": [
            ("kimi-k2.5 - 超长上下文", "kimi-k2.5"),
        ],
        "ollama": [
            ("Qwen3:latest (8B, 本地)", "qwen3:latest"),
            ("GPT-OSS:latest (20B, 本地)", "gpt-oss:latest"),
            ("GLM-4.7-Flash:latest (30B, 本地)", "glm-4.7-flash:latest"),
        ],
    }

    choice = questionary.select(
        "选择您的 [快速思考 LLM 引擎]:",
        choices=[
            questionary.Choice(display, value=value)
            for display, value in SHALLOW_AGENT_OPTIONS[provider.lower()]
        ],
        instruction="\n- 使用方向键导航\n- 按回车键选择",
        style=questionary.Style(
            [
                ("selected", "fg:magenta noinherit"),
                ("highlighted", "fg:magenta noinherit"),
                ("pointer", "fg:magenta noinherit"),
            ]
        ),
    ).ask()

    if choice is None:
        console.print(
            "\n[red]未选择快速思考 LLM 引擎。退出中...[/red]"
        )
        exit(1)

    return choice


def select_deep_thinking_agent(provider) -> str:
    """Select deep thinking llm engine using an interactive selection."""

    # Define deep thinking llm engine options with their corresponding model names
    # Ordering: heavy → medium → light (most capable first for deep tasks)
    # Within same tier, newer models first
    DEEP_AGENT_OPTIONS = {
        "openai": [
            ("GPT-5.4 - 最新前沿模型，1M 上下文", "gpt-5.4"),
            ("GPT-5.2 - 强大的推理能力，高性价比", "gpt-5.2"),
            ("GPT-5 Mini - 平衡速度、成本和能力", "gpt-5-mini"),
            ("GPT-5.4 Pro - 能力最强，较昂贵 ($30/$180 每 1M tokens)", "gpt-5.4-pro"),
        ],
        "anthropic": [
            ("Claude Opus 4.6 - 最智能，强大的代理和代码能力", "claude-opus-4-6"),
            ("Claude Opus 4.5 - 高级，最大智能", "claude-opus-4-5"),
            ("Claude Sonnet 4.6 - 最佳的速度和智能平衡", "claude-sonnet-4-6"),
            ("Claude Sonnet 4.5 - 代理和代码能力", "claude-sonnet-4-5"),
        ],
        "google": [
            ("Gemini 3.1 Pro - 推理优先，复杂工作流", "gemini-3.1-pro-preview"),
            ("Gemini 3 Flash - 下一代快速模型", "gemini-3-flash-preview"),
            ("Gemini 2.5 Pro - 稳定的专业模型", "gemini-2.5-pro"),
            ("Gemini 2.5 Flash - 平衡，稳定", "gemini-2.5-flash"),
        ],
        "xai": [
            ("Grok 4 - 旗舰模型", "grok-4-0709"),
            ("Grok 4.1 Fast (推理) - 高性能，2M 上下文", "grok-4-1-fast-reasoning"),
            ("Grok 4 Fast (推理) - 高性能", "grok-4-fast-reasoning"),
            ("Grok 4.1 Fast (非推理) - 速度优化，2M 上下文", "grok-4-1-fast-non-reasoning"),
        ],
        "openrouter": [
            ("Z.AI GLM 4.5 Air (免费)", "z-ai/glm-4.5-air:free"),
            ("NVIDIA Nemotron 3 Nano 30B (免费)", "nvidia/nemotron-3-nano-30b-a3b:free"),
        ],
        "poe": [
            ("GPT-5.4-PRO - 能力最强，前沿模型", "GPT-5.4-PRO"),
            ("GPT-5.4 - 强大推理能力，高性价比", "GPT-5.4"),
            ("GPT-4o - 强大的推理能力", "GPT-4o"),
            ("Claude-Opus-4.6 - 高级最大智能", "Claude-Opus-4.6"),
            ("Claude-3.5-Sonnet-200k - 最佳平衡", "Claude-3.5-Sonnet-200k"),
            ("Gemini-3.1-Pro - 推理优先，复杂工作流", "Gemini-3.1-Pro"),
            ("Gemini-2.5-Pro - 稳定的专业模型", "Gemini-2.5-Pro"),
        ],
        "moonshot (kimi)": [
            ("kimi-k2.5 - 超长上下文", "kimi-k2.5"),
        ],
        "ollama": [
            ("GLM-4.7-Flash:latest (30B, 本地)", "glm-4.7-flash:latest"),
            ("GPT-OSS:latest (20B, 本地)", "gpt-oss:latest"),
            ("Qwen3:latest (8B, 本地)", "qwen3:latest"),
        ],
    }

    choice = questionary.select(
        "选择您的 [深度思考 LLM 引擎]:",
        choices=[
            questionary.Choice(display, value=value)
            for display, value in DEEP_AGENT_OPTIONS[provider.lower()]
        ],
        instruction="\n- 使用方向键导航\n- 按回车键选择",
        style=questionary.Style(
            [
                ("selected", "fg:magenta noinherit"),
                ("highlighted", "fg:magenta noinherit"),
                ("pointer", "fg:magenta noinherit"),
            ]
        ),
    ).ask()

    if choice is None:
        console.print("\n[red]未选择深度思考 LLM 引擎。退出中...[/red]")
        exit(1)

    return choice

def select_llm_provider() -> tuple[str, str]:
    """Select the OpenAI api url using interactive selection."""
    # Define OpenAI api options with their corresponding endpoints
    BASE_URLS = [
        ("OpenAI", "https://api.openai.com/v1"),
        ("Google", "https://generativelanguage.googleapis.com/v1"),
        ("Anthropic", "https://api.anthropic.com/"),
        ("xAI", "https://api.x.ai/v1"),
        ("Openrouter", "https://openrouter.ai/api/v1"),
        ("Poe", "https://api.poe.com/v1"),
        ("Moonshot (Kimi)", "https://api.moonshot.cn/v1"),
        ("Ollama", "http://localhost:11434/v1"),
    ]
    
    choice = questionary.select(
        "选择您的 LLM 提供商:",
        choices=[
            questionary.Choice(display, value=(display, value))
            for display, value in BASE_URLS
        ],
        instruction="\n- 使用方向键导航\n- 按回车键选择",
        style=questionary.Style(
            [
                ("selected", "fg:magenta noinherit"),
                ("highlighted", "fg:magenta noinherit"),
                ("pointer", "fg:magenta noinherit"),
            ]
        ),
    ).ask()
    
    if choice is None:
        console.print("\n[red]未选择 LLM 提供商。退出中...[/red]")
        exit(1)
    
    display_name, url = choice
    print(f"您选择了: {display_name}\tURL: {url}")

    return display_name, url


def ask_openai_reasoning_effort() -> str:
    """Ask for OpenAI reasoning effort level."""
    choices = [
        questionary.Choice("中 (默认)", "medium"),
        questionary.Choice("高 (更彻底)", "high"),
        questionary.Choice("低 (更快)", "low"),
    ]
    return questionary.select(
        "选择推理强度:",
        choices=choices,
        style=questionary.Style([
            ("selected", "fg:cyan noinherit"),
            ("highlighted", "fg:cyan noinherit"),
            ("pointer", "fg:cyan noinherit"),
        ]),
    ).ask()


def ask_gemini_thinking_config() -> str | None:
    """Ask for Gemini thinking configuration.

    Returns thinking_level: "high" or "minimal".
    Client maps to appropriate API param based on model series.
    """
    return questionary.select(
        "选择思考模式:",
        choices=[
            questionary.Choice("启用思考 (推荐)", "high"),
            questionary.Choice("极简/禁用思考", "minimal"),
        ],
        style=questionary.Style([
            ("selected", "fg:green noinherit"),
            ("highlighted", "fg:green noinherit"),
            ("pointer", "fg:green noinherit"),
        ]),
    ).ask()
