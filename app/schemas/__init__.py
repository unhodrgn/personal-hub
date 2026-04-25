from datetime import datetime, date
from typing import Optional, List
from pydantic import BaseModel, Field


# ----- Auth -----
class LoginIn(BaseModel):
    username: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ----- Tags -----
class TagOut(BaseModel):
    id: int
    name: str
    slug: str
    color: str

    class Config:
        from_attributes = True


class TagIn(BaseModel):
    name: str
    color: str = "#6366f1"


# ----- Images -----
class ImageOut(BaseModel):
    id: int
    filename: str
    url: str
    width: Optional[int] = None
    height: Optional[int] = None
    alt_text: str
    caption: str
    uploaded_at: datetime
    tags: List[TagOut] = []

    class Config:
        from_attributes = True


class ImageUpdate(BaseModel):
    alt_text: Optional[str] = None
    caption: Optional[str] = None
    tag_ids: Optional[List[int]] = None


# ----- Posts -----
class PostIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    slug: Optional[str] = None
    content_md: str = ""
    excerpt: Optional[str] = None
    cover_image_id: Optional[int] = None
    status: str = "draft"
    tag_ids: List[int] = []


class PostOut(BaseModel):
    id: int
    slug: str
    title: str
    content_md: str
    content_html: str
    excerpt: str
    status: str
    cover_image_id: Optional[int]
    published_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    tags: List[TagOut] = []

    class Config:
        from_attributes = True


# ----- Projects -----
class ProjectIn(BaseModel):
    title: str
    slug: Optional[str] = None
    description: str = ""
    tech_stack: List[str] = []
    github_url: Optional[str] = None
    demo_url: Optional[str] = None
    cover_image_id: Optional[int] = None
    featured: bool = False
    display_order: int = 0


class ProjectOut(BaseModel):
    id: int
    slug: str
    title: str
    description: str
    tech_stack: List[str]
    github_url: Optional[str]
    demo_url: Optional[str]
    cover_image_id: Optional[int]
    featured: bool
    display_order: int
    created_at: datetime

    class Config:
        from_attributes = True


# ----- Logs -----
class StudyLogIn(BaseModel):
    log_date: date
    subject: str
    duration_minutes: int = Field(ge=1)
    notes: str = ""


class StudyLogOut(StudyLogIn):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class FitnessLogIn(BaseModel):
    log_date: date
    activity: str
    duration_minutes: int = Field(ge=1)
    distance_km: Optional[float] = None
    notes: str = ""


class FitnessLogOut(FitnessLogIn):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
