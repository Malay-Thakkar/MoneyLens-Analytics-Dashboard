"""
core/pdf_parser.py — Multi-strategy PDF table extraction.

Strategy order:
  1. pdfplumber  — best for text-based PDFs
  2. camelot     — best for bordered/lattice tables
  3. tabula-py   — fallback for complex layouts
  4. pymupdf     — raw text extraction as last resort
"""

from __future__ import annotations

import io
import re
import warnings
from pathlib import Path
from typing import List, Optional, Tuple

import pandas as pd
import pdfplumber
import fitz  # pymupdf

from core.logger import parsing_logger as log

warnings.filterwarnings("ignore")


def _normalize_col(col) -> str:
    """
    Normalise a column name:
      - cast to str
      - collapse ALL whitespace (newlines, tabs, multiple spaces) → single space
      - strip leading/trailing whitespace
      - uppercase
    This handles pdfplumber returning "Transaction\nDate" instead of "Transaction Date".
    """
    return re.sub(r"\s+", " ", str(col)).strip().upper()


class PDFExtractionResult:
    """Container for extracted tables and metadata."""

    def __init__(
        self,
        tables: List[pd.DataFrame],
        page_count: int,
        raw_text: str,
        strategy: str,
        errors: List[str],
        debug_info: Optional[List[dict]] = None,
    ) -> None:
        self.tables = tables
        self.page_count = page_count
        self.raw_text = raw_text
        self.strategy = strategy
        self.errors = errors
        # Debug info: list of {page, raw_columns, row_count} per extracted table
        self.debug_info: List[dict] = debug_info or []

    @property
    def success(self) -> bool:
        return bool(self.tables) and any(not t.empty for t in self.tables)


class PDFParser:
    """Extracts tabular data from bank statement PDFs."""

    def extract(self, pdf_path: Path) -> PDFExtractionResult:
        """
        Try each extraction strategy in order.
        Returns the first successful result.
        Always returns a result — never raises.
        """
        all_errors: List[str] = []
        raw_text = self._get_raw_text(pdf_path)
        page_count = self._get_page_count(pdf_path)

        strategy_fns = [
            self._extract_pdfplumber,
            self._extract_camelot,
            self._extract_tabula,
        ]

        for strategy_fn in strategy_fns:
            try:
                tables, strategy_name, debug_info = strategy_fn(pdf_path)
                if tables and any(not t.empty for t in tables):
                    log.info(
                        "PDF '%s': extracted %d table(s) via %s",
                        pdf_path.name,
                        len(tables),
                        strategy_name,
                    )
                    for d in debug_info:
                        log.debug("  Table debug: %s", d)
                    return PDFExtractionResult(
                        tables=tables,
                        page_count=page_count,
                        raw_text=raw_text,
                        strategy=strategy_name,
                        errors=all_errors,
                        debug_info=debug_info,
                    )
            except Exception as exc:
                msg = f"{strategy_fn.__name__}: {exc}"
                log.warning("Extraction failed — %s", msg)
                all_errors.append(msg)

        log.error("All extraction strategies failed for '%s'", pdf_path.name)
        return PDFExtractionResult(
            tables=[],
            page_count=page_count,
            raw_text=raw_text,
            strategy="none",
            errors=all_errors,
        )

    # ─── Strategy 1: pdfplumber ───────────────────────────────────────────────

    def _extract_pdfplumber(
        self, pdf_path: Path
    ) -> Tuple[List[pd.DataFrame], str, List[dict]]:
        tables: List[pd.DataFrame] = []
        debug_info: List[dict] = []

        # Try multiple extraction flavours in priority order
        flavours = [
            # Bordered tables (most bank statements)
            {"vertical_strategy": "lines",   "horizontal_strategy": "lines",
             "snap_tolerance": 5,  "join_tolerance": 5,  "edge_min_length": 3},
            # Looser tolerance
            {"vertical_strategy": "lines",   "horizontal_strategy": "lines",
             "snap_tolerance": 10, "join_tolerance": 10, "edge_min_length": 3},
            # Text-based (some digital PDFs)
            {"vertical_strategy": "text",    "horizontal_strategy": "text"},
            # Explicit vertical lines (some ICICI/BOB variants)
            {"vertical_strategy": "explicit", "horizontal_strategy": "lines",
             "explicit_vertical_lines": [], "snap_tolerance": 5},
        ]

        with pdfplumber.open(str(pdf_path)) as pdf:
            for page_num, page in enumerate(pdf.pages):
                for flavour in flavours:
                    try:
                        # Skip explicit strategy if no lines detected
                        if flavour.get("vertical_strategy") == "explicit":
                            # Fall back to text strategy instead
                            flavour = {"vertical_strategy": "text", "horizontal_strategy": "lines"}

                        raw = page.extract_table(flavour)
                        if not raw or len(raw) < 2:
                            continue

                        df = self._raw_to_dataframe(raw, page_num)
                        if df is not None and not df.empty:
                            debug_info.append({
                                "page": page_num + 1,
                                "raw_columns": list(raw[0]),
                                "normalised_columns": list(df.columns),
                                "row_count": len(df),
                                "strategy": str(flavour),
                            })
                            tables.append(df)
                            break  # found a good table for this page, next page
                    except Exception as exc:
                        log.debug("pdfplumber page %d flavour error: %s", page_num, exc)

        # If nothing found, try extract_tables (plural) which finds all tables per page
        if not tables:
            with pdfplumber.open(str(pdf_path)) as pdf:
                for page_num, page in enumerate(pdf.pages):
                    try:
                        all_raw = page.extract_tables()
                        for raw in (all_raw or []):
                            if not raw or len(raw) < 2:
                                continue
                            df = self._raw_to_dataframe(raw, page_num)
                            if df is not None and not df.empty:
                                debug_info.append({
                                    "page": page_num + 1,
                                    "raw_columns": list(raw[0]),
                                    "normalised_columns": list(df.columns),
                                    "row_count": len(df),
                                    "strategy": "extract_tables",
                                })
                                tables.append(df)
                    except Exception as exc:
                        log.debug("pdfplumber extract_tables page %d error: %s", page_num, exc)

        return tables, "pdfplumber", debug_info

    def _raw_to_dataframe(self, raw: list, page_num: int) -> Optional[pd.DataFrame]:
        """
        Convert a pdfplumber raw table (list of lists) to a cleaned DataFrame.

        Tries row 0 as header first.
        If column mapping would fail, scans rows 0-5 to find the actual header row
        (the one that contains date-like keywords).
        """
        if not raw or len(raw) < 2:
            return None

        # --- Try each of the first few rows as the potential header ---
        DATE_KEYWORDS = {
            "DATE", "TXN DATE", "TRANSACTION DATE", "TRANS DATE",
            "VALUE DATE", "POSTING DATE",
        }

        header_row_idx = 0  # default: first row
        for i in range(min(5, len(raw))):
            row_upper = {_normalize_col(c) for c in (raw[i] or []) if c}
            if row_upper & DATE_KEYWORDS:
                header_row_idx = i
                break

        header = raw[header_row_idx]
        data   = raw[header_row_idx + 1:]

        if not data:
            return None

        # Build normalised column names (deduplicate)
        norm_cols = []
        seen: dict = {}
        for col in header:
            norm = _normalize_col(col) if col else ""
            if not norm or norm in ("NONE", "NAN", ""):
                norm = f"col_{len(norm_cols)}"
            if norm in seen:
                seen[norm] += 1
                norm = f"{norm}_{seen[norm]}"
            else:
                seen[norm] = 0
            norm_cols.append(norm)

        try:
            df = pd.DataFrame(data, columns=norm_cols)
        except Exception as exc:
            log.debug("DataFrame creation error: %s", exc)
            return None

        return self._clean_dataframe(df)

    # ─── Strategy 2: camelot ──────────────────────────────────────────────────

    def _extract_camelot(
        self, pdf_path: Path
    ) -> Tuple[List[pd.DataFrame], str, List[dict]]:
        try:
            import camelot

            dfs: List[pd.DataFrame] = []
            debug_info: List[dict] = []

            for flavor in ["lattice", "stream"]:
                try:
                    tbls = camelot.read_pdf(str(pdf_path), pages="all", flavor=flavor)
                    for tbl in tbls:
                        df = self._clean_dataframe(tbl.df)
                        if not df.empty and len(df) > 1:
                            debug_info.append({
                                "flavor": flavor,
                                "raw_columns": list(tbl.df.columns),
                                "normalised_columns": list(df.columns),
                                "row_count": len(df),
                            })
                            dfs.append(df)
                except Exception as exc:
                    log.debug("camelot %s error: %s", flavor, exc)

            return dfs, "camelot", debug_info
        except ImportError:
            raise RuntimeError("camelot not installed")

    # ─── Strategy 3: tabula ───────────────────────────────────────────────────

    def _extract_tabula(
        self, pdf_path: Path
    ) -> Tuple[List[pd.DataFrame], str, List[dict]]:
        try:
            import tabula

            debug_info: List[dict] = []

            dfs = tabula.read_pdf(
                str(pdf_path), pages="all", multiple_tables=True,
                lattice=True, silent=True,
            )
            if not dfs:
                dfs = tabula.read_pdf(
                    str(pdf_path), pages="all", multiple_tables=True,
                    stream=True, silent=True,
                )

            cleaned = []
            for raw_df in (dfs or []):
                df = self._clean_dataframe(raw_df)
                if not df.empty:
                    debug_info.append({
                        "raw_columns": list(raw_df.columns),
                        "normalised_columns": list(df.columns),
                        "row_count": len(df),
                    })
                    cleaned.append(df)

            return cleaned, "tabula", debug_info
        except ImportError:
            raise RuntimeError("tabula not installed")

    # ─── Raw text extraction (always runs) ────────────────────────────────────

    def _get_raw_text(self, pdf_path: Path) -> str:
        try:
            doc = fitz.open(str(pdf_path))
            text = "\n".join(page.get_text() for page in doc)
            doc.close()
            return text
        except Exception as exc:
            log.debug("pymupdf text extraction failed: %s", exc)
            return ""

    def _get_page_count(self, pdf_path: Path) -> int:
        try:
            doc = fitz.open(str(pdf_path))
            n = doc.page_count
            doc.close()
            return n
        except Exception:
            return 0

    # ─── DataFrame cleaning ───────────────────────────────────────────────────

    def _clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize a DataFrame coming from any extractor:
          - Normalize ALL column names (newlines → space, then uppercase)
          - Drop fully empty rows/columns
          - Strip string cell whitespace
        """
        if df is None or df.empty:
            return pd.DataFrame()

        # Normalize column names — the critical step that fixes multi-line headers
        new_cols = []
        seen: dict = {}
        for col in df.columns:
            norm = _normalize_col(col)
            if norm in ("NONE", "NAN", ""):
                norm = f"col_{len(new_cols)}"
            if norm in seen:
                seen[norm] += 1
                norm = f"{norm}_{seen[norm]}"
            else:
                seen[norm] = 0
            new_cols.append(norm)
        df = df.copy()
        df.columns = new_cols

        # Drop fully empty rows/columns
        df = df.dropna(how="all")
        df = df.loc[:, ~df.isnull().all()]

        # Strip whitespace from string cells; replace sentinel strings
        for col in df.select_dtypes(include="object").columns:
            df[col] = (
                df[col]
                .astype(str)
                .str.replace(r"\s+", " ", regex=True)
                .str.strip()
                .replace({"None": None, "nan": None, "": None})
            )

        return df.reset_index(drop=True)

