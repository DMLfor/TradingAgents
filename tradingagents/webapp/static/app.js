let configCache = null
let currentRunId = null
let eventSource = null
let reportSections = {}
let historyLoaded = false
let agentStatusMap = {}
let runStartedAt = null
let lastEventAt = null

function $(id) {
  return document.getElementById(id)
}

function setStatus(text) {
  $("statusLine").textContent = text || ""
}

function setRunPhase(text) {
  const el = $("runPhase")
  if (el) el.textContent = text || ""
}

function setLastActivity(text) {
  const el = $("lastActivity")
  if (el) el.textContent = text || ""
}

function setProgress(pct) {
  const bar = $("progressBar")
  const text = $("progressText")
  const v = Math.max(0, Math.min(100, Number(pct) || 0))
  if (bar) bar.style.width = `${v}%`
  if (text) text.textContent = `${v.toFixed(0)}%`
}

function appendLogLine(text) {
  const container = $("messages")
  const div = document.createElement("div")
  div.className = "line"
  div.textContent = text
  container.appendChild(div)
  container.scrollTop = container.scrollHeight
}

function renderAgents(agents) {
  const entries = Object.entries(agents || {})
  entries.sort((a, b) => a[0].localeCompare(b[0]))
  const lines = entries.map(([k, v]) => `${k}: ${v}`)
  $("agents").textContent = lines.join("\n")
}

function stageSpec() {
  return [
    { key: "analysts", title: "分析师", agents: ["Market Analyst", "Social Analyst", "News Analyst", "Fundamentals Analyst"] },
    { key: "research", title: "研究", agents: ["Bull Researcher", "Bear Researcher", "Research Manager"] },
    { key: "trading", title: "交易", agents: ["Trader"] },
    { key: "risk", title: "风控", agents: ["Aggressive Analyst", "Neutral Analyst", "Conservative Analyst"] },
    { key: "pm", title: "组合", agents: ["Portfolio Manager"] },
  ]
}

function computeStageStatus(agents, map) {
  const statuses = agents.map((a) => map[a]).filter(Boolean)
  if (!statuses.length) return "pending"
  const done = statuses.filter((s) => s === "completed").length
  if (done === statuses.length) return "completed"
  if (statuses.some((s) => s === "in_progress" || s === "completed")) return "in_progress"
  return "pending"
}

function firstActiveAgent(map) {
  const order = stageSpec().flatMap((s) => s.agents)
  for (const a of order) {
    if (map[a] === "in_progress") return a
  }
  for (const a of order) {
    if (map[a] === "pending") return a
  }
  return ""
}

function renderStages(map) {
  const box = $("stageCards")
  if (!box) return
  const stages = stageSpec()
  let html = ""
  for (const s of stages) {
    const st = computeStageStatus(s.agents, map)
    const active = firstActiveAgent(map)
    let detail = ""
    if (st === "completed") detail = "已完成"
    else if (st === "in_progress") detail = active ? `进行中：${active}` : "进行中"
    else detail = "等待中"
    html += `<div class="stage"><div class="stage-title"><span>${escapeHtml(s.title)}</span><span class="dot ${st}"></span></div><div class="stage-body">${escapeHtml(detail)}</div></div>`
  }
  box.innerHTML = html
}

function updateProgressUI() {
  const entries = Object.entries(agentStatusMap || {})
  const total = entries.length
  const completed = entries.filter(([, v]) => v === "completed").length
  const pct = total ? (completed / total) * 100 : 0
  setProgress(pct)
  renderStages(agentStatusMap || {})
  const active = firstActiveAgent(agentStatusMap || {})
  if (!total) {
    setRunPhase("未开始")
  } else if (completed === total) {
    setRunPhase("已完成")
  } else if (active) {
    setRunPhase(`进行中：${active}`)
  } else {
    setRunPhase("进行中")
  }
}

function renderStats(stats) {
  if (!stats) {
    $("stats").textContent = "-"
    return
  }
  let lines = [
    `llm_calls=${stats.llm_calls}  tool_calls=${stats.tool_calls}  tokens_in=${stats.tokens_in}  tokens_out=${stats.tokens_out}`,
  ]
  const by = stats.tokens_by_model || {}
  const models = Object.keys(by)
  models.sort((a, b) => {
    const ta = (by[a].tokens_in || 0) + (by[a].tokens_out || 0)
    const tb = (by[b].tokens_in || 0) + (by[b].tokens_out || 0)
    return tb - ta
  })
  for (const m of models.slice(0, 6)) {
    const v = by[m] || {}
    const tot = (v.tokens_in || 0) + (v.tokens_out || 0)
    lines.push(`${m}: calls=${v.llm_calls || 0} in=${v.tokens_in || 0} out=${v.tokens_out || 0} total=${tot}`)
  }
  $("stats").textContent = lines.join("\n")
}

function renderReport() {
  const order = [
    ["market_report", "市场分析"],
    ["sentiment_report", "社交情绪分析"],
    ["news_report", "新闻分析"],
    ["fundamentals_report", "基本面分析"],
    ["investment_plan", "研究团队决策"],
    ["trader_investment_plan", "交易团队计划"],
    ["final_trade_decision", "组合管理决策"],
  ]
  let parts = []
  for (const [k, title] of order) {
    const v = reportSections[k]
    if (v && String(v).trim()) {
      parts.push(`## ${title}\n\n${v}`)
    }
  }
  $("report").textContent = parts.length ? parts.join("\n\n") : ""
}

function buildAnalystCheckboxes(analysts, defaults) {
  const container = $("analystList")
  container.innerHTML = ""
  const selected = new Set((defaults && defaults.analysts) || [])
  for (const a of analysts) {
    const label = document.createElement("label")
    label.className = "chk"
    const input = document.createElement("input")
    input.type = "checkbox"
    input.value = a.value
    input.checked = selected.has(a.value)
    const span = document.createElement("span")
    span.textContent = a.label
    label.appendChild(input)
    label.appendChild(span)
    container.appendChild(label)
  }
}

function getSelectedAnalysts() {
  const inputs = $("analystList").querySelectorAll("input[type=checkbox]")
  const res = []
  inputs.forEach((i) => {
    if (i.checked) res.push(i.value)
  })
  return res
}

function updateProviderUI(provider) {
  const openai = provider === "openai"
  const anthropic = provider === "anthropic"
  const google = provider === "google"
  $("openaiEffortField").style.display = openai ? "block" : "none"
  $("anthropicEffortField").style.display = anthropic ? "block" : "none"
  $("googleThinkingField").style.display = google ? "block" : "none"
}

function setModelOptions(provider) {
  const models = (configCache && configCache.models && configCache.models[provider]) || { quick: [], deep: [] }
  const quickSelect = $("quickModel")
  const deepSelect = $("deepModel")

  function fill(select, opts) {
    select.innerHTML = ""
    if (!opts.length) {
      const o = document.createElement("option")
      o.value = ""
      o.textContent = "自定义/任意模型 ID"
      select.appendChild(o)
      return
    }
    for (const m of opts) {
      const o = document.createElement("option")
      o.value = m.value
      o.textContent = m.label
      select.appendChild(o)
    }
  }

  fill(quickSelect, models.quick)
  fill(deepSelect, models.deep)
}

function setBackendUrl(provider) {
  const url = configCache && configCache.backend_urls ? configCache.backend_urls[provider] : ""
  if (url !== undefined && url !== null) {
    $("backendUrl").value = url
  }
}

async function loadConfig() {
  const resp = await fetch("/api/config")
  const cfg = await resp.json()
  configCache = cfg

  const providerSelect = $("provider")
  providerSelect.innerHTML = ""
  for (const p of cfg.providers) {
    const opt = document.createElement("option")
    opt.value = p
    opt.textContent = (cfg.provider_display && cfg.provider_display[p]) || p
    providerSelect.appendChild(opt)
  }

  $("ticker").value = cfg.defaults.ticker || "SPY"

  const today = new Date()
  const yyyy = today.getFullYear()
  const mm = String(today.getMonth() + 1).padStart(2, "0")
  const dd = String(today.getDate()).padStart(2, "0")
  $("analysisDate").value = `${yyyy}-${mm}-${dd}`

  $("researchDepth").value = String(cfg.defaults.research_depth || 1)

  providerSelect.value = cfg.defaults.llm_provider || "kimi"
  updateProviderUI(providerSelect.value)
  setBackendUrl(providerSelect.value)
  setModelOptions(providerSelect.value)

  if (cfg.defaults.quick_think_llm) $("quickModel").value = cfg.defaults.quick_think_llm
  if (cfg.defaults.deep_think_llm) $("deepModel").value = cfg.defaults.deep_think_llm

  buildAnalystCheckboxes(cfg.analysts || [], cfg.defaults)

  providerSelect.addEventListener("change", (e) => {
    const p = e.target.value
    updateProviderUI(p)
    setBackendUrl(p)
    setModelOptions(p)
  })
}

function setActiveTab(tab) {
  const btns = document.querySelectorAll(".tab-btn")
  btns.forEach((b) => {
    const active = b.dataset.tab === tab
    b.classList.toggle("active", active)
    b.setAttribute("aria-selected", active ? "true" : "false")
  })
  const panels = document.querySelectorAll(".tab-panel")
  panels.forEach((p) => {
    p.classList.toggle("active", p.dataset.tab === tab)
  })
  if (tab === "history" && !historyLoaded) {
    historyLoaded = true
    loadHistory()
  }
}

function closeEventSource() {
  if (eventSource) {
    eventSource.close()
    eventSource = null
  }
}

async function startRun() {
  closeEventSource()
  reportSections = {}
  renderReport()
  $("messages").innerHTML = ""
  $("result").textContent = "-"
  $("stats").textContent = "-"
  $("agents").textContent = ""
  agentStatusMap = {}
  runStartedAt = Date.now()
  lastEventAt = Date.now()
  setStatus("正在创建任务...")
  setLastActivity("")
  updateProgressUI()

  const payload = {
    ticker: $("ticker").value.trim(),
    analysis_date: $("analysisDate").value.trim(),
    analysts: getSelectedAnalysts(),
    research_depth: Number($("researchDepth").value),
    llm_provider: $("provider").value,
    backend_url: $("backendUrl").value.trim() || null,
    quick_think_llm: $("quickModel").value || null,
    deep_think_llm: $("deepModel").value || null,
    openai_reasoning_effort: $("openaiEffort").value || null,
    anthropic_effort: $("anthropicEffort").value || null,
    google_thinking_level: $("googleThinking").value || null,
  }

  const resp = await fetch("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  })

  if (!resp.ok) {
    const txt = await resp.text()
    setStatus("创建失败")
    appendLogLine(txt)
    return
  }

  const { run_id } = await resp.json()
  currentRunId = run_id
  setStatus(`运行中: ${run_id}`)
  $("stopBtn").disabled = false

  eventSource = new EventSource(`/api/runs/${run_id}/events`)
  eventSource.onmessage = (ev) => {
    try {
      const data = JSON.parse(ev.data)
      handleEvent(data)
    } catch (e) {
      appendLogLine(String(ev.data))
    }
  }
  eventSource.addEventListener("error", () => {
    setStatus("事件流已断开")
    $("stopBtn").disabled = true
    closeEventSource()
  })
}

function handleEvent(ev) {
  if (!ev || !ev.type) return
  lastEventAt = Date.now()

  if (ev.type === "start") {
    agentStatusMap = ev.agents || {}
    renderAgents(agentStatusMap)
    updateProgressUI()
    appendLogLine(`[System] 已开始分析 ${ev.ticker} (${ev.analysis_date})`)
    setLastActivity(`开始：${ev.ticker} ${ev.analysis_date}`)
    return
  }

  if (ev.type === "message") {
    appendLogLine(`${ev.timestamp} [${ev.message_type}] ${ev.content}`)
    const c = String(ev.content || "").replaceAll("\n", " ")
    setLastActivity(`${ev.message_type}: ${c.slice(0, 80)}${c.length > 80 ? "..." : ""}`)
    return
  }

  if (ev.type === "tool_call") {
    appendLogLine(`${ev.timestamp} [Tool] ${ev.tool_name} ${JSON.stringify(ev.args || {})}`)
    setLastActivity(`Tool: ${ev.tool_name}`)
    return
  }

  if (ev.type === "status") {
    agentStatusMap = agentStatusMap || {}
    agentStatusMap[ev.agent] = ev.status
    renderAgents(agentStatusMap)
    updateProgressUI()
    return
  }

  if (ev.type === "report") {
    reportSections[ev.section] = ev.content
    renderReport()
    setLastActivity(`报告更新：${ev.section}`)
    return
  }

  if (ev.type === "stats") {
    renderStats(ev.stats)
    return
  }

  if (ev.type === "retry") {
    const n = ev.attempt || 1
    const m = ev.max_attempts || 1
    const d = ev.delay_sec || 0
    appendLogLine(`[System] 触发限流，准备第 ${n}/${m} 次重试，等待 ${d}s`)
    setStatus(`限流重试中：${n}/${m}（${d}s）`)
    setLastActivity(`限流重试：${d}s`)
    return
  }

  if (ev.type === "done") {
    const res = ev.result || {}
    const decision = res.decision || ""
    const dir = res.results_dir || ""
    const link = currentRunId ? `/runs/${currentRunId}/report` : ""
    const zip = currentRunId ? `/api/history/runs/${currentRunId}/reports.zip` : ""
    $("result").innerHTML = `decision=${escapeHtml(decision)}<br/>results_dir=${escapeHtml(dir)}${link ? `<br/><a href="${link}" target="_blank" rel="noopener noreferrer">查看报告详情</a>` : ""}${zip ? `<br/><a href="${zip}" target="_blank" rel="noopener noreferrer">下载报告 zip</a>` : ""}`
    setStatus("已完成")
    updateProgressUI()
    $("stopBtn").disabled = true
    closeEventSource()
    return
  }

  if (ev.type === "error") {
    $("result").textContent = `error=${ev.error || ""}`
    setStatus("运行失败")
    updateProgressUI()
    $("stopBtn").disabled = true
    closeEventSource()
    return
  }
}

window.addEventListener("DOMContentLoaded", async () => {
  await loadConfig()
  $("startBtn").addEventListener("click", startRun)
  $("stopBtn").addEventListener("click", () => {
    $("stopBtn").disabled = true
    setStatus("已停止订阅")
    closeEventSource()
  })
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.addEventListener("click", () => setActiveTab(b.dataset.tab))
  })
  setActiveTab("run")

  const openLegacyBtn = $("openLegacyBtn")
  if (openLegacyBtn) {
    openLegacyBtn.addEventListener("click", () => {
      const t = ($("legacyTicker").value || "").trim().toUpperCase()
      const d = ($("legacyDate").value || "").trim()
      if (!t || !d) return
      const url = `/reports/${encodeURIComponent(t)}/${encodeURIComponent(d)}`
      window.open(url, "_blank", "noopener,noreferrer")
    })
  }

  const loadTickerBtn = $("loadTickerBtn")
  if (loadTickerBtn) {
    loadTickerBtn.addEventListener("click", loadTickerRuns)
  }

  setInterval(() => {
    const el = $("runElapsed")
    if (!el) return
    if (!runStartedAt) {
      el.textContent = ""
      return
    }
    const ms = Date.now() - runStartedAt
    const s = Math.floor(ms / 1000)
    const mm = String(Math.floor(s / 60)).padStart(2, "0")
    const ss = String(s % 60).padStart(2, "0")
    el.textContent = `${mm}:${ss}`
  }, 500)
})

function escapeHtml(s) {
  return String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;")
}

async function loadHistory() {
  const el = $("historyTree")
  if (!el) return
  el.textContent = "加载中..."
  try {
    const r = await fetch("/api/history")
    if (!r.ok) {
      el.textContent = "加载失败"
      return
    }
    const data = await r.json()
    el.innerHTML = renderHistoryTreeHtml(data)
    populateTickerSelect(data)
  } catch (e) {
    el.textContent = "加载失败"
  }
}

function renderHistoryTreeHtml(data) {
  const tickers = (data && data.tickers) || []
  if (!tickers.length) return "<div>暂无历史记录</div>"
  let html = ""
  for (const t of tickers) {
    html += `<div class="mono small" style="color:#94a3b8; margin-top:8px;">${escapeHtml(t.ticker)}</div>`
    for (const d of t.dates || []) {
      html += `<div class="mono small" style="color:#94a3b8; margin-left:8px;">${escapeHtml(d.date)}</div>`
      for (const ru of d.runs || []) {
        const runId = ru.run_id
        const decision = normalizeDecision(ru.decision || "")
        const badge = renderDecisionBadge(decision)
        const href = `/runs/${encodeURIComponent(runId)}/report`
        html += `<div style="margin-left:16px;">${badge}<a href="${href}" target="_blank" rel="noopener noreferrer">${escapeHtml(runId)}</a></div>`
      }
    }
  }
  return html
}

function normalizeDecision(s) {
  const v = String(s || "").trim().toUpperCase()
  if (v === "BUY" || v === "OVERWEIGHT") return "BUY"
  if (v === "HOLD") return "HOLD"
  if (v === "SELL" || v === "UNDERWEIGHT") return "SELL"
  return ""
}

function renderDecisionBadge(decision) {
  if (!decision) return `<span class="badge unknown">—</span>`
  const cls = decision.toLowerCase()
  return `<span class="badge ${cls}">${escapeHtml(decision)}</span>`
}

function populateTickerSelect(history) {
  const sel = $("tickerSelect")
  if (!sel) return
  sel.innerHTML = ""
  const tickers = (history && history.tickers) || []
  for (const t of tickers) {
    const o = document.createElement("option")
    o.value = t.ticker
    o.textContent = t.ticker
    sel.appendChild(o)
  }
}

async function loadTickerRuns() {
  const sel = $("tickerSelect")
  const box = $("tickerRuns")
  if (!sel || !box) return
  const t = (sel.value || "").trim()
  if (!t) return
  const wantReturns = ($("returnsToggle") && $("returnsToggle").value === "1") ? 1 : 0
  box.textContent = "加载中..."
  try {
    const r = await fetch(`/api/history/ticker/${encodeURIComponent(t)}?returns=${wantReturns}`)
    if (!r.ok) {
      box.textContent = "加载失败"
      return
    }
    const data = await r.json()
    box.innerHTML = renderTickerRunsTable(data)
  } catch (e) {
    box.textContent = "加载失败"
  }
}

function renderTickerRunsTable(data) {
  const runs = (data && data.runs) || []
  if (!runs.length) return "<div>暂无记录</div>"
  let html = "<table><thead><tr><th>日期</th><th>建议</th><th>收益%</th><th>查看</th></tr></thead><tbody>"
  for (const r of runs) {
    const decision = normalizeDecision(r.decision || "")
    const badge = renderDecisionBadge(decision)
    const rp = r.return_pct === null || r.return_pct === undefined ? "" : String(r.return_pct)
    const href = r.kind === "legacy" ? r.legacy_url : r.detail_url
    html += `<tr><td class="mono">${escapeHtml(r.analysis_date)}</td><td>${badge}</td><td class="mono">${escapeHtml(rp)}</td><td><a href="${href}" target="_blank" rel="noopener noreferrer">详情</a></td></tr>`
  }
  html += "</tbody></table>"
  return html
}
