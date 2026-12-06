"""banks/__init__.py — Parser registry. Add new banks here only."""
from banks.icici  import ICICIParser
from banks.sbi    import SBIParser
from banks.bob    import BOBParser
from banks.axis   import AxisParser
from banks.hdfc   import HDFCParser
from banks.idfc   import IDFCParser
from banks.kotak  import KotakParser
from banks.base   import BankParser

# Registry: bank_code → parser class
PARSER_REGISTRY: dict[str, type[BankParser]] = {
    "ICICI": ICICIParser,
    "SBI":   SBIParser,
    "BOB":   BOBParser,
    "AXIS":  AxisParser,
    "HDFC":  HDFCParser,
    "IDFC":  IDFCParser,
    "KOTAK": KotakParser,
}


def get_parser(bank_code: str) -> BankParser:
    """Return an instantiated parser for the given bank code."""
    cls = PARSER_REGISTRY.get(bank_code.upper(), BankParser)
    if cls is BankParser:
        # Use ICICI as generic fallback (most common format)
        return ICICIParser()
    return cls()
