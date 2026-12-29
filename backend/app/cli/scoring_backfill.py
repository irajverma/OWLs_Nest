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
    PROVISIONAL_LAUNCH_BACKFILL_ENABLED,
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
            "Operator acknowledgement flag for post-Stage-5 scientific runs; "
            "blocked while STAGE5_SCIENTIFIC_APPROVAL_GRANTED is False."
        ),
    )
    parser.add_argument(
        "--confirm-provisional-launch",
        action="store_true",
        help=(
            "Authorize Wave-1 provisional OWL launch backfill (v2.0.0 provisional categories "
            "and/or controlled v3->v3.6 upgrades) under explicit provisional disclaimer."
        ),
    )
    parser.add_argument(
        "--upgrade-v3-from-off",
        action="store_true",
        help=(
            "When executing backfill, fetch OFF v3.6 snapshots for legacy v3 products "
            "(rate-limited at <=10 req/min) so they evaluate under v2.0.0."
        ),
    )
    parser.add_argument(
        "--upgrade-scored-to-v2",
        "--upgrade-scored-to-target",
        dest="upgrade_scored_to_target",
        action="store_true",
        help=(
            "Opt-in with --execute --confirm-provisional-launch: append-only upgrade of products "
            "whose current score engine differs from --target-engine without altering historical rows."
        ),
    )
    parser.add_argument(
        "--target-engine",
        choices=("v2.0.0", "v3.0.0"),
        default="v2.0.0",
        help="Target scoring engine version for dry-run or execution (default: v2.0.0).",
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
        f"  upgraded_v3_to_v36:         {report.upgraded_v3_to_v36}",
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
    if args.execute:
        if args.confirm_stage5_approved and args.confirm_provisional_launch:
            print(
                "ERROR: Pass either --confirm-stage5-approved or --confirm-provisional-launch, "
                "not both.",
                file=sys.stderr,
            )
            return 2
        if args.confirm_stage5_approved:
            if not STAGE5_SCIENTIFIC_APPROVAL_GRANTED:
                print(
                    "ERROR: --execute is blocked: M3 Stage 5 empirical validation and scientific "
                    "approval have not been granted (STAGE5_SCIENTIFIC_APPROVAL_GRANTED=False). "
                    "--confirm-stage5-approved is an operator acknowledgement only.",
                    file=sys.stderr,
                )
                return 2
        elif args.confirm_provisional_launch:
            if not PROVISIONAL_LAUNCH_BACKFILL_ENABLED:
                print(
                    "ERROR: Provisional launch backfill is disabled "
                    "(PROVISIONAL_LAUNCH_BACKFILL_ENABLED=False).",
                    file=sys.stderr,
                )
                return 2
        else:
            print(
                "ERROR: --execute requires --confirm-provisional-launch or "
                "--confirm-stage5-approved (after Stage 5 approval).",
                file=sys.stderr,
            )
            return 2

    service = ScoringBackfillService(
        session_factory=async_session_factory,
        target_engine_version=args.target_engine,
    )
    try:
        report = await service.run(
            execute=bool(args.execute),
            stage5_approved=bool(args.confirm_stage5_approved),
            provisional_launch=bool(args.confirm_provisional_launch),
            upgrade_v3_from_off=bool(args.upgrade_v3_from_off),
            upgrade_scored_to_v2=bool(args.upgrade_scored_to_target),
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
