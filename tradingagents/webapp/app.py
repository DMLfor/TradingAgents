from __future__ import annotations

import json
from importlib.resources import files
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from markdown_it import MarkdownIt
from pydantic import BaseModel, Field

from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.llm_clients.model_catalog import MODEL_OPTIONS, get_model_options

from .run_manager import RunManager

from .storage import (
    DiskRun,
    build_reports_zip,
    is_legacy_run_id,
    legacy_run_id,
    list_runs,
    read_manifest,
    read_report_file,
    resolve_run,
    search_reports,
)


class RunRequest(BaseModel):
    ticker: str = Field(min_length=1)
    analysis_date: str = Field(min_length=1)
    analysts: List[str] = Field(default_factory=lambda: ["market", "social", "news", "fundamentals"])
    research_depth: int = Field(default=1, ge=1, le=10)

    llm_provider: Optional[str] = None
    backend_url: Optional[str] = None
    quick_think_llm: Optional[str] = None
    deep_think_llm: Optional[str] = None

    google_thinking_level: Optional[str] = None
    openai_reasoning_effort: Optional[str] = None
    anthropic_effort: Optional[str] = None


static_dir = files("tradingagents.webapp").joinpath("static")

app = FastAPI(title="TradingAgents Web")
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

_run_manager = RunManager()
_md = MarkdownIt("commonmark", {"html": False, "typographer": True}).enable("table").enable("strikethrough")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(static_dir / "index.html"))


@app.get("/api/config")
def get_config() -> JSONResponse:
    providers = ["kimi", "openai", "google", "anthropic", "xai", "openrouter", "ollama"]
    provider_display = {
        "kimi": "Kimi (Moonshot)",
        "openai": "OpenAI",
        "google": "Google (Gemini)",
        "anthropic": "Anthropic (Claude)",
        "xai": "xAI (Grok)",
        "openrouter": "OpenRouter",
        "ollama": "Ollama (Local)",
    }
    backend_urls = {
        "kimi": "https://api.moonshot.cn/v1",
        "openai": "https://api.openai.com/v1",
        "anthropic": "https://api.anthropic.com/",
        "xai": "https://api.x.ai/v1",
        "openrouter": "https://openrouter.ai/api/v1",
        "ollama": "http://localhost:11434/v1",
        "google": None,
    }

    models: Dict[str, Dict[str, List[Dict[str, str]]]] = {}
    for provider, modes in MODEL_OPTIONS.items():
        models[provider] = {
            "quick": [{"label": d, "value": v} for d, v in get_model_options(provider, "quick")],
            "deep": [{"label": d, "value": v} for d, v in get_model_options(provider, "deep")],
        }
    for provider in ("openrouter", "ollama"):
        models.setdefault(provider, {"quick": [], "deep": []})

    analysts = [
        {"label": "市场分析师", "value": "market"},
        {"label": "社交媒体分析师", "value": "social"},
        {"label": "新闻分析师", "value": "news"},
        {"label": "基本面分析师", "value": "fundamentals"},
    ]

    defaults = {
        "ticker": "SPY",
        "analysis_date": "",
        "analysts": ["market", "social", "news", "fundamentals"],
        "research_depth": 1,
        "llm_provider": str(DEFAULT_CONFIG.get("llm_provider", "kimi")).lower(),
        "backend_url": DEFAULT_CONFIG.get("backend_url"),
        "quick_think_llm": DEFAULT_CONFIG.get("quick_think_llm"),
        "deep_think_llm": DEFAULT_CONFIG.get("deep_think_llm"),
        "output_language": "Chinese",
        "data_vendors": DEFAULT_CONFIG.get("data_vendors"),
    }

    return JSONResponse(
        {
            "providers": providers,
            "provider_display": provider_display,
            "backend_urls": backend_urls,
            "models": models,
            "analysts": analysts,
            "defaults": defaults,
        }
    )


@app.post("/api/runs")
def create_run(req: RunRequest) -> JSONResponse:
    payload = req.model_dump()
    record = _run_manager.create_run(payload)
    return JSONResponse({"run_id": record.run_id})


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> JSONResponse:
    run = _run_manager.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="run not found")
    return JSONResponse(
        {
            "run_id": run.run_id,
            "status": run.status,
            "error": run.error,
            "result": run.result,
            "snapshot": run.snapshot,
        }
    )


@app.get("/api/runs/{run_id}/events")
def stream_events(run_id: str) -> StreamingResponse:
    run = _run_manager.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="run not found")
    gen = _run_manager.stream_events(run_id)
    return StreamingResponse(gen, media_type="text/event-stream")


@app.get("/api/runs/{run_id}/reports")
def list_reports(run_id: str) -> JSONResponse:
    run = _run_manager.get_run(run_id)
    if not run:
        disk = resolve_run(run_id)
        if not disk:
            raise HTTPException(status_code=404, detail="run not found")
        return JSONResponse({"run_id": run_id, "status": "done", "reports": list_reports_from_disk(disk)})
    if run.status != "done":
        return JSONResponse({"run_id": run_id, "status": run.status, "reports": []})
    reports = list((run.result.get("reports") or {}).keys())
    return JSONResponse({"run_id": run_id, "status": run.status, "reports": reports})


@app.get("/api/runs/{run_id}/reports/{section}")
def get_report_section(run_id: str, section: str) -> JSONResponse:
    run = _run_manager.get_run(run_id)
    if not run:
        disk = resolve_run(run_id)
        if not disk:
            raise HTTPException(status_code=404, detail="run not found")
        filename = section if section.endswith(".md") else f"{section}.md"
        try:
            content = read_report_file(disk, filename)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="report section not found")
        return JSONResponse({"run_id": run_id, "section": section, "content": content})
    if run.status != "done":
        raise HTTPException(status_code=409, detail="run not completed")
    reports: Dict[str, str] = run.result.get("reports") or {}
    if section not in reports:
        raise HTTPException(status_code=404, detail="report section not found")
    return JSONResponse({"run_id": run_id, "section": section, "content": reports[section]})


@app.get("/runs/{run_id}/report")
def report_detail(run_id: str) -> HTMLResponse:
    run = _run_manager.get_run(run_id)
    disk: Optional[DiskRun] = None
    reports: Dict[str, str] = {}
    decision = ""
    results_dir = ""

    if run and run.status == "done":
        reports = run.result.get("reports") or {}
        decision = str(run.result.get("decision") or "")
        results_dir = str(run.result.get("results_dir") or "")
    else:
        disk = resolve_run(run_id)
        if not disk:
            raise HTTPException(status_code=404, detail="run not found")
        results_dir = str(disk.results_dir)
        manifest = read_manifest(disk)
        decision = str(manifest.get("decision") or "")
        for md_name in list_reports_from_disk(disk):
            key = md_name[:-3] if md_name.endswith(".md") else md_name
            try:
                reports[key] = read_report_file(disk, md_name)
            except Exception:
                continue
    
    disk_for_files = resolve_run(run_id)
    file_links: List[str] = []
    if disk_for_files:
        for md_name in list_reports_from_disk(disk_for_files):
            file_links.append(
                f'<a href="/runs/{run_id}/file/{md_name}">{md_name}</a>'
            )
    section_order = [
        ("market_report", "市场分析"),
        ("sentiment_report", "社交情绪分析"),
        ("news_report", "新闻分析"),
        ("news_report", "新闻分析"),
        ("news_report", "新闻分析"),
        ("fundamentals_report", "基本面分析"),
        ("investment_plan", "研究团队决策"),
        ("trader_investment_plan", "交易团队计划"),
        ("final_trade_decision", "组合管理决策"),
    ]

    nav_items: List[str] = []
    body_parts: List[str] = []
    for key, title in section_order:
        content = reports.get(key)
        if not content or not str(content).strip():
            continue
        nav_items.append(f'<a class="nav-item" href="#{key}">{title}</a>')
        html = _md.render(str(content))
        body_parts.append(f'<section class="sec" id="{key}"><h2>{title}</h2><div class="md">{html}</div></section>')

    page = f"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>TradingAgents 报告详情</title>
    <style>
      body {{
        margin: 0;
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial;
        background: #0b1020;
        color: #e2e8f0;
      }}
      .wrap {{ max-width: 1000px; margin: 0 auto; padding: 18px; }}
      .top {{
        border: 1px solid #223055; background: #0f172a; border-radius: 10px;
        padding: 14px; margin-bottom: 14px;
      }}
      .title {{ font-size: 18px; font-weight: 700; margin: 0; }}
      .meta {{ margin-top: 8px; color: #94a3b8; font-size: 12px; }}
      .meta .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Courier New", monospace; }}
      .nav {{
        display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px;
      }}
      .nav-item {{
        text-decoration: none; color: #e2e8f0; font-size: 12px;
        border: 1px solid #223055; background: #0b1020; border-radius: 999px;
        padding: 8px 10px;
      }}
      .layout {{
        display: grid;
        grid-template-columns: 260px 1fr;
        gap: 14px;
      }}
      .side {{
        border: 1px solid #223055; background: #0f172a; border-radius: 10px;
        padding: 12px; height: calc(100vh - 170px); position: sticky; top: 14px; overflow: auto;
      }}
      .side h3 {{ margin: 0 0 10px 0; font-size: 13px; color: #e2e8f0; }}
      .side .search {{ display: flex; gap: 8px; margin-bottom: 10px; }}
      .side input {{
        width: 100%; padding: 8px 10px; border-radius: 10px;
        border: 1px solid #223055; background: #0b1020; color: #e2e8f0;
        outline: none;
      }}
      .side button {{
        padding: 8px 10px; border-radius: 10px; border: 1px solid #223055;
        background: #0b1020; color: #e2e8f0; cursor: pointer;
      }}
      .tree a {{ display: block; padding: 6px 8px; border-radius: 8px; color: #e2e8f0; text-decoration: none; font-size: 12px; }}
      .tree a:hover {{ background: rgba(148,163,184,0.08); }}
      .tree .muted {{ color: #94a3b8; font-size: 12px; padding: 4px 6px; }}
      .main {{ min-width: 0; }}
      .sec {{
        border: 1px solid #223055; background: #0f172a; border-radius: 10px;
        padding: 14px; margin-bottom: 14px;
      }}
      h2 {{ margin: 0 0 10px 0; font-size: 14px; }}
      .md {{ color: #e2e8f0; font-size: 14px; line-height: 1.6; }}
      .md pre {{
        background: #0b1020; border: 1px solid #223055; border-radius: 10px;
        padding: 12px; overflow: auto;
      }}
      .md code {{
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Courier New", monospace;
        font-size: 12px;
      }}
      .md a {{ color: #60a5fa; }}
      .md blockquote {{
        margin: 10px 0; padding: 6px 12px;
        border-left: 3px solid #334155; color: #cbd5e1; background: rgba(148,163,184,0.08);
      }}
      .md table {{
        border-collapse: collapse; width: 100%; margin: 10px 0;
      }}
      .md th, .md td {{
        border: 1px solid #223055; padding: 8px; font-size: 12px;
      }}
      .md th {{ background: #0b1020; }}
    </style>
  </head>
  <body>
    <div class="wrap">
      <div class="top">
        <h1 class="title">报告详情</h1>
        <div class="meta">
          run_id: <span class="mono">{run_id}</span><br/>
          decision: <span class="mono">{decision}</span><br/>
          results_dir: <span class="mono">{results_dir}</span>
        </div>
        <div class="nav">
          {''.join(nav_items) if nav_items else ''}
          <a class="nav-item" href="/api/history/runs/{run_id}/reports.zip">下载报告 zip</a>
          <a class="nav-item" href="/">返回首页</a>
        </div>
      </div>
      <div class="layout">
        <aside class="side">
          <h3>目录</h3>
          <div class="search">
            <input id="q" placeholder="搜索（在本次报告内）" />
            <button id="btn">搜索</button>
          </div>
          <div id="searchResult" class="tree"></div>
          <div class="tree">
            {''.join(nav_items) if nav_items else '<div class="muted">无报告段落</div>'}
          </div>
          <div class="muted" style="margin-top:10px;">文件</div>
          <div class="tree">
            {''.join(file_links) if file_links else '<div class="muted">无可用文件</div>'}
          </div>
          <div class="muted" style="margin-top:10px;">历史运行</div>
          <div id="history" class="tree"></div>
        </aside>
        <main class="main">
          {''.join(body_parts) if body_parts else '<div class="sec"><h2>无报告内容</h2></div>'}
        </main>
      </div>
    </div>
    <script>
      const runId = {json.dumps(run_id)};
      async function loadHistory() {{
        try {{
          const r = await fetch('/api/history');
          if (!r.ok) return;
          const data = await r.json();
          const el = document.getElementById('history');
          el.innerHTML = '';
          for (const t of data.tickers || []) {{
            const tDiv = document.createElement('div');
            tDiv.className = 'muted';
            tDiv.textContent = t.ticker;
            el.appendChild(tDiv);
            for (const d of t.dates || []) {{
              const dDiv = document.createElement('div');
              dDiv.className = 'muted';
              dDiv.textContent = '  ' + d.date;
              el.appendChild(dDiv);
              for (const ru of d.runs || []) {{
                const a = document.createElement('a');
                a.href = '/runs/' + ru.run_id + '/report';
                a.textContent = '    ' + ru.run_id;
                if (ru.run_id === runId) {{
                  a.style.opacity = '0.7';
                }}
                el.appendChild(a);
              }}
            }}
          }}
        }} catch (e) {{}}
      }}
      async function doSearch() {{
        const q = document.getElementById('q').value.trim();
        const out = document.getElementById('searchResult');
        out.innerHTML = '';
        if (!q) return;
        const r = await fetch('/api/history/runs/' + runId + '/search?q=' + encodeURIComponent(q));
        if (!r.ok) return;
        const data = await r.json();
        const hits = data.hits || [];
        if (!hits.length) {{
          const m = document.createElement('div');
          m.className = 'muted';
          m.textContent = '无匹配';
          out.appendChild(m);
          return;
        }}
        for (const h of hits) {{
          const a = document.createElement('a');
          a.href = '/runs/' + runId + '/file/' + encodeURIComponent(h.file);
          a.textContent = h.file + ':' + h.line + ' ' + h.snippet;
          out.appendChild(a);
        }}
      }}
      document.getElementById('btn').addEventListener('click', doSearch);
      document.getElementById('q').addEventListener('keydown', (e) => {{
        if (e.key === 'Enter') doSearch();
      }});
      loadHistory();
    </script>
  </body>
</html>"""
    return HTMLResponse(page)


def list_reports_from_disk(run: DiskRun) -> List[str]:
    from .storage import list_report_files
    return list_report_files(run)


@app.get("/api/history")
def history() -> JSONResponse:
    runs = list_runs()
    by_ticker: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for r in runs:
        manifest = read_manifest(r)
        decision = manifest.get("decision")
        by_ticker.setdefault(r.ticker, {}).setdefault(r.analysis_date, []).append(
            {
                "run_id": r.run_id,
                "decision": decision,
                "kind": "legacy" if is_legacy_run_id(r.run_id) else "run",
            }
        )
    payload: List[Dict[str, Any]] = []
    for ticker in sorted(by_ticker.keys()):
        dates_payload: List[Dict[str, Any]] = []
        for date in sorted(by_ticker[ticker].keys()):
            dates_payload.append({"date": date, "runs": by_ticker[ticker][date]})
        payload.append({"ticker": ticker, "dates": dates_payload})
    return JSONResponse({"tickers": payload})


@app.get("/api/history/ticker/{ticker}")
def history_by_ticker(ticker: str, returns: int = 0) -> JSONResponse:
    t = ticker.strip().upper()
    runs = [r for r in list_runs() if r.ticker.upper() == t]
    items: List[Dict[str, Any]] = []
    for r in runs:
        manifest = read_manifest(r)
        decision = manifest.get("decision")
        items.append(
            {
                "run_id": r.run_id,
                "analysis_date": r.analysis_date,
                "decision": decision,
                "kind": "legacy" if is_legacy_run_id(r.run_id) else "run",
                "detail_url": f"/runs/{r.run_id}/report",
                "legacy_url": f"/reports/{r.ticker}/{r.analysis_date}",
            }
        )
    items.sort(key=lambda x: (x["analysis_date"], x["run_id"]), reverse=True)

    if returns:
        items = _attach_returns(items, ticker=t)
    return JSONResponse({"ticker": t, "runs": items})


def _attach_returns(items: List[Dict[str, Any]], ticker: str) -> List[Dict[str, Any]]:
    try:
        import datetime as _dt
        import yfinance as yf
    except Exception:
        for it in items:
            it["return_pct"] = None
        return items

    def _parse_date(s: str) -> _dt.date:
        return _dt.datetime.strptime(s, "%Y-%m-%d").date()

    try:
        latest = yf.download(ticker, period="10d", interval="1d", progress=False)
        latest_close = None
        if getattr(latest, "empty", True) is False:
            try:
                latest_close = float(latest["Close"].dropna().iloc[-1])
            except Exception:
                latest_close = None
    except Exception:
        latest_close = None

    for it in items:
        it["return_pct"] = None
        it["price_start"] = None
        it["price_end"] = latest_close
        if not latest_close:
            continue
        try:
            d = _parse_date(str(it["analysis_date"]))
            start = _dt.datetime.combine(d, _dt.time.min)
            end = start + _dt.timedelta(days=7)
            hist = yf.download(ticker, start=start, end=end, interval="1d", progress=False)
            if getattr(hist, "empty", True):
                continue
            start_close = float(hist["Close"].dropna().iloc[0])
            it["price_start"] = start_close
            it["return_pct"] = round((latest_close - start_close) / start_close * 100.0, 2)
        except Exception:
            continue
    return items


@app.get("/api/history/runs/{run_id}/manifest")
def history_manifest(run_id: str) -> JSONResponse:
    run = _run_manager.get_run(run_id)
    if run and run.status == "done":
        return JSONResponse(
            {
                "run_id": run_id,
                "ticker": None,
                "analysis_date": None,
                "created_at": run.created_at,
                "decision": run.result.get("decision"),
                "results_dir": run.result.get("results_dir"),
                "reports": sorted(list((run.result.get("reports") or {}).keys())),
            }
        )
    disk = resolve_run(run_id)
    if not disk:
        raise HTTPException(status_code=404, detail="run not found")
    return JSONResponse(read_manifest(disk))


@app.get("/api/history/runs/{run_id}/reports.zip")
def history_zip(run_id: str) -> Response:
    disk = resolve_run(run_id)
    if not disk:
        run = _run_manager.get_run(run_id)
        if not run or run.status != "done":
            raise HTTPException(status_code=404, detail="run not found")
        disk = resolve_run(run_id)
        if not disk:
            raise HTTPException(status_code=409, detail="run not persisted")
    data = build_reports_zip(disk)
    headers = {
        "Content-Disposition": f'attachment; filename="reports_{run_id}.zip"'
    }
    return Response(content=data, media_type="application/zip", headers=headers)


@app.get("/api/history/runs/{run_id}/search")
def history_search(run_id: str, q: str) -> JSONResponse:
    disk = resolve_run(run_id)
    if not disk:
        raise HTTPException(status_code=404, detail="run not found")
    hits = search_reports(disk, q, limit=80)
    return JSONResponse({"run_id": run_id, "q": q, "hits": hits})


@app.get("/runs/{run_id}/file/{filename}")
def render_report_file(run_id: str, filename: str) -> HTMLResponse:
    disk = resolve_run(run_id)
    if not disk:
        raise HTTPException(status_code=404, detail="run not found")
    try:
        md = read_report_file(disk, filename)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="file not found")
    title = filename
    html = _md.render(md)
    page = f"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{title}</title>
    <style>
      body {{
        margin: 0;
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial;
        background: #0b1020;
        color: #e2e8f0;
      }}
      .wrap {{ max-width: 1000px; margin: 0 auto; padding: 18px; }}
      .top {{
        border: 1px solid #223055; background: #0f172a; border-radius: 10px;
        padding: 14px; margin-bottom: 14px;
      }}
      .title {{ font-size: 16px; font-weight: 700; margin: 0; }}
      a {{ color: #60a5fa; text-decoration: none; font-size: 12px; }}
      .md {{ border: 1px solid #223055; background: #0f172a; border-radius: 10px; padding: 14px; }}
      .md pre {{
        background: #0b1020; border: 1px solid #223055; border-radius: 10px;
        padding: 12px; overflow: auto;
      }}
      .md code {{
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Courier New", monospace;
        font-size: 12px;
      }}
      .md table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
      .md th, .md td {{ border: 1px solid #223055; padding: 8px; font-size: 12px; }}
      .md th {{ background: #0b1020; }}
    </style>
  </head>
  <body>
    <div class="wrap">
      <div class="top">
        <div class="title">{title}</div>
        <div style="margin-top:8px;">
          <a href="/runs/{run_id}/report">返回报告详情</a>
        </div>
      </div>
      <div class="md">{html}</div>
    </div>
  </body>
</html>"""
    return HTMLResponse(page)


@app.get("/reports/{ticker}/{analysis_date}")
def legacy_report_detail(ticker: str, analysis_date: str) -> HTMLResponse:
    run_id = legacy_run_id(ticker.strip().upper(), analysis_date.strip())
    return report_detail(run_id)


@app.get("/reports/{ticker}/{analysis_date}/file/{filename}")
def legacy_report_file(ticker: str, analysis_date: str, filename: str) -> HTMLResponse:
    run_id = legacy_run_id(ticker.strip().upper(), analysis_date.strip())
    return render_report_file(run_id, filename)
