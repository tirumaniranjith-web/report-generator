"""OWASP catalogs and category-aware mapping API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException

from ..database import User
from ..schemas import FindingItem
from ..security import get_current_user
from ..services.owasp_mapper import get_edition_data, load_owasp_catalogs, map_finding_to_owasp


router = APIRouter(prefix="/api/owasp", tags=["owasp"])


@router.get("/catalogs")
def get_owasp_catalogs(_: User = Depends(get_current_user)):
    return load_owasp_catalogs()


@router.get("/categories")
def get_categories_for_assessment(
    assessment_category: str,
    edition: Optional[str] = None,
    _: User = Depends(get_current_user),
):
    try:
        chosen_ed, ed_data = get_edition_data(assessment_category, edition)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "assessment_category": assessment_category,
        "edition": chosen_ed,
        "standard": ed_data["standard"],
        "table_title": ed_data["table_title"],
        "categories": ed_data["categories"],
    }


@router.post("/map-preview")
def preview_finding_mapping(
    finding: FindingItem,
    assessment_category: str,
    edition: Optional[str] = None,
    _: User = Depends(get_current_user),
):
    return map_finding_to_owasp(finding, assessment_category, edition)
