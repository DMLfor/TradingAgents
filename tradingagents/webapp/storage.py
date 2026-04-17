import io
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from tradingagents.default_config import DEFAULT_CONFIG


@dataclass(frozen=True)
class DiskRun:
    run_id: str
    ticker: str
    analysis_date: str
    results_dir: Path
    reports_dir: Path


def _results_root() -> Path:
    return Path(str(DEFAULT_CONFIG.get("results_dir", "./results"))).resolve()


def is_legacy_run_id(run_id: str) -> bool:
    return run_id.startswith("legacy__")


def legacy_run_id(ticker: str, analysis_date: str) -> str:
    return f"legacy__{ticker}__{analysis_date}"


def parse_legacy_run_id(run_id: str) -> Tuple[str, str]:
    m = re.match(r"^legacy__(?P<ticker>[^_]+)__(?P<date>\d{4}-\d{2}-\d{2})$", run_id)
    if not m:
        raise ValueError("invalid legacy run id")
    return (m.group("ticker"), m.group("date"))


def resolve_run(run_id: str) -> Optional[DiskRun]:
    root = _results_root()
    if is_legacy_run_id(run_id):
        try:
            ticker, analysis_date = parse_legacy_run_id(run_id)
        except ValueError:
            return None
        results_dir = root / ticker / analysis_date
        reports_dir = results_dir / "reports"
        if reports_dir.exists() and reports_dir.is_dir():
            return DiskRun(
                run_id=run_id,
                ticker=ticker,
                analysis_date=analysis_date,
                results_dir=results_dir,
                reports_dir=reports_dir,
            )
        return None

    for p in root.rglob(run_id):
        if not p.is_dir():
            continue
        reports_dir = p / "reports"
        if reports_dir.exists() and reports_dir.is_dir():
            ticker = p.parent.parent.name if p.parent and p.parent.parent else ""
            analysis_date = p.parent.name if p.parent else ""
            return DiskRun(
                run_id=run_id,
                ticker=ticker,
                analysis_date=analysis_date,
                results_dir=p,
                reports_dir=reports_dir,
            )
    return None


def list_runs() -> List[DiskRun]:
    root = _results_root()
    runs: List[DiskRun] = []

    for ticker_dir in root.iterdir() if root.exists() else []:
        if not ticker_dir.is_dir():
            continue
        ticker = ticker_dir.name
        for date_dir in ticker_dir.iterdir():
            if not date_dir.is_dir():
                continue
            analysis_date = date_dir.name

            legacy_reports = date_dir / "reports"
            if legacy_reports.exists() and legacy_reports.is_dir():
                runs.append(
                    DiskRun(
                        run_id=legacy_run_id(ticker, analysis_date),
                        ticker=ticker,
                        analysis_date=analysis_date,
                        results_dir=date_dir,
                        reports_dir=legacy_reports,
                    )
                )

            for run_dir in date_dir.iterdir():
                if not run_dir.is_dir():
                    continue
                reports_dir = run_dir / "reports"
                if reports_dir.exists() and reports_dir.is_dir():
                    runs.append(
                        DiskRun(
                            run_id=run_dir.name,
                            ticker=ticker,
                            analysis_date=analysis_date,
                            results_dir=run_dir,
                            reports_dir=reports_dir,
                        )
                    )

    runs.sort(key=lambda r: (r.ticker, r.analysis_date, r.run_id))
    return runs


def safe_read_text(p: Path) -> str:
    raw = p.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gbk", errors="replace")


def read_manifest(run: DiskRun) -> Dict[str, Any]:
    manifest_path = run.results_dir / "manifest.json"
    if manifest_path.exists():
        return json.loads(safe_read_text(manifest_path))
    return {
        "run_id": run.run_id,
        "ticker": run.ticker,
        "analysis_date": run.analysis_date,
        "results_dir": str(run.results_dir),
    }


def list_report_files(run: DiskRun) -> List[str]:
    files = sorted([p.name for p in run.reports_dir.glob("*.md") if p.is_file()])
    return files


def read_report_file(run: DiskRun, filename: str) -> str:
    p = (run.reports_dir / filename).resolve()
    if p.parent != run.reports_dir.resolve():
        raise ValueError("invalid filename")
    if not p.exists() or not p.is_file():
        raise FileNotFoundError(filename)
    return safe_read_text(p)


def build_reports_zip(run: DiskRun) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for md in run.reports_dir.glob("*.md"):
            if md.is_file():
                zf.writestr(f"reports/{md.name}", md.read_bytes())
        for extra in ("final_state.json", "message_tool.log", "manifest.json"):
            p = run.results_dir / extra
            if p.exists() and p.is_file():
                zf.writestr(extra, p.read_bytes())
    return buf.getvalue()


def search_reports(run: DiskRun, query: str, limit: int = 50) -> List[Dict[str, Any]]:
    q = query.strip()
    if not q:
        return []
    results: List[Dict[str, Any]] = []

    for md_name in list_report_files(run):
        try:
            content = read_report_file(run, md_name)
        except Exception:
            continue
        lines = content.splitlines()
        for idx, line in enumerate(lines, start=1):
            if q.lower() in line.lower():
                snippet = line.strip()
                if len(snippet) > 240:
                    snippet = snippet[:240] + "..."
                results.append({"file": md_name, "line": idx, "snippet": snippet})
                if len(results) >= limit:
                    return results
    return results
