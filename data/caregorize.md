
-- =========================================================
-- INVESTMENT / FINANCIAL
-- =========================================================

-- Actual Fixed Deposit
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'FD')
WHERE LOWER(description) LIKE '%trf to fd%';

-- FD/RD interest
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'FD')
WHERE LOWER(description) LIKE '%int on fd/rd%';

-- Recurring Deposit
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Investment')
WHERE LOWER(description) LIKE '%to rd ac no%';


-- =========================================================
-- SIP / MUTUAL FUND
-- =========================================================

-- Angel MF / SIP
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'SIP')
WHERE LOWER(description) LIKE '%angelmfcpupa%';

-- Angel One
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'SIP')
WHERE LOWER(description) LIKE '%angel one%';

-- Angel One NSE
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'SIP')
WHERE LOWER(description) LIKE '%angelone.nse%';

-- Angel One CP UPI
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'SIP')
WHERE LOWER(description) LIKE '%angelone.cpupi%';


-- =========================================================
-- SHOPPING
-- =========================================================

-- Amazon Pay
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Shopping')
WHERE LOWER(description) LIKE '%amazon pay%';

-- Amazon Pay Balance
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Shopping')
WHERE LOWER(description) LIKE '%amazonpaybalanc%';

-- National Handloom
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Shopping')
WHERE LOWER(description) LIKE '%national handloom%';

-- M S RATION
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Shopping')
WHERE LOWER(description) LIKE '%m s ration%';


-- =========================================================
-- FOOD & DINING
-- =========================================================

-- La Pinoz
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Food & Dining')
WHERE LOWER(description) LIKE '%la pinoz%';

-- Surjit Singh
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Food & Dining')
WHERE LOWER(description) LIKE '%surjitsing%';

-- Shree Veer
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Food & Dining')
WHERE LOWER(description) LIKE '%shree veer%';

-- Bacchu Dal
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Food & Dining')
WHERE LOWER(description) LIKE '%bacchu dal%';


-- =========================================================
-- TRANSPORT
-- =========================================================

-- Gujarat ST / GSRTC
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Travel')
WHERE LOWER(description) LIKE '%gujarat st%';


-- =========================================================
-- BILLS & UTILITIES
-- =========================================================

-- Torrent
UPDATE transactions
SET category_id = (SELECT id FROM categories WHERE name = 'Bills & Utilities')
WHERE LOWER(description) LIKE '%torrent%';
