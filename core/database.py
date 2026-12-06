"""
core/database.py — SQLite database manager.
Full CRUD for all tables. Thread-safe via WAL mode.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

from core.config import BASE_DIR, settings, SCHEMA_PATH
from core.logger import get_logger

log = get_logger("database")


class DatabaseManager:
    """Manages all SQLite interactions for the platform."""

    def __init__(self, db_path: str = settings.db_path) -> None:
        self._db_path = db_path
        self._init_db()

    # ─── Connection ────────────────────────────────────────────────────────────

    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        """Run schema.sql to create/migrate tables."""
        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        with self.get_connection() as conn:
            conn.executescript(schema)
        log.info("Database initialised at %s", self._db_path)

    def ensure_demo_data(self) -> None:
        """Populate an empty database from the synthetic public demo dataset."""
        row = self._fetchone("SELECT COUNT(*) AS count FROM transactions")
        if row and row["count"] == 0:
            self.reset_demo_data()

    def reset_demo_data(self) -> int:
        """Replace all transactions with the checked-in synthetic demo dataset."""
        seed_path = BASE_DIR / "data" / "demo_transactions.csv"
        seed_bytes = seed_path.read_bytes()
        with seed_path.open(encoding="utf-8", newline="") as seed_file:
            rows = list(csv.DictReader(seed_file))
        if not rows:
            raise ValueError(f"Demo dataset is empty: {seed_path}")

        categories = {
            row["name"]: row["id"]
            for row in self._fetchall("SELECT id, name FROM categories")
        }
        for row in rows:
            if row["category_name"] not in categories:
                raise ValueError(
                    f"Demo dataset references unknown category: {row['category_name']}"
                )

        bank_codes = {row["code"] for row in self._fetchall("SELECT code FROM banks")}
        for row in rows:
            if row["bank_code"] not in bank_codes:
                raise ValueError(f"Demo dataset references unknown bank: {row['bank_code']}")

        file_hash = hashlib.sha256(seed_bytes).hexdigest()
        dates = [row["date"] for row in rows]
        now = self._now()
        with self.get_connection() as conn:
            conn.execute("DELETE FROM transaction_tags")
            conn.execute("DELETE FROM transactions")
            conn.execute("DELETE FROM documents")
            conn.execute("DELETE FROM mappings")

            cursor = conn.execute(
                "INSERT INTO documents "
                "(filename,original_path,bank_code,file_hash,row_count,status,date_from,date_to,"
                "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    "demo_transactions.csv",
                    "data/demo_transactions.csv",
                    rows[0]["bank_code"],
                    file_hash,
                    len(rows),
                    "success",
                    min(dates),
                    max(dates),
                    now,
                    now,
                ),
            )
            document_id = cursor.lastrowid
            balances = {bank_code: 100_000.0 for bank_code in bank_codes}
            for index, row in enumerate(rows):
                withdrawal = float(row["withdrawal"])
                deposit = float(row["deposit"])
                bank_code = row["bank_code"]
                balances[bank_code] += deposit - withdrawal
                txn_hash = hashlib.sha256(
                    f"{document_id}:{index}:{row['date']}:{row['description']}".encode("utf-8")
                ).hexdigest()
                conn.execute(
                    "INSERT INTO transactions "
                    "(document_id,bank_code,txn_hash,date,description,withdrawal,deposit,balance,"
                    "transaction_type,category_id,notes,created_at,updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        document_id,
                        bank_code,
                        txn_hash,
                        row["date"],
                        row["description"],
                        withdrawal,
                        deposit,
                        balances[bank_code],
                        row["transaction_type"],
                        categories[row["category_name"]],
                        row.get("remark", ""),
                        now,
                        now,
                    ),
                )
        return len(rows)

    # ─── Generic helpers ───────────────────────────────────────────────────────

    def _now(self) -> str:
        return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    def _fetchall(self, sql: str, params: Tuple = ()) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            cur = conn.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]

    def _fetchone(self, sql: str, params: Tuple = ()) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            cur = conn.execute(sql, params)
            row = cur.fetchone()
            return dict(row) if row else None

    def _execute(self, sql: str, params: Tuple = ()) -> int:
        with self.get_connection() as conn:
            cur = conn.execute(sql, params)
            return cur.lastrowid or 0

    # ─── CATEGORIES ───────────────────────────────────────────────────────────

    def get_categories(self) -> List[Dict]:
        return self._fetchall("SELECT * FROM categories ORDER BY name")

    def get_category_by_id(self, cat_id: int) -> Optional[Dict]:
        return self._fetchone("SELECT * FROM categories WHERE id=?", (cat_id,))

    def get_category_by_name(self, name: str) -> Optional[Dict]:
        return self._fetchone("SELECT * FROM categories WHERE name=?", (name,))

    def create_category(self, name: str, color: str = "#6366F1", icon: str = "📌") -> int:
        now = self._now()
        return self._execute(
            "INSERT INTO categories (name,color,icon,created_at,updated_at) VALUES (?,?,?,?,?)",
            (name, color, icon, now, now),
        )

    def update_category(self, cat_id: int, **kwargs) -> None:
        allowed = {"name", "color", "icon", "parent_id"}
        fields = {k: v for k, v in kwargs.items() if k in allowed}
        if not fields:
            return
        fields["updated_at"] = self._now()
        set_clause = ", ".join(f"{k}=?" for k in fields)
        self._execute(
            f"UPDATE categories SET {set_clause} WHERE id=?",
            (*fields.values(), cat_id),
        )

    def delete_category(self, cat_id: int, fallback_id: int) -> None:
        """Delete a category; reassign its transactions to fallback."""
        now = self._now()
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE transactions SET category_id=?, updated_at=? WHERE category_id=?",
                (fallback_id, now, cat_id),
            )
            conn.execute(
                "UPDATE mappings SET category_id=?, updated_at=? WHERE category_id=?",
                (fallback_id, now, cat_id),
            )
            conn.execute(
                "UPDATE rules SET category_id=?, updated_at=? WHERE category_id=?",
                (fallback_id, now, cat_id),
            )
            conn.execute("DELETE FROM categories WHERE id=? AND is_system=0", (cat_id,))

    def merge_categories(self, source_id: int, target_id: int) -> None:
        """Move all transactions from source → target, then delete source."""
        self.delete_category(source_id, target_id)

    # ─── RULES ────────────────────────────────────────────────────────────────

    def get_rules(self, active_only: bool = True) -> List[Dict]:
        if active_only:
            return self._fetchall(
                "SELECT r.*, c.name as category_name FROM rules r "
                "JOIN categories c ON r.category_id=c.id "
                "WHERE r.is_active=1 ORDER BY r.priority ASC"
            )
        return self._fetchall(
            "SELECT r.*, c.name as category_name FROM rules r "
            "JOIN categories c ON r.category_id=c.id "
            "ORDER BY r.priority ASC"
        )

    def create_rule(self, name: str, match_type: str, pattern: str,
                    category_id: int, priority: int = 100) -> int:
        now = self._now()
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT id FROM rules "
                "WHERE lower(trim(name))=lower(trim(?)) "
                "AND lower(trim(match_type))=lower(trim(?)) "
                "AND upper(trim(pattern))=upper(trim(?)) AND category_id=?",
                (name, match_type, pattern, category_id),
            ).fetchone()
            if row:
                return int(row["id"])
            cursor = conn.execute(
                "INSERT INTO rules "
                "(name,match_type,pattern,category_id,priority,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (name, match_type, pattern.upper(), category_id, priority, now, now),
            )
        return int(cursor.lastrowid or 0)

    def update_rule(self, rule_id: int, **kwargs) -> None:
        allowed = {"name", "match_type", "pattern", "category_id", "priority", "is_active"}
        fields = {k: v for k, v in kwargs.items() if k in allowed}
        if not fields:
            return
        fields["updated_at"] = self._now()
        set_clause = ", ".join(f"{k}=?" for k in fields)
        self._execute(
            f"UPDATE rules SET {set_clause} WHERE id=?",
            (*fields.values(), rule_id),
        )

    def delete_rule(self, rule_id: int) -> None:
        self._execute("DELETE FROM rules WHERE id=?", (rule_id,))

    def increment_rule_hit(self, rule_id: int) -> None:
        self._execute(
            "UPDATE rules SET hit_count=hit_count+1, updated_at=? WHERE id=?",
            (self._now(), rule_id),
        )

    # ─── MAPPINGS ─────────────────────────────────────────────────────────────

    def get_mappings(self) -> List[Dict]:
        return self._fetchall("SELECT * FROM mappings ORDER BY merchant_key")

    def upsert_mapping(self, merchant_key: str, category_id: int,
                       confidence: float = 1.0, source: str = "manual") -> None:
        now = self._now()
        self._execute(
            "INSERT INTO mappings (merchant_key,category_id,confidence,source,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(merchant_key) DO UPDATE SET "
            "category_id=excluded.category_id, confidence=excluded.confidence, "
            "source=excluded.source, updated_at=excluded.updated_at",
            (merchant_key.upper(), category_id, confidence, source, now, now),
        )

    def get_mapping(self, merchant_key: str) -> Optional[Dict]:
        return self._fetchone(
            "SELECT * FROM mappings WHERE merchant_key=?", (merchant_key.upper(),)
        )

    # ─── DOCUMENTS ────────────────────────────────────────────────────────────

    def get_documents(self) -> List[Dict]:
        return self._fetchall(
            "SELECT d.*, b.name as bank_name FROM documents d "
            "JOIN banks b ON d.bank_code=b.code "
            "ORDER BY d.created_at DESC"
        )

    def get_document_by_hash(self, file_hash: str) -> Optional[Dict]:
        return self._fetchone("SELECT * FROM documents WHERE file_hash=?", (file_hash,))

    def create_document(self, filename: str, original_path: str, bank_code: str,
                        file_hash: str) -> int:
        now = self._now()
        return self._execute(
            "INSERT INTO documents (filename,original_path,bank_code,file_hash,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?)",
            (filename, original_path, bank_code, file_hash, now, now),
        )

    def update_document_status(self, doc_id: int, status: str, row_count: int = 0,
                               page_count: int = 0, date_from: Optional[str] = None,
                               date_to: Optional[str] = None,
                               error_message: Optional[str] = None) -> None:
        now = self._now()
        self._execute(
            "UPDATE documents SET status=?,row_count=?,page_count=?,date_from=?,date_to=?,"
            "error_message=?,updated_at=? WHERE id=?",
            (status, row_count, page_count, date_from, date_to, error_message, now, doc_id),
        )

    def delete_document(self, doc_id: int) -> None:
        self._execute("DELETE FROM documents WHERE id=?", (doc_id,))

    # ─── TRANSACTIONS ─────────────────────────────────────────────────────────

    def insert_transactions_bulk(self, transactions: List[Dict]) -> Tuple[int, int]:
        """Bulk insert; returns (inserted_count, duplicate_count)."""
        inserted = 0
        duplicates = 0
        now = self._now()

        with self.get_connection() as conn:
            for txn in transactions:
                try:
                    conn.execute(
                        """INSERT INTO transactions
                        (document_id, bank_code, txn_hash, date, value_date, description,
                         cheque_number, withdrawal, deposit, balance, reference,
                         transaction_type, category_id, created_at, updated_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(txn_hash, document_id) DO NOTHING""",
                        (
                            txn.get("document_id"),
                            txn.get("bank_code", "OTHER"),
                            txn.get("txn_hash", ""),
                            txn.get("date"),
                            txn.get("value_date"),
                            txn.get("description", ""),
                            txn.get("cheque_number"),
                            txn.get("withdrawal", 0.0),
                            txn.get("deposit", 0.0),
                            txn.get("balance"),
                            txn.get("reference"),
                            txn.get("transaction_type", "UNKNOWN"),
                            txn.get("category_id"),
                            now,
                            now,
                        ),
                    )
                    if conn.execute("SELECT changes()").fetchone()[0] > 0:
                        inserted += 1
                    else:
                        duplicates += 1
                except sqlite3.IntegrityError:
                    duplicates += 1

        return inserted, duplicates

    def get_transactions(
        self,
        bank_codes: Optional[List[str]] = None,
        category_ids: Optional[List[int]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        search_term: Optional[str] = None,
        txn_type: Optional[str] = None,
        min_amount: Optional[float] = None,
        max_amount: Optional[float] = None,
        limit: int = 10000,
        offset: int = 0,
    ) -> List[Dict]:
        conditions: List[str] = []
        params: List[Any] = []

        if bank_codes:
            placeholders = ",".join("?" * len(bank_codes))
            conditions.append(f"t.bank_code IN ({placeholders})")
            params.extend(bank_codes)
        if category_ids:
            placeholders = ",".join("?" * len(category_ids))
            conditions.append(f"t.category_id IN ({placeholders})")
            params.extend(category_ids)
        if date_from:
            conditions.append("t.date >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("t.date <= ?")
            params.append(date_to)
        if search_term:
            conditions.append(
                "(UPPER(t.description) LIKE ? OR UPPER(t.reference) LIKE ? "
                "OR UPPER(t.cheque_number) LIKE ? OR UPPER(c.name) LIKE ?)"
            )
            term = f"%{search_term.upper()}%"
            params.extend([term, term, term, term])
        if txn_type:
            conditions.append("t.transaction_type = ?")
            params.append(txn_type)
        if min_amount is not None:
            conditions.append("(t.withdrawal >= ? OR t.deposit >= ?)")
            params.extend([min_amount, min_amount])
        if max_amount is not None:
            conditions.append("(t.withdrawal <= ? OR t.deposit <= ?)")
            params.extend([max_amount, max_amount])

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

        sql = f"""
            SELECT
                t.*,
                c.name  AS category_name,
                c.color AS category_color,
                c.icon  AS category_icon,
                b.name  AS bank_name
            FROM transactions t
            LEFT JOIN categories c ON t.category_id = c.id
            LEFT JOIN banks      b ON t.bank_code   = b.code
            {where_clause}
            ORDER BY t.date DESC, t.id DESC
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])
        return self._fetchall(sql, tuple(params))

    def count_transactions(
        self,
        bank_codes: Optional[List[str]] = None,
        category_ids: Optional[List[int]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        search_term: Optional[str] = None,
    ) -> int:
        conditions: List[str] = []
        params: List[Any] = []
        if bank_codes:
            placeholders = ",".join("?" * len(bank_codes))
            conditions.append(f"t.bank_code IN ({placeholders})")
            params.extend(bank_codes)
        if category_ids:
            placeholders = ",".join("?" * len(category_ids))
            conditions.append(f"t.category_id IN ({placeholders})")
            params.extend(category_ids)
        if date_from:
            conditions.append("t.date >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("t.date <= ?")
            params.append(date_to)
        if search_term:
            conditions.append("(UPPER(t.description) LIKE ? OR UPPER(t.reference) LIKE ?)")
            term = f"%{search_term.upper()}%"
            params.extend([term, term])

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
        sql = f"""
            SELECT COUNT(*) FROM transactions t
            LEFT JOIN categories c ON t.category_id=c.id
            {where_clause}
        """
        row = self._fetchone(sql, tuple(params))
        return list(row.values())[0] if row else 0

    def update_transaction_category(self, txn_id: int, category_id: int) -> None:
        self._execute(
            "UPDATE transactions SET category_id=?, updated_at=? WHERE id=?",
            (category_id, self._now(), txn_id),
        )

    def bulk_update_category_by_description(
        self,
        keyword: str,
        category_id: int,
        match_type: str = "contains",
    ) -> int:
        """Update all transactions whose description matches a text keyword."""
        term = (keyword or "").strip()
        if not term:
            return 0

        normalized = term.upper()
        if match_type == "startswith":
            pattern = f"{normalized}%"
        elif match_type == "endswith":
            pattern = f"%{normalized}"
        elif match_type == "exact":
            pattern = normalized
        else:
            pattern = f"%{normalized}%"

        if match_type == "exact":
            rows = self._fetchall(
                "SELECT id FROM transactions WHERE UPPER(description) = ? ORDER BY id",
                (pattern,),
            )
        else:
            rows = self._fetchall(
                "SELECT id FROM transactions WHERE UPPER(description) LIKE ? ORDER BY id",
                (pattern,),
            )

        txn_ids = [row["id"] for row in rows]
        if not txn_ids:
            return 0

        self.bulk_update_category(txn_ids, category_id)
        return len(txn_ids)

    def update_transaction_notes(self, txn_id: int, notes: str) -> None:
        self._execute(
            "UPDATE transactions SET notes=?, updated_at=? WHERE id=?",
            (notes, self._now(), txn_id),
        )

    def bulk_update_category(self, txn_ids: List[int], category_id: int) -> None:
        now = self._now()
        with self.get_connection() as conn:
            for txn_id in txn_ids:
                conn.execute(
                    "UPDATE transactions SET category_id=?, updated_at=? WHERE id=?",
                    (category_id, now, txn_id),
                )

    def get_transaction_summary(self) -> Dict[str, Any]:
        row = self._fetchone("""
            SELECT
                COUNT(*)                              AS total_count,
                COALESCE(SUM(deposit),    0)          AS total_deposits,
                COALESCE(SUM(withdrawal), 0)          AS total_withdrawals,
                COALESCE(MAX(balance),    0)          AS latest_balance,
                MIN(date)                             AS date_from,
                MAX(date)                             AS date_to
            FROM transactions
        """)
        return row or {}

    def get_latest_bank_balances(self) -> List[Dict[str, Any]]:
        """Return each bank's most recent recorded statement balance."""
        return self._fetchall("""
            SELECT latest.bank_code, b.name AS bank_name, latest.balance, latest.date
            FROM (
                SELECT bank_code, balance, date,
                       ROW_NUMBER() OVER (
                           PARTITION BY bank_code
                           ORDER BY date DESC, id DESC
                       ) AS row_number
                FROM transactions
                WHERE balance IS NOT NULL
            ) AS latest
            JOIN banks AS b ON b.code = latest.bank_code
            WHERE latest.row_number = 1
            ORDER BY b.name
        """)

    # ─── TAGS ─────────────────────────────────────────────────────────────────

    def get_tags(self) -> List[Dict]:
        return self._fetchall("SELECT * FROM tags ORDER BY name")

    def create_tag(self, name: str, color: str = "#64748B") -> int:
        now = self._now()
        return self._execute(
            "INSERT OR IGNORE INTO tags (name,color,created_at,updated_at) VALUES (?,?,?,?)",
            (name, color, now, now),
        )

    def add_transaction_tag(self, txn_id: int, tag_id: int) -> None:
        self._execute(
            "INSERT OR IGNORE INTO transaction_tags (transaction_id,tag_id) VALUES (?,?)",
            (txn_id, tag_id),
        )

    def get_transaction_tags(self, txn_id: int) -> List[Dict]:
        return self._fetchall(
            "SELECT t.* FROM tags t "
            "JOIN transaction_tags tt ON t.id=tt.tag_id "
            "WHERE tt.transaction_id=?",
            (txn_id,),
        )

    # ─── SETTINGS ─────────────────────────────────────────────────────────────

    def get_setting(self, key: str, default: str = "") -> str:
        row = self._fetchone("SELECT value FROM settings WHERE key=?", (key,))
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        now = self._now()
        self._execute(
            "INSERT INTO settings (key,value,created_at,updated_at) VALUES (?,?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key, value, now, now),
        )

    def get_all_settings(self) -> Dict[str, str]:
        rows = self._fetchall("SELECT key, value FROM settings")
        return {r["key"]: r["value"] for r in rows}

    # ─── ANALYTICS CACHE ──────────────────────────────────────────────────────

    def get_cache(self, cache_key: str) -> Optional[Any]:
        row = self._fetchone(
            "SELECT data, expires_at FROM analytics_cache WHERE cache_key=?", (cache_key,)
        )
        if not row:
            return None
        if row["expires_at"] < self._now():
            self._execute("DELETE FROM analytics_cache WHERE cache_key=?", (cache_key,))
            return None
        return json.loads(row["data"])

    def set_cache(self, cache_key: str, data: Any, ttl_seconds: int = 300) -> None:
        from datetime import timedelta
        expires = (datetime.utcnow() + timedelta(seconds=ttl_seconds)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        now = self._now()
        self._execute(
            "INSERT INTO analytics_cache (cache_key,data,expires_at,created_at,updated_at) "
            "VALUES (?,?,?,?,?) ON CONFLICT(cache_key) DO UPDATE SET "
            "data=excluded.data, expires_at=excluded.expires_at, updated_at=excluded.updated_at",
            (cache_key, json.dumps(data), expires, now, now),
        )

    def clear_cache(self) -> None:
        self._execute("DELETE FROM analytics_cache")


# ─── Singleton ─────────────────────────────────────────────────────────────────
_db_instance: Optional[DatabaseManager] = None


def get_db() -> DatabaseManager:
    global _db_instance
    if _db_instance is None:
        db = DatabaseManager()
        db.ensure_demo_data()
        _db_instance = db
    return _db_instance
