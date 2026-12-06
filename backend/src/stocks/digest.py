"""Stock picks report: the shortlist, why each passed, and optional AI research.

``stocks run`` builds it (after refreshing data) and emails it to
``EMAIL_TO`` only, never to subscribers: with one recipient it is personal and
includes Screener.in data and personal research; with several recipients that
data is left out.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from html import escape
from typing import Any

from src import config
from src.stocks import load, shortlist, store
from src.stocks.screen import add_sector_pe

KEY_METRICS = (
    ("market_cap_cr", "Mcap", lambda v: f"₹{v:,.0f} Cr"),
    ("pe", "P/E", lambda v: f"{v:.1f}"),
    ("roce", "ROCE", lambda v: f"{v:.0f}%"),
    ("roe", "ROE", lambda v: f"{v:.0f}%"),
    ("profit_cagr_3y", "Profit 3y", lambda v: f"{v:.0f}%"),
    ("debt_to_equity", "D/E", lambda v: f"{v:.2f}"),
    ("promoter_holding", "Promoter", lambda v: f"{v:.0f}%"),
    ("promoter_change_1y", "Promoter Δ1y", lambda v: f"{v:+.1f} pts"),
    ("return_1y", "1y", lambda v: f"{v:+.0f}%"),
)
_VERDICT = {"Strong": ("#1B7F3B", "#ECFDF3"), "Watch": ("#B54708", "#FFFAEB"), "Avoid": ("#B42318", "#FEF3F2")}
_INK, _MUTED, _BORDER, _LINK = "#101828", "#667085", "#EAECF0", "#1D4ED8"


@dataclass
class Pick:
    stock: dict[str, Any]
    screens: list[str]
    research: dict[str, Any] | None = None  # H5 output
    research_at: str | None = None


@dataclass
class Report:
    picks: list[Pick]
    personal: bool
    generated_at: str
    notes: list[str] = field(default_factory=list)

    @property
    def researched(self) -> int:
        return sum(1 for p in self.picks if p.research)


def latest_assessment(symbol: str, *, personal: bool, max_age_days: float | None = None, db_path=None):
    """``(h5, finished_at)`` of the newest completed run, if fresh enough."""

    run = store.latest_research(symbol, personal=personal, db_path=db_path)
    if run and run["status"] != "done":
        run = run.get("latest_completed")
    if not run or run["status"] != "done":
        return None, None
    finished = run.get("finished_at")
    if max_age_days is not None and finished:
        age = datetime.now(UTC) - datetime.fromisoformat(finished)
        if age > timedelta(days=max_age_days):
            return None, None
    h5 = next((o["output"] for o in run["outputs"] if o["kind"] == "h5"), None)
    return h5, finished


def build_report(*, limit: int, personal: bool, db_path=None) -> Report:
    from src.stocks.research import passed_screens

    stocks = load(personal=personal, db_path=db_path)
    add_sector_pe(stocks)
    by_symbol = {s["symbol"]: s for s in stocks}
    picks = []
    for symbol in shortlist(limit, db_path=db_path):
        stock = by_symbol.get(symbol)
        if stock is None:
            continue
        h5, finished = latest_assessment(symbol, personal=personal, db_path=db_path)
        picks.append(Pick(stock, passed_screens(stock, stocks), h5, finished))
    return Report(picks=picks, personal=personal, generated_at=datetime.now(UTC).isoformat())


# --- Rendering -----------------------------------------------------------------


def _metrics(stock: dict[str, Any]) -> list[tuple[str, str]]:
    return [(label, fmt(stock[key])) for key, label, fmt in KEY_METRICS if stock.get(key) is not None]


def subject(report: Report) -> str:
    day = datetime.now(UTC).strftime("%d %b %Y")
    researched = f", {report.researched} researched" if report.researched else ""
    return f"Stock picks {day}: {len(report.picks)} stocks{researched}"


def render_text(report: Report) -> str:
    lines = [
        "Stock picks: stocks passing the most of this app's screens.",
        "Not investment advice. Check the annual report before acting.",
        "",
    ]
    for rank, pick in enumerate(report.picks, start=1):
        stock = pick.stock
        lines.append(f"{rank}. {stock['symbol']} — {stock['name']} ({stock.get('industry') or 'n/a'})")
        lines.append(f"   Passes: {', '.join(pick.screens) or 'none'}")
        lines.append("   " + " · ".join(f"{k} {v}" for k, v in _metrics(stock)))
        if pick.research:
            lines.append(f"   AI: {pick.research.get('verdict')} — {pick.research.get('conclusion')}")
            for strength in pick.research.get("strengths") or []:
                lines.append(f"     + {strength}")
            for risk in pick.research.get("risks") or []:
                lines.append(f"     - {risk}")
        lines.append(f"   {config.SITE_URL}/stocks/{stock['symbol']}")
        lines.append("")
    for note in report.notes:
        lines.append(f"Note: {note}")
    if report.personal:
        lines.append("Includes Screener.in data: for your personal use only, do not forward.")
    return "\n".join(lines)


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _card(rank: int, pick: Pick) -> str:
    stock = pick.stock
    url = f"{config.SITE_URL}/stocks/{stock['symbol']}"
    metrics = "".join(
        f'<td style="padding:4px 10px 4px 0;font-size:12px;color:{_MUTED};white-space:nowrap;">'
        f'{_e(k)}<br><b style="color:{_INK};font-size:13px;">{_e(v)}</b></td>'
        for k, v in _metrics(stock)
    )
    research = ""
    if pick.research:
        verdict = str(pick.research.get("verdict"))
        ink, tint = _VERDICT.get(verdict, (_INK, "#F2F4F7"))
        items = "".join(
            f'<li style="margin:2px 0;">{_e(t)}</li>' for t in pick.research.get("strengths") or []
        )
        risks = "".join(f'<li style="margin:2px 0;">{_e(t)}</li>' for t in pick.research.get("risks") or [])
        research = (
            f'<div style="margin-top:10px;padding:10px 12px;background:{tint};border-radius:8px;">'
            f'<b style="color:{ink};">AI: {_e(verdict)}</b>'
            f'<span style="color:{_MUTED};font-size:12px;"> · {_e((pick.research.get("confidence") or {}).get("level", ""))} confidence</span>'
            f'<p style="margin:6px 0;font-size:13px;color:{_INK};line-height:1.5;">{_e(pick.research.get("conclusion", ""))}</p>'
            f'<table role="presentation" width="100%"><tr>'
            f'<td valign="top" style="font-size:12px;color:{_INK};width:50%;"><b>Strengths</b><ul style="margin:4px 0;padding-left:18px;">{items}</ul></td>'
            f'<td valign="top" style="font-size:12px;color:{_INK};"><b>Risks</b><ul style="margin:4px 0;padding-left:18px;">{risks}</ul></td>'
            f"</tr></table></div>"
        )
    return (
        f'<tr><td style="padding:14px 24px;border-top:1px solid {_BORDER};">'
        f'<div style="font-size:15px;font-weight:600;color:{_INK};">{rank}. '
        f'<a href="{_e(url)}" style="color:{_LINK};text-decoration:none;">{_e(stock["symbol"])}</a> '
        f'<span style="font-weight:400;color:{_MUTED};">{_e(stock["name"])}</span></div>'
        f'<div style="font-size:12px;color:{_MUTED};margin:2px 0 6px;">{_e(stock.get("industry") or "")}'
        f' · passes {_e(", ".join(pick.screens) or "none")}</div>'
        f'<table role="presentation" cellpadding="0" cellspacing="0"><tr>{metrics}</tr></table>'
        f"{research}</td></tr>"
    )


def render_html(report: Report) -> str:
    from src.reporting.email_html import page

    header = (
        f'<p style="margin:0;font-size:14px;color:{_MUTED};">{len(report.picks)} stocks passing the most of '
        f"this app's screens (quality, value, growth, GARP, dividend, debt-free, momentum)"
        f"{f', {report.researched} with AI research' if report.researched else ''}.</p>"
    )
    rows = "".join(_card(rank, pick) for rank, pick in enumerate(report.picks, start=1))
    notes = "".join(f"{_e(n)}<br>" for n in report.notes)
    footer = notes + (
        "Includes Screener.in data, for your personal use only: please do not forward.<br>"
        if report.personal
        else ""
    )
    return page(
        "Stock picks",
        preheader=subject(report),
        header=header,
        rows=rows,
        footer=footer,
        disclaimer=(
            "Screens are rule-based on Yahoo Finance data, which has gaps; AI research can be "
            "wrong. This is for personal research, not investment advice."
        ),
    )


__all__ = ["Pick", "Report", "build_report", "latest_assessment", "render_html", "render_text", "subject"]
