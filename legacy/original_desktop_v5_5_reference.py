#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sistema Integrado de Controle de Equipamentos Descartados - TI
VERSÃO 5.5 ENTERPRISE (com importação de backup .zip, merge robusto e auditoria aprimorada)
Desenvolvido por: Gabriel Leandro Cabral de Oliveira
Data: Março 2026

✅ Todas as funcionalidades anteriores preservadas
✅ Merge Manager aprimorado: importação direta de .zip com validação e rollback
✅ Auditoria agora captura todas as ações do usuário (incluindo visualizações)
✅ Log oculto registra interações para diagnóstico
✅ Tratamento de erros reforçado em operações de I/O e banco
✅ Proteção contra path traversal em extração de ZIP
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext, simpledialog
import sqlite3
import os
import sys
import shutil
import csv
import json
import re
import queue
import threading
import logging
import platform
import subprocess
import zipfile
import tempfile
import socket
import random
try:
    import requests as requests_lib
    REQUESTS_AVAILABLE = True
except ImportError:
    requests_lib = None  # type: ignore
    REQUESTS_AVAILABLE = False

# Compatibilidade: evite usar o nome 'requests' diretamente no restante do sistema.
# O alias abaixo só existe para códigos legados externos; o código interno usa requests_lib.
requests = requests_lib  # type: ignore

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BeautifulSoup = object  # type: ignore
    BS4_AVAILABLE = False

import time
try:
    import bcrypt  # type: ignore
    BCRYPT_AVAILABLE = True
except ImportError:
    import base64
    import hashlib
    import hmac

    BCRYPT_AVAILABLE = False

    class _BcryptFallback:
        """
        Fallback compatível com a API mínima utilizada no sistema.
        NÃO produz hashes bcrypt reais, mas mantém a aplicação funcional
        quando o pacote bcrypt não está instalado.
        """
        PREFIX = "pbkdf2_sha256"

        @staticmethod
        def gensalt(rounds: int = 12) -> bytes:
            rounds = max(12, int(rounds or 12))
            return f"{_BcryptFallback.PREFIX}${rounds}${base64.b64encode(os.urandom(16)).decode('ascii')}".encode("utf-8")

        @staticmethod
        def hashpw(password: bytes, salt: bytes) -> bytes:
            if isinstance(password, str):
                password = password.encode("utf-8")
            if isinstance(salt, str):
                salt = salt.encode("utf-8")

            salt_text = salt.decode("utf-8", errors="ignore")
            parts = salt_text.split("$")
            if len(parts) >= 3 and parts[0] == _BcryptFallback.PREFIX:
                rounds = int(parts[1])
                salt_b64 = parts[2]
                salt_bytes = base64.b64decode(salt_b64.encode("ascii"))
            else:
                rounds = 12
                salt_bytes = salt if isinstance(salt, (bytes, bytearray)) else str(salt).encode("utf-8")
                salt_b64 = base64.b64encode(bytes(salt_bytes)).decode("ascii")

            dk = hashlib.pbkdf2_hmac("sha256", password, salt_bytes, 100000 + (rounds * 1000))
            hash_b64 = base64.b64encode(dk).decode("ascii")
            return f"{_BcryptFallback.PREFIX}${rounds}${salt_b64}${hash_b64}".encode("utf-8")

        @staticmethod
        def checkpw(password: bytes, hashed: bytes) -> bool:
            if isinstance(password, str):
                password = password.encode("utf-8")
            if isinstance(hashed, str):
                hashed = hashed.encode("utf-8")

            hashed_text = hashed.decode("utf-8", errors="ignore")
            parts = hashed_text.split("$")
            if len(parts) != 4 or parts[0] != _BcryptFallback.PREFIX:
                return False

            rounds = int(parts[1])
            salt_b64 = parts[2]
            expected = hashed_text
            salt = f"{_BcryptFallback.PREFIX}${rounds}${salt_b64}".encode("utf-8")
            computed = _BcryptFallback.hashpw(password, salt).decode("utf-8")
            return hmac.compare_digest(computed, expected)

    bcrypt = _BcryptFallback()
import argparse
import getpass
import calendar

from datetime import datetime, timedelta
from pathlib import Path

# ================= PLAYWRIGHT PORTABLE (BROWSERS EMPACOTADOS) =================
def configurar_playwright_browsers_portable() -> None:
    """
    Configura o Playwright para usar browsers empacotados junto do aplicativo (PyInstaller),
    evitando dependência de instalação externa de browsers na máquina do usuário.

    Além disso, quando estiver rodando EM MODO DESENVOLVIMENTO (não-frozen) e a pasta
    local de browsers não existir, tenta baixar automaticamente o Chromium do Playwright
    para dentro do projeto (pasta 'playwright-browsers').

    IMPORTANTE:
      - Esta função deve ser executada ANTES de qualquer import/uso do playwright.
      - No build PyInstaller, empacote a pasta 'playwright-browsers' via --add-data.
    """
    try:
        # 1) Resolve diretório base (dev vs frozen)
        if getattr(sys, "frozen", False):
            base_dir_str = getattr(sys, "_MEIPASS", None)
            if base_dir_str:
                base_dir = Path(base_dir_str)
            else:
                base_dir = Path(sys.executable).resolve().parent
        else:
            base_dir = Path(__file__).resolve().parent

        browsers_dir = (base_dir / "playwright-browsers").resolve()

        # 2) Aponta o Playwright para os browsers locais/empacotados
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_dir)

        # 3) Evita que o Playwright tente baixar browsers automaticamente em runtime
        os.environ.setdefault("PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD", "1")

        # 4) Verifica se o Chromium realmente existe no local esperado
        chromium_dirs = list(browsers_dir.glob("chromium-*"))
        chrome_exists = False
        
        for chrom_dir in chromium_dirs:
            chrome_exe = chrom_dir / "chrome-win64" / "chrome.exe"
            if chrome_exe.exists():
                chrome_exists = True
                break
        
        # 5) Se não existir e estiver em modo desenvolvimento, tenta baixar
        if (not chrome_exists and not getattr(sys, "frozen", False)
                and os.environ.get("EC_ALLOW_PLAYWRIGHT_AUTO_INSTALL", "0") == "1"):
            try:
                print("⚠️  Chromium do Playwright não encontrado. Tentando baixar automaticamente...")
                browsers_dir.mkdir(parents=True, exist_ok=True)
                
                import subprocess
                env = os.environ.copy()
                env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_dir)
                
                # Baixa apenas Chromium
                result = subprocess.run(
                    [sys.executable, "-m", "playwright", "install", "chromium"],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=60 * 20,  # 20 minutos timeout
                )
                
                if result.returncode == 0:
                    print("✅ Chromium baixado com sucesso!")
                    chrome_exists = True
                else:
                    print(f"❌ Falha ao baixar Chromium: {result.stderr}")
                    
            except Exception as download_error:
                print(f"❌ Erro ao baixar Chromium: {download_error}")
        
        # 6) Se ainda não existe, mostra instruções claras
        if not chrome_exists:
            separator = "=" * 80
            error_msg = (
                f"\n{separator}\n"
                "❌ ERRO: Chromium do Playwright não encontrado!\n"
                f"{separator}\n"
                f"O Playwright esperava encontrar o Chromium em:\n"
                f"  {browsers_dir}/chromium-*/chrome-win64/chrome.exe\n\n"
                "Para resolver, execute os seguintes comandos:\n"
                "  1. Abra um terminal/prompt de comando\n"
                "  2. Navegue até a pasta do programa:\n"
                f"     cd {base_dir}\n"
                "  3. Execute:\n"
                "     python -m playwright install chromium\n\n"
                "Instalação automática em modo desenvolvimento só é tentada se\n"
                "EC_ALLOW_PLAYWRIGHT_AUTO_INSTALL=1 estiver definido.\n\n"
                "Ou, alternativamente, execute este programa como administrador\n"
                "para que a instalação automática funcione.\n"
                f"{separator}\n"
            )
            # Tenta usar logger se já estiver configurado, senão usa print
            try:
                logger.error(error_msg)
            except:
                print(error_msg)
            
            # Não falha a inicialização - apenas avisa
            # A função de garantia vai lidar com a falha quando for chamada

    except Exception as configuration_error:
        error_msg = f"⚠️  Falha ao configurar Playwright portable: {configuration_error}"
        try:
            logger.warning(error_msg)
        except:
            print(error_msg)


configurar_playwright_browsers_portable()
# ============================================================================

from typing import Optional, List, Dict, Any, Tuple, Union
from contextlib import contextmanager
from dataclasses import dataclass, field, asdict
from enum import Enum

# =============== IMPORTAÇÕES CONDICIONAIS (COMPATIBILIDADE LEGADO) ===============
try:
    import win32api
    import win32con

    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False

try:
    from win32file import GetDriveType, DRIVE_FIXED

    WIN32FILE_AVAILABLE = True
except ImportError:
    WIN32FILE_AVAILABLE = False
    DRIVE_FIXED = 3

try:
    import wmi

    WMI_AVAILABLE = True
except ImportError:
    WMI_AVAILABLE = False

try:
    from docx import Document
    from docx.shared import Pt, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font, Alignment
    from openpyxl.utils import get_column_letter

    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

try:
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4, letter
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm

    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

try:
    import xlrd
    import xlwt
    from xlutils.copy import copy as xl_copy

    XLS_AVAILABLE = True
except ImportError:
    XLS_AVAILABLE = False

try:
    from PIL import Image, ImageTk

    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import qrcode

    QRCODE_AVAILABLE = True
except ImportError:
    QRCODE_AVAILABLE = False

try:
    import barcode

    BARCODE_AVAILABLE = True
except ImportError:
    BARCODE_AVAILABLE = False

try:
    import win32print

    WIN32PRINT_AVAILABLE = True
except ImportError:
    WIN32PRINT_AVAILABLE = False

try:
    from playwright.sync_api import sync_playwright  # type: ignore

    PLAYWRIGHT_AVAILABLE = True
except Exception:
    PLAYWRIGHT_AVAILABLE = False

# Constantes para tamanhos de etiqueta padrão (em pontos ZPL - 1 ponto = 0.007")
DEFAULT_LABEL_SIZES = {
    '100x150': (799, 1200),
    '100x50': (799, 400),
    '75x50': (600, 400),
    'custom': (799, 1200)
}


class LabelOrientation(Enum):
    PORTRAIT = 'portrait'
    LANDSCAPE = 'landscape'
    AUTO = 'auto'


class PrinterType(Enum):
    USB = 'usb'
    TCPIP = 'tcpip'


# =============== CONFIGURAÇÃO DE LOGGING ESTRUTURADO ===============
class CustomFormatter(logging.Formatter):
    """Formatador customizado para logs legíveis"""
    grey = "\x1b[38;21m"
    yellow = "\x1b[33;21m"
    red = "\x1b[31;21m"
    bold_red = "\x1b[31;1m"
    reset = "\x1b[0m"
    format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s (%(filename)s:%(lineno)d)"

    FORMATS = {
        logging.DEBUG: grey + format + reset,
        logging.INFO: grey + format + reset,
        logging.WARNING: yellow + format + reset,
        logging.ERROR: red + format + reset,
        logging.CRITICAL: bold_red + format + reset
    }

    def format(self, record):
        log_fmt = self.FORMATS.get(record.levelno)
        formatter = logging.Formatter(log_fmt, datefmt='%Y-%m-%d %H:%M:%S')
        return formatter.format(record)


logger = logging.getLogger("EquipmentControl")
logger.setLevel(logging.DEBUG)

log_dir = Path("LOGS")
log_dir.mkdir(exist_ok=True)

if not logger.handlers:
    file_handler = logging.FileHandler(
        log_dir / f"equipment_control_{datetime.now().strftime('%Y%m%d')}.log",
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s (%(filename)s:%(lineno)d)',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_formatter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(CustomFormatter())

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

logger.info("Sistema iniciado - Versão 5.5 Enterprise (merge .zip e auditoria ampliada)")


# =============== HELPERS DE SEGURANÇA E ROBUSTEZ ===============
def safe_extract_zip(zip_ref: zipfile.ZipFile, destination: Union[str, Path],
                     max_members: int = 5000,
                     max_uncompressed_size: int = 2 * 1024 * 1024 * 1024) -> None:
    """Extrai ZIP com proteção contra path traversal, zip bombs simples e caminhos absolutos."""
    dest = Path(destination).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    members = zip_ref.infolist()
    if len(members) > max_members:
        raise ValueError(f"ZIP contém itens demais ({len(members)} > {max_members})")

    total_size = 0
    for member in members:
        name = member.filename.replace("\\", "/")
        if not name or name.endswith("/"):
            continue

        # Bloqueia caminho absoluto, drive Windows e segmentos de subida.
        pure_parts = Path(name).parts
        if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in pure_parts:
            raise ValueError(f"Arquivo com path suspeito no ZIP: {member.filename}")

        total_size += int(member.file_size or 0)
        if total_size > max_uncompressed_size:
            raise ValueError("ZIP excede limite seguro de descompactação")

        target = (dest / name).resolve()
        if dest != target and dest not in target.parents:
            raise ValueError(f"Arquivo tenta sair da pasta temporária: {member.filename}")

    zip_ref.extractall(dest)


def normalize_enum_value(value: Any, enum_cls: Any, default: Any) -> Any:
    """Normaliza Enum salvo como string/valor, preservando compatibilidade com configs antigas."""
    try:
        if isinstance(value, enum_cls):
            return value
        if isinstance(value, str):
            value_l = value.strip().lower()
            for item in enum_cls:
                if value_l in {item.name.lower(), str(item.value).lower()}:
                    return item
    except Exception:
        pass
    return default


# =============== SISTEMA DE IMPRESSÃO ZEBRA AUTOMÁTICO (APRIMORADO) ===============
class ZebraPrinterManager:
    """Gerencia impressão automática de etiquetas Zebra com detecção inteligente e suporte TCP/IP"""

    def __init__(self, app):
        self.app = app
        self.printer_logger = logging.getLogger("ZebraPrinter")
        self.printer_logger.setLevel(logging.INFO)
        self.auto_print_enabled = True
        self.detected_printers = []
        self.current_printer_info = {}
        self.label_size = DEFAULT_LABEL_SIZES['100x150']
        self.orientation = LabelOrientation.AUTO
        self.printer_type = PrinterType.USB
        self.printer_ip = ""
        self.printer_port = 9100
        self._detect_zebra_printers()

    def _detect_zebra_printers(self) -> List[str]:
        detected = []
        sistema = platform.system()
        if sistema == "Windows" and WIN32PRINT_AVAILABLE:
            try:
                import win32print
                printers = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)
                for printer in printers:
                    printer_name = printer[2]
                    if 'zebra' in printer_name.lower() or 'zt' in printer_name.lower() or 'gc' in printer_name.lower():
                        detected.append(printer_name)
                        self.printer_logger.info(f"Impressora Zebra detectada: {printer_name}")
            except Exception as e:
                self.printer_logger.error(f"Erro ao enumerar impressoras: {e}")
        elif sistema == "Linux":
            lpstat_path = shutil.which('lpstat')
            if lpstat_path:
                try:
                    result = subprocess.run([lpstat_path, '-p'], capture_output=True, text=True, timeout=10)
                    for line in result.stdout.split('\n'):
                        if 'zebra' in line.lower() or 'zt' in line.lower():
                            parts = line.split()
                            if len(parts) > 1:
                                printer_name = parts[1]
                                detected.append(printer_name)
                                self.printer_logger.info(f"Impressora Zebra detectada: {printer_name}")
                except (subprocess.TimeoutExpired, subprocess.SubprocessError) as e:
                    self.printer_logger.error(f"Erro ao executar lpstat: {e}")
            else:
                self.printer_logger.warning("lpstat não encontrado. Não é possível detectar impressoras no Linux.")
        self.detected_printers = detected
        return detected

    def _get_printer_info(self, printer_name: str) -> Dict[str, Any]:
        info = {'name': printer_name, 'label_width': None, 'label_height': None, 'dpi': 203}
        if printer_name in self.current_printer_info:
            return self.current_printer_info[printer_name]
        sistema = platform.system()
        if sistema == "Windows":
            if WMI_AVAILABLE:
                try:
                    c = wmi.WMI()
                    for printer in c.Win32_Printer(Name=printer_name):
                        if hasattr(printer, 'PrinterPaperNames'):
                            paper_names = printer.PrinterPaperNames
                            if paper_names:
                                for paper in paper_names:
                                    match = re.search(r'(\d+)\s*[xX]\s*(\d+)\s*mm', paper)
                                    if match:
                                        width_mm = int(match.group(1))
                                        height_mm = int(match.group(2))
                                        info['label_width'] = int(width_mm * 8)
                                        info['label_height'] = int(height_mm * 8)
                                        info['dpi'] = 203
                                        break
                        break
                except Exception as e:
                    self.printer_logger.warning(f"WMI falhou para {printer_name}: {e}")
            if info['label_width'] is None:
                info['label_width'] = 799
                info['label_height'] = 1200
                info['dpi'] = 203
        elif sistema == "Linux":
            lpoptions_path = shutil.which('lpoptions')
            if lpoptions_path:
                try:
                    result = subprocess.run([lpoptions_path, '-p', printer_name, '-l'], capture_output=True, text=True,
                                            timeout=10)
                    for line in result.stdout.split('\n'):
                        if 'PageSize' in line or 'media' in line:
                            match = re.search(r'(\d+)[xX](\d+)mm', line)
                            if match:
                                width_mm = int(match.group(1))
                                height_mm = int(match.group(2))
                                info['label_width'] = int(width_mm * 8)
                                info['label_height'] = int(height_mm * 8)
                                break
                except (subprocess.TimeoutExpired, subprocess.SubprocessError, OSError) as e:
                    self.printer_logger.warning(f"Falha ao obter tamanho via lpoptions: {e}")
            else:
                self.printer_logger.warning("lpoptions não encontrado. Usando tamanho padrão.")
            if info['label_width'] is None:
                info['label_width'] = 799
                info['label_height'] = 1200
                info['dpi'] = 203
        self.current_printer_info[printer_name] = info
        return info

    def _determine_orientation(self, width: int, height: int) -> str:
        if self.orientation == LabelOrientation.PORTRAIT:
            return 'portrait'
        elif self.orientation == LabelOrientation.LANDSCAPE:
            return 'landscape'
        else:
            return 'landscape' if width > height else 'portrait'

    def _generate_equipment_zpl(self, equipment_data, orientation: str = None):
        equip_type = self._zpl_text(equipment_data.get('type', 'N/A'))
        brand = self._zpl_text(equipment_data.get('brand', 'N/A'))
        patrimony = self._zpl_text(equipment_data.get('patrimony', 'N/A'))
        serial = self._zpl_text(equipment_data.get('serial', 'N/A'))
        location = self._zpl_text(equipment_data.get('location', 'N/A'))
        technician = self._zpl_text(equipment_data.get('technician', self.app.technician_name))
        equip_id = self._zpl_code_value(equipment_data.get('id', ''))
        qr_value = self._zpl_code_value(equip_id or patrimony or serial)
        barcode_value = self._zpl_code_value(patrimony or serial)
        current_date = datetime.now().strftime("%d/%m/%Y")

        if not orientation:
            printer_name = self.app.config.zebra_printer_name
            if printer_name and printer_name != "Zebra_Technologies":
                printer_info = self._get_printer_info(printer_name)
                w = printer_info.get('label_width', 799)
                h = printer_info.get('label_height', 1200)
            else:
                w, h = self.label_size
            orientation = self._determine_orientation(w, h)

        if orientation == 'portrait':
            zpl_code = rf"""
^XA
^MMT
^PW799
^LL1200
^LS0
^FO50,80^A0N,40,40^FDEQUIPAMENTO DESCARTADO^FS
^FO50,140^A0N,30,30^FDTipo: {equip_type}^FS
^FO50,190^A0N,30,30^FDMarca: {brand}^FS
^FO50,240^A0N,30,30^FDPatrimônio: {patrimony}^FS
^FO50,290^A0N,30,30^FDLocal: {location}^FS
^FO50,340^A0N,30,30^FDNº Série: {serial}^FS
^FO50,420^A0N,28,28^FDData: {current_date}^FS
^FO50,470^A0N,28,28^FDTécnico: {technician}^FS
^FO50,600^BQN,2,5^FDMM,A{qr_value}^FS
^FO50,750^BCN,100,Y,N,N^FD{barcode_value}^FS
^XZ
"""
        else:
            zpl_code = rf"""
^XA
^MMT
^PW1200
^LL800
^LS0
^FO50,50^A0N,30,30^FDEQUIPAMENTO DESCARTADO^FS
^FO50,100^A0N,25,25^FDTipo: {equip_type}^FS
^FO300,100^A0N,25,25^FDMarca: {brand}^FS
^FO50,150^A0N,25,25^FDPatrimônio: {patrimony}^FS
^FO300,150^A0N,25,25^FDLocal: {location}^FS
^FO50,200^A0N,25,25^FDNº Série: {serial}^FS
^FO300,200^A0N,25,25^FDData: {current_date}^FS
^FO50,250^A0N,25,25^FDTécnico: {technician}^FS
^FO50,350^BQN,2,5^FDMM,A{qr_value}^FS
^FO400,350^BCN,80,Y,N,N^FD{barcode_value}^FS
^XZ
"""
        return zpl_code

    def _generate_inventory_zpl(self, inventory_data, orientation: str = None):
        item_name = self._zpl_text(inventory_data.get('name', 'N/A'))
        item_code = self._zpl_code_value(inventory_data.get('item_code', 'N/A'))
        category = self._zpl_text(inventory_data.get('category', 'N/A'))
        technician = self._zpl_text(self.app.technician_name)
        current_date = datetime.now().strftime("%d/%m/%Y")

        if not orientation:
            printer_name = self.app.config.zebra_printer_name
            if printer_name and printer_name != "Zebra_Technologies":
                printer_info = self._get_printer_info(printer_name)
                w = printer_info.get('label_width', 799)
                h = printer_info.get('label_height', 1200)
            else:
                w, h = self.label_size
            orientation = self._determine_orientation(w, h)

        if orientation == 'portrait':
            zpl_code = rf"""
^XA
^MMT
^PW799
^LL1200
^LS0
^FO50,80^A0N,40,40^FDEQUIPAMENTO REAPROVEITADO^FS
^FO50,140^A0N,30,30^FDNOME: {item_name}^FS
^FO50,190^A0N,30,30^FDCÓDIGO: {item_code}^FS
^FO50,240^A0N,30,30^FDCATEGORIA: {category}^FS
^FO50,350^BQN,2,8^FDMM,{item_code}^FS
^FO50,550^A0N,28,28^FDData: {current_date}^FS
^FO50,600^A0N,28,28^FDTécnico: {technician}^FS
^FO50,750^BCN,100,Y,N,N^FD{item_code}^FS
^XZ
"""
        else:
            zpl_code = rf"""
^XA
^MMT
^PW1200
^LL800
^LS0
^FO50,50^A0N,30,30^FDEQUIPAMENTO REAPROVEITADO^FS
^FO50,100^A0N,25,25^FDNOME: {item_name}^FS
^FO50,150^A0N,25,25^FDCÓDIGO: {item_code}^FS
^FO400,100^A0N,25,25^FDCATEGORIA: {category}^FS
^FO400,150^A0N,25,25^FDData: {current_date}^FS
^FO50,250^BQN,2,8^FDMM,{item_code}^FS
^FO450,250^BCN,80,Y,N,N^FD{item_code}^FS
^FO50,350^A0N,25,25^FDTécnico: {technician}^FS
^XZ
"""
        return zpl_code

    def _send_to_printer_tcpip(self, zpl_code: str, ip: str, port: int = 9100) -> bool:
        try:
            with socket.create_connection((ip, port), timeout=10) as sock:
                sock.sendall(zpl_code.encode('utf-8'))
            self.printer_logger.info(f"✅ Etiqueta enviada via TCP/IP para {ip}:{port}")
            return True
        except (socket.timeout, ConnectionRefusedError, OSError) as e:
            self.printer_logger.error(f"❌ Falha no envio TCP/IP: {e}")
            return False

    def preview_zpl(self, zpl_code: str, title: str = "Pré-visualização de Etiqueta"):
        preview_window = tk.Toplevel(self.app.root)
        preview_window.title(title)
        preview_window.geometry("600x500")
        preview_window.transient(self.app.root)
        preview_window.grab_set()
        main_frame = ttk.Frame(preview_window, padding=10)
        main_frame.pack(fill='both', expand=True)
        ttk.Label(main_frame, text="Código ZPL gerado:", font=('Arial', 10, 'bold')).pack(anchor='w', pady=5)
        text_area = scrolledtext.ScrolledText(main_frame, wrap=tk.NONE, font=('Courier', 9))
        text_area.pack(fill='both', expand=True, pady=5)
        text_area.insert(tk.END, zpl_code)
        text_area.config(state=tk.DISABLED)
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=10)
        result = tk.BooleanVar(value=False)

        def confirm():
            result.set(True)
            preview_window.destroy()

        def cancel():
            result.set(False)
            preview_window.destroy()

        ttk.Button(btn_frame, text="✅ Imprimir", command=confirm).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="❌ Cancelar", command=cancel).pack(side='left', padx=5)
        preview_window.wait_window()
        return result.get()

    def _check_printer_ready(self) -> bool:
        try:
            if hasattr(self.app.config, 'printer_type'):
                self.printer_type = normalize_enum_value(
                    getattr(self.app.config, 'printer_type', self.printer_type),
                    PrinterType,
                    PrinterType.USB
                )
                self.printer_ip = str(getattr(self.app.config, 'printer_ip', '') or '').strip()
                try:
                    self.printer_port = int(getattr(self.app.config, 'printer_port', self.printer_port) or 9100)
                except (TypeError, ValueError):
                    self.printer_port = 9100

            if self.printer_type == PrinterType.TCPIP:
                if not self.printer_ip:
                    self.printer_logger.warning("IP da impressora TCP/IP não configurado")
                    return False
                return 1 <= int(self.printer_port) <= 65535

            printer_name = str(getattr(self.app.config, 'zebra_printer_name', '') or '').strip()
            if not printer_name or printer_name == "Zebra_Technologies":
                return False
            if self.detected_printers and printer_name not in self.detected_printers:
                self.printer_logger.warning(f"Impressora {printer_name} não está disponível")
                return False
            return True
        except Exception as e:
            self.printer_logger.error(f"Erro ao verificar impressora: {e}", exc_info=True)
            return False

    def _send_to_printer(self, zpl_code):
        max_retries = 2
        last_error = None
        for attempt in range(1, max_retries + 1):
            try:
                if self.printer_type == PrinterType.TCPIP:
                    success = self._send_to_printer_tcpip(zpl_code, self.printer_ip, self.printer_port)
                else:
                    printer_name = str(getattr(self.app.config, 'zebra_printer_name', '') or '').strip()
                    if not printer_name or printer_name == "Zebra_Technologies":
                        return False
                    sistema = platform.system()
                    if sistema == "Windows" and WIN32PRINT_AVAILABLE:
                        success = self._print_windows(zpl_code, printer_name)
                    elif sistema == "Linux":
                        success = self._print_linux(zpl_code, printer_name)
                    else:
                        self.printer_logger.warning(f"Impressão direta não suportada no sistema: {sistema}")
                        return False

                if success:
                    return True
                last_error = "driver/comando retornou falha"
                self.printer_logger.warning(f"Tentativa {attempt}/{max_retries} de impressão falhou")
                time.sleep(0.5)
            except Exception as e:
                last_error = str(e)
                self.printer_logger.warning(f"Tentativa {attempt}/{max_retries} falhou: {e}", exc_info=True)
        self.printer_logger.error(f"Falha ao enviar para impressora após {max_retries} tentativa(s): {last_error}")
        return False

    def _print_windows(self, zpl_code, printer_name):
        try:
            import win32print
            try:
                hprinter = win32print.OpenPrinter(printer_name)
            except:
                try:
                    printer_name = win32print.GetDefaultPrinter()
                    hprinter = win32print.OpenPrinter(printer_name)
                except:
                    self.printer_logger.error("Nenhuma impressora padrão encontrada")
                    return False
            try:
                job_id = win32print.StartDocPrinter(hprinter, 1, ("Etiqueta Zebra", None, "RAW"))
                win32print.StartPagePrinter(hprinter)
                win32print.WritePrinter(hprinter, zpl_code.encode('utf-8'))
                win32print.EndPagePrinter(hprinter)
                win32print.EndDocPrinter(hprinter)
                return True
            except Exception as e:
                self.printer_logger.error(f"Erro durante impressão: {e}")
                return False
            finally:
                win32print.ClosePrinter(hprinter)
        except ImportError:
            self.printer_logger.warning("pywin32 não instalado. Usando fallback.")
            return False

    def _print_linux(self, zpl_code, printer_name):
        safe_printer = re.sub(r'[^a-zA-Z0-9_\-]', '', str(printer_name or ''))
        if not safe_printer:
            self.printer_logger.error("Nome da impressora Linux inválido")
            return False
        lpr_path = shutil.which('lpr')
        if not lpr_path:
            self.printer_logger.error("Comando lpr não encontrado no Linux")
            return False
        try:
            cmd = [lpr_path, '-P', safe_printer, '-o', 'raw']
            process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout, stderr = process.communicate(input=zpl_code.encode('utf-8'), timeout=30)
            if process.returncode != 0:
                self.printer_logger.error(f"lpr retornou erro {process.returncode}: {stderr.decode('utf-8', errors='replace')}")
                return False
            return True
        except (subprocess.TimeoutExpired, subprocess.SubprocessError, OSError) as e:
            self.printer_logger.error(f"Erro na impressão Linux: {e}")
            return False

    def _save_zpl_fallback(self, data, label_type):
        try:
            if label_type == "equipment":
                zpl_code = self._generate_equipment_zpl(data)
                identifier = data.get('id', 'unknown')
            else:
                zpl_code = self._generate_inventory_zpl(data)
                identifier = data.get('item_code', 'unknown')
            self._save_zpl_backup(zpl_code, label_type, str(identifier))
            return True
        except Exception as e:
            self.printer_logger.error(f"Erro no fallback: {e}")
            return True

    def _save_zpl_backup(self, zpl_code, label_type, identifier):
        try:
            backup_dir = Path(self.app.base_dir) / "ETIQUETAS_AUTO"
            backup_dir.mkdir(parents=True, exist_ok=True)
            if not os.access(backup_dir, os.W_OK):
                self.printer_logger.error(f"Sem permissão de escrita em {backup_dir}")
                return
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_label_type = self._sanitize_filename(str(label_type or "label"))
            safe_id = self._sanitize_filename(str(identifier or "unknown"))
            filename = backup_dir / f"{safe_label_type}_{safe_id}_{timestamp}.zpl"
            with open(filename, 'w', encoding='utf-8', newline='') as f:
                f.write(str(zpl_code))
            self.printer_logger.info(f"💾 Arquivo ZPL salvo: {filename}")
        except (OSError, PermissionError) as e:
            self.printer_logger.error(f"Erro ao salvar arquivo ZPL: {e}", exc_info=True)

    def _sanitize_filename(self, name: str) -> str:
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(name or 'unknown')).strip().strip('.')
        safe = re.sub(r'\s+', '_', safe)
        return (safe[:80] or 'unknown')

    def _zpl_text(self, value: Any, default: str = "N/A", max_len: int = 80) -> str:
        text = str(value if value not in (None, "") else default)
        text = re.sub(r'[\^~\r\n]', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text[:max_len] or default

    def _zpl_code_value(self, value: Any, default: str = "SEMCODIGO", max_len: int = 64) -> str:
        text = str(value if value not in (None, "") else default)
        text = re.sub(r'[^A-Za-z0-9_.\-]', '_', text)
        return (text[:max_len] or default)

    def print_equipment_label_auto(self, equipment_data):
        try:
            if not self.auto_print_enabled:
                return True
            if not self._check_printer_ready():
                self.printer_logger.warning("Impressora não disponível, salvando arquivo")
                self.app.root.after(0, lambda: messagebox.showinfo(
                    "Impressão automática",
                    "Impressora não disponível. O arquivo ZPL foi salvo na pasta ETIQUETAS_AUTO para impressão manual."
                ))
                return self._save_zpl_fallback(equipment_data, "equipment")
            zpl_code = self._generate_equipment_zpl(equipment_data)
            success = self._send_to_printer(zpl_code)
            if success:
                equip_id = equipment_data.get('id', 'N/A')
                self.printer_logger.info(f"✅ Etiqueta impressa para equipamento #{equip_id}")
                self._save_zpl_backup(zpl_code, "equipment", str(equip_id))
                return True
            else:
                self.printer_logger.warning("Falha na impressão, salvando arquivo")
                self.app.root.after(0, lambda: messagebox.showwarning(
                    "Impressão automática",
                    "Falha na impressão direta. O arquivo ZPL foi salvo na pasta ETIQUETAS_AUTO."
                ))
                self._save_zpl_backup(zpl_code, "equipment", equipment_data.get('id', 'unknown'))
                return True
        except Exception as e:
            self.printer_logger.error(f"❌ Erro na impressão automática: {e}", exc_info=True)
            return True

    def print_inventory_label_auto(self, inventory_data):
        try:
            if not self.auto_print_enabled:
                return True
            if not self._check_printer_ready():
                self.printer_logger.warning("Impressora não disponível, salvando arquivo")
                self.app.root.after(0, lambda: messagebox.showinfo(
                    "Impressão automática",
                    "Impressora não disponível. O arquivo ZPL foi salvo na pasta ETIQUETAS_AUTO."
                ))
                return self._save_zpl_fallback(inventory_data, "inventory")
            zpl_code = self._generate_inventory_zpl(inventory_data)
            success = self._send_to_printer(zpl_code)
            if success:
                item_code = inventory_data.get('item_code', 'N/A')
                self.printer_logger.info(f"✅ Etiqueta impressa para item #{item_code}")
                self._save_zpl_backup(zpl_code, "inventory", item_code)
                return True
            else:
                self._save_zpl_backup(zpl_code, "inventory", inventory_data.get('item_code', 'unknown'))
                self.printer_logger.warning("Falha na impressão, arquivo salvo")
                self.app.root.after(0, lambda: messagebox.showwarning(
                    "Impressão automática",
                    "Falha na impressão direta. O arquivo ZPL foi salvo na pasta ETIQUETAS_AUTO."
                ))
                return True
        except Exception as e:
            self.printer_logger.error(f"❌ Erro na impressão automática: {e}", exc_info=True)
            return True

    def print_equipment_labels_batch(self, equipment_list: List[Dict], show_preview: bool = True) -> int:
        success_count = 0
        for idx, equip in enumerate(equipment_list):
            try:
                zpl_code = self._generate_equipment_zpl(equip)
                if show_preview and idx == 0:
                    if not self.preview_zpl(zpl_code, f"Pré-visualizar Etiqueta #{equip.get('id', '')}"):
                        return success_count
                if self._send_to_printer(zpl_code):
                    success_count += 1
                    self._save_zpl_backup(zpl_code, "equipment", str(equip.get('id', 'unknown')))
            except Exception as e:
                self.printer_logger.error(f"Erro ao imprimir equipamento {equip.get('id')}: {e}")
        return success_count

    def test_printer_connection(self):
        test_zpl = rf"""
^XA
^MMT
^PW799
^LL1200
^LS0
^FO50,100^A0N,50,50^FD🔧 TESTE IMPRESSORA ZEBRA^FS
^FO50,180^A0N,30,30^FDSistema de Controle de Equipamentos^FS
^FO50,230^A0N,25,25^FDData: {datetime.now().strftime('%d/%m/%Y %H:%M')}^FS
^FO50,280^A0N,25,25^FDStatus: TESTE DE CONEXÃO^FS
^FO50,350^BQN,2,8^FDMM,TESTE_{datetime.now().strftime('%Y%m%d')}^FS
^FO50,550^BCN,100,Y,N,N^FDTESTE123456^FS
^XZ
"""
        try:
            if not self._check_printer_ready():
                detected = self._detect_zebra_printers()
                if detected:
                    msg = (f"⚠️ Impressora não configurada, mas as seguintes foram detectadas:\n"
                           f"{', '.join(detected)}\n\n"
                           f"Configure em Configurações > Sistema.")
                    return False, msg
                else:
                    return False, "Nenhuma impressora Zebra detectada. Configure manualmente."
            success = self._send_to_printer(test_zpl)
            printer_name = self.app.config.zebra_printer_name
            printer_info = self._get_printer_info(printer_name)
            if success:
                size_info = f"Tamanho detectado: {printer_info.get('label_width', '?')}x{printer_info.get('label_height', '?')} pts"
                return True, f"✅ Teste enviado para {printer_name}\n{size_info}"
            else:
                self._save_zpl_backup(test_zpl, "test", "conexao")
                return False, f"⚠️ Falha na impressão direta.\nArquivo salvo em ETIQUETAS_AUTO."
        except Exception as e:
            self.printer_logger.error(f"Erro no teste de impressora: {e}", exc_info=True)
            return False, f"❌ Erro ao testar impressora:\n{str(e)}"

    def configure_label_size(self, width_pts: int, height_pts: int):
        self.label_size = (width_pts, height_pts)
        self.printer_logger.info(f"Tamanho de etiqueta configurado: {width_pts}x{height_pts}")


# =============== SISTEMA DE MERGE INTELIGENTE (APRIMORADO) ===============
class MergeManager:
    """Gerencia operações de merge de dados sem interferir no sistema principal"""

    def __init__(self, app):
        self.app = app
        self.merge_logger = logging.getLogger("MergeManager")
        self.merge_logger.setLevel(logging.DEBUG)
        # UI opcional (quando a ferramenta de merge é aberta). Em fluxos "headless"
        # (ex.: importar ZIP direto), este widget não existe.
        self.log_text = None
        # Compatibilidade: algumas rotinas usam self.app.conn
        if not hasattr(self.app, 'conn') and hasattr(self.app, 'connection'):
            self.app.conn = self.app.connection

    def _create_pre_merge_backup(self) -> Optional[Path]:
        """Cria um backup rápido do banco atual antes de operações de merge/importação."""
        try:
            backup_dir = Path(self.app.base_dir) / "BACKUP" / "pre_merge"
            backup_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = backup_dir / f"pre_merge_{timestamp}.db"

            # Flush/commit antes de copiar (se possível)
            try:
                with self.app.db_lock:
                    if hasattr(self.app, "conn") and self.app.conn:
                        self.app.conn.commit()
                    elif hasattr(self.app, "connection") and self.app.connection:
                        self.app.connection.commit()
            except Exception:
                pass

            shutil.copy2(self.app.db_path, backup_file)
            self._log_message(f"💾 Backup pré-merge criado: {backup_file.name}")
            return backup_file
        except (OSError, IOError, PermissionError) as e:
            self._log_message(f"⚠️  Não foi possível criar backup pré-merge: {e}")
            return None

    def _restore_from_pre_merge_backup(self, backup_path: Optional[Path]) -> None:
        """Restaura o banco principal a partir de um backup pré-merge, se possível."""
        if not backup_path:
            return
        try:
            backup_path = Path(backup_path)
        except Exception:
            return
        if not backup_path.exists():
            return

        try:
            with self.app.db_lock:
                # Fecha conexão atual para evitar lock em Windows
                try:
                    if hasattr(self.app, "conn") and self.app.conn:
                        self.app.conn.commit()
                        self.app.conn.close()
                except Exception:
                    pass
                try:
                    if hasattr(self.app, "connection") and self.app.connection:
                        self.app.connection.commit()
                        self.app.connection.close()
                except Exception:
                    pass

                shutil.copy2(backup_path, self.app.db_path)

                # Reabre e recria cursor (mantém compatibilidade)
                self.app.connection = sqlite3.connect(self.app.db_path, check_same_thread=False)
                try:
                    self.app.connection.row_factory = sqlite3.Row
                except Exception:
                    pass
                self.app.cursor = self.app.connection.cursor()
                self.app.conn = self.app.connection
            self._log_message(f"🔄 Banco restaurado do backup pré-merge: {backup_path.name}")
        except Exception as e:
            self._log_message(f"⚠️  Falha ao restaurar backup pré-merge: {e}")

    def _extract_warranty_block_from_backup(self, row: Dict[str, Any]) -> str:
        """Extrai/normaliza informações de garantia se existirem no backup.

        Aceita chaves comuns (variam por versão):
        - status / warranty_status / in_warranty
        - end_date / warranty_end / warranty_end_date / vencimento
        - days_left / dias_restantes

        Retorna um bloco pronto para ser concatenado em 'notes' (Notas Adicionais).
        """
        # possíveis nomes de campos
        status_raw = (
                row.get("warranty_status")
                or row.get("status_garantia")
                or row.get("garantia_status")
                or row.get("status")
                or row.get("in_warranty")
        )
        end_raw = (
                row.get("warranty_end_date")
                or row.get("warranty_end")
                or row.get("end_date")
                or row.get("vencimento")
                or row.get("warranty_expiration")
        )
        days_raw = row.get("days_left") or row.get("dias_restantes") or row.get("remaining_days")

        # normaliza status
        in_warranty: Optional[bool] = None
        status_text: Optional[str] = None
        if isinstance(status_raw, bool):
            in_warranty = status_raw
        elif status_raw is not None:
            s = str(status_raw).strip().upper()
            if s in ("1", "TRUE", "YES", "SIM", "EM GARANTIA", "IN WARRANTY"):
                in_warranty = True
            elif s in ("0", "FALSE", "NO", "NAO", "NÃO", "FORA DE GARANTIA", "OUT OF WARRANTY"):
                in_warranty = False
            elif "EM GARANTIA" in s:
                in_warranty = True
            elif "FORA" in s:
                in_warranty = False

        if in_warranty is not None:
            status_text = "EM GARANTIA" if in_warranty else "FORA DE GARANTIA"

        # normaliza data
        end_date: Optional[str] = None
        if end_raw:
            end_s = str(end_raw).strip()
            # tenta ISO
            for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y"):
                try:
                    dt = datetime.strptime(end_s[:19], fmt)
                    end_date = dt.strftime("%d/%m/%Y")
                    break
                except Exception:
                    continue

        # calcula dias restantes se não vierem
        days_left: Optional[int] = None
        if days_raw is not None and str(days_raw).strip() != "":
            try:
                days_left = int(float(str(days_raw).strip()))
            except Exception:
                days_left = None
        elif end_date:
            try:
                dt_end = datetime.strptime(end_date, "%d/%m/%Y")
                days_left = (dt_end.date() - datetime.now().date()).days
            except Exception:
                days_left = None

        # se não houver nada de garantia, não adiciona bloco
        if not any([status_text, end_date, days_left is not None]):
            return ""

        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        msg = (
            f"Status: {status_text or 'N/A'}\n"
            f"Vencimento: {end_date or 'N/A'}\n"
            f"Dias restantes: {days_left if days_left is not None else 'N/A'}\n"
            f"Fonte: backup_zip"
        )
        return f"\n--- GARANTIA (importada {ts}) ---\n{msg}\n"

    def show_merge_tool(self):
        if not self.app.permission_manager.require_permission('can_manage_inventory', 'usar ferramenta de merge'):
            return
        merge_window = tk.Toplevel(self.app.root)
        merge_window.title("Ferramenta de Merge Inteligente")
        merge_window.geometry("800x600")
        merge_window.transient(self.app.root)
        merge_window.grab_set()
        main_frame = ttk.Frame(merge_window, padding=20)
        main_frame.pack(fill='both', expand=True)
        ttk.Label(main_frame, text="🔧 Merge Inteligente de Dados",
                  font=('Arial', 14, 'bold')).pack(pady=(0, 20))
        ttk.Label(main_frame,
                  text="Esta ferramenta permite mesclar dados de backups sem afetar o funcionamento normal do sistema.",
                  wraplength=700).pack(pady=(0, 20))
        strategy_frame = ttk.LabelFrame(main_frame, text="Estratégia de Merge", padding=15)
        strategy_frame.pack(fill='x', pady=10)
        self.strategy_var = tk.StringVar(value="new_only")
        ttk.Radiobutton(strategy_frame, text="Apenas novos dados (ignorar duplicatas)",
                        variable=self.strategy_var, value="new_only").pack(anchor='w', pady=5)
        ttk.Radiobutton(strategy_frame, text="Sobrescrever dados existentes",
                        variable=self.strategy_var, value="overwrite").pack(anchor='w', pady=5)
        ttk.Radiobutton(strategy_frame, text="Merge inteligente (preservar ambos)",
                        variable=self.strategy_var, value="smart").pack(anchor='w', pady=5)
        file_frame = ttk.Frame(main_frame)
        file_frame.pack(fill='x', pady=15)
        ttk.Label(file_frame, text="Arquivo de backup para merge:").pack(anchor='w', pady=(0, 5))
        self.file_path_var = tk.StringVar(value="Nenhum arquivo selecionado")
        file_display = ttk.Entry(file_frame, textvariable=self.file_path_var,
                                 state='readonly', width=60)
        file_display.pack(side='left', padx=(0, 10))
        ttk.Button(file_frame, text="Selecionar...",
                   command=lambda: self._select_backup_file(merge_window)).pack(side='left')
        log_frame = ttk.LabelFrame(main_frame, text="Log da Operação", padding=10)
        log_frame.pack(fill='both', expand=True, pady=10)
        self.log_text = scrolledtext.ScrolledText(log_frame, height=15, wrap=tk.WORD)
        self.log_text.pack(fill='both', expand=True)
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=20)
        ttk.Button(btn_frame, text="Analisar Backup",
                   command=self._analyze_backup).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Iniciar",
                   command=self._execute_merge).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Fechar",
                   command=merge_window.destroy).pack(side='right', padx=5)
        self.current_backup_file = None
        self.backup_data = None
        self.pre_merge_backup = None

    def _select_backup_file(self, parent):
        file_path = filedialog.askopenfilename(
            parent=parent,
            title="Selecionar arquivo de backup",
            filetypes=[
                ("Arquivos ZIP", "*.zip"),
                ("Arquivos JSON", "*.json"),
                ("Arquivos de backup", "*.backup"),
                ("Todos os arquivos", "*.*")
            ]
        )
        if file_path:
            self.current_backup_file = Path(file_path)
            self.file_path_var.set(self.current_backup_file.name)
            self._log_message(f"Arquivo selecionado: {self.current_backup_file.name}")

    def _log_message(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        # Quando chamado fora da janela de merge (ex.: importação via menu principal),
        # o widget de log não existe. Nesses casos, apenas logamos no logger.
        log_widget = getattr(self, "log_text", None)
        if log_widget is not None:
            try:
                log_widget.insert(tk.END, f"[{timestamp}] {message}\n")
                log_widget.see(tk.END)
                log_widget.update()
            except Exception:
                # Falha de UI não deve quebrar merge/importação
                self.merge_logger.info("%s", message)
        else:
            self.merge_logger.info("%s", message)

    def _analyze_backup(self):
        if not self.current_backup_file:
            self._log_message("❌ Nenhum arquivo selecionado")
            return
        try:
            self._log_message("🔍 Analisando arquivo de backup...")
            if not self.current_backup_file.exists():
                self._log_message("❌ Arquivo não encontrado")
                return
            file_size = self.current_backup_file.stat().st_size
            if file_size == 0:
                self._log_message("❌ Arquivo vazio")
                return

            # Verifica se é ZIP
            if self.current_backup_file.suffix.lower() == '.zip':
                self._log_message("📦 Arquivo ZIP detectado. Analisando conteúdo...")
                with tempfile.TemporaryDirectory() as temp_dir:
                    with zipfile.ZipFile(self.current_backup_file, 'r') as zf:
                        # Verifica path traversal
                        for member in zf.namelist():
                            if '..' in member or member.startswith('/') or ':' in member:
                                raise ValueError(f"Arquivo com path suspeito: {member}")
                        safe_extract_zip(zf, temp_dir)
                    # Procura por equipments.db
                    db_candidates = list(Path(temp_dir).rglob("equipments.db")) + list(
                        Path(temp_dir).rglob("equipaments.db"))
                    if not db_candidates:
                        self._log_message("❌ equipments.db/equipaments.db não encontrado no ZIP.")
                        return
                    db_path = db_candidates[0]
                    # Verifica integridade
                    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                    cursor = conn.cursor()
                    cursor.execute("PRAGMA integrity_check")
                    integrity = cursor.fetchone()[0]
                    if integrity != 'ok':
                        conn.close()
                        self._log_message(f"❌ Banco de dados com problemas: {integrity}")
                        return
                    # Conta registros da tabela principal (compatível com versões com/sem coluna status)
                    count = 0
                    try:
                        cursor.execute("SELECT COUNT(*) FROM equipments")
                        count = int(cursor.fetchone()[0] or 0)
                    except sqlite3.Error:
                        count = 0
                    conn.close()
                    self._log_message(f"✅ ZIP válido: {count} equipamentos encontrados")
                    self.backup_data = {'type': 'zip', 'path': db_path, 'count': count}
                return
            else:
                # Tenta ler como JSON
                with open(self.current_backup_file, 'r', encoding='utf-8') as f:
                    self.backup_data = json.load(f)
                if isinstance(self.backup_data, dict):
                    if 'equipments' in self.backup_data:
                        equipment_count = len(self.backup_data['equipments'])
                        self._log_message(f"✅ Backup válido: {equipment_count} equipamentos encontrados")
                    else:
                        self._log_message("⚠️  Estrutura incomum - verificando formato alternativo...")
                        if isinstance(self.backup_data, list):
                            self._log_message(f"✅ {len(self.backup_data)} registros encontrados")
                        else:
                            self._log_message("❌ Formato de backup não reconhecido")
                elif isinstance(self.backup_data, list):
                    self._log_message(f"✅ {len(self.backup_data)} registros encontrados em formato de lista")
                else:
                    self._log_message("❌ Formato de arquivo inválido")
        except (zipfile.BadZipFile, json.JSONDecodeError, sqlite3.Error, ValueError) as e:
            self._log_message(f"❌ Erro na análise: {str(e)}")
        except Exception as e:
            self._log_message(f"❌ Erro inesperado: {str(e)}")

    def _execute_merge(self):
        if not self.backup_data:
            self._log_message("❌ Nenhum backup analisado")
            return
        strategy = self.strategy_var.get()
        normalized_strategy = "merge" if strategy == "smart" else strategy
        self._log_message(f"🚀 Iniciando merge com estratégia: {strategy}")

        # Se for ZIP, chama método específico
        if isinstance(self.backup_data, dict) and self.backup_data.get('type') == 'zip':
            result = self.import_from_zip(self.current_backup_file, normalized_strategy)
            self._show_merge_report_zip(result)
            return

        # Caso contrário, mantém o fluxo antigo para JSON
        self.pre_merge_backup = self._create_pre_merge_backup()
        try:
            with self.app.db_lock:
                self.app.cursor.execute("SELECT COUNT(*) FROM equipments WHERE status = 'Descartado'")
                current_count = self.app.cursor.fetchone()[0]
            self._log_message(f"📊 Sistema atual: {current_count} equipamentos")

            if strategy == "new_only":
                conflicts, added, files = self._add_new_data_only(self.current_backup_file)
            elif strategy == "overwrite":
                conflicts, added, files = self._perform_overwrite_merge(self.current_backup_file)
            else:
                conflicts, added, files = self._perform_smart_merge(self.current_backup_file)

            self._show_merge_report(conflicts, added, files)
        except (sqlite3.Error, IOError) as e:
            self._log_message(f"❌ Erro durante o merge: {str(e)}")
            self.merge_logger.error(f"Erro no merge: {e}", exc_info=True)
            self._log_message("⚠️ Falha detectada. Restaurando backup pré-merge...")
            if self.pre_merge_backup and self.pre_merge_backup.exists():
                try:
                    shutil.copy2(self.pre_merge_backup, self.app.db_path)
                    self._log_message("✅ Banco de dados restaurado do backup pré-merge.")
                except (IOError, PermissionError) as restore_err:
                    self._log_message(f"❌ Falha ao restaurar backup: {restore_err}")
            else:
                self._log_message("❌ Nenhum backup pré-merge disponível para restauração.")
        except Exception as e:
            self._log_message(f"❌ Erro inesperado durante o merge: {str(e)}")
            self.merge_logger.error(f"Erro inesperado no merge: {e}", exc_info=True)
            raise

    def import_from_zip(self, zip_path: Path, strategy: str) -> Dict[str, Any]:
        """
        Importa dados de um arquivo .zip de backup para o banco atual, seguindo a estratégia especificada.

        - Reconhece ZIP contendo equipments.db OU equipaments.db (inclusive em subpastas).
        - Reconhece metadata.json OU metadata.jon (opcional).
        - Valida integridade do SQLite (PRAGMA integrity_check).
        - Faz importação transacional com rollback (não corrompe o banco atual).
        - Copia fotos/arquivos associados (FOTOS/ASSINATURAS/BIP/ETIQUETAS_AUTO), preservando estrutura.
        - Compatível com bancos de versões diferentes (mapeamento por colunas em comum + aliases e normalização).
        """
        self._log_message(f"📦 Importando ZIP: {zip_path.name}")
        result: Dict[str, Any] = {
            "total": 0,
            "adicionados": 0,
            "atualizados": 0,
            "ignorados": 0,
            "fotos_copiadas": 0,
            "erros": [],
        }

        pre_backup = self._create_pre_merge_backup()
        if not pre_backup:
            result["erros"].append("Falha ao criar backup pré-merge. Operação cancelada.")
            return result

        temp_dir = Path(tempfile.mkdtemp(prefix="merge_zip_"))
        backup_conn: Optional[sqlite3.Connection] = None

        def _safe_int(val: Any) -> Optional[int]:
            try:
                if val is None:
                    return None
                return int(val)
            except Exception:
                return None

        # Aliases conhecidos entre versões
        alias_map: Dict[str, str] = {
            # serial
            "serial": "serial_number",
            "serial_number": "serial",
            "numero_serie": "serial_number",
            "nr_serie": "serial_number",
            # patrimônio
            "patrimonio": "patrimony",
            "patrimony": "patrimonio",
            # ticket
            "ticket": "service_ticket",
            "service_ticket": "ticket",
            "chamado": "service_ticket",
            # avaliação
            "assessment": "technical_assessment",
            "technical_assessment": "assessment",
            # fotos
            "photos": "photo_path",
            "photo_path": "photos",
            "foto": "photo_path",
            "fotos": "photo_path",
            # notas
            "notes": "notes",
            "additional_notes": "notes",
            "nota": "notes",
            "observacao": "notes",
            "observacoes": "notes",
            # datas
            "created_at": "created_at",
            "updated_at": "updated_at",
            "date_added": "created_at",
            # status/garantia podem existir em algumas versões
            "warranty_status": "warranty_status",
            "warranty_end": "warranty_end",
            "warranty_end_date": "warranty_end",
            "warranty_days_left": "warranty_days_left",
        }

        def _normalize_key(k: str) -> str:
            return (k or "").strip().lower()

        def _resolve_main_col(backup_col: str, main_cols_set: set[str]) -> Optional[str]:
            # tenta igual
            if backup_col in main_cols_set:
                return backup_col
            alt = alias_map.get(backup_col)
            if alt and alt in main_cols_set:
                return alt
            # tenta normalizado por lower
            b_low = _normalize_key(backup_col)
            for mc in main_cols_set:
                if _normalize_key(mc) == b_low:
                    return mc
            alt2 = alias_map.get(b_low)
            if alt2:
                for mc in main_cols_set:
                    if _normalize_key(mc) == _normalize_key(alt2):
                        return mc
            return None

        def _choose_unique_key(rowd: Dict[str, Any], main_cols_set: set[str]) -> Tuple[str, str]:
            # preferir patrimônio
            for k in ("patrimony", "patrimonio"):
                v = rowd.get(k)
                if isinstance(v, str) and v.strip():
                    return ("patrimony" if "patrimony" in main_cols_set else k, v.strip())
                if v is not None and str(v).strip():
                    return ("patrimony" if "patrimony" in main_cols_set else k, str(v).strip())

            # depois serial
            for k in ("serial", "serial_number", "numero_serie", "nr_serie"):
                v = rowd.get(k)
                if isinstance(v, str) and v.strip():
                    # decide qual coluna existe no main
                    if "serial" in main_cols_set:
                        return ("serial", v.strip())
                    if "serial_number" in main_cols_set:
                        return ("serial_number", v.strip())
                    return (k, v.strip())
                if v is not None and str(v).strip():
                    if "serial" in main_cols_set:
                        return ("serial", str(v).strip())
                    if "serial_number" in main_cols_set:
                        return ("serial_number", str(v).strip())
                    return (k, str(v).strip())

            # depois ticket
            for k in ("service_ticket", "ticket", "chamado"):
                v = rowd.get(k)
                if v is not None and str(v).strip():
                    if "service_ticket" in main_cols_set:
                        return ("service_ticket", str(v).strip())
                    if "ticket" in main_cols_set:
                        return ("ticket", str(v).strip())
                    return (k, str(v).strip())

            # fallback (fraco)
            vid = rowd.get("id")
            return ("id", str(vid) if vid is not None else "")

        def _append_notes(existing: Optional[str], appendix: str) -> str:
            base = (existing or "").strip()
            if not appendix.strip():
                return base
            if base and appendix.strip() in base:
                return base
            return (base + chr(10) + appendix.strip()).strip() if base else appendix.strip()

        try:
            # Extrai o ZIP com segurança (path traversal)
            with zipfile.ZipFile(zip_path, "r") as zf:
                for member in zf.namelist():
                    if ".." in member or member.startswith("/") or ":" in member:
                        raise ValueError(f"Arquivo com path suspeito no ZIP: {member}")
                safe_extract_zip(zf, temp_dir)

            # Localiza o banco de dados dentro do ZIP
            db_backup: Optional[Path] = None
            for candidate in ("equipments.db", "equipaments.db"):
                direct = temp_dir / candidate
                if direct.exists():
                    db_backup = direct
                    break
            if not db_backup:
                candidates: List[Path] = []
                for candidate in ("equipments.db", "equipaments.db"):
                    candidates.extend(list(temp_dir.rglob(candidate)))
                if not candidates:
                    raise FileNotFoundError("Arquivo equipments.db/equipaments.db não encontrado no ZIP.")
                db_backup = candidates[0]

            # Metadata (opcional)
            meta: Dict[str, Any] = {}
            meta_path: Optional[Path] = None
            for candidate in ("metadata.json", "metadata.jon"):
                direct = temp_dir / candidate
                if direct.exists():
                    meta_path = direct
                    break
            if not meta_path:
                metas = list(temp_dir.rglob("metadata.json")) + list(temp_dir.rglob("metadata.jon"))
                meta_path = metas[0] if metas else None
            if meta_path:
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8", errors="replace"))
                    when = meta.get("backup_date") or meta.get("export_date")
                    if not when:
                        self._log_message("⚠️  metadata não contém 'backup_date' nem 'export_date' — continuando.")
                    else:
                        self._log_message(f"🧾 Metadata detectada: {when}")
                except Exception as e:
                    self._log_message(f"⚠️  Falha ao ler metadata: {e}")

            # Valida integridade do banco de backup
            if not self._validate_backup_db(db_backup):
                raise ValueError("Banco de dados de backup corrompido ou inválido.")

            # Conecta ao banco de backup (read-only) e usa Row para mapear colunas
            backup_conn = sqlite3.connect(f"file:{db_backup}?mode=ro", uri=True)
            backup_conn.row_factory = sqlite3.Row
            backup_cursor = backup_conn.cursor()

            # Tabelas
            backup_cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {r[0] for r in backup_cursor.fetchall()}
            if "equipments" not in tables:
                raise ValueError("Tabela 'equipments' não encontrada no banco de backup.")

            # Colunas do backup
            backup_cursor.execute("PRAGMA table_info(equipments)")
            backup_columns = [r[1] for r in backup_cursor.fetchall()]
            backup_cols_set = set(backup_columns)

            # Linhas do backup
            backup_cursor.execute("SELECT * FROM equipments")
            backup_rows = backup_cursor.fetchall()

            # Colunas do banco principal
            with self.app.db_lock:
                self.app.cursor.execute("PRAGMA table_info(equipments)")
                main_columns = [r[1] for r in self.app.cursor.fetchall()]
            main_cols_set = set(main_columns)

            # Mapeia colunas backup -> main
            mapped_cols: List[Tuple[str, str]] = []
            for bcol in backup_columns:
                mcol = _resolve_main_col(bcol, main_cols_set)
                if mcol:
                    mapped_cols.append((bcol, mcol))

            # Garantir que ao menos alguma coluna útil exista
            if not mapped_cols:
                raise ValueError(
                    "Nenhuma coluna compatível entre o banco do backup e o banco atual. "
                    "Verifique se o backup é de uma versão suportada."
                )

            # Copia fotos/arquivos (antes da escrita, mas sem interromper importação se falhar)
            try:
                copied = self._copy_backup_media(temp_dir, meta)
                result["fotos_copiadas"] = int(copied or 0)
            except Exception as e:
                self._log_message(f"⚠️  Falha ao copiar mídias: {e}")

            # Transação protegida
            with self.app.db_lock:
                self.app.conn.execute("SAVEPOINT import_zip")

                try:
                    for row in backup_rows:
                        # dict com as colunas do backup
                        rowd: Dict[str, Any] = {col: row[col] for col in backup_columns if col in row.keys()}

                        # Normalização básica de strings
                        for k, v in list(rowd.items()):
                            if isinstance(v, str):
                                rowd[k] = v.strip()

                        key_field, key_val = _choose_unique_key(rowd, main_cols_set)

                        # procura item existente
                        exists_id: Optional[int] = None
                        if key_field != "id" and key_val:
                            try:
                                self.app.cursor.execute(f"SELECT id FROM equipments WHERE {key_field} = ? LIMIT 1",
                                                        (key_val,))
                                found = self.app.cursor.fetchone()
                                exists_id = _safe_int(found[0]) if found else None
                            except Exception:
                                exists_id = None

                        # monta payload compatível com colunas do main
                        payload: Dict[str, Any] = {}
                        for bcol, mcol in mapped_cols:
                            if mcol == "id":
                                continue
                            payload[mcol] = rowd.get(bcol)

                        # anexa notas com info do backup se houver
                        appendix = ""
                        try:
                            appendix = self._extract_warranty_block_from_backup(rowd)
                        except Exception:
                            appendix = ""
                        if "notes" in main_cols_set and appendix:
                            payload["notes"] = _append_notes(payload.get("notes"), appendix)

                        # sem nada útil?
                        useful = {k: v for k, v in payload.items() if k != "notes" and v not in (None, "")}
                        if not useful and (not payload.get("notes")):
                            result["ignorados"] += 1
                            continue

                        # Aplica estratégia
                        if exists_id is None:
                            # inserir
                            cols = [c for c in payload.keys() if c in main_cols_set and c != "id"]
                            if not cols:
                                result["ignorados"] += 1
                                continue
                            vals = [payload[c] for c in cols]
                            placeholders = ",".join(["?"] * len(cols))
                            sql = f"INSERT INTO equipments ({', '.join(cols)}) VALUES ({placeholders})"
                            try:
                                self.app.cursor.execute(sql, vals)
                                result["adicionados"] += 1
                                result["total"] += 1
                            except Exception as e:
                                result["erros"].append(f"Erro ao inserir ({key_field}={key_val}): {e}")
                        else:
                            if strategy == "new_only":
                                result["ignorados"] += 1
                                continue

                            # update_existing ou merge
                            # Em merge: só sobrescreve campos quando o backup tem valor não vazio
                            update_cols: List[str] = []
                            update_vals: List[Any] = []
                            merge_like = strategy in {"merge", "smart"}
                            for c, v in payload.items():
                                if c not in main_cols_set or c == "id":
                                    continue
                                if merge_like:
                                    if v in (None, ""):
                                        continue
                                update_cols.append(f"{c} = ?")
                                update_vals.append(v)

                            if not update_cols:
                                result["ignorados"] += 1
                                continue

                            update_vals.append(exists_id)
                            sql = f"UPDATE equipments SET {', '.join(update_cols)} WHERE id = ?"
                            try:
                                self.app.cursor.execute(sql, update_vals)
                                result["atualizados"] += 1
                                result["total"] += 1
                            except Exception as e:
                                result["erros"].append(f"Erro ao atualizar id={exists_id} ({key_field}={key_val}): {e}")

                    self.app.conn.execute("RELEASE import_zip")
                    try:
                        self.app.conn.commit()
                    except Exception:
                        pass

                except Exception as e:
                    self.app.conn.execute("ROLLBACK TO import_zip")
                    self.app.conn.execute("RELEASE import_zip")
                    raise

            self._log_message(
                f"✅ Importação concluída: total={result['total']} add={result['adicionados']} upd={result['atualizados']} "
                f"ign={result['ignorados']} fotos={result['fotos_copiadas']} erros={len(result['erros'])}"
            )
            return result

        except Exception as e:
            # Restaura backup pré-merge
            try:
                self._restore_from_pre_merge_backup(pre_backup)
            except Exception:
                pass
            result["erros"].append(str(e))
            self._log_message(f"❌ Falha na importação: {e}")
            return result

        finally:
            try:
                if backup_conn is not None:
                    backup_conn.close()
            except Exception:
                pass
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass

    def _validate_backup_db(self, db_path: Path) -> bool:
        """Verifica a integridade do banco de backup."""
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cursor = conn.cursor()
            cursor.execute("PRAGMA integrity_check")
            result = cursor.fetchone()
            conn.close()
            return result[0] == 'ok'
        except Exception:
            return False

    def _add_new_data_only(self, backup_file: Path):
        try:
            conflicts_resolved = 0
            records_added = 0
            files_copied = 0
            self._log_message("📥 Adicionando apenas novos dados...")
            with open(backup_file, 'r', encoding='utf-8') as f:
                backup_data = json.load(f)
            if isinstance(backup_data, dict) and 'equipments' in backup_data:
                equipment_list = backup_data['equipments']
            elif isinstance(backup_data, list):
                equipment_list = backup_data
            else:
                equipment_list = []
            self._log_message(f"📄 {len(equipment_list)} registros no backup")
            # Agora processa TODOS os registros, sem limite de 50
            for i, equip in enumerate(equipment_list):
                try:
                    patrimony = equip.get('patrimony', '')
                    serial = equip.get('serial', '')
                    exists = False
                    with self.app.db_lock:
                        if patrimony:
                            self.app.cursor.execute(
                                "SELECT COUNT(*) FROM equipments WHERE patrimony = ? AND status = 'Descartado'",
                                (patrimony,)
                            )
                            exists = self.app.cursor.fetchone()[0] > 0
                        elif serial:
                            self.app.cursor.execute(
                                "SELECT COUNT(*) FROM equipments WHERE serial = ? AND status = 'Descartado'",
                                (serial,)
                            )
                            exists = self.app.cursor.fetchone()[0] > 0
                    if not exists:
                        columns = []
                        values = []
                        for key, value in equip.items():
                            columns.append(key)
                            values.append(value)
                        if 'status' not in columns:
                            columns.append('status')
                            values.append('Descartado')
                        placeholders = ','.join(['?'] * len(values))
                        columns_str = ','.join(columns)
                        with self.app.db_lock:
                            self.app.cursor.execute(
                                f"INSERT INTO equipments ({columns_str}) VALUES ({placeholders})",
                                values
                            )
                            records_added += 1
                        if records_added % 10 == 0:
                            self._log_message(f"   ➕ {records_added} registros adicionados...")
                except (sqlite3.Error, KeyError) as e:
                    self._log_message(f"   ⚠️  Erro no registro {i + 1}: {str(e)[:50]}...")
            self.app.connection.commit()
            self._log_message(f"✅ Concluído: {records_added} novos registros adicionados")
            return conflicts_resolved, records_added, files_copied
        except (IOError, json.JSONDecodeError) as e:
            self._log_message(f"❌ Erro no processamento: {str(e)}")
            return 0, 0, 0

    def _perform_overwrite_merge(self, backup_file: Path):
        if not messagebox.askyesno("Confirmação Crítica",
                                   "Esta operação irá SOBRESCREVER dados existentes!\n\n"
                                   "Todos os equipamentos atuais serão substituídos pelos do backup.\n"
                                   "Deseja continuar?"):
            self._log_message("❌ Operação cancelada pelo usuário")
            return 0, 0, 0
        try:
            self._log_message("⚠️  Iniciando sobrescrita de dados...")
            self._create_pre_merge_backup()
            with self.app.db_lock:
                self.app.cursor.execute(
                    "UPDATE equipments SET status = 'Substituído' WHERE status = 'Descartado'"
                )
            conflicts, added, files = self._add_new_data_only(backup_file)
            self._log_message("✅ Sobrescrita concluída com sucesso")
            return conflicts, added, files
        except (sqlite3.Error, IOError) as e:
            self._log_message(f"❌ Erro na sobrescrita: {str(e)}")
            raise

    def _perform_smart_merge(self, backup_file: Path):
        self._log_message("🧠 Iniciando merge inteligente...")
        return self._add_new_data_only(backup_file)

    def _show_merge_report(self, conflicts_resolved: int, records_added: int, files_copied: int):
        dialog = tk.Toplevel(self.app.root)
        dialog.title("Relatório de Merge Concluído")
        dialog.geometry("400x300")
        dialog.transient(self.app.root)
        dialog.grab_set()
        ttk.Label(dialog, text="✅ Merge Concluído com Sucesso!",
                  font=('Arial', 12, 'bold'), foreground='green').pack(pady=10)
        report_frame = ttk.Frame(dialog, padding=20)
        report_frame.pack(fill='both', expand=True)
        ttk.Label(report_frame, text="📊 Resumo da Operação:",
                  font=('Arial', 10, 'bold')).pack(pady=5)
        ttk.Label(report_frame, text=f"• Conflitos resolvidos: {conflicts_resolved}",
                  font=('Arial', 9)).pack(anchor='w', padx=20, pady=2)
        ttk.Label(report_frame, text=f"• Registros adicionados: {records_added}",
                  font=('Arial', 9)).pack(anchor='w', padx=20, pady=2)
        ttk.Label(report_frame, text=f"• Arquivos copiados: {files_copied}",
                  font=('Arial', 9)).pack(anchor='w', padx=20, pady=2)
        ttk.Label(report_frame, text="\n⚠️ Recomenda-se reiniciar o programa\npara aplicar todas as mudanças.",
                  font=('Arial', 9), foreground='orange').pack(anchor='w', pady=10)
        ttk.Button(dialog, text="OK", command=dialog.destroy).pack(pady=10)

    def _show_merge_report_zip(self, result: Dict):
        dialog = tk.Toplevel(self.app.root)
        dialog.title("Relatório de Merge ZIP")
        dialog.geometry("500x400")
        dialog.transient(self.app.root)
        dialog.grab_set()
        ttk.Label(dialog, text="✅ Importação ZIP Concluída!",
                  font=('Arial', 12, 'bold'), foreground='green').pack(pady=10)
        report_frame = ttk.Frame(dialog, padding=20)
        report_frame.pack(fill='both', expand=True)
        ttk.Label(report_frame, text="📊 Resumo da Operação:",
                  font=('Arial', 10, 'bold')).pack(pady=5)
        ttk.Label(report_frame, text=f"• Total de registros processados: {result['total']}",
                  font=('Arial', 9)).pack(anchor='w', padx=20, pady=2)
        ttk.Label(report_frame, text=f"• Registros adicionados: {result['adicionados']}",
                  font=('Arial', 9)).pack(anchor='w', padx=20, pady=2)
        ttk.Label(report_frame, text=f"• Registros atualizados: {result['atualizados']}",
                  font=('Arial', 9)).pack(anchor='w', padx=20, pady=2)
        ttk.Label(report_frame, text=f"• Registros ignorados: {result['ignorados']}",
                  font=('Arial', 9)).pack(anchor='w', padx=20, pady=2)
        ttk.Label(report_frame, text=f"• Fotos copiadas: {result['fotos_copiadas']}",
                  font=('Arial', 9)).pack(anchor='w', padx=20, pady=2)
        if result['erros']:
            ttk.Label(report_frame, text="❌ Erros encontrados:",
                      font=('Arial', 9, 'bold'), foreground='red').pack(anchor='w', padx=20, pady=2)
            for err in result['erros'][:5]:
                ttk.Label(report_frame, text=f"  - {err}",
                          font=('Arial', 8)).pack(anchor='w', padx=30, pady=1)
            if len(result['erros']) > 5:
                ttk.Label(report_frame, text=f"  ... e mais {len(result['erros']) - 5} erros",
                          font=('Arial', 8)).pack(anchor='w', padx=30, pady=1)
        ttk.Button(dialog, text="OK", command=dialog.destroy).pack(pady=10)

    def _copy_backup_media(self, temp_dir: Path, meta: Dict[str, Any]) -> int:
        """Copia fotos e outros arquivos do backup para as pastas atuais.
        Retorna o número de arquivos copiados."""
        copied = 0
        # Diretórios de mídia que podem estar no backup
        media_dirs = ["FOTOS", "ASSINATURAS", "BIP", "ETIQUETAS_AUTO"]
        for dir_name in media_dirs:
            src = temp_dir / dir_name
            if src.exists() and src.is_dir():
                dst = Path(self.app.base_dir) / dir_name
                dst.mkdir(parents=True, exist_ok=True)
                for item in src.iterdir():
                    if item.is_file():
                        dst_file = dst / item.name
                        # Evita sobrescrever se já existir
                        if not dst_file.exists():
                            shutil.copy2(item, dst_file)
                            copied += 1
        return copied


# =============== SISTEMA DE AUDITORIA (APRIMORADO) ===============
class AuditLogger:
    """Registra ações dos usuários para auditoria, incluindo log oculto."""

    def __init__(self, app):
        self.app = app
        self.audit_logger = logging.getLogger("Audit")
        self._ensure_table()
        # Configura log oculto
        self.hidden_log_path = Path(app.base_dir) / "LOGS" / "hidden_audit.log"
        self.hidden_log_path.parent.mkdir(parents=True, exist_ok=True)

    def _ensure_table(self):
        try:
            with self.app.db_lock:
                self.app.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS audit_log (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        username TEXT NOT NULL,
                        windows_user TEXT,
                        action TEXT NOT NULL,
                        details TEXT,
                        affected_id INTEGER,
                        ip_address TEXT
                    )
                """)
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp)")
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_username ON audit_log(username)")
                self.app.connection.commit()
        except sqlite3.Error as e:
            logger.error(f"Erro ao criar tabela de auditoria: {e}")

    def log(self, action: str, details: str = "", affected_id: Optional[int] = None):
        """Registra uma ação no log de auditoria e no log oculto."""
        try:
            username = self.app.technician_name if self.app.technician_name else "Desconhecido"
            windows_user = getpass.getuser()
            # Tenta obter IP local
            ip = ""
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.connect(("8.8.8.8", 80))
                ip = s.getsockname()[0]
                s.close()
            except:
                pass
            with self.app.db_lock:
                self.app.cursor.execute("""
                    INSERT INTO audit_log (username, windows_user, action, details, affected_id, ip_address)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (username, windows_user, action, details, affected_id, ip))
                self.app.connection.commit()
            self.audit_logger.info(f"{username} - {action}: {details}")
            # Log oculto
            with open(self.hidden_log_path, 'a', encoding='utf-8') as f:
                f.write(
                    f"{datetime.now().isoformat()} - {username} - {action} - {details} - ID: {affected_id} - IP: {ip}\n")
        except Exception as e:
            logger.error(f"Erro ao registrar auditoria: {e}")

    def view_audit_log(self):
        """Exibe a janela de log de auditoria."""
        if not self.app.permission_manager.require_permission('can_view_audit', 'visualizar auditoria'):
            return
        win = tk.Toplevel(self.app.root)
        win.title("Log de Auditoria")
        win.geometry("1000x600")
        win.transient(self.app.root)
        win.grab_set()
        main_frame = ttk.Frame(win, padding=10)
        main_frame.pack(fill='both', expand=True)
        ttk.Label(main_frame, text="Registro de Auditoria", font=('Arial', 14, 'bold')).pack(pady=(0, 10))
        filter_frame = ttk.Frame(main_frame)
        filter_frame.pack(fill='x', pady=5)
        ttk.Label(filter_frame, text="Usuário:").pack(side='left', padx=5)
        user_var = tk.StringVar()
        user_entry = ttk.Entry(filter_frame, textvariable=user_var, width=20)
        user_entry.pack(side='left', padx=5)
        ttk.Label(filter_frame, text="Ação:").pack(side='left', padx=5)
        action_var = tk.StringVar()
        action_combo = ttk.Combobox(filter_frame, textvariable=action_var, width=20,
                                    values=['', 'LOGIN', 'CADASTRO', 'EDIÇÃO', 'EXCLUSÃO', 'IMPRESSÃO', 'RELATÓRIO',
                                            'ESTOQUE', 'OUTRO'])
        action_combo.pack(side='left', padx=5)
        ttk.Label(filter_frame, text="Data início:").pack(side='left', padx=5)
        date_from_var = tk.StringVar()
        ttk.Entry(filter_frame, textvariable=date_from_var, width=10).pack(side='left', padx=5)
        ttk.Label(filter_frame, text="fim:").pack(side='left', padx=5)
        date_to_var = tk.StringVar()
        ttk.Entry(filter_frame, textvariable=date_to_var, width=10).pack(side='left', padx=5)
        ttk.Button(filter_frame, text="Filtrar", command=lambda: load_logs()).pack(side='left', padx=5)
        ttk.Button(filter_frame, text="Limpar",
                   command=lambda: [user_var.set(''), action_var.set(''), date_from_var.set(''), date_to_var.set(''),
                                    load_logs()]).pack(side='left', padx=5)
        ttk.Button(filter_frame, text="Pesquisar Tudo",
                   command=lambda: [user_var.set(''), action_var.set(''), date_from_var.set(''), date_to_var.set(''),
                                    load_logs()]).pack(side='left', padx=5)
        tree_frame = ttk.Frame(main_frame)
        tree_frame.pack(fill='both', expand=True, pady=10)
        columns = ('id', 'timestamp', 'username', 'windows_user', 'action', 'details', 'affected_id', 'ip')
        tree = ttk.Treeview(tree_frame, columns=columns, show='headings', height=20)
        vsb = ttk.Scrollbar(tree_frame, orient='vertical', command=tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient='horizontal', command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.heading('id', text='ID')
        tree.heading('timestamp', text='Data/Hora')
        tree.heading('username', text='Usuário')
        tree.heading('windows_user', text='Usuário Windows')
        tree.heading('action', text='Ação')
        tree.heading('details', text='Detalhes')
        tree.heading('affected_id', text='ID Afetado')
        tree.heading('ip', text='IP')
        tree.column('id', width=50)
        tree.column('timestamp', width=150)
        tree.column('username', width=120)
        tree.column('windows_user', width=120)
        tree.column('action', width=120)
        tree.column('details', width=300)
        tree.column('affected_id', width=80)
        tree.column('ip', width=100)
        tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='right', fill='y')
        hsb.pack(side='bottom', fill='x')

        def load_logs():
            for item in tree.get_children():
                tree.delete(item)
            query = "SELECT id, timestamp, username, windows_user, action, details, affected_id, ip_address FROM audit_log WHERE 1=1"
            params = []
            if user_var.get().strip():
                query += " AND username LIKE ?"
                params.append(f"%{user_var.get().strip()}%")
            if action_var.get():
                query += " AND action LIKE ?"
                params.append(f"%{action_var.get()}%")
            if date_from_var.get().strip():
                query += " AND date(timestamp) >= ?"
                params.append(date_from_var.get().strip())
            if date_to_var.get().strip():
                query += " AND date(timestamp) <= ?"
                params.append(date_to_var.get().strip())
            query += " ORDER BY timestamp DESC LIMIT 5000"
            try:
                with self.app.db_lock:
                    self.app.cursor.execute(query, params)
                    rows = self.app.cursor.fetchall()
                for r in rows:
                    tree.insert('', 'end', values=r)
            except sqlite3.Error as e:
                messagebox.showerror("Erro", f"Erro ao carregar logs: {e}")

        load_logs()
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=5)
        ttk.Button(btn_frame, text="Exportar CSV", command=lambda: self._export_audit_csv(tree)).pack(side='left',
                                                                                                      padx=5)
        ttk.Button(btn_frame, text="Fechar", command=win.destroy).pack(side='right', padx=5)

    def _export_audit_csv(self, tree):
        """Exporta os registros exibidos para CSV."""
        rows = []
        for child in tree.get_children():
            rows.append(tree.item(child)['values'])
        if not rows:
            messagebox.showwarning("Aviso", "Nenhum dado para exportar.")
            return
        file_path = filedialog.asksaveasfilename(defaultextension=".csv",
                                                 filetypes=[("CSV", "*.csv")])
        if file_path:
            try:
                with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.writer(f, delimiter=';')
                    writer.writerow(
                        ['ID', 'Data/Hora', 'Usuário', 'Usuário Windows', 'Ação', 'Detalhes', 'ID Afetado', 'IP'])
                    writer.writerows(rows)
                messagebox.showinfo("Sucesso", f"Exportado para {file_path}")
            except Exception as e:
                messagebox.showerror("Erro", f"Erro ao exportar: {e}")


# =============== VERIFICAÇÃO DE GARANTIA (DELL + LENOVO) — ROBUSTO E RASTREÁVEL ===============
OUTPUT_DIR = Path(r"C:\SITE")

DELL_WARRANTY_URL = "https://www.dell.com/support/home/pt-br/product-support/servicetag/{serial}/warranty"
LENOVO_WARRANTY_LOOKUP_URL = "https://pcsupport.lenovo.com/br/pt/warranty-lookup#/"

LENOVO_LABEL_XPATH = '//*[@id="a11y_id_38__label"]'
LENOVO_BUTTON_XPATH = '//*[@id="app-standalone-warrantylookup"]/div[1]/div[2]/div/div/div[1]/div[1]/div[1]/button'
LENOVO_BUTTON_XPATH_ALTERNATIVE = '//*[@id="app-standalone-warrantylookup"]/div[1]/div[2]/div/div/div[1]/button'

# XPaths para extrair informações exibidas em "Garantia e Serviços" (Lenovo)
LENOVO_WARRANTY_STATUS_XPATH = '//*[@id="app-psp-warranty"]/div[2]/div/div/div[1]/div/div[1]/div[1]/div/div/div[1]/div[1]/div/div[1]/div[1]/span[2]'
LENOVO_SERVICE_SUPPORT_STATUS_XPATH = '//*[@id="app-psp-warranty"]/div[2]/div/div/div[1]/div/div[1]/div[1]/div/div/div[1]/div[1]/div/div[1]/div[2]/span[2]'
LENOVO_WARRANTY_FINAL_TABLE_XPATH = '//*[@id="app-psp-warranty"]/div[2]/div/div/div[1]/div/div[1]/div[1]/div/div/div[1]/div[2]/div[2]/div[1]/div/div/div[1]/div[2]/table/tr[2]/td'

ACTION_DELAY_MS = 5000
LENOVO_READY_TIMEOUT_MS = 12000
LENOVO_RESULT_TIMEOUT_MS = 12000
LENOVO_NETWORKIDLE_SOFT_TIMEOUT_MS = 2500

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)

DATE_DDMMYYYY = re.compile(r"\b([0-3]?\d/[01]?\d/(?:19|20)\d{2})\b")
KEYWORDS = re.compile(
    r"(garantia|warranty|cobertura|coverage|expira|expires|t[eé]rmino|end date|validade|fim|final|entitlement)",
    re.I
)


def ensure_output_dir() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def safe_text(el: Optional[BeautifulSoup]) -> str:
    if not el:
        return ""
    return " ".join(el.get_text(" ", strip=True).split())


def extract_all_dates_ddmmyyyy(text: str) -> List[str]:
    return list(dict.fromkeys(DATE_DDMMYYYY.findall(text or "")))


def parse_date_ptbr(date_str: str) -> Optional[datetime]:
    """Faz parse de datas comuns nos portais (PT-BR).

    Suporta:
    - dd/mm/yyyy
    - formatos de mês/ano em português: "Abr 2026", "Abr. 2026", "Abril 2026"
      (retorna o ÚLTIMO dia do mês, pois o portal muitas vezes não expõe o dia exato).
    """
    s = (date_str or "").strip()
    if not s:
        return None

    # 1) dd/mm/yyyy
    try:
        return datetime.strptime(s, "%d/%m/%Y")
    except ValueError:
        pass

    # 2) "Abr 2026" / "Abr. 2026" / "Abril 2026"
    s2 = re.sub(r"[\s\-_/]+", " ", s, flags=re.UNICODE).strip()
    s2 = s2.replace(".", "")
    m = re.search(r"\b([A-Za-zÀ-ÿ]{3,})\b\s+(\d{4})\b", s2, flags=re.IGNORECASE)
    if not m:
        return None

    mon_txt = m.group(1).lower()
    year = int(m.group(2))

    months = {
        "jan": 1, "janeiro": 1,
        "fev": 2, "fevereiro": 2,
        "mar": 3, "marco": 3, "março": 3,
        "abr": 4, "abril": 4,
        "mai": 5, "maio": 5,
        "jun": 6, "junho": 6,
        "jul": 7, "julho": 7,
        "ago": 8, "agosto": 8,
        "set": 9, "setembro": 9,
        "out": 10, "outubro": 10,
        "nov": 11, "novembro": 11,
        "dez": 12, "dezembro": 12,
    }

    # tenta pegar as 3 primeiras letras como fallback
    mon_key = mon_txt[:3]
    month = months.get(mon_txt) or months.get(mon_key)
    if not month:
        return None

    last_day = calendar.monthrange(year, month)[1]
    return datetime(year, month, last_day)


def extract_portal_warranty_service_info(text: str) -> Dict[str, Optional[str]]:
    """Extrai informações textuais típicas exibidas nos portais (PT-BR).

    Exemplos (como no print do usuário):
    - "Status da garantia: Em garantia"
    - "Status atual de serviço e suporte < 2 meses restantes"
    - "Final Abr. 2026"
    """
    t = (text or "").strip()
    if not t:
        return {"warranty_status": None, "service_support_status": None, "final_label": None}

    # Normaliza espaços
    t2 = re.sub(r"\s+", " ", t, flags=re.UNICODE)

    warranty_status = None
    m = re.search(r"Status\s+da\s+garantia\s*:\s*([^\|\n]+)", t2, flags=re.IGNORECASE)
    if m:
        warranty_status = m.group(1).strip()

    # Alguns portais mostram "Status atual de serviço e suporte < 2 meses restantes"
    service_support_status = None
    m = re.search(r"Status\s+atual\s+de\s+servi[cç]o\s+e\s+suporte\s*[:\-]?\s*([^\|\n]+)", t2, flags=re.IGNORECASE)
    if m:
        service_support_status = m.group(1).strip()

    # Captura "Final Abr. 2026" (ou variações)
    final_label = None
    m = re.search(r"\bFinal\s+([A-Za-zÀ-ÿ]{3,}\.?\s+\d{4})\b", t2, flags=re.IGNORECASE)
    if m:
        final_label = f"Final {m.group(1).strip()}"

    return {
        "warranty_status": warranty_status,
        "service_support_status": service_support_status,
        "final_label": final_label,
    }


def pick_best_end_date(dates: List[str]) -> Optional[str]:
    parsed: List[Tuple[str, datetime]] = []
    for d in dates:
        dt = parse_date_ptbr(d)
        if dt:
            parsed.append((d, dt))
    if not parsed:
        return None
    now = datetime.now()
    future = [(d, dt) for d, dt in parsed if dt > now]
    if future:
        return max(future, key=lambda x: x[1])[0]
    return max(parsed, key=lambda x: x[1])[0]


def normalize_serial(s: str) -> str:
    s = (s or "").strip()
    s = re.sub(r"\s+", "", s)
    return s


def serial_is_reasonable(s: str) -> bool:
    if not s:
        return False
    if len(s) < 4:
        return False
    if len(s) > 30:
        return False
    return True


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def safe_filename_part(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", s.strip()) or "UNKNOWN"


DELL_DATE_SELECTORS = [
    'span[data-testid*="warranty" i]',
    'span[data-testid*="end" i]',
    'span[data-testid*="date" i]',
    '[class*="warranty" i] span',
    '[class*="end" i] span',
    '[class*="date" i] span',
    "time",
    "span",
    "div",
]

LENOVO_DATE_SELECTORS = [
    '[data-testid*="warranty" i]',
    '[data-testid*="end" i]',
    '[data-testid*="date" i]',
    '[class*="warranty" i]',
    '[class*="entitlement" i]',
    '[class*="coverage" i]',
    "time",
    "span",
    "div",
]


@dataclass
class WarrantyResult:
    manufacturer: str
    serial: str
    in_warranty: Optional[bool]
    end_date: Optional[str]
    days_left: Optional[int]
    source: str
    notes: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ArtifactWriter:
    @staticmethod
    def save_report_and_html(
            manufacturer: str,
            serial: str,
            url: str,
            html: str,
            result: WarrantyResult,
            screenshot_path: Optional[Path] = None
    ) -> Tuple[Path, Path]:
        ensure_output_dir()
        ts = now_stamp()
        m = manufacturer.lower()
        ss = safe_filename_part(serial)

        html_path = OUTPUT_DIR / f"page_{m}_{ss}_{ts}.html"
        txt_path = OUTPUT_DIR / f"report_{m}_{ss}_{ts}.txt"

        html_path.write_text(html or "", encoding="utf-8", errors="replace")

        lines: List[str] = []
        lines.append("RELATÓRIO — GARANTIA (ROBUSTO)")
        lines.append("=" * 78)
        lines.append(f"Data/Hora: {datetime.now().isoformat(sep=' ', timespec='seconds')}")
        lines.append(f"Fabricante: {manufacturer}")
        lines.append(f"Serial: {serial}")
        lines.append(f"URL: {url}")
        lines.append(f"Fonte: {result.source}")
        lines.append(f"HTML bytes: {len(html or '')}")
        lines.append(f"HTML salvo em: {html_path}")
        if screenshot_path:
            lines.append(f"Screenshot salvo em: {screenshot_path}")
        lines.append("")
        lines.append("RESULTADO")
        lines.append("-" * 78)
        lines.append(f"in_warranty: {result.in_warranty}")
        lines.append(f"end_date: {result.end_date}")
        lines.append(f"days_left: {result.days_left}")
        lines.append("")
        lines.append("NOTAS / LOG")
        lines.append("-" * 78)
        for n in (result.notes or ["(sem notas)"]):
            lines.append(f"- {n}")

        txt_path.write_text("\n".join(lines), encoding="utf-8", errors="replace")
        return txt_path, html_path


class PlaywrightHelper:
    @staticmethod
    def _import_pw():
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
            return sync_playwright
        except ImportError as e:
            raise RuntimeError(
                "Playwright não instalado. Rode:\n"
                "  pip install playwright\n"
                "  playwright install chromium"
            ) from e

    @staticmethod
    def run(headful: bool):
        sync_playwright = PlaywrightHelper._import_pw()
        return sync_playwright(), headful

    @staticmethod
    def build_browser(p, headful: bool):
        browser = p.chromium.launch(
            headless=not headful,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-http2",
                "--no-sandbox",
            ],
        )
        return browser

    @staticmethod
    def build_context(browser):
        context = browser.new_context(
            user_agent=USER_AGENT,
            locale="pt-BR",
            ignore_https_errors=True,
            viewport={"width": 1366, "height": 900},
        )
        return context

    @staticmethod
    def delay(page, ms: int = ACTION_DELAY_MS):
        page.wait_for_timeout(ms)

    @staticmethod
    def try_click_any(page, selectors: List[str], notes: List[str], timeout: int = 2500) -> bool:
        for sel in selectors:
            try:
                loc = page.locator(sel).first
                if loc.count() > 0 and loc.is_visible():
                    loc.click(timeout=timeout)
                    notes.append(f"Clique OK: {sel}")
                    return True
            except Exception:
                continue
        return False

    @staticmethod
    def take_screenshot(page, manufacturer: str, serial: str) -> Optional[Path]:
        try:
            ensure_output_dir()
            ts = now_stamp()
            m = manufacturer.lower()
            ss = safe_filename_part(serial)
            path = OUTPUT_DIR / f"shot_{m}_{ss}_{ts}.png"
            page.screenshot(path=str(path), full_page=True)
            return path
        except Exception:
            return None


class WarrantyScraper:
    def __init__(self, cache_ttl: int = 86400):
        self.session = None
        if REQUESTS_AVAILABLE and requests_lib is not None:
            try:
                self.session = requests_lib.Session()
                self.session.headers.update({"User-Agent": USER_AGENT})
                self.session.timeout = (10, 30)  # (connect timeout, read timeout)
            except Exception as e:
                logger.warning(f"Não foi possível inicializar sessão requests: {e}")
                self.session = None
        else:
            logger.warning("Biblioteca requests não instalada - consultas HTTP de garantia ficarão desabilitadas")
        self.cache: Dict[str, Tuple[datetime, Dict]] = {}
        self.cache_ttl = cache_ttl

    def _cache_key(self, serial: str, manufacturer: str) -> str:
        return f"{manufacturer.upper()}_{serial.upper()}"

    def _get_cache(self, key: str) -> Optional[Dict]:
        if key not in self.cache:
            return None
        ts, data = self.cache[key]
        if (datetime.now() - ts).total_seconds() < self.cache_ttl:
            return data
        return None

    def _set_cache(self, key: str, data: Dict) -> None:
        self.cache[key] = (datetime.now(), data)

    def _fetch_with_retry(self, url: str, max_retries: int = 2, timeout: int = 15) -> Optional[str]:
        """Baixa HTML com timeout, retries curtos e fallback quando requests não está instalado."""
        if not REQUESTS_AVAILABLE or requests_lib is None or self.session is None:
            logger.warning("requests indisponível - não foi possível consultar URL")
            return None
        last_err = None
        for attempt in range(1, max_retries + 1):
            try:
                resp = self.session.get(url, timeout=timeout)
                if resp.status_code == 200:
                    return resp.text
                if resp.status_code == 404:
                    logger.warning(f"404: {url}")
                    return None
                last_err = f"HTTP {resp.status_code}"
                logger.warning(f"Tentativa {attempt}/{max_retries}: {last_err} ({url})")
            except requests_lib.RequestException as e:
                last_err = str(e)
                logger.warning(f"Tentativa {attempt}/{max_retries} falhou: {e}")
            time.sleep(1)
        logger.error(f"Falha requests após retries: {last_err}")
        return None

    def _extract_dates_from_soup(self, soup: BeautifulSoup, selectors: List[str]) -> Tuple[Optional[str], List[str]]:
        notes: List[str] = []
        candidates = soup.find_all(string=KEYWORDS)
        for s in candidates[:120]:
            parent = getattr(s, "parent", None)
            if parent and parent.name not in ('script', 'style'):
                txt = safe_text(parent)
                dates = extract_all_dates_ddmmyyyy(txt)
                if dates:
                    notes.append("Data encontrada perto de keyword (texto).")
                    return pick_best_end_date(dates), notes
        for sel in selectors:
            try:
                nodes = soup.select(sel)
            except Exception:
                continue
            for n in nodes[:240]:
                txt = safe_text(n)
                if not txt:
                    continue
                if not (KEYWORDS.search(txt) or DATE_DDMMYYYY.search(txt)):
                    continue
                dates = extract_all_dates_ddmmyyyy(txt)
                if dates:
                    notes.append(f"Data encontrada via seletor fallback: {sel}")
                    return pick_best_end_date(dates), notes
        all_dates = extract_all_dates_ddmmyyyy(safe_text(soup))
        if all_dates:
            best = pick_best_end_date(all_dates)
            if best:
                notes.append("Data escolhida por fallback regex (data mais futura).")
                return best, notes
        notes.append("Nenhuma data encontrada por seletores/keywords/regex.")
        return None, notes

    def check_dell_warranty(self, serial: str, headful: bool = False) -> WarrantyResult:
        serial = normalize_serial(serial)
        if not serial_is_reasonable(serial):
            return WarrantyResult("DELL", serial, None, None, None, "error", ["Serial inválido/vazio."])

        cache_key = self._cache_key(serial, "DELL")
        cached = self._get_cache(cache_key)
        if cached:
            return WarrantyResult(**cached)

        url = DELL_WARRANTY_URL.format(serial=serial)
        notes: List[str] = []
        end_date: Optional[str] = None

        html = self._fetch_with_retry(url)
        if html:
            soup = BeautifulSoup(html, "html.parser")
            try:
                portal_info = extract_portal_warranty_service_info(safe_text(soup))
                if portal_info.get("warranty_status"):
                    notes.append(f"Status da garantia: {portal_info['warranty_status']}")
                if portal_info.get("service_support_status"):
                    notes.append(f"Status atual de serviço e suporte: {portal_info['service_support_status']}")
                if portal_info.get("final_label"):
                    notes.append(f"Data final (portal): {portal_info['final_label']}")
                    # se não encontrou dd/mm/yyyy, tenta mês/ano do portal
                    if not end_date:
                        final_label = (portal_info.get("final_label") or "").strip()
                        if final_label:
                            # remove "Final" e normaliza espaços/pontos, ex: "Final Abr. 2026" -> "Abr 2026"
                            cleaned = final_label.replace("Final", "").strip()
                            cleaned = cleaned.replace(".", " ").strip()
                            cleaned = " ".join(cleaned.split())
                            dt_guess = parse_date_ptbr(cleaned)
                            if dt_guess:
                                end_date = dt_guess.strftime("%d/%m/%Y")
            except Exception as e:
                notes.append(f"Falha ao extrair textos do portal: {e}")
            end_date, n2 = self._extract_dates_from_soup(soup, DELL_DATE_SELECTORS)
            notes.extend(n2)
            if end_date:
                end_dt = parse_date_ptbr(end_date)
                days_left = (end_dt - datetime.now()).days if end_dt else None
                in_warranty = days_left is not None and days_left > 0
                res = WarrantyResult("DELL", serial, in_warranty, end_date, days_left, "requests", notes)
                ArtifactWriter.save_report_and_html("DELL", serial, url, html, res)
                self._set_cache(cache_key, res.to_dict())
                return res
            notes.append("Requests não encontrou data. Tentando Playwright.")

        try:
            import threading
            result_container = []
            error_container = []
            
            def run_playwright():
                try:
                    sync_pw, _ = PlaywrightHelper.run(headful=headful)
                    with sync_pw as p:
                        browser = PlaywrightHelper.build_browser(p, headful=headful)
                        context = PlaywrightHelper.build_context(browser)
                        page = context.new_page()
                        page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")

                        # Timeout reduzido para 30 segundos
                        page.goto(url, wait_until="domcontentloaded", timeout=30000)
                        try:
                            page.wait_for_load_state("networkidle", timeout=15000)
                        except Exception:
                            pass
                        page.wait_for_timeout(1000)

                        shot = PlaywrightHelper.take_screenshot(page, "DELL", serial)
                        html2 = page.content()

                        context.close()
                        browser.close()
                        result_container.append((html2, shot))
                except Exception as e:
                    error_container.append(e)
            
            # Executar com timeout de 45 segundos
            thread = threading.Thread(target=run_playwright)
            thread.daemon = True
            thread.start()
            thread.join(timeout=20)
            
            if thread.is_alive():
                # Timeout ocorreu
                notes.append("Playwright timeout após 45 segundos")
                return WarrantyResult("DELL", serial, None, None, None, "timeout", notes)
            
            if error_container:
                raise error_container[0]
            
            if not result_container:
                notes.append("Playwright não retornou resultado")
                return WarrantyResult("DELL", serial, None, None, None, "error", notes)
            
            html2, shot = result_container[0]
            
            soup2 = BeautifulSoup(html2, "lxml")
            end_date2, n3 = self._extract_dates_from_soup(soup2, DELL_DATE_SELECTORS)
            notes.extend(n3)
            try:
                portal_info = extract_portal_warranty_service_info(safe_text(soup2))
                if portal_info.get("warranty_status"):
                    notes.append(f"Status da garantia: {portal_info['warranty_status']}")
                if portal_info.get("service_support_status"):
                    notes.append(f"Status atual de serviço e suporte: {portal_info['service_support_status']}")
                if portal_info.get("final_label"):
                    notes.append(f"Data final (portal): {portal_info['final_label']}")
                    if not end_date2:
                        dt_guess = parse_date_ptbr(portal_info["final_label"].replace("Final", "").strip())
                        if dt_guess:
                            end_date2 = dt_guess.strftime("%d/%m/%Y")
            except Exception as e:
                notes.append(f"Falha ao extrair textos do portal: {e}")

            if end_date2:
                end_dt = parse_date_ptbr(end_date2)
                days_left = (end_dt - datetime.now()).days if end_dt else None
                in_warranty = days_left is not None and days_left > 0
                res = WarrantyResult("DELL", serial, in_warranty, end_date2, days_left, "playwright", notes)
                ArtifactWriter.save_report_and_html("DELL", serial, url, html2, res, screenshot_path=shot)
                self._set_cache(cache_key, res.to_dict())
                return res

            # Fallback: se não achou dd/mm/yyyy, tenta inferir por textos
            inferred_status = None
            for n in reversed(notes):
                if n.lower().startswith("status da garantia:"):
                    inferred_status = n.split(":", 1)[-1].strip()
                    break

            inferred_end_date: Optional[str] = None
            for n in reversed(notes):
                if n.lower().startswith("data final (portal):"):
                    raw = n.split(":", 1)[-1].strip()
                    raw = raw.replace("Final", "").strip()
                    raw = raw.replace(".", " ").strip()
                    raw = " ".join(raw.split())
                    dt_guess = parse_date_ptbr(raw)
                    if dt_guess:
                        inferred_end_date = dt_guess.strftime("%d/%m/%Y")
                    break

            inferred_in_warranty: Optional[bool] = None
            if inferred_status:
                s_low = inferred_status.lower()
                if "em garantia" in s_low:
                    inferred_in_warranty = True
                elif "fora" in s_low and "garantia" in s_low:
                    inferred_in_warranty = False

            inferred_days_left: Optional[int] = None
            if inferred_end_date:
                dt_end = parse_date_ptbr(inferred_end_date)
                if dt_end:
                    inferred_days_left = (dt_end - datetime.now()).days

            res = WarrantyResult(
                "DELL",
                serial,
                inferred_in_warranty if inferred_in_warranty is not None else False,
                inferred_end_date,
                inferred_days_left,
                "playwright",
                notes + ["Não encontrei data de término em dd/mm/aaaa; usei inferência por texto quando possível."],
            )
            ArtifactWriter.save_report_and_html("DELL", serial, url, html2, res, screenshot_path=shot)
            self._set_cache(cache_key, res.to_dict())
            return res

        except Exception as e:
            res = WarrantyResult("DELL", serial, None, None, None, "error", notes + [f"Playwright falhou: {e}"])
            self._set_cache(cache_key, res.to_dict())
            return res

    
    def check_lenovo_warranty(self, serial: str, headful: bool = False) -> WarrantyResult:
            """
            Consulta garantia Lenovo via Playwright usando o fluxo exato solicitado
            pelo usuário e coleta os campos para inclusão em Notas Adicionais.

            Fluxo principal:
              1. Abrir https://pcsupport.lenovo.com/br/pt/warranty-lookup#/
              2. Localizar o elemento informado por LENOVO_LABEL_XPATH
              3. Digitar/preencher o serial no input associado ao label
              4. Clicar no botão de pesquisa informado
              5. Extrair:
                 - Status da garantia
                 - Status atual de serviço e suporte
                 - Final da garantia
            """
            serial = normalize_serial(serial)
            if not serial_is_reasonable(serial):
                return WarrantyResult("LENOVO", serial, None, None, None, "error", ["Serial inválido/vazio."])

            try:
                import threading
                from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
                from playwright.sync_api import sync_playwright

                result_container: List[Tuple[Dict[str, Optional[str]], Optional[str]]] = []
                error_container: List[Exception] = []

                def run_playwright() -> None:
                    browser = None
                    context = None
                    page = None
                    try:
                        with sync_playwright() as playwright:
                            browser = playwright.chromium.launch(
                                headless=not headful,
                                timeout=12000,
                                args=[
                                    "--disable-blink-features=AutomationControlled",
                                    "--disable-http2",
                                    "--no-sandbox",
                                ],
                            )
                            context = browser.new_context(
                                user_agent=USER_AGENT,
                                locale="pt-BR",
                                ignore_https_errors=True,
                                viewport={"width": 1366, "height": 900},
                            )
                            page = context.new_page()
                            page.set_default_timeout(6000)
                            try:
                                page.route(
                                    "**/*",
                                    lambda route: route.abort()
                                    if route.request.resource_type in {"image", "media", "font"}
                                    else route.continue_(),
                                )
                            except Exception:
                                pass

                            page.goto(LENOVO_WARRANTY_LOOKUP_URL, timeout=15000, wait_until="domcontentloaded")
                            try:
                                page.wait_for_load_state("networkidle", timeout=LENOVO_NETWORKIDLE_SOFT_TIMEOUT_MS)
                            except Exception:
                                pass

                            label_locator = page.locator(f"xpath={LENOVO_LABEL_XPATH}").first
                            label_locator.wait_for(state="attached", timeout=LENOVO_READY_TIMEOUT_MS)
                            try:
                                label_locator.scroll_into_view_if_needed(timeout=5000)
                            except Exception:
                                pass

                            input_locator = None
                            resolved_input_id = None
                            filled_via_dom = False

                            def _find_first_visible_lenovo_input():
                                candidate_selectors = []
                                try:
                                    resolved = label_locator.get_attribute("for")
                                except Exception:
                                    resolved = None

                                if resolved:
                                    candidate_selectors.append(f"#{resolved}")
                                    candidate_selectors.append(f"input[aria-labelledby~='{resolved}']")
                                    candidate_selectors.append(f"textarea[aria-labelledby~='{resolved}']")

                                candidate_selectors.extend([
                                    f"xpath={LENOVO_LABEL_XPATH}/following::input[1]",
                                    f"xpath={LENOVO_LABEL_XPATH}/following::textarea[1]",
                                    f"xpath={LENOVO_LABEL_XPATH}/ancestor::form[1]//input",
                                    f"xpath={LENOVO_LABEL_XPATH}/ancestor::form[1]//textarea",
                                    "input[aria-label*='série' i]",
                                    "input[placeholder*='série' i]",
                                    "input[aria-label*='serial' i]",
                                    "input[placeholder*='serial' i]",
                                ])

                                for selector in candidate_selectors:
                                    try:
                                        candidate = page.locator(selector).first
                                        if candidate.count() == 0:
                                            continue
                                        if candidate.is_visible(timeout=600):
                                            return candidate
                                    except Exception:
                                        continue

                                try:
                                    all_inputs = page.locator("input, textarea, [contenteditable='true']")
                                    total = min(all_inputs.count(), 20)
                                    for i in range(total):
                                        try:
                                            candidate = all_inputs.nth(i)
                                            if candidate.is_visible(timeout=250):
                                                return candidate
                                        except Exception:
                                            continue
                                except Exception:
                                    pass

                                return None

                            try:
                                resolved_input_id = label_locator.get_attribute("for")
                            except Exception:
                                resolved_input_id = None

                            try:
                                label_locator.click(timeout=2500, force=True)
                            except Exception:
                                pass

                            input_locator = _find_first_visible_lenovo_input()

                            if input_locator is not None:
                                try:
                                    input_locator.scroll_into_view_if_needed(timeout=1500)
                                except Exception:
                                    pass
                                try:
                                    input_locator.click(timeout=2500, force=True)
                                except Exception:
                                    pass
                                try:
                                    input_locator.fill(serial, timeout=2500)
                                except Exception:
                                    try:
                                        input_locator.press("Control+A", timeout=3000)
                                    except Exception:
                                        pass
                                    try:
                                        input_locator.press("Meta+A", timeout=3000)
                                    except Exception:
                                        pass
                                    try:
                                        input_locator.press("Backspace", timeout=3000)
                                    except Exception:
                                        pass
                                    try:
                                        input_locator.type(serial, delay=20, timeout=4000)
                                    except Exception:
                                        input_locator = None

                            if input_locator is None:
                                try:
                                    dom_fill_result = page.evaluate(
                                        """([label_xpath, serial_value]) => {
                                            function byXpath(xpath) {
                                                return document.evaluate(
                                                    xpath,
                                                    document,
                                                    null,
                                                    XPathResult.FIRST_ORDERED_NODE_TYPE,
                                                    null
                                                ).singleNodeValue;
                                            }
                                            function isVisible(el) {
                                                if (!el) return false;
                                                const style = window.getComputedStyle(el);
                                                const rect = el.getBoundingClientRect();
                                                return (
                                                    style &&
                                                    style.display !== 'none' &&
                                                    style.visibility !== 'hidden' &&
                                                    rect.width > 0 &&
                                                    rect.height > 0
                                                );
                                            }
                                            const label = byXpath(label_xpath);
                                            const candidates = [];
                                            const pushCandidate = (el) => {
                                                if (!el) return;
                                                if (!candidates.includes(el)) candidates.push(el);
                                            };

                                            if (label) {
                                                const forId = label.getAttribute('for');
                                                if (forId) {
                                                    pushCandidate(document.getElementById(forId));
                                                    document.querySelectorAll(`input[aria-labelledby~="${forId}"], textarea[aria-labelledby~="${forId}"]`).forEach(pushCandidate);
                                                }

                                                if (label.id) {
                                                    document.querySelectorAll(`input[aria-labelledby~="${label.id}"], textarea[aria-labelledby~="${label.id}"]`).forEach(pushCandidate);
                                                }

                                                const root = label.closest('form, section, div') || label.parentElement;
                                                if (root) {
                                                    root.querySelectorAll('input, textarea, [contenteditable="true"]').forEach(pushCandidate);
                                                }

                                                let node = label.nextElementSibling;
                                                let hops = 0;
                                                while (node && hops < 8) {
                                                    if (node.matches && node.matches('input, textarea, [contenteditable="true"]')) {
                                                        pushCandidate(node);
                                                    }
                                                    if (node.querySelectorAll) {
                                                        node.querySelectorAll('input, textarea, [contenteditable="true"]').forEach(pushCandidate);
                                                    }
                                                    node = node.nextElementSibling;
                                                    hops += 1;
                                                }
                                            }

                                            document.querySelectorAll('input, textarea, [contenteditable="true"]').forEach(pushCandidate);
                                            const target = candidates.find(isVisible);
                                            if (!target) {
                                                return { ok: false, reason: 'no_visible_input' };
                                            }

                                            try { target.focus(); } catch (e) {}

                                            if (target.isContentEditable) {
                                                target.textContent = '';
                                                target.dispatchEvent(new Event('input', { bubbles: true }));
                                                target.textContent = serial_value;
                                                target.dispatchEvent(new Event('input', { bubbles: true }));
                                                target.dispatchEvent(new Event('change', { bubbles: true }));
                                                return { ok: true, mode: 'contenteditable' };
                                            }

                                            target.value = '';
                                            target.dispatchEvent(new Event('input', { bubbles: true }));
                                            target.value = serial_value;
                                            target.dispatchEvent(new Event('input', { bubbles: true }));
                                            target.dispatchEvent(new Event('change', { bubbles: true }));
                                            return { ok: true, mode: 'value', tag: target.tagName, type: target.type || '' };
                                        }""",
                                        [LENOVO_LABEL_XPATH, serial],
                                    )
                                    filled_via_dom = bool((dom_fill_result or {}).get("ok"))
                                except Exception:
                                    filled_via_dom = False

                            if input_locator is None and not filled_via_dom:
                                try:
                                    label_locator.click(timeout=2500, force=True)
                                    page.keyboard.press("Control+A")
                                    page.keyboard.press("Backspace")
                                    page.keyboard.type(serial, delay=80)
                                    filled_via_dom = True
                                except Exception:
                                    pass

                            serial_present = False
                            try:
                                serial_present = bool(page.evaluate(
                                    """(serial_value) => {
                                        const normalized = String(serial_value || '').trim();
                                        if (!normalized) return false;
                                        const fields = Array.from(document.querySelectorAll('input, textarea, [contenteditable="true"]'));
                                        return fields.some((el) => {
                                            const raw = el.isContentEditable ? (el.textContent || '') : (el.value || '');
                                            return String(raw).replace(/\\s+/g, '').toUpperCase() === normalized.replace(/\\s+/g, '').toUpperCase();
                                        });
                                    }""",
                                    serial,
                                ))
                            except Exception:
                                serial_present = input_locator is not None or filled_via_dom

                            if not serial_present:
                                raise RuntimeError(
                                    "Campo de serial da Lenovo não pôde ser preenchido de forma confiável."
                                )

                            clicked = False
                            button_candidates = [
                                f"xpath={LENOVO_BUTTON_XPATH}",
                                f"xpath={LENOVO_BUTTON_XPATH_ALTERNATIVE}",
                                "button[type='submit']",
                                "button:has-text('Pesquisar')",
                                "button:has-text('Consultar')",
                                "button:has-text('Buscar')",
                                "button:has-text('Search')",
                            ]
                            for candidate_selector in button_candidates:
                                try:
                                    button = page.locator(candidate_selector).first
                                    if button.count() == 0:
                                        continue
                                    button.wait_for(state="visible", timeout=2500)
                                    button.click(timeout=5000)
                                    clicked = True
                                    break
                                except Exception:
                                    continue

                            if not clicked:
                                try:
                                    input_locator.press("Enter", timeout=5000)
                                    clicked = True
                                except Exception as exc:
                                    raise RuntimeError("Botão de pesquisa da Lenovo não foi encontrado.") from exc

                            try:
                                page.wait_for_function(
                                    """([xpath1, xpath2, xpath3]) => {
                                        const hasText = (xpath) => {
                                            try {
                                                const el = document.evaluate(
                                                    xpath,
                                                    document,
                                                    null,
                                                    XPathResult.FIRST_ORDERED_NODE_TYPE,
                                                    null
                                                ).singleNodeValue;
                                                return !!(el && (el.textContent || '').trim());
                                            } catch (e) {
                                                return false;
                                            }
                                        };
                                        return hasText(xpath1) || hasText(xpath2) || hasText(xpath3);
                                    }""",
                                    [LENOVO_WARRANTY_STATUS_XPATH, LENOVO_SERVICE_SUPPORT_STATUS_XPATH, LENOVO_WARRANTY_FINAL_TABLE_XPATH],
                                    timeout=LENOVO_RESULT_TIMEOUT_MS,
                                )
                            except Exception:
                                pass

                            def _safe_inner_text(locator_str: str, timeout_ms: int = 6000) -> Optional[str]:
                                try:
                                    loc = page.locator(locator_str).first
                                    if loc.count() == 0:
                                        return None
                                    loc.wait_for(state="visible", timeout=timeout_ms)
                                    value = (loc.inner_text(timeout=timeout_ms) or "").strip()
                                    return value or None
                                except PlaywrightTimeoutError:
                                    return None
                                except Exception:
                                    return None

                            warranty_status = _safe_inner_text(f"xpath={LENOVO_WARRANTY_STATUS_XPATH}")
                            support_status = _safe_inner_text(f"xpath={LENOVO_SERVICE_SUPPORT_STATUS_XPATH}")
                            final_value = _safe_inner_text(f"xpath={LENOVO_WARRANTY_FINAL_TABLE_XPATH}")

                            page_text = None
                            try:
                                page_text = page.inner_text("body")
                            except Exception:
                                page_text = None

                            if not warranty_status and page_text:
                                parsed = extract_portal_warranty_service_info(page_text)
                                warranty_status = parsed.get("warranty_status")
                                support_status = support_status or parsed.get("service_support_status")
                                if not final_value:
                                    final_label = parsed.get("final_label")
                                    if final_label:
                                        final_value = re.sub(r"^Final\s+", "", final_label, flags=re.IGNORECASE).strip()

                            result_container.append(
                                (
                                    {
                                        "warranty_status": warranty_status,
                                        "support_status": support_status,
                                        "final_value": final_value,
                                    },
                                    page_text,
                                )
                            )
                    except Exception as exc:
                        error_container.append(exc)
                    finally:
                        try:
                            if page is not None:
                                screenshot_path = PlaywrightHelper.take_screenshot(page, "LENOVO", serial)
                                if screenshot_path:
                                    logger.info(f"Screenshot Lenovo salvo em: {screenshot_path}")
                        except Exception:
                            pass
                        try:
                            if context is not None:
                                context.close()
                        except Exception:
                            pass
                        try:
                            if browser is not None:
                                browser.close()
                        except Exception:
                            pass

                thread = threading.Thread(target=run_playwright, daemon=True)
                thread.start()
                thread.join(timeout=45)

                if thread.is_alive():
                    return WarrantyResult(
                        "LENOVO",
                        serial,
                        None,
                        None,
                        None,
                        "timeout",
                        ["Timeout na consulta Lenovo (20s)."],
                    )

                if error_container:
                    raise error_container[0]

                if not result_container:
                    return WarrantyResult(
                        "LENOVO",
                        serial,
                        None,
                        None,
                        None,
                        "error",
                        ["Não foi possível extrair dados de garantia Lenovo."],
                    )

                extracted, page_text = result_container[0]
                warranty_status = (extracted.get("warranty_status") or "").strip()
                support_status = (extracted.get("support_status") or "").strip()
                final_value = (extracted.get("final_value") or "").strip()

                if not final_value and page_text:
                    possible_dates = extract_all_dates_ddmmyyyy(page_text)
                    best_date = pick_best_end_date(possible_dates)
                    if best_date:
                        final_value = best_date

                end_date = None
                if final_value:
                    parsed_end = parse_date_ptbr(final_value)
                    if parsed_end:
                        end_date = parsed_end.strftime("%d/%m/%Y")
                    else:
                        end_date = final_value

                days_left = None
                if end_date:
                    parsed_end = parse_date_ptbr(end_date)
                    if parsed_end:
                        days_left = (parsed_end.date() - datetime.now().date()).days

                in_warranty = None
                normalized_status = warranty_status.lower()
                normalized_support = support_status.lower()

                if "em garantia" in normalized_status or "ativo" in normalized_status:
                    in_warranty = True
                elif "fora de garantia" in normalized_status or "expirad" in normalized_status or "sem garantia" in normalized_status:
                    in_warranty = False
                elif days_left is not None:
                    in_warranty = days_left >= 0

                if in_warranty is None and normalized_support:
                    if any(token in normalized_support for token in ["restante", "ativos", "ativo", "coberto", "cobertura"]):
                        in_warranty = True
                    elif any(token in normalized_support for token in ["expirad", "encerrad", "sem suporte", "inativo"]):
                        in_warranty = False

                notes: List[str] = []
                notes.append(f"Status da garantia Lenovo: {warranty_status or 'N/A'}")
                notes.append(f"Status atual de serviço e suporte Lenovo: {support_status or 'N/A'}")
                notes.append(f"Final da garantia Lenovo: {end_date or final_value or 'N/A'}")
                if days_left is not None:
                    notes.append(f"Dias restantes da garantia Lenovo: {days_left}")

                if any([warranty_status, support_status, final_value]):
                    return WarrantyResult(
                        "LENOVO",
                        serial,
                        in_warranty,
                        end_date,
                        days_left,
                        "playwright",
                        notes,
                    )

                return WarrantyResult(
                    "LENOVO",
                    serial,
                    None,
                    None,
                    None,
                    "error",
                    ["Não foi possível extrair dados de garantia Lenovo (layout pode ter mudado ou serial inválido)."],
                )

            except Exception as exc:
                logger.exception("Falha na consulta Lenovo via Playwright.")
                return WarrantyResult(
                    "LENOVO",
                    serial,
                    None,
                    None,
                    None,
                    "error",
                    [f"Erro Lenovo: {str(exc)[:200]}"],
                )

    def detect_manufacturer(self, serial: str) -> Optional[str]:
        s = normalize_serial(serial).upper()
        if re.match(r"^[A-Z0-9]{5,7}$", s):
            return "DELL"
        if re.match(r"^[A-Z0-9]{7,12}$", s):
            return "LENOVO"
        return None

    def check_warranty(self, serial: str, manufacturer_hint: Optional[str] = None,
                       headful: bool = False) -> WarrantyResult:
        serial = normalize_serial(serial)
        if not serial_is_reasonable(serial):
            return WarrantyResult("UNKNOWN", serial, None, None, None, "error", ["Serial inválido/vazio."])

        manufacturer = (manufacturer_hint or self.detect_manufacturer(serial) or "UNKNOWN").upper()

        if manufacturer == "DELL":
            return self.check_dell_warranty(serial, headful=headful)
        if manufacturer == "LENOVO":
            return self.check_lenovo_warranty(serial, headful=headful)

        r1 = self.check_dell_warranty(serial, headful=headful)
        if r1.end_date:
            return r1
        return self.check_lenovo_warranty(serial, headful=headful)


# =============== SISTEMA DE AUTO-REPARO ===============
class AutoRepairSystem:
    def __init__(self, app):
        self.app = app
        self.backup_path = Path("BACKUP") / "repair_backup"
        self.backup_path.mkdir(parents=True, exist_ok=True)

    def execute_comprehensive_repair(self) -> Dict[str, Any]:
        results = {}
        logger.info("Iniciando reparo completo do sistema...")
        backup_file = self._create_backup_before_repair()
        if not backup_file:
            logger.error("Falha ao criar backup pré-reparo - abortando reparo")
            return {'status': 'error', 'message': 'Falha ao criar backup pré-reparo'}
        try:
            repairs = [
                ('database', self._repair_database),
                ('directories', self._repair_directories),
                ('permissions', self._repair_permissions),
                ('templates', self._repair_templates),
                ('mirror', self._repair_mirror),
            ]
            for name, repair_func in repairs:
                try:
                    logger.info(f"Executando reparo: {name}")
                    result = repair_func()
                    results[name] = result
                    if not result.get('success', False):
                        logger.warning(f"Reparo {name} falhou, mas continuando...")
                except Exception as e:
                    logger.error(f"Exceção no reparo {name}: {e}")
                    results[name] = {'success': False, 'error': str(e)}
            if all(r.get('success', False) for r in results.values()):
                logger.info("Reparo completo executado com sucesso")
                return {'status': 'success', 'details': results, 'backup': str(backup_file)}
            else:
                logger.warning("Alguns reparos falharam, mas sistema está funcional")
                return {'status': 'partial', 'details': results, 'backup': str(backup_file)}
        except Exception as e:
            logger.critical(f"Falha crítica no reparo: {e} - restaurando backup")
            self._rollback_from_backup(backup_file)
            return {'status': 'rolled_back', 'error': str(e), 'backup_restored': str(backup_file)}

    def _create_backup_before_repair(self) -> Optional[Path]:
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = self.backup_path / f"pre_repair_{timestamp}.zip"
            with zipfile.ZipFile(backup_file, 'w', zipfile.ZIP_DEFLATED) as zf:
                db_path = Path(self.app.db_path)
                if db_path.exists():
                    zf.write(db_path, "equipments.db")
                config_path = Path("system_config.json")
                if config_path.exists():
                    zf.write(config_path, "system_config.json")
                mirror = Path(self.app.base_dir) / ".mirror" / "mirror.zip"
                if mirror.exists():
                    zf.write(mirror, "mirror.zip")
            logger.info(f"Backup pré-reparo criado: {backup_file}")
            return backup_file
        except (IOError, PermissionError) as e:
            logger.error(f"Erro ao criar backup pré-reparo: {e}")
            return None

    def _rollback_from_backup(self, backup_file: Path):
        try:
            if not backup_file.exists():
                logger.error("Backup para rollback não encontrado")
                return
            with zipfile.ZipFile(backup_file, 'r') as zf:
                if 'equipments.db' in zf.namelist():
                    zf.extract('equipments.db', Path(self.app.db_path).parent)
                    logger.info("Banco de dados restaurado do backup")
            logger.info(f"Rollback executado com sucesso a partir de {backup_file}")
            messagebox.showinfo("Rollback Executado",
                                f"Sistema restaurado do backup:\n{backup_file.name}")
        except (zipfile.BadZipFile, IOError) as e:
            logger.critical(f"Falha no rollback: {e}")
            messagebox.showerror("Erro Crítico",
                                 "Falha ao restaurar sistema do backup.\n"
                                 "Contate o suporte técnico imediatamente.")

    def _repair_database(self) -> Dict[str, Any]:
        try:
            with self.app.db_lock:
                self.app.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS equipments
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     type TEXT NOT NULL,
                     brand TEXT,
                     model TEXT,
                     patrimony TEXT,
                     serial TEXT,
                     reused BOOLEAN DEFAULT 0,
                     ticket TEXT,
                     assessment TEXT,
                     photos TEXT,
                     notes TEXT,
                     notes_visible BOOLEAN DEFAULT 0,
                     location TEXT,
                     created_by TEXT,
                     created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                     status TEXT DEFAULT 'Descartado')
                """)
                self.app.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS technicians
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     name TEXT UNIQUE NOT NULL,
                     password TEXT NOT NULL,
                     phone TEXT,
                     signature_path TEXT,
                     is_admin BOOLEAN DEFAULT 0,
                     can_register BOOLEAN DEFAULT 1,
                     can_edit BOOLEAN DEFAULT 1,
                     can_delete BOOLEAN DEFAULT 0,
                     can_generate_reports BOOLEAN DEFAULT 1,
                     can_manage_inventory BOOLEAN DEFAULT 0,
                     can_manage_technicians BOOLEAN DEFAULT 0,
                     can_view_audit BOOLEAN DEFAULT 0,
                     active BOOLEAN DEFAULT 1)
                """)
                self.app.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS inventory
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                     created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                     active BOOLEAN DEFAULT 1,
                     created_by TEXT,
                     photos TEXT)
                """)
                self.app.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS inventory_movements
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     item_id INTEGER NOT NULL,
                     movement_type TEXT NOT NULL,
                     quantity INTEGER NOT NULL,
                     reference TEXT,
                     notes TEXT,
                     performed_by TEXT NOT NULL,
                     performed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                     equipment_id INTEGER,
                     ticket TEXT,
                     chamado_technician TEXT,
                     target_model TEXT,
                     target_brand TEXT,
                     target_serial TEXT,
                     target_patrimony TEXT,
                     FOREIGN KEY(item_id) REFERENCES inventory(id))
                """)
                self.app.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS locations
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     name TEXT UNIQUE NOT NULL,
                     active BOOLEAN DEFAULT 1)
                """)
                self.app.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS custom_types
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     name TEXT UNIQUE NOT NULL,
                     active BOOLEAN DEFAULT 1)
                """)
                self.app.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS system_config
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     config_key TEXT UNIQUE NOT NULL,
                     config_value TEXT NOT NULL)
                """)
                self.app.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS audit_log
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                     username TEXT NOT NULL,
                     windows_user TEXT,
                     action TEXT NOT NULL,
                     details TEXT,
                     affected_id INTEGER,
                     ip_address TEXT)
                """)
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_equipments_status ON equipments(status)")
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_equipments_type ON equipments(type)")
                self.app.cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_equipments_created_at ON equipments(created_at)")
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_equipments_patrimony ON equipments(patrimony)")
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_equipments_serial ON equipments(serial)")
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_inventory_active ON inventory(active)")
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_inventory_item_code ON inventory(item_code)")
                self.app.cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_inventory_movements_item_id ON inventory_movements(item_id)")
                self.app.cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_inventory_movements_performed_at ON inventory_movements(performed_at)")
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp)")
                self.app.cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_username ON audit_log(username)")
                self.app.connection.commit()
            return {'success': True, 'message': 'Estrutura do banco de dados verificada e reparada'}
        except sqlite3.Error as e:
            logger.error(f"Erro no reparo do banco: {e}")
            return {'success': False, 'error': str(e)}

    def _repair_directories(self) -> Dict[str, Any]:
        try:
            required_dirs = [
                "FOTOS", "LAUDOS", "LAUDOS_COMPUTADORES", "LAUDOS_MONITORES",
                "LAUDOS_IMPRESSORAS", "LAUDOS_OUTROS", "RELATORIOS", "PLANILHAS",
                "PDF", "EXPORTADOS", "BACKUP", "BIP", "ASSINATURAS", "ETIQUETAS",
                "LOGS", "TEMPLATES", ".mirror"
            ]
            created = []
            for dir_name in required_dirs:
                dir_path = Path(self.app.base_dir) / dir_name
                if not dir_path.exists():
                    dir_path.mkdir(parents=True, exist_ok=True)
                    created.append(dir_name)
            if created:
                logger.info(f"Diretórios criados: {', '.join(created)}")
            return {'success': True, 'created_dirs': created}
        except (OSError, PermissionError) as e:
            logger.error(f"Erro no reparo de diretórios: {e}")
            return {'success': False, 'error': str(e)}

    def _repair_permissions(self) -> Dict[str, Any]:
        try:
            with self.app.db_lock:
                self.app.cursor.execute("SELECT COUNT(*) FROM technicians WHERE is_admin = 1")
                if self.app.cursor.fetchone()[0] == 0:
                    default_pass = bcrypt.hashpw("[REDACTED_OWNER_PASSWORD]".encode(), bcrypt.gensalt()).decode()
                    self.app.cursor.execute("""
                        INSERT INTO technicians
                        (name, password, is_admin, can_register, can_edit, can_delete,
                         can_generate_reports, can_manage_inventory, can_manage_technicians, can_view_audit, active)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, ("Gabriel", default_pass, True, True, True, True,
                          True, True, True, True, True))
                    logger.info("Administrador padrão (Gabriel) criado durante reparo")
                self.app.cursor.execute("SELECT COUNT(*) FROM technicians WHERE name = ?",
                                        (self.app.technician_name,))
                if self.app.cursor.fetchone()[0] == 0:
                    default_pass = bcrypt.hashpw("[REDACTED_OWNER_PASSWORD]".encode(), bcrypt.gensalt()).decode()
                    self.app.cursor.execute("""
                        INSERT INTO technicians
                        (name, password, can_register, can_edit, can_generate_reports, can_view_audit, active)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (self.app.technician_name, default_pass, True, True, True, False, True))
                    logger.info(f"Técnico padrão '{self.app.technician_name}' criado durante reparo")
                self.app.connection.commit()
            return {'success': True, 'message': 'Permissões de técnicos verificadas e reparadas'}
        except sqlite3.Error as e:
            logger.error(f"Erro no reparo de permissões: {e}")
            return {'success': False, 'error': str(e)}

    def _repair_templates(self) -> Dict[str, Any]:
        try:
            templates_dir = Path(self.app.base_dir) / "TEMPLATES"
            templates_dir.mkdir(exist_ok=True)
            bip_template = templates_dir / "template_bip.xlsx"
            if not bip_template.exists():
                try:
                    from openpyxl import Workbook
                    wb = Workbook()
                    ws = wb.active
                    ws.title = "Template BIP"
                    headers = [
                        "Data de emissão:", "{DATA_EMISSAO}",
                        "Nome requisitante:", "{NOME_TECNICO}",
                        "Tel / Cel:", "{TELEFONE_TECNICO}",
                        "Unidade:", "{LOCAL_DESCARTE}",
                        "Tipo", "Marca", "Modelo", "Patrimônio", "N/S"
                    ]
                    row = 1
                    for i, header in enumerate(headers):
                        ws.cell(row=row, column=i + 1, value=header)
                    wb.save(bip_template)
                    logger.info("Template BIP padrão criado")
                except Exception:
                    with open(bip_template.with_suffix('.txt'), 'w', encoding='utf-8') as f:
                        f.write("Template BIP não disponível. Use o menu Configurações > Carregar Template BIP")
            return {'success': True, 'message': 'Templates verificados e reparados'}
        except (IOError, PermissionError) as e:
            logger.error(f"Erro no reparo de templates: {e}")
            return {'success': False, 'error': str(e)}

    def _repair_mirror(self) -> Dict[str, Any]:
        """Recria o espelho a partir do banco atual, se necessário."""
        try:
            self.app.mirror_manager.create_mirror(force=True)
            return {'success': True, 'message': 'Espelho recriado com sucesso'}
        except Exception as e:
            logger.error(f"Erro ao recriar espelho: {e}")
            return {'success': False, 'error': str(e)}


# =============== SISTEMA DE ESPELHO INTERNO (MIRROR) ===============
class MirrorManager:
    """Gerencia o espelho interno do sistema para recuperação."""

    def __init__(self, app):
        self.app = app
        self.mirror_dir = Path(app.base_dir) / ".mirror"
        self.mirror_dir.mkdir(parents=True, exist_ok=True)
        self.mirror_file = self.mirror_dir / "mirror.zip"

    def autosave_mirror(self, reason: str = ""):
        """Auto-salva o espelho com rate-limit curto (60s).
        Evita criar ZIP a cada commit, mas atende requisito de salvar automaticamente."""
        try:
            if not hasattr(self, "_last_autosave_ts"):
                self._last_autosave_ts = 0.0
            now_ts = time.time()
            if (now_ts - float(self._last_autosave_ts)) < 60.0:
                return
            self._last_autosave_ts = now_ts
            self.create_mirror(force=True, manual=False)
            logger.debug(f"Espelho auto-salvo. Motivo: {reason}")
        except Exception as e:
            logger.warning(f"Falha no autosave do espelho: {e}")

    def create_mirror(self, force: bool = False, manual: bool = False):
        """Cria um espelho (ZIP) do banco de dados e arquivos importantes.
        Se manual=True, verifica se o usuário atual é Gabriel."""
        if manual:
            if not self.app.permission_manager.current_technician or \
                    self.app.permission_manager.current_technician.name != "Gabriel":
                raise PermissionError("Apenas Gabriel pode criar espelhos manualmente.")
        if not force and self.mirror_file.exists():
            age = datetime.now() - datetime.fromtimestamp(self.mirror_file.stat().st_mtime)
            if age.total_seconds() < 3600:
                return
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_path = Path(temp_dir)
                shutil.copy2(self.app.db_path, temp_path / "equipments.db")
                # Metadata do espelho (compatível com BKP ZIP)
                try:
                    meta = {
                        "export_date": datetime.now().isoformat(),
                        "version": getattr(self.app, "version", "unknown"),
                        "base_dir": str(self.app.base_dir),
                        "created_by": getattr(self.app, "technician_name", "") or "",
                        "reason": "manual" if manual else ("force" if force else "auto")
                    }
                    (temp_path / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                                             encoding="utf-8")
                except Exception as e:
                    logger.warning(f"Falha ao escrever metadata do espelho: {e}")

                config_src = Path("system_config.json")
                if config_src.exists():
                    shutil.copy2(config_src, temp_path / "system_config.json")
                important_dirs = ["FOTOS", "ASSINATURAS", "BIP", "ETIQUETAS_AUTO"]
                for d in important_dirs:
                    src = Path(self.app.base_dir) / d
                    if src.exists():
                        shutil.copytree(src, temp_path / d, ignore_dangling_symlinks=True)
                with zipfile.ZipFile(self.mirror_file, 'w', zipfile.ZIP_DEFLATED) as zf:
                    for root, _, files in os.walk(temp_path):
                        for file in files:
                            file_path = Path(root) / file
                            arcname = str(file_path.relative_to(temp_path))
                            zf.write(file_path, arcname)
            logger.info(f"Espelho interno criado em {self.mirror_file}")
        except Exception as e:
            logger.error(f"Erro ao criar espelho interno: {e}")

    def restore_from_mirror(self):
        """Restaura todo o sistema a partir do espelho."""
        if not self.mirror_file.exists():
            raise FileNotFoundError("Arquivo de espelho não encontrado.")
        with tempfile.TemporaryDirectory() as temp_dir:
            with zipfile.ZipFile(self.mirror_file, 'r') as zf:
                safe_extract_zip(zf, temp_dir)
            temp_path = Path(temp_dir)
            db_backup = temp_path / "equipments.db"
            if db_backup.exists():
                shutil.copy2(db_backup, self.app.db_path)
            config_backup = temp_path / "system_config.json"
            if config_backup.exists():
                shutil.copy2(config_backup, "system_config.json")
            for item in temp_path.iterdir():
                if item.is_dir() and item.name in ["FOTOS", "ASSINATURAS", "BIP", "ETIQUETAS_AUTO"]:
                    dst = Path(self.app.base_dir) / item.name
                    if dst.exists():
                        shutil.rmtree(dst)
                    shutil.copytree(item, dst)
        logger.info("Sistema restaurado do espelho interno.")
        self.app.connection.close()
        self.app.connection = sqlite3.connect(self.app.db_path, check_same_thread=False)
        self.app.cursor = self.app.connection.cursor()


# =============== SISTEMA DE PERMISSÕES ROBUSTO ===============
class PermissionManager:
    def __init__(self, app):
        self.app = app
        self.current_technician: Optional[TechnicianData] = None

    def _initialize_default_admin(self):
        try:
            with self.app.db_lock:
                self.app.cursor.execute("SELECT COUNT(*) FROM technicians WHERE name = 'Gabriel'")
                count = self.app.cursor.fetchone()[0]
                if count == 0:
                    logger.info("Criando administrador padrão...")
                    default_password = bcrypt.hashpw("[REDACTED_OWNER_PASSWORD]".encode(), bcrypt.gensalt()).decode()
                    self.app.cursor.execute("""
                        INSERT INTO technicians
                        (name, password, phone, signature_path, is_admin, can_register, can_edit, can_delete,
                         can_generate_reports, can_manage_inventory, can_manage_technicians, can_view_audit, active)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        "Gabriel", default_password, "", "", True, True, True, True,
                        True, True, True, True, True
                    ))
                    self.app.connection.commit()
                    logger.info("Administrador padrão criado com sucesso")
        except sqlite3.Error as e:
            logger.error(f"Erro ao inicializar administrador: {e}")

    def authenticate(self, name: str, password: str) -> bool:
        try:
            with self.app.db_lock:
                self.app.cursor.execute("""
                    SELECT id, name, password, phone, signature_path, is_admin, can_register, can_edit, can_delete,
                           can_generate_reports, can_manage_inventory, can_manage_technicians, can_view_audit, active
                    FROM technicians
                    WHERE name = ? AND active = 1
                """, (name,))
                row = self.app.cursor.fetchone()
            if row:
                stored_hash = row[2]
                if re.match(r'^[a-f0-9]{64}$', stored_hash, re.I):
                    import hashlib
                    if hashlib.sha256(password.encode()).hexdigest() == stored_hash:
                        new_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
                        with self.app.db_lock:
                            self.app.cursor.execute("UPDATE technicians SET password = ? WHERE id = ?",
                                                    (new_hash, row[0]))
                            self.app.connection.commit()
                        logger.info(f"Senha do usuário {name} migrada para bcrypt")
                        stored_hash = new_hash
                    else:
                        logger.warning(f"Senha incorreta para: {name}")
                        return False
                if bcrypt.checkpw(password.encode(), stored_hash.encode()):
                    self.current_technician = TechnicianData(
                        id=row[0], name=row[1], phone=row[3], signature_path=row[4] or "",
                        is_admin=row[5], can_register=row[6], can_edit=row[7], can_delete=row[8],
                        can_generate_reports=row[9], can_manage_inventory=row[10],
                        can_manage_technicians=row[11], can_view_audit=row[12], active=row[13]
                    )
                    self.app.technician_name = name
                    logger.info(f"Técnico autenticado: {name}")
                    return True
                else:
                    logger.warning(f"Senha incorreta para: {name}")
            else:
                logger.warning(f"Técnico não encontrado ou inativo: {name}")
            return False
        except sqlite3.Error as e:
            logger.error(f"Erro na autenticação: {e}")
            return False

    def require_permission(self, permission: str, action_description: str = "") -> bool:
        try:
            with self.app.db_lock:
                self.app.cursor.execute("SELECT COUNT(*) FROM technicians")
                count = self.app.cursor.fetchone()[0]
            if count == 0:
                logger.debug("Modo legacy ativado - permissões desativadas")
                return True
            if not self.current_technician:
                messagebox.showwarning("Acesso Negado", "Faça login para continuar")
                self.app.show_login_dialog()
                return self.current_technician is not None
            if self.current_technician.name == "Gabriel":
                return True
            if permission == 'can_register' and not self.current_technician.can_register:
                msg = f"Você não tem permissão para {action_description or 'cadastrar equipamentos'}"
                messagebox.showerror("Permissão Negada", msg)
                return False
            if permission == 'can_edit' and not self.current_technician.can_edit:
                msg = f"Você não tem permissão para {action_description or 'editar equipamentos'}"
                messagebox.showerror("Permissão Negada", msg)
                return False
            if permission == 'can_delete' and not self.current_technician.can_delete:
                msg = f"Você não tem permissão para {action_description or 'excluir equipamentos'}"
                messagebox.showerror("Permissão Negada", msg)
                return False
            if permission == 'can_generate_reports' and not self.current_technician.can_generate_reports:
                msg = f"Você não tem permissão para {action_description or 'gerar relatórios'}"
                messagebox.showerror("Permissão Negada", msg)
                return False
            if permission == 'can_manage_inventory' and not self.current_technician.can_manage_inventory:
                msg = f"Você não tem permissão para {action_description or 'gerenciar estoque'}"
                messagebox.showerror("Permissão Negada", msg)
                return False
            if permission == 'can_manage_technicians' and not self.current_technician.can_manage_technicians:
                msg = f"Você não tem permissão para {action_description or 'gerenciar técnicos'}"
                messagebox.showerror("Permissão Negada", msg)
                return False
            if permission == 'can_view_audit' and not self.current_technician.can_view_audit:
                msg = f"Você não tem permissão para {action_description or 'visualizar auditoria'}"
                messagebox.showerror("Permissão Negada", msg)
                return False
            return True
        except sqlite3.Error as e:
            logger.error(f"Erro na verificação de permissão: {e}")
            logger.warning("Falha na verificação de permissões - permitindo ação por segurança")
            return True

    def verify_technician_password(self, technician_name: str, password: str) -> bool:
        try:
            with self.app.db_lock:
                self.app.cursor.execute(
                    "SELECT password FROM technicians WHERE name = ? AND active = 1",
                    (technician_name,)
                )
                row = self.app.cursor.fetchone()
            if row:
                return bcrypt.checkpw(password.encode(), row[0].encode())
            return False
        except sqlite3.Error as e:
            logger.error(f"Erro na verificação de senha: {e}")
            return False

    def select_technician_with_password(self, title: str = "Autenticação") -> Optional[str]:
        dialog = tk.Toplevel(self.app.root)
        dialog.title(title)
        dialog.geometry("400x220")
        dialog.transient(self.app.root)
        dialog.grab_set()
        main_frame = ttk.Frame(dialog, padding=15)
        main_frame.pack(fill='both', expand=True)
        ttk.Label(main_frame, text="Selecione o técnico:").pack(anchor='w', pady=5)
        with self.app.db_lock:
            self.app.cursor.execute("SELECT name FROM technicians WHERE active = 1 ORDER BY name")
            technicians = [row[0] for row in self.app.cursor.fetchall()]
        tech_var = tk.StringVar()
        tech_combo = ttk.Combobox(main_frame, textvariable=tech_var, values=technicians, state='readonly', width=30)
        tech_combo.pack(fill='x', pady=5)
        ttk.Label(main_frame, text="Senha:").pack(anchor='w', pady=5)
        pass_var = tk.StringVar()
        pass_entry = ttk.Entry(main_frame, textvariable=pass_var, show='*', width=30)
        pass_entry.pack(fill='x', pady=5)
        result = [None]

        def confirm():
            tech = tech_var.get().strip()
            pwd = pass_var.get()
            if not tech or not pwd:
                messagebox.showwarning("Aviso", "Preencha todos os campos.")
                return
            if self.verify_technician_password(tech, pwd):
                result[0] = tech
                dialog.destroy()
            else:
                messagebox.showerror("Erro", "Senha incorreta ou técnico inativo.")

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=15)
        ttk.Button(btn_frame, text="Confirmar", command=confirm).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Cancelar", command=dialog.destroy).pack(side='left', padx=5)
        pass_entry.bind('<Return>', lambda e: confirm())
        dialog.wait_window()
        return result[0]

    def show_permissions_manager(self):
        if not self.require_permission('can_manage_technicians', 'gerenciar técnicos'):
            return
        dialog = tk.Toplevel(self.app.root)
        dialog.title("Gerenciar Permissões de Técnicos")
        dialog.geometry("1000x600")
        dialog.transient(self.app.root)
        dialog.grab_set()
        main_frame = ttk.Frame(dialog)
        main_frame.pack(fill='both', expand=True, padx=10, pady=10)
        columns = ('id', 'name', 'phone', 'signature', 'admin', 'register', 'edit', 'delete', 'reports', 'inventory',
                   'manage_tech', 'view_audit')
        tree = ttk.Treeview(main_frame, columns=columns, show='headings', height=15)
        headers = [
            ('ID', 50), ('Nome', 180), ('Telefone', 100), ('Assinatura', 80),
            ('Admin', 60), ('Cadastrar', 80), ('Editar', 80), ('Excluir', 80),
            ('Relatórios', 80), ('Estoque', 80), ('Ger.Técnicos', 100), ('Ver Auditoria', 100)
        ]
        for col, (text, width) in zip(columns, headers):
            tree.heading(col, text=text)
            tree.column(col, width=width, anchor='center')
        try:
            with self.app.db_lock:
                self.app.cursor.execute("""
                    SELECT id, name, phone, signature_path, is_admin, can_register, can_edit, can_delete,
                           can_generate_reports, can_manage_inventory, can_manage_technicians, can_view_audit
                    FROM technicians
                    ORDER BY is_admin DESC, name
                """)
                for row in self.app.cursor.fetchall():
                    values = (
                        row[0], row[1], row[2] or '', '✓' if row[3] else '✗',
                        '✓' if row[4] else '✗', '✓' if row[5] else '✗', '✓' if row[6] else '✗', '✓' if row[7] else '✗',
                        '✓' if row[8] else '✗', '✓' if row[9] else '✗', '✓' if row[10] else '✗', '✓' if row[11] else '✗'
                    )
                    tree.insert('', 'end', values=values, tags=('admin' if row[4] else 'user'))
            tree.tag_configure('admin', background='#e8f4f8')
            vsb = ttk.Scrollbar(main_frame, orient='vertical', command=tree.yview)
            hsb = ttk.Scrollbar(main_frame, orient='horizontal', command=tree.xview)
            tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
            tree.pack(side='left', fill='both', expand=True)
            vsb.pack(side='right', fill='y')
            hsb.pack(side='bottom', fill='x')
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar técnicos: {e}")
            messagebox.showerror("Erro", f"Erro ao carregar técnicos: {str(e)}")
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(fill='x', padx=10, pady=10)

        def add_technician():
            add_dialog = tk.Toplevel(dialog)
            add_dialog.title("Adicionar Novo Técnico")
            add_dialog.geometry("500x450")
            add_dialog.transient(dialog)
            add_dialog.grab_set()
            ttk.Label(add_dialog, text="Nome do Técnico:").pack(pady=(10, 0))
            name_var = tk.StringVar()
            name_entry = ttk.Entry(add_dialog, textvariable=name_var, width=40)
            name_entry.pack(pady=5)
            ttk.Label(add_dialog, text="Senha:").pack(pady=(10, 0))
            pass_var = tk.StringVar()
            pass_entry = ttk.Entry(add_dialog, textvariable=pass_var, show='*', width=40)
            pass_entry.pack(pady=5)
            ttk.Label(add_dialog, text="Confirmar Senha:").pack(pady=(10, 0))
            pass2_var = tk.StringVar()
            pass2_entry = ttk.Entry(add_dialog, textvariable=pass2_var, show='*', width=40)
            pass2_entry.pack(pady=5)
            ttk.Label(add_dialog, text="Telefone (opcional):").pack(pady=(10, 0))
            phone_var = tk.StringVar()
            ttk.Entry(add_dialog, textvariable=phone_var, width=40).pack(pady=5)
            ttk.Label(add_dialog, text="Assinatura/Rubrica (imagem):").pack(pady=(10, 0))
            sig_frame = ttk.Frame(add_dialog)
            sig_frame.pack(fill='x', padx=10, pady=5)
            signature_var = tk.StringVar()
            sig_entry = ttk.Entry(sig_frame, textvariable=signature_var, width=30)
            sig_entry.pack(side='left', fill='x', expand=True)
            ttk.Button(sig_frame, text="Selecionar...",
                       command=lambda: self._select_signature_file(signature_var)).pack(side='right', padx=5)
            is_admin_var = tk.BooleanVar()
            ttk.Checkbutton(add_dialog, text="É Administrador", variable=is_admin_var).pack(pady=10)

            def save_new_technician():
                name = name_var.get().strip()
                password = pass_var.get()
                password2 = pass2_var.get()
                phone = phone_var.get().strip()
                signature = signature_var.get().strip()
                if not name:
                    messagebox.showwarning("Aviso", "Nome é obrigatório")
                    return
                if not password or not password2:
                    messagebox.showwarning("Aviso", "Senha é obrigatória")
                    return
                if password != password2:
                    messagebox.showwarning("Aviso", "Senhas não conferem")
                    return
                password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
                try:
                    with self.app.db_lock:
                        self.app.cursor.execute("SELECT COUNT(*) FROM technicians WHERE name = ?", (name,))
                        if self.app.cursor.fetchone()[0] > 0:
                            messagebox.showerror("Erro", "Já existe um técnico com este nome")
                            return
                        self.app.cursor.execute("""
                            INSERT INTO technicians
                            (name, password, phone, signature_path, is_admin, can_register, can_edit, can_delete,
                             can_generate_reports, can_manage_inventory, can_manage_technicians, can_view_audit, active)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (
                            name, password_hash, phone, signature, is_admin_var.get(),
                            True, True, False,
                            True, False, False, False, True
                        ))
                        self.app.connection.commit()
                    messagebox.showinfo("Sucesso", f"Técnico '{name}' adicionado com sucesso!")
                    add_dialog.destroy()
                    dialog.destroy()
                    self.show_permissions_manager()
                except sqlite3.Error as e:
                    logger.error(f"Erro ao adicionar técnico: {e}")
                    messagebox.showerror("Erro", f"Erro ao adicionar técnico: {str(e)}")

            btn_frame = ttk.Frame(add_dialog)
            btn_frame.pack(fill='x', padx=10, pady=10)
            ttk.Button(btn_frame, text="Salvar", command=save_new_technician,
                       style='Modern.TButton').pack(side='left', padx=5)
            ttk.Button(btn_frame, text="Cancelar", command=add_dialog.destroy,
                       style='Modern.TButton').pack(side='right', padx=5)

        def edit_permissions():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("Aviso", "Selecione um técnico para editar permissões")
                return
            item = tree.item(selection[0])
            tech_id = item['values'][0]
            tech_name = item['values'][1]
            if tech_name == "Gabriel":
                self._edit_gabriel_only(tech_id, tech_name, dialog)
                return
            edit_dialog = tk.Toplevel(dialog)
            edit_dialog.title(f"Editar Permissões: {tech_name}")
            edit_dialog.geometry("500x600")
            edit_dialog.transient(dialog)
            edit_dialog.grab_set()
            is_admin_var = tk.BooleanVar()
            can_register_var = tk.BooleanVar()
            can_edit_var = tk.BooleanVar()
            can_delete_var = tk.BooleanVar()
            can_reports_var = tk.BooleanVar()
            can_inventory_var = tk.BooleanVar()
            can_manage_tech_var = tk.BooleanVar()
            can_view_audit_var = tk.BooleanVar()
            phone_var = tk.StringVar()
            signature_var = tk.StringVar()
            try:
                with self.app.db_lock:
                    self.app.cursor.execute("""
                        SELECT phone, signature_path, is_admin, can_register, can_edit, can_delete,
                               can_generate_reports, can_manage_inventory, can_manage_technicians, can_view_audit
                        FROM technicians
                        WHERE id = ?
                    """, (tech_id,))
                    perms = self.app.cursor.fetchone()
                if perms:
                    phone_var.set(perms[0] or "")
                    signature_var.set(perms[1] or "")
                    is_admin_var.set(perms[2])
                    can_register_var.set(perms[3])
                    can_edit_var.set(perms[4])
                    can_delete_var.set(perms[5])
                    can_reports_var.set(perms[6])
                    can_inventory_var.set(perms[7])
                    can_manage_tech_var.set(perms[8])
                    can_view_audit_var.set(perms[9])
            except sqlite3.Error as e:
                logger.error(f"Erro ao carregar permissões: {e}")
            info_frame = ttk.LabelFrame(edit_dialog, text="Informações Pessoais")
            info_frame.pack(fill='x', padx=10, pady=5)
            ttk.Label(info_frame, text="Telefone:").grid(row=0, column=0, sticky='w', padx=5, pady=5)
            ttk.Entry(info_frame, textvariable=phone_var, width=30).grid(row=0, column=1, padx=5, pady=5)
            ttk.Label(info_frame, text="Assinatura:").grid(row=1, column=0, sticky='w', padx=5, pady=5)
            sig_frame = ttk.Frame(info_frame)
            sig_frame.grid(row=1, column=1, sticky='ew', padx=5, pady=5)
            sig_entry = ttk.Entry(sig_frame, textvariable=signature_var, width=25)
            sig_entry.pack(side='left', fill='x', expand=True)
            ttk.Button(sig_frame, text="Selecionar...",
                       command=lambda: self._select_signature_file(signature_var)).pack(side='right', padx=5)
            perm_frame = ttk.LabelFrame(edit_dialog, text="Permissões")
            perm_frame.pack(fill='both', expand=True, padx=10, pady=10)
            ttk.Checkbutton(perm_frame, text="É Administrador (todas as permissões)",
                            variable=is_admin_var).pack(anchor='w', padx=5, pady=5)
            ttk.Checkbutton(perm_frame, text="Pode cadastrar equipamentos",
                            variable=can_register_var).pack(anchor='w', padx=5, pady=2)
            ttk.Checkbutton(perm_frame, text="Pode editar equipamentos",
                            variable=can_edit_var).pack(anchor='w', padx=5, pady=2)
            ttk.Checkbutton(perm_frame, text="Pode excluir equipamentos",
                            variable=can_delete_var).pack(anchor='w', padx=5, pady=2)
            ttk.Checkbutton(perm_frame, text="Pode gerar relatórios",
                            variable=can_reports_var).pack(anchor='w', padx=5, pady=2)
            ttk.Checkbutton(perm_frame, text="Pode gerenciar estoque",
                            variable=can_inventory_var).pack(anchor='w', padx=5, pady=2)
            ttk.Checkbutton(perm_frame, text="Pode gerenciar técnicos",
                            variable=can_manage_tech_var).pack(anchor='w', padx=5, pady=2)
            ttk.Checkbutton(perm_frame, text="Pode visualizar auditoria",
                            variable=can_view_audit_var).pack(anchor='w', padx=5, pady=2)
            btn_frame = ttk.Frame(edit_dialog)
            btn_frame.pack(fill='x', padx=10, pady=10)

            def save_permissions():
                try:
                    with self.app.db_lock:
                        self.app.cursor.execute("""
                            UPDATE technicians
                            SET phone = ?,
                                signature_path = ?,
                                is_admin = ?,
                                can_register = ?,
                                can_edit = ?,
                                can_delete = ?,
                                can_generate_reports = ?,
                                can_manage_inventory = ?,
                                can_manage_technicians = ?,
                                can_view_audit = ?
                            WHERE id = ?
                        """, (
                            phone_var.get(), signature_var.get(),
                            is_admin_var.get(), can_register_var.get(), can_edit_var.get(),
                            can_delete_var.get(), can_reports_var.get(),
                            can_inventory_var.get(), can_manage_tech_var.get(), can_view_audit_var.get(),
                            tech_id
                        ))
                        self.app.connection.commit()
                    messagebox.showinfo("Sucesso", "Permissões atualizadas com sucesso!")
                    edit_dialog.destroy()
                    dialog.destroy()
                    self.show_permissions_manager()
                except sqlite3.Error as e:
                    logger.error(f"Erro ao salvar permissões: {e}")
                    messagebox.showerror("Erro", f"Erro ao salvar permissões: {str(e)}")

            ttk.Button(btn_frame, text="Salvar", command=save_permissions,
                       style='Modern.TButton').pack(side='left', padx=5)
            ttk.Button(btn_frame, text="Cancelar", command=edit_dialog.destroy,
                       style='Modern.TButton').pack(side='left', padx=5)

        def delete_technician():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("Aviso", "Selecione um técnico para remover.")
                return
            item = tree.item(selection[0])
            tech_name = item['values'][1]
            if tech_name == "Gabriel":
                messagebox.showerror("Erro", "O usuário Gabriel não pode ser removido.")
                return
            if messagebox.askyesno("Confirmar", f"Tem certeza que deseja remover o técnico '{tech_name}'?"):
                try:
                    with self.app.db_lock:
                        self.app.cursor.execute("DELETE FROM technicians WHERE name = ?", (tech_name,))
                        self.app.connection.commit()
                    messagebox.showinfo("Sucesso", "Técnico removido com sucesso!")
                    dialog.destroy()
                    self.show_permissions_manager()
                except sqlite3.Error as e:
                    logger.error(f"Erro ao remover técnico: {e}")
                    messagebox.showerror("Erro", f"Erro ao remover técnico: {str(e)}")

        ttk.Button(btn_frame, text="Adicionar Técnico", command=add_technician,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Editar Permissões", command=edit_permissions,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Remover", command=delete_technician,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Fechar", command=dialog.destroy,
                   style='Modern.TButton').pack(side='right', padx=5)

    def _edit_gabriel_only(self, tech_id, tech_name, parent_dialog):
        """Apenas editar telefone e assinatura de Gabriel."""
        dialog = tk.Toplevel(parent_dialog)
        dialog.title(f"Editar {tech_name} (somente dados pessoais)")
        dialog.geometry("500x250")
        dialog.transient(parent_dialog)
        dialog.grab_set()
        with self.app.db_lock:
            self.app.cursor.execute("SELECT phone, signature_path FROM technicians WHERE id = ?", (tech_id,))
            row = self.app.cursor.fetchone()
        phone_var = tk.StringVar(value=row[0] or "")
        signature_var = tk.StringVar(value=row[1] or "")
        main_frame = ttk.Frame(dialog, padding=10)
        main_frame.pack(fill='both', expand=True)
        ttk.Label(main_frame, text="Telefone:").grid(row=0, column=0, sticky='w', pady=5)
        ttk.Entry(main_frame, textvariable=phone_var, width=30).grid(row=0, column=1, pady=5)
        ttk.Label(main_frame, text="Assinatura:").grid(row=1, column=0, sticky='w', pady=5)
        sig_frame = ttk.Frame(main_frame)
        sig_frame.grid(row=1, column=1, sticky='ew', pady=5)
        sig_entry = ttk.Entry(sig_frame, textvariable=signature_var, width=25)
        sig_entry.pack(side='left', fill='x', expand=True)
        ttk.Button(sig_frame, text="Selecionar...",
                   command=lambda: self._select_signature_file(signature_var)).pack(side='right', padx=5)
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=2, column=0, columnspan=2, pady=20)

        def save_gabriel():
            try:
                with self.app.db_lock:
                    self.app.cursor.execute("UPDATE technicians SET phone = ?, signature_path = ? WHERE id = ?",
                                            (phone_var.get(), signature_var.get(), tech_id))
                    self.app.connection.commit()
                messagebox.showinfo("Sucesso", "Dados de Gabriel atualizados!")
                dialog.destroy()
                parent_dialog.destroy()
                self.show_permissions_manager()
            except sqlite3.Error as e:
                logger.error(f"Erro ao salvar Gabriel: {e}")
                messagebox.showerror("Erro", f"Erro: {str(e)}")

        ttk.Button(btn_frame, text="Salvar", command=save_gabriel).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Cancelar", command=dialog.destroy).pack(side='left', padx=5)

    def _select_signature_file(self, var):
        file_path = filedialog.askopenfilename(
            title="Selecionar Imagem de Assinatura",
            filetypes=[("Imagens", "*.jpg *.jpeg *.png *.bmp"), ("Todos", "*.*")]
        )
        if file_path:
            var.set(file_path)


# =============== CLASSES DE DADOS ESTRUTURADOS ===============
class EquipmentStatus(Enum):
    ATIVO = "Ativo"
    DESCARTADO = "Descartado"
    MANUTENCAO = "Em Manutenção"
    REAPROVEITADO = "Reaproveitado"


@dataclass
class EquipmentData:
    id: Optional[int] = None
    type: str = ""
    brand: str = ""
    model: str = ""
    patrimony: str = ""
    serial: str = ""
    reused: bool = False
    ticket: str = ""
    assessment: str = ""
    photos: str = ""
    notes: str = ""
    notes_visible: bool = False
    location: str = ""
    technician: str = ""
    created_at: Optional[str] = None
    status: EquipmentStatus = EquipmentStatus.DESCARTADO


@dataclass
class TechnicianData:
    id: Optional[int] = None
    name: str = ""
    password_hash: str = ""
    phone: str = ""
    signature_path: str = ""
    is_admin: bool = False
    can_register: bool = True
    can_edit: bool = True
    can_delete: bool = False
    can_generate_reports: bool = True
    can_manage_inventory: bool = False
    can_manage_technicians: bool = False
    can_view_audit: bool = False
    active: bool = True


@dataclass
class SystemConfig:
    default_technician: str = "Gabriel Leandro Cabral de Oliveira"
    date_format: str = "%d/%m/%Y"
    confirm_delete: bool = True
    confirm_exit: bool = True
    zebra_printer_name: str = "Zebra_Technologies"
    bip_template_path: Optional[str] = None
    assessment_template_path: Optional[str] = None
    auto_print_enabled: bool = True
    label_width: int = 799
    label_height: int = 1200
    label_orientation: str = "auto"
    server_hostname: str = ""
    use_network_storage: bool = False
    printer_type: str = "usb"
    printer_ip: str = ""
    printer_port: int = 9100
    local_base_path: str = ""
    backup_external_path: str = ""


# =============== VERIFICAÇÃO DE DEPENDÊNCIAS ===============
class DependencyChecker:
    """Verifica e reporta status das dependências do sistema"""

    def __init__(self):
        self.dependencies = {
            'sqlite3': True,
            'tkinter': True,
            'python-docx': False,
            'openpyxl': False,
            'reportlab': False,
            'Pillow': False,
            'qrcode': False,
            'python-barcode': False,
            'pywin32': False,
            'xlrd': False,
            'xlwt': False,
            'xlutils': False,
            'bcrypt': True,
            'wmi': False,
        }
        self._check_dependencies()

    def _check_dependencies(self):
        try:
            from docx import Document
            self.dependencies['python-docx'] = True
        except ImportError:
            logger.warning("python-docx não instalado - Relatórios Word desabilitados")
        try:
            from openpyxl import Workbook
            self.dependencies['openpyxl'] = True
        except ImportError:
            logger.warning("openpyxl não instalado - Relatórios Excel desabilitados")
        try:
            from reportlab.pdfgen import canvas
            self.dependencies['reportlab'] = True
        except ImportError:
            logger.warning("reportlab não instalado - Relatórios PDF desabilitados")
        try:
            from PIL import Image, ImageTk
            self.dependencies['Pillow'] = True
        except ImportError:
            logger.warning("Pillow não instalado - Funcionalidades de imagem limitadas")
        try:
            import qrcode
            self.dependencies['qrcode'] = True
        except ImportError:
            logger.warning("qrcode não instalado - Geração de QR Code desabilitada")
        try:
            import barcode
            self.dependencies['python-barcode'] = True
        except ImportError:
            logger.warning("python-barcode não instalado - Geração de código de barras limitada")
        try:
            import win32print
            self.dependencies['pywin32'] = True
        except ImportError:
            if platform.system() == 'Windows':
                logger.warning("pywin32 não instalado - Impressão direta desabilitada (usará modo fallback)")
        try:
            import xlrd
            self.dependencies['xlrd'] = True
        except ImportError:
            logger.warning("xlrd não instalado - Templates .xls não suportados")
        try:
            import xlwt
            self.dependencies['xlwt'] = True
        except ImportError:
            logger.warning("xlwt não instalado - Templates .xls não suportados")
        try:
            from xlutils.copy import copy
            self.dependencies['xlutils'] = True
        except ImportError:
            logger.warning("xlutils não instalado - Templates .xls não suportados")
        try:
            import wmi
            self.dependencies['wmi'] = True
        except ImportError:
            logger.warning("wmi não instalado - Detecção avançada de impressoras desabilitada")

    def get_status(self) -> str:
        status_lines = ["=== STATUS DAS DEPENDÊNCIAS ==="]
        for dep, status in self.dependencies.items():
            status_lines.append(f"{'✅' if status else '❌'} {dep}: {'OK' if status else 'FALTANDO'}")
        status_lines.append("===============================")
        return "\n".join(status_lines)

    def has_critical_missing(self) -> bool:
        return not (self.dependencies['sqlite3'] and self.dependencies['tkinter'])


# =============== CLASSE PRINCIPAL DO SISTEMA ===============
class ModernEquipmentControlApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Controle de Equipamentos Descartados - TI")
        self.root.geometry("1000x750")
        self.root.configure(bg='#f0f0f0')

        self.base_dir = None
        self.db_path = None
        self.template_path = None
        self.bip_template_path = None
        self.technician_name = "Gabriel Leandro Cabral de Oliveira"

        self.db_lock = threading.Lock()
        self.config = SystemConfig()

        self.dependency_checker = DependencyChecker()

        self._load_system_config()
        self.base_dir = self.setup_base_directory()
        self.db_path = str(Path(self.base_dir) / "equipments.db")

        self.setup_database()
        self.permission_manager = PermissionManager(self)
        self.auto_repair = AutoRepairSystem(self)
        self.merge_manager = MergeManager(self)
        self.zebra_printer = ZebraPrinterManager(self)
        self.warranty_scraper = WarrantyScraper()
        self.audit_logger = AuditLogger(self)
        self.mirror_manager = MirrorManager(self)

        self.photo_paths = []
        self.locations = []
        self.custom_equipment_types = []
        self.default_assessments = {}

        self._load_system_config_remaining()
        self.configure_styles()
        self.load_locations()
        self.load_custom_equipment_types()
        self.load_default_assessments()

        self.create_menu()
        self.create_notebook()
        self.setup_tabs()

        self.permission_manager._initialize_default_admin()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.run_initial_diagnosis()
        if self.config.use_network_storage and self.config.server_hostname:
            self._check_network_path_async()
        logger.info("Sistema inicializado com sucesso - Versão 5.5 Enterprise (merge .zip e auditoria ampliada)")

    def _check_network_path_async(self):
        def check():
            try:
                test_path = Path(f"\\\\{self.config.server_hostname}\\LAUDO")
                if not test_path.exists():
                    logger.warning(f"Compartilhamento de rede não acessível: {test_path}")
                    self.root.after(0, lambda: messagebox.showwarning(
                        "Aviso de Rede",
                        f"O compartilhamento de rede {test_path} não está acessível.\n"
                        "O sistema continuará usando o armazenamento local.\n"
                        "Verifique a conexão com o servidor."
                    ))
            except Exception as e:
                logger.error(f"Erro ao verificar caminho de rede: {e}")

        threading.Thread(target=check, daemon=True).start()

    def setup_base_directory(self) -> str:
        if self.config.server_hostname and self.config.use_network_storage:
            base_dir = Path(f"\\\\{self.config.server_hostname}\\LAUDO")
            logger.info(f"Usando armazenamento em rede: {base_dir}")
        else:
            base_dir = None
            if WIN32_AVAILABLE and WIN32FILE_AVAILABLE:
                try:
                    drives = win32api.GetLogicalDriveStrings().split('\x00')[:-1]
                    fixed_drives = []
                    for drive in drives:
                        try:
                            drive_type = GetDriveType(drive)
                            if drive_type == DRIVE_FIXED:
                                fixed_drives.append(drive)
                        except:
                            continue
                    if len(fixed_drives) > 1:
                        selected = filedialog.askdirectory(
                            title="Selecione o disco para criar a pasta LAUDO",
                            initialdir=fixed_drives[0]
                        )
                        if selected:
                            base_dir = Path(selected) / "LAUDO"
                        else:
                            base_dir = Path(fixed_drives[0]) / "LAUDO"
                    elif fixed_drives:
                        base_dir = Path(fixed_drives[0]) / "LAUDO"
                except Exception as e:
                    logger.warning(f"Erro na seleção de drive: {e}. Usando fallback.")
                    base_dir = Path("C:\\LAUDO")
            else:
                base_dir = Path("C:\\LAUDO")
        if not base_dir:
            if getattr(sys, 'frozen', False):
                base_dir = Path(sys.executable).parent
            else:
                base_dir = Path(__file__).parent
        data_dir = base_dir / "TI_Data"
        data_dir.mkdir(parents=True, exist_ok=True)
        required_dirs = [
            "FOTOS", "LAUDOS", "LAUDOS_COMPUTADORES", "LAUDOS_MONITORES",
            "LAUDOS_IMPRESSORAS", "LAUDOS_OUTROS", "RELATORIOS", "PLANILHAS",
            "PDF", "EXPORTADOS", "BACKUP", "BIP", "ASSINATURAS", "ETIQUETAS",
            "LOGS", "TEMPLATES", ".mirror"
        ]
        for dir_name in required_dirs:
            (data_dir / dir_name).mkdir(parents=True, exist_ok=True)
        logger.info(f"Diretório base configurado: {data_dir}")
        return str(data_dir)

    def _load_system_config(self):
        try:
            with self.db_lock:
                config_file = Path("system_config.json")
                if config_file.exists():
                    with open(config_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        self.config.server_hostname = data.get('server_hostname', '')
                        self.config.use_network_storage = data.get('use_network_storage', False)
        except (IOError, json.JSONDecodeError) as e:
            logger.warning(f"Erro ao carregar configuração de servidor: {e}")

    def _load_system_config_remaining(self):
        try:
            with self.db_lock:
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'default_technician'")
                row = self.cursor.fetchone()
                if row:
                    self.config.default_technician = row[0]
                    self.technician_name = row[0]
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'bip_template_path'")
                row = self.cursor.fetchone()
                if row and Path(row[0]).exists():
                    self.config.bip_template_path = row[0]
                    self.bip_template_path = row[0]
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'auto_print_enabled'")
                row = self.cursor.fetchone()
                if row:
                    self.config.auto_print_enabled = row[0] == '1'
                else:
                    self.config.auto_print_enabled = True
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'label_width'")
                row = self.cursor.fetchone()
                if row:
                    self.config.label_width = int(row[0])
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'label_height'")
                row = self.cursor.fetchone()
                if row:
                    self.config.label_height = int(row[0])
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'label_orientation'")
                row = self.cursor.fetchone()
                if row:
                    self.config.label_orientation = row[0]
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'server_hostname'")
                row = self.cursor.fetchone()
                if row:
                    self.config.server_hostname = row[0]
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'use_network_storage'")
                row = self.cursor.fetchone()
                if row:
                    self.config.use_network_storage = row[0] == '1'
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'printer_type'")
                row = self.cursor.fetchone()
                if row:
                    self.config.printer_type = row[0]
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'printer_ip'")
                row = self.cursor.fetchone()
                if row:
                    self.config.printer_ip = row[0]
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'printer_port'")
                row = self.cursor.fetchone()
                if row:
                    self.config.printer_port = int(row[0])
                self.cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'backup_external_path'")
                row = self.cursor.fetchone()
                if row:
                    self.config.backup_external_path = row[0]
                self.zebra_printer.auto_print_enabled = self.config.auto_print_enabled
                self.zebra_printer.configure_label_size(self.config.label_width, self.config.label_height)
                self.zebra_printer.orientation = LabelOrientation(self.config.label_orientation)
                self.zebra_printer.printer_type = PrinterType(self.config.printer_type)
                self.zebra_printer.printer_ip = self.config.printer_ip
                self.zebra_printer.printer_port = self.config.printer_port
        except (sqlite3.Error, ValueError) as e:
            logger.warning(f"Erro ao carregar configurações restantes: {e}")

    def configure_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Modern.TFrame', background='#f0f0f0')
        style.configure('Modern.TLabelframe', background='#f0f0f0', relief='groove')
        style.configure('Modern.TLabelframe.Label', background='#f0f0f0', font=('Arial', 10, 'bold'))
        style.configure('Modern.TButton', font=('Arial', 9), padding=5)
        style.configure('Modern.TEntry', fieldbackground='white')
        style.configure('Modern.TCombobox', fieldbackground='white')
        style.configure('Treeview', rowheight=25, font=('Arial', 9))
        style.configure('Treeview.Heading', font=('Arial', 9, 'bold'))
        style.map('Treeview', background=[('selected', '#3498db')], foreground=[('selected', 'white')])

    def setup_database(self):
        try:
            self.connection = sqlite3.connect(self.db_path, check_same_thread=False)
            self.cursor = self.connection.cursor()

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS equipments
                (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 type TEXT NOT NULL,
                 brand TEXT,
                 model TEXT,
                 patrimony TEXT,
                 serial TEXT,
                 reused BOOLEAN DEFAULT 0,
                 ticket TEXT,
                 assessment TEXT,
                 photos TEXT,
                 notes TEXT,
                 notes_visible BOOLEAN DEFAULT 0,
                 location TEXT,
                 created_by TEXT,
                 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                 status TEXT DEFAULT 'Descartado')
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS technicians
                (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 name TEXT UNIQUE NOT NULL,
                 password TEXT NOT NULL,
                 phone TEXT,
                 signature_path TEXT,
                 is_admin BOOLEAN DEFAULT 0,
                 can_register BOOLEAN DEFAULT 1,
                 can_edit BOOLEAN DEFAULT 1,
                 can_delete BOOLEAN DEFAULT 0,
                 can_generate_reports BOOLEAN DEFAULT 1,
                 can_manage_inventory BOOLEAN DEFAULT 0,
                 can_manage_technicians BOOLEAN DEFAULT 0,
                 can_view_audit BOOLEAN DEFAULT 0,
                 active BOOLEAN DEFAULT 1)
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS inventory
                (id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                 active BOOLEAN DEFAULT 1,
                 created_by TEXT,
                 photos TEXT)
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS inventory_movements
                (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 item_id INTEGER NOT NULL,
                 movement_type TEXT NOT NULL,
                 quantity INTEGER NOT NULL,
                 reference TEXT,
                 notes TEXT,
                 performed_by TEXT NOT NULL,
                 performed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                 equipment_id INTEGER,
                 ticket TEXT,
                 chamado_technician TEXT,
                 target_model TEXT,
                 target_brand TEXT,
                 target_serial TEXT,
                 target_patrimony TEXT,
                 FOREIGN KEY(item_id) REFERENCES inventory(id))
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS locations
                (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 name TEXT UNIQUE NOT NULL,
                 active BOOLEAN DEFAULT 1)
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS custom_types
                (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 name TEXT UNIQUE NOT NULL,
                 active BOOLEAN DEFAULT 1)
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS system_config
                (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 config_key TEXT UNIQUE NOT NULL,
                 config_value TEXT NOT NULL)
            """)

            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS audit_log
                (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                 username TEXT NOT NULL,
                 windows_user TEXT,
                 action TEXT NOT NULL,
                 details TEXT,
                 affected_id INTEGER,
                 ip_address TEXT)
            """)

            self._migrate_database_schema()

            self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_equipments_status ON equipments(status)")
            self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_equipments_type ON equipments(type)")
            self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_equipments_created_at ON equipments(created_at)")
            self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_equipments_patrimony ON equipments(patrimony)")
            self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_equipments_serial ON equipments(serial)")
            self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_inventory_active ON inventory(active)")
            self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_inventory_item_code ON inventory(item_code)")
            self.cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_inventory_movements_item_id ON inventory_movements(item_id)")
            self.cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_inventory_movements_performed_at ON inventory_movements(performed_at)")
            self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp)")
            self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_username ON audit_log(username)")

            self.connection.commit()
            logger.info("Banco de dados configurado com sucesso")
        except sqlite3.Error as e:
            logger.critical(f"Erro fatal ao configurar banco de dados: {e}")
            messagebox.showerror("Erro Crítico",
                                 f"Não foi possível configurar o banco de dados:\n{str(e)}\n\n"
                                 "O sistema será encerrado.")
            self.root.quit()
            sys.exit(1)

    def _migrate_database_schema(self):
        try:
            # ===== EQUIPMENTS =====
            self.cursor.execute("PRAGMA table_info(equipments)")
            eq_columns = [col[1] for col in self.cursor.fetchall()]
            if 'serial' not in eq_columns:
                self.cursor.execute("ALTER TABLE equipments ADD COLUMN serial TEXT")
                logger.info("Coluna 'serial' adicionada à tabela equipments")
            if 'status' not in eq_columns:
                self.cursor.execute("ALTER TABLE equipments ADD COLUMN status TEXT DEFAULT 'Descartado'")
                logger.info("Coluna 'status' adicionada à tabela equipments")
            if 'ticket' not in eq_columns:
                self.cursor.execute("ALTER TABLE equipments ADD COLUMN ticket TEXT")
                logger.info("Coluna 'ticket' adicionada à tabela equipments")

            # ===== TECHNICIANS =====
            self.cursor.execute("PRAGMA table_info(technicians)")
            tech_columns = [col[1] for col in self.cursor.fetchall()]
            tech_required = [
                ('password', 'TEXT NOT NULL DEFAULT ""'),
                ('signature_path', 'TEXT'),
                ('is_admin', 'BOOLEAN DEFAULT 0'),
                ('can_register', 'BOOLEAN DEFAULT 1'),
                ('can_edit', 'BOOLEAN DEFAULT 1'),
                ('can_delete', 'BOOLEAN DEFAULT 0'),
                ('can_generate_reports', 'BOOLEAN DEFAULT 1'),
                ('can_manage_inventory', 'BOOLEAN DEFAULT 0'),
                ('can_manage_technicians', 'BOOLEAN DEFAULT 0'),
                ('can_view_audit', 'BOOLEAN DEFAULT 0'),
                ('active', 'BOOLEAN DEFAULT 1')
            ]
            for col, col_type in tech_required:
                if col not in tech_columns:
                    self.cursor.execute(f"ALTER TABLE technicians ADD COLUMN {col} {col_type}")
                    logger.info(f"Coluna '{col}' adicionada à tabela technicians")

            # ===== INVENTORY =====
            self.cursor.execute("PRAGMA table_info(inventory)")
            inv_columns = [col[1] for col in self.cursor.fetchall()]
            if 'item_code' not in inv_columns:
                self.cursor.execute("""
                    CREATE TABLE IF NOT EXISTS inventory_new
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                     created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                     active BOOLEAN DEFAULT 1,
                     created_by TEXT,
                     photos TEXT)
                """)
                self.cursor.execute("""
                    INSERT OR IGNORE INTO inventory_new
                    (id, item_code, name, description, category, quantity, min_quantity,
                     unit, location, supplier, cost, created_at, active, created_by, photos)
                    SELECT id, COALESCE(item_code, 'ITM_' || CAST(id AS TEXT)), name, description,
                           category, quantity, min_quantity, unit, location, supplier, cost,
                           created_at, COALESCE(active, 1), created_by, photos
                    FROM inventory
                """)
                self.cursor.execute("DROP TABLE inventory")
                self.cursor.execute("ALTER TABLE inventory_new RENAME TO inventory")
                logger.info("Tabela inventory recriada com restrição UNIQUE em item_code")
            else:
                if 'active' not in inv_columns:
                    self.cursor.execute("ALTER TABLE inventory ADD COLUMN active BOOLEAN DEFAULT 1")
                    logger.info("Coluna 'active' adicionada à tabela inventory")
                if 'created_by' not in inv_columns:
                    self.cursor.execute("ALTER TABLE inventory ADD COLUMN created_by TEXT")
                    logger.info("Coluna 'created_by' adicionada à tabela inventory")
                if 'photos' not in inv_columns:
                    self.cursor.execute("ALTER TABLE inventory ADD COLUMN photos TEXT")
                    logger.info("Coluna 'photos' adicionada à tabela inventory")

            # ===== INVENTORY_MOVEMENTS =====
            self.cursor.execute("PRAGMA table_info(inventory_movements)")
            mov_columns = [col[1] for col in self.cursor.fetchall()]
            new_mov_cols = [
                ('equipment_id', 'INTEGER'),
                ('ticket', 'TEXT'),
                ('chamado_technician', 'TEXT'),
                ('target_model', 'TEXT'),
                ('target_brand', 'TEXT'),
                ('target_serial', 'TEXT'),
                ('target_patrimony', 'TEXT')
            ]
            for col_name, col_type in new_mov_cols:
                if col_name not in mov_columns:
                    self.cursor.execute(f"ALTER TABLE inventory_movements ADD COLUMN {col_name} {col_type}")
                    logger.info(f"Coluna '{col_name}' adicionada à tabela inventory_movements")

            # ===== LOCATIONS =====
            self.cursor.execute("PRAGMA table_info(locations)")
            loc_columns = [col[1] for col in self.cursor.fetchall()]
            if 'active' not in loc_columns:
                self.cursor.execute("ALTER TABLE locations ADD COLUMN active BOOLEAN DEFAULT 1")
                logger.info("Coluna 'active' adicionada à tabela locations")

            # ===== CUSTOM_TYPES =====
            self.cursor.execute("PRAGMA table_info(custom_types)")
            custom_columns = [col[1] for col in self.cursor.fetchall()]
            if 'assessment' not in custom_columns:
                self.cursor.execute("ALTER TABLE custom_types ADD COLUMN assessment TEXT")
                logger.info("Coluna 'assessment' adicionada à tabela custom_types")

            self.connection.commit()
            logger.info("Migração de esquema concluída com sucesso")
        except sqlite3.Error as e:
            logger.warning(f"Erro não crítico na migração do esquema: {e}")

    # ========== MÉTODOS ORIGINAIS (INALTERADOS) ==========
    def load_locations(self):
        try:
            with self.db_lock:
                try:
                    self.cursor.execute("SELECT name FROM locations WHERE active = 1 ORDER BY name")
                except sqlite3.OperationalError:
                    self.cursor.execute("SELECT name FROM locations ORDER BY name")
                self.locations = [row[0] for row in self.cursor.fetchall()]
                if not self.locations:
                    default_locations = ["Sede", "Unidade Norte", "Unidade Sul", "Unidade Leste"]
                    for loc in default_locations:
                        self.cursor.execute("INSERT OR IGNORE INTO locations (name) VALUES (?)", (loc,))
                    self.connection.commit()
                    self.locations = default_locations
                if hasattr(self, 'location_combo'):
                    self.location_combo['values'] = self.locations
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar locais: {e}")
            self.locations = ["Sede"]
            if hasattr(self, 'location_combo'):
                self.location_combo['values'] = self.locations

    def load_custom_equipment_types(self):
        try:
            with self.db_lock:
                self.cursor.execute("SELECT name, assessment FROM custom_types WHERE active = 1 ORDER BY name")
                self.custom_equipment_types = []
                for row in self.cursor.fetchall():
                    self.custom_equipment_types.append(row[0])
                    if row[1]:
                        self.default_assessments[row[0]] = row[1]
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar tipos personalizados: {e}")
            self.custom_equipment_types = []

    def load_default_assessments(self):
        self.default_assessments = {
            'Computador': 'Computador com defeito e dentro do escopo de descarte já com HD removido para que possa ser descartado com segurança',
            'Notebook': 'Notebook com defeito e dentro do escopo de descarte já com HD removido para que possa ser descartado com segurança',
            'Monitor': 'Monitor com defeito na tela ou circuitos internos, inviável reparo econômico',
            'Impressora': 'Impressora com defeito mecânico ou eletrônico, sem peças de reposição disponível',
        }

    def load_technicians_filter(self):
        try:
            with self.db_lock:
                self.cursor.execute("""
                    SELECT DISTINCT created_by
                    FROM equipments
                    WHERE created_by IS NOT NULL
                    ORDER BY created_by
                """)
                technicians = ['Todos'] + [row[0] for row in self.cursor.fetchall()]
                self.filter_technician['values'] = technicians
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar técnicos para filtro: {e}")

    def create_menu(self):
        menu_bar = tk.Menu(self.root)
        self.root.config(menu=menu_bar)

        file_menu = tk.Menu(menu_bar, tearoff=0, bg='#f0f0f0', fg='#2c3e50')
        menu_bar.add_cascade(label="Arquivo", menu=file_menu)
        file_menu.add_command(label="Carregar Template Laudo", command=self.load_template)
        file_menu.add_command(label="Remover Template Laudo", command=self.remove_template)
        file_menu.add_command(label="Carregar Template BIP", command=self.load_bip_template)
        file_menu.add_command(label="Remover Template BIP", command=self.remove_bip_template)
        file_menu.add_command(label="Selecionar Template de Laudo", command=self.select_laudo_template)
        file_menu.add_command(label="Importar Laudos de Arquivos .docx", command=self.import_laudos_from_docx)
        file_menu.add_separator()
        file_menu.add_command(label="Backup do Banco", command=self.create_backup)
        file_menu.add_command(label="Restaurar Backup", command=self.restore_backup)
        file_menu.add_command(label="Exportar Banco (ZIP)", command=self.export_database)
        file_menu.add_command(label="Importar Banco (ZIP)", command=self.import_database)
        file_menu.add_separator()
        file_menu.add_command(label="Sair", command=self.on_closing)

        equipment_menu = tk.Menu(menu_bar, tearoff=0, bg='#f0f0f0', fg='#2c3e50')
        menu_bar.add_cascade(label="Equipamentos", menu=equipment_menu)
        equipment_menu.add_command(label="Listar Todos", command=self.load_equipments)
        equipment_menu.add_command(label="Busca Avançada", command=self.show_advanced_search)
        equipment_menu.add_command(label="Pesquisa Personalizada", command=self.show_custom_search)

        report_menu = tk.Menu(menu_bar, tearoff=0, bg='#f0f0f0', fg='#2c3e50')
        menu_bar.add_cascade(label="Relatórios", menu=report_menu)
        report_menu.add_command(label="Gerar Relatório de Reaproveitamento",
                                command=self.generate_detailed_report)
        report_menu.add_command(label="Gerar Laudos em Lote",
                                command=self.generate_selected_reports)
        report_menu.add_command(label="Gerar Relatório Excel",
                                command=self.generate_excel_report)
        report_menu.add_command(label="Gerar Relatório PDF",
                                command=self.generate_pdf_report)
        report_menu.add_command(label="Gerar BIP", command=self.generate_bip_report)
        report_menu.add_separator()
        report_menu.add_command(label="Relatório Completo do Equipamento",
                                command=self.show_full_lifecycle_report)
        report_menu.add_command(label="Relatório de Saída de Estoque",
                                command=self.generate_stock_out_report)

        tools_menu = tk.Menu(menu_bar, tearoff=0, bg='#f0f0f0', fg='#2c3e50')
        menu_bar.add_cascade(label="Ferramentas", menu=tools_menu)
        tools_menu.add_command(label="Merge Inteligente de Dados",
                               command=self.merge_manager.show_merge_tool)
        tools_menu.add_separator()
        tools_menu.add_command(label="Compactar Banco de Dados",
                               command=self._compact_database)
        tools_menu.add_command(label="Limpar Cache de Imagens",
                               command=self._clear_image_cache)

        audit_menu = tk.Menu(menu_bar, tearoff=0, bg='#f0f0f0', fg='#2c3e50')
        menu_bar.add_cascade(label="Auditoria", menu=audit_menu)
        audit_menu.add_command(label="Visualizar Log de Auditoria",
                               command=self.audit_logger.view_audit_log)
        audit_menu.add_command(label="Verificar Integridade dos Dados",
                               command=self.show_data_verification)
        audit_menu.add_separator()
        audit_menu.add_command(label="Criar Espelho Manualmente",
                               command=lambda: self.mirror_manager.create_mirror(force=True))
        audit_menu.add_command(label="Restaurar BKP com Espelho",
                               command=self.restore_bkp_with_mirror)
        if self.permission_manager.current_technician and self.permission_manager.current_technician.name == "Gabriel":
            audit_menu.add_command(label="Restaurar a partir do Espelho (somente Gabriel)",
                                   command=self.restore_from_mirror)

        config_menu = tk.Menu(menu_bar, tearoff=0, bg='#f0f0f0', fg='#2c3e50')
        menu_bar.add_cascade(label="Configurações", menu=config_menu)
        config_menu.add_command(label="Avaliações Técnicas Padrão",
                                command=self.manage_default_assessments)
        config_menu.add_command(label="Gerenciar Técnicos",
                                command=self.permission_manager.show_permissions_manager)
        config_menu.add_command(label="Gerenciar Locais de Descarte",
                                command=self.manage_locations)
        config_menu.add_command(label="Configuração do Sistema",
                                command=self.show_configuration_dialog)
        config_menu.add_separator()
        server_menu = tk.Menu(config_menu, tearoff=0)
        config_menu.add_cascade(label="Servidor", menu=server_menu)
        server_menu.add_command(label="Configurar Servidor",
                                command=self.show_server_config_dialog)
        server_menu.add_command(label="Testar Conexão com Servidor",
                                command=self.test_server_connection)
        config_menu.add_separator()
        config_menu.add_command(label="Executar Reparo do Sistema",
                                command=self.execute_system_repair)
        config_menu.add_command(label="Testar Impressora Zebra",
                                command=self.test_zebra_printer)
        config_menu.add_command(label="Diagnóstico de Impressão",
                                command=self.show_printer_diagnostic)

        help_menu = tk.Menu(menu_bar, tearoff=0, bg='#f0f0f0', fg='#2c3e50')
        menu_bar.add_cascade(label="Ajuda", menu=help_menu)
        help_menu.add_command(label="Sobre", command=self.show_about)
        help_menu.add_command(label="Status das Dependências",
                              command=self.show_dependency_status)

    def create_notebook(self):
        self.notebook = ttk.Notebook(self.root, style='Modern.TFrame')
        self.notebook.pack(fill='both', expand=True, padx=5, pady=5)

        self.register_frame = ttk.Frame(self.notebook, style='Modern.TFrame')
        self.query_frame = ttk.Frame(self.notebook, style='Modern.TFrame')
        self.reports_frame = ttk.Frame(self.notebook, style='Modern.TFrame')
        self.inventory_frame = ttk.Frame(self.notebook, style='Modern.TFrame')
        self.outstock_frame = ttk.Frame(self.notebook, style='Modern.TFrame')

        self.notebook.add(self.register_frame, text='📝 Cadastrar Equipamento')
        self.notebook.add(self.query_frame, text='🔍 Consultar Equipamentos')
        self.notebook.add(self.reports_frame, text='📊 Relatórios e Laudos')
        self.notebook.add(self.inventory_frame, text='📦 Estoque de Peças')
        self.notebook.add(self.outstock_frame, text='📤 Saídas do Estoque')

    def setup_tabs(self):
        self.setup_register_tab()
        self.setup_query_tab()
        self.setup_reports_tab()
        self.setup_inventory_tab()
        self.setup_outstock_tab()

    def setup_register_tab(self):
        main_frame = ttk.Frame(self.register_frame, style='Modern.TFrame')
        main_frame.pack(fill='both', expand=True, padx=10, pady=10)

        basic_frame = ttk.LabelFrame(main_frame, text="Dados do Equipamento",
                                     style='Modern.TLabelframe')
        basic_frame.pack(fill='x', padx=5, pady=5)

        ttk.Label(basic_frame, text="Tipo:").grid(row=0, column=0, sticky='e', padx=5, pady=5)
        self.type_var = tk.StringVar()
        self.type_combo = ttk.Combobox(basic_frame, textvariable=self.type_var, width=30,
                                       values=['Computador', 'Monitor', 'Impressora',
                                               'Notebook', 'Servidor', 'Rede', 'Outro'])
        self.type_combo.grid(row=0, column=1, sticky='w', padx=5, pady=5)
        self.type_combo.bind('<<ComboboxSelected>>', self.on_type_selected)

        ttk.Label(basic_frame, text="Marca:").grid(row=1, column=0, sticky='e', padx=5, pady=5)
        self.brand_entry = ttk.Entry(basic_frame, width=32)
        self.brand_entry.grid(row=1, column=1, sticky='w', padx=5, pady=5)

        ttk.Label(basic_frame, text="Modelo:").grid(row=2, column=0, sticky='e', padx=5, pady=5)
        self.model_entry = ttk.Entry(basic_frame, width=32)
        self.model_entry.grid(row=2, column=1, sticky='w', padx=5, pady=5)

        ttk.Label(basic_frame, text="Patrimônio:").grid(row=3, column=0, sticky='e', padx=5, pady=5)
        self.patrimony_entry = ttk.Entry(basic_frame, width=32)
        self.patrimony_entry.grid(row=3, column=1, sticky='w', padx=5, pady=5)

        ttk.Label(basic_frame, text="Nº Série:").grid(row=4, column=0, sticky='e', padx=5, pady=5)
        self.serial_entry = ttk.Entry(basic_frame, width=32)
        self.serial_entry.grid(row=4, column=1, sticky='w', padx=5, pady=5)

        self.btn_warranty = ttk.Button(
            basic_frame,
            text="VERIFICAR GARANTIA",
            command=self.on_click_verify_warranty,
            style='Modern.TButton'
        )
        self.btn_warranty.grid(row=5, column=2, sticky='w', padx=(200, 5), pady=(0, 5))
        self.btn_warranty.grid_remove()

        try:
            self.type_var.trace_add('write', lambda *_: self.update_warranty_button_visibility())
        except Exception:
            pass
        try:
            self.brand_entry.bind('<KeyRelease>', lambda e: self.update_warranty_button_visibility())
        except Exception:
            pass
        self.update_warranty_button_visibility()
        self.reused_var = tk.BooleanVar()
        ttk.Checkbutton(basic_frame, text="Equipamento com peças reaproveitadas",
                        variable=self.reused_var).grid(row=5, column=1, sticky='w', padx=5, pady=5)

        location_frame = ttk.LabelFrame(main_frame, text="Localização",
                                        style='Modern.TLabelframe')
        location_frame.pack(fill='x', padx=5, pady=5)

        ttk.Label(location_frame, text="Local de Descarte:").grid(row=0, column=0,
                                                                  sticky='e', padx=5, pady=5)
        self.location_var = tk.StringVar()
        self.location_combo = ttk.Combobox(location_frame, textvariable=self.location_var,
                                           width=40, values=self.locations)
        self.location_combo.grid(row=0, column=1, sticky='w', padx=5, pady=5)

        ttk.Button(location_frame, text="➕", width=3,
                   command=self.add_new_location).grid(row=0, column=2, padx=5, pady=5)

        assessment_frame = ttk.LabelFrame(main_frame, text="Avaliação Técnica",
                                          style='Modern.TLabelframe')
        assessment_frame.pack(fill='both', expand=True, padx=5, pady=5)

        ttk.Label(assessment_frame, text="Nº Chamado:").pack(anchor='w', padx=5, pady=5)
        self.ticket_entry = ttk.Entry(assessment_frame, width=50)
        self.ticket_entry.pack(fill='x', padx=5, pady=5)

        ttk.Label(assessment_frame, text="Avaliação:").pack(anchor='w', padx=5, pady=5)
        self.assessment_text = scrolledtext.ScrolledText(assessment_frame, height=6,
                                                         wrap=tk.WORD)
        self.assessment_text.pack(fill='both', expand=True, padx=5, pady=5)

        notes_frame = ttk.LabelFrame(main_frame, text="Notas Adicionais",
                                     style='Modern.TLabelframe')
        notes_frame.pack(fill='x', padx=5, pady=5)

        self.notes_visible_var = tk.BooleanVar()
        ttk.Checkbutton(notes_frame, text="Tornar notas visíveis nos relatórios",
                        variable=self.notes_visible_var).pack(anchor='w', padx=5, pady=5)

        self.notes_text = scrolledtext.ScrolledText(notes_frame, height=4, wrap=tk.WORD)
        self.notes_text.pack(fill='both', expand=True, padx=5, pady=5)

        action_frame = ttk.Frame(main_frame, style='Modern.TFrame')
        action_frame.pack(fill='x', pady=10)

        ttk.Button(action_frame, text="💾 Salvar Equipamento",
                   command=self.save_equipment, style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(action_frame, text="📸 Adicionar Fotos",
                   command=self.add_photos, style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(action_frame, text="🗑️ Limpar Formulário",
                   command=self.clear_form, style='Modern.TButton').pack(side='right', padx=5)

        self.current_page = 0
        self.page_size = 100
        self.total_records = 0
        self.scroll_lock = False

    def setup_query_tab(self):
        main_frame = ttk.Frame(self.query_frame, style='Modern.TFrame')
        main_frame.pack(fill='both', expand=True, padx=10, pady=10)

        filter_frame = ttk.LabelFrame(main_frame, text="Filtros de Busca",
                                      style='Modern.TLabelframe')
        filter_frame.pack(fill='x', padx=5, pady=5)

        ttk.Label(filter_frame, text="Tipo:").grid(row=0, column=0, padx=5, pady=5)
        self.filter_type = ttk.Combobox(filter_frame,
                                        values=['Todos', 'Computador', 'Monitor', 'Impressora',
                                                'Notebook', 'Servidor', 'Rede', 'Outro'],
                                        width=15)
        self.filter_type.grid(row=0, column=1, padx=5, pady=5)
        self.filter_type.set('Todos')

        ttk.Label(filter_frame, text="Reaproveitado:").grid(row=0, column=2, padx=5, pady=5)
        self.filter_reused = ttk.Combobox(filter_frame, values=['Todos', 'Sim', 'Não'], width=10)
        self.filter_reused.grid(row=0, column=3, padx=5, pady=5)
        self.filter_reused.set('Todos')

        ttk.Label(filter_frame, text="Técnico:").grid(row=0, column=4, padx=5, pady=5)
        self.filter_technician = ttk.Combobox(filter_frame, width=20)
        self.filter_technician.grid(row=0, column=5, padx=5, pady=5)
        self.filter_technician.set('Todos')
        self.load_technicians_filter()

        ttk.Label(filter_frame, text="Data:").grid(row=1, column=0, padx=5, pady=5)
        self.filter_date = ttk.Combobox(filter_frame,
                                        values=['Todos', 'Hoje', 'Ontem', 'Esta semana', 'Este mês', 'Personalizado'],
                                        width=15)
        self.filter_date.grid(row=1, column=1, padx=5, pady=5)
        self.filter_date.set('Todos')
        self.filter_date.bind('<<ComboboxSelected>>', self.on_date_filter_selected)

        self.custom_date_frame = ttk.Frame(filter_frame)
        self.custom_date_frame.grid(row=1, column=2, columnspan=4, padx=5, pady=5, sticky='w')

        ttk.Label(self.custom_date_frame, text="De:").pack(side='left')
        self.filter_date_from = ttk.Entry(self.custom_date_frame, width=10)
        self.filter_date_from.pack(side='left', padx=5)
        ttk.Label(self.custom_date_frame, text="Até:").pack(side='left', padx=(10, 0))
        self.filter_date_to = ttk.Entry(self.custom_date_frame, width=10)
        self.filter_date_to.pack(side='left', padx=5)
        self.custom_date_frame.grid_remove()

        ttk.Label(filter_frame, text="Buscar:").grid(row=2, column=0, padx=5, pady=5)
        self.search_entry = ttk.Entry(filter_frame, width=30)
        self.search_entry.grid(row=2, column=1, padx=5, pady=5)
        self.search_entry.bind('<KeyRelease>', self.on_search_entry_change)

        ttk.Button(filter_frame, text="↺ Limpar Filtros",
                   command=self.clear_filters).grid(row=2, column=5, padx=10, pady=5)

        tree_frame = ttk.Frame(main_frame, style='Modern.TFrame')
        tree_frame.pack(fill='both', expand=True, pady=5)

        columns = ('id', 'type', 'brand', 'model', 'patrimony', 'serial',
                   'reused', 'ticket', 'location', 'technician', 'created')
        self.tree = ttk.Treeview(tree_frame, columns=columns, show='headings', height=20)

        col_config = {
            'id': ('ID', 50), 'type': ('Tipo', 100), 'brand': ('Marca', 100),
            'model': ('Modelo', 120), 'patrimony': ('Patrimônio', 100),
            'serial': ('Nº Série', 100), 'reused': ('Reaproveitado', 100),
            'ticket': ('Chamado', 80), 'location': ('Local', 120),
            'technician': ('Técnico', 120), 'created': ('Data', 120)
        }
        for col, (text, width) in col_config.items():
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor='center')

        vsb = ttk.Scrollbar(tree_frame, orient='vertical', command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='right', fill='y')
        hsb.pack(side='bottom', fill='x')

        def on_mousewheel(event):
            if self.scroll_lock:
                return
            if self.tree.yview()[1] >= 0.99 and self.current_page * self.page_size < self.total_records:
                self.current_page += 1
                self.load_equipments(append=True)

        self.tree.bind('<MouseWheel>', on_mousewheel)
        self.tree.bind('<Double-1>', lambda e: self.view_details())

        action_frame = ttk.Frame(main_frame, style='Modern.TFrame')
        action_frame.pack(fill='x', padx=10, pady=10)

        ttk.Button(action_frame, text="👁️ Ver Detalhes",
                   command=self.view_details, style='Modern.TButton').pack(side='left', padx=3)
        ttk.Button(action_frame, text="✏️ Editar",
                   command=self.edit_equipment, style='Modern.TButton').pack(side='left', padx=3)
        ttk.Button(action_frame, text="🗑️ Excluir",
                   command=self.delete_equipment, style='Modern.TButton').pack(side='left', padx=3)
        ttk.Button(action_frame, text="📄 Gerar Laudo",
                   command=self.generate_report_from_selection, style='Modern.TButton').pack(side='left', padx=3)
        ttk.Button(action_frame, text="📥 Exportar CSV",
                   command=self.export_to_csv, style='Modern.TButton').pack(side='left', padx=3)
        ttk.Button(action_frame, text="🔍 Busca Avançada",
                   command=self.show_advanced_search, style='Modern.TButton').pack(side='left', padx=3)
        ttk.Button(action_frame, text="📷 Baixar Fotos",
                   command=self.download_photo, style='Modern.TButton').pack(side='left', padx=3)
        ttk.Button(action_frame, text="🏷️ Imprimir Etiquetas",
                   command=self.print_selected_labels, style='Modern.TButton').pack(side='left', padx=3)

        self.count_label = ttk.Label(action_frame, text="Total: 0 equipamentos",
                                     font=('Arial', 9))
        self.count_label.pack(side='right', padx=10)

        self.load_equipments()

    def setup_reports_tab(self):
        main_frame = ttk.Frame(self.reports_frame, style='Modern.TFrame')
        main_frame.pack(fill='both', expand=True, padx=10, pady=10)

        options_frame = ttk.LabelFrame(main_frame, text="Opções de Relatório",
                                       style='Modern.TLabelframe')
        options_frame.pack(fill='x', padx=10, pady=10)

        self.report_type = tk.StringVar(value="reused")
        ttk.Radiobutton(options_frame, text="Equipamentos com peças reaproveitadas",
                        variable=self.report_type, value="reused").pack(anchor='w', padx=5, pady=2)
        ttk.Radiobutton(options_frame, text="Todos os equipamentos",
                        variable=self.report_type, value="all").pack(anchor='w', padx=5, pady=2)

        self.include_notes_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(options_frame, text="Incluir notas nos relatórios",
                        variable=self.include_notes_var).pack(anchor='w', padx=5, pady=2)
        self.include_location_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(options_frame, text="Incluir local de descarte",
                        variable=self.include_location_var).pack(anchor='w', padx=5, pady=2)
        self.include_technician_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(options_frame, text="Incluir técnico responsável",
                        variable=self.include_technician_var).pack(anchor='w', padx=5, pady=2)

        button_frame = ttk.Frame(options_frame)
        button_frame.pack(fill='x', pady=10)

        ttk.Button(button_frame, text="Gerar Relatório Word",
                   command=self.generate_detailed_report,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(button_frame, text="Gerar Relatório PDF",
                   command=self.generate_pdf_report,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(button_frame, text="Gerar BIP",
                   command=self.generate_bip_report,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(button_frame, text="Gerar Relatório Excel",
                   command=self.generate_excel_report,
                   style='Modern.TButton').pack(side='left', padx=5)

        select_frame = ttk.LabelFrame(main_frame, text="Selecionar Equipamentos para Laudo",
                                      style='Modern.TLabelframe')
        select_frame.pack(fill='both', expand=True, padx=10, pady=10)

        listbox_frame = ttk.Frame(select_frame)
        listbox_frame.pack(fill='both', expand=True, padx=5, pady=5)

        self.equipment_listbox = tk.Listbox(listbox_frame, selectmode=tk.MULTIPLE, height=8, font=('Arial', 10))
        listbox_scrollbar = ttk.Scrollbar(listbox_frame, orient=tk.VERTICAL, command=self.equipment_listbox.yview)
        self.equipment_listbox.configure(yscrollcommand=listbox_scrollbar.set)
        self.equipment_listbox.pack(side='left', fill='both', expand=True)
        listbox_scrollbar.pack(side='right', fill='y')

        btn_frame = ttk.Frame(select_frame)
        btn_frame.pack(fill='x', padx=5, pady=5)
        ttk.Button(btn_frame, text="Carregar Equipamentos",
                   command=self.load_equipment_list).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Selecionar Todos",
                   command=self.select_all_equipments).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Desmarcar Todos",
                   command=self.deselect_all_equipments).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Gerar Laudos Selecionados",
                   command=self.generate_selected_reports).pack(side='left', padx=5)

    def setup_inventory_tab(self):
        main_frame = ttk.Frame(self.inventory_frame, style='Modern.TFrame')
        main_frame.pack(fill='both', expand=True, padx=10, pady=10)

        search_frame = ttk.Frame(main_frame)
        search_frame.pack(fill='x', padx=5, pady=5)

        ttk.Label(search_frame, text="Buscar item:").pack(side='left', padx=5)

        self.inventory_search_var = tk.StringVar()
        self.inventory_search_var.trace_add('write', lambda *args: self.load_inventory_items())
        ttk.Entry(search_frame, textvariable=self.inventory_search_var, width=40).pack(side='left', padx=5)
        ttk.Button(search_frame, text="↺ Limpar",
                   command=self.clear_inventory_filters).pack(side='left', padx=5)

        tree_frame = ttk.Frame(main_frame)
        tree_frame.pack(fill='both', expand=True, pady=5)

        columns = ('id', 'code', 'name', 'desc', 'qty', 'min_qty', 'location')
        self.inventory_tree = ttk.Treeview(tree_frame, columns=columns, show='headings', height=20)

        headers = {
            'id': ('ID', 50), 'code': ('Código', 100), 'name': ('Nome', 150),
            'desc': ('Descrição', 200), 'qty': ('Qtd', 60),
            'min_qty': ('Mín', 60), 'location': ('Local', 120)
        }
        for col, (text, width) in headers.items():
            self.inventory_tree.heading(col, text=text)
            self.inventory_tree.column(col, width=width, anchor='center')

        vsb = ttk.Scrollbar(tree_frame, orient='vertical', command=self.inventory_tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient='horizontal', command=self.inventory_tree.xview)
        self.inventory_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.inventory_tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='right', fill='y')
        hsb.pack(side='bottom', fill='x')

        action_frame = ttk.Frame(main_frame)
        action_frame.pack(fill='x', padx=10, pady=10)

        ttk.Button(action_frame, text="➕ Adicionar Item",
                   command=self.show_inventory_registration,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(action_frame, text="✏️ Editar Item",
                   command=self.edit_inventory_item,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(action_frame, text="🗑️ Remover Item",
                   command=self.delete_inventory_item,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(action_frame, text="📥 Movimentar Estoque",
                   command=self.show_inventory_movement,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(action_frame, text="📷 Baixar Fotos",
                   command=self.download_inventory_photo,
                   style='Modern.TButton').pack(side='left', padx=5)

        self.load_inventory_items()

    def setup_outstock_tab(self):
        main_frame = ttk.Frame(self.outstock_frame, style='Modern.TFrame')
        main_frame.pack(fill='both', expand=True, padx=10, pady=10)

        tree_frame = ttk.Frame(main_frame)
        tree_frame.pack(fill='both', expand=True, pady=5)

        columns = ('id', 'timestamp', 'item_code', 'item_name', 'quantity', 'reference', 'performed_by',
                   'ticket', 'chamado_technician', 'target_model', 'target_brand', 'target_serial', 'target_patrimony')
        self.outstock_tree = ttk.Treeview(tree_frame, columns=columns, show='headings', height=20)
        vsb = ttk.Scrollbar(tree_frame, orient='vertical', command=self.outstock_tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient='horizontal', command=self.outstock_tree.xview)
        self.outstock_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        headers = [
            ('ID', 50), ('Data/Hora', 150), ('Código Item', 100), ('Nome Item', 150),
            ('Qtd', 60), ('Referência', 100), ('Realizado por', 120),
            ('Chamado', 100), ('Técnico Chamado', 120), ('Modelo Alvo', 120),
            ('Marca Alvo', 100), ('Nº Série Alvo', 120), ('Patrimônio Alvo', 120)
        ]
        for col, (text, width) in zip(columns, headers):
            self.outstock_tree.heading(col, text=text)
            self.outstock_tree.column(col, width=width, anchor='center')

        self.outstock_tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='right', fill='y')
        hsb.pack(side='bottom', fill='x')

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=5)
        ttk.Button(btn_frame, text="Atualizar", command=self.load_outstock_movements).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Exportar CSV", command=self.export_outstock_csv).pack(side='left', padx=5)

        self.load_outstock_movements()

    def load_outstock_movements(self):
        for item in self.outstock_tree.get_children():
            self.outstock_tree.delete(item)
        try:
            with self.db_lock:
                self.cursor.execute("""
                    SELECT im.id, im.performed_at, i.item_code, i.name, im.quantity,
                           im.reference, im.performed_by, im.ticket, im.chamado_technician,
                           im.target_model, im.target_brand, im.target_serial, im.target_patrimony
                    FROM inventory_movements im
                    JOIN inventory i ON im.item_id = i.id
                    WHERE im.movement_type = 'SAIDA'
                    ORDER BY im.performed_at DESC
                """)
                rows = self.cursor.fetchall()
            for r in rows:
                self.outstock_tree.insert('', 'end', values=r)
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar saídas: {e}")
            messagebox.showerror("Erro", f"Erro ao carregar saídas: {e}")

    def export_outstock_csv(self):
        rows = []
        for child in self.outstock_tree.get_children():
            rows.append(self.outstock_tree.item(child)['values'])
        if not rows:
            messagebox.showwarning("Aviso", "Nenhum dado para exportar.")
            return
        file_path = filedialog.asksaveasfilename(defaultextension=".csv",
                                                 filetypes=[("CSV", "*.csv")])
        if file_path:
            try:
                with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.writer(f, delimiter=';')
                    writer.writerow(['ID', 'Data/Hora', 'Código Item', 'Nome Item', 'Quantidade',
                                     'Referência', 'Realizado por', 'Chamado', 'Técnico Chamado',
                                     'Modelo Alvo', 'Marca Alvo', 'Nº Série Alvo', 'Patrimônio Alvo'])
                    writer.writerows(rows)
                messagebox.showinfo("Sucesso", f"Exportado para {file_path}")
            except Exception as e:
                messagebox.showerror("Erro", f"Erro ao exportar: {e}")

    def show_data_verification(self):
        if not self.permission_manager.require_permission('can_view_audit', 'verificar dados'):
            return
        issues = []
        try:
            with self.db_lock:
                self.cursor.execute("PRAGMA integrity_check")
                integrity = self.cursor.fetchone()[0]
                if integrity != 'ok':
                    issues.append(f"Integridade do banco: {integrity}")
        except Exception as e:
            issues.append(f"Erro ao verificar integridade: {e}")

        try:
            with self.db_lock:
                self.cursor.execute("SELECT id, photos FROM equipments WHERE photos IS NOT NULL AND photos != ''")
                for row in self.cursor.fetchall():
                    for p in row[1].split(';'):
                        if p and not Path(p).exists():
                            issues.append(f"Foto faltando: {p} (equipamento {row[0]})")
                self.cursor.execute("SELECT id, photos FROM inventory WHERE photos IS NOT NULL AND photos != ''")
                for row in self.cursor.fetchall():
                    for p in row[1].split(';'):
                        if p and not Path(p).exists():
                            issues.append(f"Foto faltando: {p} (inventário {row[0]})")
        except Exception as e:
            issues.append(f"Erro ao verificar fotos: {e}")

        try:
            with self.db_lock:
                self.cursor.execute(
                    "SELECT name, signature_path FROM technicians WHERE signature_path IS NOT NULL AND signature_path != ''")
                for row in self.cursor.fetchall():
                    if not Path(row[1]).exists():
                        issues.append(f"Assinatura faltando: {row[1]} (técnico {row[0]})")
        except Exception as e:
            issues.append(f"Erro ao verificar assinaturas: {e}")

        if issues:
            msg = "Problemas encontrados:\n\n" + "\n".join(issues)
        else:
            msg = "Nenhum problema de integridade detectado."
        messagebox.showinfo("Verificação de Dados", msg)

    def restore_from_mirror(self):
        if not self.permission_manager.current_technician or self.permission_manager.current_technician.name != "Gabriel":
            messagebox.showerror("Acesso Negado", "Somente Gabriel pode executar esta operação.")
            return
        if not messagebox.askyesno("Confirmação",
                                   "Esta operação substituirá TODOS os dados atuais pelo espelho.\nDeseja continuar?"):
            return
        try:
            self.mirror_manager.restore_from_mirror()
            messagebox.showinfo("Sucesso", "Sistema restaurado do espelho interno.")
            self.load_equipments()
            self.load_inventory_items()
            self.load_outstock_movements()
        except Exception as e:
            logger.error(f"Erro ao restaurar do espelho: {e}")
            messagebox.showerror("Erro", f"Falha na restauração: {e}")

    def _autosave_mirror(self, reason: str = ""):
        """Salva automaticamente o espelho interno após alterações críticas.
        Implementa rate-limit curto para evitar impacto de performance."""
        try:
            if hasattr(self, 'mirror_manager') and self.mirror_manager:
                # tenta usar autosave se existir (compatível)
                if hasattr(self.mirror_manager, 'autosave_mirror'):
                    self.mirror_manager.autosave_mirror(reason=reason)
                else:
                    # fallback: força criação
                    self.mirror_manager.create_mirror(force=True)
        except Exception as e:
            logger.warning(f"Falha ao salvar espelho automaticamente: {e}")

    def save_equipment(self):
        if not self.permission_manager.require_permission('can_register', 'cadastrar equipamentos'):
            return
        if not self.type_var.get().strip():
            messagebox.showerror("Erro", "Por favor, selecione o tipo do equipamento.")
            return
        if not self.location_var.get().strip():
            messagebox.showerror("Erro", "Por favor, informe o local de descarte.")
            return

        data = (
            self.type_var.get(),
            self.brand_entry.get().strip(),
            self.model_entry.get().strip(),
            self.patrimony_entry.get().strip(),
            self.serial_entry.get().strip() or 'ND',
            bool(self.reused_var.get()),
            self.ticket_entry.get().strip(),
            self.assessment_text.get(1.0, tk.END).strip(),
            ';'.join(self.photo_paths),
            self.notes_text.get(1.0, tk.END).strip(),
            bool(self.notes_visible_var.get()),
            self.location_var.get().strip(),
            self.technician_name,
            'Descartado'
        )

        def _build_equipment_dict(saved_equipment_id: int) -> Dict[str, Any]:
            return {
                'id': saved_equipment_id,
                'type': data[0],
                'brand': data[1],
                'model': data[2],
                'patrimony': data[3],
                'serial': data[4],
                'reused': data[5],
                'ticket': data[6],
                'assessment': data[7],
                'photos': data[8],
                'notes': data[9],
                'notes_visible': data[10],
                'location': data[11],
                'technician': self.technician_name,
                'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'status': data[13],
            }

        def _append_warranty_notes_in_background(saved_equipment_id: int) -> None:
            serial_number = data[4]
            if not serial_number or serial_number == 'ND':
                return

            manufacturer_hint = None
            brand_upper = data[1].upper() if data[1] else ''
            if 'DELL' in brand_upper:
                manufacturer_hint = 'DELL'
            elif 'LENOVO' in brand_upper or 'IBM' in brand_upper:
                manufacturer_hint = 'LENOVO'

            try:
                result = self.warranty_scraper.check_warranty(serial_number, manufacturer_hint)
                if not result:
                    return

                if getattr(result, 'source', None) == 'error':
                    logger.warning(f"Falha na consulta de garantia do equipamento {saved_equipment_id}: {getattr(result, 'notes', None)}")
                    return

                warranty_notes_to_append = []

                if getattr(result, 'in_warranty', None) is not None:
                    if result.in_warranty:
                        days = result.days_left if result.days_left is not None else 'N/A'
                        end_date = result.end_date or 'data desconhecida'
                        warranty_notes_to_append.append(
                            f"EQUIPAMENTO EM GARANTIA (vence em {end_date}, {days} dias restantes)"
                        )
                    else:
                        warranty_notes_to_append.append("EQUIPAMENTO NÃO ESTÁ EM GARANTIA")

                for note_line in (getattr(result, 'notes', None) or []):
                    cleaned_note = (note_line or '').strip()
                    if cleaned_note and cleaned_note not in warranty_notes_to_append:
                        warranty_notes_to_append.append(cleaned_note)

                if not warranty_notes_to_append:
                    return

                with self.db_lock:
                    local_cursor = self.connection.cursor()
                    local_cursor.execute("SELECT notes FROM equipments WHERE id = ?", (saved_equipment_id,))
                    current = local_cursor.fetchone()
                    current_notes = (current[0] if current and current[0] else '').strip()

                    existing_lines = [line.strip() for line in current_notes.splitlines() if line.strip()]
                    merged_lines = existing_lines[:]
                    for new_line in warranty_notes_to_append:
                        if new_line not in merged_lines:
                            merged_lines.append(new_line)

                    new_notes = "\n".join(merged_lines)
                    local_cursor.execute(
                        "UPDATE equipments SET notes = ? WHERE id = ?",
                        (new_notes, saved_equipment_id)
                    )
                    self.connection.commit()

                logger.info(
                    f"Garantia verificada para equipamento {saved_equipment_id}: {' | '.join(warranty_notes_to_append)}"
                )

                def _refresh_after_warranty() -> None:
                    try:
                        self.load_equipments()
                    except Exception as refresh_error:
                        logger.warning(f"Falha ao recarregar grade após garantia: {refresh_error}")

                self.root.after(0, _refresh_after_warranty)
            except Exception as e:
                logger.error(
                    f"Erro na verificação assíncrona de garantia do equipamento {saved_equipment_id}: {e}",
                    exc_info=True
                )

        def _post_save_background(saved_equipment_id: int, equipment_dict: Dict[str, Any]) -> None:
            try:
                self.audit_logger.log(
                    "CADASTRO",
                    f"Equipamento tipo {data[0]}, patrimônio {data[3]}",
                    saved_equipment_id
                )
            except Exception as audit_error:
                logger.warning(f"Falha ao registrar auditoria do equipamento {saved_equipment_id}: {audit_error}")

            try:
                self._autosave_mirror(reason="save_equipment")
            except Exception as mirror_error:
                logger.warning(f"Falha no autosave do espelho após cadastro {saved_equipment_id}: {mirror_error}")

            try:
                self.zebra_printer.print_equipment_label_auto(equipment_dict)
            except Exception as printer_error:
                logger.warning(
                    f"Falha na impressão automática do equipamento {saved_equipment_id}: {printer_error}",
                    exc_info=True
                )

            _append_warranty_notes_in_background(saved_equipment_id)

        try:
            if data[3]:
                with self.db_lock:
                    self.cursor.execute("""
                        SELECT COUNT(*)
                        FROM equipments
                        WHERE patrimony = ? AND status = 'Descartado'
                    """, (data[3],))
                    if self.cursor.fetchone()[0] > 0:
                        if not messagebox.askyesno(
                            "Atenção",
                            "Já existe um equipamento com este patrimônio.\nDeseja continuar mesmo assim?"
                        ):
                            return

            with self.db_lock:
                self.cursor.execute("""
                    INSERT INTO equipments
                    (type, brand, model, patrimony, serial, reused, ticket, assessment,
                     photos, notes, notes_visible, location, created_by, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, data)
                self.connection.commit()
                equipment_id = int(self.cursor.lastrowid)

            equipment_dict = _build_equipment_dict(equipment_id)

            messagebox.showinfo("Sucesso", "Equipamento cadastrado com sucesso!")
            self.clear_form()
            self.load_equipments()

            background_thread = threading.Thread(
                target=_post_save_background,
                args=(equipment_id, equipment_dict),
                daemon=True
            )
            background_thread.start()
        except sqlite3.Error as e:
            logger.error(f"Erro ao salvar equipamento: {e}", exc_info=True)
            messagebox.showerror("Erro", f"Erro ao salvar equipamento: {str(e)}")

    def edit_equipment(self):
        if not self.permission_manager.require_permission('can_edit', 'editar equipamentos'):
            return
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um equipamento para editar.")
            return
        item = self.tree.item(selection[0])
        equip_id = item['values'][0]
        try:
            with self.db_lock:
                self.cursor.execute("SELECT * FROM equipments WHERE id = ?", (equip_id,))
                equipment = self.cursor.fetchone()
            if not equipment:
                messagebox.showerror("Erro", "Equipamento não encontrado!")
                return
            dialog = tk.Toplevel(self.root)
            dialog.title(f"Editar Equipamento #{equip_id}")
            dialog.geometry("800x600")
            dialog.transient(self.root)
            dialog.grab_set()
            main_frame = ttk.Frame(dialog, padding=10)
            main_frame.pack(fill='both', expand=True)

            ttk.Label(main_frame, text="Tipo:").grid(row=0, column=0, sticky='w', pady=5)
            type_var = tk.StringVar(value=equipment[1])
            type_combo = ttk.Combobox(main_frame, textvariable=type_var, width=30,
                                      values=['Computador', 'Monitor', 'Impressora',
                                              'Notebook', 'Servidor', 'Rede', 'Outro'])
            type_combo.grid(row=0, column=1, pady=5)

            ttk.Label(main_frame, text="Marca:").grid(row=1, column=0, sticky='w', pady=5)
            brand_var = tk.StringVar(value=equipment[2] or '')
            ttk.Entry(main_frame, textvariable=brand_var, width=30).grid(row=1, column=1, pady=5)

            ttk.Label(main_frame, text="Modelo:").grid(row=2, column=0, sticky='w', pady=5)
            model_var = tk.StringVar(value=equipment[3] or '')
            ttk.Entry(main_frame, textvariable=model_var, width=30).grid(row=2, column=1, pady=5)

            ttk.Label(main_frame, text="Patrimônio:").grid(row=3, column=0, sticky='w', pady=5)
            patrimony_var = tk.StringVar(value=equipment[4] or '')
            ttk.Entry(main_frame, textvariable=patrimony_var, width=30).grid(row=3, column=1, pady=5)

            ttk.Label(main_frame, text="Nº Série:").grid(row=4, column=0, sticky='w', pady=5)
            serial_var = tk.StringVar(value=equipment[5] or '')
            ttk.Entry(main_frame, textvariable=serial_var, width=30).grid(row=4, column=1, pady=5)

            reused_var = tk.BooleanVar(value=bool(equipment[6]))
            ttk.Checkbutton(main_frame, text="Equipamento com peças reaproveitadas",
                            variable=reused_var).grid(row=5, column=1, sticky='w', pady=5)

            ttk.Label(main_frame, text="Local de Descarte:").grid(row=6, column=0, sticky='w', pady=5)
            location_var = tk.StringVar(value=equipment[12] or '')
            location_combo = ttk.Combobox(main_frame, textvariable=location_var,
                                          width=30, values=self.locations)
            location_combo.grid(row=6, column=1, pady=5)

            ttk.Label(main_frame, text="Nº Chamado:").grid(row=7, column=0, sticky='w', pady=5)
            ticket_var = tk.StringVar(value=equipment[7] or '')
            ttk.Entry(main_frame, textvariable=ticket_var, width=30).grid(row=7, column=1, pady=5)

            ttk.Label(main_frame, text="Avaliação Técnica:").grid(row=8, column=0, sticky='nw', pady=5)
            assessment_text = scrolledtext.ScrolledText(main_frame, height=6, width=40)
            assessment_text.grid(row=8, column=1, pady=5)
            assessment_text.insert(1.0, equipment[8] or '')

            ttk.Label(main_frame, text="Notas Adicionais:").grid(row=9, column=0, sticky='nw', pady=5)
            notes_text = scrolledtext.ScrolledText(main_frame, height=4, width=40)
            notes_text.grid(row=9, column=1, pady=5)
            notes_text.insert(1.0, equipment[10] or '')

            notes_visible_var = tk.BooleanVar(value=bool(equipment[11]))
            ttk.Checkbutton(main_frame, text="Tornar notas visíveis nos relatórios",
                            variable=notes_visible_var).grid(row=10, column=1, sticky='w', pady=5)

            btn_frame = ttk.Frame(dialog)
            btn_frame.pack(fill='x', padx=10, pady=10)

            def save_changes():
                try:
                    with self.db_lock:
                        self.cursor.execute("""
                            UPDATE equipments
                            SET type          = ?,
                                brand         = ?,
                                model         = ?,
                                patrimony     = ?,
                                serial        = ?,
                                reused        = ?,
                                ticket        = ?,
                                assessment    = ?,
                                notes         = ?,
                                notes_visible = ?,
                                location      = ?
                            WHERE id = ?
                        """, (
                            type_var.get().strip(),
                            brand_var.get().strip(),
                            model_var.get().strip(),
                            patrimony_var.get().strip(),
                            serial_var.get().strip(),
                            reused_var.get(),
                            ticket_var.get().strip(),
                            assessment_text.get(1.0, tk.END).strip(),
                            notes_text.get(1.0, tk.END).strip(),
                            notes_visible_var.get(),
                            location_var.get().strip(),
                            equip_id
                        ))
                        self.connection.commit()
                    self.audit_logger.log("EDIÇÃO", f"Equipamento ID {equip_id} alterado", equip_id)
                    messagebox.showinfo("Sucesso", "Equipamento atualizado com sucesso!")
                    dialog.destroy()
                    self.load_equipments()
                    self.mirror_manager.create_mirror()
                except sqlite3.Error as e:
                    logger.error(f"Erro ao atualizar equipamento: {e}")
                    messagebox.showerror("Erro", f"Erro ao atualizar equipamento: {str(e)}")

            ttk.Button(btn_frame, text="Salvar Alterações",
                       command=save_changes, style='Modern.TButton').pack(side='left', padx=5)
            ttk.Button(btn_frame, text="Cancelar",
                       command=dialog.destroy, style='Modern.TButton').pack(side='right', padx=5)
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar equipamento para edição: {e}")
            messagebox.showerror("Erro", f"Erro ao carregar equipamento: {str(e)}")

    def delete_equipment(self):
        if not self.permission_manager.require_permission('can_delete', 'excluir equipamentos'):
            return
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um equipamento para excluir.")
            return
        item = self.tree.item(selection[0])
        equip_id = item['values'][0]
        equip_type = item['values'][1]
        equip_pat = item['values'][4]
        if self.config.confirm_delete:
            confirm_msg = f"Deseja realmente excluir o equipamento?\n\n"
            confirm_msg += f"ID: {equip_id}\n"
            confirm_msg += f"Tipo: {equip_type}\n"
            confirm_msg += f"Patrimônio: {equip_pat}\n\n"
            confirm_msg += "Esta ação não pode ser desfeita!"
            if not messagebox.askyesno("Confirmação de Exclusão", confirm_msg):
                return
        try:
            with self.db_lock:
                self.cursor.execute("""
                    UPDATE equipments
                    SET status = 'Excluído',
                        notes  = notes || '\n[Excluído em ' || datetime('now') || ' por ' || ? || ']'
                    WHERE id = ?
                """, (self.technician_name, equip_id))
                self.connection.commit()
            self.audit_logger.log("EXCLUSÃO", f"Equipamento ID {equip_id} marcado como excluído", equip_id)
            messagebox.showinfo("Sucesso", "Equipamento marcado como excluído!")
            self.load_equipments()
            self.mirror_manager.create_mirror()
        except sqlite3.Error as e:
            logger.error(f"Erro ao excluir equipamento: {e}")
            messagebox.showerror("Erro", f"Erro ao excluir equipamento: {str(e)}")

    def show_inventory_registration(self):
        if not self.permission_manager.require_permission('can_manage_inventory', 'cadastrar itens no estoque'):
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Cadastrar Item no Estoque")
        dialog.geometry("650x700")
        dialog.transient(self.root)
        dialog.grab_set()

        main_frame = ttk.Frame(dialog, padding=10)
        main_frame.pack(fill='both', expand=True)

        origem_frame = ttk.LabelFrame(main_frame, text="Equipamento de Origem (opcional)")
        origem_frame.pack(fill='x', pady=5)

        ttk.Label(origem_frame, text="Patrimônio:").grid(row=0, column=0, sticky='w', padx=5, pady=2)
        origem_patrimony_var = tk.StringVar()
        origem_patrimony_entry = ttk.Entry(origem_frame, textvariable=origem_patrimony_var, width=20)
        origem_patrimony_entry.grid(row=0, column=1, padx=5, pady=2)

        ttk.Label(origem_frame, text="Nº Série:").grid(row=0, column=2, sticky='w', padx=5, pady=2)
        origem_serial_var = tk.StringVar()
        origem_serial_entry = ttk.Entry(origem_frame, textvariable=origem_serial_var, width=20)
        origem_serial_entry.grid(row=0, column=3, padx=5, pady=2)

        ttk.Label(origem_frame, text="Marca:").grid(row=1, column=0, sticky='w', padx=5, pady=2)
        origem_marca_var = tk.StringVar()
        origem_marca_entry = ttk.Entry(origem_frame, textvariable=origem_marca_var, width=20)
        origem_marca_entry.grid(row=1, column=1, padx=5, pady=2)

        def buscar_equipamento():
            term = origem_patrimony_var.get().strip() or origem_serial_var.get().strip()
            if not term:
                messagebox.showwarning("Aviso", "Informe patrimônio ou número de série para buscar.")
                return
            with self.db_lock:
                self.cursor.execute("""
                    SELECT patrimony, serial, brand, model
                    FROM equipments
                    WHERE (patrimony = ? OR serial = ?) AND status = 'Descartado'
                """, (term, term))
                eq = self.cursor.fetchone()
            if eq:
                origem_patrimony_var.set(eq[0] or '')
                origem_serial_var.set(eq[1] or '')
                origem_marca_var.set(eq[2] or '')
                messagebox.showinfo("Sucesso", "Equipamento encontrado!")
            else:
                messagebox.showwarning("Aviso", "Nenhum equipamento encontrado com esses dados.")

        ttk.Button(origem_frame, text="🔍 Buscar", command=buscar_equipamento).grid(row=1, column=2, columnspan=2,
                                                                                   pady=5)

        ttk.Label(main_frame, text="Código do Item:").pack(anchor='w', pady=(10, 0))
        code_var = tk.StringVar()
        code_entry = ttk.Entry(main_frame, textvariable=code_var, width=20)
        code_entry.pack(anchor='w', pady=2)

        def generate_code():
            prefix = "PE"
            timestamp = datetime.now().strftime("%y%m%d")
            with self.db_lock:
                self.cursor.execute("""
                    SELECT COUNT(*)
                    FROM inventory
                    WHERE item_code LIKE ?
                """, (f"{prefix}{timestamp}%",))
                count = self.cursor.fetchone()[0] + 1
            code_var.set(f"{prefix}{timestamp}{count:03d}")

        ttk.Button(main_frame, text="Gerar Código", command=generate_code).pack(anchor='w', pady=2)
        generate_code()

        ttk.Label(main_frame, text="Nome do Item:").pack(anchor='w', pady=(5, 0))
        name_var = tk.StringVar()
        ttk.Entry(main_frame, textvariable=name_var, width=40).pack(fill='x', pady=2)

        ttk.Label(main_frame, text="Descrição:").pack(anchor='w', pady=(5, 0))
        desc_text = scrolledtext.ScrolledText(main_frame, height=4, width=40)
        desc_text.pack(fill='x', pady=2)

        ttk.Label(main_frame, text="Categoria:").pack(anchor='w', pady=(5, 0))
        category_var = tk.StringVar()
        category_combo = ttk.Combobox(main_frame, textvariable=category_var, width=30,
                                      values=['Placa Mãe', 'Memória RAM', 'HD/SSD', 'Fonte',
                                              'Processador', 'Placa de Vídeo', 'Monitor', 'Outro'])
        category_combo.pack(fill='x', pady=2)

        ttk.Label(main_frame, text="Quantidade:").pack(anchor='w', pady=(5, 0))
        qty_var = tk.IntVar(value=1)
        ttk.Spinbox(main_frame, textvariable=qty_var, from_=0, to=9999, width=10).pack(anchor='w', pady=2)

        ttk.Label(main_frame, text="Estoque Mínimo:").pack(anchor='w', pady=(5, 0))
        min_qty_var = tk.IntVar(value=1)
        ttk.Spinbox(main_frame, textvariable=min_qty_var, from_=0, to=9999, width=10).pack(anchor='w', pady=2)

        ttk.Label(main_frame, text="Unidade:").pack(anchor='w', pady=(5, 0))
        unit_var = tk.StringVar(value='un')
        ttk.Combobox(main_frame, textvariable=unit_var, width=10,
                     values=['un', 'kg', 'm', 'cm', 'mm', 'l']).pack(anchor='w', pady=2)

        ttk.Label(main_frame, text="Localização:").pack(anchor='w', pady=(5, 0))
        location_var = tk.StringVar()
        ttk.Entry(main_frame, textvariable=location_var, width=30).pack(fill='x', pady=2)

        ttk.Label(main_frame, text="Fornecedor:").pack(anchor='w', pady=(5, 0))
        supplier_var = tk.StringVar()
        ttk.Entry(main_frame, textvariable=supplier_var, width=30).pack(fill='x', pady=2)

        ttk.Label(main_frame, text="Custo Unitário (R$):").pack(anchor='w', pady=(5, 0))
        cost_var = tk.StringVar(value='0.00')
        ttk.Entry(main_frame, textvariable=cost_var, width=15).pack(anchor='w', pady=2)

        ttk.Label(main_frame, text="Fotos:").pack(anchor='w', pady=(5, 0))
        self.inv_photo_paths = []
        photo_frame = ttk.Frame(main_frame)
        photo_frame.pack(fill='x', pady=2)
        self.inv_photo_count_label = ttk.Label(photo_frame, text="0 fotos selecionadas")
        self.inv_photo_count_label.pack(side='left', padx=5)
        ttk.Button(photo_frame, text="📸 Adicionar Fotos",
                   command=self.add_inventory_photos).pack(side='left', padx=5)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=20)

        def save_item():
            try:
                if not code_var.get().strip():
                    messagebox.showwarning("Aviso", "Informe o código do item!")
                    return
                if not name_var.get().strip():
                    messagebox.showwarning("Aviso", "Informe o nome do item!")
                    return
                if qty_var.get() < 0:
                    messagebox.showwarning("Aviso", "A quantidade não pode ser negativa!")
                    return
                try:
                    cost = float(cost_var.get().replace(',', '.'))
                except ValueError:
                    cost = 0.0
                with self.db_lock:
                    self.cursor.execute("""
                        INSERT INTO inventory
                        (item_code, name, description, category, quantity, min_quantity,
                         unit, location, supplier, cost, created_by, photos)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        code_var.get().strip(),
                        name_var.get().strip(),
                        desc_text.get(1.0, tk.END).strip(),
                        category_var.get().strip(),
                        qty_var.get(),
                        min_qty_var.get(),
                        unit_var.get().strip(),
                        location_var.get().strip(),
                        supplier_var.get().strip(),
                        cost,
                        self.technician_name,
                        ';'.join(self.inv_photo_paths)
                    ))
                    self.connection.commit()
                    item_id = self.cursor.lastrowid
                    self.audit_logger.log("ESTOQUE_CADASTRO", f"Item {code_var.get()} cadastrado", item_id)
                    self.cursor.execute("""
                        SELECT id, item_code, name, description, category, quantity,
                               min_quantity, unit, location, supplier, cost, created_at, active
                        FROM inventory WHERE id = ?
                    """, (item_id,))
                    item_row = self.cursor.fetchone()
                    if item_row:
                        columns = ['id', 'item_code', 'name', 'description', 'category',
                                   'quantity', 'min_quantity', 'unit', 'location',
                                   'supplier', 'cost', 'created_at', 'active']
                        item_dict = dict(zip(columns, item_row))
                        self.zebra_printer.print_inventory_label_auto(item_dict)
                messagebox.showinfo("Sucesso", "Item cadastrado com sucesso!")
                dialog.destroy()
                self.load_inventory_items()
                self.mirror_manager.create_mirror()
            except sqlite3.IntegrityError:
                messagebox.showerror("Erro", "Já existe um item com este código!")
            except sqlite3.Error as e:
                logger.error(f"Erro ao salvar item: {e}")
                messagebox.showerror("Erro", f"Erro ao salvar item: {str(e)}")

        ttk.Button(btn_frame, text="Salvar", command=save_item,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Cancelar", command=dialog.destroy,
                   style='Modern.TButton').pack(side='left', padx=5)

    def show_inventory_movement(self):
        if not self.permission_manager.require_permission('can_manage_inventory', 'movimentar estoque'):
            return
        selection = self.inventory_tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um item para movimentar.")
            return
        item_id = self.inventory_tree.item(selection[0])['values'][0]
        item_code = self.inventory_tree.item(selection[0])['values'][1]
        item_name = self.inventory_tree.item(selection[0])['values'][2]
        current_qty = self.inventory_tree.item(selection[0])['values'][4]

        dialog = tk.Toplevel(self.root)
        dialog.title(f"Movimentar Estoque - {item_code}")
        dialog.geometry("650x700")
        dialog.transient(self.root)
        dialog.grab_set()

        main_frame = ttk.Frame(dialog, padding=20)
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text=f"📦 Movimentar Estoque",
                  font=('Arial', 14, 'bold')).pack(pady=(0, 15))
        ttk.Label(main_frame, text=f"Item: {item_name} | Estoque atual: {current_qty}",
                  font=('Arial', 10)).pack(pady=(0, 20))

        ttk.Label(main_frame, text="Tipo de Movimentação:",
                  font=('Arial', 10, 'bold')).pack(anchor='w', pady=(10, 5))
        movement_type = tk.StringVar(value="entrada")
        ttk.Radiobutton(main_frame, text="📥 Entrada (Adicionar ao estoque)",
                        variable=movement_type, value="entrada").pack(anchor='w', pady=2)
        ttk.Radiobutton(main_frame, text="📤 Saída (Remover do estoque)",
                        variable=movement_type, value="saida").pack(anchor='w', pady=2)

        ttk.Label(main_frame, text="Quantidade:",
                  font=('Arial', 10, 'bold')).pack(anchor='w', pady=(15, 5))
        qty_var = tk.IntVar(value=1)
        qty_spin = ttk.Spinbox(main_frame, textvariable=qty_var,
                               from_=1, to=9999, width=10)
        qty_spin.pack(anchor='w', pady=5)

        def update_spinbox_limit(*args):
            if movement_type.get() == "saida":
                qty_spin.config(to=current_qty)
                if qty_var.get() > current_qty:
                    qty_var.set(current_qty)
            else:
                qty_spin.config(to=9999)

        movement_type.trace_add('write', update_spinbox_limit)

        saida_frame = ttk.LabelFrame(main_frame, text="Detalhes da Saída", padding=10)
        saida_frame.pack_forget()

        def on_movement_type_change(*args):
            if movement_type.get() == "saida":
                saida_frame.pack(fill='x', pady=10)
            else:
                saida_frame.pack_forget()

        movement_type.trace_add('write', on_movement_type_change)

        ttk.Label(saida_frame, text="Nº Chamado:").grid(row=0, column=0, sticky='w', pady=2)
        ticket_var = tk.StringVar()
        ttk.Entry(saida_frame, textvariable=ticket_var, width=30).grid(row=0, column=1, pady=2, padx=5)

        ttk.Label(saida_frame, text="Técnico Responsável:").grid(row=1, column=0, sticky='w', pady=2)
        tech_var = tk.StringVar(value=self.technician_name)
        ttk.Entry(saida_frame, textvariable=tech_var, width=30).grid(row=1, column=1, pady=2, padx=5)

        ttk.Label(saida_frame, text="Dados do Computador Destino (opcional):",
                  font=('Arial', 9, 'bold')).grid(row=2, column=0, columnspan=2, pady=(10, 5))

        ttk.Label(saida_frame, text="Modelo:").grid(row=3, column=0, sticky='w', pady=2)
        target_model_var = tk.StringVar()
        ttk.Entry(saida_frame, textvariable=target_model_var, width=30).grid(row=3, column=1, pady=2, padx=5)

        ttk.Label(saida_frame, text="Marca:").grid(row=4, column=0, sticky='w', pady=2)
        target_brand_var = tk.StringVar()
        ttk.Entry(saida_frame, textvariable=target_brand_var, width=30).grid(row=4, column=1, pady=2, padx=5)

        ttk.Label(saida_frame, text="Nº Série:").grid(row=5, column=0, sticky='w', pady=2)
        target_serial_var = tk.StringVar()
        ttk.Entry(saida_frame, textvariable=target_serial_var, width=30).grid(row=5, column=1, pady=2, padx=5)

        ttk.Label(saida_frame, text="Patrimônio:").grid(row=6, column=0, sticky='w', pady=2)
        target_patrimony_var = tk.StringVar()
        ttk.Entry(saida_frame, textvariable=target_patrimony_var, width=30).grid(row=6, column=1, pady=2, padx=5)

        def fill_from_selected_equipment():
            selection = self.tree.selection()
            if not selection:
                messagebox.showwarning("Aviso", "Selecione um equipamento na aba de consulta primeiro.")
                return
            item = self.tree.item(selection[0])
            target_model_var.set(item['values'][3])
            target_brand_var.set(item['values'][2])
            target_serial_var.set(item['values'][5])
            target_patrimony_var.set(item['values'][4])

        ttk.Button(saida_frame, text="📋 Buscar da Consulta",
                   command=fill_from_selected_equipment).grid(row=7, column=0, columnspan=2, pady=10)

        ttk.Label(main_frame, text="Referência (OS/Chamado):",
                  font=('Arial', 10, 'bold')).pack(anchor='w', pady=(15, 5))
        ref_var = tk.StringVar()
        ttk.Entry(main_frame, textvariable=ref_var, width=40).pack(fill='x', pady=5)

        ttk.Label(main_frame, text="Observações:",
                  font=('Arial', 10, 'bold')).pack(anchor='w', pady=(15, 5))
        notes_text = scrolledtext.ScrolledText(main_frame, height=4, width=40,
                                               font=('Arial', 9))
        notes_text.pack(fill='both', expand=True, pady=5)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=20)

        def process_movement():
            try:
                qty = qty_var.get()
                if qty <= 0:
                    messagebox.showwarning("Aviso", "A quantidade deve ser maior que zero.")
                    return
                if movement_type.get() == "saida" and qty > current_qty:
                    messagebox.showwarning("Aviso",
                                           f"Quantidade solicitada ({qty}) excede o estoque disponível ({current_qty}).")
                    return

                movement_type_db = "ENTRADA" if movement_type.get() == "entrada" else "SAIDA"
                new_quantity = current_qty + qty if movement_type.get() == "entrada" else current_qty - qty

                ticket = ticket_var.get().strip() if movement_type.get() == "saida" else None
                chamado_tech = tech_var.get().strip() if movement_type.get() == "saida" else None
                target_model = target_model_var.get().strip() if movement_type.get() == "saida" else None
                target_brand = target_brand_var.get().strip() if movement_type.get() == "saida" else None
                target_serial = target_serial_var.get().strip() if movement_type.get() == "saida" else None
                target_patrimony = target_patrimony_var.get().strip() if movement_type.get() == "saida" else None

                with self.db_lock:
                    self.cursor.execute("""
                        UPDATE inventory
                        SET quantity = ?
                        WHERE id = ?
                    """, (new_quantity, item_id))

                    self.cursor.execute("""
                        INSERT INTO inventory_movements
                        (item_id, movement_type, quantity, reference, notes, performed_by,
                         equipment_id, ticket, chamado_technician,
                         target_model, target_brand, target_serial, target_patrimony)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        item_id, movement_type_db, qty,
                        ref_var.get().strip(), notes_text.get(1.0, tk.END).strip(),
                        self.technician_name,
                        None,
                        ticket, chamado_tech,
                        target_model, target_brand, target_serial, target_patrimony
                    ))
                    self.connection.commit()

                self.audit_logger.log("ESTOQUE_MOV",
                                      f"Movimentação {movement_type_db} de {qty} unidades do item {item_code}", item_id)
                messagebox.showinfo("Sucesso",
                                    f"Movimentação registrada com sucesso!\n"
                                    f"Novo estoque: {new_quantity} unidades")
                dialog.destroy()
                self.load_inventory_items()
                self.load_outstock_movements()
                self.mirror_manager.create_mirror()
            except sqlite3.Error as e:
                logger.error(f"Erro ao processar movimentação: {e}")
                messagebox.showerror("Erro", f"Erro ao processar movimentação: {str(e)}")

        ttk.Button(btn_frame, text="✅ Confirmar Movimentação",
                   command=process_movement,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="❌ Cancelar",
                   command=dialog.destroy,
                   style='Modern.TButton').pack(side='right', padx=5)

    def _get_most_used_location(self) -> Optional[str]:
        try:
            with self.db_lock:
                self.cursor.execute("""
                    SELECT location, COUNT(*) as cnt
                    FROM equipments
                    WHERE location IS NOT NULL AND location != ''
                      AND status = 'Descartado'
                    GROUP BY location
                    ORDER BY cnt DESC
                    LIMIT 1
                """)
                row = self.cursor.fetchone()
                if row:
                    return row[0]
                return None
        except sqlite3.Error as e:
            logger.error(f"Erro ao obter local mais usado: {e}")
            return None

    def create_backup(self):
        progress_win = tk.Toplevel(self.root)
        progress_win.title("Backup em andamento")
        progress_win.geometry("300x100")
        progress_win.transient(self.root)
        progress_win.grab_set()
        ttk.Label(progress_win, text="Gerando backup...").pack(pady=10)
        progress_bar = ttk.Progressbar(progress_win, mode='indeterminate')
        progress_bar.pack(padx=10, pady=5, fill='x')
        progress_bar.start(10)
        progress_win.update()

        def do_backup():
            try:
                backup_dir = Path(self.base_dir) / "BACKUP"
                backup_dir.mkdir(exist_ok=True)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                backup_name = f"backup_completo_{timestamp}.zip"
                backup_path = backup_dir / backup_name

                with tempfile.TemporaryDirectory() as temp_dir:
                    temp_path = Path(temp_dir)

                    shutil.copy2(self.db_path, temp_path / "equipments.db")

                    config_src = Path(self.base_dir) / "system_config.json"
                    if config_src.exists():
                        shutil.copy2(config_src, temp_path / "system_config.json")

                    important_dirs = ["FOTOS", "LAUDOS", "RELATORIOS", "BIP", "ASSINATURAS", "ETIQUETAS_AUTO"]
                    for dir_name in important_dirs:
                        src_dir = Path(self.base_dir) / dir_name
                        if src_dir.exists():
                            dst_dir = temp_path / dir_name
                            shutil.copytree(src_dir, dst_dir, ignore_dangling_symlinks=True)

                    metadata = {
                        "backup_date": datetime.now().isoformat(),
                        "version": "5.4",
                        "technician": self.technician_name,
                        "db_integrity": self._check_db_integrity(),
                        "file_count": sum(len(files) for _, _, files in os.walk(temp_path)),
                        "server_hostname": self.config.server_hostname,
                        "use_network_storage": self.config.use_network_storage
                    }
                    with open(temp_path / "metadata.json", "w", encoding='utf-8') as f:
                        json.dump(metadata, f, indent=4, ensure_ascii=False)

                    with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                        for root, _, files in os.walk(temp_path):
                            for file in files:
                                file_path = Path(root) / file
                                arcname = str(file_path.relative_to(temp_path))
                                zf.write(file_path, arcname)

                self.root.after(0, lambda: messagebox.showinfo("Backup Concluído",
                                                               f"Backup criado com sucesso!\n\n"
                                                               f"Arquivo: {backup_name}\n"
                                                               f"Local: {backup_dir}\n"
                                                               f"Tamanho: {backup_path.stat().st_size / 1024 / 1024:.1f} MB"))
                logger.info(f"Backup completo criado: {backup_path}")

                if self.config.backup_external_path and Path(self.config.backup_external_path).exists():
                    try:
                        most_used = self._get_most_used_location()
                        if most_used:
                            dest_folder = Path(self.config.backup_external_path) / most_used
                            dest_folder.mkdir(parents=True, exist_ok=True)
                            zip_dest = dest_folder / backup_name
                            shutil.copy2(backup_path, zip_dest)
                            db_source = Path(self.db_path)
                            db_dest_name = f"equipments_{timestamp}.db"
                            db_dest = dest_folder / db_dest_name
                            shutil.copy2(db_source, db_dest)
                            logger.info(f"Cópia externa do backup salva em: {zip_dest}")
                        else:
                            logger.warning(
                                "Nenhum local de descarte encontrado para definir subpasta da cópia externa.")
                    except (IOError, PermissionError) as e:
                        logger.error(f"Erro ao realizar cópia externa do backup: {e}")
                else:
                    if self.config.backup_external_path:
                        logger.warning(f"Pasta externa de backup não acessível: {self.config.backup_external_path}")
            except Exception as e:
                logger.error(f"Erro ao criar backup: {e}")
                self.root.after(0, lambda: messagebox.showerror("Erro", f"Erro ao criar backup: {str(e)}"))
            finally:
                self.root.after(0, progress_win.destroy)

        threading.Thread(target=do_backup, daemon=True).start()

    def show_server_config_dialog(self):
        if not self.permission_manager.require_permission('can_manage_technicians', 'configurar servidor'):
            if self.permission_manager.current_technician.name != "Gabriel":
                messagebox.showerror("Acesso Negado", "Apenas administradores podem configurar o servidor.")
                return
        dialog = tk.Toplevel(self.root)
        dialog.title("Configuração do Servidor de Rede / Armazenamento Local")
        dialog.geometry("600x500")
        dialog.transient(self.root)
        dialog.grab_set()

        main_frame = ttk.Frame(dialog, padding=20)
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text="Configurar armazenamento centralizado",
                  font=('Arial', 12, 'bold')).pack(pady=(0, 15))

        use_network_var = tk.BooleanVar(value=self.config.use_network_storage)
        ttk.Checkbutton(main_frame, text="Usar armazenamento em rede (\\\\hostname\\LAUDO)",
                        variable=use_network_var).pack(anchor='w', pady=5)

        network_frame = ttk.Frame(main_frame)
        network_frame.pack(fill='x', pady=5)

        ttk.Label(network_frame, text="Hostname do servidor:").pack(anchor='w')
        hostname_var = tk.StringVar(value=self.config.server_hostname)
        ttk.Entry(network_frame, textvariable=hostname_var, width=40).pack(fill='x', pady=5)

        local_frame = ttk.LabelFrame(main_frame, text="Armazenamento Local", padding=10)
        local_frame.pack(fill='x', pady=10)

        ttk.Label(local_frame, text="Pasta base onde será criada a pasta LAUDO:").pack(anchor='w')
        path_frame = ttk.Frame(local_frame)
        path_frame.pack(fill='x', pady=5)

        local_path_var = tk.StringVar(value=self.config.local_base_path)
        path_entry = ttk.Entry(path_frame, textvariable=local_path_var, width=40)
        path_entry.pack(side='left', fill='x', expand=True, padx=(0, 5))

        def select_local_path():
            selected = filedialog.askdirectory(
                title="Selecione a pasta base (ex: C:\\ ou D:\\Dados)",
                mustexist=True
            )
            if selected:
                local_path_var.set(selected)

        ttk.Button(path_frame, text="Selecionar...", command=select_local_path).pack(side='right')

        ttk.Label(local_frame, text="Nota: O programa criará a pasta 'LAUDO' dentro do caminho escolhido,\n"
                                    "e dentro dela a estrutura TI_Data com as subpastas necessárias.",
                  font=('Arial', 9), foreground='#666666').pack(pady=5)

        backup_frame = ttk.LabelFrame(main_frame, text="Cópia Externa de Backup", padding=10)
        backup_frame.pack(fill='x', pady=10)

        ttk.Label(backup_frame, text="Pasta para cópia adicional dos backups (rede ou local):").pack(anchor='w')
        backup_path_frame = ttk.Frame(backup_frame)
        backup_path_frame.pack(fill='x', pady=5)

        backup_path_var = tk.StringVar(value=self.config.backup_external_path)
        backup_entry = ttk.Entry(backup_path_frame, textvariable=backup_path_var, width=40)
        backup_entry.pack(side='left', fill='x', expand=True, padx=(0, 5))

        def select_backup_path():
            selected = filedialog.askdirectory(
                title="Selecione a pasta para cópias de backup",
                mustexist=True
            )
            if selected:
                backup_path_var.set(selected)

        ttk.Button(backup_path_frame, text="Selecionar...", command=select_backup_path).pack(side='right')

        ttk.Label(backup_frame, text="Nota: Ao gerar um backup, uma cópia adicional será salva nesta pasta,\n"
                                     "dentro de uma subpasta com o nome do local de descarte mais utilizado.",
                  font=('Arial', 9), foreground='#666666').pack(pady=5)

        def toggle_frames(*args):
            if use_network_var.get():
                network_frame.pack(fill='x', pady=5, before=local_frame)
                local_frame.pack_forget()
                backup_frame.pack(fill='x', pady=10, after=network_frame)
            else:
                network_frame.pack_forget()
                local_frame.pack(fill='x', pady=10)
                backup_frame.pack(fill='x', pady=10, after=local_frame)

        use_network_var.trace_add('write', toggle_frames)
        toggle_frames()

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=20)

        def test_and_save():
            use_net = use_network_var.get()
            if use_net:
                hostname = hostname_var.get().strip()
                if not hostname:
                    messagebox.showwarning("Aviso", "Informe o hostname do servidor.")
                    return
                try:
                    test_path = Path(f"\\\\{hostname}\\LAUDO")
                    test_path.mkdir(parents=True, exist_ok=True)
                    test_file = test_path / "test_write.tmp"
                    test_file.write_text("test")
                    test_file.unlink()
                    messagebox.showinfo("Sucesso", "Conexão com o servidor estabelecida.")
                except (IOError, PermissionError) as e:
                    messagebox.showerror("Erro", f"Não foi possível acessar o servidor:\n{str(e)}")
                    return
                self.config.server_hostname = hostname
                self.config.use_network_storage = True
                self.config.local_base_path = ""
            else:
                local_path = local_path_var.get().strip()
                if not local_path:
                    messagebox.showwarning("Aviso", "Selecione uma pasta base para armazenamento local.")
                    return
                local_p = Path(local_path)
                if not local_p.exists():
                    messagebox.showerror("Erro", "A pasta selecionada não existe.")
                    return
                try:
                    test_file = local_p / "test_write.tmp"
                    test_file.write_text("test")
                    test_file.unlink()
                except (IOError, PermissionError) as e:
                    messagebox.showerror("Erro", f"Sem permissão de escrita na pasta:\n{str(e)}")
                    return
                self.config.local_base_path = local_path
                self.config.use_network_storage = False
                self.config.server_hostname = ""

            backup_path = backup_path_var.get().strip()
            if backup_path:
                backup_p = Path(backup_path)
                try:
                    backup_p.mkdir(parents=True, exist_ok=True)
                except (IOError, PermissionError) as e:
                    messagebox.showerror("Erro", f"Não foi possível criar a pasta de backup:\n{str(e)}")
                    return
            self.config.backup_external_path = backup_path

            try:
                with self.db_lock:
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('server_hostname', ?)
                    """, (self.config.server_hostname,))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('use_network_storage', ?)
                    """, ('1' if self.config.use_network_storage else '0',))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('local_base_path', ?)
                    """, (self.config.local_base_path,))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('backup_external_path', ?)
                    """, (self.config.backup_external_path,))
                    self.connection.commit()

                config_file = Path("system_config.json")
                with open(config_file, 'w', encoding='utf-8') as f:
                    json.dump({
                        'server_hostname': self.config.server_hostname,
                        'use_network_storage': self.config.use_network_storage,
                        'local_base_path': self.config.local_base_path,
                        'backup_external_path': self.config.backup_external_path
                    }, f, indent=4)

                messagebox.showinfo("Sucesso", "Configurações salvas. Reinicie o programa para aplicar.")
                dialog.destroy()
            except (sqlite3.Error, IOError) as e:
                logger.error(f"Erro ao salvar configuração: {e}")
                messagebox.showerror("Erro", f"Erro ao salvar configuração:\n{str(e)}")

        ttk.Button(btn_frame, text="Testar e Salvar", command=test_and_save,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Cancelar", command=dialog.destroy,
                   style='Modern.TButton').pack(side='right', padx=5)

    def test_server_connection(self):
        if not self.config.server_hostname:
            messagebox.showwarning("Aviso", "Nenhum servidor configurado.")
            return
        try:
            test_path = Path(f"\\\\{self.config.server_hostname}\\LAUDO")
            if test_path.exists():
                messagebox.showinfo("Conexão OK", f"Compartilhamento {test_path} acessível.")
            else:
                messagebox.showwarning("Aviso", f"Compartilhamento {test_path} não encontrado.")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao acessar servidor:\n{str(e)}")

    def print_selected_labels(self):
        if not self.permission_manager.require_permission('can_generate_reports', 'imprimir etiquetas'):
            return
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione pelo menos um equipamento.")
            return
        preview = messagebox.askyesno("Pré-visualização",
                                      "Deseja visualizar o código ZPL antes da impressão?\n"
                                      "A pré-visualização será exibida apenas para o primeiro equipamento.")
        equipment_list = []
        for item in selection:
            equip_id = self.tree.item(item)['values'][0]
            with self.db_lock:
                self.cursor.execute("SELECT * FROM equipments WHERE id = ?", (equip_id,))
                eq_row = self.cursor.fetchone()
            if eq_row:
                columns = ['id', 'type', 'brand', 'model', 'patrimony', 'serial',
                           'reused', 'ticket', 'assessment', 'photos', 'notes',
                           'notes_visible', 'location', 'technician', 'created_at', 'status']
                eq_dict = dict(zip(columns, eq_row))
                eq_dict['technician'] = self.technician_name
                equipment_list.append(eq_dict)
        if not equipment_list:
            return
        success = self.zebra_printer.print_equipment_labels_batch(equipment_list, preview)
        if success > 0:
            messagebox.showinfo("Sucesso", f"{success} de {len(equipment_list)} etiqueta(s) impressa(s).")
            # Registrar auditoria para cada etiqueta impressa
            for equip in equipment_list:
                self.audit_logger.log("IMPRESSAO_ETIQUETA", f"Etiqueta do equipamento ID {equip.get('id')}",
                                      equip.get('id'))
        else:
            messagebox.showwarning("Aviso", "Nenhuma etiqueta foi impressa.")

    def remove_template(self):
        self.template_path = None
        if hasattr(self, 'template_status'):
            self.template_status.config(text="Modelo de laudo: Nenhum modelo carregado")
        messagebox.showinfo("Sucesso", "Template de laudo removido. Será usado o modelo padrão.")
        logger.info("Template de laudo removido")

    def remove_bip_template(self):
        self.bip_template_path = None
        self.config.bip_template_path = None
        messagebox.showinfo("Sucesso", "Template BIP removido.")
        logger.info("Template BIP removido")

    def select_laudo_template(self):
        templates_dir = Path(self.base_dir) / "TEMPLATES"
        templates_dir.mkdir(exist_ok=True)
        files = list(templates_dir.glob("*.docx"))
        if not files:
            messagebox.showinfo("Info", "Nenhum template encontrado na pasta TEMPLATES.\n"
                                        "Copie seus modelos .docx para a pasta TEMPLATES.")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Selecionar Template de Laudo")
        dialog.geometry("400x300")
        dialog.transient(self.root)
        dialog.grab_set()
        ttk.Label(dialog, text="Escolha o template de laudo:").pack(pady=10)
        listbox = tk.Listbox(dialog, height=10)
        for f in files:
            listbox.insert(tk.END, f.name)
        listbox.pack(fill='both', expand=True, padx=10, pady=10)

        def select():
            sel = listbox.curselection()
            if not sel:
                messagebox.showwarning("Aviso", "Selecione um template.")
                return
            self.template_path = str(files[sel[0]])
            dialog.destroy()
            messagebox.showinfo("Sucesso", f"Template selecionado: {files[sel[0]].name}")

        ttk.Button(dialog, text="Selecionar", command=select).pack(pady=5)
        ttk.Button(dialog, text="Cancelar", command=dialog.destroy).pack(pady=5)

    def download_photo(self):
        if not self.permission_manager.require_permission('can_register', 'baixar fotos'):
            return
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um equipamento primeiro.")
            return
        item = self.tree.item(selection[0])
        equip_id = item['values'][0]
        with self.db_lock:
            self.cursor.execute("SELECT photos FROM equipments WHERE id = ?", (equip_id,))
            row = self.cursor.fetchone()
        if not row or not row[0]:
            messagebox.showwarning("Aviso", "Este equipamento não possui fotos.")
            return
        photo_paths = row[0].split(';')
        if not photo_paths:
            return
        if len(photo_paths) == 1:
            src = Path(photo_paths[0])
            if not src.exists():
                messagebox.showerror("Erro", "Arquivo de foto não encontrado.")
                return
            dst = filedialog.asksaveasfilename(
                title="Salvar Foto Como",
                defaultextension=".jpg",
                filetypes=[("JPEG files", "*.jpg"), ("PNG files", "*.png"), ("All files", "*.*")]
            )
            if dst:
                shutil.copy2(src, dst)
                messagebox.showinfo("Sucesso", f"Foto salva em: {dst}")
        else:
            dialog = tk.Toplevel(self.root)
            dialog.title("Selecionar Foto")
            dialog.geometry("300x200")
            dialog.transient(self.root)
            dialog.grab_set()
            ttk.Label(dialog, text="Selecione a foto para baixar:").pack(padx=10, pady=10)
            listbox = tk.Listbox(dialog, height=6)
            for i, path in enumerate(photo_paths):
                listbox.insert(tk.END, f"Foto {i + 1} - {Path(path).name}")
            listbox.pack(padx=10, pady=5, fill='both', expand=True)

            def download_selected():
                sel = listbox.curselection()
                if not sel:
                    messagebox.showwarning("Aviso", "Selecione uma foto.")
                    return
                src = Path(photo_paths[sel[0]])
                if not src.exists():
                    messagebox.showerror("Erro", "Arquivo não encontrado.")
                    return
                dst = filedialog.asksaveasfilename(
                    title="Salvar Foto Como",
                    defaultextension=".jpg",
                    filetypes=[("JPEG files", "*.jpg"), ("PNG files", "*.png"), ("All files", "*.*")]
                )
                if dst:
                    shutil.copy2(src, dst)
                    messagebox.showinfo("Sucesso", f"Foto salva em: {dst}")
                    dialog.destroy()

            btn_frame = ttk.Frame(dialog)
            btn_frame.pack(pady=10)
            ttk.Button(btn_frame, text="Baixar", command=download_selected).pack(side='left', padx=5)
            ttk.Button(btn_frame, text="Cancelar", command=dialog.destroy).pack(side='left', padx=5)

    def export_database(self):
        self.create_backup()

    def import_database(self):
        # Importação segura (sem sobrescrever tudo): usa o Merge Manager com suporte a ZIP
        # Mantém "Restaurar Backup" como a opção de sobrescrita total.
        self.import_zip_backup()

    def import_zip_backup(self):
        """Importa um ou mais BKPs .zip (equipments.db/equipaments.db + metadata.json/.jon) para o banco atual sem corromper dados.

        - Permite seleção de múltiplos ZIPs.
        - Não executa automaticamente: mostra um diálogo e exige clique em "Iniciar".
        - Para cada ZIP, usa MergeManager.import_from_zip com SAVEPOINT/rollback.
        """
        if not self.permission_manager.require_permission('can_manage_inventory', 'importar BKP ZIP'):
            return

        backup_dir = Path(self.base_dir) / "BACKUP"
        zip_files = filedialog.askopenfilenames(
            title="Selecionar BKP(s) (ZIP) para Importar",
            initialdir=str(backup_dir),
            filetypes=[("Arquivos ZIP", "*.zip"), ("Todos", "*.*")],
        )
        if not zip_files:
            return

        zip_paths = [Path(p) for p in zip_files if p]
        if not zip_paths:
            return

        # Validação mínima (não bloqueia por diferenças de versão)
        invalid: List[Path] = []
        for zp in zip_paths:
            try:
                if not self.validate_backup(str(zp)):
                    invalid.append(zp)
            except Exception:
                invalid.append(zp)

        if invalid:
            names = chr(10).join(f"- {p.name}" for p in invalid[:30])
            more = "" if len(invalid) <= 30 else f"{chr(10)}... e mais {len(invalid) - 30} arquivo(s)"
            msg = f"""Alguns BKPs parecem ter uma estrutura diferente do esperado.
    Ainda assim, posso tentar importar com validação e rollback.

    Arquivos:
    {names}{more}

    Deseja continuar?"""
            if not messagebox.askyesno("Aviso", msg):
                return

        dialog = tk.Toplevel(self.root)
        dialog.title("Importar BKP(s) ZIP")
        dialog.geometry("620x420")
        dialog.transient(self.root)
        dialog.grab_set()

        frm = ttk.Frame(dialog, padding=15)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Arquivos selecionados:", font=("Arial", 10, "bold")).pack(anchor="w")
        list_frame = ttk.Frame(frm)
        list_frame.pack(fill="both", expand=False, pady=(5, 10))

        lb = tk.Listbox(list_frame, height=min(10, max(4, len(zip_paths))), selectmode="browse")
        sb = ttk.Scrollbar(list_frame, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        for zp in zip_paths:
            lb.insert(tk.END, str(zp))

        ttk.Label(frm, text="Estratégia de importação:", font=("Arial", 10, "bold")).pack(anchor="w")
        strategy_var = tk.StringVar(value="new_only")
        strategy_combo = ttk.Combobox(frm, textvariable=strategy_var, state="readonly", width=25)
        strategy_combo["values"] = ("new_only", "update_existing", "merge")
        strategy_combo.pack(anchor="w", pady=(0, 10))

        status_var = tk.StringVar(value="Pronto para iniciar.")
        ttk.Label(frm, textvariable=status_var).pack(anchor="w", pady=(5, 10))

        progress_var = tk.DoubleVar(value=0.0)
        pbar = ttk.Progressbar(frm, variable=progress_var, maximum=max(1, len(zip_paths)))
        pbar.pack(fill="x", pady=(0, 10))

        btn_frame = ttk.Frame(frm)
        btn_frame.pack(fill="x", pady=(5, 0))

        def _close():
            try:
                dialog.grab_release()
            except Exception:
                pass
            dialog.destroy()

        def _start():
            btn_start.config(state="disabled")
            btn_cancel.config(state="disabled")
            strategy_combo.config(state="disabled")
            status_var.set("Processando... Aguarde.")

            strategy = (strategy_var.get() or "new_only").strip() or "new_only"

            # Auditoria
            try:
                self.audit_logger.log(
                    "IMPORT_ZIP",
                    f"Importação BKP(s) ZIP: {len(zip_paths)} arquivo(s) (estratégia={strategy})",
                )
            except Exception as e:
                logger.debug(f"Falha ao registrar auditoria de importação: {e}")

            def worker():
                summary = {
                    "total": 0,
                    "adicionados": 0,
                    "atualizados": 0,
                    "ignorados": 0,
                    "fotos_copiadas": 0,
                    "erros": [],
                    "arquivos": 0,
                }
                try:
                    for idx, zp in enumerate(zip_paths, start=1):
                        try:
                            self.root.after(0, lambda i=idx, p=zp: status_var.set(
                                f"Importando ({i}/{len(zip_paths)}): {p.name}"))
                            res = self.merge_manager.import_from_zip(zp, strategy)
                            summary["arquivos"] += 1
                            for k in ("total", "adicionados", "atualizados", "ignorados", "fotos_copiadas"):
                                summary[k] += int(res.get(k, 0) or 0)
                            errs = res.get("erros") or []
                            if errs:
                                summary["erros"].extend([f"{zp.name}: {e}" for e in errs][:2000])
                        except Exception as e:
                            logger.exception(f"Erro ao importar BKP ZIP '{zp}': {e}")
                            summary["erros"].append(f"{zp.name}: {e}")
                        finally:
                            self.root.after(0, lambda v=idx: progress_var.set(float(v)))

                    # autosave espelho (não travar)
                    try:
                        self.root.after(0, lambda: self._autosave_mirror("import_zip_multi"))
                    except Exception:
                        pass

                    def _ui_done():
                        status_var.set(
                            f"Concluído. Arquivos: {summary['arquivos']} | Registros: {summary['total']} | "
                            f"Add: {summary['adicionados']} | Upd: {summary['atualizados']} | "
                            f"Ign: {summary['ignorados']} | Fotos: {summary['fotos_copiadas']} | "
                            f"Erros: {len(summary['erros'])}"
                        )
                        msg = f"""Importação ZIP Concluída!

    Arquivos processados: {summary['arquivos']}
    Total de registros processados: {summary['total']}
    Registros adicionados: {summary['adicionados']}
    Registros atualizados: {summary['atualizados']}
    Registros ignorados: {summary['ignorados']}
    Fotos copiadas: {summary['fotos_copiadas']}

    Erros encontrados: {len(summary['erros'])}"""
                        if summary["erros"]:
                            preview = chr(10).join(f"- {e}" for e in summary["erros"][:15])
                            more2 = "" if len(
                                summary["erros"]) <= 15 else f"{chr(10)}... e mais {len(summary['erros']) - 15} erro(s)"
                            msg += f"""{chr(10)}{chr(10)}Primeiros erros:
    {preview}{more2}"""
                        messagebox.showinfo("Resultado", msg)
                        _close()

                    self.root.after(0, _ui_done)

                except Exception as e:
                    logger.exception(f"Erro ao importar BKP(s) ZIP: {e}")

                    def _ui_err():
                        status_var.set("Falha na importação.")
                        messagebox.showerror("Erro", f"Erro ao importar BKP(s) ZIP: {e}")
                        btn_cancel.config(state="normal")

                    self.root.after(0, _ui_err)

            threading.Thread(target=worker, daemon=True).start()

        btn_start = ttk.Button(btn_frame, text="Iniciar", style="Modern.TButton", command=_start)
        btn_start.pack(side="left", padx=(0, 10))

        btn_cancel = ttk.Button(btn_frame, text="Cancelar", style="Modern.TButton", command=_close)
        btn_cancel.pack(side="left")

    def restore_bkp_with_mirror(self):
        """Restaura um BKP .zip utilizando o espelho interno como base segura.

        Fluxo:
        1) Restaura o sistema a partir do espelho interno (último estado conhecido bom).
        2) Importa o BKP ZIP por cima usando estratégia segura (apenas novos registros), com rollback.
        3) Salva automaticamente um novo espelho ao final.
        """
        if not self.permission_manager.require_permission('can_manage_inventory', 'restaurar BKP com espelho'):
            return

        if not messagebox.askyesno(
                "Restaurar BKP com Espelho",
                "Este processo irá:\n"
                "  1) Restaurar o sistema a partir do ESPELHO interno (base segura)\n"
                "  2) Importar o BKP ZIP (apenas novos registros)\n\n"
                "Recomenda-se fechar outras instâncias do sistema.\n\n"
                "Deseja continuar?"
        ):
            return

        backup_dir = Path(self.base_dir) / "BACKUP"
        zip_file = filedialog.askopenfilename(
            title="Selecionar BKP (ZIP) para Restaurar com Espelho",
            initialdir=str(backup_dir),
            filetypes=[("Arquivos ZIP", "*.zip"), ("Todos", "*.*")]
        )
        if not zip_file:
            return

        try:
            # Garante que existe espelho (se não existir, cria agora)
            if not getattr(self.mirror_manager, "mirror_file", None) or not self.mirror_manager.mirror_file.exists():
                self.mirror_manager.create_mirror(force=True)

            # 1) Restaura do espelho interno
            self.audit_logger.log("RESTORE_MIRROR_BASE", "Restauração base a partir do espelho interno")
            self.mirror_manager.restore_from_mirror()

            # Reabre conexão (o MirrorManager já copia o DB)
            try:
                self.connection.close()
            except Exception:
                pass
            self.connection = sqlite3.connect(self.db_path, check_same_thread=False)
            self.cursor = self.connection.cursor()

            # 2) Importa BKP ZIP por cima (seguro)
            strategy = "new_only"
            self.audit_logger.log("RESTORE_BKP_WITH_MIRROR", f"BKP={Path(zip_file).name} strategy={strategy}")
            result = self.merge_manager.import_from_zip(Path(zip_file), strategy)

            # 3) Atualiza UI e espelho
            self.load_equipments()
            self._autosave_mirror(reason="restore_bkp_with_mirror")

            try:
                self.merge_manager._show_merge_report_zip(result)
            except Exception:
                messagebox.showinfo("Restaurar BKP com Espelho",
                                    f"Total: {result.get('total', 0)}\n"
                                    f"Adicionados: {result.get('adicionados', 0)}\n"
                                    f"Atualizados: {result.get('atualizados', 0)}\n"
                                    f"Ignorados: {result.get('ignorados', 0)}\n"
                                    f"Arquivos: {result.get('fotos_copiadas', 0)}\n"
                                    f"Erros: {len(result.get('erros', []))}")
        except Exception as e:
            logger.error(f"Erro no processo restaurar BKP com espelho: {e}", exc_info=True)
            messagebox.showerror("Erro", f"Falha ao restaurar BKP com espelho: {e}")

    def validate_backup(self, zip_path: str) -> bool:
        try:
            with zipfile.ZipFile(zip_path, 'r') as zf:
                files = zf.namelist()
                logger.debug(f"Arquivos no backup: {files}")
                # Aceita variações comuns (equipments.db / equipaments.db) e metadata.json / metadata.jon
                db_name = None
                for candidate in ['equipments.db', 'equipaments.db']:
                    if candidate in files:
                        db_name = candidate
                        break
                has_db = db_name is not None
                has_meta = any(f in ['metadata.json', 'metadata.jon'] for f in files)
                if not (has_db and has_meta):
                    logger.warning(f"Backup inválido: db={has_db} ({db_name}), metadata={has_meta}")
                    return False

                meta_file = 'metadata.json' if 'metadata.json' in files else 'metadata.jon'
                meta_data = zf.read(meta_file)
                meta = json.loads(meta_data)

                # Compatibilidade: versões podem usar backup_date ou export_date.
                # Alguns BKPs antigos podem não ter nenhum desses campos; nesse caso,
                # seguimos em frente e usamos a data atual apenas para rastreabilidade.
                if not isinstance(meta, dict):
                    meta = {}
                if ('backup_date' not in meta) and ('export_date' not in meta):
                    logger.warning("metadata não contém 'backup_date' nem 'export_date' — continuando com data atual")
                    meta['export_date'] = datetime.now().isoformat(timespec='seconds')

                # Verifica integridade do banco de dados extraído
                with tempfile.TemporaryDirectory() as temp_dir:
                    db_path = Path(temp_dir) / "equipments.db"
                    with open(db_path, 'wb') as f:
                        f.write(zf.read(db_name))
                    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                    cursor = conn.cursor()
                    cursor.execute("PRAGMA integrity_check")
                    integrity = cursor.fetchone()[0]
                    conn.close()
                    if integrity != 'ok':
                        logger.warning(f"Banco de dados com problemas: {integrity}")
                        return False
            return True
        except (zipfile.BadZipFile, json.JSONDecodeError, KeyError, sqlite3.Error) as e:
            logger.error(f"Erro ao validar backup: {e}")
            return False

    def load_equipment_list(self):
        self.equipment_listbox.delete(0, tk.END)
        try:
            with self.db_lock:
                self.cursor.execute("""
                    SELECT id, type, brand, model, patrimony
                    FROM equipments
                    WHERE status = 'Descartado'
                    ORDER BY created_at DESC
                """)
                for row in self.cursor.fetchall():
                    display = f"{row[0]} - {row[1]} {row[2] or ''} {row[3] or ''} ({row[4] or 'S/P'})"
                    self.equipment_listbox.insert(tk.END, display)
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar lista de equipamentos: {e}")
            messagebox.showerror("Erro", f"Erro ao carregar equipamentos: {str(e)}")

    def select_all_equipments(self):
        self.equipment_listbox.selection_set(0, tk.END)

    def deselect_all_equipments(self):
        self.equipment_listbox.selection_clear(0, tk.END)

    def on_date_filter_selected(self, event=None):
        if self.filter_date.get() == 'Personalizado':
            self.custom_date_frame.grid()
        else:
            self.custom_date_frame.grid_remove()

    def restore_backup(self):
        if not messagebox.askyesno("Atenção",
                                   "Restaurar backup substituirá TODOS os dados atuais.\n"
                                   "Recomenda-se fazer um backup antes.\n\n"
                                   "Deseja continuar?"):
            return

        try:
            backup_dir = Path(self.base_dir) / "BACKUP"
            backup_file = filedialog.askopenfilename(
                title="Selecionar Backup",
                initialdir=str(backup_dir),
                filetypes=[("Arquivos ZIP", "*.zip"), ("Todos", "*.*")]
            )
            if not backup_file:
                return

            if not self.validate_backup(backup_file):
                messagebox.showerror("Erro", "Arquivo de backup inválido ou corrompido.")
                return

            self.create_backup()

            with tempfile.TemporaryDirectory() as temp_dir:
                with zipfile.ZipFile(backup_file, 'r') as zf:
                    safe_extract_zip(zf, temp_dir)

                # Compatibilidade: o backup pode conter equipments.db ou equipaments.db
                db_backup = Path(temp_dir) / "equipments.db"
                if not db_backup.exists():
                    alt = Path(temp_dir) / "equipaments.db"
                    if alt.exists():
                        db_backup = alt
                if db_backup.exists():
                    shutil.copy2(db_backup, self.db_path)

                for item in Path(temp_dir).iterdir():
                    src = item
                    dst = Path(self.base_dir) / item.name
                    if src.is_dir() and item.name not in ['BACKUP']:
                        if dst.exists():
                            shutil.rmtree(dst)
                        shutil.copytree(src, dst)

            self.connection.close()
            self.connection = sqlite3.connect(self.db_path, check_same_thread=False)
            self.cursor = self.connection.cursor()

            messagebox.showinfo("Restauração Concluída",
                                "Backup restaurado com sucesso!\n"
                                "Reinicie o programa para aplicar todas as mudanças.")
            logger.info(f"Backup restaurado de: {backup_file}")
        except Exception as e:
            logger.error(f"Erro ao restaurar backup: {e}")
            messagebox.showerror("Erro", f"Erro ao restaurar backup: {str(e)}")

    def _check_db_integrity(self) -> str:
        try:
            with self.db_lock:
                self.cursor.execute("PRAGMA integrity_check")
                result = self.cursor.fetchone()
                return result[0] if result else "unknown"
        except sqlite3.Error:
            return "error"

    def add_new_location(self):
        new_location = self.location_var.get().strip()
        if not new_location:
            messagebox.showwarning("Aviso", "Informe o nome do local de descarte.")
            return
        try:
            with self.db_lock:
                self.cursor.execute("INSERT OR IGNORE INTO locations (name) VALUES (?)", (new_location,))
                self.connection.commit()
            self.load_locations()
            self.audit_logger.log("LOCAL_ADICIONADO", f"Novo local: {new_location}")
            messagebox.showinfo("Sucesso", f"Local '{new_location}' adicionado com sucesso!")
        except sqlite3.Error as e:
            logger.error(f"Erro ao adicionar local: {e}")
            messagebox.showerror("Erro", f"Erro ao adicionar local: {str(e)}")

    def on_type_selected(self, event=None):
        equipment_type = self.type_var.get()
        if equipment_type == "Outro":
            self.add_custom_equipment_type()
        elif equipment_type in ['Computador', 'Notebook'] and self.default_assessments.get(equipment_type):
            self.assessment_text.delete(1.0, tk.END)
            self.assessment_text.insert(tk.END, self.default_assessments[equipment_type])
        self.update_warranty_button_visibility()

    def add_custom_equipment_type(self):
        new_type = simpledialog.askstring("Novo Tipo", "Nome do novo tipo de equipamento:")
        if new_type and new_type.strip():
            new_type = new_type.strip()
            try:
                with self.db_lock:
                    self.cursor.execute("""
                        INSERT OR IGNORE INTO custom_types (name) VALUES (?)
                    """, (new_type,))
                    self.connection.commit()
                self.load_custom_equipment_types()
                self.type_combo['values'] = list(self.type_combo['values']) + [new_type]
                self.type_var.set(new_type)
            except sqlite3.Error as e:
                logger.error(f"Erro ao adicionar tipo personalizado: {e}")

    def _sanitize_filename(self, filename: str) -> str:
        return re.sub(r'[<>:"/\\|?*]', '_', filename)

    def add_photos(self):
        file_paths = filedialog.askopenfilenames(
            title="Selecionar Fotos",
            filetypes=[("Imagens", "*.jpg *.jpeg *.png *.bmp *.gif"), ("Todos", "*.*")]
        )
        if file_paths:
            valid_paths = []
            for path in file_paths:
                try:
                    dest_dir = Path(self.base_dir) / "FOTOS"
                    dest_dir.mkdir(exist_ok=True)
                    filename = self._sanitize_filename(Path(path).name)
                    dest_path = dest_dir / filename
                    counter = 1
                    while dest_path.exists():
                        name, ext = filename.rsplit('.', 1)
                        dest_path = dest_dir / f"{name}_{counter}.{ext}"
                        counter += 1
                    shutil.copy2(path, dest_path)
                    valid_paths.append(str(dest_path))
                except (IOError, PermissionError) as e:
                    logger.warning(f"Erro ao copiar foto {path}: {e}")
            if valid_paths:
                self.photo_paths.extend(valid_paths)
                messagebox.showinfo("Sucesso", f"{len(valid_paths)} foto(s) adicionada(s)!")
            else:
                messagebox.showwarning("Aviso", "Nenhuma foto foi adicionada.")

    def view_details(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um equipamento para ver detalhes.")
            return
        item = self.tree.item(selection[0])
        equip_id = item['values'][0]
        self.audit_logger.log("VISUALIZACAO", f"Visualizou detalhes do equipamento ID {equip_id}", equip_id)
        try:
            with self.db_lock:
                self.cursor.execute("SELECT * FROM equipments WHERE id = ?", (equip_id,))
                equipment = self.cursor.fetchone()
            if not equipment:
                messagebox.showerror("Erro", "Equipamento não encontrado!")
                return
            detail_window = tk.Toplevel(self.root)
            detail_window.title(f"Detalhes do Equipamento #{equip_id}")
            detail_window.geometry("600x500")
            detail_window.transient(self.root)
            detail_window.grab_set()
            main_frame = ttk.Frame(detail_window, padding=10)
            main_frame.pack(fill='both', expand=True)
            fields = [
                ("ID:", equipment[0]),
                ("Tipo:", equipment[1]),
                ("Marca:", equipment[2] or "N/A"),
                ("Modelo:", equipment[3] or "N/A"),
                ("Patrimônio:", equipment[4] or "N/A"),
                ("Nº Série:", equipment[5] or "N/A"),
                ("Local de Descarte:", equipment[12] or "N/A"),
                ("Reaproveitado:", "Sim" if equipment[6] else "Não"),
                ("Chamado:", equipment[7] or "N/A"),
                ("Avaliação Técnica:", equipment[8] or "N/A"),
                ("Notas:", equipment[10] or "N/A"),
                ("Notas Visíveis:", "Sim" if equipment[11] else "Não"),
                ("Técnico:", equipment[13] or "N/A"),
                ("Data:", equipment[14] or "N/A"),
            ]
            row = 0
            for label, value in fields:
                ttk.Label(main_frame, text=label, font=('Arial', 10, 'bold')).grid(
                    row=row, column=0, sticky='w', pady=2)
                ttk.Label(main_frame, text=str(value), wraplength=400).grid(
                    row=row, column=1, sticky='w', pady=2, padx=10)
                row += 1
            btn_frame = ttk.Frame(detail_window)
            btn_frame.pack(fill='x', padx=10, pady=10)
            ttk.Button(btn_frame, text="Fechar",
                       command=detail_window.destroy).pack(side='right', padx=5)
            self.audit_logger.log("VISUALIZACAO", f"Visualizou detalhes do equipamento ID {equip_id}", equip_id)
        except sqlite3.Error as e:
            logger.error(f"Erro ao exibir detalhes: {e}")
            messagebox.showerror("Erro", f"Erro ao exibir detalhes: {str(e)}")

    def clear_form(self):
        self.type_var.set('')
        self.brand_entry.delete(0, tk.END)
        self.model_entry.delete(0, tk.END)
        self.patrimony_entry.delete(0, tk.END)
        self.serial_entry.delete(0, tk.END)
        self.reused_var.set(False)
        self.ticket_entry.delete(0, tk.END)
        self.assessment_text.delete(1.0, tk.END)
        self.notes_text.delete(1.0, tk.END)
        self.notes_visible_var.set(False)
        self.location_var.set('')
        self.photo_paths = []
        if hasattr(self, 'technician_combo'):
            self.technician_combo.set('')

    def load_equipments(self, append=False):
        if not self.permission_manager.require_permission('can_register', 'visualizar equipamentos'):
            return
        try:
            query = """
                SELECT id, type, brand, model, patrimony, serial, reused, ticket,
                       location, created_by, created_at
                FROM equipments
                WHERE status = 'Descartado'
            """
            params = []
            if self.filter_type.get() != 'Todos':
                query += " AND type = ?"
                params.append(self.filter_type.get())
            if self.filter_reused.get() != 'Todos':
                reused_val = 1 if self.filter_reused.get() == 'Sim' else 0
                query += " AND reused = ?"
                params.append(reused_val)
            if self.filter_technician.get() != 'Todos':
                query += " AND created_by = ?"
                params.append(self.filter_technician.get())
            date_filter = self.filter_date.get()
            if date_filter != 'Todos':
                if date_filter == 'Hoje':
                    query += " AND date(created_at) = date('now')"
                elif date_filter == 'Ontem':
                    query += " AND date(created_at) = date('now', '-1 day')"
                elif date_filter == 'Esta semana':
                    query += " AND date(created_at) >= date('now', 'weekday 0', '-7 days')"
                elif date_filter == 'Este mês':
                    query += " AND strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')"
                elif date_filter == 'Personalizado':
                    date_from = self.filter_date_from.get().strip()
                    date_to = self.filter_date_to.get().strip()
                    if date_from:
                        query += " AND date(created_at) >= ?"
                        params.append(date_from)
                    if date_to:
                        query += " AND date(created_at) <= ?"
                        params.append(date_to)
            search_term = self.search_entry.get().strip()
            if search_term:
                search_term = f"%{search_term}%"
                query += """ AND (type LIKE ? OR brand LIKE ? OR model LIKE ?
                             OR patrimony LIKE ? OR serial LIKE ? OR ticket LIKE ?)"""
                params.extend([search_term] * 6)
            query += " ORDER BY created_at DESC"

            count_query = "SELECT COUNT(*) FROM (" + query + ")"
            with self.db_lock:
                self.cursor.execute(count_query, params)
                self.total_records = self.cursor.fetchone()[0]

            if not append:
                self.current_page = 0
            offset = self.current_page * self.page_size
            query += " LIMIT ? OFFSET ?"
            params.extend([self.page_size, offset])

            with self.db_lock:
                self.cursor.execute(query, params)
                equipments = self.cursor.fetchall()

            if not append:
                for item in self.tree.get_children():
                    self.tree.delete(item)

            for eq in equipments:
                reused_text = "Sim" if eq[6] else "Não"
                try:
                    date_obj = datetime.strptime(eq[10], '%Y-%m-%d %H:%M:%S')
                    date_str = date_obj.strftime('%d/%m/%Y %H:%M')
                except ValueError:
                    date_str = eq[10]
                self.tree.insert('', 'end', values=(
                    eq[0], eq[1], eq[2] or 'N/A', eq[3] or 'N/A',
                    eq[4] or 'N/A', eq[5] or 'N/A', reused_text,
                    eq[7] or 'N/A', eq[8] or 'N/A', eq[9] or 'N/A', date_str
                ))
            displayed = min((self.current_page + 1) * self.page_size, self.total_records)
            self.count_label.config(text=f"Total: {self.total_records} equipamentos (mostrando {displayed})")
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar equipamentos: {e}")
            messagebox.showerror("Erro", f"Erro ao carregar equipamentos: {str(e)}")

    def generate_report_from_selection(self):
        if not self.permission_manager.require_permission('can_generate_reports', 'gerar laudos'):
            return
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um equipamento para gerar laudo.")
            return

        technician = self.permission_manager.select_technician_with_password(
            "Autenticação para Laudo Individual"
        )
        if not technician:
            return

        location = simpledialog.askstring("Local de Descarte",
                                          "Digite o local de descarte:")
        if not location:
            messagebox.showwarning("Aviso", "Local de descarte é obrigatório.")
            return

        item = self.tree.item(selection[0])
        equip_id = item['values'][0]
        with self.db_lock:
            self.cursor.execute("SELECT * FROM equipments WHERE id = ?", (equip_id,))
            equipment = self.cursor.fetchone()
        if equipment and self.generate_technical_report(equipment, technician, location):
            messagebox.showinfo("Sucesso", "Laudo gerado com sucesso!")

    def generate_selected_reports(self):
        selected_indices = self.equipment_listbox.curselection()
        if not selected_indices:
            messagebox.showwarning("Aviso", "Selecione pelo menos um equipamento.")
            return

        technician = self.permission_manager.select_technician_with_password(
            "Autenticação para Laudos em Lote"
        )
        if not technician:
            return

        location = simpledialog.askstring(
            "Local de Descarte",
            "Digite o local de descarte para todos os equipamentos selecionados:"
        )
        if not location:
            messagebox.showwarning("Aviso", "Local de descarte é obrigatório.")
            return

        equipment_ids = []
        for idx in selected_indices:
            item_text = self.equipment_listbox.get(idx)
            equip_id = item_text.split(' - ')[0]
            equipment_ids.append(equip_id)

        placeholders = ','.join('?' * len(equipment_ids))
        with self.db_lock:
            self.cursor.execute(f"""
                SELECT * FROM equipments
                WHERE id IN ({placeholders})
            """, equipment_ids)
            selected_equipments = self.cursor.fetchall()

        success = 0
        for eq in selected_equipments:
            if self.generate_technical_report(eq, technician, location):
                success += 1

        messagebox.showinfo("Concluído",
                            f"Laudos gerados: {success} de {len(selected_equipments)}")
        logger.info(f"Laudos em lote gerados: {success}/{len(selected_equipments)} por {technician}")

    def generate_custom_pdf_report(self, selected_fields, filters):
        if not REPORTLAB_AVAILABLE:
            messagebox.showerror("Erro", "reportlab não instalado.")
            return

        field_map = {
            'Tipo': 'type', 'Marca': 'brand', 'Modelo': 'model',
            'Patrimônio': 'patrimony', 'Nº Série': 'serial', 'Reaproveitado': 'reused',
            'Chamado': 'ticket', 'Avaliação Técnica': 'assessment', 'Data': 'created_at',
            'Notas': 'notes', 'Local': 'location', 'Técnico': 'created_by'
        }

        db_fields = [field_map[f] for f in selected_fields if f in field_map]
        if not db_fields:
            return

        query = "SELECT " + ", ".join(db_fields) + " FROM equipments WHERE status = 'Descartado'"
        params = []

        if filters['type'] != 'Todos':
            query += " AND type = ?"
            params.append(filters['type'])
        if filters['reused'] != 'Todos':
            reused_val = 1 if filters['reused'] == 'Sim' else 0
            query += " AND reused = ?"
            params.append(reused_val)
        if filters['date'] != 'Todos':
            if filters['date'] == 'Hoje':
                query += " AND date(created_at) = date('now')"
            elif filters['date'] == 'Ontem':
                query += " AND date(created_at) = date('now', '-1 day')"
            elif filters['date'] == 'Esta semana':
                query += " AND date(created_at) >= date('now', 'weekday 0', '-7 days')"
            elif filters['date'] == 'Este mês':
                query += " AND strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')"
            elif filters['date'] == 'Personalizado':
                if filters['date_from']:
                    query += " AND date(created_at) >= ?"
                    params.append(filters['date_from'])
                if filters['date_to']:
                    query += " AND date(created_at) <= ?"
                    params.append(filters['date_to'])

        query += " ORDER BY created_at DESC"

        try:
            with self.db_lock:
                self.cursor.execute(query, params)
                data = self.cursor.fetchall()

            if not data:
                messagebox.showinfo("Info", "Nenhum dado encontrado.")
                return

            save_dir = Path(self.base_dir) / "PDF"
            save_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_path = save_dir / f"Relatorio_Personalizado_{timestamp}.pdf"

            doc = SimpleDocTemplate(
                str(file_path),
                pagesize=A4,
                rightMargin=2 * cm,
                leftMargin=2 * cm,
                topMargin=2 * cm,
                bottomMargin=2 * cm
            )
            styles = getSampleStyleSheet()
            elements = []

            elements.append(Paragraph("Relatório Personalizado de Equipamentos", styles['Title']))
            elements.append(Spacer(1, 0.5 * cm))
            elements.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M')}", styles['Normal']))
            elements.append(Spacer(1, 1 * cm))

            table_data = []
            table_data.append(selected_fields)
            for row in data:
                row_data = []
                for idx, val in enumerate(row):
                    if selected_fields[idx] == 'Reaproveitado' and isinstance(val, int):
                        val = "Sim" if val else "Não"
                    row_data.append(str(val))
                table_data.append(row_data)

            table = Table(table_data, repeatRows=1)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498db')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 9),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.whitesmoke, colors.lightgrey]),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
            ]))
            elements.append(table)

            doc.build(elements)
            messagebox.showinfo("Sucesso", f"Relatório PDF gerado:\n{file_path}")
            if messagebox.askyesno("Abrir", "Deseja abrir o arquivo?"):
                self._open_file(str(file_path))

        except Exception as e:
            logger.error(f"Erro ao gerar PDF personalizado: {e}")
            messagebox.showerror("Erro", f"Erro ao gerar PDF: {str(e)}")

    def generate_custom_word_report(self, selected_fields, filters):
        if not DOCX_AVAILABLE:
            messagebox.showerror("Erro", "python-docx não instalado.")
            return

        field_map = {
            'Tipo': 'type', 'Marca': 'brand', 'Modelo': 'model',
            'Patrimônio': 'patrimony', 'Nº Série': 'serial', 'Reaproveitado': 'reused',
            'Chamado': 'ticket', 'Avaliação Técnica': 'assessment', 'Data': 'created_at',
            'Notas': 'notes', 'Local': 'location', 'Técnico': 'created_by'
        }

        db_fields = [field_map[f] for f in selected_fields if f in field_map]
        if not db_fields:
            return

        query = "SELECT " + ", ".join(db_fields) + " FROM equipments WHERE status = 'Descartado'"
        params = []

        if filters['type'] != 'Todos':
            query += " AND type = ?"
            params.append(filters['type'])
        if filters['reused'] != 'Todos':
            reused_val = 1 if filters['reused'] == 'Sim' else 0
            query += " AND reused = ?"
            params.append(reused_val)
        if filters['date'] != 'Todos':
            if filters['date'] == 'Hoje':
                query += " AND date(created_at) = date('now')"
            elif filters['date'] == 'Ontem':
                query += " AND date(created_at) = date('now', '-1 day')"
            elif filters['date'] == 'Esta semana':
                query += " AND date(created_at) >= date('now', 'weekday 0', '-7 days')"
            elif filters['date'] == 'Este mês':
                query += " AND strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')"
            elif filters['date'] == 'Personalizado':
                if filters['date_from']:
                    query += " AND date(created_at) >= ?"
                    params.append(filters['date_from'])
                if filters['date_to']:
                    query += " AND date(created_at) <= ?"
                    params.append(filters['date_to'])

        query += " ORDER BY created_at DESC"

        try:
            with self.db_lock:
                self.cursor.execute(query, params)
                data = self.cursor.fetchall()

            if not data:
                messagebox.showinfo("Info", "Nenhum dado encontrado.")
                return

            save_dir = Path(self.base_dir) / "RELATORIOS"
            save_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_path = save_dir / f"Relatorio_Personalizado_{timestamp}.docx"

            document = Document()
            document.add_heading('Relatório Personalizado de Equipamentos', 0)
            document.add_paragraph(f'Gerado em: {datetime.now().strftime("%d/%m/%Y %H:%M")}')
            document.add_paragraph()

            table = document.add_table(rows=1, cols=len(selected_fields))
            table.style = 'Table Grid'

            hdr_cells = table.rows[0].cells
            for i, field in enumerate(selected_fields):
                hdr_cells[i].text = field

            for row_data in data:
                row_cells = table.add_row().cells
                for i, val in enumerate(row_data):
                    if selected_fields[i] == 'Reaproveitado' and isinstance(val, int):
                        val = "Sim" if val else "Não"
                    row_cells[i].text = str(val)

            document.save(str(file_path))
            messagebox.showinfo("Sucesso", f"Relatório Word gerado:\n{file_path}")
            if messagebox.askyesno("Abrir", "Deseja abrir o arquivo?"):
                self._open_file(str(file_path))

        except Exception as e:
            logger.error(f"Erro ao gerar Word personalizado: {e}")
            messagebox.showerror("Erro", f"Erro ao gerar Word: {str(e)}")

    def generate_detailed_report(self):
        if not self.permission_manager.require_permission('can_generate_reports', 'gerar relatórios'):
            return
        try:
            report_type = self.report_type.get()
            with self.db_lock:
                if report_type == "reused":
                    self.cursor.execute("""
                        SELECT id, type, brand, model, patrimony, serial, reused, ticket,
                               location, notes, notes_visible, created_by, created_at
                        FROM equipments
                        WHERE reused = 1 AND status = 'Descartado'
                        ORDER BY created_at DESC
                    """)
                else:
                    self.cursor.execute("""
                        SELECT id, type, brand, model, patrimony, serial, reused, ticket,
                               location, notes, notes_visible, created_by, created_at
                        FROM equipments
                        WHERE status = 'Descartado'
                        ORDER BY created_at DESC
                    """)
                equipments = self.cursor.fetchall()
            if not equipments:
                messagebox.showinfo("Info", "Nenhum equipamento encontrado para o relatório.")
                return
            try:
                from docx import Document
                from docx.shared import Pt, Inches
                from docx.enum.text import WD_ALIGN_PARAGRAPH
            except ImportError:
                messagebox.showerror("Erro",
                                     "Biblioteca python-docx não instalada.\n"
                                     "Instale com: pip install python-docx")
                return
            document = Document()
            title = document.add_heading('RELATÓRIO DE EQUIPAMENTOS DESCARTADOS', 0)
            title.alignment = WD_ALIGN_PARAGRAPH.CENTER
            subtitle = document.add_paragraph('Empresa')
            subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
            subtitle.add_run(f'\nGerado em: {datetime.now().strftime("%d/%m/%Y %H:%M")}').font.size = Pt(10)
            document.add_paragraph()
            num_columns = 8
            if self.include_notes_var.get():
                num_columns += 1
            if self.include_location_var.get():
                num_columns += 1
            if self.include_technician_var.get():
                num_columns += 1
            table = document.add_table(rows=1, cols=num_columns)
            table.style = 'Table Grid'
            header_cells = table.rows[0].cells
            col_idx = 0
            header_cells[col_idx].text = 'Tipo';
            col_idx += 1
            header_cells[col_idx].text = 'Marca';
            col_idx += 1
            header_cells[col_idx].text = 'Modelo';
            col_idx += 1
            header_cells[col_idx].text = 'Patrimônio';
            col_idx += 1
            header_cells[col_idx].text = 'Nº Série';
            col_idx += 1
            if report_type != "reused":
                header_cells[col_idx].text = 'Reaproveitado';
                col_idx += 1
            header_cells[col_idx].text = 'Chamado';
            col_idx += 1
            if self.include_location_var.get():
                header_cells[col_idx].text = 'Local';
                col_idx += 1
            if self.include_technician_var.get():
                header_cells[col_idx].text = 'Técnico';
                col_idx += 1
            header_cells[col_idx].text = 'Data';
            col_idx += 1
            if self.include_notes_var.get():
                header_cells[col_idx].text = 'Notas'
            for eq in equipments:
                row_cells = table.add_row().cells
                col_idx = 0
                row_cells[col_idx].text = eq[1];
                col_idx += 1
                row_cells[col_idx].text = eq[2] or '';
                col_idx += 1
                row_cells[col_idx].text = eq[3] or '';
                col_idx += 1
                row_cells[col_idx].text = eq[4] or '';
                col_idx += 1
                row_cells[col_idx].text = eq[5] or '';
                col_idx += 1
                if report_type != "reused":
                    row_cells[col_idx].text = 'Sim' if eq[6] else 'Não';
                    col_idx += 1
                row_cells[col_idx].text = eq[7] or '';
                col_idx += 1
                if self.include_location_var.get():
                    row_cells[col_idx].text = eq[8] or '';
                    col_idx += 1
                if self.include_technician_var.get():
                    row_cells[col_idx].text = eq[11] or '';
                    col_idx += 1
                row_cells[col_idx].text = eq[12] or '';
                col_idx += 1
                if self.include_notes_var.get() and eq[10]:
                    row_cells[col_idx].text = eq[9] or ''
            save_dir = Path(self.base_dir) / "RELATORIOS"
            save_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"Relatorio_Equipamentos_{timestamp}.docx"
            file_path = save_dir / filename
            document.save(str(file_path))
            if messagebox.askyesno("Sucesso", f"Relatório gerado com sucesso!\n\nDeseja abrir o arquivo?"):
                self._open_file(str(file_path))
        except Exception as e:
            logger.error(f"Erro ao gerar relatório: {e}")
            messagebox.showerror("Erro", f"Erro ao gerar relatório: {str(e)}")

    def generate_excel_report(self):
        if not self.permission_manager.require_permission('can_generate_reports', 'gerar relatórios'):
            return
        try:
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font, Alignment
                from openpyxl.utils import get_column_letter
            except ImportError:
                messagebox.showerror("Erro",
                                     "Biblioteca openpyxl não instalada.\n"
                                     "Instale com: pip install openpyxl")
                return
            with self.db_lock:
                self.cursor.execute("""
                    SELECT id, type, brand, model, patrimony, serial, reused, ticket,
                           location, created_by, created_at
                    FROM equipments
                    WHERE status = 'Descartado'
                    ORDER BY created_at DESC
                """)
                equipments = self.cursor.fetchall()
            if not equipments:
                messagebox.showinfo("Info", "Nenhum equipamento para exportar.")
                return
            wb = Workbook()
            ws = wb.active
            ws.title = "Equipamentos Descartados"
            headers = ["ID", "Tipo", "Marca", "Modelo", "Patrimônio", "Nº Série",
                       "Reaproveitado", "Chamado", "Local", "Técnico", "Data"]
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal='center')
            for row_idx, eq in enumerate(equipments, 2):
                ws.cell(row=row_idx, column=1, value=eq[0])
                ws.cell(row=row_idx, column=2, value=eq[1])
                ws.cell(row=row_idx, column=3, value=eq[2] or '')
                ws.cell(row=row_idx, column=4, value=eq[3] or '')
                ws.cell(row=row_idx, column=5, value=eq[4] or '')
                ws.cell(row=row_idx, column=6, value=eq[5] or '')
                ws.cell(row=row_idx, column=7, value='Sim' if eq[6] else 'Não')
                ws.cell(row=row_idx, column=8, value=eq[7] or '')
                ws.cell(row=row_idx, column=9, value=eq[8] or '')
                ws.cell(row=row_idx, column=10, value=eq[9] or '')
                ws.cell(row=row_idx, column=11, value=eq[10] or '')
            for col in ws.columns:
                max_length = 0
                column = col[0].column_letter
                for cell in col:
                    try:
                        if cell.value:
                            max_length = max(max_length, len(str(cell.value)))
                    except:
                        pass
                adjusted_width = min(max_length + 2, 50)
                ws.column_dimensions[column].width = adjusted_width
            save_dir = Path(self.base_dir) / "PLANILHAS"
            save_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"Relatorio_Equipamentos_{timestamp}.xlsx"
            file_path = save_dir / filename
            wb.save(str(file_path))
            messagebox.showinfo("Sucesso", f"Relatório Excel gerado:\n{file_path}")
        except Exception as e:
            logger.error(f"Erro ao gerar relatório Excel: {e}")
            messagebox.showerror("Erro", f"Erro ao gerar relatório Excel: {str(e)}")

    def generate_pdf_report(self):
        if not self.permission_manager.require_permission('can_generate_reports', 'gerar relatórios PDF'):
            return
        try:
            from reportlab.pdfgen import canvas
            from reportlab.lib.pagesizes import A4
            from reportlab.lib import colors
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import cm
        except ImportError:
            messagebox.showerror("Erro",
                                 "Biblioteca reportlab não instalada.\n"
                                 "Instale com: pip install reportlab")
            return
        try:
            with self.db_lock:
                self.cursor.execute("""
                    SELECT id, type, brand, model, patrimony, serial, reused, ticket,
                           location, notes, notes_visible, created_by, created_at
                    FROM equipments
                    WHERE status = 'Descartado'
                    ORDER BY created_at DESC
                """)
                equipments = self.cursor.fetchall()
            if not equipments:
                messagebox.showinfo("Info", "Nenhum equipamento para gerar relatório PDF.")
                return
            save_dir = Path(self.base_dir) / "PDF"
            save_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"Relatorio_Equipamentos_{timestamp}.pdf"
            file_path = save_dir / filename

            doc = SimpleDocTemplate(
                str(file_path),
                pagesize=A4,
                rightMargin=2 * cm,
                leftMargin=2 * cm,
                topMargin=2 * cm,
                bottomMargin=2 * cm
            )
            styles = getSampleStyleSheet()
            styles.add(ParagraphStyle(
                name='Title',
                parent=styles['Heading1'],
                fontSize=16,
                spaceAfter=12,
                alignment=1
            ))
            styles.add(ParagraphStyle(
                name='Header',
                parent=styles['Normal'],
                fontSize=10,
                textColor=colors.grey,
                alignment=1
            ))

            elements = []
            elements.append(Paragraph("RELATÓRIO DE EQUIPAMENTOS DESCARTADOS", styles['Title']))
            elements.append(Paragraph("Empresa", styles['Header']))
            elements.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M')}",
                                      styles['Header']))
            elements.append(Spacer(1, 0.5 * cm))

            table_data = []
            headers = ["ID", "Tipo", "Marca", "Modelo", "Patrimônio", "Nº Série",
                       "Reaproveitado", "Chamado", "Local", "Técnico", "Data"]
            table_data.append(headers)

            for eq in equipments:
                row = [
                    str(eq[0]),
                    eq[1],
                    eq[2] or '',
                    eq[3] or '',
                    eq[4] or '',
                    eq[5] or '',
                    "Sim" if eq[6] else "Não",
                    eq[7] or '',
                    eq[8] or '',
                    eq[11] or '',
                    eq[12][:10] if eq[12] else ''
                ]
                table_data.append(row)

            table = Table(table_data, repeatRows=1)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498db')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 9),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.whitesmoke, colors.lightgrey]),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
            ]))
            elements.append(table)
            elements.append(Spacer(1, 1 * cm))

            total_items = len(equipments)
            reused_count = sum(1 for eq in equipments if eq[6])
            footer_text = f"Total de equipamentos: {total_items} | " \
                          f"Reaproveitados: {reused_count} ({reused_count / total_items * 100:.1f}%)"
            elements.append(Paragraph(footer_text, styles['Header']))

            doc.build(elements)
            if messagebox.askyesno("Sucesso", f"Relatório PDF gerado com sucesso!\n\nDeseja abrir o arquivo?"):
                self._open_file(str(file_path))
            logger.info(f"Relatório PDF gerado: {file_path}")
        except Exception as e:
            logger.error(f"Erro ao gerar relatório PDF: {e}")
            messagebox.showerror("Erro", f"Erro ao gerar relatório PDF: {str(e)}")

    def generate_bip_report(self):
        if not self.bip_template_path or not Path(self.bip_template_path).exists():
            messagebox.showerror("Erro", "Template BIP não carregado.\nUse o menu Arquivo > Carregar Template BIP")
            return

        if not self.permission_manager.require_permission('can_generate_reports', 'gerar relatórios BIP'):
            return

        technician = self.permission_manager.select_technician_with_password(
            "Autenticação para Geração de BIP"
        )
        if not technician:
            return

        with self.db_lock:
            self.cursor.execute("SELECT phone, signature_path FROM technicians WHERE name = ?", (technician,))
            tech_data = self.cursor.fetchone()
            tech_phone = tech_data[0] if tech_data else ""

        location = simpledialog.askstring("Local de Descarte", "Digite o local de origem do descarte:")
        if not location:
            messagebox.showwarning("Aviso", "Local de descarte é obrigatório.")
            return

        selected = self.tree.selection()
        if selected:
            equip_ids = [self.tree.item(item)['values'][0] for item in selected]
            placeholders = ','.join('?' for _ in equip_ids)
            with self.db_lock:
                self.cursor.execute(f"""
                    SELECT id, type, brand, model, patrimony, serial, location, created_by, created_at
                    FROM equipments
                    WHERE id IN ({placeholders}) AND status = 'Descartado'
                    ORDER BY created_at DESC
                """, equip_ids)
                equipments = self.cursor.fetchall()
        else:
            with self.db_lock:
                self.cursor.execute("""
                    SELECT id, type, brand, model, patrimony, serial, location, created_by, created_at
                    FROM equipments
                    WHERE status = 'Descartado'
                    ORDER BY created_at DESC LIMIT 50
                """)
                equipments = self.cursor.fetchall()

        if not equipments:
            messagebox.showinfo("Info", "Nenhum equipamento para o BIP.")
            return

        try:
            file_ext = Path(self.bip_template_path).suffix.lower()
            current_date = datetime.now().strftime('%d/%m/%Y')
            save_dir = Path(self.base_dir) / "BIP"
            save_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            if file_ext in ['.xlsx', '.xlsm'] and OPENPYXL_AVAILABLE:
                wb = load_workbook(self.bip_template_path)
                ws = wb.active
                for row in ws.iter_rows():
                    for cell in row:
                        if cell.value and isinstance(cell.value, str):
                            if 'Data de emisão:' in cell.value or '{DATA_EMISSAO}' in cell.value:
                                date_cell = ws.cell(row=cell.row, column=cell.column + 1)
                                date_cell.value = current_date
                            elif 'Nome requisitante:' in cell.value or '{NOME_TECNICO}' in cell.value:
                                name_cell = ws.cell(row=cell.row, column=cell.column + 1)
                                name_cell.value = technician
                            elif 'Tel / Cel:' in cell.value or '{TELEFONE_TECNICO}' in cell.value:
                                phone_cell = ws.cell(row=cell.row, column=cell.column + 1)
                                phone_cell.value = tech_phone
                            elif 'Unidade:' in cell.value or '{LOCAL_DESCARTE}' in cell.value:
                                loc_cell = ws.cell(row=cell.row, column=cell.column + 1)
                                loc_cell.value = location
                start_row = 21
                for row in range(1, 30):
                    for col in range(1, ws.max_column + 1):
                        cell = ws.cell(row=row, column=col)
                        if cell.value and isinstance(cell.value, str) and '{TIPO}' in cell.value.upper():
                            start_row = row
                            break
                current_row = start_row
                for eq in equipments:
                    if current_row > 50:
                        break
                    for col in range(1, ws.max_column + 1):
                        cell = ws.cell(row=current_row, column=col)
                        if cell.value and isinstance(cell.value, str):
                            tipo = eq[1]
                            if eq[2]:
                                tipo += f" {eq[2]}"
                            if eq[3]:
                                tipo += f" {eq[3]}"
                            cell.value = cell.value.replace('{TIPO}', tipo)
                            cell.value = cell.value.replace('{MARCA}', eq[2] or '')
                            cell.value = cell.value.replace('{MODELO}', eq[3] or '')
                            cell.value = cell.value.replace('{PATRIMONIO}', eq[4] or 'S/P')
                            cell.value = cell.value.replace('{N/S}', eq[5] or 'S/S')
                            cell.value = cell.value.replace('{LOCAL_DESCARTE}', location)
                    current_row += 1
                output_path = save_dir / f"BIP_{timestamp}.xlsx"
                wb.save(str(output_path))

            elif file_ext == '.xls' and XLS_AVAILABLE:
                xls_workbook = xlrd.open_workbook(self.bip_template_path, formatting_info=True)
                xls_sheet = xls_workbook.sheet_by_index(0)
                workbook = xl_copy(xls_workbook)
                worksheet = workbook.get_sheet(0)

                for row_idx in range(xls_sheet.nrows):
                    for col_idx in range(xls_sheet.ncols):
                        cell_value = xls_sheet.cell_value(row_idx, col_idx)
                        if isinstance(cell_value, str):
                            if 'Data de emisão:' in cell_value or '{DATA_EMISSAO}' in cell_value:
                                worksheet.write(row_idx, col_idx + 1, current_date)
                            elif 'Nome requisitante:' in cell_value or '{NOME_TECNICO}' in cell_value:
                                worksheet.write(row_idx, col_idx + 1, technician)
                            elif 'Tel / Cel:' in cell_value or '{TELEFONE_TECNICO}' in cell_value:
                                worksheet.write(row_idx, col_idx + 1, tech_phone)
                            elif 'Unidade:' in cell_value or '{LOCAL_DESCARTE}' in cell_value:
                                worksheet.write(row_idx, col_idx + 1, location)

                start_row = 21
                current_row = start_row
                for eq in equipments:
                    if current_row > 40:
                        break
                    for col_idx in range(xls_sheet.ncols):
                        cell_value = xls_sheet.cell_value(current_row, col_idx)
                        if isinstance(cell_value, str):
                            tipo = eq[1]
                            if eq[2]:
                                tipo += f" {eq[2]}"
                            if eq[3]:
                                tipo += f" {eq[3]}"
                            if '{TIPO}' in cell_value:
                                worksheet.write(current_row, col_idx, tipo)
                            elif '{PATRIMONIO}' in cell_value:
                                worksheet.write(current_row, col_idx, eq[4] or 'S/P')
                            elif '{N/S}' in cell_value:
                                worksheet.write(current_row, col_idx, eq[5] or 'S/S')
                            elif '{LOCAL_DESCARTE}' in cell_value:
                                worksheet.write(current_row, col_idx, location)
                    current_row += 1

                output_path = save_dir / f"BIP_{timestamp}.xls"
                workbook.save(str(output_path))

            else:
                if not OPENPYXL_AVAILABLE and file_ext in ['.xlsx', '.xlsm']:
                    messagebox.showerror("Erro", "openpyxl não instalado. Instale com: pip install openpyxl")
                elif not XLS_AVAILABLE and file_ext == '.xls':
                    messagebox.showerror("Erro",
                                         "Bibliotecas xlrd/xlwt/xlutils não instaladas. Instale com: pip install xlrd xlwt xlutils")
                else:
                    messagebox.showerror("Erro", f"Formato de arquivo não suportado: {file_ext}")
                return

            messagebox.showinfo("Sucesso", f"BIP gerado com sucesso!\nArquivo: {output_path}")
            if messagebox.askyesno("Abrir", "Deseja abrir o arquivo?"):
                self._open_file(str(output_path))
            logger.info(f"BIP gerado: {output_path} com {len(equipments)} equipamentos")
            self.audit_logger.log("BIP_GERADO", f"BIP gerado com {len(equipments)} equipamentos")
        except Exception as e:
            logger.error(f"Erro ao gerar BIP: {e}")
            messagebox.showerror("Erro", f"Erro ao gerar BIP:\n{str(e)}")

    def show_custom_search(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Pesquisa Personalizada")
        dialog.geometry("700x600")
        dialog.transient(self.root)
        dialog.grab_set()

        main_frame = ttk.Frame(dialog, padding=10)
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text="Selecione os campos para incluir no relatório:",
                  font=('Arial', 10, 'bold')).pack(anchor='w', pady=5)

        fields_frame = ttk.Frame(main_frame)
        fields_frame.pack(fill='both', expand=True, pady=5)

        self.report_fields = {
            'Tipo': tk.BooleanVar(value=True),
            'Marca': tk.BooleanVar(value=True),
            'Modelo': tk.BooleanVar(value=True),
            'Patrimônio': tk.BooleanVar(value=True),
            'Nº Série': tk.BooleanVar(value=True),
            'Reaproveitado': tk.BooleanVar(value=True),
            'Chamado': tk.BooleanVar(value=True),
            'Avaliação Técnica': tk.BooleanVar(value=False),
            'Data': tk.BooleanVar(value=True),
            'Notas': tk.BooleanVar(value=False),
            'Local': tk.BooleanVar(value=True),
            'Técnico': tk.BooleanVar(value=True)
        }

        for i, (field, var) in enumerate(self.report_fields.items()):
            cb = ttk.Checkbutton(fields_frame, text=field, variable=var)
            cb.grid(row=i // 3, column=i % 3, sticky='w', padx=5, pady=2)

        ttk.Label(main_frame, text="Filtros:", font=('Arial', 10, 'bold')).pack(anchor='w', pady=(10, 5))
        filters_frame = ttk.Frame(main_frame)
        filters_frame.pack(fill='x', pady=5)

        ttk.Label(filters_frame, text="Tipo:").grid(row=0, column=0, sticky='w', padx=5, pady=2)
        filter_type = ttk.Combobox(filters_frame,
                                   values=['Todos', 'Computador', 'Monitor', 'Impressora', 'Notebook', 'Outro'],
                                   width=15)
        filter_type.grid(row=0, column=1, sticky='w', padx=5, pady=2)
        filter_type.set('Todos')

        ttk.Label(filters_frame, text="Reaproveitado:").grid(row=0, column=2, sticky='w', padx=5, pady=2)
        filter_reused = ttk.Combobox(filters_frame, values=['Todos', 'Sim', 'Não'], width=10)
        filter_reused.grid(row=0, column=3, sticky='w', padx=5, pady=2)
        filter_reused.set('Todos')

        ttk.Label(filters_frame, text="Data:").grid(row=1, column=0, sticky='w', padx=5, pady=2)
        filter_date = ttk.Combobox(filters_frame,
                                   values=['Todos', 'Hoje', 'Ontem', 'Esta semana', 'Este mês', 'Personalizado'],
                                   width=15)
        filter_date.grid(row=1, column=1, sticky='w', padx=5, pady=2)
        filter_date.set('Todos')

        custom_date_frame = ttk.Frame(filters_frame)
        custom_date_frame.grid(row=1, column=2, columnspan=2, sticky='w', padx=5, pady=2)
        ttk.Label(custom_date_frame, text="De:").pack(side='left')
        filter_date_from = ttk.Entry(custom_date_frame, width=10)
        filter_date_from.pack(side='left', padx=5)
        ttk.Label(custom_date_frame, text="Até:").pack(side='left', padx=(10, 0))
        filter_date_to = ttk.Entry(custom_date_frame, width=10)
        filter_date_to.pack(side='left', padx=5)
        custom_date_frame.grid_remove()

        def on_date_filter_selected(event):
            if filter_date.get() == 'Personalizado':
                custom_date_frame.grid()
            else:
                custom_date_frame.grid_remove()

        filter_date.bind('<<ComboboxSelected>>', on_date_filter_selected)

        ttk.Label(main_frame, text="Formato de Saída:", font=('Arial', 10, 'bold')).pack(anchor='w', pady=(10, 5))
        output_format = tk.StringVar(value="Excel")
        output_frame = ttk.Frame(main_frame)
        output_frame.pack(fill='x', pady=5)
        ttk.Radiobutton(output_frame, text="Excel", variable=output_format, value="Excel").pack(side='left', padx=5)
        ttk.Radiobutton(output_frame, text="PDF", variable=output_format, value="PDF").pack(side='left', padx=5)
        ttk.Radiobutton(output_frame, text="Word", variable=output_format, value="Word").pack(side='left', padx=5)

        def generate_custom():
            selected_fields = [f for f, var in self.report_fields.items() if var.get()]
            if not selected_fields:
                messagebox.showwarning("Aviso", "Selecione pelo menos um campo.")
                return

            filters = {
                'type': filter_type.get(),
                'reused': filter_reused.get(),
                'date': filter_date.get(),
                'date_from': filter_date_from.get().strip() if filter_date.get() == 'Personalizado' else '',
                'date_to': filter_date_to.get().strip() if filter_date.get() == 'Personalizado' else ''
            }

            fmt = output_format.get()
            if fmt == "Excel":
                self.generate_custom_excel_report(selected_fields, filters)
            elif fmt == "PDF":
                self.generate_custom_pdf_report(selected_fields, filters)
            else:
                self.generate_custom_word_report(selected_fields, filters)

            dialog.destroy()

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Gerar Relatório", command=generate_custom,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Cancelar", command=dialog.destroy,
                   style='Modern.TButton').pack(side='left', padx=5)

    def generate_custom_excel_report(self, selected_fields, filters):
        if not OPENPYXL_AVAILABLE:
            messagebox.showerror("Erro", "openpyxl não instalado.")
            return

        field_map = {
            'Tipo': 'type', 'Marca': 'brand', 'Modelo': 'model',
            'Patrimônio': 'patrimony', 'Nº Série': 'serial', 'Reaproveitado': 'reused',
            'Chamado': 'ticket', 'Avaliação Técnica': 'assessment', 'Data': 'created_at',
            'Notas': 'notes', 'Local': 'location', 'Técnico': 'created_by'
        }

        db_fields = [field_map[f] for f in selected_fields if f in field_map]
        if not db_fields:
            return

        query = "SELECT " + ", ".join(db_fields) + " FROM equipments WHERE status = 'Descartado'"
        params = []

        if filters['type'] != 'Todos':
            query += " AND type = ?"
            params.append(filters['type'])
        if filters['reused'] != 'Todos':
            reused_val = 1 if filters['reused'] == 'Sim' else 0
            query += " AND reused = ?"
            params.append(reused_val)
        if filters['date'] != 'Todos':
            if filters['date'] == 'Hoje':
                query += " AND date(created_at) = date('now')"
            elif filters['date'] == 'Ontem':
                query += " AND date(created_at) = date('now', '-1 day')"
            elif filters['date'] == 'Esta semana':
                query += " AND date(created_at) >= date('now', 'weekday 0', '-7 days')"
            elif filters['date'] == 'Este mês':
                query += " AND strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')"
            elif filters['date'] == 'Personalizado':
                if filters['date_from']:
                    query += " AND date(created_at) >= ?"
                    params.append(filters['date_from'])
                if filters['date_to']:
                    query += " AND date(created_at) <= ?"
                    params.append(filters['date_to'])

        query += " ORDER BY created_at DESC"

        try:
            with self.db_lock:
                self.cursor.execute(query, params)
                data = self.cursor.fetchall()

            if not data:
                messagebox.showinfo("Info", "Nenhum dado encontrado.")
                return

            save_dir = Path(self.base_dir) / "PLANILHAS"
            save_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_path = save_dir / f"Relatorio_Personalizado_{timestamp}.xlsx"

            wb = Workbook()
            ws = wb.active
            ws.title = "Relatório"

            for col, header in enumerate(selected_fields, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal='center')

            for row_idx, row_data in enumerate(data, 2):
                for col_idx, val in enumerate(row_data):
                    if selected_fields[col_idx] == 'Reaproveitado' and isinstance(val, int):
                        val = "Sim" if val else "Não"
                    ws.cell(row=row_idx, column=col_idx + 1, value=val)

            for col in ws.columns:
                max_len = 0
                col_letter = col[0].column_letter
                for cell in col:
                    try:
                        if cell.value:
                            max_len = max(max_len, len(str(cell.value)))
                    except:
                        pass
                ws.column_dimensions[col_letter].width = min(max_len + 2, 50)

            wb.save(str(file_path))
            messagebox.showinfo("Sucesso", f"Relatório Excel gerado:\n{file_path}")
            if messagebox.askyesno("Abrir", "Deseja abrir o arquivo?"):
                self._open_file(str(file_path))
        except Exception as e:
            logger.error(f"Erro ao gerar Excel personalizado: {e}")
            messagebox.showerror("Erro", f"Erro: {str(e)}")

    def add_inventory_photos(self):
        file_paths = filedialog.askopenfilenames(
            title="Selecionar Fotos da Peça",
            filetypes=[("Imagens", "*.jpg *.jpeg *.png *.bmp *.gif"), ("Todos", "*.*")]
        )
        if file_paths:
            valid_paths = []
            for path in file_paths:
                try:
                    dest_dir = Path(self.base_dir) / "FOTOS" / "ITENS_ESTOQUE"
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    filename = self._sanitize_filename(Path(path).name)
                    dest_path = dest_dir / filename
                    counter = 1
                    while dest_path.exists():
                        name, ext = filename.rsplit('.', 1)
                        dest_path = dest_dir / f"{name}_{counter}.{ext}"
                        counter += 1
                    shutil.copy2(path, dest_path)
                    valid_paths.append(str(dest_path))
                except (IOError, PermissionError) as e:
                    logger.warning(f"Erro ao copiar foto {path}: {e}")
            if valid_paths:
                self.inv_photo_paths.extend(valid_paths)
                self.inv_photo_count_label.config(text=f"{len(self.inv_photo_paths)} foto(s) selecionada(s)")
                messagebox.showinfo("Sucesso", f"{len(valid_paths)} foto(s) adicionada(s)!")
            else:
                messagebox.showwarning("Aviso", "Nenhuma foto foi adicionada.")

    def load_inventory_items(self):
        try:
            search_term = self.inventory_search_var.get().strip()
            query = """
                SELECT id, item_code, name, description, quantity, min_quantity, location
                FROM inventory 
            """
            params = []
            if search_term:
                query += " WHERE (name LIKE ? OR item_code LIKE ? OR description LIKE ?) AND active = 1"
                params = [f"%{search_term}%"] * 3
            else:
                query += " WHERE active = 1"
            query += " ORDER BY name"
            with self.db_lock:
                self.cursor.execute(query, params)
                items = self.cursor.fetchall()
            for item in self.inventory_tree.get_children():
                self.inventory_tree.delete(item)
            for item in items:
                qty = item[4]
                min_qty = item[5]
                tags = ()
                if qty <= min_qty:
                    tags = ('low_stock',)
                self.inventory_tree.insert('', 'end', values=(
                    item[0], item[1], item[2], item[3][:50] + '...' if len(item[3]) > 50 else item[3],
                    qty, min_qty, item[6]
                ), tags=tags)
            self.inventory_tree.tag_configure('low_stock', background='#fff3cd')
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar estoque: {e}")
            messagebox.showerror("Erro", f"Erro ao carregar estoque: {str(e)}")

    def edit_inventory_item(self):
        if not self.permission_manager.require_permission('can_manage_inventory', 'editar itens do estoque'):
            return
        selection = self.inventory_tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um item para editar.")
            return
        item_id = self.inventory_tree.item(selection[0])['values'][0]
        try:
            with self.db_lock:
                self.cursor.execute("SELECT * FROM inventory WHERE id = ?", (item_id,))
                item_data = self.cursor.fetchone()
            if not item_data:
                messagebox.showerror("Erro", "Item não encontrado!")
                return
            dialog = tk.Toplevel(self.root)
            dialog.title("Editar Item do Estoque")
            dialog.geometry("600x600")
            dialog.transient(self.root)
            dialog.grab_set()
            main_frame = ttk.Frame(dialog, padding=10)
            main_frame.pack(fill='both', expand=True)

            ttk.Label(main_frame, text="Código do Item:").grid(row=0, column=0, sticky='w', pady=5)
            code_var = tk.StringVar(value=item_data[1])
            ttk.Entry(main_frame, textvariable=code_var, width=20, state='readonly').grid(row=0, column=1, sticky='w',
                                                                                          pady=5)

            ttk.Label(main_frame, text="Nome do Item:").grid(row=1, column=0, sticky='w', pady=5)
            name_var = tk.StringVar(value=item_data[2])
            ttk.Entry(main_frame, textvariable=name_var, width=40).grid(row=1, column=1, columnspan=2, pady=5,
                                                                        sticky='ew')

            ttk.Label(main_frame, text="Descrição:").grid(row=2, column=0, sticky='nw', pady=5)
            desc_text = scrolledtext.ScrolledText(main_frame, height=4, width=40)
            desc_text.grid(row=2, column=1, columnspan=2, pady=5, sticky='nsew')
            desc_text.insert(1.0, item_data[3] or '')

            ttk.Label(main_frame, text="Categoria:").grid(row=3, column=0, sticky='w', pady=5)
            category_var = tk.StringVar(value=item_data[4] or '')
            category_combo = ttk.Combobox(main_frame, textvariable=category_var, width=30,
                                          values=['Placa Mãe', 'Memória RAM', 'HD/SSD', 'Fonte',
                                                  'Processador', 'Placa de Vídeo', 'Monitor', 'Outro'])
            category_combo.grid(row=3, column=1, columnspan=2, pady=5, sticky='ew')

            ttk.Label(main_frame, text="Quantidade:").grid(row=4, column=0, sticky='w', pady=5)
            qty_var = tk.IntVar(value=item_data[5] or 0)
            ttk.Spinbox(main_frame, textvariable=qty_var, from_=0, to=9999, width=10).grid(row=4, column=1, sticky='w',
                                                                                           pady=5)

            ttk.Label(main_frame, text="Estoque Mínimo:").grid(row=5, column=0, sticky='w', pady=5)
            min_qty_var = tk.IntVar(value=item_data[6] or 0)
            ttk.Spinbox(main_frame, textvariable=min_qty_var, from_=0, to=9999, width=10).grid(row=5, column=1,
                                                                                               sticky='w', pady=5)

            ttk.Label(main_frame, text="Unidade:").grid(row=6, column=0, sticky='w', pady=5)
            unit_var = tk.StringVar(value=item_data[7] or 'un')
            ttk.Combobox(main_frame, textvariable=unit_var, width=10,
                         values=['un', 'kg', 'm', 'cm', 'mm', 'l']).grid(row=6, column=1, sticky='w', pady=5)

            ttk.Label(main_frame, text="Localização:").grid(row=7, column=0, sticky='w', pady=5)
            location_var = tk.StringVar(value=item_data[8] or '')
            ttk.Entry(main_frame, textvariable=location_var, width=30).grid(row=7, column=1, columnspan=2, pady=5,
                                                                            sticky='ew')

            ttk.Label(main_frame, text="Fornecedor:").grid(row=8, column=0, sticky='w', pady=5)
            supplier_var = tk.StringVar(value=item_data[9] or '')
            ttk.Entry(main_frame, textvariable=supplier_var, width=30).grid(row=8, column=1, columnspan=2, pady=5,
                                                                            sticky='ew')

            ttk.Label(main_frame, text="Custo Unitário (R$):").grid(row=9, column=0, sticky='w', pady=5)
            cost_var = tk.StringVar(value=f"{item_data[10]:.2f}" if item_data[10] else "0.00")
            ttk.Entry(main_frame, textvariable=cost_var, width=15).grid(row=9, column=1, sticky='w', pady=5)

            ttk.Label(main_frame, text="Fotos:").grid(row=10, column=0, sticky='nw', pady=5)
            self.inv_photo_paths = item_data[13].split(';') if len(item_data) > 13 and item_data[13] else []
            photo_frame = ttk.Frame(main_frame)
            photo_frame.grid(row=10, column=1, columnspan=2, sticky='ew', pady=5)

            self.inv_photo_count_label = ttk.Label(photo_frame, text=f"{len(self.inv_photo_paths)} foto(s) atuais")
            self.inv_photo_count_label.pack(side='left', padx=5)

            ttk.Button(photo_frame, text="📸 Adicionar Fotos",
                       command=self.add_inventory_photos).pack(side='left', padx=5)

            btn_frame = ttk.Frame(main_frame)
            btn_frame.grid(row=11, column=0, columnspan=3, pady=20)

            def save_edited_item():
                try:
                    code = code_var.get().strip()
                    name = name_var.get().strip()
                    if not code:
                        messagebox.showwarning("Aviso", "O código do item é obrigatório.")
                        return
                    if not name:
                        messagebox.showwarning("Aviso", "O nome do item é obrigatório.")
                        return
                    try:
                        cost = float(cost_var.get().replace(',', '.'))
                    except ValueError:
                        cost = 0.0
                    with self.db_lock:
                        self.cursor.execute("""
                            UPDATE inventory
                            SET item_code    = ?,
                                name         = ?,
                                description  = ?,
                                category     = ?,
                                quantity     = ?,
                                min_quantity = ?,
                                unit         = ?,
                                location     = ?,
                                supplier     = ?,
                                cost         = ?,
                                photos       = ?
                            WHERE id = ?
                        """, (
                            code, name, desc_text.get(1.0, tk.END).strip(),
                            category_var.get().strip(), qty_var.get(), min_qty_var.get(),
                            unit_var.get().strip(), location_var.get().strip(),
                            supplier_var.get().strip(), cost,
                            ';'.join(self.inv_photo_paths),
                            item_id
                        ))
                        self.connection.commit()
                    messagebox.showinfo("Sucesso", "Item atualizado com sucesso!")
                    dialog.destroy()
                    self.load_inventory_items()
                    self.audit_logger.log("ESTOQUE_EDICAO", f"Item ID {item_id} editado", item_id)
                except sqlite3.Error as e:
                    logger.error(f"Erro ao atualizar item: {e}")
                    messagebox.showerror("Erro", f"Erro ao atualizar item: {str(e)}")

            ttk.Button(btn_frame, text="💾 Salvar Alterações",
                       command=save_edited_item,
                       style='Modern.TButton').pack(side='left', padx=5)
            ttk.Button(btn_frame, text="❌ Cancelar",
                       command=dialog.destroy,
                       style='Modern.TButton').pack(side='left', padx=5)

            main_frame.columnconfigure(1, weight=1)
            main_frame.rowconfigure(2, weight=1)
        except sqlite3.Error as e:
            logger.error(f"Erro ao carregar dados do item para edição: {e}")
            messagebox.showerror("Erro", f"Erro ao carregar item: {str(e)}")

    def delete_inventory_item(self):
        if not self.permission_manager.require_permission('can_manage_inventory', 'remover itens do estoque'):
            return
        selection = self.inventory_tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um item para remover.")
            return
        item_id = self.inventory_tree.item(selection[0])['values'][0]
        item_name = self.inventory_tree.item(selection[0])['values'][2]
        if not messagebox.askyesno("Confirmação",
                                   f"Deseja realmente remover o item '{item_name}'?\n\n"
                                   "Esta ação não pode ser desfeita."):
            return
        try:
            with self.db_lock:
                self.cursor.execute("""
                    SELECT COUNT(*)
                    FROM inventory_movements
                    WHERE item_id = ?
                """, (item_id,))
                has_movements = self.cursor.fetchone()[0] > 0
                if has_movements:
                    self.cursor.execute("""
                        UPDATE inventory
                        SET active = 0
                        WHERE id = ?
                    """, (item_id,))
                    logger.info(f"Item #{item_id} marcado como inativo (preservando histórico)")
                else:
                    self.cursor.execute("""
                        DELETE FROM inventory
                        WHERE id = ?
                    """, (item_id,))
                    logger.info(f"Item #{item_id} excluído fisicamente")
                self.connection.commit()
            messagebox.showinfo("Sucesso", "Item removido com sucesso!")
            self.load_inventory_items()
            self.audit_logger.log("ESTOQUE_REMOCAO", f"Item {item_name} removido", item_id)
        except sqlite3.Error as e:
            logger.error(f"Erro ao remover item: {e}")
            messagebox.showerror("Erro", f"Erro ao remover item: {str(e)}")

    def download_inventory_photo(self):
        selection = self.inventory_tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um item primeiro.")
            return
        item_id = self.inventory_tree.item(selection[0])['values'][0]
        with self.db_lock:
            self.cursor.execute("SELECT photos FROM inventory WHERE id = ?", (item_id,))
            row = self.cursor.fetchone()
        if not row or not row[0]:
            messagebox.showwarning("Aviso", "Este item não possui fotos.")
            return
        photo_paths = row[0].split(';')
        if not photo_paths:
            return
        if len(photo_paths) == 1:
            src = Path(photo_paths[0])
            if not src.exists():
                messagebox.showerror("Erro", "Arquivo de foto não encontrado.")
                return
            dst = filedialog.asksaveasfilename(
                title="Salvar Foto Como",
                defaultextension=".jpg",
                filetypes=[("JPEG files", "*.jpg"), ("PNG files", "*.png"), ("All files", "*.*")]
            )
            if dst:
                shutil.copy2(src, dst)
                messagebox.showinfo("Sucesso", f"Foto salva em: {dst}")
        else:
            dialog = tk.Toplevel(self.root)
            dialog.title("Selecionar Foto")
            dialog.geometry("300x200")
            dialog.transient(self.root)
            dialog.grab_set()
            ttk.Label(dialog, text="Selecione a foto para baixar:").pack(padx=10, pady=10)
            listbox = tk.Listbox(dialog, height=6)
            for i, path in enumerate(photo_paths):
                listbox.insert(tk.END, f"Foto {i + 1} - {Path(path).name}")
            listbox.pack(padx=10, pady=5, fill='both', expand=True)

            def download_selected():
                sel = listbox.curselection()
                if not sel:
                    messagebox.showwarning("Aviso", "Selecione uma foto.")
                    return
                src = Path(photo_paths[sel[0]])
                if not src.exists():
                    messagebox.showerror("Erro", "Arquivo não encontrado.")
                    return
                dst = filedialog.asksaveasfilename(
                    title="Salvar Foto Como",
                    defaultextension=".jpg",
                    filetypes=[("JPEG files", "*.jpg"), ("PNG files", "*.png"), ("All files", "*.*")]
                )
                if dst:
                    shutil.copy2(src, dst)
                    messagebox.showinfo("Sucesso", f"Foto salva em: {dst}")
                    dialog.destroy()

            btn_frame = ttk.Frame(dialog)
            btn_frame.pack(pady=10)
            ttk.Button(btn_frame, text="Baixar", command=download_selected).pack(side='left', padx=5)
            ttk.Button(btn_frame, text="Cancelar", command=dialog.destroy).pack(side='left', padx=5)

    def clear_inventory_filters(self):
        self.inventory_search_var.set('')
        self.load_inventory_items()

    def print_zebra_label(self):
        if not self.permission_manager.require_permission('can_generate_reports', 'imprimir etiquetas'):
            return
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um equipamento para imprimir etiqueta.")
            return
        try:
            item = self.tree.item(selection[0])
            equip_id = item['values'][0]
            with self.db_lock:
                self.cursor.execute("SELECT * FROM equipments WHERE id = ?", (equip_id,))
                equipment_row = self.cursor.fetchone()
            if not equipment_row:
                messagebox.showerror("Erro", "Equipamento não encontrado!")
                return
            columns = ['id', 'type', 'brand', 'model', 'patrimony', 'serial',
                       'reused', 'ticket', 'assessment', 'photos', 'notes',
                       'notes_visible', 'location', 'technician', 'created_at', 'status']
            equipment_dict = dict(zip(columns, equipment_row))
            equipment_dict['technician'] = self.technician_name
            success = self.zebra_printer.print_equipment_label_auto(equipment_dict)
            if success:
                messagebox.showinfo("Sucesso", "✅ Etiqueta impressa com sucesso!")
                self.audit_logger.log("IMPRESSAO_ETIQUETA", f"Etiqueta do equipamento ID {equip_id}", equip_id)
            else:
                messagebox.showwarning("Aviso",
                                       "⚠️  Etiqueta não pôde ser impressa diretamente.\n"
                                       "Verifique se a impressora Zebra está conectada e configurada.\n\n"
                                       "O arquivo ZPL foi salvo na pasta ETIQUETAS_AUTO para impressão manual.")
        except Exception as e:
            logger.error(f"Erro ao imprimir etiqueta Zebra: {e}")
            messagebox.showerror("Erro", f"Erro ao imprimir etiqueta:\n{str(e)}")

    def export_to_csv(self):
        if not self.permission_manager.require_permission('can_generate_reports', 'exportar CSV'):
            return
        try:
            with self.db_lock:
                self.cursor.execute("""
                    SELECT id, type, brand, model, patrimony, serial, reused, ticket,
                           location, created_by, created_at
                    FROM equipments
                    WHERE status = 'Descartado'
                    ORDER BY created_at DESC
                """)
                equipments = self.cursor.fetchall()
            if not equipments:
                messagebox.showinfo("Info", "Nenhum equipamento para exportar.")
                return
            save_dir = Path(self.base_dir) / "PLANILHAS"
            save_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_path = save_dir / f"Equipamentos_{timestamp}.csv"
            with open(file_path, 'w', encoding='utf-8-sig', newline='') as f:
                writer = csv.writer(f, delimiter=';')
                writer.writerow(["ID", "Tipo", "Marca", "Modelo", "Patrimônio",
                                 "Nº Série", "Reaproveitado", "Chamado", "Local",
                                 "Técnico", "Data"])
                for eq in equipments:
                    writer.writerow([
                        eq[0], eq[1], eq[2] or '', eq[3] or '', eq[4] or '',
                                      eq[5] or '', 'Sim' if eq[6] else 'Não', eq[7] or '',
                                      eq[8] or '', eq[9] or '', eq[10] or ''
                    ])
            messagebox.showinfo("Sucesso", f"Exportação CSV concluída:\n{file_path}")
        except Exception as e:
            logger.error(f"Erro ao exportar CSV: {e}")
            messagebox.showerror("Erro", f"Erro ao exportar CSV: {str(e)}")

    def show_advanced_search(self):
        search_window = tk.Toplevel(self.root)
        search_window.title("Busca Avançada")
        search_window.geometry("600x400")
        search_window.transient(self.root)
        search_window.grab_set()
        main_frame = ttk.Frame(search_window, padding=10)
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text="Buscar por texto em qualquer campo:").pack(anchor='w', pady=5)
        search_var = tk.StringVar()
        search_entry = ttk.Entry(main_frame, textvariable=search_var, width=60)
        search_entry.pack(fill='x', pady=5)
        search_entry.focus_set()

        field_frame = ttk.LabelFrame(main_frame, text="Campos a buscar")
        field_frame.pack(fill='x', pady=10)
        fields = [
            ("Patrimônio", tk.BooleanVar(value=True)),
            ("Nº Série", tk.BooleanVar(value=True)),
            ("Marca", tk.BooleanVar(value=True)),
            ("Modelo", tk.BooleanVar(value=True)),
            ("Chamado", tk.BooleanVar(value=True)),
        ]
        for label, var in fields:
            ttk.Checkbutton(field_frame, text=label, variable=var).pack(anchor='w')

        result_frame = ttk.LabelFrame(main_frame, text="Resultados")
        result_frame.pack(fill='both', expand=True, pady=10)
        columns = ('id', 'type', 'patrimony', 'serial', 'ticket')
        tree = ttk.Treeview(result_frame, columns=columns, show='headings', height=10)
        for col, text in [('id', 'ID'), ('type', 'Tipo'), ('patrimony', 'Patrimônio'),
                          ('serial', 'Nº Série'), ('ticket', 'Chamado')]:
            tree.heading(col, text=text)
            tree.column(col, width=100)
        tree.pack(fill='both', expand=True)

        def perform_search():
            for item in tree.get_children():
                tree.delete(item)
            term = search_var.get().strip()
            if not term:
                return
            query = """
                SELECT id, type, patrimony, serial, ticket
                FROM equipments
                WHERE status = 'Descartado' AND (
            """
            conditions = []
            params = []
            for label, var in fields:
                if var.get():
                    if label == "Patrimônio":
                        conditions.append("patrimony LIKE ?")
                    elif label == "Nº Série":
                        conditions.append("serial LIKE ?")
                    elif label == "Marca":
                        conditions.append("brand LIKE ?")
                    elif label == "Modelo":
                        conditions.append("model LIKE ?")
                    elif label == "Chamado":
                        conditions.append("ticket LIKE ?")
                    params.append(f"%{term}%")
            if not conditions:
                return
            query += " OR ".join(conditions) + ") ORDER BY created_at DESC"
            try:
                with self.db_lock:
                    self.cursor.execute(query, params)
                    results = self.cursor.fetchall()
                for row in results:
                    tree.insert('', 'end', values=row)
                ttk.Label(main_frame, text=f"Encontrados: {len(results)} resultados").pack(pady=5)
            except sqlite3.Error as e:
                logger.error(f"Erro na busca avançada: {e}")

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=10)
        ttk.Button(btn_frame, text="Buscar", command=perform_search,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Fechar", command=search_window.destroy,
                   style='Modern.TButton').pack(side='right', padx=5)
        search_entry.bind('<Return>', lambda e: perform_search())

    def manage_default_assessments(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Avaliações Técnicas Padrão")
        dialog.geometry("600x400")
        dialog.transient(self.root)
        dialog.grab_set()
        main_frame = ttk.Frame(dialog, padding=10)
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text="Avaliações Padrão por Tipo de Equipamento",
                  font=('Arial', 10, 'bold')).pack(anchor='w', pady=5)
        type_var = tk.StringVar()
        type_combo = ttk.Combobox(main_frame, textvariable=type_var, width=30,
                                  values=['Computador', 'Notebook', 'Monitor', 'Impressora', 'Outro'])
        type_combo.pack(fill='x', pady=5)

        ttk.Label(main_frame, text="Avaliação Padrão:").pack(anchor='w', pady=(10, 5))
        assessment_text = scrolledtext.ScrolledText(main_frame, height=10, wrap=tk.WORD)
        assessment_text.pack(fill='both', expand=True, pady=5)

        def load_assessment(event=None):
            tipo = type_var.get()
            if tipo and tipo in self.default_assessments:
                assessment_text.delete(1.0, tk.END)
                assessment_text.insert(tk.END, self.default_assessments[tipo])

        type_combo.bind('<<ComboboxSelected>>', load_assessment)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=10)

        def save_assessment():
            tipo = type_var.get().strip()
            avaliacao = assessment_text.get(1.0, tk.END).strip()
            if not tipo:
                messagebox.showwarning("Aviso", "Selecione um tipo de equipamento.")
                return
            if not avaliacao:
                messagebox.showwarning("Aviso", "Informe a avaliação padrão.")
                return
            self.default_assessments[tipo] = avaliacao
            messagebox.showinfo("Sucesso", f"Avaliação padrão para '{tipo}' salva com sucesso!")

        ttk.Button(btn_frame, text="Salvar", command=save_assessment,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Fechar", command=dialog.destroy,
                   style='Modern.TButton').pack(side='right', padx=5)

    def manage_locations(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Gerenciar Locais de Descarte")
        dialog.geometry("500x400")
        dialog.transient(self.root)
        dialog.grab_set()
        main_frame = ttk.Frame(dialog, padding=10)
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text="Locais de Descarte Cadastrados:",
                  font=('Arial', 10, 'bold')).pack(anchor='w', pady=5)
        list_frame = ttk.Frame(main_frame)
        list_frame.pack(fill='both', expand=True, pady=5)
        listbox = tk.Listbox(list_frame, height=15)
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=listbox.yview)
        listbox.configure(yscrollcommand=scrollbar.set)
        for location in self.locations:
            listbox.insert(tk.END, location)
        listbox.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=10)

        def add_location():
            new_loc = simpledialog.askstring("Novo Local", "Nome do local de descarte:")
            if new_loc and new_loc.strip():
                new_loc = new_loc.strip()
                if new_loc not in self.locations:
                    try:
                        with self.db_lock:
                            self.cursor.execute("INSERT OR IGNORE INTO locations (name) VALUES (?)", (new_loc,))
                            self.connection.commit()
                        self.load_locations()
                        listbox.delete(0, tk.END)
                        for loc in self.locations:
                            listbox.insert(tk.END, loc)
                        self.audit_logger.log("LOCAL_ADICIONADO", f"Novo local: {new_loc}")
                        messagebox.showinfo("Sucesso", f"Local '{new_loc}' adicionado!")
                    except sqlite3.Error as e:
                        logger.error(f"Erro ao adicionar local: {e}")
                        messagebox.showerror("Erro", f"Erro ao adicionar local: {str(e)}")
                else:
                    messagebox.showwarning("Aviso", "Este local já existe.")

        def remove_location():
            selection = listbox.curselection()
            if not selection:
                messagebox.showwarning("Aviso", "Selecione um local para remover.")
                return
            location = listbox.get(selection[0])
            if messagebox.askyesno("Confirmação", f"Remover o local '{location}'?"):
                try:
                    with self.db_lock:
                        self.cursor.execute("UPDATE locations SET active = 0 WHERE name = ?", (location,))
                        self.connection.commit()
                    self.load_locations()
                    listbox.delete(0, tk.END)
                    for loc in self.locations:
                        listbox.insert(tk.END, loc)
                    self.audit_logger.log("LOCAL_REMOVIDO", f"Local removido: {location}")
                    messagebox.showinfo("Sucesso", f"Local '{location}' removido!")
                except sqlite3.Error as e:
                    logger.error(f"Erro ao remover local: {e}")
                    messagebox.showerror("Erro", f"Erro ao remover local: {str(e)}")

        ttk.Button(btn_frame, text="Adicionar", command=add_location,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Remover", command=remove_location,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Fechar", command=dialog.destroy,
                   style='Modern.TButton').pack(side='right', padx=5)

    def show_configuration_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Configurações do Sistema")
        dialog.geometry("650x750")
        dialog.transient(self.root)
        dialog.grab_set()

        notebook = ttk.Notebook(dialog)
        notebook.pack(fill='both', expand=True, padx=10, pady=10)

        general_frame = ttk.Frame(notebook, padding=10)
        notebook.add(general_frame, text="Geral")
        ttk.Label(general_frame, text="Técnico Padrão:").grid(row=0, column=0, sticky='w', pady=5)
        technician_var = tk.StringVar(value=self.technician_name)
        ttk.Entry(general_frame, textvariable=technician_var, width=40).grid(row=0, column=1, pady=5)
        ttk.Label(general_frame, text="Formato de Data:").grid(row=1, column=0, sticky='w', pady=5)
        date_format_var = tk.StringVar(value=self.config.date_format)
        ttk.Combobox(general_frame, textvariable=date_format_var, width=20,
                     values=['%d/%m/%Y', '%Y-%m-%d', '%m/%d/%Y']).grid(row=1, column=1, pady=5)
        confirm_delete_var = tk.BooleanVar(value=self.config.confirm_delete)
        ttk.Checkbutton(general_frame, text="Confirmar antes de excluir equipamentos",
                        variable=confirm_delete_var).grid(row=2, column=0, columnspan=2, sticky='w', pady=5)
        confirm_exit_var = tk.BooleanVar(value=self.config.confirm_exit)
        ttk.Checkbutton(general_frame, text="Confirmar antes de sair do programa",
                        variable=confirm_exit_var).grid(row=3, column=0, columnspan=2, sticky='w', pady=5)

        print_frame = ttk.Frame(notebook, padding=10)
        notebook.add(print_frame, text="Impressão")
        ttk.Label(print_frame, text="Tipo de Impressora:").grid(row=0, column=0, sticky='w', pady=5)
        printer_type_var = tk.StringVar(value=self.config.printer_type)
        printer_type_combo = ttk.Combobox(print_frame, textvariable=printer_type_var,
                                          values=['usb', 'tcpip'], width=15)
        printer_type_combo.grid(row=0, column=1, sticky='w', pady=5)

        usb_frame = ttk.Frame(print_frame)
        usb_frame.grid(row=1, column=0, columnspan=2, sticky='ew', pady=5)
        ttk.Label(usb_frame, text="Nome da Impressora USB:").pack(side='left')
        zebra_var = tk.StringVar(value=self.config.zebra_printer_name)
        ttk.Entry(usb_frame, textvariable=zebra_var, width=30).pack(side='left', padx=5)

        tcpip_frame = ttk.Frame(print_frame)
        tcpip_frame.grid(row=2, column=0, columnspan=2, sticky='ew', pady=5)
        ttk.Label(tcpip_frame, text="Endereço IP:").pack(side='left')
        ip_var = tk.StringVar(value=self.config.printer_ip)
        ttk.Entry(tcpip_frame, textvariable=ip_var, width=15).pack(side='left', padx=5)
        ttk.Label(tcpip_frame, text="Porta:").pack(side='left')
        port_var = tk.IntVar(value=self.config.printer_port)
        ttk.Spinbox(tcpip_frame, textvariable=port_var, from_=1, to=65535, width=6).pack(side='left', padx=5)

        def toggle_printer_config(*args):
            if printer_type_var.get() == 'usb':
                usb_frame.grid()
                tcpip_frame.grid_remove()
            else:
                usb_frame.grid_remove()
                tcpip_frame.grid()

        printer_type_var.trace('w', toggle_printer_config)
        toggle_printer_config()

        ttk.Label(print_frame, text="Tamanho da Etiqueta (largura x altura mm):").grid(row=3, column=0, sticky='w',
                                                                                       pady=5)
        size_frame = ttk.Frame(print_frame)
        size_frame.grid(row=3, column=1, sticky='w', pady=5)
        label_width_var = tk.IntVar(value=int(self.config.label_width / 8))
        label_height_var = tk.IntVar(value=int(self.config.label_height / 8))
        ttk.Entry(size_frame, textvariable=label_width_var, width=5).pack(side='left')
        ttk.Label(size_frame, text="x").pack(side='left', padx=2)
        ttk.Entry(size_frame, textvariable=label_height_var, width=5).pack(side='left')
        ttk.Label(size_frame, text="mm").pack(side='left', padx=2)

        ttk.Label(print_frame, text="Orientação:").grid(row=4, column=0, sticky='w', pady=5)
        orientation_var = tk.StringVar(value=self.config.label_orientation)
        orientation_combo = ttk.Combobox(print_frame, textvariable=orientation_var, width=15,
                                         values=['auto', 'portrait', 'landscape'])
        orientation_combo.grid(row=4, column=1, sticky='w', pady=5)

        auto_print_var = tk.BooleanVar(value=self.config.auto_print_enabled)
        ttk.Checkbutton(print_frame, text="Impressão automática ao cadastrar",
                        variable=auto_print_var).grid(row=5, column=0, columnspan=2, sticky='w', pady=10)

        ttk.Button(print_frame, text="Testar Impressora Zebra",
                   command=lambda: self.test_zebra_printer_dialog(dialog)).grid(row=6, column=0, columnspan=2, pady=10)

        server_frame = ttk.Frame(notebook, padding=10)
        notebook.add(server_frame, text="Servidor")
        ttk.Label(server_frame, text="Configuração do Servidor de Rede",
                  font=('Arial', 10, 'bold')).pack(anchor='w', pady=5)
        is_admin = self.permission_manager.current_technician and \
                   (self.permission_manager.current_technician.is_admin or
                    self.permission_manager.current_technician.name == "Gabriel")
        if not is_admin:
            ttk.Label(server_frame,
                      text="⚠️ Apenas administradores podem alterar estas configurações.",
                      foreground='red').pack(anchor='w', pady=10)
        hostname_var = tk.StringVar(value=self.config.server_hostname)
        hostname_entry = ttk.Entry(server_frame, textvariable=hostname_var, width=40)
        if not is_admin:
            hostname_entry.config(state='disabled')
        ttk.Label(server_frame, text="Hostname do servidor:").pack(anchor='w', pady=5)
        hostname_entry.pack(fill='x', pady=5)
        use_network_var = tk.BooleanVar(value=self.config.use_network_storage)
        net_check = ttk.Checkbutton(server_frame,
                                    text="Usar armazenamento em rede (\\\\hostname\\LAUDO)",
                                    variable=use_network_var)
        if not is_admin:
            net_check.config(state='disabled')
        net_check.pack(anchor='w', pady=5)
        ttk.Label(server_frame,
                  text="Nota: O compartilhamento deve estar acessível e a pasta TI_Data será criada automaticamente.",
                  font=('Arial', 9), foreground='#666666').pack(pady=10)
        if is_admin:
            btn_server = ttk.Frame(server_frame)
            btn_server.pack(fill='x', pady=20)

            def save_server_config():
                self.config.server_hostname = hostname_var.get().strip()
                self.config.use_network_storage = use_network_var.get()
                try:
                    with self.db_lock:
                        self.cursor.execute("""
                            INSERT OR REPLACE INTO system_config (config_key, config_value)
                            VALUES ('server_hostname', ?)
                        """, (self.config.server_hostname,))
                        self.cursor.execute("""
                            INSERT OR REPLACE INTO system_config (config_key, config_value)
                            VALUES ('use_network_storage', ?)
                        """, ('1' if self.config.use_network_storage else '0',))
                        self.connection.commit()
                    config_file = Path("system_config.json")
                    with open(config_file, 'w', encoding='utf-8') as f:
                        json.dump({
                            'server_hostname': self.config.server_hostname,
                            'use_network_storage': self.config.use_network_storage
                        }, f, indent=4)
                    messagebox.showinfo("Sucesso",
                                        "Configurações do servidor salvas.\nReinicie o programa para aplicar.")
                    dialog.destroy()
                except (sqlite3.Error, IOError) as e:
                    logger.error(f"Erro ao salvar configuração de servidor: {e}")
                    messagebox.showerror("Erro", f"Erro ao salvar: {str(e)}")

            ttk.Button(btn_server, text="Salvar Configurações", command=save_server_config,
                       style='Modern.TButton').pack(side='left', padx=5)
            ttk.Button(btn_server, text="Testar Conexão", command=self.test_server_connection,
                       style='Modern.TButton').pack(side='left', padx=5)

        warranty_frame = ttk.Frame(notebook, padding=10)
        notebook.add(warranty_frame, text="Garantia")
        ttk.Label(warranty_frame, text="Configuração da Consulta de Garantia",
                  font=('Arial', 10, 'bold')).pack(anchor='w', pady=5)
        ttk.Label(warranty_frame, text="A consulta é feita via scraping dos sites oficiais da Dell e Lenovo.\n"
                                       "Não são necessárias credenciais, mas pode ser bloqueada pelo site.",
                  foreground='blue').pack(anchor='w', pady=5)
        ttk.Label(warranty_frame, text="Tempo de cache (horas):").pack(anchor='w', pady=5)
        cache_hours_var = tk.IntVar(value=24)
        ttk.Spinbox(warranty_frame, textvariable=cache_hours_var, from_=1, to=168, width=10).pack(anchor='w', pady=5)

        def save_warranty_config():
            if hasattr(self, 'warranty_scraper'):
                self.warranty_scraper.cache_ttl = cache_hours_var.get() * 3600
            messagebox.showinfo("Sucesso", "Configurações de garantia salvas!")

        ttk.Button(warranty_frame, text="Salvar Configurações", command=save_warranty_config).pack(pady=10)

        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(fill='x', padx=10, pady=10)

        def save_config():
            self.config.default_technician = technician_var.get()
            self.config.date_format = date_format_var.get()
            self.config.confirm_delete = confirm_delete_var.get()
            self.config.confirm_exit = confirm_exit_var.get()
            self.config.zebra_printer_name = zebra_var.get()
            self.config.auto_print_enabled = auto_print_var.get()
            self.config.printer_type = printer_type_var.get()
            self.config.printer_ip = ip_var.get().strip()
            self.config.printer_port = port_var.get()
            self.config.label_width = label_width_var.get() * 8
            self.config.label_height = label_height_var.get() * 8
            self.config.label_orientation = orientation_var.get()

            self.technician_name = technician_var.get()
            self.zebra_printer.auto_print_enabled = auto_print_var.get()
            self.zebra_printer.configure_label_size(self.config.label_width, self.config.label_height)
            self.zebra_printer.orientation = LabelOrientation(self.config.label_orientation)
            self.zebra_printer.printer_type = PrinterType(self.config.printer_type)
            self.zebra_printer.printer_ip = self.config.printer_ip
            self.zebra_printer.printer_port = self.config.printer_port

            try:
                with self.db_lock:
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('default_technician', ?)
                    """, (self.config.default_technician,))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('auto_print_enabled', ?)
                    """, ('1' if self.config.auto_print_enabled else '0',))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('label_width', ?)
                    """, (str(self.config.label_width),))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('label_height', ?)
                    """, (str(self.config.label_height),))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('label_orientation', ?)
                    """, (self.config.label_orientation,))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('printer_type', ?)
                    """, (self.config.printer_type,))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('printer_ip', ?)
                    """, (self.config.printer_ip,))
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('printer_port', ?)
                    """, (str(self.config.printer_port),))
                    self.connection.commit()
                messagebox.showinfo("Sucesso", "Configurações salvas com sucesso!")
                dialog.destroy()
            except sqlite3.Error as e:
                logger.error(f"Erro ao salvar configurações: {e}")
                messagebox.showerror("Erro", f"Erro ao salvar configurações: {str(e)}")

        ttk.Button(btn_frame, text="Salvar", command=save_config,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Cancelar", command=dialog.destroy,
                   style='Modern.TButton').pack(side='right', padx=5)

    def test_zebra_printer(self):
        success, message = self.zebra_printer.test_printer_connection()
        if success:
            messagebox.showinfo("✅ Teste Concluído", message)
        else:
            messagebox.showwarning("⚠️ Teste Concluído", message)

    def test_zebra_printer_dialog(self, parent_dialog):
        success, message = self.zebra_printer.test_printer_connection()
        if success:
            messagebox.showinfo("✅ Teste Concluído", message, parent=parent_dialog)
        else:
            messagebox.showwarning("⚠️ Teste Concluído", message, parent=parent_dialog)

    def show_printer_diagnostic(self):
        printers = self.zebra_printer._detect_zebra_printers()
        current = self.config.zebra_printer_name
        printer_type = self.config.printer_type
        ip = self.config.printer_ip
        port = self.config.printer_port

        msg = "=== DIAGNÓSTICO DE IMPRESSÃO ===\n\n"
        msg += f"Impressão automática: {'Habilitada' if self.config.auto_print_enabled else 'Desabilitada'}\n"
        msg += f"Tipo de impressora: {printer_type.upper()}\n"
        if printer_type == 'usb':
            msg += f"Impressora configurada: {current}\n"
        else:
            msg += f"Endereço IP: {ip}:{port}\n"
        msg += f"Tamanho da etiqueta: {self.config.label_width / 8:.0f} x {self.config.label_height / 8:.0f} mm\n"
        msg += f"Orientação: {self.config.label_orientation}\n\n"

        if printer_type == 'usb':
            if printers:
                msg += "✅ Impressoras Zebra detectadas via USB:\n"
                for p in printers:
                    status = " (ATIVA)" if p == current else ""
                    msg += f"   • {p}{status}\n"
            else:
                msg += "❌ Nenhuma impressora Zebra USB detectada.\n"

        messagebox.showinfo("Diagnóstico de Impressão", msg)

    def generate_technical_report(self, equipment, technician_name, location):
        if not DOCX_AVAILABLE:
            messagebox.showerror("Erro",
                                 "Biblioteca python-docx não instalada.\n"
                                 "Instale com: pip install python-docx")
            return False
        try:
            if self.template_path and Path(self.template_path).exists():
                document = Document(self.template_path)
                self.replace_template_placeholders(document, equipment, technician_name, location)
            else:
                document = self.create_default_report(equipment, technician_name, location)

            eq_type = equipment[1].replace(' ', '_')
            patrimony = equipment[4] or "SEM_PATRIMONIO"
            brand = equipment[2] or "SEM_MARCA"
            filename = f"{eq_type}_{patrimony}_{brand}"
            if equipment[1] == 'Computador':
                save_dir = Path(self.base_dir) / "LAUDOS_COMPUTADORES"
            elif equipment[1] == 'Notebook':
                save_dir = Path(self.base_dir) / "LAUDOS_NOTEBOOKS"
            elif equipment[1] == 'Monitor':
                save_dir = Path(self.base_dir) / "LAUDOS_MONITORES"
            elif equipment[1] == 'Impressora':
                save_dir = Path(self.base_dir) / "LAUDOS_IMPRESSORAS"
            else:
                save_dir = Path(self.base_dir) / "LAUDOS_OUTROS"
            save_dir.mkdir(parents=True, exist_ok=True)
            filename = self._sanitize_filename(filename)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            full_path = save_dir / f"{filename}_{timestamp}.docx"
            document.save(str(full_path))
            if messagebox.askyesno("Sucesso",
                                   f"Laudo salvo em:\n{full_path}\n\nDeseja abrir o arquivo?"):
                self._open_file(str(full_path))
            self.audit_logger.log("LAUDO_GERADO", f"Laudo para equipamento ID {equipment[0]}", equipment[0])
            return True
        except Exception as e:
            logger.error(f"Erro ao gerar laudo: {e}")
            messagebox.showerror("Erro", f"Erro ao gerar laudo: {str(e)}")
            return False

    def create_default_report(self, equipment, technician_name, location):
        document = Document()
        sections = document.sections
        for section in sections:
            section.top_margin = Inches(0.5)
            section.bottom_margin = Inches(0.5)
            section.left_margin = Inches(0.5)
            section.right_margin = Inches(0.5)

        title = document.add_heading('LAUDO TÉCNICO', 0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        document.add_paragraph('_' * 50)
        document.add_paragraph()

        table_info = document.add_table(rows=2, cols=2)
        table_info.style = 'Table Grid'
        table_info.autofit = True
        table_info.cell(0, 0).text = 'Unidade/Filial:'
        table_info.cell(0, 1).text = 'Matriz'
        table_info.cell(1, 0).text = 'Setor:'
        table_info.cell(1, 1).text = 'TI'
        document.add_paragraph()

        table_equipment = document.add_table(rows=6, cols=2)
        table_equipment.style = 'Table Grid'
        table_equipment.autofit = True
        table_equipment.cell(0, 0).text = 'Equipamento:'
        table_equipment.cell(0, 1).text = equipment[1] or 'N/A'
        table_equipment.cell(1, 0).text = 'Marca:'
        table_equipment.cell(1, 1).text = equipment[2] or 'N/A'
        table_equipment.cell(2, 0).text = 'Modelo:'
        table_equipment.cell(2, 1).text = equipment[3] or 'N/A'
        table_equipment.cell(3, 0).text = 'Patrimônio:'
        table_equipment.cell(3, 1).text = equipment[4] or 'N/A'
        table_equipment.cell(4, 0).text = 'N/S:'
        table_equipment.cell(4, 1).text = equipment[5] or 'ND'
        table_equipment.cell(5, 0).text = 'Local:'
        table_equipment.cell(5, 1).text = location or 'N/A'
        document.add_paragraph()

        document.add_paragraph('Avaliação Técnica:')
        assessment = equipment[8] or "Equipamento avaliado e considerado para descarte."
        assessment_paragraph = document.add_paragraph(assessment)
        assessment_paragraph.style = 'BodyText'
        document.add_paragraph()

        obs_para = document.add_paragraph()
        obs_para.add_run('OBS: ').bold = True
        obs_para.add_run('Durante o processo de desmontagem e inutilização dos equipamentos, '
                         'foram removidas plaquetas do patrimônio e qualquer identificação '
                         'dos equipamentos antes da descarte final.').font.size = Pt(9)
        document.add_paragraph()

        if equipment[9]:
            photo_paths = equipment[9].split(';')
            valid_photos = [p for p in photo_paths if Path(p).exists()]
            if valid_photos:
                document.add_paragraph('Registro Fotográfico:')
                photos_per_row = min(2, len(valid_photos))
                num_rows = (len(valid_photos) + photos_per_row - 1) // photos_per_row
                photo_table = document.add_table(rows=num_rows, cols=photos_per_row)
                photo_table.autofit = True
                for i, photo_path in enumerate(valid_photos):
                    if i >= 4:
                        break
                    row = i // photos_per_row
                    col = i % photos_per_row
                    try:
                        cell = photo_table.cell(row, col)
                        para = cell.paragraphs[0]
                        run = para.add_run()
                        run.add_picture(photo_path, width=Inches(2.5))
                        if len(valid_photos) > 1:
                            num_para = cell.add_paragraph()
                            num_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            num_para.add_run(f'Foto {i + 1}').font.size = Pt(8)
                    except Exception as e:
                        logger.error(f"Erro ao adicionar foto: {e}")
                        cell.text = f"Erro ao carregar imagem {i + 1}"

        document.add_paragraph()
        document.add_paragraph()

        with self.db_lock:
            self.cursor.execute(
                "SELECT signature_path FROM technicians WHERE name = ?",
                (technician_name,)
            )
            sig_row = self.cursor.fetchone()
        signature_path = sig_row[0] if sig_row else None

        sig_table = document.add_table(rows=1, cols=2)
        sig_table.autofit = True
        date_cell = sig_table.cell(0, 0)
        date_para = date_cell.paragraphs[0]
        date_para.add_run('Data: ').bold = True
        date_para.add_run(datetime.now().strftime("%d/%m/%Y"))

        sig_cell = sig_table.cell(0, 1)
        if signature_path and Path(signature_path).exists():
            try:
                sig_para = sig_cell.paragraphs[0]
                sig_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                sig_run = sig_para.add_run()
                sig_run.add_picture(signature_path, width=Inches(1.5))
                sig_para = sig_cell.add_paragraph()
                sig_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                sig_para.add_run(technician_name).font.size = Pt(9)
                sig_para.add_run('\nTécnico de Suporte TI').font.size = Pt(9)
            except Exception as e:
                logger.error(f"Erro ao adicionar assinatura: {e}")
                sig_cell.text = f"{technician_name}\nTécnico de Suporte TI"
        else:
            sig_para = sig_cell.paragraphs[0]
            sig_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            sig_para.add_run('_' * 20)
            sig_para = sig_cell.add_paragraph()
            sig_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            sig_para.add_run(f'{technician_name}\n')
            sig_para.add_run('Técnico de Suporte TI').font.size = Pt(9)

        return document

    def replace_template_placeholders(self, document, equipment, technician_name, location):
        with self.db_lock:
            self.cursor.execute(
                "SELECT phone, signature_path FROM technicians WHERE name = ?",
                (technician_name,)
            )
            tech = self.cursor.fetchone()
            tech_phone = tech[0] if tech else ""
            sig_path = tech[1] if tech else ""

        placeholders = {
            '{EQUIPAMENTO}': equipment[1] or '',
            '{MARCA}': equipment[2] or 'N/A',
            '{MODELO}': equipment[3] or 'N/A',
            '{PATRIMONIO}': equipment[4] or 'N/A',
            '{N_SERIE}': equipment[5] or 'ND',
            '{LOCAL_DE_DESCARTE}': location or 'N/A',
            '{AVALIACAO}': equipment[8] or 'Equipamento avaliado e considerado para descarte.',
            '{CHAMADO}': equipment[7] or 'N/A',
            '{DATA}': datetime.now().strftime('%d/%m/%Y'),
            '{HORA}': datetime.now().strftime('%H:%M'),
            '{REAPROVEITADO}': 'Sim' if equipment[6] else 'Não',
            '{TECNICO}': technician_name,
            '{TELEFONE_TECNICO}': tech_phone,
            '{NOTAS}': '' if not equipment[11] else equipment[10]
        }

        for para in document.paragraphs:
            for key, val in placeholders.items():
                if key in para.text:
                    para.text = para.text.replace(key, val)

        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        for key, val in placeholders.items():
                            if key in para.text:
                                para.text = para.text.replace(key, val)

        if sig_path and Path(sig_path).exists():
            for para in document.paragraphs:
                if '{ASSINATURA}' in para.text:
                    para.clear()
                    run = para.add_run()
                    run.add_picture(sig_path, width=Inches(2.0))
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    break

        if equipment[9]:
            photo_paths = equipment[9].split(';')
            valid_photos = [p for p in photo_paths if Path(p).exists()]
            if valid_photos:
                foto_encontrada = False
                for para in document.paragraphs:
                    if '{FOTO}' in para.text:
                        para.clear()
                        para.add_run('Registro Fotográfico:').bold = True
                        document.add_paragraph()
                        photos_per_row = min(2, len(valid_photos))
                        num_rows = (len(valid_photos) + photos_per_row - 1) // photos_per_row
                        photo_table = document.add_table(rows=num_rows, cols=photos_per_row)
                        photo_table.autofit = True
                        for i, photo_path in enumerate(valid_photos):
                            if i >= 4:
                                break
                            row = i // photos_per_row
                            col = i % photos_per_row
                            try:
                                cell = photo_table.cell(row, col)
                                para = cell.paragraphs[0]
                                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                                run = para.add_run()
                                run.add_picture(photo_path, width=Inches(2.5))
                                if len(valid_photos) > 1:
                                    num_para = cell.add_paragraph()
                                    num_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                                    num_para.add_run(f'Foto {i + 1}').font.size = Pt(8)
                            except Exception as e:
                                logger.error(f"Erro ao adicionar foto: {e}")
                                cell.text = f"Erro na imagem {i + 1}"
                        foto_encontrada = True
                        break
                if not foto_encontrada:
                    document.add_paragraph()
                    doc_para = document.add_paragraph()
                    doc_para.add_run('Registro Fotográfico:').bold = True
                    photos_per_row = min(2, len(valid_photos))
                    num_rows = (len(valid_photos) + photos_per_row - 1) // photos_per_row
                    photo_table = document.add_table(rows=num_rows, cols=photos_per_row)
                    photo_table.autofit = True
                    for i, photo_path in enumerate(valid_photos):
                        if i >= 4:
                            break
                        row = i // photos_per_row
                        col = i % photos_per_row
                        try:
                            cell = photo_table.cell(row, col)
                            para = cell.paragraphs[0]
                            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            run = para.add_run()
                            run.add_picture(photo_path, width=Inches(2.5))
                            if len(valid_photos) > 1:
                                num_para = cell.add_paragraph()
                                num_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                                num_para.add_run(f'Foto {i + 1}').font.size = Pt(8)
                        except Exception as e:
                            logger.error(f"Erro ao adicionar foto: {e}")
                            cell.text = f"Erro na imagem {i + 1}"

    def show_full_lifecycle_report(self):
        if not self.permission_manager.require_permission('can_generate_reports', 'gerar relatório completo'):
            return

        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um equipamento na aba de consulta.")
            return

        item = self.tree.item(selection[0])
        equip_id = item['values'][0]

        with self.db_lock:
            self.cursor.execute("SELECT * FROM equipments WHERE id = ?", (equip_id,))
            equip_data = self.cursor.fetchone()
            if not equip_data:
                messagebox.showerror("Erro", "Equipamento não encontrado.")
                return

            self.cursor.execute("""
                SELECT im.id, i.item_code, i.name, im.quantity, im.reference, im.performed_by, im.performed_at
                FROM inventory_movements im
                JOIN inventory i ON im.item_id = i.id
                WHERE im.equipment_id = ? AND im.movement_type = 'SAIDA'
                ORDER BY im.performed_at DESC
            """, (equip_id,))
            parts_used = self.cursor.fetchall()

        equip_type = equip_data[1]
        if equip_type == 'Computador':
            laudo_dir = Path(self.base_dir) / "LAUDOS_COMPUTADORES"
        elif equip_type == 'Notebook':
            laudo_dir = Path(self.base_dir) / "LAUDOS_NOTEBOOKS"
        elif equip_type == 'Monitor':
            laudo_dir = Path(self.base_dir) / "LAUDOS_MONITORES"
        elif equip_type == 'Impressora':
            laudo_dir = Path(self.base_dir) / "LAUDOS_IMPRESSORAS"
        else:
            laudo_dir = Path(self.base_dir) / "LAUDOS_OUTROS"

        latest_report = None
        if laudo_dir.exists():
            patrimony = equip_data[4] or ''
            files = list(laudo_dir.glob(f"*{patrimony}*.docx")) + list(laudo_dir.glob(f"*{equip_id}*.docx"))
            if files:
                latest_report = max(files, key=lambda f: f.stat().st_mtime)

        if not DOCX_AVAILABLE:
            messagebox.showerror("Erro", "python-docx não instalado.")
            return

        try:
            document = Document()
            document.add_heading('RELATÓRIO COMPLETO DO EQUIPAMENTO', 0)
            document.add_paragraph(f'Gerado em: {datetime.now().strftime("%d/%m/%Y %H:%M")}')
            document.add_paragraph()

            document.add_heading('Dados Cadastrais', level=1)
            table = document.add_table(rows=1, cols=2)
            table.style = 'Table Grid'
            fields = [
                ('ID', equip_data[0]), ('Tipo', equip_data[1]), ('Marca', equip_data[2]),
                ('Modelo', equip_data[3]), ('Patrimônio', equip_data[4]), ('Nº Série', equip_data[5]),
                ('Reaproveitado', 'Sim' if equip_data[6] else 'Não'), ('Chamado', equip_data[7]),
                ('Avaliação', equip_data[8]), ('Local', equip_data[12]), ('Técnico', equip_data[13]),
                ('Data Cadastro', equip_data[14])
            ]
            for label, value in fields:
                row_cells = table.add_row().cells
                row_cells[0].text = label
                row_cells[1].text = str(value) if value else 'N/A'

            document.add_paragraph()

            document.add_heading('Laudo Técnico', level=1)
            if latest_report:
                document.add_paragraph(f'Arquivo: {latest_report.name}')
                document.add_paragraph(f'Caminho: {latest_report}')
            else:
                document.add_paragraph('Nenhum laudo encontrado para este equipamento.')

            document.add_paragraph()

            document.add_heading('Peças Reaproveitadas (Retiradas do Estoque)', level=1)
            if parts_used:
                table_parts = document.add_table(rows=1, cols=6)
                table_parts.style = 'Table Grid'
                hdr = table_parts.rows[0].cells
                hdr[0].text = 'Código'
                hdr[1].text = 'Nome'
                hdr[2].text = 'Quantidade'
                hdr[3].text = 'Referência'
                hdr[4].text = 'Técnico'
                hdr[5].text = 'Data'

                for part in parts_used:
                    row = table_parts.add_row().cells
                    row[0].text = part[1] or ''
                    row[1].text = part[2] or ''
                    row[2].text = str(part[3])
                    row[3].text = part[4] or ''
                    row[4].text = part[5] or ''
                    row[5].text = part[6][:16] if part[6] else ''
            else:
                document.add_paragraph('Nenhuma peça registrada como reaproveitada para este equipamento.')

            save_dir = Path(self.base_dir) / "RELATORIOS"
            save_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"Relatorio_Completo_{equip_id}_{timestamp}.docx"
            filepath = save_dir / filename
            document.save(str(filepath))

            messagebox.showinfo("Sucesso", f"Relatório completo gerado:\n{filepath}")
            if messagebox.askyesno("Abrir", "Deseja abrir o arquivo?"):
                self._open_file(str(filepath))
            self.audit_logger.log("RELATORIO_COMPLETO", f"Relatório completo do equipamento ID {equip_id}", equip_id)
        except Exception as e:
            logger.error(f"Erro ao gerar relatório completo: {e}")
            messagebox.showerror("Erro", f"Erro ao gerar relatório: {str(e)}")

    def generate_stock_out_report(self):
        if not self.permission_manager.require_permission('can_generate_reports', 'gerar relatório de saída'):
            return

        try:
            from reportlab.pdfgen import canvas
            from reportlab.lib.pagesizes import A4
            from reportlab.lib import colors
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import cm
        except ImportError:
            messagebox.showerror("Erro", "reportlab não instalado.")
            return

        with self.db_lock:
            self.cursor.execute("""
                SELECT im.id, i.item_code, i.name, im.quantity, im.reference,
                       im.performed_at, im.performed_by, im.ticket, im.chamado_technician,
                       im.target_model, im.target_brand, im.target_serial, im.target_patrimony
                FROM inventory_movements im
                JOIN inventory i ON im.item_id = i.id
                WHERE im.movement_type = 'SAIDA'
                ORDER BY im.performed_at DESC
            """)
            movements = self.cursor.fetchall()

        if not movements:
            messagebox.showinfo("Info", "Nenhuma saída registrada.")
            return

        save_dir = Path(self.base_dir) / "RELATORIOS"
        save_dir.mkdir(exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path = save_dir / f"Relatorio_Saidas_Estoque_{timestamp}.pdf"

        doc = SimpleDocTemplate(
            str(file_path),
            pagesize=A4,
            rightMargin=1.5 * cm,
            leftMargin=1.5 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm
        )
        styles = getSampleStyleSheet()
        elements = []

        elements.append(Paragraph("Relatório de Saídas do Estoque", styles['Title']))
        elements.append(Spacer(1, 0.5 * cm))
        elements.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M')}", styles['Normal']))
        elements.append(Spacer(1, 1 * cm))

        headers = [
            "Data", "Item (Código)", "Item (Nome)", "Qtd", "Referência",
            "Técnico Mov.", "Chamado", "Técnico Chamado",
            "Modelo", "Marca", "Nº Série", "Patrimônio"
        ]
        table_data = [headers]

        for mov in movements:
            row = [
                mov[5][:16] if mov[5] else '',
                mov[1] or '',
                mov[2] or '',
                str(mov[3]),
                mov[4] or '',
                mov[6] or '',
                mov[7] or '',
                mov[8] or '',
                mov[9] or '',
                mov[10] or '',
                mov[11] or '',
                mov[12] or ''
            ]
            table_data.append(row)

        col_widths = [2.5 * cm, 3 * cm, 3.5 * cm, 1.5 * cm, 2.5 * cm, 2.5 * cm, 2.5 * cm, 2.5 * cm, 2.5 * cm, 2.5 * cm,
                      2.5 * cm, 2.5 * cm]
        table = Table(table_data, repeatRows=1, colWidths=col_widths)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498db')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.whitesmoke, colors.lightgrey]),
            ('FONTSIZE', (0, 1), (-1, -1), 7),
        ]))
        elements.append(table)

        doc.build(elements)
        messagebox.showinfo("Sucesso", f"Relatório de saídas gerado:\n{file_path}")
        if messagebox.askyesno("Abrir", "Deseja abrir o arquivo?"):
            self._open_file(str(file_path))
        self.audit_logger.log("RELATORIO_SAIDA", "Relatório de saídas de estoque gerado")

    def show_about(self):
        about_window = tk.Toplevel(self.root)
        about_window.title("Sobre")
        about_window.geometry("450x400")
        about_window.configure(bg='#f0f0f0')
        about_window.transient(self.root)
        about_window.grab_set()
        ttk.Label(about_window,
                  text="Controle de Equipamentos Descartados\n\n"
                       "Versão 5.4 Enterprise\n\n"
                       "Desenvolvido para TI\n\n"
                       "Funcionalidades Principais:\n"
                       "• Controle completo de equipamentos descartados\n"
                       "• Gestão de estoque de peças reaproveitadas\n"
                       "• Geração de relatórios em múltiplos formatos\n"
                       "• ✅ IMPRESSÃO ZEBRA INTELIGENTE (USB/TCP/IP, orientação adaptativa)\n"
                       "• ✅ PRÉ-VISUALIZAÇÃO DE ETIQUETAS\n"
                       "• ✅ IMPRESSÃO EM LOTE\n"
                       "• ✅ RELATÓRIOS PERSONALIZADOS COMPLETOS (PDF, Word)\n"
                       "• ✅ BANCO DE DADOS CENTRALIZADO EM SERVIDOR\n"
                       "• ✅ RASTREAMENTO COMPLETO DE PEÇAS (quem cadastrou, equipamento destino)\n"
                       "• ✅ RELATÓRIO COMPLETO DO CICLO DE VIDA (cadastro, laudo, peças)\n"
                       "• ✅ VERIFICAÇÃO DE GARANTIA (DELL/LENOVO via scraping)\n"
                       "• ✅ CÓPIA EXTERNA AUTOMÁTICA DE BACKUPS (pasta configurável + subpasta do local mais usado)\n"
                       "• ✅ SEGURANÇA: senhas com bcrypt\n"
                       "• ✅ PERFORMANCE: paginação na consulta\n"
                       "• ✅ USABILIDADE: barra de progresso em operações longas\n"
                       "• ✅ CONFIABILIDADE: detecção real do tamanho da etiqueta\n"
                       "• ✅ NOVO: Importação de laudos a partir de arquivos .docx\n"
                       "• ✅ NOVO: Auditoria completa com log detalhado\n"
                       "• ✅ NOVO: Espelho interno automático para recuperação\n"
                       "• ✅ NOVO: Aba dedicada para saídas de estoque\n"
                       "• ✅ NOVO: Cadastro de estoque com origem do equipamento e busca automática\n"
                       "• Sistema de permissões robusto\n"
                       "• Backup e restauração automáticos\n"
                       "• Merge inteligente de dados\n"
                       "• ✅ 100% FUNCIONALIDADES DO LEGADO PRESERVADAS\n\n"
                       "© 2026 - Todos os direitos reservados",
                  justify='center',
                  font=('Arial', 10)).pack(expand=True, fill='both', padx=20, pady=20)
        ttk.Button(about_window, text="Fechar",
                   command=about_window.destroy,
                   style='Modern.TButton').pack(pady=10)

    def show_dependency_status(self):
        status_window = tk.Toplevel(self.root)
        status_window.title("Status das Dependências")
        status_window.geometry("500x400")
        status_window.transient(self.root)
        status_window.grab_set()
        text = scrolledtext.ScrolledText(status_window, wrap=tk.WORD, font=('Courier', 10))
        text.pack(fill='both', expand=True, padx=10, pady=10)
        text.insert(tk.END, self.dependency_checker.get_status())
        text.insert(tk.END, "\n\n=== INFORMAÇÕES DO SISTEMA ===\n")
        text.insert(tk.END, f"Sistema Operacional: {platform.system()} {platform.release()}\n")
        text.insert(tk.END, f"Python: {platform.python_version()}\n")
        text.insert(tk.END, f"Diretório Base: {self.base_dir}\n")
        text.insert(tk.END, f"Banco de Dados: {self.db_path}\n")
        text.insert(tk.END, f"Técnico Atual: {self.technician_name}\n")
        text.insert(tk.END, f"Servidor configurado: {self.config.server_hostname}\n")
        text.insert(tk.END, f"Armazenamento em rede: {'Sim' if self.config.use_network_storage else 'Não'}\n")
        text.config(state=tk.DISABLED)

    def execute_system_repair(self):
        if not self.permission_manager.require_permission('can_manage_technicians', 'executar reparo'):
            return
        if not messagebox.askyesno("Confirmação",
                                   "Deseja executar o reparo completo do sistema?\n"
                                   "Um backup será criado automaticamente antes do reparo."):
            return
        try:
            logger.info("Iniciando reparo completo do sistema...")
            result = self.auto_repair.execute_comprehensive_repair()
            if result['status'] == 'success':
                messagebox.showinfo("Reparo Concluído",
                                    "Reparo completo executado com sucesso!\n\n"
                                    "Todos os componentes foram verificados e reparados.")
            elif result['status'] == 'partial':
                messagebox.showwarning("Reparo Parcial",
                                       "Alguns componentes foram reparados com sucesso.\n"
                                       "Verifique o log para detalhes dos componentes que falharam.")
            elif result['status'] == 'rolled_back':
                messagebox.showerror("Reparo com Rollback",
                                     "Falha crítica durante o reparo.\n"
                                     f"O sistema foi restaurado do backup:\n{result['backup_restored']}")
            else:
                messagebox.showerror("Erro no Reparo",
                                     f"Erro durante o reparo:\n{result.get('message', 'Erro desconhecido')}")
            logger.info(f"Reparo concluído com status: {result['status']}")
        except Exception as e:
            logger.critical(f"Erro fatal durante reparo: {e}")
            messagebox.showerror("Erro Crítico",
                                 f"Erro fatal durante o reparo:\n{str(e)}\n\n"
                                 "Consulte o arquivo de log para mais detalhes.")

    def run_initial_diagnosis(self):
        logger.info("Executando diagnóstico inicial...")
        if self.dependency_checker.has_critical_missing():
            messagebox.showerror("Erro Crítico",
                                 "Dependências críticas ausentes.\n"
                                 "O sistema não pode ser iniciado.")
            self.root.quit()
            return
        required_dirs = ["FOTOS", "LAUDOS", "RELATORIOS", "BACKUP", "BIP"]
        missing_dirs = []
        for dir_name in required_dirs:
            dir_path = Path(self.base_dir) / dir_name
            if not dir_path.exists():
                missing_dirs.append(dir_name)
        if missing_dirs:
            logger.warning(f"Diretórios ausentes: {', '.join(missing_dirs)}")
        try:
            with self.db_lock:
                self.cursor.execute("PRAGMA integrity_check")
                result = self.cursor.fetchone()
                if result[0] != 'ok':
                    logger.warning(f"Integridade do banco comprometida: {result[0]}")
                    if messagebox.askyesno("Atenção",
                                           "Problemas detectados no banco de dados.\n"
                                           "Deseja executar reparo automático?"):
                        self.execute_system_repair()
        except sqlite3.Error as e:
            logger.error(f"Erro ao verificar banco: {e}")
        logger.info("Diagnóstico inicial concluído")

    def on_closing(self):
        if self.config.confirm_exit:
            if not messagebox.askyesno("Confirmação", "Deseja realmente sair do programa?"):
                return
        try:
            with self.db_lock:
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('default_technician', ?)
                """, (self.technician_name,))
                if self.bip_template_path and Path(self.bip_template_path).exists():
                    self.cursor.execute("""
                        INSERT OR REPLACE INTO system_config (config_key, config_value)
                        VALUES ('bip_template_path', ?)
                    """, (self.bip_template_path,))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('auto_print_enabled', ?)
                """, ('1' if self.config.auto_print_enabled else '0',))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('label_width', ?)
                """, (str(self.config.label_width),))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('label_height', ?)
                """, (str(self.config.label_height),))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('label_orientation', ?)
                """, (self.config.label_orientation,))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('printer_type', ?)
                """, (self.config.printer_type,))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('printer_ip', ?)
                """, (self.config.printer_ip,))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('printer_port', ?)
                """, (str(self.config.printer_port),))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('server_hostname', ?)
                """, (self.config.server_hostname,))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('use_network_storage', ?)
                """, ('1' if self.config.use_network_storage else '0',))
                self.cursor.execute("""
                    INSERT OR REPLACE INTO system_config (config_key, config_value)
                    VALUES ('backup_external_path', ?)
                """, (self.config.backup_external_path,))
                self.connection.commit()
            config_file = Path("system_config.json")
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'server_hostname': self.config.server_hostname,
                    'use_network_storage': self.config.use_network_storage,
                    'backup_external_path': self.config.backup_external_path
                }, f, indent=4)
            logger.info("Configurações salvas antes do fechamento")
        except (sqlite3.Error, IOError) as e:
            logger.warning(f"Erro ao salvar configurações ao fechar: {e}")
        try:
            self.connection.close()
            logger.info("Conexão com banco de dados fechada")
        except sqlite3.Error as e:
            logger.error(f"Erro ao fechar conexão: {e}")
        self.root.destroy()
        logger.info("Sistema encerrado normalmente")

    def load_template(self):
        file_path = filedialog.askopenfilename(
            title="Carregar Template de Laudo",
            filetypes=[("Documentos Word", "*.docx"), ("Todos", "*.*")]
        )
        if file_path:
            self.template_path = file_path
            if hasattr(self, 'template_status'):
                self.template_status.config(text=f"Modelo de laudo: {Path(file_path).name}")
            messagebox.showinfo("Sucesso", f"Template carregado:\n{file_path}")

    def load_bip_template(self):
        file_path = filedialog.askopenfilename(
            title="Carregar Template BIP",
            filetypes=[("Excel", "*.xlsx *.xls"), ("Todos", "*.*")]
        )
        if file_path:
            self.bip_template_path = file_path
            self.config.bip_template_path = file_path
            messagebox.showinfo("Sucesso", f"Template BIP carregado:\n{file_path}")

    def _compact_database(self):
        try:
            with self.db_lock:
                self.cursor.execute("VACUUM")
                self.connection.commit()
            messagebox.showinfo("Sucesso", "Banco de dados compactado com sucesso!")
            logger.info("Banco de dados compactado")
        except sqlite3.Error as e:
            logger.error(f"Erro ao compactar banco: {e}")
            messagebox.showerror("Erro", f"Erro ao compactar banco: {str(e)}")

    def _clear_image_cache(self):
        try:
            cache_dir = Path(self.base_dir) / "FOTOS" / "cache"
            if cache_dir.exists():
                shutil.rmtree(cache_dir)
                cache_dir.mkdir(exist_ok=True)
                messagebox.showinfo("Sucesso", "Cache de imagens limpo com sucesso!")
                logger.info("Cache de imagens limpo")
            else:
                messagebox.showinfo("Informação", "Não há cache de imagens para limpar.")
        except (OSError, PermissionError) as e:
            logger.error(f"Erro ao limpar cache: {e}")
            messagebox.showerror("Erro", f"Erro ao limpar cache: {str(e)}")

    def clear_filters(self):
        self.filter_type.set('Todos')
        self.filter_reused.set('Todos')
        self.filter_technician.set('Todos')
        self.filter_date.set('Todos')
        self.custom_date_frame.grid_remove()
        self.filter_date_from.delete(0, tk.END)
        self.filter_date_to.delete(0, tk.END)
        self.search_entry.delete(0, tk.END)
        self.load_equipments()

    def on_search_entry_change(self, event=None):
        self.load_equipments()

    def show_login_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Login - Controle de Equipamentos")
        dialog.geometry("400x300")
        dialog.transient(self.root)
        dialog.grab_set()
        main_frame = ttk.Frame(dialog, padding=20)
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text="🔐 Login no Sistema",
                  font=('Arial', 14, 'bold')).pack(pady=(0, 20))
        ttk.Label(main_frame, text="Nome do Técnico:").pack(anchor='w', pady=(10, 5))
        name_var = tk.StringVar()
        name_entry = ttk.Entry(main_frame, textvariable=name_var, width=30)
        name_entry.pack(fill='x', pady=5)

        ttk.Label(main_frame, text="Senha:").pack(anchor='w', pady=(10, 5))
        pass_var = tk.StringVar()
        pass_entry = ttk.Entry(main_frame, textvariable=pass_var, show='*', width=30)
        pass_entry.pack(fill='x', pady=5)

        def do_login():
            name = name_var.get().strip()
            password = pass_var.get()
            if not name or not password:
                messagebox.showwarning("Aviso", "Preencha todos os campos.")
                return
            if self.permission_manager.authenticate(name, password):
                messagebox.showinfo("Sucesso", f"Bem-vindo, {name}!")
                dialog.destroy()
            else:
                messagebox.showerror("Erro", "Credenciais inválidas ou técnico inativo.")

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x', pady=20)
        ttk.Button(btn_frame, text="Entrar", command=do_login,
                   style='Modern.TButton').pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Cancelar", command=dialog.destroy,
                   style='Modern.TButton').pack(side='right', padx=5)
        pass_entry.bind('<Return>', lambda e: do_login())
        name_entry.focus_set()

    def get_photo_directory(self, equipment_type, identifier):
        if equipment_type == 'Computador':
            base_photo_directory = Path(self.base_dir) / "FOTOS" / "COMPUTADORES" / identifier
        elif equipment_type == 'Notebook':
            base_photo_directory = Path(self.base_dir) / "FOTOS" / "NOTEBOOKS" / identifier
        elif equipment_type == 'Monitor':
            base_photo_directory = Path(self.base_dir) / "FOTOS" / "MONITORES" / identifier
        elif equipment_type == 'Impressora':
            base_photo_directory = Path(self.base_dir) / "FOTOS" / "IMPRESSORAS" / identifier
        else:
            base_photo_directory = Path(self.base_dir) / "FOTOS" / "OUTROS" / identifier
        base_photo_directory.mkdir(parents=True, exist_ok=True)
        return str(base_photo_directory)

    def get_report_directory(self, equipment_type):
        if equipment_type == 'Computador':
            return Path(self.base_dir) / "LAUDOS_COMPUTADORES"
        elif equipment_type == 'Notebook':
            return Path(self.base_dir) / "LAUDOS_NOTEBOOKS"
        elif equipment_type == 'Monitor':
            return Path(self.base_dir) / "LAUDOS_MONITORES"
        elif equipment_type == 'Impressora':
            return Path(self.base_dir) / "LAUDOS_IMPRESSORAS"
        else:
            return Path(self.base_dir) / "LAUDOS_OUTROS"

    def _open_file(self, file_path):
        try:
            if platform.system() == 'Windows':
                os.startfile(file_path)
            elif platform.system() == 'Darwin':
                subprocess.run(['open', file_path], check=False, timeout=15)
            else:
                subprocess.run(['xdg-open', file_path], check=False, timeout=15)
        except Exception as e:
            logger.warning(f"Erro ao abrir arquivo: {e}")
            messagebox.showinfo("Informação", f"Arquivo salvo em:\n{file_path}")

    def run(self):
        logger.info("Iniciando loop principal da aplicação")
        self.root.mainloop()
        logger.info("Aplicação encerrada")

    def _is_dell_or_lenovo(self, brand_text: str) -> bool:
        b = (brand_text or "").strip().upper()
        return ("DELL" in b) or ("LENOVO" in b)

    def update_warranty_button_visibility(self) -> None:
        try:
            equip_type = (self.type_var.get() or "").strip().lower()
            is_eligible = equip_type in ("computador", "notebook")
            brand = self.brand_entry.get() if hasattr(self, "brand_entry") else ""
            should_show = is_eligible and self._is_dell_or_lenovo(brand)

            if hasattr(self, "btn_warranty") and self.btn_warranty is not None:
                if should_show:
                    self.btn_warranty.grid()
                else:
                    self.btn_warranty.grid_remove()
        except Exception as e:
            logger.warning(f"Falha ao atualizar visibilidade do botão de garantia: {e}")

    def on_click_verify_warranty(self) -> None:
        """Versão com proteção contra threads que travam"""
        try:
            serial = ""
            if hasattr(self, "serial_entry"):
                serial = (self.serial_entry.get() or "").strip()

            if not serial or serial.upper() == "ND":
                messagebox.showwarning("Aviso", "Informe um número de série válido para verificar a garantia.")
                return

            brand = ""
            if hasattr(self, "brand_entry"):
                brand = (self.brand_entry.get() or "").strip().upper()

            manufacturer_hint = None
            if "DELL" in brand:
                manufacturer_hint = "DELL"
            elif "LENOVO" in brand:
                manufacturer_hint = "LENOVO"

            if not hasattr(self, "warranty_scraper") or self.warranty_scraper is None:
                self.warranty_scraper = WarrantyScraper()

            # Desabilitar o botão durante a verificação
            self.btn_warranty.config(state="disabled", text="VERIFICANDO...")
            
            # Variável para controlar timeout da thread
            import threading
            result_container = []
            error_container = []
            completed = threading.Event()

            def worker() -> None:
                try:
                    res = self.warranty_scraper.check_warranty(serial, manufacturer_hint, headful=True)
                    result_container.append(res)
                except Exception as e:
                    error_container.append(e)
                finally:
                    completed.set()  # Sinaliza que terminou

            thread = threading.Thread(target=worker, daemon=True)
            thread.start()

            # Função para verificar se a thread terminou (não bloqueia a UI)
            def check_thread():
                if completed.is_set():
                    # Thread terminou
                    self.btn_warranty.config(state="normal", text="VERIFICAR GARANTIA")
                    
                    if error_container:
                        messagebox.showerror("Erro", f"Falha na verificação: {error_container[0]}")
                        return
                    
                    if not result_container:
                        messagebox.showwarning("Aviso", "Nenhum resultado obtido da verificação.")
                        return
                    
                    res = result_container[0]
                    
                    if res.source == "error" or res.source == "timeout":
                        err_msg = str(res.notes[0] if res.notes else "Erro desconhecido")
                        messagebox.showwarning("Garantia", f"Falha: {err_msg}")
                        return

                    status = "EM GARANTIA" if res.in_warranty else "FORA DE GARANTIA"
                    end_date = res.end_date or "N/A"
                    days_left = res.days_left if res.days_left is not None else "N/A"
                    source = res.source

                    msg = f"Status: {status}\nVencimento: {end_date}\nDias restantes: {days_left}\nFonte: {source}"

                    # Aplicar às notas (agora na thread principal)
                    try:
                        self._apply_warranty_to_notes_and_db_safe(res, msg)
                    except Exception as e:
                        logger.warning(f"Falha ao aplicar garantia: {e}")
                    
                    messagebox.showinfo("Garantia", msg)
                    
                else:
                    # Ainda executando, verificar novamente em 500ms
                    self.root.after(500, check_thread)

            # Iniciar verificação com timeout global de 60 segundos
            timeout_container = [False]
            
            def timeout_handler():
                if not completed.is_set():
                    timeout_container[0] = True
                    messagebox.showwarning("Timeout", 
                        "A verificação de garantia está demorando muito.\n"
                        "Ela continuará em segundo plano, mas você já pode usar o sistema.")
                    self.btn_warranty.config(state="normal", text="VERIFICAR GARANTIA")
            
            self.root.after(60000, timeout_handler)  # 60 segundos
            check_thread()

        except Exception as e:
            logger.error(f"Erro ao iniciar verificação de garantia: {e}", exc_info=True)
            messagebox.showerror("Erro", f"Erro: {str(e)[:200]}")
            self.btn_warranty.config(state="normal", text="VERIFICAR GARANTIA")

    def _apply_warranty_to_notes_and_db_safe(self, res: WarrantyResult, msg: str) -> None:
        """Versão segura que não bloqueia a UI e usa timeouts"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        block = f"\n--- GARANTIA ({timestamp}) ---\n{msg}\n"
        
        # Atualizar UI na thread principal
        try:
            if hasattr(self, "notes_text") and self.notes_text is not None:
                current = self.notes_text.get("1.0", tk.END)
                if block.strip() not in current:
                    self.notes_text.insert(tk.END, block)
        except Exception as e:
            logger.debug(f"Não foi possível atualizar notas na UI: {e}")

        # Operação de banco de dados com timeout
        try:
            import threading
            db_completed = threading.Event()
            db_error = []
            
            def db_worker():
                try:
                    with self.db_lock:
                        # Usar o equipamento selecionado na tree como fallback
                        target_id = None
                        
                        # Tenta pelo patrimônio da tela atual
                        patrimony = self.patrimony_entry.get().strip() if hasattr(self, "patrimony_entry") else ""
                        if patrimony:
                            self.cursor.execute("SELECT id FROM equipments WHERE patrimony = ? LIMIT 1", (patrimony,))
                            row = self.cursor.fetchone()
                            if row:
                                target_id = row[0]
                        
                        if not target_id:
                            # Tenta pelo item selecionado na tree
                            sel = self.tree.selection()
                            if sel:
                                vals = self.tree.item(sel[0], "values")
                                if vals and vals[0]:
                                    target_id = int(vals[0])
                        
                        if target_id:
                            self.cursor.execute(
                                "UPDATE equipments SET notes = COALESCE(notes, '') || ? WHERE id = ?",
                                (block, target_id)
                            )
                            self.connection.commit()
                            logger.info(f"Notas de garantia atualizadas para equipamento {target_id}")
                except Exception as e:
                    db_error.append(e)
                finally:
                    db_completed.set()
            
            thread = threading.Thread(target=db_worker, daemon=True)
            thread.start()
            thread.join(timeout=5)  # Timeout de 5 segundos para operação de banco
            
            if thread.is_alive():
                logger.warning("Timeout ao salvar garantia no banco")
            
        except Exception as e:
            logger.error(f"Erro ao salvar garantia: {e}")

    def import_laudos_from_docx(self):
        if not self.permission_manager.require_permission('can_register', 'importar laudos'):
            return

        file_paths = filedialog.askopenfilenames(
            title="Selecionar arquivos de laudo (.docx)",
            filetypes=[("Documentos Word", "*.docx"), ("Todos os arquivos", "*.*")]
        )
        if not file_paths:
            return

        default_location = simpledialog.askstring(
            "Local de descarte",
            "Digite o local de descarte para TODOS os equipamentos (caso não esteja especificado no laudo):"
        )
        if default_location is None:
            return
        default_location = default_location.strip()
        if not default_location:
            messagebox.showwarning("Aviso", "Local de descarte não informado. A importação será cancelada.")
            return

        progress_win = tk.Toplevel(self.root)
        progress_win.title("Importando laudos")
        progress_win.geometry("400x150")
        progress_win.transient(self.root)
        progress_win.grab_set()
        ttk.Label(progress_win, text="Processando laudos...").pack(pady=10)
        progress_bar = ttk.Progressbar(progress_win, mode='indeterminate')
        progress_bar.pack(padx=10, pady=5, fill='x')
        progress_bar.start(10)
        status_label = ttk.Label(progress_win, text="")
        status_label.pack(pady=5)
        progress_win.update()

        results = {'sucesso': 0, 'falha': 0, 'ignorados': 0, 'detalhes': []}

        def process():
            for idx, file_path in enumerate(file_paths):
                try:
                    self.root.after(0, status_label.config,
                                    text=f"Processando {Path(file_path).name} ({idx + 1}/{len(file_paths)})")
                    data, imagens_temp = self.parse_laudo_docx(file_path)

                    if not data.get('type') or not (data.get('patrimony') or data.get('serial')):
                        results['ignorados'] += 1
                        results['detalhes'].append(f"{Path(file_path).name}: dados insuficientes (ignorado)")
                        continue

                    with self.db_lock:
                        if data.get('patrimony'):
                            self.cursor.execute(
                                "SELECT id FROM equipments WHERE patrimony = ? AND patrimony != ''",
                                (data['patrimony'],))
                            dup = self.cursor.fetchone()
                        elif data.get('serial'):
                            self.cursor.execute(
                                "SELECT id FROM equipments WHERE serial = ? AND serial != ''",
                                (data['serial'],))
                            dup = self.cursor.fetchone()
                        else:
                            dup = None

                    if dup:
                        q_dup = queue.Queue()

                        def ask_dup():
                            ans = messagebox.askyesnocancel(
                                "Duplicata",
                                f"Equipamento com patrimônio/serial já existe.\n"
                                f"Arquivo: {Path(file_path).name}\n\n"
                                "Deseja substituir? (Sim = substituir, Não = ignorar, Cancelar = parar)"
                            )
                            q_dup.put(ans)

                        self.root.after(0, ask_dup)
                        resp = q_dup.get()
                        if resp is None:
                            break
                        elif not resp:
                            results['ignorados'] += 1
                            results['detalhes'].append(f"{Path(file_path).name}: duplicado (ignorado)")
                            continue
                        else:
                            with self.db_lock:
                                self.cursor.execute("DELETE FROM equipments WHERE id = ?", (dup[0],))
                                self.connection.commit()

                    if not data.get('location'):
                        data['location'] = default_location
                    if not data.get('technician'):
                        data['technician'] = self.technician_name

                    photo_paths = []
                    if imagens_temp:
                        identifier = data['patrimony'] or data[
                            'serial'] or f"IMP_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                        photo_dir = Path(self.get_photo_directory(data['type'], identifier))
                        photo_dir.mkdir(parents=True, exist_ok=True)
                        for i, img_path in enumerate(imagens_temp):
                            if Path(img_path).exists():
                                ext = Path(img_path).suffix
                                dest = photo_dir / f"foto_{i + 1}{ext}"
                                shutil.copy2(img_path, dest)
                                photo_paths.append(str(dest))

                    with self.db_lock:
                        self.cursor.execute("""
                            INSERT INTO equipments
                            (type, brand, model, patrimony, serial, reused, ticket,
                             assessment, photos, notes, notes_visible, location, created_by, status)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (
                            data.get('type', ''),
                            data.get('brand', ''),
                            data.get('model', ''),
                            data.get('patrimony', ''),
                            data.get('serial', 'ND'),
                            data.get('reused', False),
                            data.get('ticket', ''),
                            data.get('assessment', ''),
                            ';'.join(photo_paths),
                            data.get('notes', ''),
                            data.get('notes_visible', False),
                            data['location'],
                            data['technician'],
                            'Descartado'
                        ))
                        self.connection.commit()
                        equip_id = self.cursor.lastrowid
                        self.audit_logger.log("IMPORTACAO_LAUDO", f"Importado de {Path(file_path).name}", equip_id)

                    results['sucesso'] += 1
                    results['detalhes'].append(f"{Path(file_path).name}: importado com sucesso")

                except Exception as e:
                    logger.error(f"Erro ao importar laudo {file_path}: {e}", exc_info=True)
                    results['falha'] += 1
                    results['detalhes'].append(f"{Path(file_path).name}: erro - {str(e)}")

            self.root.after(0, progress_win.destroy)
            self.root.after(0, lambda: self._show_import_results(results))
            self.root.after(0, self.load_equipments)
            self.root.after(0, self.mirror_manager.create_mirror)

        threading.Thread(target=process, daemon=True).start()

    def parse_laudo_docx(self, file_path: str) -> Tuple[Dict[str, Any], List[str]]:
        doc = Document(file_path)
        data = {
            'type': '',
            'brand': '',
            'model': '',
            'patrimony': '',
            'serial': '',
            'reused': False,
            'ticket': '',
            'assessment': '',
            'notes': '',
            'notes_visible': False,
            'location': '',
            'technician': ''
        }

        label_map = {
            'Equipamento:': 'type',
            'Marca:': 'brand',
            'Modelo:': 'model',
            'Patrimônio:': 'patrimony',
            'N/S:': 'serial',
            'Local:': 'location',
            'Chamado:': 'ticket',
            'Avaliação Técnica:': 'assessment',
            'Reaproveitado:': 'reused',
            'Técnico:': 'technician',
            'Notas:': 'notes'
        }

        for table in doc.tables:
            for row in table.rows:
                cells = row.cells
                for i, cell in enumerate(cells):
                    text = cell.text.strip()
                    if not text:
                        continue
                    matched = False
                    for label, key in label_map.items():
                        if label in text:
                            if ':' in text:
                                parts = text.split(':', 1)
                                if len(parts) > 1 and parts[1].strip():
                                    data[key] = parts[1].strip()
                                elif i + 1 < len(cells):
                                    data[key] = cells[i + 1].text.strip()
                            elif i + 1 < len(cells):
                                data[key] = cells[i + 1].text.strip()
                            matched = True
                            break
                    if matched:
                        break

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            for label, key in label_map.items():
                if label in text:
                    if ':' in text:
                        parts = text.split(':', 1)
                        if len(parts) > 1 and parts[1].strip():
                            data[key] = parts[1].strip()
                    break

        if isinstance(data['reused'], str):
            data['reused'] = data['reused'].lower() in ('sim', 's', 'true', '1', 'x')

        imagens_temp = self._extract_images_from_docx(doc, file_path)

        return data, imagens_temp

    def _extract_images_from_docx(self, doc: Document, doc_path: str) -> List[str]:
        import zipfile
        temp_dir = tempfile.mkdtemp(prefix="docx_images_")
        image_paths = []

        try:
            with zipfile.ZipFile(doc_path, 'r') as z:
                for file in z.namelist():
                    if file.startswith('word/media/') and file.lower().endswith(
                            ('.png', '.jpg', '.jpeg', '.gif', '.bmp')):
                        ext = Path(file).suffix
                        img_name = f"img_{len(image_paths) + 1}{ext}"
                        img_path = Path(temp_dir) / img_name
                        with open(img_path, 'wb') as f:
                            f.write(z.read(file))
                        image_paths.append(str(img_path))
        except (zipfile.BadZipFile, KeyError) as e:
            logger.warning(f"Erro ao extrair imagens do docx: {e}")

        return image_paths

    def _show_import_results(self, results: Dict):
        msg = f"Importação concluída!\n\n"
        msg += f"✅ Sucesso: {results['sucesso']}\n"
        msg += f"⚠️ Ignorados: {results['ignorados']}\n"
        msg += f"❌ Falhas: {results['falha']}\n\n"
        msg += "Detalhes:\n" + "\n".join(results['detalhes'][:20])
        if len(results['detalhes']) > 20:
            msg += f"\n... e mais {len(results['detalhes']) - 20}"

        messagebox.showinfo("Resultado da Importação", msg)



# ================= INTEGRAÇÃO SHAREPOINT / COMODATO =================
import hashlib
import io
from urllib.parse import urljoin, urlparse, unquote


class ComodatoSharePointService:
    BASE_URL = "https://hapvida.sharepoint.com/sites/ControledeAtivosHapvida/Documentos%20Compartilhados/Forms/AllItems.aspx?id=%2Fsites%2FControledeAtivosHapvida%2FDocumentos%20Compartilhados%2FAssinaturas&viewid=097c51be%2D44a0%2D41db%2D8be5%2D37ea50bcd9f7"
    DOMAIN = "hapvida.sharepoint.com"

    def __init__(self, app: "ModernEquipmentControlApp"):
        self.app = app
        self.root = app.root
        self.base_dir = Path(app.base_dir)
        self.cache_dir = self.base_dir / "CACHE_COMODATO"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.browser_profile_dir = self.base_dir / "SHAREPOINT_SESSION"
        self.browser_profile_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.cache_dir / "sharepoint_pdf_index.json"
        self._playwright = None
        self._context = None
        self._page = None
        self._session = None
        if REQUESTS_AVAILABLE and requests_lib is not None:
            try:
                self._session = requests_lib.Session()
            except Exception as e:
                logger.warning(f"Não foi possível inicializar sessão HTTP do SharePoint: {e}")
                self._session = None
        else:
            logger.warning("Biblioteca requests não instalada - download HTTP do SharePoint ficará indisponível")
        self._browser_lock = threading.RLock()
        self._index_lock = threading.RLock()

    def _log(self, message: str):
        logger.info(f"[SharePoint/Comodato] {message}")

    def ensure_cache_schema(self):
        try:
            with self.app.db_lock:
                cur = self.app.connection.cursor()
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS comodato_cache
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                     source_hash TEXT,
                     synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                     updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)
                """)
                cur.execute("CREATE INDEX IF NOT EXISTS idx_comodato_cache_patrimonio ON comodato_cache(patrimonio)")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_comodato_cache_numero_serie ON comodato_cache(numero_serie)")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_comodato_cache_cpf ON comodato_cache(cpf)")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_comodato_cache_rg ON comodato_cache(rg)")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_comodato_cache_chamado ON comodato_cache(chamado)")
                self.app.connection.commit()
        except Exception as e:
            logger.error(f"Erro ao garantir schema de comodato_cache: {e}", exc_info=True)

    def ensure_browser(self):
        with self._browser_lock:
            recreate = False
            try:
                if self._page is None or self._page.is_closed():
                    recreate = True
            except Exception:
                recreate = True

            if not recreate:
                return self._page

            self._show_login_instructions()
            try:
                if self._context is not None:
                    try:
                        self._context.close()
                    except Exception:
                        pass
                if self._playwright is not None:
                    try:
                        self._playwright.stop()
                    except Exception:
                        pass
            except Exception:
                pass

            self._playwright = sync_playwright().start()
            self._context = self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.browser_profile_dir),
                headless=False,
                accept_downloads=True,
                viewport={"width": 1366, "height": 900},
                args=["--start-maximized"]
            )

            if self._context.pages:
                self._page = self._context.pages[0]
            else:
                self._page = self._context.new_page()

            self._page.goto(self.BASE_URL, wait_until="domcontentloaded", timeout=120000)
            self._page.wait_for_timeout(2500)
            messagebox.showinfo(
                "Login no SharePoint",
                "LOGIN NECESSÁRIO NO SHAREPOINT\n\n"
                "O navegador foi aberto no link do SharePoint.\n"
                "Faça login normalmente e depois clique em OK para o programa continuar."
            )
            self._refresh_requests_session_from_browser()
            self._log("LOGIN SOLICITADO / LOGIN CONFIRMADO")
            return self._page

    def _show_login_instructions(self):
        messagebox.showinfo(
            "Login no SharePoint",
            "LOGIN NECESSÁRIO NO SHAREPOINT\n\n"
            "O navegador será aberto.\n"
            "Faça login normalmente e depois clique em OK para continuar."
        )

    def _refresh_requests_session_from_browser(self):
        try:
            if not REQUESTS_AVAILABLE or requests_lib is None:
                logger.warning("requests não instalado - não foi possível criar sessão HTTP do SharePoint")
                self._session = None
                return
            self._session = requests_lib.Session()
            page = self.ensure_browser()
            cookies = page.context.cookies()
            for cookie in cookies:
                try:
                    self._session.cookies.set(cookie.get("name"), cookie.get("value"), domain=cookie.get("domain"), path=cookie.get("path", "/"))
                except Exception:
                    continue
        except Exception as e:
            logger.warning(f"Não foi possível sincronizar cookies do SharePoint: {e}")

    def _load_index(self) -> Dict[str, Any]:
        with self._index_lock:
            if self.index_file.exists():
                try:
                    return json.loads(self.index_file.read_text(encoding="utf-8"))
                except Exception:
                    return {"pdf_urls": [], "updated_at": None}
            return {"pdf_urls": [], "updated_at": None}

    def _save_index(self, index_data: Dict[str, Any]):
        with self._index_lock:
            self.index_file.write_text(json.dumps(index_data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _normalize_sharepoint_url(self, href: str) -> str:
        if not href:
            return ""
        href = href.strip()
        if href.startswith("javascript:") or href.startswith("mailto:"):
            return ""
        if href.startswith("/"):
            href = urljoin("https://hapvida.sharepoint.com", href)
        if href.startswith("http://"):
            href = "https://" + href[7:]
        return href

    def _is_same_domain(self, url: str) -> bool:
        try:
            return self.DOMAIN in (urlparse(url).netloc or "")
        except Exception:
            return False

    def _looks_like_folder_url(self, url: str) -> bool:
        text = unquote(url).lower()
        return (
            self._is_same_domain(url)
            and "controledeativoshapvida" in text
            and (
                "allitems.aspx" in text
                or "forms/" in text
                or "/assinaturas" in text
                or "id=/sites/controledeativoshapvida/documentos compartilhados/assinaturas" in text
            )
            and ".pdf" not in text
        )

    def _extract_links_from_current_page(self, page) -> List[str]:
        try:
            hrefs = page.eval_on_selector_all(
                "a",
                "elements => elements.map(el => el.href || el.getAttribute('href') || '').filter(Boolean)"
            )
            return [self._normalize_sharepoint_url(h) for h in hrefs if self._normalize_sharepoint_url(h)]
        except Exception as e:
            logger.warning(f"Erro ao extrair links do SharePoint: {e}")
            return []

    def refresh_pdf_index(self, force: bool = False, max_pages: int = 80) -> List[str]:
        index_data = self._load_index()
        if not force and index_data.get("pdf_urls"):
            return index_data.get("pdf_urls", [])

        page = self.ensure_browser()
        queue_urls = [self.BASE_URL]
        visited = set()
        pdf_urls = set(index_data.get("pdf_urls", []))

        while queue_urls and len(visited) < max_pages:
            current = queue_urls.pop(0)
            if current in visited:
                continue
            visited.add(current)
            try:
                page.goto(current, wait_until="domcontentloaded", timeout=120000)
                page.wait_for_timeout(1500)
                links = self._extract_links_from_current_page(page)
                for link in links:
                    low = unquote(link).lower()
                    if ".pdf" in low:
                        pdf_urls.add(link)
                    elif self._looks_like_folder_url(link) and link not in visited and link not in queue_urls:
                        queue_urls.append(link)
            except Exception as e:
                logger.warning(f"Falha ao navegar no SharePoint ({current}): {e}")
                continue

        ordered = sorted(pdf_urls)
        self._save_index({
            "pdf_urls": ordered,
            "updated_at": datetime.now().isoformat()
        })
        self._log(f"Índice de PDFs atualizado: {len(ordered)} arquivo(s)")
        return ordered

    def _safe_filename_from_url(self, url: str) -> str:
        parsed = urlparse(url)
        name = Path(unquote(parsed.path)).name or "arquivo.pdf"
        name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
        return name

    def _download_pdf(self, pdf_url: str) -> Path:
        self._refresh_requests_session_from_browser()
        local_name = self._safe_filename_from_url(pdf_url)
        local_path = self.cache_dir / local_name
        if self._session is None:
            self._refresh_requests_session_from_browser()
        if self._session is None:
            raise RuntimeError("Sessão HTTP indisponível. Instale 'requests' para baixar PDFs do SharePoint.")
        response = self._session.get(pdf_url, timeout=120, stream=True)
        response.raise_for_status()
        with open(local_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
        return local_path

    def _extract_text_from_pdf(self, pdf_path: Path) -> str:
        text_parts: List[str] = []
        try:
            from pypdf import PdfReader  # type: ignore
            reader = PdfReader(str(pdf_path))
            for page in reader.pages:
                page_text = page.extract_text() or ""
                if page_text.strip():
                    text_parts.append(page_text)
        except Exception as e:
            logger.warning(f"Falha na extração textual simples do PDF {pdf_path.name}: {e}")

        text = "\n".join(text_parts).strip()
        if text:
            return text

        try:
            import fitz  # type: ignore
            from PIL import Image  # type: ignore
            import pytesseract  # type: ignore

            ocr_parts = []
            doc = fitz.open(str(pdf_path))
            for page in doc:
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                page_text = pytesseract.image_to_string(img, lang="eng") or ""
                if page_text.strip():
                    ocr_parts.append(page_text)
            text = "\n".join(ocr_parts).strip()
        except Exception as e:
            logger.warning(f"Falha no OCR do PDF {pdf_path.name}: {e}")
            text = ""
        return text

    def _clean_field(self, value: str) -> str:
        value = re.sub(r"\s+", " ", (value or "")).strip()
        value = value.strip("-:;,. ")
        return value

    def parse_comodato_fields(self, text: str) -> Dict[str, str]:
        normalized = (text or "").replace("\r", "\n")
        flat = re.sub(r"[ \t]+", " ", normalized)

        def first(*patterns: str) -> str:
            for pattern in patterns:
                m = re.search(pattern, flat, flags=re.IGNORECASE)
                if m:
                    return self._clean_field(m.group(1))
            return ""

        comodatario = ""
        rg = ""
        cpf = ""
        setor = ""

        bloco = re.search(
            r"COMODAT[ÁA]RIO\s*:?\s*(.*?)\s+portador do RG\s*([0-9.\-/]+)\s+inscrito no CPF\s*([0-9.\-/]+)\s+locad[oa]\s+na\s+(.*?)\s+no\s+Setor\s+(.*?)(?:\s+com\s+Matricula|\s+Considerando|$)",
            flat,
            flags=re.IGNORECASE
        )
        if bloco:
            comodatario = self._clean_field(bloco.group(1))
            rg = self._clean_field(bloco.group(2))
            cpf = self._clean_field(bloco.group(3))
            setor = self._clean_field(bloco.group(5))

        data = {
            "comodatario": comodatario or first(r"COMODAT[ÁA]RIO\s*:?\s*([^\n]+)"),
            "rg": rg or first(r"portador do RG\s*([0-9.\-/]+)"),
            "cpf": cpf or first(r"inscrito no CPF\s*([0-9.\-/]+)"),
            "setor": setor or first(r"no\s+Setor\s+([A-Z0-9À-ÿ _\-/]+?)(?:\s+com\s+Matricula|\s+Classe do Ativo|\s+Patrim[oô]nio|$)"),
            "classe_ativo": first(r"Classe do Ativo\s*:?\s*([A-Z0-9À-ÿ _\-/]+?)(?:\s+Marca\s*/\s*Modelo|\s+Patrim[oô]nio|\s+N[úu]mero de S[ée]rie|$)"),
            "patrimonio": first(r"Patrim[oô]nio\s*:?\s*([A-Z0-9.\-_/]+)"),
            "marca_modelo": first(r"Marca\s*/\s*Modelo\s*:?\s*([A-Z0-9À-ÿ _\-/.]+?)(?:\s+N[úu]mero de S[ée]rie|\s+Acess[oó]rios|\s+Chamado|$)"),
            "numero_serie": first(r"N[úu]mero de S[ée]rie\s*:?\s*([A-Z0-9.\-_/]+)"),
            "chamado": first(r"Chamado\s*:?\s*([A-Z0-9.\-_/]+)")
        }
        return data

    def _hash_file(self, path: Path) -> str:
        sha = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                sha.update(chunk)
        return sha.hexdigest()

    def upsert_cache_record(self, record: Dict[str, Any]):
        with self.app.db_lock:
            cur = self.app.connection.cursor()
            cur.execute(
                """
                SELECT id FROM comodato_cache
                WHERE patrimonio = ? OR numero_serie = ? OR cpf = ? OR rg = ? OR chamado = ?
                ORDER BY updated_at DESC LIMIT 1
                """,
                (
                    record.get("patrimonio", ""),
                    record.get("numero_serie", ""),
                    record.get("cpf", ""),
                    record.get("rg", ""),
                    record.get("chamado", "")
                )
            )
            row = cur.fetchone()
            values = (
                record.get("source_pdf_name", ""),
                record.get("source_pdf_url", ""),
                record.get("source_pdf_path", ""),
                record.get("comodatario", ""),
                record.get("rg", ""),
                record.get("cpf", ""),
                record.get("setor", ""),
                record.get("classe_ativo", ""),
                record.get("patrimonio", ""),
                record.get("marca_modelo", ""),
                record.get("numero_serie", ""),
                record.get("chamado", ""),
                record.get("raw_text", ""),
                record.get("source_hash", "")
            )
            if row:
                cur.execute(
                    """
                    UPDATE comodato_cache
                    SET source_pdf_name = ?, source_pdf_url = ?, source_pdf_path = ?,
                        comodatario = ?, rg = ?, cpf = ?, setor = ?, classe_ativo = ?,
                        patrimonio = ?, marca_modelo = ?, numero_serie = ?, chamado = ?,
                        raw_text = ?, source_hash = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    values + (row[0],)
                )
            else:
                cur.execute(
                    """
                    INSERT INTO comodato_cache
                    (source_pdf_name, source_pdf_url, source_pdf_path,
                     comodatario, rg, cpf, setor, classe_ativo,
                     patrimonio, marca_modelo, numero_serie, chamado,
                     raw_text, source_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    values
                )
            self.app.connection.commit()
        self._log(f"CACHE ATUALIZADO: patrimônio={record.get('patrimonio', '')} série={record.get('numero_serie', '')}")

    def _row_to_dict(self, cur, row) -> Dict[str, Any]:
        columns = [d[0] for d in cur.description]
        return dict(zip(columns, row))

    def search_cache(self, termo: str) -> Optional[Dict[str, Any]]:
        termo = (termo or "").strip()
        if not termo:
            return None
        with self.app.db_lock:
            cur = self.app.connection.cursor()
            cur.execute(
                """
                SELECT * FROM comodato_cache
                WHERE patrimonio = ? OR numero_serie = ? OR cpf = ? OR rg = ? OR chamado = ?
                ORDER BY updated_at DESC LIMIT 1
                """,
                (termo, termo, termo, termo, termo)
            )
            row = cur.fetchone()
            if not row:
                return None
            return self._row_to_dict(cur, row)

    def search_cache_like(self, termo: str) -> List[Dict[str, Any]]:
        termo = (termo or "").strip()
        if not termo:
            return []
        like = f"%{termo}%"
        with self.app.db_lock:
            cur = self.app.connection.cursor()
            cur.execute(
                """
                SELECT * FROM comodato_cache
                WHERE patrimonio LIKE ? OR numero_serie LIKE ? OR cpf LIKE ? OR rg LIKE ?
                   OR chamado LIKE ? OR comodatario LIKE ? OR marca_modelo LIKE ?
                ORDER BY updated_at DESC, id DESC
                LIMIT 200
                """,
                (like, like, like, like, like, like, like)
            )
            rows = cur.fetchall()
            return [self._row_to_dict(cur, row) for row in rows]

    def _terms_match_record(self, terms: List[str], record: Dict[str, Any]) -> bool:
        haystack = " ".join(
            str(record.get(k, "")) for k in [
                "comodatario", "rg", "cpf", "setor", "classe_ativo",
                "patrimonio", "marca_modelo", "numero_serie", "chamado", "raw_text"
            ]
        ).upper()
        return any(term.upper() in haystack for term in terms if term)

    def search_remote(self, terms: List[str]) -> Optional[Dict[str, Any]]:
        terms = [t.strip() for t in terms if t and t.strip() and t.strip().upper() != "ND"]
        if not terms:
            return None
        pdf_urls = self.refresh_pdf_index(force=False)
        ordered_urls = sorted(
            pdf_urls,
            key=lambda u: sum(1 for t in terms if t.upper() in unquote(u).upper()),
            reverse=True
        )
        if not ordered_urls:
            ordered_urls = self.refresh_pdf_index(force=True)

        for pdf_url in ordered_urls:
            try:
                local_path = self._download_pdf(pdf_url)
                text = self._extract_text_from_pdf(local_path)
                if not text.strip():
                    continue
                parsed = self.parse_comodato_fields(text)
                record = {
                    "source_pdf_name": local_path.name,
                    "source_pdf_url": pdf_url,
                    "source_pdf_path": str(local_path),
                    **parsed,
                    "raw_text": text,
                    "source_hash": self._hash_file(local_path)
                }
                self.upsert_cache_record(record)
                if self._terms_match_record(terms, record):
                    self._log(f"ITEM ENCONTRADO no SharePoint: {local_path.name}")
                    return self.search_cache(record.get("patrimonio") or record.get("numero_serie") or terms[0]) or record
            except Exception as e:
                logger.warning(f"Falha ao processar PDF do SharePoint ({pdf_url}): {e}")
                continue
        self._log("ITEM NÃO ENCONTRADO no SharePoint")
        return None

    def search_local_then_remote(self, patrimony: str = "", serial: str = "", cpf: str = "", rg: str = "", chamado: str = "") -> Optional[Dict[str, Any]]:
        terms = [patrimony, serial, cpf, rg, chamado]
        for term in terms:
            found = self.search_cache(term)
            if found:
                return found
        return self.search_remote(terms)

    def close(self):
        with self._browser_lock:
            try:
                if self._context is not None:
                    self._context.close()
            except Exception:
                pass
            try:
                if self._playwright is not None:
                    self._playwright.stop()
            except Exception:
                pass
            self._context = None
            self._page = None
            self._playwright = None


_ORIGINAL_APP_INIT = ModernEquipmentControlApp.__init__
_ORIGINAL_SETUP_DATABASE = ModernEquipmentControlApp.setup_database
_ORIGINAL_CREATE_NOTEBOOK = ModernEquipmentControlApp.create_notebook
_ORIGINAL_SETUP_TABS = ModernEquipmentControlApp.setup_tabs
_ORIGINAL_SAVE_EQUIPMENT = ModernEquipmentControlApp.save_equipment
_ORIGINAL_CREATE_BACKUP = ModernEquipmentControlApp.create_backup
_ORIGINAL_ON_CLOSING = ModernEquipmentControlApp.on_closing


def _comodato_safe_get_service(self: "ModernEquipmentControlApp") -> ComodatoSharePointService:
    if not hasattr(self, "comodato_service") or self.comodato_service is None:
        self.comodato_service = ComodatoSharePointService(self)
        self.comodato_service.ensure_cache_schema()
    return self.comodato_service


def _patched_setup_database(self):
    _ORIGINAL_SETUP_DATABASE(self)
    try:
        service = _comodato_safe_get_service(self)
        service.ensure_cache_schema()
    except Exception as e:
        logger.error(f"Erro ao configurar banco para comodato: {e}", exc_info=True)


def _patched_create_notebook(self):
    _ORIGINAL_CREATE_NOTEBOOK(self)
    self.comodato_frame = ttk.Frame(self.notebook, style='Modern.TFrame')
    self.comodato_search_frame = ttk.Frame(self.notebook, style='Modern.TFrame')
    self.notebook.add(self.comodato_frame, text='📄 Dados de Comodato')
    self.notebook.add(self.comodato_search_frame, text='🔎 Pesquisa de Comodato')


def _patched_setup_tabs(self):
    _ORIGINAL_SETUP_TABS(self)
    self.setup_comodato_tab()
    self.setup_comodato_search_tab()


def _patched_app_init(self, root):
    self.comodato_service = None
    _ORIGINAL_APP_INIT(self, root)
    try:
        self.comodato_service = ComodatoSharePointService(self)
        self.comodato_service.ensure_cache_schema()
        self.update_sharepoint_status_label("SharePoint: aguardando login")
    except Exception as e:
        logger.error(f"Erro ao iniciar serviço de comodato: {e}", exc_info=True)


def _patched_on_closing(self):
    try:
        if hasattr(self, 'comodato_service') and self.comodato_service:
            self.comodato_service.close()
    except Exception:
        pass
    _ORIGINAL_ON_CLOSING(self)


def _patched_save_equipment(self):
    _ORIGINAL_SAVE_EQUIPMENT(self)
    try:
        patrimony = self.patrimony_entry.get().strip()
        serial = self.serial_entry.get().strip()
        if not patrimony and not serial:
            return

        def worker():
            try:
                service = _comodato_safe_get_service(self)
                result = service.search_local_then_remote(patrimony=patrimony, serial=serial)
                if result:
                    self.root.after(0, lambda: self.display_comodato_data(result))
                    self.root.after(0, lambda: self.update_sharepoint_status_label("SharePoint: consulta concluída"))
                else:
                    self.root.after(0, self.show_item_not_found_message)
            except Exception as e:
                logger.error(f"Erro ao buscar comodato após salvar equipamento: {e}", exc_info=True)
                self.root.after(0, self.show_item_not_found_message)

        threading.Thread(target=worker, daemon=True).start()
    except Exception as e:
        logger.error(f"Erro ao iniciar busca de comodato no salvar: {e}", exc_info=True)


def _patched_create_backup(self):
    progress_win = tk.Toplevel(self.root)
    progress_win.title("Backup em andamento")
    progress_win.geometry("300x100")
    progress_win.transient(self.root)
    progress_win.grab_set()
    ttk.Label(progress_win, text="Gerando backup...").pack(pady=10)
    progress_bar = ttk.Progressbar(progress_win, mode='indeterminate')
    progress_bar.pack(padx=10, pady=5, fill='x')
    progress_bar.start(10)
    progress_win.update()

    def do_backup():
        try:
            backup_dir = Path(self.base_dir) / "BACKUP"
            backup_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_name = f"backup_completo_{timestamp}.zip"
            backup_path = backup_dir / backup_name

            with tempfile.TemporaryDirectory() as temp_dir:
                temp_path = Path(temp_dir)
                shutil.copy2(self.db_path, temp_path / "equipments.db")

                config_src = Path(self.base_dir) / "system_config.json"
                if config_src.exists():
                    shutil.copy2(config_src, temp_path / "system_config.json")

                important_dirs = [
                    "FOTOS", "LAUDOS", "RELATORIOS", "BIP", "ASSINATURAS",
                    "ETIQUETAS_AUTO", "CACHE_COMODATO", "SHAREPOINT_SESSION", "LOGS"
                ]
                for dir_name in important_dirs:
                    src_dir = Path(self.base_dir) / dir_name
                    if src_dir.exists():
                        dst_dir = temp_path / dir_name
                        shutil.copytree(src_dir, dst_dir, ignore_dangling_symlinks=True)

                metadata = {
                    "backup_date": datetime.now().isoformat(),
                    "version": "5.5-sharepoint-comodato",
                    "technician": self.technician_name,
                    "db_integrity": self._check_db_integrity(),
                    "file_count": sum(len(files) for _, _, files in os.walk(temp_path)),
                    "server_hostname": self.config.server_hostname,
                    "use_network_storage": self.config.use_network_storage,
                    "comodato_cache_enabled": True
                }
                with open(temp_path / "metadata.json", "w", encoding="utf-8") as f:
                    json.dump(metadata, f, indent=4, ensure_ascii=False)

                with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                    for root, _, files in os.walk(temp_path):
                        for file in files:
                            file_path = Path(root) / file
                            arcname = str(file_path.relative_to(temp_path))
                            zf.write(file_path, arcname)

            self.root.after(0, lambda: messagebox.showinfo(
                "Backup Concluído",
                f"Backup criado com sucesso!\n\nArquivo: {backup_name}\nLocal: {backup_dir}\n"
                f"Tamanho: {backup_path.stat().st_size / 1024 / 1024:.1f} MB"
            ))
            logger.info(f"Backup completo criado: {backup_path}")
        except Exception as e:
            logger.error(f"Erro ao criar backup: {e}", exc_info=True)
            self.root.after(0, lambda: messagebox.showerror("Erro", f"Erro ao criar backup: {str(e)}"))
        finally:
            self.root.after(0, progress_win.destroy)

    threading.Thread(target=do_backup, daemon=True).start()


def _setup_comodato_fields(parent, title: str):
    wrapper = ttk.LabelFrame(parent, text=title, style='Modern.TLabelframe')
    wrapper.pack(fill='both', expand=True, padx=10, pady=10)
    fields_frame = ttk.Frame(wrapper, style='Modern.TFrame')
    fields_frame.pack(fill='both', expand=True, padx=10, pady=10)
    field_names = [
        ("comodatario", "COMODATÁRIO"),
        ("rg", "PORTADOR DO RG"),
        ("cpf", "INSCRITO NO CPF"),
        ("setor", "SETOR"),
        ("classe_ativo", "CLASSE DO ATIVO"),
        ("patrimonio", "PATRIMÔNIO"),
        ("marca_modelo", "MARCA / MODELO"),
        ("numero_serie", "NÚMERO DE SÉRIE"),
        ("chamado", "CHAMADO"),
        ("source_pdf_name", "PDF DE ORIGEM"),
        ("updated_at", "ÚLTIMA ATUALIZAÇÃO"),
    ]
    vars_map = {}
    for idx, (key, label) in enumerate(field_names):
        ttk.Label(fields_frame, text=f"{label}:", font=('Arial', 10, 'bold')).grid(row=idx, column=0, sticky='ne', padx=6, pady=6)
        var = tk.StringVar(value="-")
        vars_map[key] = var
        ttk.Label(fields_frame, textvariable=var, font=('Arial', 10), wraplength=760, justify='left').grid(row=idx, column=1, sticky='nw', padx=6, pady=6)
    fields_frame.columnconfigure(1, weight=1)
    return wrapper, vars_map


def _setup_comodato_tab(self):
    main = ttk.Frame(self.comodato_frame, style='Modern.TFrame')
    main.pack(fill='both', expand=True)

    top = ttk.Frame(main, style='Modern.TFrame')
    top.pack(fill='x', padx=10, pady=(10, 0))
    self.sharepoint_status_var = tk.StringVar(value="SharePoint: aguardando login")
    ttk.Label(top, textvariable=self.sharepoint_status_var, font=('Arial', 10, 'bold')).pack(side='left')
    ttk.Button(top, text="Login SharePoint", command=self.ensure_sharepoint_login).pack(side='right', padx=5)
    ttk.Button(top, text="Limpar", command=self.clear_comodato_display).pack(side='right', padx=5)

    _, self.comodato_vars = _setup_comodato_fields(main, "Dados capturados automaticamente")


def _setup_comodato_search_tab(self):
    main = ttk.Frame(self.comodato_search_frame, style='Modern.TFrame')
    main.pack(fill='both', expand=True, padx=10, pady=10)

    search_box = ttk.LabelFrame(main, text="Pesquisar no banco interno e SharePoint", style='Modern.TLabelframe')
    search_box.pack(fill='x', pady=(0, 10))
    row = ttk.Frame(search_box, style='Modern.TFrame')
    row.pack(fill='x', padx=10, pady=10)

    ttk.Label(row, text="Pesquisa (patrimônio / série / CPF / RG / chamado):").pack(side='left', padx=(0, 5))
    self.comodato_search_var = tk.StringVar()
    entry = ttk.Entry(row, textvariable=self.comodato_search_var, width=50)
    entry.pack(side='left', fill='x', expand=True, padx=5)
    entry.bind('<Return>', lambda e: self.search_comodato())
    ttk.Button(row, text="Pesquisar", command=self.search_comodato).pack(side='left', padx=5)
    ttk.Button(row, text="Forçar busca no SharePoint", command=lambda: self.search_comodato(force_remote=True)).pack(side='left', padx=5)

    results_box = ttk.LabelFrame(main, text="Resultados", style='Modern.TLabelframe')
    results_box.pack(fill='both', expand=True)

    cols = ('patrimonio', 'numero_serie', 'cpf', 'rg', 'comodatario', 'chamado')
    self.comodato_tree = ttk.Treeview(results_box, columns=cols, show='headings', height=10)
    headers = {
        'patrimonio': 'Patrimônio',
        'numero_serie': 'Número de Série',
        'cpf': 'CPF',
        'rg': 'RG',
        'comodatario': 'Comodatário',
        'chamado': 'Chamado'
    }
    widths = {'patrimonio': 110, 'numero_serie': 130, 'cpf': 120, 'rg': 120, 'comodatario': 260, 'chamado': 130}
    for col in cols:
        self.comodato_tree.heading(col, text=headers[col])
        self.comodato_tree.column(col, width=widths[col], anchor='w')
    self.comodato_tree.pack(fill='both', expand=True, padx=8, pady=8)
    self.comodato_tree.bind('<<TreeviewSelect>>', self.on_comodato_tree_select)

    _, self.comodato_search_vars = _setup_comodato_fields(main, "Detalhes do resultado selecionado")


def _update_sharepoint_status_label(self, text: str):
    if hasattr(self, 'sharepoint_status_var'):
        self.sharepoint_status_var.set(text)


def _clear_comodato_display(self):
    for vars_map_name in ['comodato_vars', 'comodato_search_vars']:
        vars_map = getattr(self, vars_map_name, None)
        if vars_map:
            for var in vars_map.values():
                var.set('-')


def _display_comodato_data(self, data: Optional[Dict[str, Any]]):
    if not data:
        self.clear_comodato_display()
        return
    for vars_map_name in ['comodato_vars', 'comodato_search_vars']:
        vars_map = getattr(self, vars_map_name, None)
        if vars_map:
            for key, var in vars_map.items():
                var.set(str(data.get(key, '-') or '-'))


def _show_item_not_found_message(self):
    self.update_sharepoint_status_label("SharePoint: item não encontrado")
    messagebox.showinfo("Informação", "ITEM NÃO ENCONTRADO - PROCURE O ATIVOS")


def _ensure_sharepoint_login(self):
    try:
        self.update_sharepoint_status_label("SharePoint: aguardando login do usuário")
        service = _comodato_safe_get_service(self)
        service.ensure_browser()
        self.update_sharepoint_status_label("SharePoint: conectado")
    except Exception as e:
        logger.error(f"Erro ao iniciar login do SharePoint: {e}", exc_info=True)
        messagebox.showerror("Erro", f"Não foi possível abrir o SharePoint:\n{str(e)}")


def _populate_comodato_tree(self, rows: List[Dict[str, Any]]):
    if not hasattr(self, 'comodato_tree'):
        return
    for item in self.comodato_tree.get_children():
        self.comodato_tree.delete(item)
    self._comodato_tree_records = {}
    for idx, row in enumerate(rows):
        item_id = f"comodato_{idx}"
        self._comodato_tree_records[item_id] = row
        self.comodato_tree.insert(
            '', 'end', iid=item_id,
            values=(
                row.get('patrimonio', ''), row.get('numero_serie', ''), row.get('cpf', ''),
                row.get('rg', ''), row.get('comodatario', ''), row.get('chamado', '')
            )
        )


def _search_comodato(self, force_remote: bool = False):
    term = self.comodato_search_var.get().strip() if hasattr(self, 'comodato_search_var') else ''
    if not term:
        messagebox.showwarning("Aviso", "Informe patrimônio, número de série, CPF, RG ou chamado.")
        return

    self.update_sharepoint_status_label("SharePoint: pesquisando...")

    def worker():
        try:
            service = _comodato_safe_get_service(self)
            rows = [] if force_remote else service.search_cache_like(term)
            if rows:
                self.root.after(0, lambda: self._populate_comodato_tree(rows))
                self.root.after(0, lambda: self.display_comodato_data(rows[0]))
                self.root.after(0, lambda: self.update_sharepoint_status_label("SharePoint: resultado encontrado no banco interno"))
                return
            result = service.search_local_then_remote(
                patrimony=term, serial=term, cpf=term, rg=term, chamado=term
            )
            if result:
                rows = service.search_cache_like(term) or [result]
                self.root.after(0, lambda: self._populate_comodato_tree(rows))
                self.root.after(0, lambda: self.display_comodato_data(result))
                self.root.after(0, lambda: self.update_sharepoint_status_label("SharePoint: resultado encontrado"))
            else:
                self.root.after(0, lambda: self._populate_comodato_tree([]))
                self.root.after(0, self.show_item_not_found_message)
        except Exception as e:
            logger.error(f"Erro na pesquisa de comodato: {e}", exc_info=True)
            self.root.after(0, self.show_item_not_found_message)

    threading.Thread(target=worker, daemon=True).start()


def _on_comodato_tree_select(self, event=None):
    selection = self.comodato_tree.selection() if hasattr(self, 'comodato_tree') else []
    if not selection:
        return
    item_id = selection[0]
    row = getattr(self, '_comodato_tree_records', {}).get(item_id)
    if row:
        self.display_comodato_data(row)


ModernEquipmentControlApp.__init__ = _patched_app_init
ModernEquipmentControlApp.setup_database = _patched_setup_database
ModernEquipmentControlApp.create_notebook = _patched_create_notebook
ModernEquipmentControlApp.setup_tabs = _patched_setup_tabs
ModernEquipmentControlApp.save_equipment = _patched_save_equipment
ModernEquipmentControlApp.create_backup = _patched_create_backup
ModernEquipmentControlApp.on_closing = _patched_on_closing
ModernEquipmentControlApp.setup_comodato_tab = _setup_comodato_tab
ModernEquipmentControlApp.setup_comodato_search_tab = _setup_comodato_search_tab
ModernEquipmentControlApp.update_sharepoint_status_label = _update_sharepoint_status_label
ModernEquipmentControlApp.clear_comodato_display = _clear_comodato_display
ModernEquipmentControlApp.display_comodato_data = _display_comodato_data
ModernEquipmentControlApp.show_item_not_found_message = _show_item_not_found_message
ModernEquipmentControlApp.ensure_sharepoint_login = _ensure_sharepoint_login
ModernEquipmentControlApp._populate_comodato_tree = _populate_comodato_tree
ModernEquipmentControlApp.search_comodato = _search_comodato
ModernEquipmentControlApp.on_comodato_tree_select = _on_comodato_tree_select


# =============== PONTO DE ENTRADA ===============
if __name__ == "__main__":
    try:
        root = tk.Tk()
        app = ModernEquipmentControlApp(root)
        app.run()
    except Exception as e:
        logger.critical(f"Erro fatal na inicialização: {e}", exc_info=True)
        messagebox.showerror("Erro Fatal",
                             f"Erro crítico ao iniciar a aplicação:\n{str(e)}\n\n"
                             "Consulte o arquivo de log para detalhes.")
        sys.exit(1)
