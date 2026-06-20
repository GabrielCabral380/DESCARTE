#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarte Web Enterprise Full GitHub
Conversão web do Sistema Integrado de Controle de Equipamentos Descartados - TI
Base funcional: versão desktop Tkinter 5.5 Enterprise enviada pelo usuário.

Regras atendidas:
- Sem funções do projeto JARVIS.
- Execução direta após git clone.
- Usuário mestre Gabriel imutável: senha e login não são editáveis pela interface.
- Usuário admin padrão não existe: qualquer conta chamada admin é removida na inicialização.
- Gabriel pode cadastrar usuários sem assinatura; demais fluxos continuam exigindo assinatura quando aplicável.
- Laudos técnicos salvos em pasta local sincronizável com Google Drive e, opcionalmente, via API.
- Controle anti-duplicidade de laudos por equipamento, nome de arquivo e SHA-256.
- Laudos gerados com nome contendo data, hora e técnico, e enviados ao Google Drive configurado quando houver credencial.
- Estoque preserva entrada, saída, ajuste, origem do equipamento, rastreio de destino, relatórios e exportações.
- Mantém módulos equivalentes ao original: descarte, estoque, laudos, relatórios, backup/merge ZIP,
  auditoria, garantia, comodato/SharePoint cache, etiquetas Zebra ZPL, locais, tipos, técnicos e permissões.
"""
from __future__ import annotations

import csv
import functools
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sqlite3
import tempfile
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
    jsonify,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Image as RLImage
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    REPORTLAB_AVAILABLE = True
except Exception:
    REPORTLAB_AVAILABLE = False

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment
    OPENPYXL_AVAILABLE = True
except Exception:
    OPENPYXL_AVAILABLE = False

try:
    from docx import Document
    from docx.shared import Inches, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    DOCX_AVAILABLE = True
except Exception:
    DOCX_AVAILABLE = False
    Inches = None  # type: ignore
    Pt = None  # type: ignore
    WD_ALIGN_PARAGRAPH = None  # type: ignore

try:
    import requests
    REQUESTS_AVAILABLE = True
except Exception:
    requests = None  # type: ignore
    REQUESTS_AVAILABLE = False

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except Exception:
    BeautifulSoup = None  # type: ignore
    BS4_AVAILABLE = False

try:
    from PyPDF2 import PdfReader
    PYPDF_AVAILABLE = True
except Exception:
    PdfReader = None  # type: ignore
    PYPDF_AVAILABLE = False

try:
    from PIL import Image
    PIL_AVAILABLE = True
except Exception:
    Image = None  # type: ignore
    PIL_AVAILABLE = False

try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
    GOOGLE_DRIVE_AVAILABLE = True
except Exception:
    GOOGLE_DRIVE_AVAILABLE = False


APP_NAME = "Descarte Web Enterprise"
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
PHOTO_DIR = UPLOAD_DIR / "photos"
SIGNATURE_DIR = UPLOAD_DIR / "signatures"
DOCX_IMPORT_DIR = UPLOAD_DIR / "docx_imports"
TEMPLATES_DIR = BASE_DIR / "TEMPLATES"
REPORT_DIR = BASE_DIR / "REPORTS"
LAUDO_DIR = BASE_DIR / os.getenv("LAUDOS_GOOGLE_DRIVE_LOCAL_DIR", "LAUDOS_GOOGLE_DRIVE")
BACKUP_DIR = BASE_DIR / "BACKUP"
MIRROR_DIR = BASE_DIR / "MIRROR"
ZPL_DIR = BASE_DIR / "ETIQUETAS_AUTO"
LOG_DIR = BASE_DIR / "LOGS"
CACHE_COMODATO_DIR = BASE_DIR / "CACHE_COMODATO"
CREDENTIALS_DIR = BASE_DIR / "credentials"
DB_PATH = DATA_DIR / "descarte.sqlite3"

DRIVE_FOLDER_URL = "https://drive.google.com/drive/folders/16CybX9O5JwEJCMpQCYF9z9tNBfAU7ENM?usp=sharing"
DRIVE_FOLDER_ID = os.getenv("LAUDOS_GOOGLE_DRIVE_FOLDER_ID", "16CybX9O5JwEJCMpQCYF9z9tNBfAU7ENM")
DEFAULT_LAUDO_TEMPLATE_FILENAME = "LAUDO TECNICO TI.docx"
DEFAULT_LAUDO_TEMPLATE_RELATIVE = f"TEMPLATES/{DEFAULT_LAUDO_TEMPLATE_FILENAME}"

OWNER_USERNAME = "Gabriel"
# Hash scrypt gerado para a senha definida pelo proprietário. A senha não aparece no README nem na interface.
OWNER_PASSWORD_HASH = "pbkdf2:sha256:600000$fixed_owner_salt_2026$75428f32cabd0ca9b8d3534db08001959ca6a07bb949be90366bf284f24b3e6b"

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
ALLOWED_DOCX_EXTENSIONS = {".docx"}
DEFAULT_EQUIPMENT_TYPES = ["Computador", "Monitor", "Impressora", "Notebook", "Servidor", "Rede", "Outro"]
DEFAULT_LOCATIONS = ["Sede", "Unidade Norte", "Unidade Sul", "Unidade Leste"]
DEFAULT_ASSESSMENTS = {
    "Computador": "Computador com defeito e dentro do escopo de descarte já com HD removido para que possa ser descartado com segurança",
    "Notebook": "Notebook com defeito e dentro do escopo de descarte já com HD removido para que possa ser descartado com segurança",
    "Monitor": "Monitor com defeito na tela ou circuitos internos, inviável reparo econômico",
    "Impressora": "Impressora com defeito mecânico ou eletrônico, sem peças de reposição disponível",
}

for directory in [DATA_DIR, UPLOAD_DIR, PHOTO_DIR, SIGNATURE_DIR, DOCX_IMPORT_DIR, TEMPLATES_DIR, REPORT_DIR, LAUDO_DIR,
                  BACKUP_DIR, MIRROR_DIR, ZPL_DIR, LOG_DIR, CACHE_COMODATO_DIR, CREDENTIALS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("DESCARTE_SECRET_KEY") or secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("DESCARTE_MAX_UPLOAD_MB", "80")) * 1024 * 1024
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)


# -----------------------------------------------------------------------------
# Banco, segurança, auditoria
# -----------------------------------------------------------------------------

def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(exc: Optional[BaseException]) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def sanitize_filename(value: Any, default: str = "arquivo", max_len: int = 90) -> str:
    text = str(value or default).strip()
    text = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "_", text)
    text = re.sub(r"\s+", "_", text).strip("._")
    return (text[:max_len] or default)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def bool_from_form(name: str) -> int:
    return 1 if request.form.get(name) in {"1", "on", "true", "True", "sim", "Sim"} else 0


def current_user() -> Optional[sqlite3.Row]:
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute("SELECT * FROM technicians WHERE id = ? AND active = 1", (uid,)).fetchone()


def is_owner(user: Optional[sqlite3.Row] = None) -> bool:
    user = user or current_user()
    return bool(user and str(user["username"]).strip().lower() == OWNER_USERNAME.lower())


@app.context_processor
def inject_globals() -> Dict[str, Any]:
    user = current_user() if not request.endpoint == "static" else None
    return {
        "app_name": APP_NAME,
        "current_user": user,
        "drive_folder_id": DRIVE_FOLDER_ID,
        "reportlab_available": REPORTLAB_AVAILABLE,
        "openpyxl_available": OPENPYXL_AVAILABLE,
        "docx_available": DOCX_AVAILABLE,
        "pypdf_available": PYPDF_AVAILABLE,
        "google_drive_available": GOOGLE_DRIVE_AVAILABLE,
        "backup_auto_enabled": get_config("backup_auto_enabled", "1"),
        "backup_idle_minutes": get_config("backup_idle_minutes", "10"),
    }


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        user = current_user()
        if not user:
            session.clear()
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def permission_required(permission: str):
    def decorator(view):
        @functools.wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                return redirect(url_for("login"))
            if is_owner(user) or int(user[permission] or 0):
                return view(*args, **kwargs)
            log_action("PERMISSAO_NEGADA", f"Permissão {permission} negada para {request.path}")
            flash("Você não tem permissão para executar esta ação.", "danger")
            return redirect(url_for("dashboard"))
        return wrapped
    return decorator


def log_action(action: str, details: str = "", affected_id: Optional[int] = None) -> None:
    try:
        db = get_db()
        user = current_user()
        username = user["name"] if user else session.get("username", "ANONIMO")
        db.execute(
            """
            INSERT INTO audit_log (username, windows_user, action, details, affected_id, ip_address, endpoint, method)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (username, os.getenv("USERNAME") or os.getenv("USER"), action, details, affected_id,
             request.headers.get("X-Forwarded-For", request.remote_addr), request.path, request.method),
        )
        db.commit()
    except Exception:
        pass


def init_db() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS equipments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            brand TEXT,
            model TEXT,
            patrimony TEXT,
            serial TEXT,
            reused INTEGER DEFAULT 0,
            ticket TEXT,
            assessment TEXT,
            photos TEXT,
            notes TEXT,
            notes_visible INTEGER DEFAULT 0,
            location TEXT,
            created_by TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT,
            status TEXT DEFAULT 'Descartado',
            warranty_status TEXT,
            warranty_end TEXT,
            warranty_days_left INTEGER
        );

        CREATE TABLE IF NOT EXISTS technicians (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            name TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            phone TEXT,
            email TEXT,
            signature_path TEXT,
            is_admin INTEGER DEFAULT 0,
            can_register INTEGER DEFAULT 1,
            can_edit INTEGER DEFAULT 1,
            can_delete INTEGER DEFAULT 0,
            can_generate_reports INTEGER DEFAULT 1,
            can_manage_inventory INTEGER DEFAULT 0,
            can_manage_technicians INTEGER DEFAULT 0,
            can_view_audit INTEGER DEFAULT 0,
            active INTEGER DEFAULT 1,
            protected INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            description TEXT,
            category TEXT,
            quantity INTEGER DEFAULT 0,
            min_quantity INTEGER DEFAULT 0,
            unit TEXT DEFAULT 'un',
            location TEXT,
            supplier TEXT,
            cost REAL DEFAULT 0.0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT,
            active INTEGER DEFAULT 1,
            created_by TEXT,
            photos TEXT,
            origin_equipment_id INTEGER,
            origin_equipment_type TEXT,
            origin_brand TEXT,
            origin_model TEXT,
            origin_serial TEXT,
            origin_patrimony TEXT
        );

        CREATE TABLE IF NOT EXISTS inventory_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL,
            movement_type TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            reference TEXT,
            notes TEXT,
            performed_by TEXT NOT NULL,
            performed_at TEXT DEFAULT CURRENT_TIMESTAMP,
            equipment_id INTEGER,
            ticket TEXT,
            chamado_technician TEXT,
            target_model TEXT,
            target_brand TEXT,
            target_serial TEXT,
            target_patrimony TEXT,
            FOREIGN KEY(item_id) REFERENCES inventory(id)
        );

        CREATE TABLE IF NOT EXISTS locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            active INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS custom_types (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            assessment TEXT,
            active INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS system_config (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            config_key TEXT UNIQUE NOT NULL,
            config_value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
            username TEXT NOT NULL,
            windows_user TEXT,
            action TEXT NOT NULL,
            details TEXT,
            affected_id INTEGER,
            ip_address TEXT,
            endpoint TEXT,
            method TEXT
        );

        CREATE TABLE IF NOT EXISTS generated_laudos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            equipment_id INTEGER NOT NULL UNIQUE,
            filename TEXT NOT NULL UNIQUE,
            local_path TEXT NOT NULL UNIQUE,
            sha256 TEXT NOT NULL UNIQUE,
            drive_file_id TEXT,
            drive_status TEXT DEFAULT 'local',
            generated_by TEXT,
            generated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT,
            FOREIGN KEY(equipment_id) REFERENCES equipments(id)
        );

        CREATE TABLE IF NOT EXISTS warranty_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            equipment_id INTEGER,
            serial TEXT,
            manufacturer TEXT,
            status TEXT,
            end_date TEXT,
            days_left INTEGER,
            evidence_path TEXT,
            raw_json TEXT,
            checked_by TEXT,
            checked_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(equipment_id) REFERENCES equipments(id)
        );

        CREATE TABLE IF NOT EXISTS comodato_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_pdf_name TEXT,
            source_pdf_url TEXT,
            source_pdf_path TEXT,
            comodatario TEXT,
            rg TEXT,
            cpf TEXT,
            setor TEXT,
            classe_ativo TEXT,
            patrimonio TEXT,
            marca_modelo TEXT,
            numero_serie TEXT,
            chamado TEXT,
            raw_text TEXT,
            source_hash TEXT UNIQUE,
            synced_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_equipments_status ON equipments(status);
        CREATE INDEX IF NOT EXISTS idx_equipments_type ON equipments(type);
        CREATE INDEX IF NOT EXISTS idx_equipments_created_at ON equipments(created_at);
        CREATE INDEX IF NOT EXISTS idx_equipments_patrimony ON equipments(patrimony);
        CREATE INDEX IF NOT EXISTS idx_equipments_serial ON equipments(serial);
        CREATE INDEX IF NOT EXISTS idx_inventory_active ON inventory(active);
        CREATE INDEX IF NOT EXISTS idx_inventory_item_code ON inventory(item_code);
        CREATE INDEX IF NOT EXISTS idx_inventory_movements_item_id ON inventory_movements(item_id);
        CREATE INDEX IF NOT EXISTS idx_inventory_movements_performed_at ON inventory_movements(performed_at);
        CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
        CREATE INDEX IF NOT EXISTS idx_audit_username ON audit_log(username);
        CREATE INDEX IF NOT EXISTS idx_comodato_cache_patrimonio ON comodato_cache(patrimonio);
        CREATE INDEX IF NOT EXISTS idx_comodato_cache_numero_serie ON comodato_cache(numero_serie);
        CREATE INDEX IF NOT EXISTS idx_comodato_cache_cpf ON comodato_cache(cpf);
        CREATE INDEX IF NOT EXISTS idx_comodato_cache_rg ON comodato_cache(rg);
        CREATE INDEX IF NOT EXISTS idx_comodato_cache_chamado ON comodato_cache(chamado);
        """
    )

    migrate_columns(cur)
    for loc in DEFAULT_LOCATIONS:
        cur.execute("INSERT OR IGNORE INTO locations (name) VALUES (?)", (loc,))
    for name, assessment in DEFAULT_ASSESSMENTS.items():
        cur.execute("INSERT OR IGNORE INTO custom_types (name, assessment) VALUES (?, ?)", (name, assessment))
    defaults = {
        "drive_folder_url": DRIVE_FOLDER_URL,
        "drive_folder_id": DRIVE_FOLDER_ID,
        "backup_drive_folder_url": DRIVE_FOLDER_URL,
        "backup_drive_folder_id": DRIVE_FOLDER_ID,
        "backup_auto_enabled": "1",
        "backup_idle_minutes": "10",
        "last_drive_backup_db_hash": "",
        "last_drive_backup_at": "",
        "laudo_output_dir": str(LAUDO_DIR),
        "zebra_printer_name": "",
        "printer_type": "tcpip",
        "printer_ip": "",
        "printer_port": "9100",
        "auto_print_enabled": "0",
        "sharepoint_folder_url": "",
        "organization_name": "TI - Controle de Descarte",
        "laudo_template_path": DEFAULT_LAUDO_TEMPLATE_RELATIVE,
    }
    for key, value in defaults.items():
        cur.execute("INSERT OR IGNORE INTO system_config (config_key, config_value) VALUES (?, ?)", (key, value))
    # Mantem o modelo Word oficial enviado pelo usuario como padrao,
    # sem sobrescrever uma escolha manual valida feita depois.
    cur.execute("SELECT config_value FROM system_config WHERE config_key = 'laudo_template_path'")
    template_row = cur.fetchone()
    template_value = (template_row[0] if template_row else "") or ""
    template_path = (BASE_DIR / template_value).resolve() if template_value else None
    default_template_path = (BASE_DIR / DEFAULT_LAUDO_TEMPLATE_RELATIVE).resolve()
    if not template_value or not template_path or not template_path.exists():
        cur.execute(
            "UPDATE system_config SET config_value = ? WHERE config_key = 'laudo_template_path'",
            (DEFAULT_LAUDO_TEMPLATE_RELATIVE,),
        )
    cur.execute(
        """
        INSERT INTO technicians
        (username, name, password_hash, is_admin, can_register, can_edit, can_delete,
         can_generate_reports, can_manage_inventory, can_manage_technicians, can_view_audit,
         active, protected, updated_at)
        VALUES (?, ?, ?, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, ?)
        ON CONFLICT(username) DO UPDATE SET
            name = excluded.name,
            password_hash = excluded.password_hash,
            is_admin = 1,
            can_register = 1,
            can_edit = 1,
            can_delete = 1,
            can_generate_reports = 1,
            can_manage_inventory = 1,
            can_manage_technicians = 1,
            can_view_audit = 1,
            active = 1,
            protected = 1,
            updated_at = excluded.updated_at
        """,
        (OWNER_USERNAME, OWNER_USERNAME, OWNER_PASSWORD_HASH, now()),
    )
    # Garante que não exista usuário padrão chamado admin/administração em bases reaproveitadas.
    # O único dono imutável do sistema é Gabriel.
    cur.execute(
        "DELETE FROM technicians WHERE protected = 0 AND (lower(username) = 'admin' OR lower(name) = 'admin')"
    )
    conn.commit()
    conn.close()


def migrate_columns(cur: sqlite3.Cursor) -> None:
    required = {
        "equipments": [
            ("updated_at", "TEXT"), ("warranty_status", "TEXT"), ("warranty_end", "TEXT"), ("warranty_days_left", "INTEGER"),
        ],
        "technicians": [
            ("username", "TEXT"), ("password_hash", "TEXT"), ("email", "TEXT"), ("protected", "INTEGER DEFAULT 0"),
            ("created_at", "TEXT"), ("updated_at", "TEXT"),
        ],
        "inventory": [("updated_at", "TEXT"), ("origin_equipment_id", "INTEGER"), ("origin_equipment_type", "TEXT"), ("origin_brand", "TEXT"), ("origin_model", "TEXT"), ("origin_serial", "TEXT"), ("origin_patrimony", "TEXT")],
        "audit_log": [("endpoint", "TEXT"), ("method", "TEXT")],
        "custom_types": [("assessment", "TEXT")],
        "generated_laudos": [("word_filename", "TEXT"), ("word_path", "TEXT"), ("word_sha256", "TEXT"), ("word_drive_file_id", "TEXT"), ("word_drive_status", "TEXT"), ("pdf_filename", "TEXT"), ("pdf_path", "TEXT"), ("pdf_sha256", "TEXT"), ("drive_uploaded_at", "TEXT")],
    }
    for table, cols in required.items():
        try:
            existing = {r[1] for r in cur.execute(f"PRAGMA table_info({table})").fetchall()}
            for col, coltype in cols:
                if col not in existing:
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {coltype}")
        except sqlite3.Error:
            pass


init_db()


# -----------------------------------------------------------------------------
# Helpers de arquivo, backup, espelho
# -----------------------------------------------------------------------------

def save_uploaded_files(files: Iterable[Any], target_dir: Path, allowed_ext: set[str], prefix: str = "file") -> List[str]:
    saved: List[str] = []
    target_dir.mkdir(parents=True, exist_ok=True)
    for file in files:
        if not file or not getattr(file, "filename", ""):
            continue
        ext = Path(file.filename).suffix.lower()
        if ext not in allowed_ext:
            continue
        safe = sanitize_filename(Path(file.filename).stem, prefix)
        filename = f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{safe}{ext}"
        path = target_dir / filename
        file.save(path)
        saved.append(str(path.relative_to(BASE_DIR)))
    return saved


def photos_list(value: Optional[str]) -> List[str]:
    if not value:
        return []
    return [p for p in str(value).split(";") if p.strip()]


def get_config(key: str, default: str = "") -> str:
    row = get_db().execute("SELECT config_value FROM system_config WHERE config_key = ?", (key,)).fetchone()
    return row[0] if row else default


def set_config(key: str, value: str) -> None:
    db = get_db()
    db.execute(
        "INSERT INTO system_config (config_key, config_value) VALUES (?, ?) ON CONFLICT(config_key) DO UPDATE SET config_value = excluded.config_value",
        (key, value),
    )
    db.commit()


def create_mirror() -> Path:
    db = get_db()
    payload = {
        "created_at": now(),
        "equipments": [dict(r) for r in db.execute("SELECT * FROM equipments ORDER BY id").fetchall()],
        "inventory": [dict(r) for r in db.execute("SELECT * FROM inventory ORDER BY id").fetchall()],
        "inventory_movements": [dict(r) for r in db.execute("SELECT * FROM inventory_movements ORDER BY id").fetchall()],
        "technicians": [dict(r) for r in db.execute("SELECT id, username, name, phone, email, signature_path, is_admin, active, protected FROM technicians ORDER BY id").fetchall()],
    }
    path = MIRROR_DIR / "mirror_latest.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def drive_backup_folder_id() -> str:
    return (get_config("backup_drive_folder_id", "").strip() or get_config("drive_folder_id", DRIVE_FOLDER_ID).strip() or DRIVE_FOLDER_ID)


def drive_backup_folder_url() -> str:
    return get_config("backup_drive_folder_url", "").strip() or get_config("drive_folder_url", DRIVE_FOLDER_URL).strip() or DRIVE_FOLDER_URL


def drive_service_and_folder() -> Tuple[Optional[Any], str, str]:
    credentials_path = CREDENTIALS_DIR / "google_service_account.json"
    if not GOOGLE_DRIVE_AVAILABLE:
        return None, "", "Bibliotecas Google Drive não instaladas"
    if not credentials_path.exists():
        return None, "", "Credencial Google não encontrada"
    folder_id = drive_backup_folder_id()
    if not folder_id:
        return None, "", "Pasta do Google Drive não configurada"
    try:
        scopes = ["https://www.googleapis.com/auth/drive"]
        credentials = service_account.Credentials.from_service_account_file(str(credentials_path), scopes=scopes)
        service = build("drive", "v3", credentials=credentials)
        return service, folder_id, ""
    except Exception as exc:
        return None, "", str(exc)


def build_backup_zip() -> Tuple[Path, str]:
    db_hash = sha256_file(DB_PATH)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"backup_descarte_{stamp}_{db_hash[:12]}.zip"
    path = BACKUP_DIR / filename
    snapshot = BACKUP_DIR / f"snapshot_{stamp}_{db_hash[:12]}.sqlite3"
    conn_src = sqlite3.connect(DB_PATH)
    conn_dst = sqlite3.connect(snapshot)
    try:
        conn_src.backup(conn_dst)
    finally:
        conn_dst.close()
        conn_src.close()
    metadata = {"created_at": now(), "app": APP_NAME, "db": DB_PATH.name, "db_hash": db_hash}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(snapshot, f"data/{DB_PATH.name}")
        for folder in [UPLOAD_DIR, TEMPLATES_DIR, LAUDO_DIR, REPORT_DIR, ZPL_DIR, MIRROR_DIR]:
            if folder.exists():
                for file in folder.rglob("*"):
                    if file.is_file():
                        zf.write(file, str(file.relative_to(BASE_DIR)))
        zf.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False, indent=2))
    snapshot.unlink(missing_ok=True)
    return path, db_hash


def upload_backup_zip_to_drive(path: Path, filename: str) -> Tuple[str, str]:
    service, folder_id, error = drive_service_and_folder()
    if not service:
        return "local_error", error or "Drive indisponível"
    try:
        safe_name = filename.replace("'", "\\'")
        query = f"name = '{safe_name}' and '{folder_id}' in parents and trashed = false"
        existing = service.files().list(q=query, spaces="drive", fields="files(id, name)", supportsAllDrives=True).execute().get("files", [])
        media = MediaFileUpload(str(path), mimetype="application/zip", resumable=False)
        if existing:
            fid = existing[0]["id"]
            service.files().update(fileId=fid, media_body=media, fields="id", supportsAllDrives=True).execute()
            return "updated", fid
        created = service.files().create(
            body={"name": filename, "parents": [folder_id]},
            media_body=media,
            fields="id",
            supportsAllDrives=True,
        ).execute()
        return "uploaded", created.get("id", "")
    except Exception as exc:
        return "local_error", str(exc)


def download_latest_backup_from_drive() -> Tuple[Optional[Path], str, str]:
    service, folder_id, error = drive_service_and_folder()
    if not service:
        return None, "", error or "Drive indisponível"
    try:
        result = service.files().list(
            q=f"'{folder_id}' in parents and trashed = false and name contains 'backup_descarte_'",
            spaces="drive",
            orderBy="modifiedTime desc",
            pageSize=1,
            fields="files(id, name, modifiedTime)",
            supportsAllDrives=True,
        ).execute()
        files = result.get("files", [])
        if not files:
            return None, "", "Nenhum backup encontrado no Drive"
        file_info = files[0]
        dest = BACKUP_DIR / file_info["name"]
        request_media = service.files().get_media(fileId=file_info["id"], supportsAllDrives=True)
        with io.FileIO(dest, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request_media)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        return dest, file_info["id"], ""
    except Exception as exc:
        return None, "", str(exc)


def drive_backup_now(force: bool = False) -> Dict[str, Any]:
    db_hash = sha256_file(DB_PATH)
    last_hash = get_config("last_drive_backup_db_hash", "").strip()
    if not force and last_hash and last_hash == db_hash:
        return {"status": "skipped", "message": "Sem alterações desde o último backup", "db_hash": db_hash}
    zip_path, db_hash = build_backup_zip()
    upload_status, drive_id = upload_backup_zip_to_drive(zip_path, zip_path.name)
    if upload_status in {"uploaded", "updated"}:
        set_config("last_drive_backup_db_hash", db_hash)
        set_config("last_drive_backup_at", now())
    return {
        "status": upload_status,
        "drive_file_id": drive_id,
        "filename": zip_path.name,
        "db_hash": db_hash,
    }


def merge_backup_aux_tables(src_conn: sqlite3.Connection, db: sqlite3.Connection, equipment_map: Dict[int, int], strategy: str, result: Dict[str, Any]) -> None:
    src_conn.row_factory = sqlite3.Row
    inventory_map: Dict[int, int] = {}

    def upsert_by_unique(table: str, unique_col: str, row: sqlite3.Row, fields: List[str], update_fields: Optional[List[str]] = None) -> None:
        rd = dict(row)
        key = (rd.get(unique_col) or "").strip() if isinstance(rd.get(unique_col), str) else rd.get(unique_col)
        if key in (None, ""):
            result["ignorados"] += 1
            return
        existing = db.execute(f"SELECT id FROM {table} WHERE {unique_col} = ? LIMIT 1", (key,)).fetchone()
        if existing:
            if strategy in {"overwrite", "smart", "merge"}:
                cols = update_fields or fields
                assigns = ", ".join([f"{c}=?" for c in cols])
                values = [now() if c == "updated_at" else rd.get(c) for c in cols] + [existing["id"]]
                db.execute(f"UPDATE {table} SET {assigns} WHERE id=?", values)
                result["atualizados"] += 1
            else:
                result["ignorados"] += 1
        else:
            cols = fields
            placeholders = ", ".join(["?"] * len(cols))
            db.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})", [rd.get(c) for c in cols])
            result["adicionados"] += 1

    # Technicians
    for row in src_conn.execute("SELECT * FROM technicians").fetchall():
        rd = dict(row)
        username = (rd.get("username") or "").strip()
        name = (rd.get("name") or "").strip()
        existing = None
        if username:
            existing = db.execute("SELECT * FROM technicians WHERE username = ? LIMIT 1", (username,)).fetchone()
        if not existing and name:
            existing = db.execute("SELECT * FROM technicians WHERE name = ? LIMIT 1", (name,)).fetchone()
        if existing:
            if strategy in {"overwrite", "smart", "merge"}:
                db.execute(
                    """
                    UPDATE technicians SET name=?, password_hash=?, phone=?, email=?, signature_path=?, is_admin=?, can_register=?, can_edit=?, can_delete=?, can_generate_reports=?, can_manage_inventory=?, can_manage_technicians=?, can_view_audit=?, active=?, protected=?, updated_at=?
                    WHERE id=?
                    """,
                    (
                        name or existing["name"],
                        rd.get("password_hash") or existing["password_hash"],
                        rd.get("phone") or existing["phone"],
                        rd.get("email") or existing["email"],
                        rd.get("signature_path") or existing["signature_path"],
                        int(rd.get("is_admin") or 0),
                        int(rd.get("can_register") if rd.get("can_register") is not None else existing["can_register"]),
                        int(rd.get("can_edit") if rd.get("can_edit") is not None else existing["can_edit"]),
                        int(rd.get("can_delete") if rd.get("can_delete") is not None else existing["can_delete"]),
                        int(rd.get("can_generate_reports") if rd.get("can_generate_reports") is not None else existing["can_generate_reports"]),
                        int(rd.get("can_manage_inventory") if rd.get("can_manage_inventory") is not None else existing["can_manage_inventory"]),
                        int(rd.get("can_manage_technicians") if rd.get("can_manage_technicians") is not None else existing["can_manage_technicians"]),
                        int(rd.get("can_view_audit") if rd.get("can_view_audit") is not None else existing["can_view_audit"]),
                        int(rd.get("active") if rd.get("active") is not None else existing["active"]),
                        int(rd.get("protected") if rd.get("protected") is not None else existing["protected"]),
                        now(),
                        existing["id"],
                    ),
                )
                result["atualizados"] += 1
            else:
                result["ignorados"] += 1
        else:
            db.execute(
                """
                INSERT INTO technicians (username, name, password_hash, phone, email, signature_path, is_admin, can_register, can_edit, can_delete, can_generate_reports, can_manage_inventory, can_manage_technicians, can_view_audit, active, protected, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username,
                    name,
                    rd.get("password_hash") or "",
                    rd.get("phone") or "",
                    rd.get("email") or "",
                    rd.get("signature_path") or "",
                    int(rd.get("is_admin") or 0),
                    int(rd.get("can_register") or 0),
                    int(rd.get("can_edit") or 0),
                    int(rd.get("can_delete") or 0),
                    int(rd.get("can_generate_reports") or 0),
                    int(rd.get("can_manage_inventory") or 0),
                    int(rd.get("can_manage_technicians") or 0),
                    int(rd.get("can_view_audit") or 0),
                    int(rd.get("active") if rd.get("active") is not None else 1),
                    int(rd.get("protected") or 0),
                    now(),
                ),
            )
            result["adicionados"] += 1

    # Locations / types
    for row in src_conn.execute("SELECT * FROM locations").fetchall():
        upsert_by_unique("locations", "name", row, ["name", "active"], ["active"])
    for row in src_conn.execute("SELECT * FROM custom_types").fetchall():
        upsert_by_unique("custom_types", "name", row, ["name", "assessment", "active"], ["assessment", "active"])

    # Inventory
    for row in src_conn.execute("SELECT * FROM inventory").fetchall():
        rd = dict(row)
        src_id = int(rd.get("id") or 0)
        item_code = (rd.get("item_code") or "").strip()
        if not item_code:
            result["ignorados"] += 1
            continue
        existing = db.execute("SELECT id FROM inventory WHERE item_code = ? LIMIT 1", (item_code,)).fetchone()
        values = (
            item_code,
            rd.get("name") or "",
            rd.get("description") or "",
            rd.get("category") or "",
            int(rd.get("quantity") or 0),
            int(rd.get("min_quantity") or 0),
            rd.get("unit") or "un",
            rd.get("location") or "",
            rd.get("supplier") or "",
            float(rd.get("cost") or 0.0),
            rd.get("created_by") or "",
            rd.get("photos") or "",
            rd.get("origin_equipment_id") or None,
            rd.get("origin_equipment_type") or "",
            rd.get("origin_brand") or "",
            rd.get("origin_model") or "",
            rd.get("origin_serial") or "",
            rd.get("origin_patrimony") or "",
        )
        if existing:
            if strategy in {"overwrite", "smart", "merge"}:
                db.execute("""
                    UPDATE inventory SET name=?, description=?, category=?, quantity=?, min_quantity=?, unit=?, location=?, supplier=?, cost=?, updated_at=?, active=?, created_by=?, photos=?, origin_equipment_id=?, origin_equipment_type=?, origin_brand=?, origin_model=?, origin_serial=?, origin_patrimony=? WHERE id=?
                """, (
                    rd.get("name") or "",
                    rd.get("description") or "",
                    rd.get("category") or "",
                    int(rd.get("quantity") or 0),
                    int(rd.get("min_quantity") or 0),
                    rd.get("unit") or "un",
                    rd.get("location") or "",
                    rd.get("supplier") or "",
                    float(rd.get("cost") or 0.0),
                    now(),
                    int(rd.get("active") if rd.get("active") is not None else 1),
                    rd.get("created_by") or "",
                    rd.get("photos") or "",
                    rd.get("origin_equipment_id") or None,
                    rd.get("origin_equipment_type") or "",
                    rd.get("origin_brand") or "",
                    rd.get("origin_model") or "",
                    rd.get("origin_serial") or "",
                    rd.get("origin_patrimony") or "",
                    existing["id"],
                ))
                result["atualizados"] += 1
            else:
                result["ignorados"] += 1
            inventory_map[src_id] = int(existing["id"])
        else:
            cur = db.execute("""
                INSERT INTO inventory (item_code, name, description, category, quantity, min_quantity, unit, location, supplier, cost, created_by, photos, origin_equipment_id, origin_equipment_type, origin_brand, origin_model, origin_serial, origin_patrimony, active, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (item_code, values[1], values[2], values[3], values[4], values[5], values[6], values[7], values[8], values[9], values[10], values[11], None, values[13], values[14], values[15], values[16], values[17], int(rd.get("active") if rd.get("active") is not None else 1), now()))
            inventory_map[src_id] = int(cur.lastrowid)
            result["adicionados"] += 1

    # Inventory movements
    for row in src_conn.execute("SELECT * FROM inventory_movements").fetchall():
        rd = dict(row)
        mapped_item = inventory_map.get(int(rd.get("item_id") or 0))
        if not mapped_item:
            result["ignorados"] += 1
            continue
        payload = (
            mapped_item,
            rd.get("movement_type") or "",
            int(rd.get("quantity") or 0),
            rd.get("reference") or "",
            rd.get("notes") or "",
            rd.get("performed_by") or "",
            rd.get("equipment_id") and equipment_map.get(int(rd.get("equipment_id") or 0)),
            rd.get("ticket") or "",
            rd.get("chamado_technician") or "",
            rd.get("target_model") or "",
            rd.get("target_brand") or "",
            rd.get("target_serial") or "",
            rd.get("target_patrimony") or "",
            rd.get("performed_at") or now(),
        )
        existing = db.execute("""
            SELECT id FROM inventory_movements
            WHERE item_id=? AND movement_type=? AND quantity=? AND IFNULL(reference,'')=? AND IFNULL(notes,'')=? AND performed_by=? AND IFNULL(equipment_id,0)=? AND IFNULL(ticket,'')=? AND IFNULL(chamado_technician,'')=? AND IFNULL(target_model,'')=? AND IFNULL(target_brand,'')=? AND IFNULL(target_serial,'')=? AND IFNULL(target_patrimony,'')=? AND IFNULL(performed_at,'')=?
            LIMIT 1
        """, payload).fetchone()
        if existing:
            result["ignorados"] += 1
            continue
        db.execute("INSERT INTO inventory_movements (item_id, movement_type, quantity, reference, notes, performed_by, equipment_id, ticket, chamado_technician, target_model, target_brand, target_serial, target_patrimony, performed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", payload)
        result["adicionados"] += 1

    # Generated laudos
    for row in src_conn.execute("SELECT * FROM generated_laudos").fetchall():
        rd = dict(row)
        eq_id = equipment_map.get(int(rd.get("equipment_id") or 0))
        if not eq_id:
            result["ignorados"] += 1
            continue
        existing = db.execute("SELECT id FROM generated_laudos WHERE equipment_id = ? LIMIT 1", (eq_id,)).fetchone()
        if existing:
            if strategy in {"overwrite", "smart", "merge"}:
                db.execute("""
                    UPDATE generated_laudos SET filename=?, local_path=?, sha256=?, drive_file_id=?, drive_status=?, generated_by=?, generated_at=?, updated_at=?, word_filename=?, word_path=?, word_sha256=?, word_drive_file_id=?, word_drive_status=?, pdf_filename=?, pdf_path=?, pdf_sha256=?, drive_uploaded_at=? WHERE id=?
                """, (
                    rd.get("filename") or "",
                    rd.get("local_path") or "",
                    rd.get("sha256") or "",
                    rd.get("drive_file_id") or "",
                    rd.get("drive_status") or "local",
                    rd.get("generated_by") or "",
                    rd.get("generated_at") or now(),
                    now(),
                    rd.get("word_filename") or "",
                    rd.get("word_path") or "",
                    rd.get("word_sha256") or "",
                    rd.get("word_drive_file_id") or "",
                    rd.get("word_drive_status") or "",
                    rd.get("pdf_filename") or "",
                    rd.get("pdf_path") or "",
                    rd.get("pdf_sha256") or "",
                    rd.get("drive_uploaded_at") or now(),
                    existing["id"],
                ))
                result["atualizados"] += 1
            else:
                result["ignorados"] += 1
        else:
            db.execute("INSERT INTO generated_laudos (equipment_id, filename, local_path, sha256, drive_file_id, drive_status, generated_by, generated_at, updated_at, word_filename, word_path, word_sha256, word_drive_file_id, word_drive_status, pdf_filename, pdf_path, pdf_sha256, drive_uploaded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                eq_id,
                rd.get("filename") or "",
                rd.get("local_path") or "",
                rd.get("sha256") or "",
                rd.get("drive_file_id") or "",
                rd.get("drive_status") or "local",
                rd.get("generated_by") or "",
                rd.get("generated_at") or now(),
                now(),
                rd.get("word_filename") or "",
                rd.get("word_path") or "",
                rd.get("word_sha256") or "",
                rd.get("word_drive_file_id") or "",
                rd.get("word_drive_status") or "",
                rd.get("pdf_filename") or "",
                rd.get("pdf_path") or "",
                rd.get("pdf_sha256") or "",
                rd.get("drive_uploaded_at") or now(),
            ))
            result["adicionados"] += 1

    # Warranty checks
    for row in src_conn.execute("SELECT * FROM warranty_checks").fetchall():
        rd = dict(row)
        eq_id = equipment_map.get(int(rd.get("equipment_id") or 0)) if rd.get("equipment_id") else None
        signature = (
            eq_id,
            rd.get("serial") or "",
            rd.get("manufacturer") or "",
            rd.get("status") or "",
            rd.get("end_date") or "",
            rd.get("days_left") if rd.get("days_left") is not None else None,
            rd.get("evidence_path") or "",
            rd.get("raw_json") or "",
            rd.get("checked_by") or "",
            rd.get("checked_at") or "",
        )
        existing = db.execute("""
            SELECT id FROM warranty_checks WHERE IFNULL(equipment_id,0)=? AND IFNULL(serial,'')=? AND IFNULL(manufacturer,'')=? AND IFNULL(status,'')=? AND IFNULL(end_date,'')=? AND IFNULL(days_left,0)=? AND IFNULL(evidence_path,'')=? AND IFNULL(raw_json,'')=? AND IFNULL(checked_by,'')=? AND IFNULL(checked_at,'')=? LIMIT 1
        """, signature).fetchone()
        if existing:
            result["ignorados"] += 1
            continue
        db.execute("INSERT INTO warranty_checks (equipment_id, serial, manufacturer, status, end_date, days_left, evidence_path, raw_json, checked_by, checked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", signature)
        result["adicionados"] += 1

    # Comodato cache
    for row in src_conn.execute("SELECT * FROM comodato_cache").fetchall():
        upsert_by_unique("comodato_cache", "source_hash", row, ["source_pdf_name", "source_pdf_url", "source_pdf_path", "comodatario", "rg", "cpf", "setor", "classe_ativo", "patrimonio", "marca_modelo", "numero_serie", "chamado", "raw_text", "source_hash", "updated_at", "synced_at"], ["source_pdf_name", "source_pdf_url", "source_pdf_path", "comodatario", "rg", "cpf", "setor", "classe_ativo", "patrimonio", "marca_modelo", "numero_serie", "chamado", "raw_text", "updated_at", "synced_at"])

    # Audit log - insert only if exact event missing
    for row in src_conn.execute("SELECT * FROM audit_log").fetchall():
        rd = dict(row)
        sig = (
            rd.get("timestamp") or "",
            rd.get("username") or "",
            rd.get("windows_user") or "",
            rd.get("action") or "",
            rd.get("details") or "",
            rd.get("affected_id") if rd.get("affected_id") is not None else None,
            rd.get("ip_address") or "",
            rd.get("endpoint") or "",
            rd.get("method") or "",
        )
        existing = db.execute("""
            SELECT id FROM audit_log WHERE IFNULL(timestamp,'')=? AND IFNULL(username,'')=? AND IFNULL(windows_user,'')=? AND IFNULL(action,'')=? AND IFNULL(details,'')=? AND IFNULL(affected_id,0)=? AND IFNULL(ip_address,'')=? AND IFNULL(endpoint,'')=? AND IFNULL(method,'')=? LIMIT 1
        """, sig).fetchone()
        if existing:
            result["ignorados"] += 1
            continue
        db.execute("INSERT INTO audit_log (timestamp, username, windows_user, action, details, affected_id, ip_address, endpoint, method) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", sig)
        result["adicionados"] += 1

def restore_backup_from_drive() -> Dict[str, Any]:
    zip_path, drive_id, error = download_latest_backup_from_drive()
    if not zip_path:
        return {"status": "error", "message": error or "Falha ao baixar backup"}
    ok, msg, _ = validate_zip_backup(zip_path)
    if not ok:
        return {"status": "error", "message": f"Backup inválido: {msg}"}
    result = import_zip_merge(zip_path, strategy="merge")
    create_mirror()
    return {"status": "restored", "drive_file_id": drive_id, "message": "Backup restaurado com merge seguro", "result": result}


def safe_extract_zip(zip_ref: zipfile.ZipFile, destination: Path, max_members: int = 5000, max_uncompressed_size: int = 2 * 1024 * 1024 * 1024) -> None:
    dest = destination.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    members = zip_ref.infolist()
    if len(members) > max_members:
        raise ValueError(f"ZIP contém itens demais ({len(members)} > {max_members})")
    total_size = 0
    for member in members:
        name = member.filename.replace("\\", "/")
        if not name or name.endswith("/"):
            continue
        parts = Path(name).parts
        if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in parts:
            raise ValueError(f"Arquivo com path suspeito no ZIP: {member.filename}")
        total_size += int(member.file_size or 0)
        if total_size > max_uncompressed_size:
            raise ValueError("ZIP excede limite seguro de descompactação")
        target = (dest / name).resolve()
        if dest != target and dest not in target.parents:
            raise ValueError(f"Arquivo tenta sair da pasta temporária: {member.filename}")
    zip_ref.extractall(dest)


# -----------------------------------------------------------------------------
# Autenticação
# -----------------------------------------------------------------------------

@app.route("/")
def index():
    return redirect(url_for("dashboard" if session.get("user_id") else "login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM technicians WHERE username = ? AND active = 1", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            log_action("LOGIN", "Login efetuado")
            return redirect(request.args.get("next") or url_for("dashboard"))
        log_action("LOGIN_FALHA", f"Usuário informado: {username}")
        flash("Login ou senha inválidos.", "danger")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    log_action("LOGOUT", "Sessão encerrada")
    session.clear()
    return redirect(url_for("login"))


# -----------------------------------------------------------------------------
# Dashboard
# -----------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    stats = {
        "equipments": db.execute("SELECT COUNT(*) FROM equipments WHERE status = 'Descartado'").fetchone()[0],
        "reused": db.execute("SELECT COUNT(*) FROM equipments WHERE reused = 1").fetchone()[0],
        "inventory": db.execute("SELECT COUNT(*) FROM inventory WHERE active = 1").fetchone()[0],
        "low_stock": db.execute("SELECT COUNT(*) FROM inventory WHERE active = 1 AND quantity <= min_quantity").fetchone()[0],
        "laudos": db.execute("SELECT COUNT(*) FROM generated_laudos").fetchone()[0],
        "users": db.execute("SELECT COUNT(*) FROM technicians WHERE active = 1").fetchone()[0],
    }
    latest = db.execute("SELECT * FROM equipments ORDER BY created_at DESC, id DESC LIMIT 8").fetchall()
    movements = db.execute(
        """
        SELECT m.*, i.item_code, i.name FROM inventory_movements m
        JOIN inventory i ON i.id = m.item_id
        ORDER BY m.performed_at DESC, m.id DESC LIMIT 8
        """
    ).fetchall()
    log_action("VIEW_DASHBOARD", "Visualizou painel")
    return render_template("dashboard.html", stats=stats, latest=latest, movements=movements)


# -----------------------------------------------------------------------------
# Equipamentos / descarte
# -----------------------------------------------------------------------------

def equipment_filter_query(args: Dict[str, Any]) -> Tuple[str, List[Any]]:
    where = ["1=1"]
    params: List[Any] = []
    q = str(args.get("q", "")).strip()
    if q:
        where.append("(type LIKE ? OR brand LIKE ? OR model LIKE ? OR patrimony LIKE ? OR serial LIKE ? OR ticket LIKE ? OR assessment LIKE ? OR notes LIKE ?)")
        params.extend([f"%{q}%"] * 8)
    typ = str(args.get("type", "")).strip()
    if typ and typ != "Todos":
        where.append("type = ?")
        params.append(typ)
    reused = str(args.get("reused", "")).strip()
    if reused == "Sim":
        where.append("reused = 1")
    elif reused == "Não":
        where.append("reused = 0")
    tech = str(args.get("created_by", "")).strip()
    if tech and tech != "Todos":
        where.append("created_by = ?")
        params.append(tech)
    loc = str(args.get("location", "")).strip()
    if loc and loc != "Todos":
        where.append("location = ?")
        params.append(loc)
    status = str(args.get("status", "")).strip()
    if status and status != "Todos":
        where.append("status = ?")
        params.append(status)
    date_filter = str(args.get("date_filter", "")).strip()
    today = datetime.now().date()
    if date_filter == "Hoje":
        where.append("date(created_at) = date(?)")
        params.append(today.isoformat())
    elif date_filter == "Ontem":
        where.append("date(created_at) = date(?)")
        params.append((today - timedelta(days=1)).isoformat())
    elif date_filter == "Esta semana":
        start = today - timedelta(days=today.weekday())
        where.append("date(created_at) >= date(?)")
        params.append(start.isoformat())
    elif date_filter == "Este mês":
        where.append("strftime('%Y-%m', created_at) = ?")
        params.append(today.strftime("%Y-%m"))
    elif date_filter == "Personalizado":
        start = args.get("start_date")
        end = args.get("end_date")
        if start:
            where.append("date(created_at) >= date(?)")
            params.append(start)
        if end:
            where.append("date(created_at) <= date(?)")
            params.append(end)
    return " WHERE " + " AND ".join(where), params


def load_form_lists() -> Dict[str, Any]:
    db = get_db()
    locations = [r[0] for r in db.execute("SELECT name FROM locations WHERE active = 1 ORDER BY name").fetchall()]
    types = DEFAULT_EQUIPMENT_TYPES + [r[0] for r in db.execute("SELECT name FROM custom_types WHERE active = 1 ORDER BY name").fetchall() if r[0] not in DEFAULT_EQUIPMENT_TYPES]
    techs = [r[0] for r in db.execute("SELECT name FROM technicians WHERE active = 1 ORDER BY name").fetchall()]
    assessments = {**DEFAULT_ASSESSMENTS}
    for r in db.execute("SELECT name, assessment FROM custom_types WHERE active = 1").fetchall():
        if r[1]:
            assessments[r[0]] = r[1]
    return {"locations": locations, "types": types, "techs": techs, "assessments": assessments}


@app.route("/equipamentos")
@login_required
def equipments():
    db = get_db()
    where, params = equipment_filter_query(request.args)
    rows = db.execute(f"SELECT * FROM equipments {where} ORDER BY created_at DESC, id DESC LIMIT 500", params).fetchall()
    lists = load_form_lists()
    technicians = ["Todos"] + [r[0] for r in db.execute("SELECT DISTINCT created_by FROM equipments WHERE created_by IS NOT NULL AND created_by <> '' ORDER BY created_by").fetchall()]
    log_action("VIEW_EQUIPMENTS", f"Listagem com {len(rows)} registros")
    return render_template("equipments.html", rows=rows, lists=lists, technicians=technicians)


@app.route("/equipamentos/novo", methods=["GET", "POST"])
@login_required
@permission_required("can_register")
def equipment_new():
    lists = load_form_lists()
    if request.method == "POST":
        return save_equipment_from_request(None)
    return render_template("equipment_form.html", equipment=None, lists=lists)


def save_equipment_from_request(equipment_id: Optional[int]) -> Response:
    db = get_db()
    user = current_user()
    data = {
        "type": request.form.get("type", "").strip(),
        "brand": request.form.get("brand", "").strip(),
        "model": request.form.get("model", "").strip(),
        "patrimony": request.form.get("patrimony", "").strip(),
        "serial": request.form.get("serial", "").strip(),
        "reused": bool_from_form("reused"),
        "ticket": request.form.get("ticket", "").strip(),
        "assessment": request.form.get("assessment", "").strip(),
        "notes": request.form.get("notes", "").strip(),
        "notes_visible": bool_from_form("notes_visible"),
        "location": (request.form.get("new_location", "").strip() or request.form.get("location", "").strip()),
        "created_by": request.form.get("created_by", "").strip() or user["name"],
        "status": request.form.get("status", "Descartado").strip() or "Descartado",
    }
    if not data["type"]:
        flash("Tipo do equipamento é obrigatório.", "danger")
        return redirect(request.referrer or url_for("equipments"))
    if data["location"]:
        db.execute("INSERT OR IGNORE INTO locations (name, active) VALUES (?, 1)", (data["location"],))
    dup_conditions = []
    dup_params: List[Any] = []
    if data["patrimony"]:
        dup_conditions.append("patrimony = ?")
        dup_params.append(data["patrimony"])
    if data["serial"]:
        dup_conditions.append("serial = ?")
        dup_params.append(data["serial"])
    if dup_conditions:
        query = "SELECT id FROM equipments WHERE (" + " OR ".join(dup_conditions) + ")"
        if equipment_id:
            query += " AND id <> ?"
            dup_params.append(equipment_id)
        duplicate = db.execute(query + " LIMIT 1", dup_params).fetchone()
        if duplicate:
            flash(f"Já existe equipamento com este patrimônio ou serial. Registro existente: #{duplicate['id']}", "warning")
            return redirect(request.referrer or url_for("equipments"))

    identifier = data["patrimony"] or data["serial"] or f"equip_{int(time.time())}"
    pdir = PHOTO_DIR / sanitize_filename(data["type"]) / sanitize_filename(identifier)
    new_photos = save_uploaded_files(request.files.getlist("photos"), pdir, ALLOWED_IMAGE_EXTENSIONS, "foto")

    old_photos: List[str] = []
    if equipment_id:
        old = db.execute("SELECT photos FROM equipments WHERE id = ?", (equipment_id,)).fetchone()
        old_photos = photos_list(old[0] if old else "")
    all_photos = old_photos + new_photos

    if equipment_id:
        db.execute(
            """
            UPDATE equipments SET type=?, brand=?, model=?, patrimony=?, serial=?, reused=?, ticket=?, assessment=?,
            photos=?, notes=?, notes_visible=?, location=?, created_by=?, status=?, updated_at=? WHERE id=?
            """,
            (data["type"], data["brand"], data["model"], data["patrimony"], data["serial"], data["reused"],
             data["ticket"], data["assessment"], ";".join(all_photos), data["notes"], data["notes_visible"],
             data["location"], data["created_by"], data["status"], now(), equipment_id),
        )
        db.commit()
        log_action("EQUIPAMENTO_EDITADO", json.dumps(data, ensure_ascii=False), equipment_id)
        create_mirror()
        flash("Equipamento atualizado com sucesso.", "success")
        return redirect(url_for("equipment_view", equipment_id=equipment_id))
    cur = db.execute(
        """
        INSERT INTO equipments (type, brand, model, patrimony, serial, reused, ticket, assessment, photos, notes,
        notes_visible, location, created_by, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (data["type"], data["brand"], data["model"], data["patrimony"], data["serial"], data["reused"], data["ticket"],
         data["assessment"], ";".join(all_photos), data["notes"], data["notes_visible"], data["location"], data["created_by"], data["status"]),
    )
    db.commit()
    eid = cur.lastrowid
    log_action("EQUIPAMENTO_CADASTRADO", json.dumps(data, ensure_ascii=False), eid)
    create_mirror()
    if get_config("auto_print_enabled", "0") == "1":
        generate_equipment_zpl_file(eid)
    flash("Equipamento cadastrado com sucesso.", "success")
    return redirect(url_for("equipment_view", equipment_id=eid))


@app.route("/equipamentos/<int:equipment_id>")
@login_required
def equipment_view(equipment_id: int):
    db = get_db()
    equipment = db.execute("SELECT * FROM equipments WHERE id = ?", (equipment_id,)).fetchone()
    if not equipment:
        abort(404)
    laudo = db.execute("SELECT * FROM generated_laudos WHERE equipment_id = ?", (equipment_id,)).fetchone()
    warranty = db.execute("SELECT * FROM warranty_checks WHERE equipment_id = ? ORDER BY checked_at DESC LIMIT 1", (equipment_id,)).fetchone()
    log_action("VIEW_EQUIPMENT", f"Visualizou equipamento #{equipment_id}", equipment_id)
    return render_template("equipment_view.html", equipment=equipment, photos=photos_list(equipment["photos"]), laudo=laudo, warranty=warranty)


@app.route("/equipamentos/<int:equipment_id>/editar", methods=["GET", "POST"])
@login_required
@permission_required("can_edit")
def equipment_edit(equipment_id: int):
    db = get_db()
    equipment = db.execute("SELECT * FROM equipments WHERE id = ?", (equipment_id,)).fetchone()
    if not equipment:
        abort(404)
    lists = load_form_lists()
    if request.method == "POST":
        return save_equipment_from_request(equipment_id)
    return render_template("equipment_form.html", equipment=equipment, lists=lists)


@app.route("/equipamentos/<int:equipment_id>/excluir", methods=["POST"])
@login_required
@permission_required("can_delete")
def equipment_delete(equipment_id: int):
    db = get_db()
    db.execute("UPDATE equipments SET status = 'Excluído', updated_at = ? WHERE id = ?", (now(), equipment_id))
    db.commit()
    log_action("EQUIPAMENTO_EXCLUIDO", "Marcado como excluído", equipment_id)
    create_mirror()
    flash("Equipamento marcado como excluído.", "success")
    return redirect(url_for("equipments"))


@app.route("/arquivo/<path:relative_path>")
@login_required
def serve_file(relative_path: str):
    target = (BASE_DIR / relative_path).resolve()
    if BASE_DIR != target and BASE_DIR not in target.parents:
        abort(403)
    if not target.exists():
        abort(404)
    return send_file(target)


# -----------------------------------------------------------------------------
# Relatórios, laudos, Google Drive, anti-duplicidade
# -----------------------------------------------------------------------------

def equipment_dict(equipment_id: int) -> Dict[str, Any]:
    row = get_db().execute("SELECT * FROM equipments WHERE id = ?", (equipment_id,)).fetchone()
    if not row:
        abort(404)
    return dict(row)


def resolve_local_path(value: Optional[str]) -> Optional[Path]:
    if not value:
        return None
    raw = Path(str(value))
    if raw.is_absolute() and raw.exists():
        return raw
    candidate = (BASE_DIR / str(value)).resolve()
    if BASE_DIR == candidate or BASE_DIR in candidate.parents:
        return candidate
    return None


def technician_signature_and_phone(technician_name: str) -> Tuple[str, str]:
    row = get_db().execute(
        "SELECT phone, signature_path FROM technicians WHERE name = ? OR username = ? LIMIT 1",
        (technician_name, technician_name),
    ).fetchone()
    if not row:
        return "", ""
    return row["phone"] or "", row["signature_path"] or ""


def active_laudo_template_path() -> Optional[Path]:
    configured = get_config("laudo_template_path", "").strip()
    if configured:
        p = resolve_local_path(configured)
        if p and p.exists() and p.suffix.lower() == ".docx":
            return p
    # Fallback: se houver apenas um template na pasta, usa automaticamente.
    candidates = sorted(TEMPLATES_DIR.glob("*.docx"))
    if len(candidates) == 1:
        return candidates[0]
    return None


def ptbr_date_long(dt: Optional[datetime] = None) -> str:
    dt = dt or datetime.now()
    months = [
        "janeiro", "fevereiro", "março", "abril", "maio", "junho",
        "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
    ]
    return f"{dt.day} de {months[dt.month - 1]} de {dt.year}"


def equipment_placeholder_values(e: Dict[str, Any], technician_name: str, location: str) -> Dict[str, str]:
    tech_phone, _sig = technician_signature_and_phone(technician_name)
    data_extenso = ptbr_date_long()
    cidade_data = f"Fortaleza CE, {data_extenso}."
    return {
        "{EQUIPAMENTO}": str(e.get("type") or ""),
        "{MARCA}": str(e.get("brand") or "N/A"),
        "{MODELO}": str(e.get("model") or "N/A"),
        "{PATRIMONIO}": str(e.get("patrimony") or "N/A"),
        "{N_SERIE}": str(e.get("serial") or "ND"),
        "{SERIAL}": str(e.get("serial") or "ND"),
        "{LOCAL_DE_DESCARTE}": str(location or e.get("location") or "N/A"),
        "{LOCAL}": str(location or e.get("location") or "N/A"),
        "{AVALIACAO}": str(e.get("assessment") or "Equipamento avaliado e considerado para descarte."),
        "{CHAMADO}": str(e.get("ticket") or "N/A"),
        "{DATA}": datetime.now().strftime("%d/%m/%Y"),
        "{DATA_EXTENSO}": data_extenso,
        "{DATA_CIDADE}": cidade_data,
        "{HORA}": datetime.now().strftime("%H:%M"),
        "{REAPROVEITADO}": "Sim" if int(e.get("reused") or 0) else "Não",
        "{TECNICO}": technician_name,
        "{TELEFONE_TECNICO}": tech_phone,
        "{NOTAS}": str(e.get("notes") or "") if int(e.get("notes_visible") or 0) else "",
        "{GARANTIA}": f"{e.get('warranty_status') or ''} {e.get('warranty_end') or ''}".strip(),
        "{ID}": str(e.get("id") or ""),
    }


def update_static_city_date_line(document: Any) -> None:
    """Atualiza a data fixa do modelo Word enviado pelo usuario sem mudar o formato visual.

    O modelo recebido contem uma linha do tipo:
    "Fortaleza CE, 5 de setembro de 2025.".
    Como o documento nao usa marcador nessa linha, normalizamos para a data atual.
    """
    target_re = re.compile(r"^\s*Fortaleza\s+CE\s*,\s*\d{1,2}\s+de\s+[A-Za-zÀ-ÿ]+\s+de\s+\d{4}\s*\.\s*$", re.IGNORECASE)
    value = f"Fortaleza CE, {ptbr_date_long()}."
    for para in iter_all_paragraphs(document):
        if target_re.match(para.text or ""):
            clear_paragraph(para)
            para.add_run(value)


def iter_all_paragraphs(document: Any):
    for para in document.paragraphs:
        yield para
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    yield para
                for inner_table in cell.tables:
                    for inner_row in inner_table.rows:
                        for inner_cell in inner_row.cells:
                            for para in inner_cell.paragraphs:
                                yield para


def replace_text_in_paragraph(paragraph: Any, replacements: Dict[str, str]) -> None:
    # Primeiro tenta preservar formatação substituindo dentro de cada run.
    for run in paragraph.runs:
        for key, value in replacements.items():
            if key in run.text:
                run.text = run.text.replace(key, value)
    # Se o placeholder ficou quebrado entre runs, troca o texto do parágrafo inteiro.
    full_text = paragraph.text
    if any(key in full_text for key in replacements):
        for key, value in replacements.items():
            full_text = full_text.replace(key, value)
        paragraph.text = full_text


def clear_paragraph(paragraph: Any) -> None:
    for run in list(paragraph.runs):
        run.text = ""
    if paragraph.runs:
        paragraph.runs[0].text = ""
    else:
        paragraph.add_run("")


def add_table_after_paragraph(document: Any, paragraph: Any, rows: int, cols: int):
    table = document.add_table(rows=rows, cols=cols)
    try:
        paragraph._p.addnext(table._tbl)  # move para logo depois do placeholder
    except Exception:
        pass
    return table


def equipment_photo_paths(e: Dict[str, Any], limit: int = 4) -> List[Path]:
    found: List[Path] = []
    for rel in photos_list(e.get("photos")):
        p = resolve_local_path(rel)
        if p and p.exists() and p.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS:
            found.append(p)
        if len(found) >= limit:
            break
    return found


def insert_signature_placeholder(document: Any, technician_name: str) -> None:
    _phone, sig_rel = technician_signature_and_phone(technician_name)
    sig_path = resolve_local_path(sig_rel)
    target = None
    for para in iter_all_paragraphs(document):
        if "{ASSINATURA}" in para.text:
            target = para
            break
    if not target:
        return
    clear_paragraph(target)
    target.alignment = WD_ALIGN_PARAGRAPH.CENTER if WD_ALIGN_PARAGRAPH else None
    if sig_path and sig_path.exists():
        try:
            run = target.add_run()
            run.add_picture(str(sig_path), width=Inches(2.0))
            return
        except Exception:
            pass
    target.add_run("_" * 28)


def insert_paragraph_after(paragraph: Any, text: str = "") -> Any:
    from docx.oxml import OxmlElement  # type: ignore
    from docx.text.paragraph import Paragraph  # type: ignore
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    new_para = Paragraph(new_p, paragraph._parent)
    if text:
        new_para.add_run(text)
    return new_para


def insert_photos_placeholder_or_append(document: Any, photos: List[Path]) -> None:
    """Insere fotos no marcador {FOTO} preservando o modelo Word do laudo.

    No modelo enviado pelo usuario o marcador fica na linha:
    "Foto do Equipamento: {FOTO}". Para manter esse formato, o sistema deixa
    o titulo da linha e coloca a primeira foto logo abaixo; fotos extras sao
    adicionadas depois em mini-galeria. Se nao houver foto, o marcador vira
    "Sem foto anexada.".
    """
    target = None
    for para in iter_all_paragraphs(document):
        if "{FOTO}" in para.text:
            target = para
            break

    if not target:
        if not photos:
            return
        target = document.add_paragraph()
        target.add_run("Foto do Equipamento:").bold = True

    clear_paragraph(target)
    label = target.add_run("Foto do Equipamento:")
    label.bold = True

    if not photos:
        target.add_run(" Sem foto anexada.")
        return

    try:
        target.add_run().add_break()
    except Exception:
        pass
    try:
        target.add_run().add_picture(str(photos[0]), width=Inches(3.2))
    except Exception:
        target.add_run(" Erro ao carregar foto.")

    extra = photos[1:4]
    if not extra:
        return
    try:
        caption = insert_paragraph_after(target, "Fotos adicionais:")
        if caption.runs:
            caption.runs[0].bold = True
        table = add_table_after_paragraph(document, caption, (len(extra) + 1) // 2, min(2, len(extra)))
        cols = min(2, len(extra))
        for i, photo_path in enumerate(extra):
            row = i // cols
            col = i % cols
            cell = table.cell(row, col)
            para = cell.paragraphs[0]
            if WD_ALIGN_PARAGRAPH:
                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            try:
                para.add_run().add_picture(str(photo_path), width=Inches(2.2))
            except Exception:
                para.add_run(f"Erro ao carregar foto {i + 2}")
    except Exception:
        # Se a mini-galeria falhar, nao interrompe a geracao do laudo principal.
        pass


def fill_template_document(document: Any, e: Dict[str, Any], technician_name: str, location: str) -> Any:
    replacements = equipment_placeholder_values(e, technician_name, location)
    # Evita substituir marcadores especiais antes de inserir imagens.
    normal_replacements = {k: v for k, v in replacements.items() if k not in {"{FOTO}", "{ASSINATURA}"}}
    for para in iter_all_paragraphs(document):
        replace_text_in_paragraph(para, normal_replacements)
    update_static_city_date_line(document)
    insert_signature_placeholder(document, technician_name)
    insert_photos_placeholder_or_append(document, equipment_photo_paths(e))
    return document


def create_default_docx_report(e: Dict[str, Any], technician_name: str, location: str) -> Any:
    if not DOCX_AVAILABLE:
        raise RuntimeError("python-docx não está instalado")
    document = Document()
    for section in document.sections:
        section.top_margin = Inches(0.5)
        section.bottom_margin = Inches(0.5)
        section.left_margin = Inches(0.5)
        section.right_margin = Inches(0.5)
    title = document.add_heading("LAUDO TÉCNICO", 0)
    if WD_ALIGN_PARAGRAPH:
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    document.add_paragraph("_" * 50)
    document.add_paragraph()
    table_info = document.add_table(rows=2, cols=2)
    table_info.style = "Table Grid"
    table_info.cell(0, 0).text = "Unidade/Filial:"
    table_info.cell(0, 1).text = get_config("organization_name", "Matriz") or "Matriz"
    table_info.cell(1, 0).text = "Setor:"
    table_info.cell(1, 1).text = "TI"
    document.add_paragraph()
    table_equipment = document.add_table(rows=7, cols=2)
    table_equipment.style = "Table Grid"
    data = [
        ("Equipamento:", e.get("type") or "N/A"),
        ("Marca:", e.get("brand") or "N/A"),
        ("Modelo:", e.get("model") or "N/A"),
        ("Patrimônio:", e.get("patrimony") or "N/A"),
        ("N/S:", e.get("serial") or "ND"),
        ("Chamado:", e.get("ticket") or "N/A"),
        ("Local:", location or e.get("location") or "N/A"),
    ]
    for idx, (label, value) in enumerate(data):
        table_equipment.cell(idx, 0).text = label
        table_equipment.cell(idx, 1).text = str(value)
    document.add_paragraph()
    document.add_paragraph("Avaliação Técnica:")
    document.add_paragraph(e.get("assessment") or "Equipamento avaliado e considerado para descarte.")
    document.add_paragraph()
    obs_para = document.add_paragraph()
    obs_para.add_run("OBS: ").bold = True
    run = obs_para.add_run(
        "Durante o processo de desmontagem e inutilização dos equipamentos, foram removidas plaquetas do patrimônio "
        "e qualquer identificação dos equipamentos antes do descarte final."
    )
    if Pt:
        run.font.size = Pt(9)
    # fotos
    photos = equipment_photo_paths(e)
    if photos:
        insert_photos_placeholder_or_append(document, photos)
    document.add_paragraph()
    sig_table = document.add_table(rows=1, cols=2)
    sig_table.autofit = True
    date_cell = sig_table.cell(0, 0)
    date_para = date_cell.paragraphs[0]
    date_para.add_run("Data: ").bold = True
    date_para.add_run(datetime.now().strftime("%d/%m/%Y"))
    sig_cell = sig_table.cell(0, 1)
    sig_para = sig_cell.paragraphs[0]
    if WD_ALIGN_PARAGRAPH:
        sig_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _phone, sig_rel = technician_signature_and_phone(technician_name)
    sig_path = resolve_local_path(sig_rel)
    if sig_path and sig_path.exists():
        try:
            sig_para.add_run().add_picture(str(sig_path), width=Inches(1.5))
        except Exception:
            sig_para.add_run("_" * 20)
    else:
        sig_para.add_run("_" * 20)
    sig_name = sig_cell.add_paragraph()
    if WD_ALIGN_PARAGRAPH:
        sig_name.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sig_name.add_run(f"{technician_name}\n")
    r = sig_name.add_run("Técnico de Suporte TI")
    if Pt:
        r.font.size = Pt(9)
    return document


def generate_technical_docx(equipment_id: int, output_path: Path, technician_name: Optional[str] = None, location: Optional[str] = None) -> None:
    if not DOCX_AVAILABLE:
        raise RuntimeError("python-docx não está instalado")
    e = equipment_dict(equipment_id)
    technician_name = technician_name or e.get("created_by") or current_user()["name"]
    location = location or e.get("location") or ""
    template = active_laudo_template_path()
    if template:
        document = Document(str(template))
        fill_template_document(document, e, technician_name, location)
    else:
        document = create_default_docx_report(e, technician_name, location)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(output_path))


def draw_signature_if_available(table_data: List[List[Any]], technician_name: str) -> None:
    _phone, sig = technician_signature_and_phone(technician_name)
    p = resolve_local_path(sig)
    if p and p.exists() and REPORTLAB_AVAILABLE:
        try:
            table_data.append([RLImage(str(p), width=4 * cm, height=1.5 * cm), ""])
            table_data.append(["Assinatura do técnico", ""])
            return
        except Exception:
            pass
    table_data.append(["Assinatura do técnico: ______________________________", ""])


def generate_technical_pdf(equipment_id: int, output_path: Path) -> None:
    if not REPORTLAB_AVAILABLE:
        raise RuntimeError("reportlab não está instalado")
    e = equipment_dict(equipment_id)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], fontSize=16, alignment=1, spaceAfter=14)
    normal = styles["Normal"]
    doc = SimpleDocTemplate(str(output_path), pagesize=A4, rightMargin=1.6 * cm, leftMargin=1.6 * cm, topMargin=1.4 * cm, bottomMargin=1.4 * cm)
    story: List[Any] = []
    story.append(Paragraph("LAUDO TÉCNICO DE DESCARTE DE EQUIPAMENTO", title_style))
    story.append(Paragraph(f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}", normal))
    story.append(Spacer(1, 0.3 * cm))
    rows = [
        ["ID", str(e["id"])], ["Tipo", e.get("type") or ""], ["Marca", e.get("brand") or ""],
        ["Modelo", e.get("model") or ""], ["Patrimônio", e.get("patrimony") or ""],
        ["Nº Série", e.get("serial") or ""], ["Chamado", e.get("ticket") or ""],
        ["Local", e.get("location") or ""], ["Técnico", e.get("created_by") or ""],
        ["Reaproveitado", "Sim" if e.get("reused") else "Não"], ["Status", e.get("status") or ""],
        ["Data de cadastro", e.get("created_at") or ""],
    ]
    if e.get("warranty_status") or e.get("warranty_end"):
        rows.append(["Garantia", f"{e.get('warranty_status') or ''} {e.get('warranty_end') or ''}".strip()])
    table = Table(rows, colWidths=[4 * cm, 12 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e9eef5")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(table)
    story.append(Spacer(1, 0.45 * cm))
    story.append(Paragraph("Avaliação Técnica", styles["Heading2"]))
    story.append(Paragraph((e.get("assessment") or "Sem avaliação informada.").replace("\n", "<br/>"), normal))
    if int(e.get("notes_visible") or 0) and e.get("notes"):
        story.append(Spacer(1, 0.3 * cm))
        story.append(Paragraph("Notas Adicionais", styles["Heading2"]))
        story.append(Paragraph(str(e.get("notes")).replace("\n", "<br/>"), normal))
    plist = equipment_photo_paths(e)
    if plist:
        story.append(Spacer(1, 0.3 * cm))
        story.append(Paragraph("Fotos", styles["Heading2"]))
        img_cells = []
        for p in plist:
            try:
                img_cells.append(RLImage(str(p), width=6 * cm, height=4 * cm))
            except Exception:
                pass
        if img_cells:
            story.append(Table([img_cells[i:i + 2] for i in range(0, len(img_cells), 2)]))
    story.append(Spacer(1, 0.8 * cm))
    sig_table_data: List[List[Any]] = []
    draw_signature_if_available(sig_table_data, e.get("created_by") or "")
    sig_table = Table(sig_table_data, colWidths=[8 * cm, 8 * cm])
    story.append(sig_table)
    doc.build(story)


def convert_docx_to_pdf(docx_path: Path, pdf_path: Path) -> Tuple[bool, str]:
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    # 1) LibreOffice/soffice, ideal para servidor ou PC com LibreOffice instalado.
    for exe in [shutil.which("soffice"), shutil.which("libreoffice")]:
        if not exe:
            continue
        try:
            result = subprocess.run(
                [exe, "--headless", "--convert-to", "pdf", "--outdir", str(pdf_path.parent), str(docx_path)],
                capture_output=True,
                text=True,
                timeout=90,
            )
            produced = pdf_path.parent / f"{docx_path.stem}.pdf"
            if result.returncode == 0 and produced.exists():
                if produced.resolve() != pdf_path.resolve():
                    produced.replace(pdf_path)
                return True, "pdf_convertido_do_word_libreoffice"
        except Exception:
            pass
    # 2) Microsoft Word via COM no Windows, se disponível.
    try:
        import win32com.client  # type: ignore
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        doc = word.Documents.Open(str(docx_path.resolve()))
        doc.SaveAs(str(pdf_path.resolve()), FileFormat=17)
        doc.Close(False)
        word.Quit()
        if pdf_path.exists():
            return True, "pdf_convertido_do_word_msword"
    except Exception:
        pass
    return False, "conversor_word_para_pdf_indisponivel"


def laudo_filename_base(e: Dict[str, Any], technician_name: str) -> str:
    """Nome padrão dos laudos com data/hora e técnico.

    Formato preserva rastreabilidade no Drive e evita nomes iguais:
    LAUDO_<ID>_<PATRIMONIO/SERIAL>_<TECNICO>_<YYYYMMDD_HHMMSS>
    """
    ident = e.get("patrimony") or e.get("serial") or str(e.get("id") or "sem_id")
    tech = technician_name or e.get("created_by") or "tecnico"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return sanitize_filename(f"LAUDO_{e.get('id')}_{ident}_{tech}_{stamp}")


def upload_file_to_google_drive(path: Path, filename: str, mimetype: str) -> Tuple[str, str]:
    credentials_path = CREDENTIALS_DIR / "google_service_account.json"
    if not GOOGLE_DRIVE_AVAILABLE:
        return "local", "Bibliotecas Google Drive não instaladas"
    if not credentials_path.exists():
        return "local", "Credencial Google não encontrada; salvo localmente"
    try:
        scopes = ["https://www.googleapis.com/auth/drive"]
        credentials = service_account.Credentials.from_service_account_file(str(credentials_path), scopes=scopes)
        service = build("drive", "v3", credentials=credentials)
        folder_id = str(get_config("drive_folder_id", DRIVE_FOLDER_ID) or "").strip()
        if not folder_id:
            return "local_error", "Pasta do Google Drive não configurada"

        try:
            folder_info = service.files().get(
                fileId=folder_id,
                fields="id,name,trashed",
                supportsAllDrives=True,
            ).execute()
            if folder_info.get("trashed"):
                return "local_error", "Pasta do Google Drive está na lixeira"
        except Exception as folder_exc:
            return "local_error", f"Pasta do Google Drive inválida ou sem acesso: {folder_exc}"

        safe_name = filename.replace("'", "\\'")
        query = f"name = '{safe_name}' and '{folder_id}' in parents and trashed = false"
        existing = service.files().list(
            q=query,
            spaces="drive",
            fields="files(id, name)",
            supportsAllDrives=True,
        ).execute().get("files", [])
        media = MediaFileUpload(str(path), mimetype=mimetype, resumable=False)
        if existing:
            fid = existing[0]["id"]
            service.files().update(fileId=fid, media_body=media, fields="id", supportsAllDrives=True).execute()
            return "updated", fid
        file_metadata = {"name": filename, "parents": [folder_id]}
        created = service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id",
            supportsAllDrives=True,
        ).execute()
        return "uploaded", created.get("id", "")
    except Exception as exc:
        return "local_error", str(exc)


def upload_laudo_to_google_drive(path: Path, filename: str) -> Tuple[str, str]:
    return upload_file_to_google_drive(path, filename, "application/pdf")


def get_or_generate_laudo(equipment_id: int, force: bool = False) -> sqlite3.Row:
    db = get_db()
    existing = db.execute("SELECT * FROM generated_laudos WHERE equipment_id = ?", (equipment_id,)).fetchone()
    if existing and not force:
        pdf_existing = Path(existing["local_path"]) if existing["local_path"] else None
        word_value = existing["word_path"] if "word_path" in existing.keys() else ""
        word_existing = Path(word_value) if word_value else None
        if pdf_existing and pdf_existing.exists() and word_existing and word_existing.exists():
            return existing
    e = equipment_dict(equipment_id)
    technician_name = e.get("created_by") or current_user()["name"]
    base_name = laudo_filename_base(e, technician_name)
    word_filename = f"{base_name}.docx"
    pdf_filename = f"{base_name}.pdf"
    word_path = LAUDO_DIR / word_filename
    pdf_path = LAUDO_DIR / pdf_filename
    word_path.parent.mkdir(parents=True, exist_ok=True)
    location = e.get("location") or ""
    generate_technical_docx(equipment_id, word_path, technician_name=technician_name, location=location)
    converted, conversion_status = convert_docx_to_pdf(word_path, pdf_path)
    if not converted:
        # Fallback: gera PDF técnico com os mesmos dados/fotos quando o PC não tem Word/LibreOffice.
        generate_technical_pdf(equipment_id, pdf_path)
    word_hash = sha256_file(word_path)
    pdf_hash = sha256_file(pdf_path)
    dup_hash = db.execute("SELECT * FROM generated_laudos WHERE sha256 = ? AND equipment_id <> ?", (pdf_hash, equipment_id)).fetchone()
    if dup_hash:
        # Não grava cópia idêntica: reutiliza o laudo já existente para garantir zero duplicidade física/lógica.
        word_path.unlink(missing_ok=True)
        pdf_path.unlink(missing_ok=True)
        log_action("LAUDO_DUPLICADO_REUTILIZADO", f"Reutilizado laudo #{dup_hash['id']} para equipamento {equipment_id}", equipment_id)
        return dup_hash
    pdf_status, pdf_drive_id = upload_file_to_google_drive(pdf_path, pdf_filename, "application/pdf")
    word_status, word_drive_id = upload_file_to_google_drive(word_path, word_filename, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    drive_status = f"PDF:{pdf_status}; WORD:{word_status}; {conversion_status}"
    if existing:
        db.execute(
            """
            UPDATE generated_laudos SET filename=?, local_path=?, sha256=?, drive_file_id=?, drive_status=?, updated_at=?, generated_by=?,
            word_filename=?, word_path=?, word_sha256=?, word_drive_file_id=?, word_drive_status=?, pdf_filename=?, pdf_path=?, pdf_sha256=?, drive_uploaded_at=? WHERE equipment_id=?
            """,
            (pdf_filename, str(pdf_path), pdf_hash, pdf_drive_id, drive_status, now(), current_user()["name"], word_filename, str(word_path), word_hash, word_drive_id, word_status, pdf_filename, str(pdf_path), pdf_hash, now(), equipment_id),
        )
    else:
        db.execute(
            """
            INSERT INTO generated_laudos (equipment_id, filename, local_path, sha256, drive_file_id, drive_status, generated_by,
            word_filename, word_path, word_sha256, word_drive_file_id, word_drive_status, pdf_filename, pdf_path, pdf_sha256, drive_uploaded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (equipment_id, pdf_filename, str(pdf_path), pdf_hash, pdf_drive_id, drive_status, current_user()["name"], word_filename, str(word_path), word_hash, word_drive_id, word_status, pdf_filename, str(pdf_path), pdf_hash, now()),
        )
    db.commit()
    log_action("LAUDO_GERADO", f"{word_filename} + {pdf_filename} / {drive_status}", equipment_id)
    return db.execute("SELECT * FROM generated_laudos WHERE equipment_id = ?", (equipment_id,)).fetchone()


@app.route("/laudos")
@login_required
def laudos():
    db = get_db()
    rows = db.execute(
        """
        SELECT l.*, e.type, e.brand, e.model, e.patrimony, e.serial FROM generated_laudos l
        JOIN equipments e ON e.id = l.equipment_id
        ORDER BY COALESCE(l.updated_at, l.generated_at) DESC
        """
    ).fetchall()
    equipments_for_generation = db.execute(
        """
        SELECT id, type, brand, model, patrimony, serial, ticket, location, created_by
        FROM equipments
        WHERE status <> 'Excluído'
        ORDER BY created_at DESC, id DESC
        LIMIT 500
        """
    ).fetchall()
    duplicates = db.execute("SELECT sha256, COUNT(*) c FROM generated_laudos GROUP BY sha256 HAVING c > 1").fetchall()
    log_action("VIEW_LAUDOS", "Visualizou laudos")
    return render_template("laudos.html", rows=rows, equipment_rows=equipments_for_generation, duplicates=duplicates, drive_url=DRIVE_FOLDER_URL)


@app.route("/laudos/gerar-lote", methods=["POST"])
@login_required
@permission_required("can_generate_reports")
def laudos_generate_batch():
    ids = [int(x) for x in request.form.getlist("equipment_ids") if x.isdigit()]
    if not ids:
        flash("Selecione pelo menos um equipamento para gerar laudo.", "warning")
        return redirect(request.referrer or url_for("laudos"))
    log_action("LAUDOS_LOTE_SOLICITADO", f"{len(ids)} equipamentos selecionados")
    return batch_laudos_zip(ids)


@app.route("/laudos/<int:equipment_id>/gerar")
@login_required
@permission_required("can_generate_reports")
def laudo_generate(equipment_id: int):
    laudo = get_or_generate_laudo(equipment_id, force=request.args.get("force") == "1")
    flash("Laudo Word + PDF pronto. O modelo Word, fotos, assinatura e anti-duplicidade foram aplicados.", "success")
    return redirect(url_for("laudo_package_download", laudo_id=laudo["id"]))


@app.route("/laudos/download/<int:laudo_id>")
@login_required
def laudo_download(laudo_id: int):
    return laudo_download_kind(laudo_id, "pdf")


@app.route("/laudos/download/<int:laudo_id>/<kind>")
@login_required
def laudo_download_kind(laudo_id: int, kind: str):
    row = get_db().execute("SELECT * FROM generated_laudos WHERE id = ?", (laudo_id,)).fetchone()
    if not row:
        abort(404)
    if kind == "word":
        if not row["word_path"]:
            row = get_or_generate_laudo(row["equipment_id"], force=True)
        path_value = row["word_path"]
        filename = row["word_filename"] or (Path(row["filename"]).stem + ".docx")
    else:
        path_value = row["local_path"]
        filename = row["filename"]
    p = Path(path_value)
    if not p.exists():
        abort(404)
    log_action("DOWNLOAD_LAUDO", f"{kind}: {filename}", row["equipment_id"])
    return send_file(p, as_attachment=True, download_name=filename)


@app.route("/laudos/pacote/<int:laudo_id>")
@login_required
def laudo_package_download(laudo_id: int):
    row = get_db().execute("SELECT * FROM generated_laudos WHERE id = ?", (laudo_id,)).fetchone()
    if not row:
        abort(404)
    temp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    temp.close()
    with zipfile.ZipFile(temp.name, "w", zipfile.ZIP_DEFLATED) as zf:
        pdf_path = Path(row["local_path"])
        word_value = row["word_path"] if "word_path" in row.keys() else ""
        word_path = Path(word_value) if word_value else None
        if word_path and word_path.exists():
            zf.write(word_path, row["word_filename"] or word_path.name)
        if pdf_path.exists():
            zf.write(pdf_path, row["filename"])
    log_action("DOWNLOAD_LAUDO_PACOTE", row["filename"], row["equipment_id"])
    return send_file(temp.name, as_attachment=True, download_name=f"laudo_{row['equipment_id']}_word_pdf.zip")


@app.route("/relatorios", methods=["GET", "POST"])
@login_required
@permission_required("can_generate_reports")
def reports():
    db = get_db()
    if request.method == "POST":
        report_type = request.form.get("report_type", "pdf")
        ids = [int(x) for x in request.form.getlist("equipment_ids") if x.isdigit()]
        if not ids:
            where, params = equipment_filter_query(request.form)
            ids = [r[0] for r in db.execute(f"SELECT id FROM equipments {where} ORDER BY id", params).fetchall()]
        if report_type == "csv":
            return export_equipments_csv(ids)
        if report_type == "excel":
            return export_equipments_excel(ids)
        if report_type == "word":
            return export_equipments_word(ids)
        if report_type == "batch_laudos":
            return batch_laudos_zip(ids)
        if report_type == "bip":
            return export_bip_report(ids)
        return export_equipments_pdf(ids)
    rows = db.execute("SELECT * FROM equipments WHERE status <> 'Excluído' ORDER BY created_at DESC LIMIT 200").fetchall()
    log_action("VIEW_REPORTS", "Visualizou relatórios")
    return render_template("reports.html", rows=rows)


def selected_equipment_rows(ids: List[int]) -> List[sqlite3.Row]:
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    return get_db().execute(f"SELECT * FROM equipments WHERE id IN ({placeholders}) ORDER BY id", ids).fetchall()


def export_equipments_csv(ids: List[int]) -> Response:
    rows = selected_equipment_rows(ids)
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["ID", "Tipo", "Marca", "Modelo", "Patrimônio", "Serial", "Reaproveitado", "Chamado", "Local", "Técnico", "Status", "Data"])
    for r in rows:
        writer.writerow([r["id"], r["type"], r["brand"], r["model"], r["patrimony"], r["serial"], "Sim" if r["reused"] else "Não", r["ticket"], r["location"], r["created_by"], r["status"], r["created_at"]])
    log_action("RELATORIO_CSV", f"{len(rows)} equipamentos")
    return Response(output.getvalue().encode("utf-8-sig"), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=relatorio_equipamentos.csv"})


def export_equipments_excel(ids: List[int]):
    if not OPENPYXL_AVAILABLE:
        flash("openpyxl não instalado.", "danger")
        return redirect(url_for("reports"))
    rows = selected_equipment_rows(ids)
    wb = Workbook()
    ws = wb.active
    ws.title = "Equipamentos"
    headers = ["ID", "Tipo", "Marca", "Modelo", "Patrimônio", "Serial", "Reaproveitado", "Chamado", "Local", "Técnico", "Status", "Data"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    for r in rows:
        ws.append([r["id"], r["type"], r["brand"], r["model"], r["patrimony"], r["serial"], "Sim" if r["reused"] else "Não", r["ticket"], r["location"], r["created_by"], r["status"], r["created_at"]])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col) + 2, 45)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    log_action("RELATORIO_EXCEL", f"{len(rows)} equipamentos")
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="relatorio_equipamentos.xlsx")


def export_equipments_word(ids: List[int]):
    if not DOCX_AVAILABLE:
        flash("python-docx não instalado.", "danger")
        return redirect(url_for("reports"))
    rows = selected_equipment_rows(ids)
    doc = Document()
    doc.add_heading("Relatório de Equipamentos Descartados", 0)
    for r in rows:
        doc.add_heading(f"#{r['id']} - {r['type']} {r['brand']} {r['model']}", level=2)
        table = doc.add_table(rows=0, cols=2)
        for label, val in [("Patrimônio", r["patrimony"]), ("Serial", r["serial"]), ("Chamado", r["ticket"]), ("Local", r["location"]), ("Técnico", r["created_by"]), ("Avaliação", r["assessment"] or "")]:
            cells = table.add_row().cells
            cells[0].text = label
            cells[1].text = str(val or "")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    log_action("RELATORIO_WORD", f"{len(rows)} equipamentos")
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document", as_attachment=True, download_name="relatorio_equipamentos.docx")


def export_equipments_pdf(ids: List[int]):
    if not REPORTLAB_AVAILABLE:
        flash("reportlab não instalado.", "danger")
        return redirect(url_for("reports"))
    rows = selected_equipment_rows(ids)
    filename = f"relatorio_equipamentos_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    path = REPORT_DIR / filename
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4))
    styles = getSampleStyleSheet()
    story = [Paragraph("Relatório de Equipamentos Descartados", styles["Title"]), Spacer(1, 0.4 * cm)]
    data = [["ID", "Tipo", "Marca", "Modelo", "Patrimônio", "Serial", "Chamado", "Local", "Técnico", "Status"]]
    for r in rows:
        data.append([r["id"], r["type"], r["brand"], r["model"], r["patrimony"], r["serial"], r["ticket"], r["location"], r["created_by"], r["status"]])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
    story.append(table)
    doc.build(story)
    log_action("RELATORIO_PDF", f"{len(rows)} equipamentos")
    return send_file(path, as_attachment=True, download_name=filename)


def export_bip_report(ids: List[int]):
    rows = selected_equipment_rows(ids)
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["PATRIMONIO", "SERIAL", "TIPO", "MARCA", "MODELO", "LOCAL", "CHAMADO"])
    for r in rows:
        writer.writerow([r["patrimony"], r["serial"], r["type"], r["brand"], r["model"], r["location"], r["ticket"]])
    log_action("RELATORIO_BIP", f"{len(rows)} equipamentos")
    return Response(output.getvalue().encode("utf-8-sig"), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=bip_equipamentos.csv"})


def batch_laudos_zip(ids: List[int]):
    temp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    temp.close()
    with zipfile.ZipFile(temp.name, "w", zipfile.ZIP_DEFLATED) as zf:
        seen_names = set()
        for eid in ids:
            laudo = get_or_generate_laudo(eid)
            word_value = laudo["word_path"] if "word_path" in laudo.keys() else ""
            word_path = Path(word_value) if word_value else None
            pdf_path = Path(laudo["local_path"])
            if word_path and word_path.exists():
                word_name = laudo["word_filename"] or word_path.name
                if word_name not in seen_names:
                    zf.write(word_path, word_name)
                    seen_names.add(word_name)
            if pdf_path.exists():
                pdf_name = laudo["filename"]
                if pdf_name not in seen_names:
                    zf.write(pdf_path, pdf_name)
                    seen_names.add(pdf_name)
    log_action("LAUDOS_LOTE", f"{len(ids)} solicitados em Word + PDF")
    return send_file(temp.name, as_attachment=True, download_name="laudos_word_pdf_lote.zip")


# -----------------------------------------------------------------------------
# Estoque
# -----------------------------------------------------------------------------

def inventory_stats() -> Dict[str, Any]:
    db = get_db()
    return {
        "ativos": db.execute("SELECT COUNT(*) FROM inventory WHERE active = 1").fetchone()[0],
        "baixo": db.execute("SELECT COUNT(*) FROM inventory WHERE active = 1 AND quantity <= min_quantity").fetchone()[0],
        "entradas": db.execute("SELECT COUNT(*) FROM inventory_movements WHERE lower(movement_type) = 'entrada'").fetchone()[0],
        "saidas": db.execute("SELECT COUNT(*) FROM inventory_movements WHERE lower(movement_type) = 'saida'").fetchone()[0],
        "ajustes": db.execute("SELECT COUNT(*) FROM inventory_movements WHERE lower(movement_type) = 'ajuste'").fetchone()[0],
    }


def inventory_origin_from_request(db: sqlite3.Connection) -> Dict[str, Any]:
    origin_id_raw = request.form.get("origin_equipment_id") or ""
    data: Dict[str, Any] = {
        "origin_equipment_id": None,
        "origin_equipment_type": request.form.get("origin_equipment_type", "").strip(),
        "origin_brand": request.form.get("origin_brand", "").strip(),
        "origin_model": request.form.get("origin_model", "").strip(),
        "origin_serial": request.form.get("origin_serial", "").strip(),
        "origin_patrimony": request.form.get("origin_patrimony", "").strip(),
    }
    if origin_id_raw.isdigit():
        row = db.execute("SELECT id, type, brand, model, serial, patrimony FROM equipments WHERE id = ?", (int(origin_id_raw),)).fetchone()
        if row:
            data.update({
                "origin_equipment_id": row["id"],
                "origin_equipment_type": row["type"] or "",
                "origin_brand": row["brand"] or "",
                "origin_model": row["model"] or "",
                "origin_serial": row["serial"] or "",
                "origin_patrimony": row["patrimony"] or "",
            })
    return data


@app.route("/estoque")
@login_required
def inventory():
    db = get_db()
    q = request.args.get("q", "").strip()
    low_only = request.args.get("low") == "1"
    params: List[Any] = []
    where = "WHERE active = 1"
    if q:
        where += " AND (item_code LIKE ? OR name LIKE ? OR description LIKE ? OR category LIKE ? OR location LIKE ? OR origin_serial LIKE ? OR origin_patrimony LIKE ?)"
        params.extend([f"%{q}%"] * 7)
    if low_only:
        where += " AND quantity <= min_quantity"
    rows = db.execute(f"SELECT * FROM inventory {where} ORDER BY name", params).fetchall()
    log_action("VIEW_INVENTORY", f"{len(rows)} itens")
    return render_template("inventory.html", rows=rows, stats=inventory_stats(), low_only=low_only)


@app.route("/estoque/novo", methods=["GET", "POST"])
@login_required
@permission_required("can_manage_inventory")
def inventory_new():
    if request.method == "POST":
        return save_inventory_from_request(None)
    equipments_rows = get_db().execute("SELECT id, type, brand, model, patrimony, serial FROM equipments ORDER BY id DESC LIMIT 300").fetchall()
    return render_template("inventory_form.html", item=None, equipments=equipments_rows)


def save_inventory_from_request(item_id: Optional[int]) -> Response:
    db = get_db()
    user = current_user()
    data = {
        "item_code": request.form.get("item_code", "").strip(),
        "name": request.form.get("name", "").strip(),
        "description": request.form.get("description", "").strip(),
        "category": request.form.get("category", "").strip(),
        "quantity": int(request.form.get("quantity") or 0),
        "min_quantity": int(request.form.get("min_quantity") or 0),
        "unit": request.form.get("unit", "un").strip() or "un",
        "location": request.form.get("location", "").strip(),
        "supplier": request.form.get("supplier", "").strip(),
        "cost": float(request.form.get("cost") or 0),
    }
    data.update(inventory_origin_from_request(db))
    if not data["item_code"] or not data["name"]:
        flash("Código e nome do item são obrigatórios.", "danger")
        return redirect(request.referrer or url_for("inventory"))
    pdir = PHOTO_DIR / "inventory" / sanitize_filename(data["item_code"])
    new_photos = save_uploaded_files(request.files.getlist("photos"), pdir, ALLOWED_IMAGE_EXTENSIONS, "item")
    old_photos: List[str] = []
    if item_id:
        old = db.execute("SELECT photos FROM inventory WHERE id = ?", (item_id,)).fetchone()
        old_photos = photos_list(old[0] if old else "")
    photos = ";".join(old_photos + new_photos)
    try:
        if item_id:
            db.execute(
                """
                UPDATE inventory SET item_code=?, name=?, description=?, category=?, quantity=?, min_quantity=?, unit=?,
                location=?, supplier=?, cost=?, photos=?, updated_at=?, origin_equipment_id=?, origin_equipment_type=?,
                origin_brand=?, origin_model=?, origin_serial=?, origin_patrimony=? WHERE id=?
                """,
                (data["item_code"], data["name"], data["description"], data["category"], data["quantity"], data["min_quantity"], data["unit"], data["location"], data["supplier"], data["cost"], photos, now(), data["origin_equipment_id"], data["origin_equipment_type"], data["origin_brand"], data["origin_model"], data["origin_serial"], data["origin_patrimony"], item_id),
            )
            db.commit()
            log_action("ESTOQUE_EDITADO", json.dumps(data, ensure_ascii=False), item_id)
            create_mirror()
            flash("Item atualizado.", "success")
            return redirect(url_for("inventory"))
        cur = db.execute(
            """
            INSERT INTO inventory (item_code, name, description, category, quantity, min_quantity, unit, location, supplier, cost, created_by, photos,
            origin_equipment_id, origin_equipment_type, origin_brand, origin_model, origin_serial, origin_patrimony)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (data["item_code"], data["name"], data["description"], data["category"], data["quantity"], data["min_quantity"], data["unit"], data["location"], data["supplier"], data["cost"], user["name"], photos, data["origin_equipment_id"], data["origin_equipment_type"], data["origin_brand"], data["origin_model"], data["origin_serial"], data["origin_patrimony"]),
        )
        db.commit()
        item_id = cur.lastrowid
        log_action("ESTOQUE_CADASTRADO", json.dumps(data, ensure_ascii=False), item_id)
        create_mirror()
        flash("Item cadastrado.", "success")
        return redirect(url_for("inventory"))
    except sqlite3.IntegrityError:
        flash("Código do item já cadastrado.", "danger")
        return redirect(request.referrer or url_for("inventory"))


@app.route("/estoque/<int:item_id>")
@login_required
def inventory_view(item_id: int):
    db = get_db()
    item = db.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
    if not item:
        abort(404)
    movements = db.execute("SELECT * FROM inventory_movements WHERE item_id = ? ORDER BY performed_at DESC, id DESC", (item_id,)).fetchall()
    log_action("VIEW_INVENTORY_ITEM", f"Visualizou estoque {item_id}", item_id)
    return render_template("inventory_view.html", item=item, movements=movements)


@app.route("/estoque/<int:item_id>/editar", methods=["GET", "POST"])
@login_required
@permission_required("can_manage_inventory")
def inventory_edit(item_id: int):
    db = get_db()
    item = db.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
    if not item:
        abort(404)
    if request.method == "POST":
        return save_inventory_from_request(item_id)
    equipments_rows = db.execute("SELECT id, type, brand, model, patrimony, serial FROM equipments ORDER BY id DESC LIMIT 300").fetchall()
    return render_template("inventory_form.html", item=item, equipments=equipments_rows)


@app.route("/estoque/<int:item_id>/excluir", methods=["POST"])
@login_required
@permission_required("can_manage_inventory")
def inventory_delete(item_id: int):
    db = get_db()
    db.execute("UPDATE inventory SET active = 0, updated_at = ? WHERE id = ?", (now(), item_id))
    db.commit()
    log_action("ESTOQUE_EXCLUIDO", "Item desativado", item_id)
    create_mirror()
    flash("Item removido do estoque ativo.", "success")
    return redirect(url_for("inventory"))


@app.route("/estoque/<int:item_id>/movimento", methods=["GET", "POST"])
@login_required
@permission_required("can_manage_inventory")
def inventory_movement(item_id: int):
    db = get_db()
    item = db.execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
    if not item:
        abort(404)
    if request.method == "POST":
        movement_type = request.form.get("movement_type", "entrada").lower()
        qty = int(request.form.get("quantity") or 0)
        if qty <= 0:
            flash("Quantidade deve ser maior que zero.", "danger")
            return redirect(request.referrer)
        current = int(item["quantity"] or 0)
        if movement_type == "saida" and qty > current:
            flash("Saída maior que o saldo disponível.", "danger")
            return redirect(request.referrer)
        if movement_type == "entrada":
            new_qty = current + qty
        elif movement_type == "saida":
            new_qty = current - qty
        elif movement_type == "ajuste":
            new_qty = qty
        else:
            flash("Tipo de movimento inválido.", "danger")
            return redirect(request.referrer)
        db.execute("UPDATE inventory SET quantity = ?, updated_at = ? WHERE id = ?", (new_qty, now(), item_id))
        db.execute(
            """
            INSERT INTO inventory_movements (item_id, movement_type, quantity, reference, notes, performed_by, equipment_id,
            ticket, chamado_technician, target_model, target_brand, target_serial, target_patrimony)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (item_id, movement_type, qty, request.form.get("reference", ""), request.form.get("notes", ""), current_user()["name"],
             request.form.get("equipment_id") or None, request.form.get("ticket", ""), request.form.get("chamado_technician", ""),
             request.form.get("target_model", ""), request.form.get("target_brand", ""), request.form.get("target_serial", ""), request.form.get("target_patrimony", "")),
        )
        db.commit()
        log_action("ESTOQUE_MOVIMENTO", f"{movement_type} {qty} item {item_id}; saldo {current} -> {new_qty}", item_id)
        create_mirror()
        flash(f"Movimento registrado. Novo saldo: {new_qty} {item['unit'] or 'un'}.", "success")
        return redirect(url_for("inventory_view", item_id=item_id))
    equipments_rows = db.execute("SELECT id, type, brand, model, patrimony, serial FROM equipments ORDER BY id DESC LIMIT 300").fetchall()
    default_type = request.args.get("tipo", "entrada")
    return render_template("inventory_movement.html", item=item, equipments=equipments_rows, default_type=default_type)


@app.route("/estoque/movimentos")
@login_required
def inventory_movements():
    db = get_db()
    movement_type = request.args.get("tipo", "todos").lower()
    q = request.args.get("q", "").strip()
    params: List[Any] = []
    where = "WHERE 1=1"
    if movement_type in {"entrada", "saida", "ajuste"}:
        where += " AND lower(m.movement_type) = ?"
        params.append(movement_type)
    if q:
        where += " AND (i.item_code LIKE ? OR i.name LIKE ? OR m.reference LIKE ? OR m.ticket LIKE ? OR m.target_serial LIKE ? OR m.target_patrimony LIKE ?)"
        params.extend([f"%{q}%"] * 6)
    rows = db.execute(
        f"""
        SELECT m.*, i.item_code, i.name, i.unit FROM inventory_movements m
        JOIN inventory i ON i.id = m.item_id
        {where}
        ORDER BY m.performed_at DESC, m.id DESC LIMIT 1000
        """,
        params,
    ).fetchall()
    log_action("VIEW_INVENTORY_MOVEMENTS", f"{movement_type}: {len(rows)} movimentos")
    return render_template("inventory_movements.html", rows=rows, movement_type=movement_type, q=q)


@app.route("/estoque/entradas")
@login_required
def inventory_instock():
    return redirect(url_for("inventory_movements", tipo="entrada"))


@app.route("/estoque/saidas")
@login_required
def inventory_outstock():
    return redirect(url_for("inventory_movements", tipo="saida"))


@app.route("/estoque/movimentos.csv")
@login_required
def inventory_movements_csv():
    rows = get_db().execute(
        """
        SELECT m.*, i.item_code, i.name FROM inventory_movements m JOIN inventory i ON i.id = m.item_id
        ORDER BY m.performed_at DESC
        """
    ).fetchall()
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Data", "Tipo", "Código", "Item", "Qtd", "Referência", "Chamado", "Técnico", "Modelo alvo", "Marca alvo", "Serial alvo", "Patrimônio alvo", "Notas"])
    for r in rows:
        writer.writerow([r["performed_at"], r["movement_type"], r["item_code"], r["name"], r["quantity"], r["reference"], r["ticket"], r["performed_by"], r["target_model"], r["target_brand"], r["target_serial"], r["target_patrimony"], r["notes"]])
    log_action("EXPORT_INVENTORY_MOVEMENTS_CSV", f"{len(rows)} movimentos")
    return Response(output.getvalue().encode("utf-8-sig"), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=movimentos_estoque.csv"})


@app.route("/estoque/saidas.csv")
@login_required
def inventory_outstock_csv():
    rows = get_db().execute(
        """
        SELECT m.*, i.item_code, i.name FROM inventory_movements m JOIN inventory i ON i.id = m.item_id
        WHERE lower(m.movement_type)='saida' ORDER BY m.performed_at DESC
        """
    ).fetchall()
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Data", "Código", "Item", "Qtd", "Referência", "Chamado", "Técnico", "Modelo alvo", "Marca alvo", "Serial alvo", "Patrimônio alvo", "Notas"])
    for r in rows:
        writer.writerow([r["performed_at"], r["item_code"], r["name"], r["quantity"], r["reference"], r["ticket"], r["performed_by"], r["target_model"], r["target_brand"], r["target_serial"], r["target_patrimony"], r["notes"]])
    log_action("EXPORT_OUTSTOCK_CSV", f"{len(rows)} saídas")
    return Response(output.getvalue().encode("utf-8-sig"), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=saidas_estoque.csv"})


@app.route("/estoque.csv")
@login_required
def inventory_csv():
    rows = get_db().execute("SELECT * FROM inventory WHERE active = 1 ORDER BY name").fetchall()
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Código", "Nome", "Descrição", "Categoria", "Qtd", "Qtd mínima", "Unidade", "Local", "Fornecedor", "Custo", "Origem ID", "Origem tipo", "Origem marca", "Origem modelo", "Origem serial", "Origem patrimônio"])
    for r in rows:
        writer.writerow([r["item_code"], r["name"], r["description"], r["category"], r["quantity"], r["min_quantity"], r["unit"], r["location"], r["supplier"], r["cost"], r["origin_equipment_id"], r["origin_equipment_type"], r["origin_brand"], r["origin_model"], r["origin_serial"], r["origin_patrimony"]])
    log_action("EXPORT_INVENTORY_CSV", f"{len(rows)} itens")
    return Response(output.getvalue().encode("utf-8-sig"), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=estoque.csv"})


@app.route("/estoque.xlsx")
@login_required
def inventory_excel():
    if not OPENPYXL_AVAILABLE:
        flash("openpyxl não instalado.", "danger")
        return redirect(url_for("inventory"))
    rows = get_db().execute("SELECT * FROM inventory WHERE active = 1 ORDER BY name").fetchall()
    wb = Workbook()
    ws = wb.active
    ws.title = "Estoque"
    headers = ["Código", "Nome", "Categoria", "Qtd", "Qtd mínima", "Unidade", "Local", "Fornecedor", "Custo", "Origem", "Criado por"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    for r in rows:
        origem = f"#{r['origin_equipment_id'] or ''} {r['origin_brand'] or ''} {r['origin_model'] or ''} {r['origin_serial'] or ''} {r['origin_patrimony'] or ''}".strip()
        ws.append([r["item_code"], r["name"], r["category"], r["quantity"], r["min_quantity"], r["unit"], r["location"], r["supplier"], r["cost"], origem, r["created_by"]])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col) + 2, 45)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    log_action("EXPORT_INVENTORY_EXCEL", f"{len(rows)} itens")
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="estoque.xlsx")


@app.route("/estoque.pdf")
@login_required
def inventory_pdf():
    if not REPORTLAB_AVAILABLE:
        flash("reportlab não instalado.", "danger")
        return redirect(url_for("inventory"))
    rows = get_db().execute("SELECT * FROM inventory WHERE active = 1 ORDER BY name").fetchall()
    filename = f"estoque_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    path = REPORT_DIR / filename
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4))
    styles = getSampleStyleSheet()
    story = [Paragraph("Relatório de Estoque", styles["Title"]), Spacer(1, 0.4 * cm)]
    data = [["Código", "Nome", "Categoria", "Qtd", "Mín.", "Un.", "Local", "Origem"]]
    for r in rows:
        origem = f"#{r['origin_equipment_id'] or ''} {r['origin_brand'] or ''} {r['origin_model'] or ''} {r['origin_serial'] or ''}".strip()
        data.append([r["item_code"], r["name"], r["category"], r["quantity"], r["min_quantity"], r["unit"], r["location"], origem])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
    story.append(table)
    doc.build(story)
    log_action("EXPORT_INVENTORY_PDF", f"{len(rows)} itens")
    return send_file(path, as_attachment=True, download_name=filename)


# -----------------------------------------------------------------------------
# Etiquetas Zebra ZPL
# -----------------------------------------------------------------------------

def zpl_text(value: Any, default: str = "N/A", max_len: int = 80) -> str:
    text = str(value if value not in (None, "") else default)
    text = re.sub(r"[\^~\r\n]", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:max_len] or default


def zpl_code_value(value: Any, default: str = "SEMCODIGO", max_len: int = 64) -> str:
    text = str(value if value not in (None, "") else default)
    text = re.sub(r"[^A-Za-z0-9_.\-]", "_", text)
    return text[:max_len] or default


def equipment_zpl(e: sqlite3.Row, orientation: str = "portrait") -> str:
    date = datetime.now().strftime("%d/%m/%Y")
    if orientation == "landscape":
        return f"""^XA
^MMT
^PW1200
^LL800
^LS0
^FO50,50^A0N,30,30^FDEQUIPAMENTO DESCARTADO^FS
^FO50,100^A0N,25,25^FDTipo: {zpl_text(e['type'])}^FS
^FO300,100^A0N,25,25^FDMarca: {zpl_text(e['brand'])}^FS
^FO50,150^A0N,25,25^FDPatrimônio: {zpl_text(e['patrimony'])}^FS
^FO300,150^A0N,25,25^FDLocal: {zpl_text(e['location'])}^FS
^FO50,200^A0N,25,25^FDNº Série: {zpl_text(e['serial'])}^FS
^FO300,200^A0N,25,25^FDData: {date}^FS
^FO50,250^A0N,25,25^FDTécnico: {zpl_text(e['created_by'])}^FS
^FO50,350^BQN,2,5^FDMM,A{zpl_code_value(e['id'])}^FS
^FO400,350^BCN,80,Y,N,N^FD{zpl_code_value(e['patrimony'] or e['serial'])}^FS
^XZ"""
    return f"""^XA
^MMT
^PW799
^LL1200
^LS0
^FO50,80^A0N,40,40^FDEQUIPAMENTO DESCARTADO^FS
^FO50,140^A0N,30,30^FDTipo: {zpl_text(e['type'])}^FS
^FO50,190^A0N,30,30^FDMarca: {zpl_text(e['brand'])}^FS
^FO50,240^A0N,30,30^FDPatrimônio: {zpl_text(e['patrimony'])}^FS
^FO50,290^A0N,30,30^FDLocal: {zpl_text(e['location'])}^FS
^FO50,340^A0N,30,30^FDNº Série: {zpl_text(e['serial'])}^FS
^FO50,420^A0N,28,28^FDData: {date}^FS
^FO50,470^A0N,28,28^FDTécnico: {zpl_text(e['created_by'])}^FS
^FO50,600^BQN,2,5^FDMM,A{zpl_code_value(e['id'])}^FS
^FO50,750^BCN,100,Y,N,N^FD{zpl_code_value(e['patrimony'] or e['serial'])}^FS
^XZ"""


def inventory_zpl(item: sqlite3.Row, orientation: str = "portrait") -> str:
    date = datetime.now().strftime("%d/%m/%Y")
    tech = current_user()["name"] if current_user() else "N/A"
    if orientation == "landscape":
        return f"""^XA
^MMT
^PW1200
^LL800
^LS0
^FO50,50^A0N,30,30^FDEQUIPAMENTO REAPROVEITADO^FS
^FO50,100^A0N,25,25^FDNOME: {zpl_text(item['name'])}^FS
^FO50,150^A0N,25,25^FDCÓDIGO: {zpl_code_value(item['item_code'])}^FS
^FO400,100^A0N,25,25^FDCATEGORIA: {zpl_text(item['category'])}^FS
^FO400,150^A0N,25,25^FDData: {date}^FS
^FO50,250^BQN,2,8^FDMM,{zpl_code_value(item['item_code'])}^FS
^FO450,250^BCN,80,Y,N,N^FD{zpl_code_value(item['item_code'])}^FS
^FO50,350^A0N,25,25^FDTécnico: {zpl_text(tech)}^FS
^XZ"""
    return f"""^XA
^MMT
^PW799
^LL1200
^LS0
^FO50,80^A0N,40,40^FDEQUIPAMENTO REAPROVEITADO^FS
^FO50,140^A0N,30,30^FDNOME: {zpl_text(item['name'])}^FS
^FO50,190^A0N,30,30^FDCÓDIGO: {zpl_code_value(item['item_code'])}^FS
^FO50,240^A0N,30,30^FDCATEGORIA: {zpl_text(item['category'])}^FS
^FO50,350^BQN,2,8^FDMM,{zpl_code_value(item['item_code'])}^FS
^FO50,550^A0N,28,28^FDData: {date}^FS
^FO50,600^A0N,28,28^FDTécnico: {zpl_text(tech)}^FS
^FO50,750^BCN,100,Y,N,N^FD{zpl_code_value(item['item_code'])}^FS
^XZ"""


def save_zpl(zpl: str, prefix: str, identifier: str) -> Path:
    path = ZPL_DIR / f"{prefix}_{sanitize_filename(identifier)}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zpl"
    path.write_text(zpl, encoding="utf-8")
    return path


def send_zpl_tcpip(zpl: str) -> bool:
    ip = get_config("printer_ip", "").strip()
    port = int(get_config("printer_port", "9100") or 9100)
    if not ip:
        return False
    try:
        with socket.create_connection((ip, port), timeout=8) as sock:
            sock.sendall(zpl.encode("utf-8"))
        return True
    except OSError:
        return False


def generate_equipment_zpl_file(equipment_id: int) -> Path:
    e = get_db().execute("SELECT * FROM equipments WHERE id = ?", (equipment_id,)).fetchone()
    if not e:
        abort(404)
    zpl = equipment_zpl(e, request.args.get("orientation", "portrait") if request else "portrait")
    path = save_zpl(zpl, "equipment", str(equipment_id))
    if get_config("auto_print_enabled", "0") == "1":
        send_zpl_tcpip(zpl)
    log_action("ZPL_EQUIPAMENTO", path.name, equipment_id)
    return path


@app.route("/etiquetas/equipamento/<int:equipment_id>")
@login_required
def label_equipment(equipment_id: int):
    path = generate_equipment_zpl_file(equipment_id)
    return send_file(path, as_attachment=True, download_name=path.name)


@app.route("/etiquetas/estoque/<int:item_id>")
@login_required
def label_inventory(item_id: int):
    item = get_db().execute("SELECT * FROM inventory WHERE id = ?", (item_id,)).fetchone()
    if not item:
        abort(404)
    zpl = inventory_zpl(item, request.args.get("orientation", "portrait"))
    path = save_zpl(zpl, "inventory", item["item_code"])
    if get_config("auto_print_enabled", "0") == "1":
        send_zpl_tcpip(zpl)
    log_action("ZPL_ESTOQUE", path.name, item_id)
    return send_file(path, as_attachment=True, download_name=path.name)


# -----------------------------------------------------------------------------
# Backup, importação ZIP, merge, validação, reparo
# -----------------------------------------------------------------------------

@app.route("/backup")
@login_required
def backup_page():
    backups = sorted(BACKUP_DIR.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]
    config = {
        "backup_drive_folder_url": drive_backup_folder_url(),
        "backup_drive_folder_id": drive_backup_folder_id(),
        "backup_auto_enabled": get_config("backup_auto_enabled", "1"),
        "backup_idle_minutes": get_config("backup_idle_minutes", "10"),
        "last_drive_backup_at": get_config("last_drive_backup_at", ""),
        "last_drive_backup_db_hash": get_config("last_drive_backup_db_hash", ""),
    }
    return render_template("backup.html", backups=backups, config=config, drive_available=GOOGLE_DRIVE_AVAILABLE)


@app.route("/backup/criar", methods=["POST"])
@login_required
def backup_create():
    db = get_db()
    db.commit()
    create_mirror()
    path, db_hash = build_backup_zip()
    log_action("BACKUP_CRIADO", f"{path.name} [{db_hash[:12]}]")
    return send_file(path, as_attachment=True, download_name=path.name)


@app.route("/backup/drive/criar", methods=["POST"])
@login_required
def backup_drive_create():
    result = drive_backup_now(force=request.form.get("force") == "1")
    if request.headers.get("X-Requested-With") == "fetch" or request.accept_mimetypes.best == "application/json":
        return jsonify(result)
    if result.get("status") in {"uploaded", "updated", "skipped"}:
        flash(f"Backup no Drive: {result.get('status')}.", "success")
    else:
        flash(f"Backup no Drive falhou: {result.get('message') or result.get('status')}", "danger")
    log_action("BACKUP_DRIVE_CRIADO", json.dumps(result, ensure_ascii=False))
    return redirect(url_for("backup_page"))


@app.route("/backup/drive/restaurar", methods=["POST"])
@login_required
@permission_required("can_manage_inventory")
def backup_drive_restore():
    result = restore_backup_from_drive()
    if request.headers.get("X-Requested-With") == "fetch" or request.accept_mimetypes.best == "application/json":
        return jsonify(result)
    if result.get("status") == "restored":
        flash("Backup do Drive restaurado com merge seguro.", "success")
    else:
        flash(f"Falha ao restaurar do Drive: {result.get('message')}", "danger")
    log_action("BACKUP_DRIVE_RESTAURADO", json.dumps(result, ensure_ascii=False))
    return redirect(url_for("backup_page"))


@app.route("/backup/auto", methods=["POST"])
@login_required
def backup_auto():
    if get_config("backup_auto_enabled", "1") != "1":
        return jsonify({"status": "disabled"})
    result = drive_backup_now(force=False)
    log_action("BACKUP_AUTO_DRIVE", json.dumps(result, ensure_ascii=False))
    return jsonify(result)



def validate_zip_backup(path: Path) -> Tuple[bool, str, Optional[Path]]:
    try:
        with tempfile.TemporaryDirectory() as td:
            temp = Path(td)
            with zipfile.ZipFile(path, "r") as zf:
                safe_extract_zip(zf, temp)
            candidates = list(temp.rglob("descarte.sqlite3")) + list(temp.rglob("equipments.db")) + list(temp.rglob("equipaments.db"))
            if not candidates:
                return False, "Banco de dados não encontrado no ZIP.", None
            db_candidate = candidates[0]
            conn = sqlite3.connect(f"file:{db_candidate}?mode=ro", uri=True)
            check = conn.execute("PRAGMA integrity_check").fetchone()[0]
            conn.close()
            if check != "ok":
                return False, f"Integridade inválida: {check}", None
            return True, "ZIP válido.", db_candidate
    except Exception as exc:
        return False, str(exc), None


@app.route("/backup/validar", methods=["POST"])
@login_required
def backup_validate():
    file = request.files.get("backup")
    if not file:
        flash("Selecione um ZIP.", "danger")
        return redirect(url_for("backup_page"))
    temp = BACKUP_DIR / f"validate_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{secure_filename(file.filename)}"
    file.save(temp)
    ok, msg, _ = validate_zip_backup(temp)
    temp.unlink(missing_ok=True)
    flash(msg, "success" if ok else "danger")
    log_action("BACKUP_VALIDADO", msg)
    return redirect(url_for("backup_page"))


@app.route("/backup/importar", methods=["POST"])
@login_required
@permission_required("can_manage_inventory")
def backup_import_merge():
    file = request.files.get("backup")
    strategy = request.form.get("strategy", "new_only")
    if not file:
        flash("Selecione um ZIP.", "danger")
        return redirect(url_for("backup_page"))
    upload_path = BACKUP_DIR / f"import_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{secure_filename(file.filename)}"
    file.save(upload_path)
    try:
        result = import_zip_merge(upload_path, strategy)
        flash(f"Importação concluída: {result}", "success")
        log_action("BACKUP_IMPORTADO", json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        flash(f"Falha na importação: {exc}", "danger")
        log_action("BACKUP_IMPORT_ERROR", str(exc))
    return redirect(url_for("backup_page"))


def import_zip_merge(zip_path: Path, strategy: str = "new_only") -> Dict[str, Any]:
    result = {"total": 0, "adicionados": 0, "atualizados": 0, "ignorados": 0, "erros": []}
    pre = BACKUP_DIR / f"pre_merge_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sqlite3"
    shutil.copy2(DB_PATH, pre)
    try:
        with tempfile.TemporaryDirectory() as td:
            temp = Path(td)
            with zipfile.ZipFile(zip_path, "r") as zf:
                safe_extract_zip(zf, temp)
            candidates = list(temp.rglob("descarte.sqlite3")) + list(temp.rglob("equipments.db")) + list(temp.rglob("equipaments.db"))
            if not candidates:
                raise ValueError("Banco de backup não encontrado")
            src = candidates[0]
            src_conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
            src_conn.row_factory = sqlite3.Row
            rows = src_conn.execute("SELECT * FROM equipments").fetchall()
            result["total"] = len(rows)
            db = get_db()
            db.execute("BEGIN")
            equipment_map: Dict[int, int] = {}
            for r in rows:
                rd = dict(r)
                src_id = int(rd.get("id") or 0)
                patr = (rd.get("patrimony") or rd.get("patrimonio") or "").strip()
                serial = (rd.get("serial") or rd.get("serial_number") or rd.get("numero_serie") or "").strip()
                existing = None
                if patr or serial:
                    existing = db.execute("SELECT id FROM equipments WHERE (patrimony = ? AND ? <> '') OR (serial = ? AND ? <> '') LIMIT 1", (patr, patr, serial, serial)).fetchone()
                payload = {
                    "type": rd.get("type") or rd.get("tipo") or "Outro",
                    "brand": rd.get("brand") or rd.get("marca") or "",
                    "model": rd.get("model") or rd.get("modelo") or "",
                    "patrimony": patr,
                    "serial": serial,
                    "reused": int(bool(rd.get("reused") or rd.get("reaproveitado"))),
                    "ticket": rd.get("ticket") or rd.get("service_ticket") or rd.get("chamado") or "",
                    "assessment": rd.get("assessment") or rd.get("technical_assessment") or "",
                    "photos": rd.get("photos") or rd.get("photo_path") or "",
                    "notes": rd.get("notes") or rd.get("observacoes") or "",
                    "notes_visible": int(bool(rd.get("notes_visible"))),
                    "location": rd.get("location") or rd.get("local") or "",
                    "created_by": rd.get("created_by") or rd.get("technician") or "importado",
                    "status": rd.get("status") or "Descartado",
                }
                if existing:
                    target_id = int(existing["id"])
                    if strategy in {"overwrite", "smart", "merge"}:
                        db.execute("UPDATE equipments SET type=?, brand=?, model=?, patrimony=?, serial=?, reused=?, ticket=?, assessment=?, photos=?, notes=?, notes_visible=?, location=?, created_by=?, status=?, updated_at=? WHERE id=?",
                                   (payload["type"], payload["brand"], payload["model"], payload["patrimony"], payload["serial"], payload["reused"], payload["ticket"], payload["assessment"], payload["photos"], payload["notes"], payload["notes_visible"], payload["location"], payload["created_by"], payload["status"], now(), target_id))
                        result["atualizados"] += 1
                    else:
                        result["ignorados"] += 1
                else:
                    cur = db.execute("INSERT INTO equipments (type, brand, model, patrimony, serial, reused, ticket, assessment, photos, notes, notes_visible, location, created_by, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                               (payload["type"], payload["brand"], payload["model"], payload["patrimony"], payload["serial"], payload["reused"], payload["ticket"], payload["assessment"], payload["photos"], payload["notes"], payload["notes_visible"], payload["location"], payload["created_by"], payload["status"]))
                    target_id = int(cur.lastrowid)
                    result["adicionados"] += 1
                if src_id:
                    equipment_map[src_id] = target_id
            merge_backup_aux_tables(src_conn, db, equipment_map, strategy, result)
            db.commit()
            src_conn.close()
            # Copia mídias conhecidas preservando estrutura.
            for folder_name in ["uploads", "FOTOS", "ASSINATURAS", "TEMPLATES", "ETIQUETAS_AUTO", "LAUDOS_GOOGLE_DRIVE", "REPORTS"]:
                for folder in temp.rglob(folder_name):
                    if folder.is_dir():
                        for file in folder.rglob("*"):
                            if file.is_file():
                                rel = file.relative_to(folder)
                                dest = (BASE_DIR / folder_name / rel) if folder_name in {"uploads", "TEMPLATES", "ETIQUETAS_AUTO", "LAUDOS_GOOGLE_DRIVE", "REPORTS"} else (UPLOAD_DIR / folder_name.lower() / rel)
                                dest.parent.mkdir(parents=True, exist_ok=True)
                                if not dest.exists():
                                    shutil.copy2(file, dest)
            create_mirror()
            return result
    except Exception:
        shutil.copy2(pre, DB_PATH)
        raise


@app.route("/sistema/verificacao")
@login_required
@permission_required("can_view_audit")
def data_verification():
    db = get_db()
    checks = []
    checks.append(("Equipamentos cadastrados", db.execute("SELECT COUNT(*) FROM equipments").fetchone()[0]))
    checks.append(("Itens ativos no estoque", db.execute("SELECT COUNT(*) FROM inventory WHERE active=1").fetchone()[0]))
    checks.append(("Itens abaixo do mínimo", db.execute("SELECT COUNT(*) FROM inventory WHERE active=1 AND quantity <= min_quantity").fetchone()[0]))
    checks.append(("Laudos gerados", db.execute("SELECT COUNT(*) FROM generated_laudos").fetchone()[0]))
    checks.append(("Hashes duplicados em laudos", db.execute("SELECT COUNT(*) FROM (SELECT sha256 FROM generated_laudos GROUP BY sha256 HAVING COUNT(*) > 1)").fetchone()[0]))
    eq_dups = db.execute("SELECT patrimony, COUNT(*) c FROM equipments WHERE patrimony <> '' GROUP BY patrimony HAVING c > 1").fetchall()
    serial_dups = db.execute("SELECT serial, COUNT(*) c FROM equipments WHERE serial <> '' GROUP BY serial HAVING c > 1").fetchall()
    log_action("DATA_VERIFICATION", "Verificação executada")
    return render_template("verification.html", checks=checks, eq_dups=eq_dups, serial_dups=serial_dups)


@app.route("/sistema/reparar", methods=["POST"])
@login_required
@permission_required("can_view_audit")
def system_repair():
    init_db()
    get_db().execute("VACUUM")
    create_mirror()
    log_action("SYSTEM_REPAIR", "Reparo executado")
    flash("Reparo executado: schema, pastas, índices, VACUUM e espelho atualizados.", "success")
    return redirect(url_for("data_verification"))


# -----------------------------------------------------------------------------
# Técnicos / usuários / permissões / assinatura obrigatória
# -----------------------------------------------------------------------------

@app.route("/usuarios")
@login_required
@permission_required("can_manage_technicians")
def users():
    rows = get_db().execute("SELECT * FROM technicians ORDER BY protected DESC, name").fetchall()
    return render_template("users.html", rows=rows)


@app.route("/usuarios/novo", methods=["GET", "POST"])
@login_required
@permission_required("can_manage_technicians")
def user_new():
    if request.method == "POST":
        return save_user_from_request(None)
    return render_template("user_form.html", user=None)


def save_user_from_request(user_id: Optional[int]) -> Response:
    db = get_db()
    old = db.execute("SELECT * FROM technicians WHERE id = ?", (user_id,)).fetchone() if user_id else None
    if old and old["protected"]:
        flash("O usuário mestre protegido não pode ser alterado.", "danger")
        return redirect(url_for("users"))
    username = request.form.get("username", "").strip()
    name = request.form.get("name", "").strip()
    password = request.form.get("password", "")
    if not username or not name:
        flash("Login e nome são obrigatórios.", "danger")
        return redirect(request.referrer or url_for("users"))
    if username == OWNER_USERNAME:
        flash("Este login é reservado e não pode ser usado.", "danger")
        return redirect(request.referrer or url_for("users"))
    sig_files = save_uploaded_files([request.files.get("signature")], SIGNATURE_DIR, ALLOWED_IMAGE_EXTENSIONS, "assinatura")
    signature_path = sig_files[0] if sig_files else (old["signature_path"] if old else "")
    if not signature_path and not is_owner():
        flash("A assinatura do usuário é obrigatória para este cadastro.", "danger")
        return redirect(request.referrer or url_for("users"))
    flags = {k: bool_from_form(k) for k in ["can_register", "can_edit", "can_delete", "can_generate_reports", "can_manage_inventory", "can_manage_technicians", "can_view_audit", "active"]}
    flags["is_admin"] = 0
    try:
        if user_id:
            if password:
                db.execute(
                    """
                    UPDATE technicians SET username=?, name=?, password_hash=?, phone=?, email=?, signature_path=?, is_admin=?,
                    can_register=?, can_edit=?, can_delete=?, can_generate_reports=?, can_manage_inventory=?, can_manage_technicians=?, can_view_audit=?, active=?, updated_at=? WHERE id=?
                    """,
                    (username, name, generate_password_hash(password), request.form.get("phone", ""), request.form.get("email", ""), signature_path, flags["is_admin"], flags["can_register"], flags["can_edit"], flags["can_delete"], flags["can_generate_reports"], flags["can_manage_inventory"], flags["can_manage_technicians"], flags["can_view_audit"], flags["active"], now(), user_id),
                )
            else:
                db.execute(
                    """
                    UPDATE technicians SET username=?, name=?, phone=?, email=?, signature_path=?, is_admin=?,
                    can_register=?, can_edit=?, can_delete=?, can_generate_reports=?, can_manage_inventory=?, can_manage_technicians=?, can_view_audit=?, active=?, updated_at=? WHERE id=?
                    """,
                    (username, name, request.form.get("phone", ""), request.form.get("email", ""), signature_path, flags["is_admin"], flags["can_register"], flags["can_edit"], flags["can_delete"], flags["can_generate_reports"], flags["can_manage_inventory"], flags["can_manage_technicians"], flags["can_view_audit"], flags["active"], now(), user_id),
                )
            log_action("USUARIO_EDITADO", name, user_id)
        else:
            if not password:
                flash("Senha é obrigatória para novo usuário.", "danger")
                return redirect(request.referrer or url_for("users"))
            cur = db.execute(
                """
                INSERT INTO technicians (username, name, password_hash, phone, email, signature_path, is_admin,
                can_register, can_edit, can_delete, can_generate_reports, can_manage_inventory, can_manage_technicians, can_view_audit, active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (username, name, generate_password_hash(password), request.form.get("phone", ""), request.form.get("email", ""), signature_path, flags["is_admin"], flags["can_register"], flags["can_edit"], flags["can_delete"], flags["can_generate_reports"], flags["can_manage_inventory"], flags["can_manage_technicians"], flags["can_view_audit"], flags["active"]),
            )
            user_id = cur.lastrowid
            log_action("USUARIO_CADASTRADO", name, user_id)
        db.commit()
        flash("Usuário salvo.", "success")
    except sqlite3.IntegrityError:
        flash("Login ou nome já cadastrado.", "danger")
    return redirect(url_for("users"))


@app.route("/usuarios/<int:user_id>/editar", methods=["GET", "POST"])
@login_required
@permission_required("can_manage_technicians")
def user_edit(user_id: int):
    user = get_db().execute("SELECT * FROM technicians WHERE id = ?", (user_id,)).fetchone()
    if not user:
        abort(404)
    if user["protected"]:
        flash("O usuário mestre protegido não pode ser editado.", "warning")
        return redirect(url_for("users"))
    if request.method == "POST":
        return save_user_from_request(user_id)
    return render_template("user_form.html", user=user)



# -----------------------------------------------------------------------------
# Modelos de laudo Word
# -----------------------------------------------------------------------------

@app.route("/modelos-laudo", methods=["GET", "POST"])
@login_required
@permission_required("can_generate_reports")
def laudo_templates():
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    if request.method == "POST":
        action = request.form.get("action", "upload")
        if action == "upload":
            file = request.files.get("template")
            if not file or not file.filename:
                flash("Selecione um arquivo .docx.", "danger")
                return redirect(url_for("laudo_templates"))
            if Path(file.filename).suffix.lower() != ".docx":
                flash("O modelo precisa ser um documento Word .docx.", "danger")
                return redirect(url_for("laudo_templates"))
            safe = sanitize_filename(Path(file.filename).stem, "modelo_laudo")
            dest = TEMPLATES_DIR / f"{safe}.docx"
            # Evita sobrescrever sem controle: se existir, versiona.
            if dest.exists():
                dest = TEMPLATES_DIR / f"{safe}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
            file.save(dest)
            set_config("laudo_template_path", str(dest.relative_to(BASE_DIR)))
            flash("Modelo Word de laudo importado e selecionado.", "success")
            log_action("TEMPLATE_LAUDO_UPLOAD", dest.name)
        elif action == "select":
            name = request.form.get("template_name", "")
            candidate = (TEMPLATES_DIR / name).resolve()
            if TEMPLATES_DIR.resolve() == candidate.parent and candidate.exists() and candidate.suffix.lower() == ".docx":
                set_config("laudo_template_path", str(candidate.relative_to(BASE_DIR)))
                flash("Modelo selecionado.", "success")
                log_action("TEMPLATE_LAUDO_SELECT", candidate.name)
            else:
                flash("Modelo inválido.", "danger")
        elif action == "clear":
            set_config("laudo_template_path", "")
            flash("Modelo removido. O sistema usará o modelo padrão.", "success")
            log_action("TEMPLATE_LAUDO_CLEAR", "Modelo padrão")
        return redirect(url_for("laudo_templates"))
    templates = sorted(TEMPLATES_DIR.glob("*.docx"))
    active = get_config("laudo_template_path", "")
    return render_template("laudo_templates.html", templates=templates, active=active)

# -----------------------------------------------------------------------------
# Configurações: locais, tipos, sistema
# -----------------------------------------------------------------------------

@app.route("/configuracoes", methods=["GET", "POST"])
@login_required
@permission_required("can_manage_technicians")
def settings():
    if request.method == "POST":
        for key in ["organization_name", "drive_folder_url", "drive_folder_id", "backup_drive_folder_url", "backup_drive_folder_id", "backup_auto_enabled", "backup_idle_minutes", "laudo_output_dir", "laudo_template_path", "zebra_printer_name", "printer_type", "printer_ip", "printer_port", "auto_print_enabled", "sharepoint_folder_url"]:
            set_config(key, request.form.get(key, ""))
        flash("Configurações salvas.", "success")
        log_action("CONFIG_SAVED", "Configurações do sistema")
        return redirect(url_for("settings"))
    rows = get_db().execute("SELECT config_key, config_value FROM system_config ORDER BY config_key").fetchall()
    config = {r[0]: r[1] for r in rows}
    return render_template("settings.html", config=config)


@app.route("/configuracoes/locais", methods=["GET", "POST"])
@login_required
@permission_required("can_manage_technicians")
def locations():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if name:
            db.execute("INSERT OR IGNORE INTO locations (name, active) VALUES (?, 1)", (name,))
            db.commit()
            log_action("LOCAL_CADASTRADO", name)
        return redirect(url_for("locations"))
    rows = db.execute("SELECT * FROM locations ORDER BY active DESC, name").fetchall()
    return render_template("locations.html", rows=rows)


@app.route("/configuracoes/locais/<int:location_id>/remover", methods=["POST"])
@login_required
def location_delete(location_id: int):
    if not is_owner():
        log_action("LOCAL_REMOCAO_NEGADA", f"Tentativa de remover local #{location_id}", location_id)
        flash("Somente o usuário Gabriel pode remover locais de descarte.", "danger")
        return redirect(url_for("locations"))
    db = get_db()
    row = db.execute("SELECT * FROM locations WHERE id = ?", (location_id,)).fetchone()
    if not row:
        abort(404)
    in_use = db.execute("SELECT COUNT(*) FROM equipments WHERE location = ?", (row["name"],)).fetchone()[0]
    if in_use:
        db.execute("UPDATE locations SET active = 0 WHERE id = ?", (location_id,))
        flash("Local estava em uso e foi desativado para preservar o histórico dos equipamentos.", "warning")
        log_action("LOCAL_DESATIVADO", row["name"], location_id)
    else:
        db.execute("DELETE FROM locations WHERE id = ?", (location_id,))
        flash("Local removido com sucesso.", "success")
        log_action("LOCAL_REMOVIDO", row["name"], location_id)
    db.commit()
    return redirect(url_for("locations"))


@app.route("/configuracoes/tipos", methods=["GET", "POST"])
@login_required
@permission_required("can_manage_technicians")
def types():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        assessment = request.form.get("assessment", "").strip()
        if name:
            db.execute("INSERT OR IGNORE INTO custom_types (name, assessment, active) VALUES (?, ?, 1)", (name, assessment))
            db.commit()
            log_action("TIPO_CADASTRADO", name)
        return redirect(url_for("types"))
    rows = db.execute("SELECT * FROM custom_types ORDER BY active DESC, name").fetchall()
    return render_template("types.html", rows=rows)


# -----------------------------------------------------------------------------
# Garantia Dell/Lenovo - cache e registro de evidência
# -----------------------------------------------------------------------------

def detect_manufacturer(brand: str, serial: str) -> str:
    b = (brand or "").lower()
    if "dell" in b:
        return "Dell"
    if "lenovo" in b or "think" in b:
        return "Lenovo"
    # heurística leve
    if re.match(r"^[A-Z0-9]{7}$", (serial or "").upper()):
        return "Dell/Lenovo"
    return brand or "Desconhecido"


@app.route("/garantia/<int:equipment_id>", methods=["GET", "POST"])
@login_required
def warranty(equipment_id: int):
    db = get_db()
    e = db.execute("SELECT * FROM equipments WHERE id = ?", (equipment_id,)).fetchone()
    if not e:
        abort(404)
    if request.method == "POST":
        status = request.form.get("status", "")
        end_date = request.form.get("end_date", "")
        days_left = None
        if end_date:
            try:
                days_left = (datetime.strptime(end_date, "%Y-%m-%d").date() - datetime.now().date()).days
            except Exception:
                days_left = None
        evidence = {"manual": True, "status": status, "end_date": end_date, "source": "web_form"}
        evidence_path = REPORT_DIR / f"garantia_{equipment_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
        db.execute("INSERT INTO warranty_checks (equipment_id, serial, manufacturer, status, end_date, days_left, evidence_path, raw_json, checked_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (equipment_id, e["serial"], detect_manufacturer(e["brand"], e["serial"]), status, end_date, days_left, str(evidence_path.relative_to(BASE_DIR)), json.dumps(evidence, ensure_ascii=False), current_user()["name"]))
        db.execute("UPDATE equipments SET warranty_status=?, warranty_end=?, warranty_days_left=?, updated_at=? WHERE id=?", (status, end_date, days_left, now(), equipment_id))
        db.commit()
        log_action("GARANTIA_ATUALIZADA", status, equipment_id)
        flash("Garantia registrada.", "success")
        return redirect(url_for("equipment_view", equipment_id=equipment_id))
    manufacturer = detect_manufacturer(e["brand"], e["serial"])
    last = db.execute("SELECT * FROM warranty_checks WHERE equipment_id = ? ORDER BY checked_at DESC LIMIT 1", (equipment_id,)).fetchone()
    return render_template("warranty.html", equipment=e, manufacturer=manufacturer, last=last)


# -----------------------------------------------------------------------------
# Importação DOCX de laudos
# -----------------------------------------------------------------------------

@app.route("/importar-docx", methods=["GET", "POST"])
@login_required
@permission_required("can_register")
def import_docx():
    if request.method == "POST":
        if not DOCX_AVAILABLE:
            flash("python-docx não instalado.", "danger")
            return redirect(url_for("import_docx"))
        files = request.files.getlist("docx_files")
        default_location = request.form.get("default_location", "")
        behavior = request.form.get("duplicate_behavior", "ignore")
        results = {"sucesso": 0, "ignorados": 0, "falha": 0, "detalhes": []}
        for f in files:
            if not f or Path(f.filename).suffix.lower() != ".docx":
                continue
            local = DOCX_IMPORT_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{secure_filename(f.filename)}"
            f.save(local)
            try:
                data, images = parse_laudo_docx(local)
                if not data.get("location"):
                    data["location"] = default_location
                if not data.get("created_by"):
                    data["created_by"] = current_user()["name"]
                db = get_db()
                dup = None
                if data.get("patrimony") or data.get("serial"):
                    dup = db.execute("SELECT id FROM equipments WHERE (patrimony=? AND ? <> '') OR (serial=? AND ? <> '') LIMIT 1", (data.get("patrimony"), data.get("patrimony"), data.get("serial"), data.get("serial"))).fetchone()
                if dup and behavior == "ignore":
                    results["ignorados"] += 1
                    results["detalhes"].append(f"{f.filename}: duplicado ignorado")
                    continue
                if dup and behavior == "overwrite":
                    db.execute("DELETE FROM equipments WHERE id = ?", (dup["id"],))
                photo_paths: List[str] = []
                if images:
                    identifier = data.get("patrimony") or data.get("serial") or local.stem
                    pdir = PHOTO_DIR / sanitize_filename(data.get("type") or "Importado") / sanitize_filename(identifier)
                    pdir.mkdir(parents=True, exist_ok=True)
                    for idx, img in enumerate(images):
                        src = Path(img)
                        if src.exists():
                            dest = pdir / f"foto_{idx + 1}{src.suffix}"
                            shutil.copy2(src, dest)
                            photo_paths.append(str(dest.relative_to(BASE_DIR)))
                cur = db.execute("INSERT INTO equipments (type, brand, model, patrimony, serial, reused, ticket, assessment, photos, notes, notes_visible, location, created_by, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Descartado')",
                                 (data.get("type") or "Outro", data.get("brand") or "", data.get("model") or "", data.get("patrimony") or "", data.get("serial") or "", int(bool(data.get("reused"))), data.get("ticket") or "", data.get("assessment") or "", ";".join(photo_paths), data.get("notes") or "", int(bool(data.get("notes_visible"))), data.get("location") or "", data.get("created_by") or current_user()["name"]))
                db.commit()
                log_action("IMPORTACAO_LAUDO_DOCX", f.filename, cur.lastrowid)
                results["sucesso"] += 1
                results["detalhes"].append(f"{f.filename}: importado")
            except Exception as exc:
                results["falha"] += 1
                results["detalhes"].append(f"{f.filename}: erro {exc}")
        create_mirror()
        return render_template("import_docx.html", results=results, lists=load_form_lists())
    return render_template("import_docx.html", results=None, lists=load_form_lists())


def parse_laudo_docx(path: Path) -> Tuple[Dict[str, Any], List[str]]:
    doc = Document(str(path))
    data: Dict[str, Any] = {"type": "", "brand": "", "model": "", "patrimony": "", "serial": "", "reused": False, "ticket": "", "assessment": "", "notes": "", "notes_visible": False, "location": "", "created_by": ""}
    label_map = {
        "Equipamento:": "type", "Marca:": "brand", "Modelo:": "model", "Patrimônio:": "patrimony", "Patrimonio:": "patrimony",
        "N/S:": "serial", "Nº Série:": "serial", "Numero Serie:": "serial", "Local:": "location", "Chamado:": "ticket",
        "Avaliação Técnica:": "assessment", "Avaliacao Tecnica:": "assessment", "Reaproveitado:": "reused", "Técnico:": "created_by", "Tecnico:": "created_by", "Notas:": "notes",
    }
    def parse_text(text: str) -> None:
        for label, key in label_map.items():
            if label.lower() in text.lower():
                parts = re.split(re.escape(label), text, flags=re.I, maxsplit=1)
                if len(parts) > 1 and parts[1].strip().lstrip(":").strip():
                    data[key] = parts[1].strip().lstrip(":").strip()
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            for i, text in enumerate(cells):
                for label, key in label_map.items():
                    if label.lower() in text.lower():
                        after = text.split(":", 1)[1].strip() if ":" in text and text.split(":", 1)[1].strip() else ""
                        data[key] = after or (cells[i + 1].strip() if i + 1 < len(cells) else data[key])
    for para in doc.paragraphs:
        parse_text(para.text.strip())
    if isinstance(data["reused"], str):
        data["reused"] = data["reused"].lower() in ("sim", "s", "true", "1", "x")
    images = extract_images_from_docx(path)
    return data, images


def extract_images_from_docx(path: Path) -> List[str]:
    temp_dir = Path(tempfile.mkdtemp(prefix="docx_images_"))
    images: List[str] = []
    try:
        with zipfile.ZipFile(path, "r") as z:
            for item in z.namelist():
                if item.startswith("word/media/") and Path(item).suffix.lower() in ALLOWED_IMAGE_EXTENSIONS:
                    dest = temp_dir / f"img_{len(images) + 1}{Path(item).suffix}"
                    dest.write_bytes(z.read(item))
                    images.append(str(dest))
    except Exception:
        pass
    return images


# -----------------------------------------------------------------------------
# Comodato / SharePoint cache
# -----------------------------------------------------------------------------

def extract_pdf_text(path: Path) -> str:
    if not PYPDF_AVAILABLE:
        return ""
    text_parts = []
    reader = PdfReader(str(path))
    for page in reader.pages:
        try:
            text_parts.append(page.extract_text() or "")
        except Exception:
            pass
    return "\n".join(text_parts)


def parse_comodato_fields(text: str) -> Dict[str, str]:
    def clean(v: str) -> str:
        return re.sub(r"\s+", " ", v or "").strip()[:300]
    patterns = {
        "comodatario": r"(?:Comodat[aá]rio|Nome)\s*:?\s*(.+)",
        "cpf": r"CPF\s*:?\s*([0-9.\-]+)",
        "rg": r"RG\s*:?\s*([0-9.\-A-Za-z]+)",
        "setor": r"Setor\s*:?\s*(.+)",
        "classe_ativo": r"Classe\s*(?:do)?\s*Ativo\s*:?\s*(.+)",
        "patrimonio": r"Patrim[oô]nio\s*:?\s*([A-Za-z0-9_.\-]+)",
        "numero_serie": r"(?:N[úu]mero\s*de\s*S[ée]rie|N/S|Serial)\s*:?\s*([A-Za-z0-9_.\-]+)",
        "chamado": r"Chamado\s*:?\s*([A-Za-z0-9_.\-]+)",
        "marca_modelo": r"(?:Marca\s*/\s*Modelo|Modelo)\s*:?\s*(.+)",
    }
    result = {k: "" for k in patterns}
    for k, pat in patterns.items():
        m = re.search(pat, text, re.I)
        if m:
            result[k] = clean(m.group(1).split("\n")[0])
    return result


@app.route("/comodato", methods=["GET", "POST"])
@login_required
def comodato():
    db = get_db()
    result_rows = []
    if request.method == "POST":
        action = request.form.get("action")
        if action == "upload":
            files = request.files.getlist("pdfs")
            imported = 0
            for f in files:
                if not f or Path(f.filename).suffix.lower() != ".pdf":
                    continue
                dest = CACHE_COMODATO_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{secure_filename(f.filename)}"
                f.save(dest)
                text = extract_pdf_text(dest)
                fields = parse_comodato_fields(text)
                h = sha256_file(dest)
                db.execute("INSERT OR REPLACE INTO comodato_cache (source_pdf_name, source_pdf_path, comodatario, rg, cpf, setor, classe_ativo, patrimonio, marca_modelo, numero_serie, chamado, raw_text, source_hash, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (f.filename, str(dest.relative_to(BASE_DIR)), fields.get("comodatario"), fields.get("rg"), fields.get("cpf"), fields.get("setor"), fields.get("classe_ativo"), fields.get("patrimonio"), fields.get("marca_modelo"), fields.get("numero_serie"), fields.get("chamado"), text, h, now()))
                imported += 1
            db.commit()
            log_action("COMODATO_UPLOAD", f"{imported} PDFs")
            flash(f"{imported} PDFs processados.", "success")
        elif action == "search":
            term = request.form.get("term", "").strip()
            like = f"%{term}%"
            result_rows = db.execute("SELECT * FROM comodato_cache WHERE patrimonio LIKE ? OR numero_serie LIKE ? OR cpf LIKE ? OR rg LIKE ? OR chamado LIKE ? OR comodatario LIKE ? ORDER BY updated_at DESC LIMIT 100", (like, like, like, like, like, like)).fetchall()
            log_action("COMODATO_SEARCH", term)
    recent = db.execute("SELECT * FROM comodato_cache ORDER BY updated_at DESC LIMIT 20").fetchall()
    return render_template("comodato.html", recent=recent, result_rows=result_rows, pypdf=PYPDF_AVAILABLE)


# -----------------------------------------------------------------------------
# Auditoria
# -----------------------------------------------------------------------------

@app.route("/auditoria")
@login_required
@permission_required("can_view_audit")
def audit():
    rows = get_db().execute("SELECT * FROM audit_log ORDER BY timestamp DESC, id DESC LIMIT 1000").fetchall()
    return render_template("audit.html", rows=rows)


@app.route("/auditoria.csv")
@login_required
@permission_required("can_view_audit")
def audit_csv():
    rows = get_db().execute("SELECT * FROM audit_log ORDER BY timestamp DESC, id DESC").fetchall()
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Data", "Usuário", "Windows", "Ação", "Detalhes", "ID", "IP", "Endpoint", "Método"])
    for r in rows:
        writer.writerow([r["timestamp"], r["username"], r["windows_user"], r["action"], r["details"], r["affected_id"], r["ip_address"], r["endpoint"], r["method"]])
    log_action("AUDIT_EXPORT", f"{len(rows)} registros")
    return Response(output.getvalue().encode("utf-8-sig"), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=auditoria.csv"})


# -----------------------------------------------------------------------------
# Diagnóstico e execução
# -----------------------------------------------------------------------------

@app.route("/sobre")
@login_required
def about():
    deps = {
        "reportlab": REPORTLAB_AVAILABLE,
        "openpyxl": OPENPYXL_AVAILABLE,
        "python-docx": DOCX_AVAILABLE,
        "requests": REQUESTS_AVAILABLE,
        "beautifulsoup4": BS4_AVAILABLE,
        "PyPDF2": PYPDF_AVAILABLE,
        "Pillow": PIL_AVAILABLE,
        "Google Drive API": GOOGLE_DRIVE_AVAILABLE,
    }
    return render_template("about.html", deps=deps)


if __name__ == "__main__":
    host = os.getenv("DESCARTE_HOST") or ("0.0.0.0" if os.getenv("PORT") else "127.0.0.1")
    port = int(os.getenv("PORT", os.getenv("DESCARTE_PORT", "5000")))
    app.run(host=host, port=port, debug=os.getenv("DESCARTE_DEBUG", "0") == "1")
