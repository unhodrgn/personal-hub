# Personal Hub

Personal website với blog (Markdown), gallery ảnh, project showcase, và dashboard study/fitness logs.

**Tech stack:** FastAPI · PostgreSQL · SQLAlchemy 2 · Alembic · Jinja2 · Tailwind (CDN) · JWT auth · Docker.

---

## Yêu cầu

- Docker + Docker Compose
  HOẶC
- Python 3.12 + Postgres 14+ chạy local

---

## Chạy nhanh với Docker (recommended)

```bash
# 1. Copy env mẫu
cp .env.example .env

# 2. (QUAN TRỌNG) Sửa .env:
#    - SECRET_KEY: openssl rand -hex 32
#    - ADMIN_PASSWORD: đổi password admin
#    - POSTGRES_PASSWORD: đổi password DB

# 3. Khởi động
docker compose up --build

# Lần đầu sẽ:
#  - tạo Postgres container
#  - chạy alembic migration tự động
#  - tạo admin user từ ADMIN_USERNAME/ADMIN_PASSWORD
#  - khởi động uvicorn với auto-reload
```

Mở browser:
- **Public site:** http://localhost:8000
- **Admin:** http://localhost:8000/admin/login (đăng nhập bằng `ADMIN_USERNAME`/`ADMIN_PASSWORD` trong `.env`)
- **API docs (Swagger):** http://localhost:8000/docs

Stop bằng `Ctrl+C` hoặc `docker compose down`. Data Postgres lưu trong Docker volume `pgdata`, ảnh lưu trong folder `./uploads/` ngoài host.

---

## Chạy local không Docker

```bash
# 1. Cài Postgres, tạo DB
createdb personal_hub

# 2. Setup venv
python -m venv .venv
source .venv/bin/activate    # Linux/Mac
pip install -r requirements.txt

# 3. Env
cp .env.example .env
# Sửa DATABASE_URL: postgresql://USER:PASS@localhost:5432/personal_hub

# 4. Migrate
alembic upgrade head

# 5. Run
uvicorn app.main:app --reload
```

---

## Cấu trúc project

```
personal-hub/
├── docker-compose.yml          # Postgres + app
├── Dockerfile
├── requirements.txt
├── alembic.ini
├── alembic/
│   ├── env.py
│   └── versions/
│       └── 0001_initial.py     # Tạo toàn bộ schema
├── app/
│   ├── main.py                 # FastAPI entry
│   ├── config.py               # Settings (Pydantic)
│   ├── database.py             # SQLAlchemy engine + Base
│   ├── dependencies.py         # Auth deps
│   ├── models/                 # SQLAlchemy ORM models
│   │   ├── user.py
│   │   ├── post.py
│   │   ├── image.py
│   │   ├── tag.py              # Tag + post_tags + image_tags (M:N)
│   │   ├── project.py
│   │   ├── study_log.py
│   │   └── fitness_log.py
│   ├── schemas/                # Pydantic request/response
│   ├── services/               # Business logic
│   │   ├── auth.py             # JWT + bcrypt
│   │   ├── markdown.py         # MD render + Pygments
│   │   └── images.py           # Upload + Pillow
│   ├── routers/                # FastAPI routes
│   │   ├── auth.py
│   │   ├── posts.py
│   │   ├── images.py
│   │   ├── projects.py
│   │   ├── tags.py
│   │   ├── dashboard.py        # Study/fitness logs + stats
│   │   └── pages.py            # Server-side rendered HTML
│   ├── templates/              # Jinja2 templates
│   │   ├── base.html
│   │   ├── home.html
│   │   ├── blog/
│   │   ├── projects.html
│   │   ├── gallery.html
│   │   └── admin/              # Admin panel
│   └── static/css/style.css    # Markdown + syntax highlight CSS
└── uploads/                    # User-uploaded images (gitignored)
```

---

## Database schema

ER tóm tắt:
- `users` (1 record cho mày là đủ)
- `posts` ──┬── `post_tags` ─── `tags`
            └── (FK) `images` (cover)
- `images` ─── `image_tags` ─── `tags`
- `projects` ── (FK) `images` (cover), `tech_stack` JSON
- `study_logs`, `fitness_logs` (độc lập)

Junction tables `post_tags` và `image_tags` áp dụng M:N relationship đúng chuẩn (composite PK, ON DELETE CASCADE).

---

## Workflow điển hình

1. Login `/admin/login` với credentials trong `.env`
2. **Upload ảnh** ở `/admin/images` (hoặc dùng API `POST /api/images`)
3. **Tạo blog post** ở `/admin/posts/new`:
   - Viết Markdown trong textarea
   - Chọn cover image từ ảnh đã upload
   - Tạo tag mới hoặc chọn tag có sẵn
   - Set status = published khi muốn xuất bản
4. **Showcase project** ở `/admin/projects` — link tới GitHub, Demo URL
5. **Log study/fitness** ở `/admin/logs` (có thể log nhiều lần trong ngày)
6. Public site tự render mọi thứ ở `/`, `/blog`, `/projects`, `/gallery`

---

## API endpoints chính

Toàn bộ API docs ở `/docs` (Swagger UI). Gọi tay với curl:

```bash
# Login -> JWT
curl -X POST localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}'

# List published posts (public)
curl localhost:8000/api/posts?status=published

# Create post (cần Bearer token)
curl -X POST localhost:8000/api/posts \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Hello","content_md":"# Hi\n\nFirst post.","status":"published","tag_ids":[]}'

# Stats dashboard
curl localhost:8000/api/dashboard/stats?days=7 \
  -H "Authorization: Bearer $TOKEN"
```

---

## Migration mới (khi đổi schema)

```bash
# Sau khi sửa model trong app/models/
docker compose exec app alembic revision --autogenerate -m "add new field"
docker compose exec app alembic upgrade head
```

---

## Deploy production (gợi ý)

- **VPS rẻ:** Hetzner CX22 (~$4/month) hoặc DigitalOcean droplet $6/month
- **Reverse proxy:** Caddy (auto HTTPS) hoặc Nginx + certbot
- **Storage ảnh sau này:** Cloudflare R2 (free 10GB) — chỉ cần đổi `services/images.py` sang boto3 với endpoint R2
- **Domain:** Cloudflare Registrar hoặc Namecheap

Cần làm trước khi deploy:
1. Đổi `SECRET_KEY` thành chuỗi random dài
2. Đổi `ADMIN_PASSWORD` mạnh
3. Đặt `POSTGRES_PASSWORD` mạnh
4. Bỏ `--reload` trong `docker-compose.yml` (sửa `command:`)
5. Chạy sau reverse proxy có HTTPS, set cookie `secure=True` trong `auth.py` router

---

## TODO / có thể mở rộng sau

- [ ] RSS feed cho blog (`feedgen` package)
- [ ] Sitemap.xml + SEO meta tags chi tiết hơn
- [ ] Comment system (Giscus — không cần code, chỉ embed)
- [ ] Charts dashboard (Chart.js để vẽ study time theo subject)
- [ ] Dark mode (Tailwind `dark:` classes)
- [ ] Multi-language (thêm cột `language` vào `posts`)
- [ ] Image thumbnails (Pillow resize → lưu thêm bản nhỏ)
- [ ] Search engine tốt hơn (Postgres full-text search với `tsvector`)
- [ ] Backup script (pg_dump cron + rsync uploads)

---

## Troubleshooting

**`psycopg2` build error khi pip install:**
- Linux: `sudo apt install libpq-dev`
- Mac: `brew install postgresql`

**Alembic không thấy model mới:**
- Phải import model trong `alembic/env.py` (đã import sẵn — nếu thêm model mới, thêm vào list import).

**Ảnh upload không hiện:**
- Check folder `uploads/` có quyền ghi
- Restart Docker để mount lại volume

**Login fail:**
- Check `ADMIN_USERNAME`/`ADMIN_PASSWORD` trong `.env`
- Lần đầu chạy phải có DB connection thành công thì admin mới được seed

---

Built with care. Have fun customizing!
