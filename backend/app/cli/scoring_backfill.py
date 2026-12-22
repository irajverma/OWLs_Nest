"""CLI entry point for safe offline scoring backfill (`--dry-run` by default)."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from app.db.session import async_session_factory, engine
from app.services.scoring_backfill import (
    STAGE5_SCIENTIFIC_APPROVAL_GRANTED,
    BackfillAuditReport,
    BackfillAuthorizationError,
    ScoringBackfillService,
)

if TYPE_CHECKING:
    from collections.abc import Sequence


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser for offline scoring backfill execution and reporting."""
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.scoring_backfill",
        description=(
            "Audit and optionally backfill missing scoring results for persisted active products. "
            "Defaults to --dry-run (zero database writes)."
        ),
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Evaluate eligible unscored products without writing to PostgreSQL (default).",
    )
    mode_group.add_argument(
        "--execute",
        action="store_true",
        help=(
            "Persist computed scoring results. Remains fail-closed until M3 Stage 5 "
            "scientific approval is granted and also requires --confirm-stage5-approved."
        ),
    )
    parser.add_argument(
        "--confirm-stage5-approved",
        action="store_true",
        help=(
            "Operator acknowledgement flag only (not proof of scientific approval); "
            "writes remain blocked until Stage 5 validation is separately authorized."
        ),
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Keyset-pagination batch size (1-1000, default: 100).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of products to scan in this run.",
    )
    parser.add_argument(
        "--gtin14",
        type=str,
        default=None,
        help="Optional exact 14-digit GTIN-14 to target a single product.",
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=None,
        help="Optional output path to write the structured JSON audit report.",
    )
    return parser


def _format_text_report(report: BackfillAuditReport) -> str:
    lines = [
        f"Scoring Backfill Report ({report.mode})",
        f"  started_at:                 {report.started_at}",
        f"  finished_at:                {report.finished_at}",
        f"  scanned:                    {report.scanned}",
        f"  eligible_v3:                {report.eligible_v3}",
        f"  eligible_v36:               {report.eligible_v36}",
        f"  scored_point:               {report.scored_point}",
        f"  scored_interval:            {report.scored_interval}",
        f"  withheld:                   {report.withheld}",
        f"  skipped_already_scored:     {report.skipped_already_scored}",
        f"  skipped_no_source:          {report.skipped_no_source}",
        f"  skipped_inactive:           {report.skipped_inactive}",
        f"  skipped_unsupported_source: {report.skipped_unsupported_source}",
        f"  integrity_errors:           {report.integrity_errors}",
        f"  failures:                   {report.failures}",
    ]
    if report.grade_counts:
        lines.append(
            f"  grade_counts:               {json.dumps(report.grade_counts, sort_keys=True)}"
        )
    if report.withholding_reason_counts:
        lines.append(
            "  withholding_reason_counts:  "
            f"{json.dumps(report.withholding_reason_counts, sort_keys=True)}"
        )
    return "\n".join(lines)


async def run_cli_async(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, execute dry-run or Stage-5-gated backfill, and emit report."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.execute and not STAGE5_SCIENTIFIC_APPROVAL_GRANTED:
        print(
            "ERROR: --execute is blocked: M3 Stage 5 empirical validation and scientific "
            "approval have not been granted (STAGE5_SCIENTIFIC_APPROVAL_GRANTED=False). "
            "--confirm-stage5-approved is an operator acknowledgement only.",
            file=sys.stderr,
        )
        return 2
    if args.execute and not args.confirm_stage5_approved:
        print(
            "ERROR: --execute requires --confirm-stage5-approved operator acknowledgement "
            "after M3 Stage 5 validation approval.",
            file=sys.stderr,
        )
        return 2

    service = ScoringBackfillService(session_factory=async_session_factory)
    try:
        report = await service.run(
            execute=bool(args.execute),
            stage5_approved=bool(args.confirm_stage5_approved),
            batch_size=args.batch_size,
            limit=args.limit,
            gtin14_filter=args.gtin14,
        )
    except BackfillAuthorizationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        await service.aclose()
        await engine.dispose()

    serialized = json.dumps(report.to_dict(), indent=2, sort_keys=True)
    if args.report_json is not None:
        args.report_json.write_text(serialized + "\n", encoding="utf-8")

    print(_format_text_report(report))
    return 1 if (report.integrity_errors > 0 or report.failures > 0) else 0


def main(argv: Sequence[str] | None = None) -> int:
    """Synchronous console entry point."""
    return asyncio.run(run_cli_async(argv))


if __name__ == "__main__":
    raise SystemExit(main())
