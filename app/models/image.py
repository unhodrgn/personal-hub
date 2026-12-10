from datetime import datetime
from pathlib import Path
from typing import List, TYPE_CHECKING

from sqlalchemy import String, Integer, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import settings
from app.database import Base, utc_now
from app.models.tag import image_tags
from app.services.images import thumb_rel_path

if TYPE_CHECKING:
    from app.models.tag import Tag


class Image(Base):
    __tablename__ = "images"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str] = mapped_column(String(512))
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    mime_type: Mapped[str] = mapped_column(String(64), default="")
    alt_text: Mapped[str] = mapped_column(String(255), default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    taken_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    tags: Mapped[List["Tag"]] = relationship(secondary=image_tags, lazy="selectin")

    @property
    def url(self) -> str:
        return f"/uploads/{self.filename}"

    @property
    def thumb_url(self) -> str:
        thumb_rel = thumb_rel_path(self.filename)
        if (Path(settings.UPLOAD_DIR) / thumb_rel).exists():
            return f"/uploads/{thumb_rel}"
        return self.url
