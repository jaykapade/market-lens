"""AI research for a listed stock: our numbers first, the web only for the gaps.

    facts       D-facts from data we already hold: Yahoo ratios, results and
                price, industry peers, our screens, and (personal runs only)
                Screener.in history, shareholding and cash flow
    gather      the researcher searches the web ONLY for what those cannot
                answer: business, management commentary, news, governance,
                pledge, and any metric we are missing. Skipped (with a note)
                when web research is off or fails
    analyse     shared with IPO research: H1–H4, citation gate, verifier,
                challenger, H5 (src/research/orchestrator.py)

Our numbers are never re-fetched or overridden: the prompts say D-facts win
over web figures, and the verifier sees both. Runs that used Screener.in data
are marked ``personal`` and only shown to personal requests.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from src.llm.base import LLMError, LLMMessage
from src.llm.providers import is_cloud_provider
from src.research.gather import render_facts
from src.research.orchestrator import (
    STAGES,
    ResearchError,
    Subject,
    _hash_messages,
    analyse,
)
from src.research.prompts import PerspectiveSpec
from src.research.schemas import Fact, GatherResult
from src.stocks import load, screener, statements, store, yahoo
from src.stocks.screen import FIELDS, PRESETS, add_sector_pe, run_screen, uses_screener

if TYPE_CHECKING:
    from src.llm import LLMClient

logger = logging.getLogger(__name__)

PROMPT_VERSION = "stock-research-v1"
PEERS = 5

_GUARDRAILS = (
    "You are part of an Indian listed-stock research tool. You are not a "
    "financial adviser: never tell anyone to buy, sell or hold. Use only the "
    "evidence you are given; if something is not in the evidence, say it is "
    "missing instead of guessing. Facts tagged 'database' are this app's own "
    "figures (Yahoo Finance or Screener.in): when a web fact gives a different "
    "number for the same item, prefer the database figure and mention the "
    "conflict. Return JSON only, matching the requested schema."
)

GATHER_SYSTEM = (
    "You are a meticulous equity research assistant filling GAPS in what a "
    "research tool already knows about an Indian listed company. The tool "
    "already holds its financial statements, ratios, price data and peers: do "
    "not search for those again. Search and read pages only for the items you "
    "are asked for. Source priority: (1) the company's annual report, results "
    "press releases, investor presentations and earnings-call transcripts, "
    "NSE/BSE filings and SEBI; (2) credit rating agencies; (3) reputable "
    "financial media. Rules: every fact must come from a page you opened or a "
    "search result you can cite, with its URL; one claim per fact with the "
    "figure and period where relevant; prefer the last 12 months; no opinions, "
    "ratings or recommendations; list what you could not find under gaps. "
    "Return JSON only."
)

ALWAYS_SEARCH = (
    "business: what the company does, main segments and their revenue share, "
    "key products, customers and geographies, competitive position",
    "management commentary: guidance, demand outlook, margin outlook and capex "
    "plans from the latest results, investor presentation or earnings call",
    "news: material events in the last 12 months (orders, acquisitions, "
    "management changes, plant issues, regulatory actions)",
    "governance: promoter pledge %, auditor changes or qualifications, SEBI or "
    "exchange actions, related-party transactions, contingent liabilities, "
    "credit rating and recent rating actions",
)

FINANCIAL_SEARCH = (
    "bank/NBFC metrics for the latest quarter: gross and net NPA %, net "
    "interest margin, CASA ratio (banks), capital adequacy, credit cost, loan "
    "growth"
)

PERSPECTIVES: tuple[PerspectiveSpec, ...] = (
    PerspectiveSpec(
        "h1",
        "Business quality",
        "What the company does and how it makes money; segments, customers and "
        "geography; competitive advantages and market position; industry "
        "tailwinds or headwinds; management execution versus past guidance. "
        "Conclude on the durability of the franchise.",
    ),
    PerspectiveSpec(
        "h2",
        "Financial quality",
        "Growth of sales and profit over 3, 5 and 10 years where available; "
        "margin trend; ROCE/ROE level and trend; debt and interest cover; "
        "whether profits turn into operating cash; latest quarters versus the "
        "trend. For banks and NBFCs use ROE, asset quality and margins instead "
        "of ROCE and debt. Conclude on earnings quality and resilience.",
    ),
    PerspectiveSpec(
        "h3",
        "Valuation",
        "P/E, P/B and PEG against the industry median and the listed peers; "
        "price trend and distance from the 52-week high; whether growth and "
        "returns justify the multiple. Conclude: cheap, fair or expensive "
        "versus peers and its own quality, with what is priced in.",
    ),
    PerspectiveSpec(
        "h4",
        "Risks and governance",
        "Rank the risks: promoter selling or pledging, institutional exits, "
        "governance or auditor issues, regulatory actions, leverage, customer "
        "or commodity concentration, cyclicality, and anything the numbers or "
        "news flag. Conclude with severity.",
    ),
)

PERSPECTIVE_SYSTEM = (
    _GUARDRAILS
    + " You write ONE perspective of a multi-perspective review and work in "
    "isolation. Every evidence point must cite the ids of the facts that "
    "support it (e.g. D3, W2); points without valid citations are discarded. "
    "Facts tagged 'secondary' are less reliable than 'official', 'exchange' "
    "or 'database' ones; say so when a point rests only on secondary sources. "
    "Be brief: at most 5 evidence points, each one short sentence with the "
    "key figure; a conclusion of one or two sentences; at most 3 missing-"
    "information items. Keep only the points that matter most."
)

VERIFIER_SYSTEM = (
    _GUARDRAILS + " You are the independent verifier. You receive findings written by "
    "another analyst and the same evidence. Check each finding against the "
    "cited facts and the rest of the evidence, and check any figure against "
    "the database facts. Use 'agree' only when the evidence clearly supports "
    "it, 'disagree' when the evidence points the other way, and "
    "'unsupported' when the cited facts do not establish it. Be willing to "
    "disagree. Review every finding id you are given."
)

CHALLENGER_SYSTEM = (
    _GUARDRAILS + " You adjudicate disputes between an analyst's finding and a "
    "verifier's objection, using only the evidence. Rule 'uphold_finding', "
    "'uphold_verifier' or 'unresolved' (when the evidence cannot settle it), "
    "with a reason."
)

SYNTHESIS_SYSTEM = (
    _GUARDRAILS + " You write the overall assessment (H5) of the stock as a "
    "long-term investment candidate. Synthesise the four perspectives, the "
    "dispute log and this app's rule-based screen result. Findings that were "
    "disputed and not upheld must not drive the verdict. The screen result is "
    "computed independently and shown beside your verdict; explain any "
    "disagreement with it. Verdict meanings: Strong = quality business, sound "
    "financials and a valuation that does not already price in perfection, "
    "with manageable risks; Watch = mixed or incomplete evidence, or a good "
    "business at a stretched price; Avoid = material red flags or clearly "
    "weak evidence. Give exactly three strengths and three risks."
)


class StockFactPack(BaseModel):
    """Everything the perspectives may know about one stock."""

    symbol: str
    name: str
    facts: list[Fact]
    gaps: list[str] = Field(default_factory=list)
    searched_for: list[str] = Field(default_factory=list)
    web_used: bool = False
    personal: bool = False
    rhp_url: str | None = None  # unused; keeps the IPO fact-list UI happy
    gathered_at: str

    def ids(self) -> set[str]:
        return {fact.id for fact in self.facts}


# --- Facts we already have ---------------------------------------------------


def _fmt(value: Any, unit: str) -> str:
    if unit == "₹":
        return f"₹{value:,.2f}"
    if unit == "₹ Cr":
        return f"₹{value:,.0f} Cr"
    if unit == "%":
        return f"{value:.1f}%"
    return f"{value:.2f}x"


def _fy(period: str) -> str:
    year, month = int(period[:4]), int(period[5:7])
    return f"FY{str(year if month <= 3 else year + 1)[-2:]}"


def _series(points: list[dict], key: str, label: Callable[[str], str]) -> str | None:
    values = [(label(p["period"]), p[key]) for p in points if p.get(key) is not None]
    return ", ".join(f"{period} {value:,.0f}" for period, value in values) or None


def passed_screens(stock: dict[str, Any], stocks: list[dict[str, Any]]) -> list[str]:
    """Presets the stock passes, screened against the whole list.

    The full list matters: ``run_screen`` recomputes industry-median P/E from
    the stocks it is given.
    """

    passed = []
    for preset in PRESETS.values():
        if uses_screener(preset) and not stock.get("screener_fetched_at"):
            continue
        result = run_screen(stocks, preset=preset.key, limit=len(stocks))
        if any(s["symbol"] == stock["symbol"] for s in result.items):
            passed.append(preset.label)
    return passed


def known_facts(
    stock: dict[str, Any],
    *,
    stocks: list[dict[str, Any]],
    yahoo_raw: dict[str, Any] | None,
    screener_raw: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Facts from this app's own data, before any web search."""

    facts: list[dict[str, Any]] = []
    yahoo_src = "Yahoo Finance (this app)"
    screener_src = "Screener.in (this app, personal)"
    as_of = stock.get("fetched_at")

    def add(category, claim, value, *, period=None, source=yahoo_src, when=as_of):
        facts.append(
            {
                "category": category,
                "claim": claim,
                "value": value,
                "period": period,
                "source_title": source,
                "as_of": when,
            }
        )

    identity = ", ".join(x for x in (stock.get("sector"), stock.get("industry")) if x)
    if identity:
        add("business", "Sector and industry", identity)

    categories = {
        "price": "valuation", "market_cap_cr": "valuation", "pe": "valuation",
        "pb": "valuation", "peg": "valuation", "dividend_yield": "valuation",
        "return_1y": "market", "from_52w_high": "market",
    }
    for key, field in FIELDS.items():
        if field.group != "core" or key == "pe_vs_sector":
            continue
        value = stock.get(key)
        if value is None:
            continue
        source = yahoo_src
        label = field.label
        if key == "promoter_holding":
            if stock.get("screener_fetched_at"):
                source, label = screener_src, "Promoter holding (latest quarter)"
            else:
                label = "Insider holding (Yahoo; approximates promoters)"
        add(categories.get(key, "financials"), label, _fmt(value, field.unit), source=source)

    if stock.get("pe_vs_sector") is not None and stock.get("sector_pe"):
        add(
            "valuation",
            "P/E relative to the industry median P/E",
            f"{stock['pe_vs_sector']:.2f}x (median {stock['sector_pe']:.1f})",
        )

    annual, quarterly, source = statements.results(yahoo_raw, screener_raw)
    stmt_src = screener_src if source == "screener" else yahoo_src
    when = stock.get("screener_fetched_at") if source == "screener" else as_of
    for key, label in (
        ("revenue_cr", "Revenue by fiscal year (₹ Cr)"),
        ("operating_income_cr", "Operating profit by fiscal year (₹ Cr)"),
        ("net_income_cr", "Net profit by fiscal year (₹ Cr)"),
    ):
        text = _series(annual, key, _fy)
        if text:
            add("financials", label, text, source=stmt_src, when=when)
    recent = quarterly[-5:]
    for key, label in (("revenue_cr", "Quarterly revenue (₹ Cr)"), ("net_income_cr", "Quarterly net profit (₹ Cr)")):
        text = _series(recent, key, lambda p: p[:7])
        if text:
            add("financials", label, text, source=stmt_src, when=when)

    if stock.get("screener_fetched_at") and screener_raw:
        _screener_facts(stock, screener_raw, add, screener_src)

    industry = stock.get("industry")
    peers = sorted(
        (s for s in stocks if industry and s.get("industry") == industry and s["symbol"] != stock["symbol"] and s.get("price") is not None),
        key=lambda s: -(s.get("market_cap_cr") or 0),
    )[:PEERS]
    for peer in peers:
        parts = [
            f"{FIELDS[k].label} {_fmt(peer[k], FIELDS[k].unit)}"
            for k in ("market_cap_cr", "pe", "pb", "roe", "roce", "profit_cagr_3y")
            if peer.get(k) is not None
        ]
        add("peers", f"Peer {peer['symbol']} ({peer['name']})", "; ".join(parts), when=peer.get("fetched_at"))

    passed = passed_screens(stock, stocks)
    add(
        "market",
        "This app's rule-based screens passed",
        ", ".join(passed) if passed else "none",
        source="This app",
    )
    return facts


def _screener_facts(stock, raw, add, source) -> None:
    when = stock.get("screener_fetched_at")
    tables = raw.get("tables") or {}
    holding = tables.get("shareholding") or {}
    periods = (holding.get("periods") or [])[-5:]
    for holder, values in (holding.get("rows") or {}).items():
        if holder == "No. of Shareholders":
            continue
        shown = values[-len(periods):] if periods else []
        pairs = [f"{p} {v:.2f}%" for p, v in zip(periods, shown, strict=False) if v is not None]
        if pairs:
            add("market", f"{holder} shareholding by quarter", ", ".join(pairs), source=source, when=when)
    for title, ranges in (raw.get("growth") or {}).items():
        text = ", ".join(f"{k}: {v:g}%" for k, v in ranges.items() if v is not None)
        if text:
            add("financials", title, text, source=source, when=when)
    for section, row, label in (
        ("cash-flow", "Cash from Operating Activity", "Operating cash flow by year (₹ Cr)"),
        ("cash-flow", "Free Cash Flow", "Free cash flow by year (₹ Cr)"),
        ("balance-sheet", "Borrowings", "Borrowings by year (₹ Cr)"),
        ("balance-sheet", "Borrowing", "Borrowings by year (₹ Cr)"),
        ("ratios", "Debtor Days", "Debtor days by year"),
        ("ratios", "ROCE %", "ROCE % by year"),
        ("ratios", "ROE %", "ROE % by year"),
    ):
        table = tables.get(section) or {}
        values = (table.get("rows") or {}).get(row)
        if not values:
            continue
        pairs = [
            f"{p} {v:,.0f}" for p, v in list(zip(table.get("periods") or [], values, strict=False))[-6:] if v is not None
        ]
        if pairs:
            add("financials", label, ", ".join(pairs), source=source, when=when)
    for key in ("cfo_to_profit_5y", "promoter_change_1y", "fii_change_1y"):
        value = stock.get(key)
        if value is not None:
            unit = "x" if key == "cfo_to_profit_5y" else " pts"
            add("financials" if key.startswith("cfo") else "market", FIELDS[key].label, f"{value:g}{unit}", source=source, when=when)


def search_list(stock: dict[str, Any]) -> list[str]:
    """What the web researcher should look for: qualitative items + our gaps."""

    items = list(ALWAYS_SEARCH)
    if stock.get("is_financial"):
        items.append(FINANCIAL_SEARCH)
    if not stock.get("screener_fetched_at"):
        items.append(
            "shareholding pattern: promoter, FII and DII holding for the last "
            "4 quarters"
        )
    missing = [
        FIELDS[k].label
        for k in ("pe", "roe", "roce", "debt_to_equity", "revenue_cagr_3y", "profit_cagr_3y")
        if stock.get(k) is None and not (stock.get("is_financial") and k in ("roce", "debt_to_equity"))
    ]
    if missing:
        items.append("figures this app is missing: " + ", ".join(missing))
    return items


def build_gather_messages(stock: dict[str, Any], known: str, items: list[str]) -> list[LLMMessage]:
    user = (
        f"Company: {stock['name']} (NSE: {stock['symbol']})\n"
        f"Sector: {stock.get('sector') or 'unknown'}; industry: {stock.get('industry') or 'unknown'}\n\n"
        "Already known to the tool (do NOT search for these again):\n"
        f"{known}\n\n"
        "Search the web ONLY for:\n" + "\n".join(f"- {item}" for item in items)
        + "\n\nMake sure every fact is about this exact listed company."
    )
    return [LLMMessage("system", GATHER_SYSTEM), LLMMessage("user", user)]


# --- Run -------------------------------------------------------------------------


def run_stock_research(
    symbol: str,
    *,
    client: LLMClient,
    personal: bool = False,
    web: bool = True,
    db_path: store.DbPath = None,
    run_id: int | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> int:
    """Research one stock and store every output; returns the run id.

    ``personal`` includes Screener.in data (when enabled and fetched) and marks
    the run personal. ``web=False`` analyses our own numbers only.
    """

    symbol = symbol.upper()
    stocks = load(personal=personal, db_path=db_path)
    add_sector_pe(stocks)
    stock = next((s for s in stocks if s["symbol"] == symbol), None)
    if stock is None:
        raise ResearchError(f"{symbol} is not in the NSE list")
    if stock.get("price") is None:
        raise ResearchError(f"No data for {symbol} yet; run `stocks refresh --symbols {symbol}` first")
    if not client.for_role("analyst").enabled:
        raise ResearchError("AI is disabled (set LLM_ENABLED=true)")

    uses_personal = bool(personal and stock.get("screener_fetched_at"))
    if run_id is None:
        run_id = store.create_research_run(
            symbol, personal=uses_personal, prompt_version=PROMPT_VERSION, db_path=db_path
        )
    else:  # queued by the API before we knew whether Screener data exists
        store.update_research_run(run_id, personal=uses_personal, db_path=db_path)

    def stage(name: str) -> None:
        store.update_research_run(run_id, status="running", stage=name, db_path=db_path)
        if on_stage:
            on_stage(name)

    def save(kind, output, response, messages, *, citations=None, confidence=None):
        usage = response.usage if response is not None else None
        store.save_research_output(
            run_id,
            kind=kind,
            output=output,
            prompt_version=PROMPT_VERSION,
            provider=response.provider if response else None,
            model=response.model if response else None,
            input_hash=_hash_messages(messages) if messages else None,
            citations=citations,
            confidence=confidence,
            input_tokens=usage.input_tokens if usage else None,
            output_tokens=usage.output_tokens if usage else None,
            data_left_machine=bool(response and is_cloud_provider(response.provider)),
            db_path=db_path,
        )

    try:
        _run(stock, stocks, client=client, web=web, uses_personal=uses_personal, stage=stage, save=save, db_path=db_path)
    except BaseException as exc:
        error = "interrupted" if not isinstance(exc, Exception) else (str(exc) or type(exc).__name__)
        store.update_research_run(run_id, status="failed", error=error, db_path=db_path)
        if isinstance(exc, Exception) and not isinstance(exc, ResearchError):
            logger.exception("Stock research run %s for %s failed", run_id, symbol)
            raise ResearchError(error) from exc
        raise
    store.update_research_run(run_id, status="done", stage="done", db_path=db_path)
    if on_stage:
        on_stage("done")
    return run_id


def _run(stock, stocks, *, client, web, uses_personal, stage, save, db_path) -> None:
    stage("gather")
    yahoo_raw = store.get_raw(stock["symbol"], yahoo.SOURCE, db_path=db_path)
    screener_raw = (
        store.get_raw(stock["symbol"], screener.SOURCE, db_path=db_path) if uses_personal else None
    )
    own = known_facts(stock, stocks=stocks, yahoo_raw=yahoo_raw, screener_raw=screener_raw)
    own_facts = [Fact(id=f"D{i}", source_type="database", **f) for i, f in enumerate(own, start=1)]
    gathered_at = datetime.now(UTC).isoformat()
    items = search_list(stock)
    notes: list[str] = []
    web_facts: list[Fact] = []
    gaps: list[str] = []
    gather_response = None
    gather_messages = None

    if web:
        known = render_facts(StockFactPack(symbol=stock["symbol"], name=stock["name"], facts=own_facts, gathered_at=gathered_at))
        gather_messages = build_gather_messages(stock, known, items)
        try:
            gather_response = client.for_role("researcher").generate(
                gather_messages, response_schema=GatherResult, prompt_version=PROMPT_VERSION
            )
            result: GatherResult = gather_response.parsed
            seen: set[tuple[str, str]] = set()
            for item in result.facts:
                key = (item.claim.strip().lower(), (item.value or "").strip().lower())
                if key in seen:
                    continue
                seen.add(key)
                web_facts.append(Fact(id=f"W{len(web_facts) + 1}", as_of=gathered_at, **item.model_dump()))
            gaps = result.gaps
        except LLMError as exc:
            notes.append(f"web research unavailable, analysed this app's data only: {exc}")
    else:
        notes.append("web research skipped; analysed this app's data only")

    pack = StockFactPack(
        symbol=stock["symbol"],
        name=stock["name"],
        facts=[*own_facts, *web_facts],
        gaps=gaps,
        searched_for=items if web else [],
        web_used=bool(web_facts),
        personal=uses_personal,
        gathered_at=gathered_at,
    )
    save(
        "facts",
        pack,
        gather_response,
        gather_messages,
        citations=sorted({f.source_url for f in pack.facts if f.source_url}),
    )

    passed = next((f.value for f in own_facts if f.claim == "This app's rule-based screens passed"), "none")
    analyse(
        Subject(
            label="Stock",
            name=f"{stock['name']} (NSE: {stock['symbol']})",
            prompt_version=PROMPT_VERSION,
            perspectives=PERSPECTIVES,
            perspective_system=PERSPECTIVE_SYSTEM,
            verifier_system=VERIFIER_SYSTEM,
            challenger_system=CHALLENGER_SYSTEM,
            synthesis_system=SYNTHESIS_SYSTEM,
            deterministic=f"passes this app's screens: {passed}",
        ),
        facts_text=render_facts(pack),
        valid_ids=pack.ids(),
        client=client,
        save=save,
        stage=stage,
        notes=notes,
    )


# --- Background jobs for the API -------------------------------------------------


class StockResearchJobs:
    """One worker thread; at most one active run per stock."""

    def __init__(self, client: LLMClient, *, db_path: store.DbPath = None) -> None:
        self.client = client
        self.db_path = db_path
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stock-research")
        self._lock = threading.Lock()

    def submit(self, symbol: str, *, personal: bool) -> dict[str, Any]:
        symbol = symbol.upper()
        with self._lock:
            active = store.active_research_run(symbol, db_path=self.db_path)
            if active is not None:
                return active
            run_id = store.create_research_run(
                symbol, personal=personal, prompt_version=PROMPT_VERSION, db_path=self.db_path
            )
        self._executor.submit(self._execute, symbol, run_id, personal)
        run = store.get_research_run(run_id, db_path=self.db_path)
        assert run is not None
        return run

    def _execute(self, symbol: str, run_id: int, personal: bool) -> None:
        try:
            run_stock_research(
                symbol, client=self.client, personal=personal, db_path=self.db_path, run_id=run_id
            )
        except ResearchError as exc:
            logger.warning("Stock research run %s failed: %s", run_id, exc)
        except Exception:  # noqa: BLE001 - keep the worker alive
            logger.exception("Unexpected error in stock research run %s", run_id)
            store.update_research_run(run_id, status="failed", error="unexpected error", db_path=self.db_path)

    def shutdown(self, *, wait: bool = False) -> None:
        self._executor.shutdown(wait=wait, cancel_futures=True)


__all__ = [
    "PROMPT_VERSION",
    "STAGES",
    "StockResearchJobs",
    "known_facts",
    "passed_screens",
    "run_stock_research",
    "search_list",
]
