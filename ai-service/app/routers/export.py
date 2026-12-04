from html import escape

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.routers.pipeline import build_session_response, get_owned_session
from app.services.pdf_export import generate_brd_pdf
from app.utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api/export", tags=["export"])


def _escape_markup(value):
    """reportlab reads strings as markup, so '<' or '&' in a report would break the PDF."""
    if isinstance(value, str):
        return escape(value, quote=False)
    if isinstance(value, list):
        return [_escape_markup(v) for v in value]
    if isinstance(value, dict):
        return {k: _escape_markup(v) for k, v in value.items()}
    return value


@router.get("/pdf/{session_id}")
def export_pdf(
    session_id: str,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """Download a BRD as a PDF file."""
    data = build_session_response(get_owned_session(db, session_id, user_id))
    try:
        pdf_bytes = generate_brd_pdf(_escape_markup(data))
    except Exception as e:
        logger.error("PDF generation failed: %s", e)
        raise HTTPException(status_code=500, detail="PDF generation failed")

    # HTTP header values must stay ASCII.
    safe_name = "".join(c if c.isascii() and c.isalnum() else "_" for c in data["startup_name"] or "brd")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.pdf"'},
    )
