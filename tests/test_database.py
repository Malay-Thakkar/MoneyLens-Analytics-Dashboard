from core.database import DatabaseManager


def test_latest_bank_balances_uses_latest_non_null_balance_per_bank(tmp_path):
    db = DatabaseManager(str(tmp_path / "test.sqlite"))
    document_id = db._execute(
        "INSERT INTO documents (filename, original_path, bank_code, file_hash) "
        "VALUES (?, ?, ?, ?)",
        ("statement.csv", "statement.csv", "BOB", "test-hash"),
    )

    transactions = [
        ("BOB", "2025-01-01", 1000.0),
        ("BOB", "2025-02-01", 1250.0),
        ("BOB", "2025-03-01", None),
        ("ICICI", "2025-02-15", 800.0),
    ]
    for bank_code, txn_date, balance in transactions:
        db._execute(
            "INSERT INTO transactions "
            "(document_id, bank_code, txn_hash, date, description, balance) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (document_id, bank_code, f"{bank_code}-{txn_date}", txn_date, "test", balance),
        )

    balances = db.get_latest_bank_balances()

    assert balances == [
        {
            "bank_code": "BOB",
            "bank_name": "Bank of Baroda",
            "balance": 1250.0,
            "date": "2025-02-01",
        },
        {
            "bank_code": "ICICI",
            "bank_name": "ICICI Bank",
            "balance": 800.0,
            "date": "2025-02-15",
        },
    ]


def test_rule_seeds_are_deduplicated_when_database_is_reinitialized(tmp_path):
    db_path = str(tmp_path / "test.sqlite")
    db = DatabaseManager(db_path)
    rule = next(rule for rule in db.get_rules(active_only=False) if rule["name"] == "Amazon")

    with db.get_connection() as conn:
        conn.execute("DROP INDEX idx_rules_identity")
        conn.execute(
            "INSERT INTO rules "
            "(name,match_type,pattern,category_id,priority,hit_count,created_at,updated_at) "
            "SELECT name,match_type,pattern,category_id,priority,99,created_at,updated_at "
            "FROM rules WHERE id=?",
            (rule["id"],),
        )

    DatabaseManager(db_path)
    count = db._fetchone(
        "SELECT COUNT(*) AS n FROM rules "
        "WHERE lower(trim(name))=lower(trim(?)) "
        "AND lower(trim(match_type))=lower(trim(?)) "
        "AND upper(trim(pattern))=upper(trim(?)) AND category_id=?",
        (rule["name"], rule["match_type"], rule["pattern"], rule["category_id"]),
    )

    assert count["n"] == 1
    kept_rule = db._fetchone(
        "SELECT hit_count FROM rules WHERE lower(trim(name))=lower(trim(?)) "
        "AND lower(trim(match_type))=lower(trim(?)) "
        "AND upper(trim(pattern))=upper(trim(?)) AND category_id=?",
        (rule["name"], rule["match_type"], rule["pattern"], rule["category_id"]),
    )
    assert kept_rule["hit_count"] == 99


def test_create_rule_does_not_add_duplicate(tmp_path):
    db = DatabaseManager(str(tmp_path / "test.sqlite"))
    rule = next(rule for rule in db.get_rules(active_only=False) if rule["name"] == "Amazon")
    initial_count = db._fetchone("SELECT COUNT(*) AS n FROM rules")["n"]

    rule_id = db.create_rule(
        rule["name"],
        rule["match_type"],
        rule["pattern"],
        rule["category_id"],
        rule["priority"],
    )

    assert rule_id == rule["id"]
    assert db._fetchone("SELECT COUNT(*) AS n FROM rules")["n"] == initial_count


def test_reset_demo_data_restores_only_synthetic_transactions(tmp_path):
    db = DatabaseManager(str(tmp_path / "demo.sqlite"))

    count = db.reset_demo_data()
    transactions = db.get_transactions(limit=200_000)
    assert count == len(transactions)
    assert count > 30
    assert all(row["description"].startswith("DEMO ") for row in transactions)
    assert {row["category_name"] for row in transactions} >= {
        "Salary",
        "Investment",
        "Investment Return",
    }

    first_transaction_id = transactions[0]["id"]
    db.update_transaction_notes(first_transaction_id, "temporary edit")
    assert db.reset_demo_data() == count

    restored = db.get_transactions(limit=200_000)
    assert len(restored) == count
    assert all(row["description"].startswith("DEMO ") for row in restored)
    assert db._fetchone("SELECT COUNT(*) AS n FROM documents")["n"] == 1
