import base64
import binascii
import io
import time

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.config import settings
from app.services.groq_client import call_llm
from app.utils.logging_config import get_logger

logger = get_logger(__name__)

IMAGE_EXTRACTION_PROMPT = """You are a business analyst reviewing a pitch
deck or business document. Extract ALL business information visible in
this image. Be specific — capture:

1. Business/product name
2. The problem being solved
3. Target users or customers described
4. Key features or capabilities mentioned
5. Any pricing, numbers, or metrics shown
6. The industry or domain

Return your findings as a clear, detailed paragraph that could be used
as input to a business analysis pipeline. Do NOT add information not
visible in the image. If the image is unclear or has limited text,
describe what you CAN see and note what's unclear."""


MAX_PDF_CHARS = 20_000

_IMAGE_SIGNATURES = {
    b"\x89PNG": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"GIF8": "image/gif",
    b"RIFF": "image/webp",
}


def _decode_upload(content_b64: str) -> bytes:
    if content_b64.startswith("data:"):
        content_b64 = content_b64.split(",", 1)[-1]
    try:
        data = base64.b64decode(content_b64, validate=True)
    except binascii.Error as e:
        raise ValueError("The uploaded file is not valid base64") from e
    if len(data) > settings.max_file_size_bytes:
        raise ValueError(f"File is larger than {settings.max_file_size_bytes // (1024 * 1024)}MB")
    return data


def _extract_pdf_text(data: bytes) -> str:
    try:
        pages = [page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages]
    except PyPdfError as e:
        raise ValueError("Could not read the PDF file") from e
    text = "\n\n".join(p.strip() for p in pages if p.strip())
    if not text:
        raise ValueError("No text found in the PDF. For a scanned document, upload an image instead.")
    return text[:MAX_PDF_CHARS]


def extract_text_from_file(content_b64: str) -> str:
    """Return the text of an uploaded PDF or image, detected from its contents."""
    data = _decode_upload(content_b64)
    if data.startswith(b"%PDF"):
        return _extract_pdf_text(data)
    for signature, mime in _IMAGE_SIGNATURES.items():
        if data.startswith(signature):
            encoded = base64.b64encode(data).decode()
            return _describe_images([f"data:{mime};base64,{encoded}"])
    raise ValueError("Unsupported file type. Upload a PDF, PNG, JPG, GIF or WEBP file.")


def _describe_images(image_urls: list[str]) -> str:
    start_time = time.time()
    logger.info("Starting image extraction | %d images", len(image_urls))

    content_parts: list[dict] = [{"type": "text", "text": IMAGE_EXTRACTION_PROMPT}]
    content_parts += [{"type": "image_url", "image_url": {"url": url}} for url in image_urls]

    try:
        extracted_text = call_llm(
            messages=[{"role": "user", "content": content_parts}],
            use_vision=True,
            temperature=0.2,
            response_format=None,
        )
    except RuntimeError as e:
        logger.error("Vision model call failed: %s", e)
        raise

    elapsed_ms = (time.time() - start_time) * 1000
    logger.info(
        "Image extraction complete | %.0fms | %d chars extracted",
        elapsed_ms, len(extracted_text),
    )

    return extracted_text
