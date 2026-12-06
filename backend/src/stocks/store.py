"""SQLite reads/writes for stocks, their metrics (migration 9) and AI research runs (10)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from src.database.db import connect, ensure_schema
from src.stocks.universe import ListedStock

DbPath = str | Path | None


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def upsert_universe(stocks: list[ListedStock], db_path: DbPath = None) -> dict[str, int]:
    """Insert/update listed stocks; mark ones no longer listed inactive."""

    ensure_schema(db_path)
    now = _now()
    with connect(db_path) as connection:
        before = {row[0] for row in connection.execute("SELECT symbol FROM stocks")}
        connection.executemany(
            """
            INSERT INTO stocks (symbol, name, series, isin, listing_date, face_value, active, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT(symbol) DO UPDATE SET
                name = excluded.name, series = excluded.series, isin = excluded.isin,
                listing_date = excluded.listing_date, face_value = excluded.face_value,
                active = 1, updated_at = excluded.updated_at
            """,
            [
                (s.symbol, s.name, s.series, s.isin, s.listing_date, s.face_value, now)
                for s in stocks
            ],
        )
        current = {s.symbol for s in stocks}
        gone = before - current
        connection.executemany(
            "UPDATE stocks SET active = 0, updated_at = ? WHERE symbol = ?",
            [(now, symbol) for symbol in gone],
        )
    return {"total": len(current), "added": len(current - before), "delisted": len(gone)}


def symbols_to_refresh(
    source: str,
    *,
    max_age_hours: float,
    symbols: list[str] | None = None,
    limit: int | None = None,
    db_path: DbPath = None,
) -> list[str]:
    """Active symbols whose ``source`` data is missing or older than the cut-off.

    Never-fetched symbols come first, then the stalest.
    """

    ensure_schema(db_path)
    cutoff = (datetime.now(UTC) - timedelta(hours=max_age_hours)).isoformat()
    params: list[Any] = [source, cutoff]
    where = "s.active = 1 AND (m.fetched_at IS NULL OR m.fetched_at < ?)"
    if symbols:
        where += f" AND s.symbol IN ({','.join('?' * len(symbols))})"
        params.extend(symbol.upper() for symbol in symbols)
    sql = f"""
        SELECT s.symbol FROM stocks s
        LEFT JOIN stock_metrics m ON m.symbol = s.symbol AND m.source = ?
        WHERE {where}
        ORDER BY m.fetched_at IS NOT NULL, m.fetched_at, s.symbol
    """
    if limit:
        sql += " LIMIT ?"
        params.append(limit)
    with connect(db_path) as connection:
        return [row[0] for row in connection.execute(sql, params)]


def save_metrics(
    symbol: str,
    source: str,
    *,
    raw: dict | None = None,
    metrics: dict | None = None,
    error: str | None = None,
    db_path: DbPath = None,
) -> None:
    """Store a fetch result. A failed fetch keeps the previous good data."""

    ensure_schema(db_path)
    with connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO stock_metrics (symbol, source, raw_json, metrics_json, error, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol, source) DO UPDATE SET
                raw_json = COALESCE(excluded.raw_json, raw_json),
                metrics_json = COALESCE(excluded.metrics_json, metrics_json),
                error = excluded.error,
                fetched_at = excluded.fetched_at
            """,
            (
                symbol,
                source,
                json.dumps(raw) if raw is not None else None,
                json.dumps(metrics) if metrics is not None else None,
                error,
                _now(),
            ),
        )


def set_raw(symbol: str, source: str, raw: dict, metrics: dict, db_path: DbPath = None) -> None:
    """Replace raw data and metrics without touching ``fetched_at``.

    Used by the bulk price update: the statements' age stays what it was, so
    the weekly statement refresh still knows which stocks are due.
    """

    with connect(db_path) as connection:
        connection.execute(
            "UPDATE stock_metrics SET raw_json = ?, metrics_json = ? WHERE symbol = ? AND source = ?",
            (json.dumps(raw), json.dumps(metrics), symbol, source),
        )


def set_metrics(symbol: str, source: str, metrics: dict, db_path: DbPath = None) -> None:
    """Replace derived metrics only, keeping ``fetched_at`` honest."""

    with connect(db_path) as connection:
        connection.execute(
            "UPDATE stock_metrics SET metrics_json = ? WHERE symbol = ? AND source = ?",
            (json.dumps(metrics), symbol, source),
        )


def load_stocks(source: str, db_path: DbPath = None) -> list[dict[str, Any]]:
    """Every active stock with its metrics flattened in (``{}`` when unfetched)."""

    ensure_schema(db_path)
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT s.symbol, s.name, s.series, s.isin, s.listing_date,
                   m.metrics_json, m.fetched_at, m.error
            FROM stocks s
            LEFT JOIN stock_metrics m ON m.symbol = s.symbol AND m.source = ?
            WHERE s.active = 1
            """,
            (source,),
        ).fetchall()
    stocks = []
    for row in rows:
        item = dict(row)
        metrics = json.loads(item.pop("metrics_json") or "{}")
        stocks.append({**metrics, **item})
    return stocks


def load_metrics(source: str, db_path: DbPath = None) -> dict[str, dict[str, Any]]:
    """``{symbol: metrics + fetched_at}`` for every stock with data from ``source``."""

    ensure_schema(db_path)
    with connect(db_path) as connection:
        rows = connection.execute(
            "SELECT symbol, metrics_json, fetched_at FROM stock_metrics "
            "WHERE source = ? AND metrics_json IS NOT NULL",
            (source,),
        ).fetchall()
    return {
        row[0]: {**json.loads(row[1]), "fetched_at": row[2]} for row in rows
    }


def get_raw(symbol: str, source: str, db_path: DbPath = None) -> dict | None:
    ensure_schema(db_path)
    with connect(db_path) as connection:
        row = connection.execute(
            "SELECT raw_json FROM stock_metrics WHERE symbol = ? AND source = ?",
            (symbol, source),
        ).fetchone()
    return json.loads(row[0]) if row and row[0] else None


def stored_raw(source: str, db_path: DbPath = None) -> list[tuple[str, dict]]:
    """Every stored raw payload, for recomputing metrics without refetching."""

    ensure_schema(db_path)
    with connect(db_path) as connection:
        rows = connection.execute(
            "SELECT symbol, raw_json FROM stock_metrics WHERE source = ? AND raw_json IS NOT NULL",
            (source,),
        ).fetchall()
    return [(row[0], json.loads(row[1])) for row in rows]


# --- AI research runs -------------------------------------------------------


def create_research_run(
    symbol: str, *, personal: bool, prompt_version: str, db_path: DbPath = None
) -> int:
    ensure_schema(db_path)
    with connect(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO stock_research_runs (symbol, personal, status, stage, prompt_version, created_at)
            VALUES (?, ?, 'queued', 'queued', ?, ?)
            """,
            (symbol, 1 if personal else 0, prompt_version, _now()),
        )
        return int(cursor.lastrowid)


def update_research_run(
    run_id: int,
    *,
    status: str | None = None,
    stage: str | None = None,
    error: str | None = None,
    personal: bool | None = None,
    db_path: DbPath = None,
) -> None:
    sets: list[str] = []
    params: list[Any] = []
    if personal is not None:
        sets.append("personal = ?")
        params.append(1 if personal else 0)
    if status is not None:
        sets.append("status = ?")
        params.append(status)
        if status == "running":
            sets.append("started_at = COALESCE(started_at, ?)")
            params.append(_now())
        if status in {"done", "failed"}:
            sets.append("finished_at = ?")
            params.append(_now())
    if stage is not None:
        sets.append("stage = ?")
        params.append(stage)
    if error is not None:
        sets.append("error = ?")
        params.append(error[:2000])
    if not sets:
        return
    params.append(int(run_id))
    with connect(db_path) as connection:
        connection.execute(
            f"UPDATE stock_research_runs SET {', '.join(sets)} WHERE id = ?", params
        )


def save_research_output(
    run_id: int,
    *,
    kind: str,
    output: Any,
    prompt_version: str,
    provider: str | None = None,
    model: str | None = None,
    input_hash: str | None = None,
    citations: Any = None,
    confidence: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    data_left_machine: bool = False,
    db_path: DbPath = None,
) -> None:
    if hasattr(output, "model_dump"):
        output = output.model_dump(mode="json")
    with connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO stock_ai_outputs (
                run_id, kind, provider, model, prompt_version, input_hash,
                output_json, citations_json, confidence, input_tokens,
                output_tokens, data_left_machine, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(run_id),
                kind,
                provider,
                model,
                prompt_version,
                input_hash,
                json.dumps(output, default=str),
                json.dumps(citations, default=str) if citations is not None else None,
                confidence,
                input_tokens,
                output_tokens,
                1 if data_left_machine else 0,
                _now(),
            ),
        )


def _research_outputs(connection, run_id: int) -> list[dict[str, Any]]:
    outputs = []
    for row in connection.execute(
        "SELECT * FROM stock_ai_outputs WHERE run_id = ? ORDER BY id", (run_id,)
    ):
        item = dict(row)
        item["output"] = json.loads(item.pop("output_json"))
        citations = item.pop("citations_json")
        item["citations"] = json.loads(citations) if citations else None
        item["data_left_machine"] = bool(item["data_left_machine"])
        outputs.append(item)
    return outputs


def get_research_run(run_id: int, db_path: DbPath = None) -> dict[str, Any] | None:
    ensure_schema(db_path)
    with connect(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM stock_research_runs WHERE id = ?", (int(run_id),)
        ).fetchone()
    return dict(row) if row else None


def active_research_run(symbol: str, db_path: DbPath = None) -> dict[str, Any] | None:
    ensure_schema(db_path)
    with connect(db_path) as connection:
        row = connection.execute(
            """
            SELECT * FROM stock_research_runs
            WHERE symbol = ? AND status IN ('queued', 'running')
            ORDER BY id DESC LIMIT 1
            """,
            (symbol,),
        ).fetchone()
    return dict(row) if row else None


def latest_research(
    symbol: str, *, personal: bool, db_path: DbPath = None
) -> dict[str, Any] | None:
    """Newest run with outputs plus the newest completed one.

    Without ``personal``, runs whose evidence included Screener.in data are
    invisible.
    """

    ensure_schema(db_path)
    visible = "" if personal else " AND personal = 0"
    with connect(db_path) as connection:
        latest = connection.execute(
            f"SELECT * FROM stock_research_runs WHERE symbol = ?{visible} ORDER BY id DESC LIMIT 1",
            (symbol,),
        ).fetchone()
        if latest is None:
            return None
        run = dict(latest)
        run["outputs"] = _research_outputs(connection, run["id"])
        run["latest_completed"] = None
        if run["status"] != "done":
            done = connection.execute(
                f"SELECT * FROM stock_research_runs WHERE symbol = ? AND status = 'done'{visible} "
                "ORDER BY id DESC LIMIT 1",
                (symbol,),
            ).fetchone()
            if done is not None:
                completed = dict(done)
                completed["outputs"] = _research_outputs(connection, completed["id"])
                completed["latest_completed"] = None
                run["latest_completed"] = completed
    return run


def fail_unfinished_research(db_path: DbPath = None) -> int:
    """Mark runs left queued/running (e.g. by a restart) as failed."""

    ensure_schema(db_path)
    with connect(db_path) as connection:
        cursor = connection.execute(
            """
            UPDATE stock_research_runs
            SET status = 'failed', error = 'interrupted (server restarted)', finished_at = ?
            WHERE status IN ('queued', 'running')
            """,
            (_now(),),
        )
        return cursor.rowcount
