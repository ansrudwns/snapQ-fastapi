"""Multipart endpoint for the SNAP-Q demonstration inference pipeline."""

import asyncio
import io
import json
import zipfile
from pathlib import Path
from typing import List

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from app.service import estimate_cv_service, estimate_ml_service
from app.service.upload_service import (
    MAX_UPLOAD_BYTES,
    UploadValidationError,
    parse_requested_filenames,
    store_uploaded_image,
)


router = APIRouter()
APP_PATH = Path(__file__).resolve().parent.parent
UPLOAD_ROOT = APP_PATH / "uploads"
OUTPUT_ROOT = APP_PATH / "ml_outputs"


@router.post("/estimate")
async def upload_file(
    files: List[UploadFile] = File(...),
    filePathList: List[str] = Form(...),
):
    try:
        filenames = parse_requested_filenames(filePathList, expected_count=len(files))
        for uploaded_file, filename in zip(files, filenames):
            content = await uploaded_file.read(MAX_UPLOAD_BYTES + 1)
            save_path = await asyncio.to_thread(
                store_uploaded_image, UPLOAD_ROOT, filename, content
            )
            cv_response = await asyncio.to_thread(
                estimate_cv_service.estimate_custom_vision, save_path
            )
            await asyncio.to_thread(
                estimate_ml_service.estimate_torch_vision, cv_response
            )
    except UploadValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503, detail="Inference service is unavailable"
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Image analysis failed") from exc
    finally:
        await asyncio.gather(
            *(uploaded_file.close() for uploaded_file in files),
            return_exceptions=True,
        )

    zip_buffer = io.BytesIO()
    all_json_results = []

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for filename in filenames:
            base_name = Path(filename).stem
            json_path = OUTPUT_ROOT / f"{base_name}_cost.json"
            image_path = OUTPUT_ROOT / f"{base_name}_image.jpg"
            if not json_path.is_file() or not image_path.is_file():
                raise HTTPException(status_code=500, detail="Inference output is incomplete")

            with json_path.open("r", encoding="utf-8") as result_file:
                all_json_results.append(json.load(result_file))
            zip_file.write(image_path, arcname=image_path.name)

        result_json = json.dumps(
            all_json_results, ensure_ascii=False, indent=2
        ).encode("utf-8")
        zip_file.writestr("result.json", result_json)

    zip_buffer.seek(0)
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=result.zip"},
    )
