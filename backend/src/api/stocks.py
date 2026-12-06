"""Read-only stock screener routes: ``/api/stocks``.

Screener.in data is personal (their terms allow personal viewing only), so it
is merged in only for a *personal* request: ``SCREENER_ENABLED`` is on, the
request carries ``X-Personal-Data: 1`` and the right ``X-API-Token`` (the
frontend sends both only for ``OWNER_EMAIL``). With no ``API_TOKEN``
configured, only requests from this machine count as personal. Everyone else
gets Yahoo data only.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from src import config
from src import stocks as stock_data
from src.api.routes import require_token
from src.stocks import screener, statements, store, yahoo
from src.stocks.research import STAGES as RESEARCH_STAGES
from src.stocks.research import StockResearchJobs, passed_screens
from src.stocks.screen import (
    FIELDS,
    PRESETS,
    ScreenError,
    add_sector_pe,
    run_screen,
    uses_screener,
)

router = APIRouter(prefix="/api/stocks", tags=["stocks"])

PEERS = 6


class StockRow(BaseModel):
    symbol: str
    name: str
    series: str
    sector: str | None = None
    industry: str | None = None
    is_financial: bool = False
    sector_pe: float | None = None
    fetched_at: str | None = None
    error: str | None = None
    # One optional float per screen field (price, pe, roce, ...).
    metrics: dict[str, float | None] = Field(default_factory=dict)


class StockPage(BaseModel):
    items: list[StockRow]
    total: int
    limit: int
    offset: int
    filters: list[str]
    sort: str
    order: str


class PeriodPoint(BaseModel):
    """One fiscal year or quarter, amounts in ₹ crore."""

    period: str
    revenue_cr: float | None = None
    operating_income_cr: float | None = None
    net_income_cr: float | None = None


class PricePoint(BaseModel):
    date: str
    close: float


class Holding(BaseModel):
    """Quarterly shareholding pattern, in percent, oldest quarter first."""

    periods: list[str]
    rows: dict[str, list[float | None]]


class ScreenerView(BaseModel):
    """What Screener.in shows beyond our own ratios (personal requests only)."""

    url: str | None = None
    consolidated: bool = True
    fetched_at: str | None = None
    error: str | None = None
    ratios: dict[str, list[float]] = Field(default_factory=dict)
    growth: dict[str, dict[str, float | None]] = Field(default_factory=dict)
    shareholding: Holding | None = None
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)


class StockDetail(StockRow):
    isin: str | None = None
    listing_date: str | None = None
    fiscal_year_end: str | None = None
    # "screener" when the tables below come from Screener.in (longer history).
    statements_source: str = "yahoo"
    # Labels of the presets this stock passes today.
    screens_passed: list[str] = Field(default_factory=list)
    screener: ScreenerView | None = None
    annual: list[PeriodPoint] = Field(default_factory=list)
    quarterly: list[PeriodPoint] = Field(default_factory=list)
    prices: list[PricePoint] = Field(default_factory=list)
    peers: list[StockRow] = Field(default_factory=list)


def _row(stock: dict[str, Any], model: type[StockRow] = StockRow, **extra: Any) -> Any:
    known = set(model.model_fields) - {"metrics", "is_financial", *extra}
    return model(
        **{key: stock.get(key) for key in known if key in stock},
        is_financial=bool(stock.get("is_financial")),
        metrics={key: stock.get(key) for key in FIELDS},
        **extra,
    )


LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
HOLDERS = ("Promoters", "FIIs", "DIIs", "Government", "Public", "Others")


def personal_access(
    request: Request,
    x_api_token: str | None = Header(default=None, alias="X-API-Token"),
    x_personal_data: str | None = Header(default=None, alias="X-Personal-Data"),
) -> bool:
    """Whether this request may see Screener.in data (see module docstring)."""

    if not config.SCREENER_ENABLED or x_personal_data != "1":
        return False
    expected = getattr(request.app.state, "api_token", None)
    if expected:
        return x_api_token == expected
    return bool(request.client and request.client.host in LOCAL_HOSTS)


def _load(request: Request, personal: bool) -> list[dict[str, Any]]:
    return stock_data.load(personal=personal, db_path=request.app.state.db_path)


def _screener_view(raw: dict[str, Any], stock: dict[str, Any]) -> ScreenerView:
    holding = (raw.get("tables") or {}).get("shareholding")
    shareholding = None
    if holding:
        shareholding = Holding(
            periods=holding["periods"],
            rows={k: v for k, v in holding["rows"].items() if k in HOLDERS},
        )
    return ScreenerView(
        url=raw.get("url"),
        consolidated=bool(raw.get("consolidated", True)),
        fetched_at=stock.get("screener_fetched_at"),
        ratios=raw.get("ratios") or {},
        growth=raw.get("growth") or {},
        shareholding=shareholding,
        pros=raw.get("pros") or [],
        cons=raw.get("cons") or [],
    )


@router.get("", response_model=StockPage)
def list_stocks(
    request: Request,
    preset: str | None = Query(default=None),
    f: list[str] = Query(default_factory=list, description='Filters like "roce>15".'),
    q: str | None = Query(default=None, max_length=100),
    sector: str | None = Query(default=None, max_length=100),
    sort: str | None = Query(default=None),
    order: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    personal: bool = Depends(personal_access),
) -> StockPage:
    try:
        result = run_screen(
            _load(request, personal),
            preset=preset,
            filters=f,
            q=q,
            sector=sector,
            sort=sort,
            order=order,
            limit=limit,
            offset=offset,
        )
    except ScreenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return StockPage(
        items=[_row(stock) for stock in result.items],
        total=result.total,
        limit=limit,
        offset=offset,
        filters=result.filters,
        sort=result.sort,
        order=result.order,
    )


@router.get("/meta")
def stocks_meta(
    request: Request, personal: bool = Depends(personal_access)
) -> dict[str, Any]:
    """Fields, presets, sectors with counts and how much data is loaded.

    Screener-only fields and presets are listed only for personal requests.
    """

    stocks = _load(request, personal)
    fetched = [s for s in stocks if s.get("fetched_at") and s.get("price") is not None]
    sectors = Counter(s["sector"] for s in fetched if s.get("sector"))
    fields = [f for f in FIELDS.values() if personal or f.group == "core"]
    presets = [p for p in PRESETS.values() if personal or not uses_screener(p)]
    return {
        "fields": [asdict(f) for f in fields],
        "presets": [asdict(p) for p in presets],
        "personal": personal,
        "sectors": [{"name": name, "count": count} for name, count in sorted(sectors.items())],
        "coverage": {
            "listed": len(stocks),
            "with_data": len(fetched),
            "failed": sum(1 for s in stocks if s.get("error") and s.get("price") is None),
            "last_fetched_at": max((s["fetched_at"] for s in fetched), default=None),
            "screener": sum(1 for s in stocks if s.get("screener_fetched_at")),
        },
        "source": "Yahoo Finance via yfinance; ratios computed from annual statements.",
    }


class StockPick(BaseModel):
    """A shortlist stock with its newest AI assessment, if any."""

    rank: int
    stock: StockRow
    screens: list[str] = Field(default_factory=list)
    # Status of the newest research run (queued/running/done/failed), None if never run.
    research_status: str | None = None
    researched_at: str | None = None
    verdict: str | None = None
    confidence: str | None = None
    conclusion: str | None = None
    strengths: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


@router.get("/picks", response_model=list[StockPick])
def stock_picks(
    request: Request,
    limit: int = Query(default=10, ge=1, le=50),
    personal: bool = Depends(personal_access),
) -> list[StockPick]:
    """Stocks passing the most presets (no AI needed), plus any AI verdict we hold."""

    from src.stocks import digest

    db = request.app.state.db_path
    report = digest.build_report(limit=limit, personal=personal, db_path=db)
    picks = []
    for rank, pick in enumerate(report.picks, start=1):
        h5 = pick.research or {}
        latest = store.latest_research(pick.stock["symbol"], personal=personal, db_path=db)
        picks.append(
            StockPick(
                rank=rank,
                stock=_row(pick.stock),
                screens=pick.screens,
                research_status=latest["status"] if latest else None,
                researched_at=pick.research_at,
                verdict=h5.get("verdict"),
                confidence=(h5.get("confidence") or {}).get("level"),
                conclusion=h5.get("conclusion"),
                strengths=h5.get("strengths") or [],
                risks=h5.get("risks") or [],
            )
        )
    return picks


@router.get("/{symbol}", response_model=StockDetail)
def get_stock(
    request: Request, symbol: str, personal: bool = Depends(personal_access)
) -> StockDetail:
    stocks = _load(request, personal)
    add_sector_pe(stocks)
    symbol = symbol.upper()
    stock = next((s for s in stocks if s["symbol"] == symbol), None)
    if stock is None:
        raise HTTPException(status_code=404, detail=f"{symbol} is not in the NSE list.")

    raw = store.get_raw(symbol, yahoo.SOURCE, db_path=request.app.state.db_path) or {}

    industry = stock.get("industry")
    peers = sorted(
        (
            s
            for s in stocks
            if industry and s.get("industry") == industry and s["symbol"] != symbol
        ),
        key=lambda s: -(s.get("market_cap_cr") or 0),
    )[:PEERS]

    screener_raw = None
    view = None
    if personal and stock.get("screener_fetched_at"):
        screener_raw = store.get_raw(symbol, screener.SOURCE, db_path=request.app.state.db_path) or {}
        view = _screener_view(screener_raw, stock)
    annual, quarterly, statements_source = statements.results(raw, screener_raw)

    return _row(
        stock,
        StockDetail,
        annual=[PeriodPoint(**p) for p in annual],
        quarterly=[PeriodPoint(**p) for p in quarterly],
        statements_source=statements_source,
        screens_passed=passed_screens(stock, stocks),
        screener=view,
        prices=[PricePoint(date=d, close=c) for d, c in raw.get("prices") or []],
        peers=[_row(peer) for peer in peers],
    )


# --- AI research -------------------------------------------------------------


class ResearchOutput(BaseModel):
    id: int
    kind: str
    provider: str | None = None
    model: str | None = None
    prompt_version: str
    confidence: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    data_left_machine: bool = False
    created_at: str
    output: dict[str, Any]
    citations: list[Any] | None = None


class StockResearchRun(BaseModel):
    id: int
    symbol: str
    personal: bool = False
    status: str
    stage: str | None = None
    error: str | None = None
    prompt_version: str
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    stages: list[str] = Field(default_factory=lambda: list(RESEARCH_STAGES))


class StockResearchDetail(StockResearchRun):
    outputs: list[ResearchOutput] = Field(default_factory=list)
    latest_completed: StockResearchDetail | None = None


def _run_model(run: dict[str, Any]) -> StockResearchRun:
    return StockResearchRun(**{k: run.get(k) for k in StockResearchRun.model_fields if k != "stages"})


def _detail_model(run: dict[str, Any]) -> StockResearchDetail:
    completed = run.get("latest_completed")
    return StockResearchDetail(
        **_run_model(run).model_dump(),
        outputs=run.get("outputs") or [],
        latest_completed=_detail_model(completed) if completed else None,
    )


def _listed(request: Request, symbol: str) -> str:
    symbol = symbol.upper()
    if not any(s["symbol"] == symbol for s in store.load_stocks(yahoo.SOURCE, db_path=request.app.state.db_path)):
        raise HTTPException(status_code=404, detail=f"{symbol} is not in the NSE list.")
    return symbol


@router.post(
    "/{symbol}/research",
    response_model=StockResearchRun,
    status_code=202,
    dependencies=[Depends(require_token)],
)
def start_stock_research(
    request: Request, symbol: str, personal: bool = Depends(personal_access)
) -> StockResearchRun:
    """Queue AI research: our numbers first, web search only for the gaps.

    A personal request includes Screener.in data; the run is then shown only
    to personal requests.
    """

    symbol = _listed(request, symbol)
    if not request.app.state.llm.for_role("analyst").enabled:
        raise HTTPException(
            status_code=409,
            detail="AI is disabled; set LLM_ENABLED=true (see backend/.env.example).",
        )
    jobs: StockResearchJobs = request.app.state.stock_research
    return _run_model(jobs.submit(symbol, personal=personal))


@router.get("/{symbol}/research", response_model=StockResearchDetail | None)
def latest_stock_research(
    request: Request, symbol: str, personal: bool = Depends(personal_access)
) -> StockResearchDetail | None:
    """Newest research run with its outputs (null when never researched)."""

    symbol = _listed(request, symbol)
    run = store.latest_research(symbol, personal=personal, db_path=request.app.state.db_path)
    return _detail_model(run) if run else None
