import json
import random
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from queue import Empty, Queue
from typing import Any, Dict, Generator, List, Optional

from cli.stats_handler import StatsCallbackHandler
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.graph.trading_graph import TradingAgentsGraph

from .runtime import (
    WebMessageBuffer,
    classify_message,
    update_analyst_statuses,
    update_research_team_status,
)


@dataclass
class RunRecord:
    run_id: str
    created_at: float
    status: str = "running"
    error: Optional[str] = None
    events: "Queue[Dict[str, Any]]" = field(default_factory=Queue)
    snapshot: Dict[str, Any] = field(default_factory=dict)
    result: Dict[str, Any] = field(default_factory=dict)

    def emit(self, event: Dict[str, Any]) -> None:
        self.snapshot = event.get("snapshot", self.snapshot)
        self.events.put(event)


class RunManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: Dict[str, RunRecord] = {}

    def create_run(self, payload: Dict[str, Any]) -> RunRecord:
        run_id = uuid.uuid4().hex
        record = RunRecord(run_id=run_id, created_at=time.time())
        with self._lock:
            self._runs[run_id] = record
        t = threading.Thread(target=self._run_worker, args=(record, payload), daemon=True)
        t.start()
        return record

    def get_run(self, run_id: str) -> Optional[RunRecord]:
        with self._lock:
            return self._runs.get(run_id)

    def stream_events(self, run_id: str) -> Generator[str, None, None]:
        run = self.get_run(run_id)
        if not run:
            yield "event: error\ndata: {}\n\n"
            return

        yield "event: ready\ndata: {}\n\n"
        while True:
            try:
                event = run.events.get(timeout=1)
                data = json.dumps(event, ensure_ascii=False)
                yield f"data: {data}\n\n"
                if event.get("type") in ("done", "error"):
                    break
            except Empty:
                if run.status in ("done", "error"):
                    break
                yield "event: ping\ndata: {}\n\n"

    def _run_worker(self, run: RunRecord, payload: Dict[str, Any]) -> None:
        ticker = str(payload.get("ticker") or "").strip().upper()
        analysis_date = str(payload.get("analysis_date") or "").strip()
        selected_analysts = payload.get("analysts") or ["market", "social", "news", "fundamentals"]
        research_depth = int(payload.get("research_depth") or 1)

        provider = str(payload.get("llm_provider") or DEFAULT_CONFIG.get("llm_provider", "kimi")).lower()
        backend_url = payload.get("backend_url") or DEFAULT_CONFIG.get("backend_url")
        quick_model = str(payload.get("quick_think_llm") or DEFAULT_CONFIG.get("quick_think_llm"))
        deep_model = str(payload.get("deep_think_llm") or DEFAULT_CONFIG.get("deep_think_llm"))

        config = DEFAULT_CONFIG.copy()
        config["max_debate_rounds"] = research_depth
        config["max_risk_discuss_rounds"] = research_depth
        config["quick_think_llm"] = quick_model
        config["deep_think_llm"] = deep_model
        config["backend_url"] = backend_url
        config["llm_provider"] = provider
        config["google_thinking_level"] = payload.get("google_thinking_level")
        config["openai_reasoning_effort"] = payload.get("openai_reasoning_effort")
        config["anthropic_effort"] = payload.get("anthropic_effort")
        config["output_language"] = "Chinese"

        results_root = Path(config["results_dir"])
        results_dir = results_root / ticker / analysis_date / run.run_id
        results_dir.mkdir(parents=True, exist_ok=True)
        report_dir = results_dir / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        log_file = results_dir / "message_tool.log"

        buffer = WebMessageBuffer(max_length=500)
        buffer.init_for_analysis([str(a) for a in selected_analysts])

        def emit(event_type: str, data: Dict[str, Any]) -> None:
            run.emit({"type": event_type, **data})

        stats_handler = StatsCallbackHandler()

        def is_rate_limited_error(err: Exception) -> bool:
            name = err.__class__.__name__.lower()
            msg = str(err).lower()
            if "ratelimit" in name or "rate limit" in msg:
                return True
            if "too many requests" in msg or "429" in msg:
                return True
            if "engine_overloaded" in msg or "overloaded" in msg:
                return True
            if "try after" in msg and "rate" in msg:
                return True
            status = getattr(err, "status_code", None)
            if status == 429:
                return True
            return False

        max_attempts = int(config.get("rate_limit_max_attempts") or 4)
        base_delay = float(config.get("rate_limit_base_delay_sec") or 4)
        max_delay = float(config.get("rate_limit_max_delay_sec") or 60)

        attempt = 1
        while True:
            try:
                emit(
                    "start",
                    {
                        "run_id": run.run_id,
                        "ticker": ticker,
                        "analysis_date": analysis_date,
                        "config": {
                            "llm_provider": provider,
                            "backend_url": backend_url,
                            "quick_think_llm": quick_model,
                            "deep_think_llm": deep_model,
                            "research_depth": research_depth,
                            "data_vendors": config.get("data_vendors"),
                        },
                        "agents": buffer.agent_status,
                    },
                )

                graph = TradingAgentsGraph(
                    [a.lower() for a in selected_analysts],
                    config=config,
                    debug=True,
                    callbacks=[stats_handler],
                )

                init_agent_state = graph.propagator.create_initial_state(ticker, analysis_date)
                args = graph.propagator.get_graph_args(callbacks=[stats_handler])

                last_stats: Optional[Dict[str, Any]] = None
                final_state: Optional[Dict[str, Any]] = None

                with open(log_file, "a", encoding="utf-8") as lf:
                    for chunk in graph.graph.stream(init_agent_state, **args):
                        final_state = chunk

                    if chunk.get("messages") and len(chunk["messages"]) > 0:
                        last_message = chunk["messages"][-1]
                        msg_id = getattr(last_message, "id", None)
                        if msg_id != buffer.last_message_id:
                            buffer.last_message_id = msg_id
                            msg_type, content = classify_message(last_message)
                            if content and content.strip():
                                ts, mt, ct = buffer.add_message(msg_type, content)
                                emit("message", {"timestamp": ts, "message_type": mt, "content": ct})
                                lf.write(f"{ts} [{mt}] {ct.replace(chr(10), ' ')}\n")

                            if hasattr(last_message, "tool_calls") and last_message.tool_calls:
                                for tool_call in last_message.tool_calls:
                                    if isinstance(tool_call, dict):
                                        name = tool_call.get("name")
                                        args_dict = tool_call.get("args") or {}
                                    else:
                                        name = getattr(tool_call, "name", "")
                                        args_dict = getattr(tool_call, "args", {}) or {}
                                    if name:
                                        ts, tn, ta = buffer.add_tool_call(str(name), dict(args_dict))
                                        emit("tool_call", {"timestamp": ts, "tool_name": tn, "args": ta})
                                        lf.write(f"{ts} [Tool Call] {tn}({ta})\n")

                    for agent, status in update_analyst_statuses(buffer, chunk):
                        emit("status", {"agent": agent, "status": status})

                    if chunk.get("investment_debate_state"):
                        debate_state = chunk["investment_debate_state"] or {}
                        bull_hist = str(debate_state.get("bull_history", "")).strip()
                        bear_hist = str(debate_state.get("bear_history", "")).strip()
                        judge = str(debate_state.get("judge_decision", "")).strip()

                        if bull_hist or bear_hist:
                            for agent, status in update_research_team_status(buffer, "in_progress"):
                                emit("status", {"agent": agent, "status": status})

                        if bull_hist:
                            content = f"### 看多研究员分析\n{bull_hist}"
                            if buffer.update_report_section("investment_plan", content):
                                emit("report", {"section": "investment_plan", "content": content})

                        if bear_hist:
                            content = f"### 看空研究员分析\n{bear_hist}"
                            if buffer.update_report_section("investment_plan", content):
                                emit("report", {"section": "investment_plan", "content": content})

                        if judge:
                            content = f"### 研究经理决策\n{judge}"
                            if buffer.update_report_section("investment_plan", content):
                                emit("report", {"section": "investment_plan", "content": content})
                            for agent, status in update_research_team_status(buffer, "completed"):
                                emit("status", {"agent": agent, "status": status})
                            if buffer.update_agent_status("Trader", "in_progress"):
                                emit("status", {"agent": "Trader", "status": "in_progress"})

                    if chunk.get("trader_investment_plan"):
                        content = str(chunk["trader_investment_plan"])
                        if buffer.update_report_section("trader_investment_plan", content):
                            emit("report", {"section": "trader_investment_plan", "content": content})
                        if buffer.agent_status.get("Trader") != "completed":
                            if buffer.update_agent_status("Trader", "completed"):
                                emit("status", {"agent": "Trader", "status": "completed"})
                            if buffer.update_agent_status("Aggressive Analyst", "in_progress"):
                                emit("status", {"agent": "Aggressive Analyst", "status": "in_progress"})

                    if chunk.get("risk_debate_state"):
                        risk_state = chunk["risk_debate_state"] or {}
                        agg_hist = str(risk_state.get("aggressive_history", "")).strip()
                        con_hist = str(risk_state.get("conservative_history", "")).strip()
                        neu_hist = str(risk_state.get("neutral_history", "")).strip()
                        judge = str(risk_state.get("judge_decision", "")).strip()

                        if agg_hist:
                            if buffer.agent_status.get("Aggressive Analyst") != "completed":
                                if buffer.update_agent_status("Aggressive Analyst", "in_progress"):
                                    emit("status", {"agent": "Aggressive Analyst", "status": "in_progress"})
                            content = f"### 激进风控分析师分析\n{agg_hist}"
                            if buffer.update_report_section("final_trade_decision", content):
                                emit("report", {"section": "final_trade_decision", "content": content})

                        if con_hist:
                            if buffer.agent_status.get("Conservative Analyst") != "completed":
                                if buffer.update_agent_status("Conservative Analyst", "in_progress"):
                                    emit("status", {"agent": "Conservative Analyst", "status": "in_progress"})
                            content = f"### 保守风控分析师分析\n{con_hist}"
                            if buffer.update_report_section("final_trade_decision", content):
                                emit("report", {"section": "final_trade_decision", "content": content})

                        if neu_hist:
                            if buffer.agent_status.get("Neutral Analyst") != "completed":
                                if buffer.update_agent_status("Neutral Analyst", "in_progress"):
                                    emit("status", {"agent": "Neutral Analyst", "status": "in_progress"})
                            content = f"### 中性风控分析师分析\n{neu_hist}"
                            if buffer.update_report_section("final_trade_decision", content):
                                emit("report", {"section": "final_trade_decision", "content": content})

                        if judge:
                            if buffer.agent_status.get("Portfolio Manager") != "completed":
                                if buffer.update_agent_status("Portfolio Manager", "in_progress"):
                                    emit("status", {"agent": "Portfolio Manager", "status": "in_progress"})
                            content = f"### 投资组合经理决策\n{judge}"
                            if buffer.update_report_section("final_trade_decision", content):
                                emit("report", {"section": "final_trade_decision", "content": content})
                            for agent in ["Aggressive Analyst", "Conservative Analyst", "Neutral Analyst"]:
                                if buffer.update_agent_status(agent, "completed"):
                                    emit("status", {"agent": agent, "status": "completed"})
                            if buffer.update_agent_status("Portfolio Manager", "completed"):
                                emit("status", {"agent": "Portfolio Manager", "status": "completed"})

                    stats = stats_handler.get_stats()
                    if stats != last_stats:
                        emit("stats", {"stats": stats})
                        last_stats = stats

                if not final_state:
                    raise RuntimeError("No final state produced by the graph.")

                for agent in list(buffer.agent_status.keys()):
                    if buffer.update_agent_status(agent, "completed"):
                        emit("status", {"agent": agent, "status": "completed"})

                ts, mt, ct = buffer.add_message("System", f"已完成 {analysis_date} 的分析")
                emit("message", {"timestamp": ts, "message_type": mt, "content": ct})

                decision_text = str(final_state.get("final_trade_decision") or "")
                decision = graph.process_signal(decision_text) if decision_text else ""

                for section in list(buffer.report_sections.keys()):
                    if section in final_state and final_state.get(section):
                        content = str(final_state.get(section))
                        if buffer.update_report_section(section, content):
                            emit("report", {"section": section, "content": content})

                reports: Dict[str, str] = {}
                for section, content in buffer.report_sections.items():
                    if not content:
                        continue
                    reports[section] = str(content)
                    (report_dir / f"{section}.md").write_text(str(content), encoding="utf-8")

                (results_dir / "final_state.json").write_text(
                    json.dumps(final_state, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

                run.status = "done"
                final_stats = stats_handler.get_stats()
                run.result = {
                    "decision": decision,
                    "results_dir": str(results_dir),
                    "reports": reports,
                    "stats": final_stats,
                }
                (results_dir / "manifest.json").write_text(
                    json.dumps(
                        {
                            "run_id": run.run_id,
                            "ticker": ticker,
                            "analysis_date": analysis_date,
                            "created_at": run.created_at,
                            "decision": decision,
                            "results_dir": str(results_dir),
                            "llm_provider": provider,
                            "backend_url": backend_url,
                            "quick_think_llm": quick_model,
                            "deep_think_llm": deep_model,
                            "research_depth": research_depth,
                            "reports": sorted(list(reports.keys())),
                            "stats": final_stats,
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
                emit(
                    "done",
                    {
                        "result": run.result,
                    },
                )
                break
            except Exception as e:
                if is_rate_limited_error(e) and attempt < max_attempts:
                    delay = min(max_delay, base_delay * (2 ** (attempt - 1)) + random.random())
                    emit(
                        "retry",
                        {
                            "attempt": attempt,
                            "max_attempts": max_attempts,
                            "delay_sec": round(delay, 2),
                            "error": str(e),
                        },
                    )
                    time.sleep(delay)
                    attempt += 1
                    stats_handler = StatsCallbackHandler()
                    buffer = WebMessageBuffer(max_length=500)
                    buffer.init_for_analysis([str(a) for a in selected_analysts])
                    continue
                run.status = "error"
                run.error = str(e)
                emit("error", {"error": run.error})
                break
