import os
import shutil
from fastapi import APIRouter, File, UploadFile, Form, HTTPException
from fastapi import status
from fastapi.responses import JSONResponse
from typing import Optional

from app.schemas import AnalyzeRequest, AnalyzeResponse
from app.services import analyze_case
from app.config import UPLOADS_DIR

router = APIRouter()

@router.get("/health")
async def health():
    return {"status": "ok"}

@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    text: str = Form(..., description="Symptoms or patient complaint"),
    image: Optional[UploadFile] = File(None),
    image_url: Optional[str] = Form(None)
):
    """
    Analyze symptoms + optional image.
    Accepts multipart form with either an image file or a public image_url.
    """
    # Validate input
    if not text or text.strip() == "":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Text (symptoms) is required.")

    saved_image_path = None
    # If file uploaded, save it
    if image is not None:
        filename = image.filename
        dest_path = os.path.join(UPLOADS_DIR, filename)
        # Save uploaded file
        with open(dest_path, "wb") as buffer:
            shutil.copyfileobj(image.file, buffer)
        saved_image_path = dest_path

    # If no file but image_url provided, use that instead
    if saved_image_path is None and image_url:
        saved_image_path = image_url

    try:
        response = await analyze_case(text=text, image_path_or_url=saved_image_path)
    except Exception as e:
        # Bubble up a reasonable error
        raise HTTPException(status_code=500, detail=f"Internal processing error: {str(e)}")

    return response
