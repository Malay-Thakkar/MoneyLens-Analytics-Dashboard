"""
core/transaction_parser.py — Orchestrator that routes PDFs/CSVs through:
  1. PDF extraction (pdf_parser.py) OR CSV parsing (csv_parser.py)
  2. Bank detection (bank_detector.py / csv format auto-detect)
  3. Bank-specific parsing (banks/)
  4. Auto-categorization (categorizer.py)
  5. Dedup & bulk insert (database.py)
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

import shutil

from banks import get_parser
from core.bank_detector import detect_bank_from_path
from core.categorizer import Categorizer
from core.config import UPLOADS_DIR
from core.csv_parser import CSVParser
from core.database import DatabaseManager, get_db
from core.logger import parsing_logger as log
from core.pdf_parser import PDFParser
from models.transaction import Transaction


@dataclass
class ParseResult:
    document_id: int
    bank_code: str
    transactions: List[Transaction] = field(default_factory=list)
    inserted: int = 0
    duplicates: int = 0
    errors: List[str] = field(default_factory=list)
    strategy: str = ""
    page_count: int = 0
    debug_info: List[dict] = field(default_factory=list)  # extracted table metadata

    @property
    def success(self) -> bool:
        return self.inserted > 0 or (not self.errors and self.inserted == 0)


class TransactionParser:
    """
    Full pipeline orchestrator.
    Thread-safe; creates its own DB connection per call.
    """

    def __init__(
        self,
        db: Optional[DatabaseManager] = None,
        categorizer: Optional[Categorizer] = None,
    ) -> None:
        self._db = db or get_db()
        self._pdf_parser = PDFParser()
        self._csv_parser = CSVParser()
        self._categorizer = categorizer or Categorizer(self._db)

    # ─── Public API ───────────────────────────────────────────────────────────

    def process_upload(
        self,
        file_bytes: bytes,
        filename: str,
        bank_code: str = "AUTO",
    ) -> ParseResult:
        """
        Process a single uploaded PDF.

        Steps:
          1. Compute file hash; reject duplicates.
          2. Store PDF to uploads directory.
          3. Extract tables from PDF.
          4. Detect bank if AUTO.
          5. Parse transactions via bank parser.
          6. Auto-categorize.
          7. Bulk insert (dedup by hash).

        Returns ParseResult with full status.
        """
        file_hash = hashlib.sha256(file_bytes).hexdigest()

        # ── Duplicate file check ──
        existing_doc = self._db.get_document_by_hash(file_hash)
        if existing_doc:
            log.warning("Duplicate file '%s' (hash=%s)", filename, file_hash[:8])
            return ParseResult(
                document_id=existing_doc["id"],
                bank_code=existing_doc["bank_code"],
                errors=[f"File already imported (uploaded on {existing_doc['created_at'][:10]})"],
                duplicates=-1,  # signal: file-level duplicate
            )

        # ── Store PDF ──
        dest_path = UPLOADS_DIR / filename
        # Avoid filename collisions
        counter = 1
        while dest_path.exists():
            stem = Path(filename).stem
            suffix = Path(filename).suffix
            dest_path = UPLOADS_DIR / f"{stem}_{counter}{suffix}"
            counter += 1

        dest_path.write_bytes(file_bytes)

        # ── Determine bank ──
        effective_bank = bank_code
        if bank_code in ("AUTO", "OTHER", ""):
            # Extract text first for detection
            extraction = self._pdf_parser.extract(dest_path)
            detected = detect_bank_from_path(dest_path, extraction.raw_text)
            effective_bank = detected or "OTHER"
            log.info("Auto-detected bank: %s for '%s'", effective_bank, filename)
        else:
            extraction = self._pdf_parser.extract(dest_path)

        # ── Register document ──
        doc_id = self._db.create_document(
            filename=filename,
            original_path=str(dest_path),
            bank_code=effective_bank,
            file_hash=file_hash,
        )
        self._db.update_document_status(doc_id, "processing", page_count=extraction.page_count)

        result = ParseResult(
            document_id=doc_id,
            bank_code=effective_bank,
            strategy=extraction.strategy,
            page_count=extraction.page_count,
            debug_info=extraction.debug_info,
        )

        if not extraction.success:
            errs = extraction.errors or ["No tables found in PDF"]
            result.errors = errs
            self._db.update_document_status(
                doc_id, "failed", error_message=" | ".join(errs)
            )
            return result

        # ── Parse with bank parser ──
        parser = get_parser(effective_bank)
        transactions, parse_errors = parser.parse(extraction.tables, doc_id)
        result.errors.extend(parse_errors)

        if not transactions:
            # Build a helpful diagnostic message showing what columns were found
            col_summary = "; ".join(
                f"Table {i+1} (p{d.get('page','?')}): {d.get('normalised_columns', [])}"
                for i, d in enumerate(extraction.debug_info)
            ) or "(no tables extracted)"
            msg = (
                f"Parser extracted 0 transactions. "
                f"Bank parser ({effective_bank}) could not match its expected columns.\n"
                f"Columns found: {col_summary}"
            )
            result.errors.append(msg)
            log.error(msg)
            self._db.update_document_status(doc_id, "failed",
                error_message=msg[:500])  # DB field limit
            return result

        # ── Auto-categorize ──
        descriptions = [t.description for t in transactions]
        cat_ids = self._categorizer.auto_categorize_batch(descriptions)
        for txn, cat_id in zip(transactions, cat_ids):
            txn.category_id = cat_id

        # ── Determine date range ──
        dates = [t.date for t in transactions if t.date]
        date_from = str(min(dates)) if dates else None
        date_to = str(max(dates)) if dates else None

        # ── Bulk insert ──
        txn_dicts = [
            {
                "document_id":      t.document_id,
                "bank_code":        t.bank_code,
                "txn_hash":         t.txn_hash,
                "date":             str(t.date),
                "value_date":       str(t.value_date) if t.value_date else None,
                "description":      t.description,
                "cheque_number":    t.cheque_number,
                "withdrawal":       t.withdrawal,
                "deposit":          t.deposit,
                "balance":          t.balance,
                "reference":        t.reference,
                "transaction_type": t.transaction_type,
                "category_id":      t.category_id,
            }
            for t in transactions
        ]

        inserted, duplicates = self._db.insert_transactions_bulk(txn_dicts)
        result.transactions = transactions
        result.inserted = inserted
        result.duplicates = duplicates

        self._db.update_document_status(
            doc_id,
            "success",
            row_count=inserted,
            page_count=extraction.page_count,
            date_from=date_from,
            date_to=date_to,
        )

        log.info(
            "Document %d processed: %d inserted, %d duplicates, %d errors",
            doc_id,
            inserted,
            duplicates,
            len(parse_errors),
        )
        return result

    # ─── CSV upload ───────────────────────────────────────────────────────────

    def process_upload_csv(
        self,
        file_bytes: bytes,
        filename: str,
        bank_code: str = "AUTO",
    ) -> ParseResult:
        """
        Process a single uploaded CSV bank statement.

        Steps:
          1. Compute file hash; reject duplicate files.
          2. Store CSV to uploads directory.
          3. Auto-detect format and parse via CSVParser.
          4. Use detected bank_code if AUTO, else use provided.
          5. Pass extracted table through bank-specific BankParser
             (column mapping, row parsing).
          6. Auto-categorize.
          7. Bulk insert (dedup by hash).
        """
        file_hash = hashlib.sha256(file_bytes).hexdigest()

        # ── Duplicate file check ──
        existing_doc = self._db.get_document_by_hash(file_hash)
        if existing_doc:
            log.warning("Duplicate CSV '%s' (hash=%s)", filename, file_hash[:8])
            return ParseResult(
                document_id=existing_doc["id"],
                bank_code=existing_doc["bank_code"],
                errors=[f"File already imported (uploaded on {existing_doc['created_at'][:10]})"],
                duplicates=-1,
            )

        # ── Store CSV ──
        dest_path = UPLOADS_DIR / filename
        counter = 1
        while dest_path.exists():
            stem = Path(filename).stem
            suffix = Path(filename).suffix
            dest_path = UPLOADS_DIR / f"{stem}_{counter}{suffix}"
            counter += 1
        dest_path.write_bytes(file_bytes)

        # ── Parse CSV ──
        extraction = self._csv_parser.parse_bytes(file_bytes, filename)

        # ── Determine bank ──
        effective_bank = bank_code
        if bank_code in ("AUTO", "OTHER", ""):
            # CSVParser auto-detects the bank from header format
            effective_bank = extraction.bank_code or "OTHER"
            log.info("CSV auto-detected bank: %s for '%s'", effective_bank, filename)

        # ── Register document ──
        doc_id = self._db.create_document(
            filename=filename,
            original_path=str(dest_path),
            bank_code=effective_bank,
            file_hash=file_hash,
        )
        self._db.update_document_status(doc_id, "processing", page_count=1)

        result = ParseResult(
            document_id=doc_id,
            bank_code=effective_bank,
            strategy=f"csv:{extraction.format_name}" if extraction.format_name else "csv",
            page_count=1,
            debug_info=extraction.debug_info,
        )

        if not extraction.success:
            errs = extraction.errors or ["No valid data found in CSV"]
            result.errors = errs
            self._db.update_document_status(
                doc_id, "failed", error_message=" | ".join(errs)
            )
            return result

        # ── Parse with bank parser (maps canonical columns → Transaction) ──
        parser = get_parser(effective_bank)
        transactions, parse_errors = parser.parse(extraction.tables, doc_id)
        result.errors.extend(parse_errors)

        if not transactions:
            col_summary = "; ".join(
                f"Table {i+1}: {d.get('normalised_columns', [])}"
                for i, d in enumerate(extraction.debug_info)
            ) or "(no rows extracted)"
            msg = (
                f"CSV parser extracted 0 transactions. "
                f"Bank parser ({effective_bank}) could not match expected columns.\n"
                f"Columns found: {col_summary}"
            )
            result.errors.append(msg)
            log.error(msg)
            self._db.update_document_status(doc_id, "failed", error_message=msg[:500])
            return result

        # ── Auto-categorize ──
        descriptions = [t.description for t in transactions]
        cat_ids = self._categorizer.auto_categorize_batch(descriptions)
        for txn, cat_id in zip(transactions, cat_ids):
            txn.category_id = cat_id

        # ── Date range ──
        dates = [t.date for t in transactions if t.date]
        date_from = str(min(dates)) if dates else None
        date_to   = str(max(dates)) if dates else None

        # ── Bulk insert ──
        txn_dicts = [
            {
                "document_id":      t.document_id,
                "bank_code":        t.bank_code,
                "txn_hash":         t.txn_hash,
                "date":             str(t.date),
                "value_date":       str(t.value_date) if t.value_date else None,
                "description":      t.description,
                "cheque_number":    t.cheque_number,
                "withdrawal":       t.withdrawal,
                "deposit":          t.deposit,
                "balance":          t.balance,
                "reference":        t.reference,
                "transaction_type": t.transaction_type,
                "category_id":      t.category_id,
            }
            for t in transactions
        ]

        inserted, duplicates = self._db.insert_transactions_bulk(txn_dicts)
        result.transactions = transactions
        result.inserted     = inserted
        result.duplicates   = duplicates

        self._db.update_document_status(
            doc_id,
            "success",
            row_count=inserted,
            page_count=1,
            date_from=date_from,
            date_to=date_to,
        )

        log.info(
            "CSV Document %d processed: %d inserted, %d duplicates, %d errors",
            doc_id, inserted, duplicates, len(parse_errors),
        )
        return result
