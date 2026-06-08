"""File parsers for uploaded documents — docx, pdf, xlsx.

Returns a unified ParsedDocument with raw text and structured tables.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ParsedDocument:
    filename: str
    file_type: str  # 'docx' | 'pdf' | 'xlsx'
    full_text: str  # All extractable text, concatenated
    paragraphs: list[str] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)  # [table][row][cell]
    metadata: dict = field(default_factory=dict)


def parse_docx(filepath: str | Path) -> ParsedDocument:
    """Extract text and tables from a .docx file."""
    from docx import Document

    doc = Document(str(filepath))
    paragraphs = []
    tables = []

    for p in doc.paragraphs:
        text = p.text.strip()
        if text:
            paragraphs.append(text)

    for table in doc.tables:
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows.append(cells)
        if rows:
            tables.append(rows)

    full_text = "\n".join(paragraphs)
    return ParsedDocument(
        filename=Path(filepath).name,
        file_type="docx",
        full_text=full_text,
        paragraphs=paragraphs,
        tables=tables,
        metadata={"paragraph_count": len(paragraphs), "table_count": len(tables)},
    )


def parse_pdf(filepath: str | Path) -> ParsedDocument:
    """Extract text and tables from a .pdf file using PyMuPDF."""
    import fitz  # PyMuPDF

    doc = fitz.open(str(filepath))
    paragraphs = []
    tables = []

    for page in doc:
        # Extract text blocks
        text = page.get_text("text")
        for line in text.split("\n"):
            line = line.strip()
            if line:
                paragraphs.append(line)

        # Extract tables using PyMuPDF's table detection
        found_tables = page.find_tables()
        if found_tables:
            for ft in found_tables:
                rows = []
                for row in ft.extract():
                    cells = [str(cell).strip() if cell else "" for cell in row]
                    if any(cells):
                        rows.append(cells)
                if rows:
                    tables.append(rows)

    page_count = len(doc)
    doc.close()

    full_text = "\n".join(paragraphs)
    return ParsedDocument(
        filename=Path(filepath).name,
        file_type="pdf",
        full_text=full_text,
        paragraphs=paragraphs,
        tables=tables,
        metadata={"page_count": page_count, "paragraph_count": len(paragraphs), "table_count": len(tables)},
    )


def parse_xlsx(filepath: str | Path) -> ParsedDocument:
    """Extract text and tables from a .xlsx file."""
    from openpyxl import load_workbook

    wb = load_workbook(str(filepath), data_only=True)
    paragraphs = []
    tables = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        paragraphs.append(f"[Sheet: {sheet_name}]")

        # Extract as table
        rows = []
        for row in ws.iter_rows(values_only=True):
            cells = [str(cell).strip() if cell is not None else "" for cell in row]
            if any(cells):
                rows.append(cells)
                # Also add non-empty rows as paragraphs for AI parsing
                paragraphs.append(" | ".join(cells))
        if rows:
            tables.append(rows)

    wb.close()

    full_text = "\n".join(paragraphs)
    return ParsedDocument(
        filename=Path(filepath).name,
        file_type="xlsx",
        full_text=full_text,
        paragraphs=paragraphs,
        tables=tables,
        metadata={"sheet_count": len(wb.sheetnames), "row_count": sum(len(t) for t in tables)},
    )


def parse_xls(filepath: str | Path) -> ParsedDocument:
    """Extract text and tables from a .xls file (Excel 97-2003)."""
    import xlrd

    wb = xlrd.open_workbook(str(filepath))
    paragraphs = []
    tables = []

    for sheet_name in wb.sheet_names():
        ws = wb.sheet_by_name(sheet_name)
        paragraphs.append(f"[Sheet: {sheet_name}]")

        rows = []
        for row_idx in range(ws.nrows):
            cells = [str(ws.cell_value(row_idx, col_idx)).strip()
                     if ws.cell_type(row_idx, col_idx) != xlrd.XL_CELL_EMPTY else ""
                     for col_idx in range(ws.ncols)]
            if any(cells):
                rows.append(cells)
                paragraphs.append(" | ".join(cells))
        if rows:
            tables.append(rows)

    return ParsedDocument(
        filename=Path(filepath).name,
        file_type="xls",
        full_text="\n".join(paragraphs),
        paragraphs=paragraphs,
        tables=tables,
        metadata={"sheet_count": wb.nsheets, "row_count": sum(len(t) for t in tables)},
    )


def parse_file(filepath: str | Path) -> ParsedDocument:
    """Auto-detect file type and parse."""
    ext = Path(filepath).suffix.lower()
    parsers = {
        ".docx": parse_docx,
        ".pdf": parse_pdf,
        ".xlsx": parse_xlsx,
        ".xls": parse_xls,
    }
    if ext not in parsers:
        raise ValueError(f"Unsupported file type: {ext}. Supported: {', '.join(parsers.keys())}")
    return parsers[ext](filepath)
