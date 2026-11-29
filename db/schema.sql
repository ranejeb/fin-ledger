
CREATE SEQUENCE IF NOT EXISTS seq_accounts START 10;
CREATE SEQUENCE IF NOT EXISTS seq_categories START 20;
CREATE SEQUENCE IF NOT EXISTS seq_transactions START 1;
CREATE SEQUENCE IF NOT EXISTS seq_goals START 1;

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY DEFAULT nextval('seq_accounts'),
    name VARCHAR NOT NULL UNIQUE,
    currency VARCHAR(3) DEFAULT 'BYN',
    initial_balance DECIMAL(12, 2) DEFAULT 0.00
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY DEFAULT nextval('seq_categories'),
    name VARCHAR NOT NULL,
    type VARCHAR(10) CHECK (type IN ('expense', 'income')),
    is_essential BOOLEAN DEFAULT FALSE,
    UNIQUE(name, type)
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY DEFAULT nextval('seq_transactions'),
    tx_date DATE NOT NULL,
    account_id INTEGER REFERENCES accounts(id),
    category_id INTEGER REFERENCES categories(id),
    amount DECIMAL(12, 2) NOT NULL CHECK (amount > 0),
    note VARCHAR,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS budgets (
    category_id INTEGER REFERENCES categories(id),
    month_start DATE NOT NULL,
    limit_amount DECIMAL(12, 2) NOT NULL CHECK (limit_amount >= 0),
    PRIMARY KEY (category_id, month_start)
);

CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY DEFAULT nextval('seq_goals'),
    name VARCHAR NOT NULL,
    target_amount DECIMAL(12, 2) NOT NULL CHECK (target_amount > 0),
    current_amount DECIMAL(12, 2) DEFAULT 0.00 CHECK (current_amount >= 0),
    deadline DATE,
    priority INTEGER DEFAULT 1,
    created_at DATE DEFAULT CURRENT_DATE
);

INSERT OR IGNORE INTO accounts (id, name, currency) VALUES
    (1, 'Основная карта', 'BYN'),
    (2, 'Наличные', 'BYN');

INSERT OR IGNORE INTO categories (id, name, type, is_essential) VALUES
    (1, 'Продукты', 'expense', TRUE),
    (2, 'Жильё и ЖКХ', 'expense', TRUE),
    (3, 'Транспорт', 'expense', TRUE),
    (4, 'Кафе и кофе', 'expense', FALSE),
    (5, 'Здоровье', 'expense', TRUE),
    (6, 'Развлечения', 'expense', FALSE),
    (7, 'Зарплата', 'income', FALSE),
    (8, 'Подработка', 'income', FALSE);


-- Миграция под ETL-импорт и ONNX-эмбеддинги
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS tx_hash VARCHAR;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS note_embedding __VEC_TYPE__;
CREATE UNIQUE INDEX IF NOT EXISTS idx_tx_hash ON transactions(tx_hash);

-- Настройки расчётного периода (по умолчанию с 1-го числа)
CREATE TABLE IF NOT EXISTS app_settings (
    key VARCHAR PRIMARY KEY,
    value VARCHAR NOT NULL
);
INSERT OR IGNORE INTO app_settings (key, value) VALUES ('billing_start_day', '1');

-- Бюджетные конверты (группы категорий с переносом остатка / перерасхода)
CREATE SEQUENCE IF NOT EXISTS seq_envelopes START 1;
CREATE TABLE IF NOT EXISTS budget_envelopes (
    id INTEGER PRIMARY KEY DEFAULT nextval('seq_envelopes'),
    name VARCHAR NOT NULL UNIQUE,
    monthly_limit DECIMAL(12, 2) NOT NULL CHECK (monthly_limit >= 0),
    rollover_enabled BOOLEAN DEFAULT TRUE
);

-- Привязка нескольких категорий к одному конверту
CREATE TABLE IF NOT EXISTS envelope_categories (
    envelope_id INTEGER REFERENCES budget_envelopes(id),
    category_id INTEGER REFERENCES categories(id),
    PRIMARY KEY (envelope_id, category_id)
);
