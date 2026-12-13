"""Report endpoint: a signed-in user reports a listing to the backoffice."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.api.auth import CurrentUser
from app.api.dependencies import Session
from app.repositories.listings import find_available_listing
from app.repositories.reports import create_report, report_response
from app.schemas.report import ReportRequest, ReportResponse

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post(
    "",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"description": "You cannot report your own listing"},
        401: {"description": "Not signed in"},
        404: {"description": "Listing not found or unavailable"},
        409: {"description": "You already reported this listing"},
    },
)
async def report_listing(
    body: ReportRequest, user: CurrentUser, session: Session
) -> ReportResponse:
    """Report an available listing. Each user can report a listing once."""
    try:
        listing_id = UUID(body.listing_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Listing not found") from None
    listing = await find_available_listing(session, listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    if listing.publisher.id == str(user.id):
        raise HTTPException(
            status_code=400, detail="You cannot report your own listing."
        )

    report = await create_report(session, user.id, listing_id, body.reason, body.note)
    if report is None:
        raise HTTPException(
            status_code=409, detail="You already reported this listing."
        )
    return report_response(report)
