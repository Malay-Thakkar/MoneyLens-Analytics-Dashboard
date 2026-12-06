"""banks/idfc.py — IDFC First Bank statement parser."""
from banks.base import BankParser


class IDFCParser(BankParser):
    bank_code = "IDFC"
    bank_name = "IDFC First Bank"

    DATE_ALIASES        = ["Transaction Date", "Txn Date", "Date"]
    VALUE_DATE_ALIASES  = ["Value Date"]
    DESCRIPTION_ALIASES = ["Narration", "Description", "Particulars", "Transaction Remarks"]
    CHEQUE_ALIASES      = ["Cheque No", "Chq No", "Instrument No"]
    WITHDRAWAL_ALIASES  = ["Debit", "Withdrawal", "Dr"]
    DEPOSIT_ALIASES     = ["Credit", "Deposit", "Cr"]
    BALANCE_ALIASES     = ["Balance", "Closing Balance"]
    REFERENCE_ALIASES   = ["Reference No", "Reference", "UTR"]
