from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from slugify import slugify
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_user
from app.models import Project
from app.schemas import ProjectIn, ProjectOut

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("", response_model=List[ProjectOut])
def list_projects(
    db: Session = Depends(get_db),
    featured: Optional[bool] = None,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    query = db.query(Project)
    if featured is not None:
        query = query.filter(Project.featured == featured)
    return (
        query.order_by(Project.display_order, Project.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get("/{slug}", response_model=ProjectOut)
def get_project(slug: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.slug == slug).first()
    if not project:
        raise HTTPException(404, "Project not found")
    return project


@router.post("", response_model=ProjectOut, dependencies=[Depends(require_user)])
def create_project(payload: ProjectIn, db: Session = Depends(get_db)):
    slug = slugify(payload.slug or payload.title)
    if not slug:
        raise HTTPException(422, "Could not derive a valid slug from title/slug")
    if db.query(Project).filter(Project.slug == slug).first():
        raise HTTPException(409, "Slug already in use")
    project = Project(**{**payload.model_dump(), "slug": slug})
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.put("/{project_id}", response_model=ProjectOut, dependencies=[Depends(require_user)])
def update_project(project_id: int, payload: ProjectIn, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    new_slug = slugify(payload.slug or payload.title)
    if not new_slug:
        raise HTTPException(422, "Could not derive a valid slug from title/slug")
    if new_slug != project.slug and db.query(Project).filter(Project.slug == new_slug).first():
        raise HTTPException(409, "Slug already in use")
    for k, v in payload.model_dump().items():
        setattr(project, k, v)
    project.slug = new_slug
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", dependencies=[Depends(require_user)])
def delete_project(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    db.delete(project)
    db.commit()
    return {"ok": True}
