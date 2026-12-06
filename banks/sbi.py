"""banks/sbi.py — State Bank of India statement parser."""
from __future__ import annotations

from typing import Optional

import pandas as pd

from banks.base import BankParser
from models.transaction import Transaction
from utils.date_utils import parse_date
from utils.amount_utils import parse_amount


class SBIParser(BankParser):
    bank_code = "SBI"
    bank_name = "State Bank of India"

    # SBI uses slightly different column names
    DATE_ALIASES        = ["Transaction Date", "Txn Date", "Date", "Trans Date"]
    VALUE_DATE_ALIASES  = ["Value Date", "Value Dt"]
    DESCRIPTION_ALIASES = ["Transaction Remarks", "Narration", "Description", "Particulars", "Remarks"]
    CHEQUE_ALIASES      = ["Cheque Number", "Cheque No", "Chq No.", "Ref No./Cheque No."]
    WITHDRAWAL_ALIASES  = ["Withdrawal Amount (INR)", "Withdrawal Amt (INR)", "Debit", "Withdrawal Amount", "Dr"]
    DEPOSIT_ALIASES     = ["Deposit Amount (INR)", "Deposit Amt (INR)", "Credit", "Deposit Amount", "Cr"]
    BALANCE_ALIASES     = ["Balance (INR)", "Balance", "Closing Balance"]
    REFERENCE_ALIASES   = ["Reference", "Ref No"]

    # SBI sometimes merges Debit/Credit into one column
    def _parse_row(self, row: pd.Series, document_id: Optional[int]) -> Optional[Transaction]:
        date_val = parse_date(row.get("date"))
        if not date_val:
            return None

        description = str(row.get("description", "")).strip()
        if not description or description.lower() in ("none", "nan", ""):
            return None

        withdrawal = parse_amount(row.get("withdrawal"))
        deposit = parse_amount(row.get("deposit"))

        # SBI sometimes puts both in a single "Amount" col with Dr/Cr suffix
        if "amount" in row.index:
            raw = str(row.get("amount", ""))
            amt = parse_amount(raw)
            if "Dr" in raw or "DR" in raw:
                withdrawal = amt
            elif "Cr" in raw or "CR" in raw:
                deposit = amt

        txn = Transaction(
            date=date_val,
            value_date=parse_date(row.get("value_date")),
            description=description,
            cheque_number=self._clean_str(row.get("cheque_number")),
            withdrawal=withdrawal,
            deposit=deposit,
            balance=parse_amount(row.get("balance")) or None,
            reference=self._clean_str(row.get("reference")),
            transaction_type=self._infer_type(description, row),
            bank_name=self.bank_name,
            bank_code=self.bank_code,
            document_id=document_id,
        )
        return txn
