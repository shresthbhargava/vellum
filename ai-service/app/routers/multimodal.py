import time

from fastapi import APIRouter, Depends, HTTPException

from app.models.common import MultimodalExtractionRequest, ExtractionResponse, ErrorResponse
from app.rate_limit import rate_limited_user
from app.services import multimodal_parser, extraction_agent
from app.utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["multimodal"], dependencies=[Depends(rate_limited_user)])


@router.post("/multimodal-extraction", response_model=ExtractionResponse, responses={500: {"model": ErrorResponse}})
def multimodal_extract(request: MultimodalExtractionRequest):
    start = time.time()
    parts = [request.text] if request.text else []
    try:
        parts += [multimodal_parser.extract_text_from_file(f) for f in request.images]
        if not parts:
            raise HTTPException(status_code=400, detail="No text or files provided for extraction")
        result = extraction_agent.extract_business_data("\n\n".join(parts))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except RuntimeError as e:
        logger.error("Multimodal extraction failed: %s", e)
        raise HTTPException(status_code=500, detail="Extraction failed")
    return ExtractionResponse(
        status="success",
        data=result.model_dump(),
        processing_time_ms=round((time.time() - start) * 1000, 1),
    )
