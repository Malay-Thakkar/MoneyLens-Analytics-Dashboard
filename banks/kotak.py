"""banks/kotak.py — Kotak Mahindra Bank statement parser."""
from banks.base import BankParser


class KotakParser(BankParser):
    bank_code = "KOTAK"
    bank_name = "Kotak Mahindra Bank"

    DATE_ALIASES        = ["Transaction Date", "Date", "Txn Date"]
    VALUE_DATE_ALIASES  = ["Value Date"]
    DESCRIPTION_ALIASES = ["Description", "Narration", "Particulars"]
    CHEQUE_ALIASES      = ["Cheque Number", "Chq No", "Cheque No"]
    WITHDRAWAL_ALIASES  = ["Debit", "Withdrawal", "Dr"]
    DEPOSIT_ALIASES     = ["Credit", "Deposit", "Cr"]
    BALANCE_ALIASES     = ["Balance", "Closing Balance", "Available Balance"]
    REFERENCE_ALIASES   = ["Reference", "Ref No", "Transaction Ref"]
