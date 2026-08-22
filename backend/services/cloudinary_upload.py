"""
File storage on Cloudinary (guide-driven decision): the backend host is
ephemeral (Render/Neon pairing), so local disk writes don't survive a
redeploy or even a restart. Covers two upload paths:
  - school logos (one per school, overwritten in place)
  - teacher note attachments (many per note, each a distinct file)
Cloudflare R2 is the flagged next step if attachment volume/size grows
enough that Cloudinary's raw-file pricing stops making sense -- not
needed yet.
"""
import cloudinary
import cloudinary.uploader
import uuid

from ..config import CLOUDINARY_URL

_configured = False

# Hardening (closes a gap flagged in the security review): without an
# allow-list, any file type could be uploaded and, later, served back
# out under whatever content-type Cloudinary infers -- widening the
# door for things like an uploaded SVG/HTML file being used for stored
# XSS if it's ever linked to directly. This covers what a teacher
# actually needs to attach to a note.
ALLOWED_NOTE_EXTENSIONS = {"pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "png", "jpg", "jpeg", "gif", "txt"}
MAX_NOTE_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB


def _ensure_configured():
    global _configured
    if not _configured and CLOUDINARY_URL:
        cloudinary.config(cloudinary_url=CLOUDINARY_URL)
        _configured = True


def upload_logo(file_bytes: bytes, school_id: int) -> str:
    """Uploads to a stable public_id per school (edulink/logos/school_<id>)
    so re-uploading a logo overwrites in place -- one URL per school,
    no orphaned old versions to clean up."""
    if not CLOUDINARY_URL:
        raise RuntimeError("CLOUDINARY_URL is not configured")
    _ensure_configured()
    result = cloudinary.uploader.upload(
        file_bytes,
        public_id=f"edulink/logos/school_{school_id}",
        overwrite=True,
        resource_type="image",
    )
    return result["secure_url"]


def upload_note_attachment(file_bytes: bytes, filename: str, school_id: int, teacher_id: int) -> str:
    """Each attachment gets its own public_id (unlike the logo, these
    don't overwrite each other -- a teacher can attach several files to
    several notes). resource_type="auto" lets Cloudinary route images
    through its image pipeline and everything else (pdf/doc/etc) as a
    raw file, without us branching on content-type ourselves.

    Validation order matters: extension/size are checked before the
    CLOUDINARY_URL check, not after -- so a bad file always gets its
    real "file type not allowed" / "too big" error, never masked by a
    "not configured" error that happens to fire first."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_NOTE_EXTENSIONS:
        raise ValueError(f"File type .{ext} is not allowed")
    if len(file_bytes) > MAX_NOTE_ATTACHMENT_BYTES:
        raise ValueError("File exceeds the 10 MB attachment limit")
    if not CLOUDINARY_URL:
        raise RuntimeError("CLOUDINARY_URL is not configured")
    _ensure_configured()
    result = cloudinary.uploader.upload(
        file_bytes,
        public_id=f"edulink/notes/school_{school_id}/teacher_{teacher_id}/{uuid.uuid4()}",
        resource_type="auto",
    )
    return result["secure_url"]
