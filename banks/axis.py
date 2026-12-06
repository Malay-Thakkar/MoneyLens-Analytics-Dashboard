"""banks/axis.py — Axis Bank statement parser."""
from banks.base import BankParser


class AxisParser(BankParser):
    bank_code = "AXIS"
    bank_name = "Axis Bank"

    DATE_ALIASES        = ["Transaction Date", "Tran Date", "Date", "Txn Date"]
    VALUE_DATE_ALIASES  = ["Value Date", "Value Dt"]
    DESCRIPTION_ALIASES = ["Particulars", "Description", "Narration", "Transaction Remarks"]
    CHEQUE_ALIASES      = ["Chq./Ref.No.", "Cheque No", "Chq No", "Ref No"]
    WITHDRAWAL_ALIASES  = ["Debit", "Withdrawal", "Dr", "Debit Amount"]
    DEPOSIT_ALIASES     = ["Credit", "Deposit", "Cr", "Credit Amount"]
    BALANCE_ALIASES     = ["Balance", "Closing Balance"]
    REFERENCE_ALIASES   = ["Transaction Ref No", "Reference", "UTR Number"]
