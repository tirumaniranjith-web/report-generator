"""Report comparison routes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import ReportRecord, User, get_db
from ..schemas import CompareReportsRequest
from ..security import get_current_user
from ..services.comparison_service import compare_two_reports


router = APIRouter(prefix="/api/comparison", tags=["comparison"])


@router.post("")
def compare_reports(
    payload: CompareReportsRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if payload.baseline_report_id == payload.current_report_id:
        raise HTTPException(status_code=400, detail="Please select two different reports to compare.")
    base = db.query(ReportRecord).filter(ReportRecord.id == payload.baseline_report_id).first()
    curr = db.query(ReportRecord).filter(ReportRecord.id == payload.current_report_id).first()
    if not base or not curr:
        raise HTTPException(status_code=404, detail="One or both selected reports could not be found.")
    return compare_two_reports(base, curr)
