import io

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse

from app.database import SessionLocal
from app.services.psx_service import PSXService
from pydantic import BaseModel
from typing import List, Optional


class DownloadReportsRequest(BaseModel):
    years: List[int]
    frequencies: List[str]

router = APIRouter(
    prefix="/psx",
    tags=["PSX"]
)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/sectors")
def psx_sectors(db: Session = Depends(get_db)):
    service = PSXService(db)
    return service.get_sectors()

@router.get("/companies")
def psx_companies(db: Session = Depends(get_db)):
    service = PSXService(db)
    return service.get_companies()

@router.get("/sync-companies")
def sync(db=Depends(get_db)):
    PSXService(db).sync_companies()
    return {"status": "Companies synced"}

@router.post("/download-reports")
def download(req: DownloadReportsRequest, db = Depends(get_db)):
    PSXService(db).download_reports(req.years, req.frequencies)
    return {"status": "Reports downloaded"}

@router.get("/failed-reports")
def get_failed_reports(
    year: Optional[int] = Query(None),
    db: Session = Depends(get_db)
):
    service = PSXService(db)
    return service.get_failed_reports(year)

@router.get("/pdf")
def get_report_pdf(
    symbol: str,
    year: int,
    frequency: str,
    db: Session = Depends(get_db)
):
    try:
        service = PSXService(db)
        pdf_bytes = service.get_pdf(symbol, year, frequency)
    except ValueError:
        raise HTTPException(status_code=404, detail="PDF not found")

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{symbol}_{year}_{frequency}.pdf"'
        }
    )

@router.post("/retry-failed-reports")
def retry_failed(db = Depends(get_db)):
    PSXService(db).retry_failed_reports()
    return {"status": "Retry completed"}
