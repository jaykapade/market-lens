"""Command-line entry point for the IPO Checker pipeline.

Examples::

    python -m src.main scrape
    python -m src.main scrape --source ipowatch
    python -m src.main analyze
    python -m src.main analyze --json
    python -m src.main report
    python -m src.main report --email --dry-run
    python -m src.main run --email
    python -m src.main run --research --email      # the scheduled job
    python -m src.main research 12
    python -m src.main research --all-open
    python -m src.main notify --dry-run            # daily digest to subscribers
    python -m src.main notify --research           # ...the full research report instead
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from src import config
from src.pipeline import (
    SCRAPERS,
    AnalysisRun,
    analyses_as_json,
    analyze_pipeline,
    scrape_sources,
    summarise_scrape,
)
from src.reporting import build_text_summary, generate_report, send_email
from src.reporting.email_html import build_html_summary
from src.reporting.sources import collect_sources

logger = logging.getLogger(__name__)


def _analysis_kwargs(args: argparse.Namespace) -> dict:
    return {
        "min_gmp_percent": args.min_gmp,
        "include_upcoming": args.include_upcoming,
        "persist": not args.no_persist,
        "db_path": args.db_path,
    }


def _print_summary(run: AnalysisRun, research: dict | None = None) -> None:
    print(
        build_text_summary(
            run.analyses,
            min_gmp_percent=run.min_gmp_percent,
            include_upcoming=run.include_upcoming,
            generated_at=run.generated_at,
            research=research,
        )
    )


def _research_screened(args: argparse.Namespace, run: AnalysisRun) -> dict | None:
    """With ``--research``: make sure every screened IPO has recent research.

    Returns digests keyed by IPO id, or ``None`` without ``--research``.
    AI problems never stop the report; they show up as notes in it.
    """

    if not getattr(args, "research", False):
        return None

    from src.llm import LLMClient
    from src.research.digest import research_for_report

    ipo_ids = [analysis.ipo_id for analysis in run.analyses]
    if not ipo_ids:
        return {}

    max_age = (
        args.research_max_age
        if args.research_max_age is not None
        else config.RESEARCH_MAX_AGE_HOURS
    )
    names = {analysis.ipo_id: analysis.name for analysis in run.analyses}
    client = LLMClient(config.LLM)
    if not client.for_role("analyst").enabled:
        logger.warning(
            "--research: AI is disabled; the report shows stored research only."
        )

    def on_event(ipo_id: int, message: str) -> None:
        logger.info("Research #%s %s: %s", ipo_id, names.get(ipo_id, ""), message)

    return research_for_report(
        ipo_ids,
        client=client,
        max_age_hours=max_age,
        db_path=args.db_path,
        on_event=on_event,
    )


def _write_report(
    run: AnalysisRun,
    research: dict | None,
    *,
    output: str | None,
    db_path: str | None,
):
    """Write the PDF; return ``(path, text, html(unsubscribe_url=None))`` for the email."""

    sources = collect_sources([analysis.ipo_id for analysis in run.analyses], db_path=db_path)
    summary = {
        "min_gmp_percent": run.min_gmp_percent,
        "include_upcoming": run.include_upcoming,
        "generated_at": run.generated_at,
        "research": research,
        "sources": sources,
    }
    path = generate_report(run.analyses, output_path=output, **summary)
    print(f"Report written: {path}")
    text = build_text_summary(run.analyses, **summary)
    return path, text, lambda unsubscribe_url=None: build_html_summary(
        run.analyses, unsubscribe_url=unsubscribe_url, **summary
    )


def _report_subject(run: AnalysisRun) -> str:
    return f"IPO report: {len(run.analyses)} candidate(s)"


def _report_and_maybe_email(
    args: argparse.Namespace,
    run: AnalysisRun,
    research: dict | None = None,
) -> None:
    path, body, html = _write_report(run, research, output=args.output, db_path=args.db_path)

    if not args.email:
        if args.dry_run:
            print("--dry-run has no effect without --email.")
        return

    result = send_email(
        subject=_report_subject(run),
        body=body,
        html=html(),
        attachments=[path],
        dry_run=args.dry_run,
    )

    if result.dry_run:
        logger.info(
            "Dry run: would email %d recipient(s) (%s) with %s.",
            len(result.recipients),
            ", ".join(result.recipients),
            path.name,
        )
    else:
        logger.info(
            "Emailed %s to %s.",
            path.name,
            ", ".join(result.recipients),
        )


def _cmd_scrape(args: argparse.Namespace) -> int:
    sources = list(SCRAPERS) if args.source == "all" else [args.source]
    results = scrape_sources(sources, db_path=args.db_path)
    for line in summarise_scrape(results).splitlines():
        logger.info("%s", line)

    failed = any(result.errors for result in results)
    return 1 if failed else 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    run = analyze_pipeline(**_analysis_kwargs(args))

    if args.json:
        print(analyses_as_json(run.analyses))
    else:
        _print_summary(run)

    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    run = analyze_pipeline(**_analysis_kwargs(args))
    research = _research_screened(args, run)
    _print_summary(run, research)
    _report_and_maybe_email(args, run, research)
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    sources = list(SCRAPERS) if args.source == "all" else [args.source]
    results = scrape_sources(sources, db_path=args.db_path)
    for line in summarise_scrape(results).splitlines():
        logger.info("%s", line)

    run = analyze_pipeline(**_analysis_kwargs(args))
    research = _research_screened(args, run)
    _print_summary(run, research)
    _report_and_maybe_email(args, run, research)

    return 1 if any(result.errors for result in results) else 0


def _cmd_research(args: argparse.Namespace) -> int:
    """Run AI research synchronously for one IPO or every open IPO."""

    from src.database import db
    from src.llm import LLMClient
    from src.research import ResearchError, run_research

    client = LLMClient(config.LLM)
    if not client.for_role("analyst").enabled:
        print("AI is disabled. Set LLM_ENABLED=true (see backend/.env.example).")
        return 2

    if args.all_open:
        rows = db.list_ipos(status="open", limit=200, db_path=args.db_path)
        ipo_ids = [int(row["id"]) for row in rows]
    elif args.ipo_id is not None:
        ipo_ids = [args.ipo_id]
    else:
        print("Give an IPO id or --all-open.")
        return 2

    if not ipo_ids:
        print("No IPOs to research.")
        return 0

    failures = 0
    for ipo_id in ipo_ids:
        ipo = db.get_ipo(ipo_id, db_path=args.db_path)
        if ipo is None:
            print(f"IPO {ipo_id} not found.")
            failures += 1
            continue
        print(f"\n== Researching #{ipo_id} {ipo['name']} ==")
        try:
            result = run_research(
                ipo_id,
                client=client,
                db_path=args.db_path,
                on_stage=lambda stage: print(f"  - {stage}", flush=True),
            )
        except ResearchError as exc:
            print(f"  failed: {exc}")
            failures += 1
            continue

        assessment = result.assessment
        web = sum(1 for f in result.fact_pack.facts if f.source_type != "database")
        print(
            f"  facts: {len(result.fact_pack.facts)} ({web} from the web) · "
            f"disputes: {len(result.disputes)}"
        )
        print(
            f"  verdict: {assessment.verdict} "
            f"(confidence {assessment.confidence.level})"
        )
        print(f"  {assessment.conclusion}")
        for note in result.notes:
            print(f"  note: {note}")

    return 1 if failures else 0


def _cmd_notify(args: argparse.Namespace) -> int:
    """Email confirmed subscribers the open-IPO digest, or with ``--research``
    the same report and PDF as ``run --research --email`` (stored research only)."""

    from src.reporting.subscribers import send_daily_digest, send_report

    if args.research:
        from src.database import db
        from src.research.digest import stored_digests

        run = analyze_pipeline(persist=False, db_path=args.db_path)
        subscribers = len(db.list_confirmed_subscribers(db_path=args.db_path))
        if not run.analyses or not subscribers:
            logger.info(
                "No research report sent: %d screened IPO(s), %d subscriber(s).",
                len(run.analyses),
                subscribers,
            )
            return 0
        research = stored_digests([a.ipo_id for a in run.analyses], db_path=args.db_path)
        path, text, html = _write_report(run, research, output=None, db_path=args.db_path)
        result = send_report(
            subject=_report_subject(run),
            build=lambda url: (f"{text}\n\nUnsubscribe: {url}", html(url)),
            count=len(run.analyses),
            attachments=[path],
            db_path=args.db_path,
            dry_run=args.dry_run,
        )
        what = "research report"
    else:
        result = send_daily_digest(db_path=args.db_path, dry_run=args.dry_run)
        what = "digest"
    verb = "Would send" if args.dry_run else "Sent"
    logger.info(
        "%s the %s (%d IPOs) to %d of %d subscriber(s); %d failed.",
        verb,
        what,
        result.open_ipos,
        result.sent,
        result.subscribers,
        result.failed,
    )
    return 1 if result.failed else 0


def _duration(seconds: float) -> str:
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m {secs:02d}s"


def _progress_printer(every: int = 100):
    """Progress callback for stock fetches: failures, and timing every ``every`` stocks.

    Each checkpoint shows the time for the last batch, the total so far and an
    estimate of what is left. The clock restarts when a new fetch begins
    (index 1), so one printer serves the Yahoo and Screener.in steps in turn.
    """

    import time

    clock = {"start": 0.0, "mark": 0.0, "at": 0}

    def progress(index: int, total: int, symbol: str, error: str | None) -> None:
        now = time.monotonic()
        if index == 1:
            clock.update(start=now, mark=now, at=0)
        if error:
            print(f"  [{index}/{total}] {symbol} failed: {error}", flush=True)
        if index % every and index != total:
            return
        elapsed = now - clock["start"]
        left = elapsed / index * (total - index)
        batch = f"last {index - clock['at']} in {_duration(now - clock['mark'])}, "
        tail = f", ~{_duration(left)} left" if index < total else " (done)"
        print(f"  [{index}/{total}] {symbol} - {batch}{_duration(elapsed)} total{tail}", flush=True)
        clock.update(mark=now, at=index)

    return progress


def _cmd_stocks(args: argparse.Namespace) -> int:
    from src import stocks
    from src.stocks import store, universe
    from src.stocks.screen import FIELDS, ScreenError, run_screen

    if args.action == "universe":
        listed = universe.fetch_equity_list()
        counts = store.upsert_universe(listed, db_path=args.db_path)
        print(
            f"{counts['total']} NSE stocks (EQ+BE): {counts['added']} new, "
            f"{counts['delisted']} no longer listed."
        )
        return 0

    progress = _progress_printer()

    if args.action == "research":
        return _stock_research(args)

    if args.action == "run":
        return _stock_run(args)

    if args.action == "screener":
        try:
            result = stocks.refresh_screener(
                symbols=args.symbols or None,
                limit=args.limit,
                max_age_hours=args.max_age,
                on_progress=progress,
                db_path=args.db_path,
            )
        except stocks.ScreenerDisabled as exc:
            print(exc)
            return 2
        print(f"Screener.in: fetched {result.fetched}, failed {len(result.failed)}.")
        if not result.fetched and not result.failed:
            print(
                "Nothing to fetch: the shortlist is empty (run `stocks refresh` first) "
                "or was fetched within SCREENER_MAX_AGE_HOURS (pass --max-age 0)."
            )
        return 0

    if args.action == "prices":
        print("Updating prices for every stored stock (one bulk download per 100)...", flush=True)
        moved = stocks.update_prices(symbols=args.symbols or None, db_path=args.db_path)
        print(f"Updated prices for {moved} stocks.")
        return 0

    if args.action == "refresh":
        if args.recompute:
            print(f"Recomputed metrics for {stocks.recompute(db_path=args.db_path)} records.")
            return 0

        result = stocks.refresh(
            symbols=args.symbols or None,
            limit=args.limit,
            max_age_hours=args.max_age,
            on_progress=progress,
            db_path=args.db_path,
        )
        print(f"Fetched {result.fetched}, failed {len(result.failed)}.")
        if not result.fetched and not result.failed:
            print("Nothing stale. Run `stocks universe` first, or pass --max-age 0.")
        return 0

    try:
        result = run_screen(
            stocks.load(personal=True, db_path=args.db_path),
            preset=args.preset,
            filters=args.where,
            sort=args.sort,
            order=args.order,
            limit=args.limit or 30,
        )
    except ScreenError as exc:
        print(exc)
        return 2
    columns = ["market_cap_cr", "pe", "pe_vs_sector", "roe", "roce", "debt_to_equity", "profit_cagr_3y"]
    if result.sort in FIELDS and result.sort not in columns:
        columns.append(result.sort)
    print(f"{result.total} match: {' AND '.join(result.filters) or 'no filters'}")
    print(f"{'SYMBOL':<12}" + "".join(f"{FIELDS[c].label[:12]:>13}" for c in columns))
    for stock in result.items:
        cells = "".join(
            f"{'—' if stock.get(c) is None else format(stock[c], ',.2f'):>13}" for c in columns
        )
        print(f"{stock['symbol']:<12}{cells}")
    return 0


def _stock_research(args: argparse.Namespace) -> int:
    """AI research for --symbols, else the top --limit (default 3) of the shortlist."""

    from src import config, stocks
    from src.llm import LLMClient
    from src.research import ResearchError
    from src.stocks import store
    from src.stocks.research import run_stock_research

    symbols = args.symbols or stocks.shortlist(args.limit or 3, db_path=args.db_path)
    if not symbols:
        print("Nothing to research: pass --symbols, or run `stocks refresh` so the shortlist has stocks.")
        return 2
    client = LLMClient(config.LLM)
    failed = 0
    for symbol in symbols:
        print(f"{symbol.upper()}: researching (2–5 min)...", flush=True)
        try:
            run_id = run_stock_research(
                symbol,
                client=client,
                personal=True,  # the CLI runs on your own machine
                web=not args.no_web,
                db_path=args.db_path,
                on_stage=lambda stage: print(f"  {stage}", flush=True),
            )
        except ResearchError as exc:
            print(f"  failed: {exc}")
            failed += 1
            continue
        run = store.latest_research(symbol.upper(), personal=True, db_path=args.db_path) or {}
        h5 = next((o["output"] for o in run.get("outputs", []) if o["kind"] == "h5"), {})
        print(f"  run #{run_id}: {h5.get('verdict')} — {h5.get('conclusion')}")
        for note in h5.get("notes") or []:
            print(f"  note: {note}")
    return 1 if failed == len(symbols) else 0


def _stock_run(args: argparse.Namespace) -> int:
    """Daily stock job: refresh stale data, pick, research, report, email."""

    from src import config, stocks
    from src.llm import LLMClient
    from src.reporting.emailer import EmailSettings, send_email
    from src.research import ResearchError
    from src.stocks import digest, store, universe
    from src.stocks.research import run_stock_research

    db = args.db_path

    progress = _progress_printer()

    if not args.no_refresh:
        if not store.load_stocks("yahoo", db_path=db):
            counts = store.upsert_universe(universe.fetch_equity_list(), db_path=db)
            print(f"Imported {counts['total']} NSE stocks.")
        cap = config.STOCKS_DAILY_REFRESH or None
        print(
            f"Refreshing stale statements{f' (at most {cap} today, ~3 s each)' if cap else ''}...",
            flush=True,
        )
        result = stocks.refresh(limit=cap, on_progress=progress, db_path=db)
        print(f"  fetched {result.fetched}, failed {len(result.failed)}")
        print("Updating every stock's price (bulk)...", flush=True)
        print(f"  updated {stocks.update_prices(db_path=db)}")
        if config.SCREENER_ENABLED:
            print("Refreshing the Screener.in shortlist...", flush=True)
            result = stocks.refresh_screener(on_progress=progress, db_path=db)
            print(f"  fetched {result.fetched}, failed {len(result.failed)}")

    # Screener data and personal research go only to a single (your own) inbox.
    recipients = EmailSettings.from_config().recipients if args.email else ()
    personal = len(recipients) <= 1
    notes: list[str] = []
    if args.email and not personal:
        notes.append("Screener.in data left out: EMAIL_TO has more than one address.")

    picks = stocks.shortlist(config.STOCKS_REPORT_PICKS, db_path=db)
    if not picks:
        print("No stock passes the screens yet; run without --no-refresh first.")
        return 2

    if args.research:
        client = LLMClient(config.LLM)
        for symbol in picks[: config.STOCKS_RESEARCH_TOP]:
            fresh, _ = digest.latest_assessment(
                symbol, personal=personal, max_age_days=config.STOCKS_RESEARCH_MAX_AGE_DAYS, db_path=db
            )
            if fresh:
                print(f"{symbol}: reusing research from the last {config.STOCKS_RESEARCH_MAX_AGE_DAYS:g} days")
                continue
            print(f"{symbol}: AI research (2–5 min)...", flush=True)
            try:
                run_stock_research(symbol, client=client, personal=personal, db_path=db)
            except ResearchError as exc:
                print(f"  failed: {exc}")
                notes.append(f"AI research failed for {symbol}: {exc}")

    report = digest.build_report(limit=config.STOCKS_REPORT_PICKS, personal=personal, db_path=db)
    report.notes.extend(notes)
    text = digest.render_text(report)
    print()
    print(text)

    if args.email:
        result = send_email(
            subject=digest.subject(report),
            body=text,
            html=digest.render_html(report),
            dry_run=args.dry_run,
        )
        verb = "Would email" if result.dry_run else "Emailed"
        print(f"{verb} '{result.subject}' to {', '.join(result.recipients)}.")
    elif args.dry_run:
        print("--dry-run has no effect without --email.")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    if args.db_path:
        # ``--reload`` starts a subprocess, which re-reads the environment.
        os.environ["IPO_DB_PATH"] = str(args.db_path)

    if args.reload:
        uvicorn.run(
            "src.api.main:app",
            host=args.host,
            port=args.port,
            reload=True,
        )
    else:
        from src.api.main import create_app

        uvicorn.run(
            create_app(db_path=args.db_path),
            host=args.host,
            port=args.port,
        )

    return 0


def _add_analysis_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--min-gmp",
        type=float,
        default=None,
        help="Minimum latest GMP percentage (default: MIN_GMP_PERCENT).",
    )
    parser.add_argument(
        "--include-upcoming",
        action="store_true",
        default=None,
        help="Include IPOs whose status is Upcoming.",
    )
    parser.add_argument(
        "--no-persist",
        action="store_true",
        help="Analyse without writing rows to analysis_reports.",
    )


def _add_report_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--output",
        default=None,
        help="PDF output path (default: reports/ipo_report_<timestamp>.pdf).",
    )
    parser.add_argument(
        "--email",
        action="store_true",
        help="Email the generated PDF using the SMTP settings.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and describe the email without sending it.",
    )
    parser.add_argument(
        "--research",
        action="store_true",
        help=(
            "Run AI research for each screened IPO (reusing recent results) "
            "and include it in the report and email. Needs LLM_ENABLED."
        ),
    )
    parser.add_argument(
        "--research-max-age",
        type=float,
        default=None,
        metavar="HOURS",
        help=(
            "Reuse completed research newer than this "
            "(default: RESEARCH_MAX_AGE_HOURS, 24). 0 always re-runs."
        ),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.main",
        description="Scrape, analyse, report and email IPO candidates.",
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="Override the SQLite database path for this command.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    scrape = subparsers.add_parser("scrape", help="Fetch and persist IPOs.")
    scrape.add_argument(
        "--source",
        choices=["all", *SCRAPERS],
        default="all",
        help="Source to scrape (default: all).",
    )
    scrape.set_defaults(func=_cmd_scrape)

    analyze = subparsers.add_parser(
        "analyze",
        help="Screen candidates and store deterministic analyses.",
    )
    _add_analysis_args(analyze)
    analyze.add_argument(
        "--json",
        action="store_true",
        help="Print the full analysis payload as JSON.",
    )
    analyze.set_defaults(func=_cmd_analyze)

    report = subparsers.add_parser(
        "report",
        help="Analyse candidates and generate a PDF report.",
    )
    _add_analysis_args(report)
    _add_report_args(report)
    report.set_defaults(func=_cmd_report)

    run = subparsers.add_parser(
        "run",
        help="Scrape, analyse, generate a report and optionally email it.",
    )
    run.add_argument(
        "--source",
        choices=["all", *SCRAPERS],
        default="all",
        help="Source to scrape (default: all).",
    )
    _add_analysis_args(run)
    _add_report_args(run)
    run.set_defaults(func=_cmd_run)

    research = subparsers.add_parser(
        "research",
        help="Run AI web research + multi-perspective review (needs LLM_ENABLED).",
    )
    research.add_argument(
        "ipo_id", type=int, nargs="?", help="IPO id (see the dashboard URL)."
    )
    research.add_argument(
        "--all-open",
        action="store_true",
        help="Research every IPO whose status is open, one after another.",
    )
    research.set_defaults(func=_cmd_research)

    notify = subparsers.add_parser(
        "notify",
        help="Email today's open IPOs and GMP to confirmed subscribers.",
    )
    notify.add_argument(
        "--dry-run",
        action="store_true",
        help="Build every email without sending it.",
    )
    notify.add_argument(
        "--research",
        action=argparse.BooleanOptionalAction,
        default=config.DIGEST_RESEARCH,
        help="Send the full research report and PDF instead of the digest "
        "(default: DIGEST_RESEARCH).",
    )
    notify.set_defaults(func=_cmd_notify)

    stocks_cmd = subparsers.add_parser(
        "stocks",
        help="NSE stock screener: universe import, Yahoo refresh, screens.",
    )
    stocks_cmd.add_argument(
        "action",
        choices=["universe", "refresh", "prices", "screener", "screen", "research", "run"],
        help="universe: import the NSE list; refresh: fetch Yahoo statements (weekly); "
        "prices: bulk-update every stored stock's price (minutes); "
        "screener: fetch Screener.in pages for the shortlist (personal, opt-in); "
        "screen: print matches; research: AI research (our numbers first, web for gaps); "
        "run: refresh -> shortlist -> optional AI research -> report (and email).",
    )
    stocks_cmd.add_argument(
        "--symbols", nargs="*", help="refresh/screener: only these NSE symbols."
    )
    stocks_cmd.add_argument(
        "--limit", type=int, default=None, help="refresh: at most N symbols; screener: shortlist size; screen: rows shown."
    )
    stocks_cmd.add_argument(
        "--max-age",
        type=float,
        default=None,
        metavar="HOURS",
        help="refresh/screener: skip symbols fetched within this many hours "
        "(default: STOCKS_MAX_AGE_HOURS / SCREENER_MAX_AGE_HOURS).",
    )
    stocks_cmd.add_argument(
        "--recompute",
        action="store_true",
        help="refresh: re-derive metrics from stored data without fetching.",
    )
    stocks_cmd.add_argument(
        "--no-web",
        action="store_true",
        help="research: analyse this app's numbers only, no web search.",
    )
    stocks_cmd.add_argument(
        "--research", action="store_true", help="run: AI research for the top STOCKS_RESEARCH_TOP picks."
    )
    stocks_cmd.add_argument("--email", action="store_true", help="run: email the report to EMAIL_TO.")
    stocks_cmd.add_argument(
        "--dry-run", action="store_true", help="run: build the email but do not send it."
    )
    stocks_cmd.add_argument(
        "--no-refresh", action="store_true", help="run: skip the Yahoo/Screener data refresh."
    )
    stocks_cmd.add_argument("--preset", help="screen: quality, value, growth, garp, ...")
    stocks_cmd.add_argument(
        "--where", action="append", help='screen: filter such as "roce>15" (repeatable).'
    )
    stocks_cmd.add_argument("--sort", help="screen: field to sort by.")
    stocks_cmd.add_argument("--order", choices=["asc", "desc"], help="screen: sort order.")
    stocks_cmd.set_defaults(func=_cmd_stocks)

    serve = subparsers.add_parser(
        "serve",
        help="Run the FastAPI service (read-only + token-protected actions).",
    )
    serve.add_argument(
        "--host",
        default=config.API_HOST,
        help=f"Bind host (default: {config.API_HOST}).",
    )
    serve.add_argument(
        "--port",
        type=int,
        default=config.API_PORT,
        help=f"Bind port (default: {config.API_PORT}).",
    )
    serve.add_argument(
        "--reload",
        action="store_true",
        help="Auto-reload on code changes (development only).",
    )
    serve.set_defaults(func=_cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    config.setup_logging()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        # Fetches are saved one stock at a time; rerunning picks up where this stopped.
        print()
        print("Stopped. Everything fetched so far is saved; run again to continue.")
        return 130


if __name__ == "__main__":
    # Windows writes redirected output as cp1252, which cannot encode "₹".
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
