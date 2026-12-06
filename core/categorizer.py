"""
core/categorizer.py — Rule engine + fuzzy auto-categorizer.

Priority:
  1. Exact keyword / prefix rules (from `rules` table)
  2. Fuzzy merchant mapping (from `mappings` table)
  3. Default: 'Others'
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from core.config import settings
from core.database import DatabaseManager, get_db
from core.logger import get_logger
from core.similarity import find_matching_merchant, normalize_text

log = get_logger("categorizer")


class Categorizer:
    """Assigns categories to transactions using rules + fuzzy matching."""

    def __init__(self, db: Optional[DatabaseManager] = None) -> None:
        self._db = db or get_db()
        self._rules: List[Dict] = []
        self._mappings: Dict[str, int] = {}   # merchant_key → category_id
        self._others_id: Optional[int] = None
        self.reload()

    # ─── Cache reload ──────────────────────────────────────────────────────────

    def reload(self) -> None:
        """Reload rules and mappings from DB (call after any edit)."""
        self._rules = self._db.get_rules(active_only=True)
        raw_mappings = self._db.get_mappings()
        self._mappings = {m["merchant_key"]: m["category_id"] for m in raw_mappings}

        others = self._db.get_category_by_name("Others")
        self._others_id = others["id"] if others else None
        log.info(
            "Categorizer reloaded: %d rules, %d mappings",
            len(self._rules),
            len(self._mappings),
        )

    # ─── Rule engine ──────────────────────────────────────────────────────────

    def _apply_rules(self, description: str) -> Optional[Tuple[int, int]]:
        """
        Try all active rules in priority order.
        Returns (category_id, rule_id) if matched, else None.
        """
        upper_desc = description.upper()

        for rule in self._rules:
            mtype = rule["match_type"]
            pattern = rule["pattern"].upper()

            try:
                if mtype == "contains" and pattern in upper_desc:
                    return rule["category_id"], rule["id"]
                elif mtype == "startswith" and upper_desc.startswith(pattern):
                    return rule["category_id"], rule["id"]
                elif mtype == "regex" and re.search(pattern, upper_desc):
                    return rule["category_id"], rule["id"]
                elif mtype == "fuzzy":
                    from rapidfuzz import fuzz
                    score = fuzz.partial_ratio(pattern, upper_desc)
                    if score >= settings.fuzzy_threshold:
                        return rule["category_id"], rule["id"]
            except re.error:
                log.warning("Invalid regex in rule %d: %s", rule["id"], pattern)
                continue

        return None

    def _apply_fuzzy_mapping(
        self, description: str, threshold: int
    ) -> Optional[int]:
        """Check learned merchant mappings with fuzzy matching."""
        if not self._mappings:
            return None

        merchant_keys = list(self._mappings.keys())
        matched_key = find_matching_merchant(description, merchant_keys, threshold=threshold)
        if matched_key:
            return self._mappings[matched_key]
        return None

    # ─── Public API ───────────────────────────────────────────────────────────

    def categorize(
        self,
        description: str,
        threshold: Optional[int] = None,
    ) -> Optional[int]:
        """
        Return category_id for a given transaction description.
        Returns None if no match (caller should default to 'Others').
        """
        if not description:
            return self._others_id

        thresh = threshold or int(self._db.get_setting("fuzzy_threshold", str(settings.fuzzy_threshold)))

        # 1. Rule engine
        rule_result = self._apply_rules(description)
        if rule_result:
            cat_id, rule_id = rule_result
            self._db.increment_rule_hit(rule_id)
            return cat_id

        # 2. Fuzzy mapping
        mapped_id = self._apply_fuzzy_mapping(description, thresh)
        if mapped_id:
            return mapped_id

        return self._others_id

    def auto_categorize_batch(
        self,
        descriptions: List[str],
        threshold: Optional[int] = None,
    ) -> List[Optional[int]]:
        """Bulk categorize a list of descriptions."""
        return [self.categorize(d, threshold) for d in descriptions]

    def learn_mapping(
        self,
        description: str,
        category_id: int,
        source: str = "manual",
    ) -> None:
        """
        Record a merchant→category mapping so future similar transactions
        are auto-categorized.
        """
        key = normalize_text(description)
        self._db.upsert_mapping(key, category_id, source=source)
        self._mappings[key] = category_id
        log.info("Learned mapping: '%s' → category_id=%d", key, category_id)

    def learn_mappings_bulk(
        self,
        pairs: List[Tuple[str, int]],
        source: str = "auto",
    ) -> None:
        """Bulk learn mappings from (description, category_id) pairs."""
        for desc, cat_id in pairs:
            self.learn_mapping(desc, cat_id, source=source)

    def get_suggestion(
        self, description: str, threshold: Optional[int] = None
    ) -> Optional[Dict]:
        """Return category suggestion with confidence score for UI display."""
        thresh = threshold or settings.fuzzy_threshold

        rule_result = self._apply_rules(description)
        if rule_result:
            cat_id, _ = rule_result
            cat = self._db.get_category_by_id(cat_id)
            return {"category": cat, "confidence": 1.0, "source": "rule"}

        if self._mappings:
            from core.similarity import batch_score
            merchant_keys = list(self._mappings.keys())
            from core.similarity import normalize_text
            results = batch_score(description, merchant_keys, threshold=thresh, limit=1)
            if results:
                key, sc = results[0]
                cat_id = self._mappings[key]
                cat = self._db.get_category_by_id(cat_id)
                return {"category": cat, "confidence": sc / 100, "source": "fuzzy"}

        return None
