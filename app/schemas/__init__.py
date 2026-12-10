from datetime import datetime, date
from typing import Optional, List, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ----- Auth -----
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ----- Tags -----
class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    color: str


class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    color: str = Field(default="#6366f1", pattern=r"^#[0-9a-fA-F]{6}$")

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Tag name cannot be empty")
        return cleaned


# ----- Images -----
class ImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    url: str
    thumb_url: str
    width: Optional[int] = None
    height: Optional[int] = None
    file_size: int = 0
    mime_type: str = ""
    alt_text: str
    caption: str
    uploaded_at: datetime
    tags: List[TagOut] = []


class ImageUpdate(BaseModel):
    alt_text: Optional[str] = Field(default=None, max_length=255)
    caption: Optional[str] = Field(default=None, max_length=2000)
    tag_ids: Optional[List[int]] = None


# ----- Posts -----
class PostIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    slug: Optional[str] = Field(default=None, max_length=255)
    content_md: str = ""
    excerpt: Optional[str] = Field(default=None, max_length=500)
    cover_image_id: Optional[int] = None
    status: Literal["draft", "published"] = "draft"
    tag_ids: List[int] = Field(default_factory=list)


class PostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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


class MarkdownPreviewIn(BaseModel):
    content_md: str = ""


class MarkdownPreviewOut(BaseModel):
    content_html: str


# ----- Projects -----
class ProjectIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    slug: Optional[str] = Field(default=None, max_length=255)
    description: str = ""
    tech_stack: List[str] = Field(default_factory=list)
    github_url: Optional[str] = Field(default=None, max_length=512)
    demo_url: Optional[str] = Field(default=None, max_length=512)
    cover_image_id: Optional[int] = None
    featured: bool = False
    display_order: int = 0

    @field_validator("github_url", "demo_url")
    @classmethod
    def validate_http_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("URL must start with http:// or https://")
        return cleaned


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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


# ----- Logs -----
class StudyLogIn(BaseModel):
    log_date: date
    subject: str = Field(min_length=1, max_length=64)
    duration_minutes: int = Field(ge=1, le=1440)
    notes: str = Field(default="", max_length=2000)


class StudyLogOut(StudyLogIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime


class FitnessLogIn(BaseModel):
    log_date: date
    activity: str = Field(min_length=1, max_length=32)
    duration_minutes: int = Field(ge=1, le=1440)
    distance_km: Optional[float] = Field(default=None, ge=0, le=1000)
    notes: str = Field(default="", max_length=2000)


class FitnessLogOut(FitnessLogIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
