"""PostgreSQL report writes and mapping to the public API response."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.report import Report
from app.schemas.report import ReportResponse

ONE_REPORT_PER_USER = "uq_reports_reporter_listing"


def report_response(report: Report) -> ReportResponse:
    return ReportResponse(
        id=str(report.id),
        listing_id=str(report.listing_id),
        reason=report.reason,
        note=report.note,
        status=report.status,
        created_at=report.created_at,
    )


async def create_report(
    session: AsyncSession,
    reporter_id: UUID,
    listing_id: UUID,
    reason: str,
    note: str | None,
) -> Report | None:
    """Save a report. Returns None if this user already reported the listing."""
    report = Report(
        reporter_id=reporter_id, listing_id=listing_id, reason=reason, note=note
    )
    session.add(report)
    try:
        await session.flush()
    except IntegrityError as error:
        await session.rollback()
        if ONE_REPORT_PER_USER in str(error.orig):
            return None
        raise
    # Load values the database filled in: status and created_at.
    await session.refresh(report)
    await session.commit()
    return report
