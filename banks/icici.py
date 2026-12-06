"""banks/icici.py — ICICI Bank statement parser.

Supports both PDF and CSV layouts:

  PDF layout:
    Transaction Date | Value Date | Description | Cheque Number | Debit | Credit | Balance

  CSV Format 1 — ICICI Simple:
    DATE | MODE | PARTICULARS | DEPOSITS | WITHDRAWALS | BALANCE

  CSV Format 2 — ICICI Detailed (with S.No.):
    S No. | Value Date | Transaction Date | Cheque Number |
    Transaction Remarks | Withdrawal Amount(INR) | Deposit Amount(INR) | Balance(INR)
"""
from typing import Optional
from banks.base import BankParser


class ICICIParser(BankParser):
    bank_code = "ICICI"
    bank_name = "ICICI Bank"

    DATE_ALIASES = [
        "TRANSACTION DATE",    # CSV format 2 & PDF
        "TXN DATE",
        "DATE",                # CSV format 1
        "TRANS DATE",
        "POSTING DATE",
    ]
    VALUE_DATE_ALIASES = [
        "VALUE DATE", "VALUE DT", "VAL DATE",
    ]
    DESCRIPTION_ALIASES = [
        "TRANSACTION REMARKS", # CSV format 2
        "PARTICULARS",         # CSV format 1
        "DESCRIPTION",
        "NARRATION",
        "REMARKS",
    ]
    CHEQUE_ALIASES = [
        "CHEQUE NUMBER",
        "CHEQUE NO",
        "CHEQUE NO.",
        "CHQ NO",
        "CHQ NO.",
        "INSTRUMENT NO",
    ]
    WITHDRAWAL_ALIASES = [
        "WITHDRAWAL AMOUNT(INR)",  # CSV format 2 (exact)
        "WITHDRAWAL AMOUNT",       # CSV format 2 (partial)
        "WITHDRAWALS",             # CSV format 1
        "DEBIT",
        "WITHDRAWAL AMT",
        "DR AMOUNT",
        "DR",
        "DEBIT AMOUNT",
    ]
    DEPOSIT_ALIASES = [
        "DEPOSIT AMOUNT(INR)",     # CSV format 2 (exact)
        "DEPOSIT AMOUNT",          # CSV format 2 (partial)
        "DEPOSITS",                # CSV format 1
        "CREDIT",
        "DEPOSIT AMT",
        "CR AMOUNT",
        "CR",
        "CREDIT AMOUNT",
    ]
    BALANCE_ALIASES = [
        "BALANCE(INR)",        # CSV format 2
        "BALANCE",
        "CLOSING BALANCE",
        "RUNNING BALANCE",
        "AVAILABLE BALANCE",
    ]
    REFERENCE_ALIASES = [
        "REFERENCE", "REF NO", "TRANSACTION ID", "UTR", "UTR NUMBER",
    ]

    # Positional fallback for PDF tables that lose their header row
    COLUMN_ORDER = [
        "date",           # Transaction Date
        "value_date",     # Value Date
        "description",    # Description
        "cheque_number",  # Cheque Number
        "withdrawal",     # Debit
        "deposit",        # Credit
        "balance",        # Balance
    ]
