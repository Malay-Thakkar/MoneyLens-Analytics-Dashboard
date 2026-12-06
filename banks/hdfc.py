"""banks/hdfc.py — HDFC Bank statement parser."""
from banks.base import BankParser


class HDFCParser(BankParser):
    bank_code = "HDFC"
    bank_name = "HDFC Bank"

    DATE_ALIASES        = ["Date", "Transaction Date", "Txn Date", "Value Date"]
    VALUE_DATE_ALIASES  = ["Value Dt", "Value Date"]
    DESCRIPTION_ALIASES = ["Narration", "Description", "Particulars", "Transaction Remarks"]
    CHEQUE_ALIASES      = ["Chq./Ref.No.", "Cheque No", "Chq No"]
    WITHDRAWAL_ALIASES  = ["Withdrawal Amt.", "Withdrawal", "Debit", "Dr"]
    DEPOSIT_ALIASES     = ["Deposit Amt.", "Deposit", "Credit", "Cr"]
    BALANCE_ALIASES     = ["Closing Balance", "Balance"]
    REFERENCE_ALIASES   = ["Reference No.", "Reference", "UTR"]
