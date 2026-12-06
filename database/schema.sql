-- Statement Intelligence Platform — SQLite Schema
-- All tables include id, created_at, updated_at

PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- ============================================================
-- BANKS
-- ============================================================
CREATE TABLE IF NOT EXISTS banks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    code        TEXT    NOT NULL UNIQUE,
    logo_url    TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ============================================================
-- DOCUMENTS
-- ============================================================
CREATE TABLE IF NOT EXISTS documents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    filename        TEXT    NOT NULL,
    original_path   TEXT    NOT NULL,
    bank_code       TEXT    NOT NULL REFERENCES banks(code),
    file_hash       TEXT    NOT NULL UNIQUE,
    page_count      INTEGER NOT NULL DEFAULT 0,
    row_count       INTEGER NOT NULL DEFAULT 0,
    status          TEXT    NOT NULL DEFAULT 'pending',
    error_message   TEXT,
    date_from       TEXT,
    date_to         TEXT,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ============================================================
-- CATEGORIES
-- ============================================================
CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    color       TEXT    NOT NULL DEFAULT '#6366F1',
    icon        TEXT    NOT NULL DEFAULT '📌',
    is_system   INTEGER NOT NULL DEFAULT 0,
    parent_id   INTEGER REFERENCES categories(id),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ============================================================
-- TRANSACTIONS
-- ============================================================
CREATE TABLE IF NOT EXISTS transactions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id         INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    bank_code           TEXT    NOT NULL REFERENCES banks(code),
    txn_hash            TEXT    NOT NULL,
    date                TEXT    NOT NULL,
    value_date          TEXT,
    description         TEXT    NOT NULL,
    cheque_number       TEXT,
    withdrawal          REAL    NOT NULL DEFAULT 0.0,
    deposit             REAL    NOT NULL DEFAULT 0.0,
    balance             REAL,
    reference           TEXT,
    transaction_type    TEXT    NOT NULL DEFAULT 'UNKNOWN',
    category_id         INTEGER REFERENCES categories(id),
    notes               TEXT,
    is_duplicate        INTEGER NOT NULL DEFAULT 0,
    embedding           TEXT,   -- JSON float array — Phase 2
    created_at          TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_txn_hash ON transactions(txn_hash, document_id);
CREATE INDEX IF NOT EXISTS idx_txn_date ON transactions(date);
CREATE INDEX IF NOT EXISTS idx_txn_bank ON transactions(bank_code);
CREATE INDEX IF NOT EXISTS idx_txn_category ON transactions(category_id);

-- ============================================================
-- RULES (Rule Engine)
-- ============================================================
CREATE TABLE IF NOT EXISTS rules (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL,
    match_type      TEXT    NOT NULL DEFAULT 'contains',  -- contains | startswith | regex | fuzzy
    pattern         TEXT    NOT NULL,
    category_id     INTEGER NOT NULL REFERENCES categories(id),
    priority        INTEGER NOT NULL DEFAULT 100,
    is_active       INTEGER NOT NULL DEFAULT 1,
    hit_count       INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

UPDATE rules
SET hit_count = (
    SELECT MAX(duplicate.hit_count)
    FROM rules AS duplicate
    WHERE lower(trim(duplicate.name)) = lower(trim(rules.name))
      AND lower(trim(duplicate.match_type)) = lower(trim(rules.match_type))
      AND upper(trim(duplicate.pattern)) = upper(trim(rules.pattern))
      AND duplicate.category_id = rules.category_id
)
WHERE id IN (
    SELECT MIN(id)
    FROM rules
    GROUP BY lower(trim(name)), lower(trim(match_type)), upper(trim(pattern)), category_id
    HAVING COUNT(*) > 1
);

DELETE FROM rules
WHERE id NOT IN (
    SELECT MIN(id)
    FROM rules
    GROUP BY lower(trim(name)), lower(trim(match_type)), upper(trim(pattern)), category_id
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_rules_identity
    ON rules(lower(trim(name)), lower(trim(match_type)), upper(trim(pattern)), category_id);

-- ============================================================
-- TAGS
-- ============================================================
CREATE TABLE IF NOT EXISTS tags (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    color       TEXT    NOT NULL DEFAULT '#64748B',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS transaction_tags (
    transaction_id  INTEGER NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
    tag_id          INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (transaction_id, tag_id)
);

-- ============================================================
-- USERS (Phase 2 Readiness)
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    username    TEXT    NOT NULL UNIQUE,
    email       TEXT,
    settings    TEXT,   -- JSON blob
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ============================================================
-- MAPPINGS (Merchant → Category learned mappings)
-- ============================================================
CREATE TABLE IF NOT EXISTS mappings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    merchant_key    TEXT    NOT NULL UNIQUE,
    category_id     INTEGER NOT NULL REFERENCES categories(id),
    confidence      REAL    NOT NULL DEFAULT 1.0,
    source          TEXT    NOT NULL DEFAULT 'manual',  -- manual | auto | rule
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ============================================================
-- SETTINGS
-- ============================================================
CREATE TABLE IF NOT EXISTS settings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    key         TEXT    NOT NULL UNIQUE,
    value       TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ============================================================
-- ANALYTICS CACHE
-- ============================================================
CREATE TABLE IF NOT EXISTS analytics_cache (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cache_key   TEXT    NOT NULL UNIQUE,
    data        TEXT    NOT NULL,   -- JSON
    expires_at  TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ============================================================
-- SEED DATA — Default Banks
-- ============================================================
INSERT OR IGNORE INTO banks (name, code) VALUES
    ('ICICI Bank',        'ICICI'),
    ('State Bank of India', 'SBI'),
    ('Bank of Baroda',    'BOB'),
    ('Axis Bank',         'AXIS'),
    ('HDFC Bank',         'HDFC'),
    ('IDFC First Bank',   'IDFC'),
    ('Kotak Mahindra Bank','KOTAK'),
    ('Other',             'OTHER');

-- ============================================================
-- SEED DATA — Default Categories
-- ============================================================
INSERT OR IGNORE INTO categories (name, color, icon, is_system) VALUES
    ('Food & Dining',       '#EF4444', '🍔', 1),
    ('Travel',              '#F97316', '✈️', 1),
    ('Medical',             '#EAB308', '🏥', 1),
    ('Fuel',                '#84CC16', '⛽', 1),
    ('Salary',              '#22C55E', '💰', 1),
    ('Shopping',            '#06B6D4', '🛍️', 1),
    ('Bills & Utilities',   '#3B82F6', '🧾', 1),
    ('Insurance',           '#8B5CF6', '🛡️', 1),
    ('Investment',          '#EC4899', '📈', 1),
    ('Investment Return',   '#34D399', '💹', 1),
    ('Education',           '#14B8A6', '🎓', 1),
    ('Transfer',            '#6366F1', '🔄', 1),
    ('ATM Withdrawal',      '#F59E0B', '🏧', 1),
    ('EMI / Loan',          '#DC2626', '🏦', 1),
    ('Entertainment',       '#A855F7', '🎬', 1),
    ('Taxes',               '#64748B', '📋', 1),
    ('UPI',                 '#0EA5E9', '📱', 1),
    ('Cash',                '#78716C', '💵', 1),
    ('Others',              '#94A3B8', '📌', 1);

-- ============================================================
-- SEED DATA — Default Settings
-- ============================================================
INSERT OR IGNORE INTO settings (key, value) VALUES
    ('currency_symbol',     '₹'),
    ('date_format',         '%d %b %Y'),
    ('fuzzy_threshold',     '80'),
    ('theme',               'dark'),
    ('timezone',            'Asia/Kolkata');

-- ============================================================
-- SEED DATA — Default Rules
-- ============================================================
INSERT OR IGNORE INTO rules (name, match_type, pattern, category_id, priority) VALUES
    ('Zomato',       'contains', 'ZOMATO',     (SELECT id FROM categories WHERE name='Food & Dining'),    10),
    ('Swiggy',       'contains', 'SWIGGY',     (SELECT id FROM categories WHERE name='Food & Dining'),    10),
    ('Salary',       'contains', 'SALARY',     (SELECT id FROM categories WHERE name='Salary'),           10),
    ('Amazon',       'contains', 'AMAZON',     (SELECT id FROM categories WHERE name='Shopping'),         10),
    ('Flipkart',     'contains', 'FLIPKART',   (SELECT id FROM categories WHERE name='Shopping'),         10),
    ('Uber',         'contains', 'UBER',       (SELECT id FROM categories WHERE name='Travel'),           10),
    ('Ola',          'contains', 'OLA',        (SELECT id FROM categories WHERE name='Travel'),           10),
    ('Rapido',       'contains', 'RAPIDO',     (SELECT id FROM categories WHERE name='Travel'),           10),
    ('ATM',          'contains', 'ATM',        (SELECT id FROM categories WHERE name='ATM Withdrawal'),   10),
    ('Netflix',      'contains', 'NETFLIX',    (SELECT id FROM categories WHERE name='Entertainment'),    10),
    ('Prime Video',  'contains', 'PRIMEVIDEO', (SELECT id FROM categories WHERE name='Entertainment'),    10),
    ('Hotstar',      'contains', 'HOTSTAR',    (SELECT id FROM categories WHERE name='Entertainment'),    10),
    ('LIC',          'contains', 'LIC',        (SELECT id FROM categories WHERE name='Insurance'),        10),
    ('HDFC Life',    'contains', 'HDFCLIFE',   (SELECT id FROM categories WHERE name='Insurance'),        10),
    ('GST',          'contains', 'GST',        (SELECT id FROM categories WHERE name='Taxes'),            10),
    ('Income Tax',   'contains', 'INCOMETAX',  (SELECT id FROM categories WHERE name='Taxes'),            10),
    ('Fuel',         'contains', 'PETROL',     (SELECT id FROM categories WHERE name='Fuel'),             10),
    ('HP Petrol',    'contains', 'HPCL',       (SELECT id FROM categories WHERE name='Fuel'),             10),
    ('BPCL Fuel',    'contains', 'BPCL',       (SELECT id FROM categories WHERE name='Fuel'),             10),
    ('EMI',          'contains', 'EMI',        (SELECT id FROM categories WHERE name='EMI / Loan'),       10),
    ('UPI Transfer', 'startswith','UPI/',      (SELECT id FROM categories WHERE name='UPI'),              20),
    ('NEFT',         'startswith','NEFT',      (SELECT id FROM categories WHERE name='Transfer'),         20),
    ('IMPS',         'startswith','IMPS',      (SELECT id FROM categories WHERE name='Transfer'),         20),
    ('RTGS',         'startswith','RTGS',      (SELECT id FROM categories WHERE name='Transfer'),         20);
