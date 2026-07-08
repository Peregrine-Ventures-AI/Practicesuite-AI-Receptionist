"""Knowledge Base: categories, articles (approval workflow, versions), attachments."""
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import FileResponse

from database import db
from models import (KBCategory, Article, ArticleCreate, ArticleUpdate, ArticleListItem,
                    ArticleListResponse, ArticleVersion, ArticleAttachment)
from auth import get_current_user, require_roles, practice_scope, MANAGER_ROLES, ADMIN_ROLES
from audit import log_audit

router = APIRouter(prefix="/kb", tags=["knowledge-base"])

UPLOAD_DIR = Path(__file__).parent / "uploads" / "kb"
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_EXTRACT_CHARS = 20000


async def _resolve_practice_id(user: dict) -> str:
    if user.get("practice_id"):
        return user["practice_id"]
    doc = await db.practices.find_one({}, {"_id": 0, "id": 1})
    if not doc:
        raise HTTPException(status_code=400, detail="No practice exists")
    return doc["id"]


async def _get_article(article_id: str, user: dict) -> dict:
    doc = await db.kb_articles.find_one({"id": article_id, **practice_scope(user)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Article not found")
    return doc


def _extract_text(path: Path, ext: str):
    """Returns (extracted_text, note). Extraction failures degrade gracefully."""
    try:
        if ext in (".txt", ".csv"):
            return path.read_text(encoding="utf-8", errors="ignore")[:MAX_EXTRACT_CHARS], None
        if ext == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            if not text:
                return None, "PDF contained no extractable text (scanned image?) — stored attachment-only"
            return text[:MAX_EXTRACT_CHARS], None
        if ext == ".docx":
            import docx
            document = docx.Document(str(path))
            text = "\n".join(p.text for p in document.paragraphs if p.text.strip())
            if not text:
                return None, "DOCX contained no extractable text — stored attachment-only"
            return text[:MAX_EXTRACT_CHARS], None
    except Exception as e:  # noqa: BLE001 — extraction is best-effort by spec
        return None, f"Text extraction failed ({type(e).__name__}) — stored attachment-only"
    return None, "Unsupported type — stored attachment-only"


# ---------------- Categories ----------------

@router.get("/categories", response_model=List[KBCategory])
async def list_categories(user: dict = Depends(get_current_user)):
    pid = await _resolve_practice_id(user)
    docs = await db.kb_categories.find({"practice_id": pid}, {"_id": 0}).sort("name", 1).to_list(100)
    return [KBCategory(**d) for d in docs]


@router.post("/categories", response_model=KBCategory, status_code=201)
async def create_category(body: dict, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="Category name required")
    pid = await _resolve_practice_id(user)
    if await db.kb_categories.find_one({"practice_id": pid, "name": name}):
        raise HTTPException(status_code=409, detail="Category already exists")
    cat = KBCategory(practice_id=pid, name=name)
    await db.kb_categories.insert_one(dict(cat.model_dump()))
    await log_audit(user, "kb_category_created", "kb_category", entity_id=cat.id, metadata={"name": name})
    return cat


@router.delete("/categories/{category_id}")
async def delete_category(category_id: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    pid = await _resolve_practice_id(user)
    in_use = await db.kb_articles.count_documents({"practice_id": pid, "category_id": category_id})
    if in_use:
        raise HTTPException(status_code=409, detail=f"Category is used by {in_use} article(s)")
    result = await db.kb_categories.delete_one({"id": category_id, "practice_id": pid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Category not found")
    await log_audit(user, "kb_category_deleted", "kb_category", entity_id=category_id)
    return {"ok": True}


# ---------------- Articles ----------------

async def _enrich(docs: list) -> List[ArticleListItem]:
    cats = {c["id"]: c["name"] async for c in db.kb_categories.find({}, {"_id": 0})}
    return [ArticleListItem(**d, category_name=cats.get(d.get("category_id"))) for d in docs]


@router.get("/articles", response_model=ArticleListResponse)
async def list_articles(
    user: dict = Depends(get_current_user),
    search: Optional[str] = None,
    category_id: Optional[str] = None,
    status: Optional[str] = None,
    tag: Optional[str] = None,
    page: int = 1,
    limit: int = 25,
):
    query = practice_scope(user)
    if category_id:
        query["category_id"] = category_id
    if status:
        query["status"] = status
    if tag:
        query["tags"] = tag.lower()
    if search:
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        query["$or"] = [{"title": rx}, {"body": rx}, {"tags": rx}]
    total = await db.kb_articles.count_documents(query)
    page = max(1, page)
    limit = min(max(1, limit), 100)
    pages = max(1, -(-total // limit))
    docs = (await db.kb_articles.find(query, {"_id": 0})
            .sort("updated_at", -1).skip((page - 1) * limit).limit(limit).to_list(limit))
    return ArticleListResponse(items=await _enrich(docs), total=total, page=page, pages=pages)


@router.post("/articles", response_model=Article, status_code=201)
async def create_article(req: ArticleCreate, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    pid = await _resolve_practice_id(user)
    article = Article(**req.model_dump(), practice_id=pid, created_by=user["id"])
    article.tags = [t.strip().lower() for t in article.tags if t.strip()]
    await db.kb_articles.insert_one(dict(article.model_dump(mode="json")))
    await log_audit(user, "kb_article_created", "kb_article", entity_id=article.id,
                    metadata={"title": article.title})
    return article


@router.get("/articles/{article_id}", response_model=ArticleListItem)
async def get_article(article_id: str, user: dict = Depends(get_current_user)):
    doc = await _get_article(article_id, user)
    return (await _enrich([doc]))[0]


async def _snapshot_version(doc: dict, user: dict):
    await db.kb_article_versions.insert_one({
        "id": str(uuid.uuid4()), "article_id": doc["id"], "version": doc["version"],
        "title": doc["title"], "body": doc["body"], "tags": doc.get("tags") or [],
        "edited_by": user["id"], "edited_at": datetime.now(timezone.utc).isoformat(),
    })


@router.put("/articles/{article_id}", response_model=Article)
async def update_article(article_id: str, req: ArticleUpdate,
                         user: dict = Depends(require_roles(*MANAGER_ROLES))):
    existing = await _get_article(article_id, user)
    updates = req.model_dump(exclude_unset=True)
    if not updates:
        return Article(**existing)
    if "tags" in updates and updates["tags"] is not None:
        updates["tags"] = [t.strip().lower() for t in updates["tags"] if t.strip()]
    await _snapshot_version(existing, user)
    updates["version"] = existing["version"] + 1
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    # Content edits invalidate approval — must go through the workflow again
    if existing["status"] in ("approved", "pending_approval"):
        updates["status"] = "draft"
        updates["approved_by"] = None
    await db.kb_articles.update_one({"id": article_id}, {"$set": updates})
    await log_audit(user, "kb_article_updated", "kb_article", entity_id=article_id,
                    metadata={"fields": list(updates.keys()), "new_version": updates["version"]})
    return Article(**{**existing, **updates})


@router.delete("/articles/{article_id}")
async def delete_article(article_id: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    existing = await _get_article(article_id, user)
    for att in existing.get("attachments") or []:
        try:
            os.remove(UPLOAD_DIR / f"{att['id']}_{att['filename']}")
        except OSError:
            pass
    await db.kb_articles.delete_one({"id": article_id})
    await db.kb_article_versions.delete_many({"article_id": article_id})
    await log_audit(user, "kb_article_deleted", "kb_article", entity_id=article_id,
                    metadata={"title": existing["title"]})
    return {"ok": True}


# ---------------- Approval workflow ----------------

async def _set_status(article_id, user, new_status, action, extra=None):
    updates = {"status": new_status, "updated_at": datetime.now(timezone.utc).isoformat(), **(extra or {})}
    await db.kb_articles.update_one({"id": article_id}, {"$set": updates})
    await log_audit(user, action, "kb_article", entity_id=article_id)
    doc = await db.kb_articles.find_one({"id": article_id}, {"_id": 0})
    return Article(**doc)


@router.post("/articles/{article_id}/submit", response_model=Article)
async def submit_for_approval(article_id: str, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    existing = await _get_article(article_id, user)
    if existing["status"] != "draft":
        raise HTTPException(status_code=409, detail=f"Only drafts can be submitted (currently {existing['status']})")
    return await _set_status(article_id, user, "pending_approval", "kb_article_submitted")


@router.post("/articles/{article_id}/approve", response_model=Article)
async def approve_article(article_id: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    existing = await _get_article(article_id, user)
    if existing["status"] != "pending_approval":
        raise HTTPException(status_code=409, detail=f"Only pending articles can be approved (currently {existing['status']})")
    return await _set_status(article_id, user, "approved", "kb_article_approved",
                             extra={"approved_by": user["id"]})


@router.post("/articles/{article_id}/reject", response_model=Article)
async def reject_article(article_id: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    existing = await _get_article(article_id, user)
    if existing["status"] != "pending_approval":
        raise HTTPException(status_code=409, detail=f"Only pending articles can be rejected (currently {existing['status']})")
    return await _set_status(article_id, user, "draft", "kb_article_rejected",
                             extra={"approved_by": None})


@router.post("/articles/{article_id}/archive", response_model=Article)
async def archive_article(article_id: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    await _get_article(article_id, user)
    return await _set_status(article_id, user, "archived", "kb_article_archived")


@router.post("/articles/{article_id}/unarchive", response_model=Article)
async def unarchive_article(article_id: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    existing = await _get_article(article_id, user)
    if existing["status"] != "archived":
        raise HTTPException(status_code=409, detail="Article is not archived")
    return await _set_status(article_id, user, "draft", "kb_article_unarchived",
                             extra={"approved_by": None})


# ---------------- Versions ----------------

@router.get("/articles/{article_id}/versions", response_model=List[ArticleVersion])
async def list_versions(article_id: str, user: dict = Depends(get_current_user)):
    await _get_article(article_id, user)
    docs = await db.kb_article_versions.find(
        {"article_id": article_id}, {"_id": 0}).sort("version", -1).to_list(100)
    editors = {u["id"]: u["name"] async for u in db.users.find({}, {"_id": 0, "id": 1, "name": 1})}
    return [ArticleVersion(**d, edited_by_name=editors.get(d.get("edited_by"))) for d in docs]


@router.post("/articles/{article_id}/versions/{version_id}/restore", response_model=Article)
async def restore_version(article_id: str, version_id: str,
                          user: dict = Depends(require_roles(*MANAGER_ROLES))):
    existing = await _get_article(article_id, user)
    version = await db.kb_article_versions.find_one({"id": version_id, "article_id": article_id}, {"_id": 0})
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    await _snapshot_version(existing, user)
    updates = {
        "title": version["title"], "body": version["body"], "tags": version.get("tags") or [],
        "version": existing["version"] + 1, "status": "draft", "approved_by": None,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.kb_articles.update_one({"id": article_id}, {"$set": updates})
    await log_audit(user, "kb_article_version_restored", "kb_article", entity_id=article_id,
                    metadata={"restored_version": version["version"]})
    return Article(**{**existing, **updates})


# ---------------- Attachments ----------------

@router.post("/articles/{article_id}/attachments", response_model=Article)
async def upload_attachment(article_id: str, file: UploadFile = File(...),
                            user: dict = Depends(require_roles(*MANAGER_ROLES))):
    existing = await _get_article(article_id, user)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=422, detail=f"Only {', '.join(sorted(ALLOWED_EXTENSIONS))} files are allowed")
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 10MB limit")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    att_id = str(uuid.uuid4())
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", file.filename or f"file{ext}")
    path = UPLOAD_DIR / f"{att_id}_{safe_name}"
    path.write_bytes(content)

    text, note = _extract_text(path, ext)
    attachment = ArticleAttachment(
        id=att_id, filename=safe_name, content_type=file.content_type or "application/octet-stream",
        size=len(content), extracted=bool(text), extraction_note=note, extracted_text=text,
        uploaded_at=datetime.now(timezone.utc).isoformat(),
    )
    await db.kb_articles.update_one(
        {"id": article_id},
        {"$push": {"attachments": dict(attachment.model_dump())},
         "$set": {"updated_at": datetime.now(timezone.utc).isoformat()}})
    await log_audit(user, "kb_attachment_uploaded", "kb_article", entity_id=article_id,
                    metadata={"filename": safe_name, "extracted": bool(text)})
    doc = await db.kb_articles.find_one({"id": article_id}, {"_id": 0})
    return Article(**doc)


@router.get("/attachments/{attachment_id}/download")
async def download_attachment(attachment_id: str, user: dict = Depends(get_current_user)):
    doc = await db.kb_articles.find_one(
        {"attachments.id": attachment_id, **practice_scope(user)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Attachment not found")
    att = next(a for a in doc["attachments"] if a["id"] == attachment_id)
    path = UPLOAD_DIR / f"{attachment_id}_{att['filename']}"
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")
    return FileResponse(str(path), filename=att["filename"], media_type=att["content_type"])


@router.delete("/articles/{article_id}/attachments/{attachment_id}", response_model=Article)
async def delete_attachment(article_id: str, attachment_id: str,
                            user: dict = Depends(require_roles(*MANAGER_ROLES))):
    existing = await _get_article(article_id, user)
    att = next((a for a in existing.get("attachments") or [] if a["id"] == attachment_id), None)
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")
    try:
        os.remove(UPLOAD_DIR / f"{attachment_id}_{att['filename']}")
    except OSError:
        pass
    await db.kb_articles.update_one(
        {"id": article_id},
        {"$pull": {"attachments": {"id": attachment_id}},
         "$set": {"updated_at": datetime.now(timezone.utc).isoformat()}})
    await log_audit(user, "kb_attachment_deleted", "kb_article", entity_id=article_id,
                    metadata={"filename": att["filename"]})
    doc = await db.kb_articles.find_one({"id": article_id}, {"_id": 0})
    return Article(**doc)
