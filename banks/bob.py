"""banks/bob.py — Bank of Baroda statement parser.

Supports both PDF and CSV layouts:

  PDF layout:
    Serial No | Transaction Date | Value Date | Description | Cheque Number | Debit | Credit | Balance

  CSV layout:
    TRAN DATE | VALUE DATE | NARRATION | CHQ.NO. | WITHDRAWAL(DR) | DEPOSIT(CR) | BALANCE(INR)
"""
from banks.base import BankParser


class BOBParser(BankParser):
    bank_code = "BOB"
    bank_name = "Bank of Baroda"

    DATE_ALIASES = [
        "TRAN DATE",           # CSV header
        "TRANSACTION DATE",
        "TXN DATE",
        "DATE",
        "TRANS DATE",
        "POSTING DATE",
    ]
    VALUE_DATE_ALIASES = [
        "VALUE DATE", "VALUE DT", "VAL DATE",
    ]
    DESCRIPTION_ALIASES = [
        "NARRATION",           # CSV header
        "DESCRIPTION",
        "PARTICULARS",
        "REMARKS",
        "TRANSACTION REMARKS",
    ]
    CHEQUE_ALIASES = [
        "CHQ.NO.",             # CSV header
        "CHQ NO",
        "CHEQUE NUMBER",
        "CHEQUE NO",
        "CHEQUE NO.",
        "INSTRUMENT NO",
    ]
    WITHDRAWAL_ALIASES = [
        "WITHDRAWAL(DR)",      # CSV header (exact)
        "WITHDRAWAL",
        "DEBIT",
        "WITHDRAWAL AMT",
        "DR AMOUNT",
        "DR",
    ]
    DEPOSIT_ALIASES = [
        "DEPOSIT(CR)",         # CSV header (exact)
        "DEPOSIT",
        "CREDIT",
        "DEPOSIT AMT",
        "CR AMOUNT",
        "CR",
    ]
    BALANCE_ALIASES = [
        "BALANCE(INR)",        # CSV header
        "BALANCE",
        "CLOSING BALANCE",
        "RUNNING BALANCE",
    ]
    REFERENCE_ALIASES = [
        "REFERENCE", "REF NO", "TRANSACTION ID", "UTR",
    ]

    # Positional fallback for PDF tables that lose their header
    COLUMN_ORDER = [
        None,            # Serial number
        "date",          # TRAN DATE
        "value_date",    # VALUE DATE
        "description",   # NARRATION
        "cheque_number", # CHQ.NO.
        "withdrawal",    # WITHDRAWAL(DR)
        "deposit",       # DEPOSIT(CR)
        "balance",       # BALANCE(INR)
    ]
