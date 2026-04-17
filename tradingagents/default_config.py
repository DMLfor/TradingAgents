import os

DEFAULT_CONFIG = {
    "project_dir": os.path.abspath(os.path.join(os.path.dirname(__file__), ".")),
    "results_dir": os.getenv("TRADINGAGENTS_RESULTS_DIR", "./results"),
    "data_cache_dir": os.path.join(
        os.path.abspath(os.path.join(os.path.dirname(__file__), ".")),
        "dataflows/data_cache",
    ),
    # LLM settings
    "llm_provider": "kimi",
    "deep_think_llm": "kimi-k2.5",
    "quick_think_llm": "kimi-k2.5",
    "backend_url": "https://api.moonshot.cn/v1",
    # Provider-specific thinking configuration
    "google_thinking_level": None,      # "high", "minimal", etc.
    "openai_reasoning_effort": None,    # "medium", "high", "low"
    "anthropic_effort": None,           # "high", "medium", "low"
    "timeout": 60,
    "max_retries": 6,
    "rate_limit_max_attempts": 4,
    "rate_limit_base_delay_sec": 4,
    "rate_limit_max_delay_sec": 60,
    # Output language for analyst reports and final decision
    "output_language": "Chinese",
    # Debate and discussion settings
    "max_debate_rounds": 1,
    "max_risk_discuss_rounds": 1,
    "max_recur_limit": 100,
    # Data vendor configuration
    # Category-level configuration (default for all tools in category)
    "data_vendors": {
        "core_stock_apis": "alpha_vantage",       # Options: alpha_vantage, yfinance
        "technical_indicators": "alpha_vantage",  # Options: alpha_vantage, yfinance
        "fundamental_data": "alpha_vantage",      # Options: alpha_vantage, yfinance
        "news_data": "alpha_vantage",             # Options: alpha_vantage, yfinance
    },
    # Tool-level configuration (takes precedence over category-level)
    "tool_vendors": {
        # Example: "get_stock_data": "alpha_vantage",  # Override category default
    },
}
