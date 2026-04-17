import datetime
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


def _extract_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, str):
                if item.strip():
                    parts.append(item)
                continue
            if isinstance(item, dict):
                if item.get("type") == "text" and isinstance(item.get("text"), str):
                    if item["text"].strip():
                        parts.append(item["text"])
                continue
        return "\n".join(parts)
    if isinstance(content, dict):
        text = content.get("text")
        return text if isinstance(text, str) else str(content)
    return str(content)


def classify_message(message: Any) -> Tuple[str, str]:
    content = _extract_text(getattr(message, "content", ""))
    if isinstance(message, HumanMessage):
        return ("User", content)
    if isinstance(message, ToolMessage):
        return ("Data", content)
    if isinstance(message, AIMessage):
        return ("Agent", content)
    return ("System", content)


@dataclass
class WebMessageBuffer:
    max_length: int = 200
    messages: List[Tuple[str, str, str]] = field(default_factory=list)
    tool_calls: List[Tuple[str, str, Dict[str, Any]]] = field(default_factory=list)
    agent_status: Dict[str, str] = field(default_factory=dict)
    report_sections: Dict[str, Optional[str]] = field(default_factory=dict)
    selected_analysts: List[str] = field(default_factory=list)
    last_message_id: Optional[str] = None

    FIXED_AGENTS: Dict[str, List[str]] = field(
        default_factory=lambda: {
            "Research Team": ["Bull Researcher", "Bear Researcher", "Research Manager"],
            "Trading Team": ["Trader"],
            "Risk Management": [
                "Aggressive Analyst",
                "Neutral Analyst",
                "Conservative Analyst",
            ],
            "Portfolio Management": ["Portfolio Manager"],
        }
    )
    ANALYST_MAPPING: Dict[str, str] = field(
        default_factory=lambda: {
            "market": "Market Analyst",
            "social": "Social Analyst",
            "news": "News Analyst",
            "fundamentals": "Fundamentals Analyst",
        }
    )
    REPORT_SECTIONS: Dict[str, Tuple[Optional[str], str]] = field(
        default_factory=lambda: {
            "market_report": ("market", "Market Analyst"),
            "sentiment_report": ("social", "Social Analyst"),
            "news_report": ("news", "News Analyst"),
            "fundamentals_report": ("fundamentals", "Fundamentals Analyst"),
            "investment_plan": (None, "Research Manager"),
            "trader_investment_plan": (None, "Trader"),
            "final_trade_decision": (None, "Portfolio Manager"),
        }
    )

    def init_for_analysis(self, selected_analysts: List[str]) -> None:
        self.selected_analysts = [a.lower() for a in selected_analysts]
        self.messages = []
        self.tool_calls = []
        self.agent_status = {}
        self.report_sections = {}
        self.last_message_id = None

        for analyst_key in self.selected_analysts:
            if analyst_key in self.ANALYST_MAPPING:
                self.agent_status[self.ANALYST_MAPPING[analyst_key]] = "pending"

        for team_agents in self.FIXED_AGENTS.values():
            for agent in team_agents:
                self.agent_status[agent] = "pending"

        for section, (analyst_key, _) in self.REPORT_SECTIONS.items():
            if analyst_key is None or analyst_key in self.selected_analysts:
                self.report_sections[section] = None

    def add_message(self, message_type: str, content: str) -> Tuple[str, str, str]:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        item = (ts, message_type, content)
        self.messages.append(item)
        if len(self.messages) > self.max_length:
            self.messages = self.messages[-self.max_length :]
        return item

    def add_tool_call(self, tool_name: str, args: Dict[str, Any]) -> Tuple[str, str, Dict[str, Any]]:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        item = (ts, tool_name, args)
        self.tool_calls.append(item)
        if len(self.tool_calls) > self.max_length:
            self.tool_calls = self.tool_calls[-self.max_length :]
        return item

    def update_agent_status(self, agent: str, status: str) -> bool:
        if agent not in self.agent_status:
            return False
        if self.agent_status.get(agent) == status:
            return False
        self.agent_status[agent] = status
        return True

    def update_report_section(self, section: str, content: str) -> bool:
        if section not in self.report_sections:
            return False
        if self.report_sections.get(section) == content:
            return False
        self.report_sections[section] = content
        return True


ANALYST_ORDER = ["market", "social", "news", "fundamentals"]
ANALYST_AGENT_NAMES = {
    "market": "Market Analyst",
    "social": "Social Analyst",
    "news": "News Analyst",
    "fundamentals": "Fundamentals Analyst",
}
ANALYST_REPORT_MAP = {
    "market": "market_report",
    "social": "sentiment_report",
    "news": "news_report",
    "fundamentals": "fundamentals_report",
}


def update_analyst_statuses(buffer: WebMessageBuffer, chunk: Dict[str, Any]) -> List[Tuple[str, str]]:
    changes: List[Tuple[str, str]] = []
    selected = buffer.selected_analysts
    found_active = False

    for analyst_key in ANALYST_ORDER:
        if analyst_key not in selected:
            continue

        agent_name = ANALYST_AGENT_NAMES[analyst_key]
        report_key = ANALYST_REPORT_MAP[analyst_key]

        if chunk.get(report_key):
            if buffer.update_report_section(report_key, chunk[report_key]):
                pass

        has_report = bool(buffer.report_sections.get(report_key))

        if has_report:
            if buffer.update_agent_status(agent_name, "completed"):
                changes.append((agent_name, "completed"))
        elif not found_active:
            if buffer.update_agent_status(agent_name, "in_progress"):
                changes.append((agent_name, "in_progress"))
            found_active = True
        else:
            if buffer.update_agent_status(agent_name, "pending"):
                changes.append((agent_name, "pending"))

    if not found_active and selected:
        if buffer.agent_status.get("Bull Researcher") == "pending":
            if buffer.update_agent_status("Bull Researcher", "in_progress"):
                changes.append(("Bull Researcher", "in_progress"))

    return changes


def update_research_team_status(buffer: WebMessageBuffer, status: str) -> List[Tuple[str, str]]:
    changes: List[Tuple[str, str]] = []
    for agent in ["Bull Researcher", "Bear Researcher", "Research Manager"]:
        if buffer.update_agent_status(agent, status):
            changes.append((agent, status))
    return changes

