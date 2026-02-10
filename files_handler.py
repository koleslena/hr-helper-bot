import io
from docx import Document
import fitz  # PyMuPDF

def extract_text_from_docx(file_bytes: io.BytesIO) -> str:
    """
    Синхронная функция для чтения текста из docx.
    Библиотека python-docx работает синхронно.
    """
    doc = Document(file_bytes)
    full_text = []
    for para in doc.paragraphs:
        full_text.append(para.text)
    return "\n".join(full_text)

def extract_text_from_pdf(file_bytes: io.BytesIO) -> str:
    """Извлечение текста из PDF."""
    text = ""
    # Открываем документ прямо из потока байтов
    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        for page in doc:
            text += page.get_text()
    return text

def extract_text_from_txt(file_bytes: io.BytesIO) -> str:
    """Извлечение текста из TXT с поддержкой UTF-8."""
    return file_bytes.getvalue().decode("utf-8", errors="ignore")