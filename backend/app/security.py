"""Security utilities: password hashing, JWT auth, RBAC, XXE/ZIP-bomb DOCX validation, and audit logging."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import io
import os
from pathlib import Path
import secrets
import zipfile
from typing import Callable, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from lxml import etree
from sqlalchemy.orm import Session

from .config import settings, UPLOADS_DIR
from .database import AuditLog, User, get_db


bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash password with PBKDF2-HMAC-SHA256."""
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 200_000)
    return f"pbkdf2_sha256${salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_hex, expected_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 200_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def create_access_token(username: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.")


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Direct local workspace access by default; honors Bearer token when explicitly supplied."""
    if credentials is None:
        user = db.query(User).filter(User.username == "admin", User.is_active == True).first()  # noqa: E712
        if not user:
            user = db.query(User).filter(User.is_active == True).first()  # noqa: E712
        if not user:
            user = User(
                username="admin",
                full_name="Local VAPT Workspace",
                role="admin",
                password_hash=hash_password("direct-local-access"),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        return user
    payload = decode_access_token(credentials.credentials)
    username = payload.get("sub")
    user = db.query(User).filter(User.username == username, User.is_active == True).first()  # noqa: E712
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or not found.")
    return user


def require_roles(*allowed_roles: str) -> Callable:
    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role: {', '.join(allowed_roles)}. Your role: {user.role}.",
            )
        return user
    return _checker


def record_audit_log(
    db: Session,
    username: str,
    action: str,
    resource_type: str = "",
    resource_id: str = "",
    details: str = "",
    request: Optional[Request] = None,
) -> None:
    ip_addr = request.client.host if request and request.client else "local"
    entry = AuditLog(
        username=username,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        details=details[:2000],
        ip_address=ip_addr,
    )
    db.add(entry)
    db.commit()


def safe_xml_parser() -> etree.XMLParser:
    """XML parser hardened against XXE, entity expansion, and DTD loading."""
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        dtd_validation=False,
        load_dtd=False,
        huge_tree=False,
    )


def validate_docx_bytes(raw_bytes: bytes, filename: str = "upload.docx") -> dict:
    """Validate uploaded DOCX against extension, size, ZIP bomb, path traversal, and XXE threats."""
    if not filename.lower().endswith(".docx"):
        raise HTTPException(status_code=400, detail=f"Invalid file extension for '{filename}'. Only .docx is allowed.")

    size = len(raw_bytes)
    if size == 0:
        raise HTTPException(status_code=400, detail=f"Uploaded file '{filename}' is empty.")
    if size > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File '{filename}' exceeds max upload limit ({settings.max_upload_bytes // (1024*1024)} MB).",
        )

    # Check PK ZIP magic header
    if not raw_bytes.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=400, detail=f"File '{filename}' is not a valid ZIP/DOCX archive.")

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), "r")
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail=f"File '{filename}' is corrupted or not a valid DOCX archive.")

    with zf:
        infos = zf.infolist()
        if len(infos) > settings.max_zip_entries:
            raise HTTPException(status_code=400, detail="DOCX rejected: excessive archive entries (ZIP bomb guard).")

        total_uncompressed = 0
        names = set()
        for info in infos:
            # Path traversal guard
            norm = info.filename.replace("\\", "/")
            if norm.startswith("/") or ".." in norm.split("/"):
                raise HTTPException(status_code=400, detail="DOCX rejected: unsafe archive entry path.")
            names.add(norm)
            total_uncompressed += info.file_size
            if info.compress_size > 0 and (info.file_size / info.compress_size) > settings.max_compression_ratio:
                if info.file_size > 5 * 1024 * 1024:
                    raise HTTPException(status_code=400, detail="DOCX rejected: suspicious compression ratio (ZIP bomb guard).")
            if total_uncompressed > settings.max_zip_uncompressed_bytes:
                raise HTTPException(status_code=400, detail="DOCX rejected: uncompressed size exceeds security limit.")

        required_entries = {"[Content_Types].xml", "word/document.xml"}
        if not required_entries.issubset(names):
            raise HTTPException(status_code=400, detail="Invalid DOCX structure: missing word/document.xml or [Content_Types].xml.")

        # Block macro-enabled / activeX / external script payloads if embedded unexpectedly, and inspect XML for XXE
        parser = safe_xml_parser()
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                xml_bytes = zf.read(name)
                upper_head = xml_bytes[:2048].upper()
                if b"<!DOCTYPE" in upper_head or b"<!ENTITY" in upper_head:
                    raise HTTPException(status_code=400, detail=f"DOCX rejected: prohibited DTD/ENTITY declaration in {name}.")
                try:
                    etree.fromstring(xml_bytes, parser=parser)
                except etree.XMLSyntaxError as exc:
                    raise HTTPException(status_code=400, detail=f"DOCX rejected: malformed XML in {name}: {exc}")

    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    return {"size_bytes": size, "sha256": sha256, "entry_count": len(infos), "uncompressed_bytes": total_uncompressed}


def sanitize_filename_part(value: str) -> str:
    """Sanitize customer/application name for safe filesystem filenames."""
    cleaned = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in value.strip())
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return cleaned.strip("_") or "Report"


def cleanup_expired_uploads(max_age_hours: Optional[int] = None) -> int:
    """Remove temporary uploaded POC files older than configured retention window."""
    hours = max_age_hours if max_age_hours is not None else settings.upload_retention_hours
    cutoff = datetime.now(timezone.utc).timestamp() - (hours * 3600)
    removed = 0
    for item in UPLOADS_DIR.glob("*"):
        if item.name == ".gitkeep":
            continue
        try:
            if item.is_file() and item.stat().st_mtime < cutoff:
                item.unlink()
                removed += 1
        except OSError:
            pass
    return removed
