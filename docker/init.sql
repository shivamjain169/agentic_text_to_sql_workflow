-- ─────────────────────────────────────────────────────────────────────────────
-- Text-to-SQL POC — Sample E-Commerce Schema + Seed Data
-- ─────────────────────────────────────────────────────────────────────────────

-- ── Schema ────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS categories (
    id   SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS products (
    id             SERIAL PRIMARY KEY,
    name           VARCHAR(200) NOT NULL,
    category_id    INT REFERENCES categories(id),
    price          NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    stock_quantity INT NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
    created_at     TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS customers (
    id         SERIAL PRIMARY KEY,
    name       VARCHAR(150) NOT NULL,
    email      VARCHAR(200) NOT NULL UNIQUE,
    city       VARCHAR(100),
    country    VARCHAR(100) DEFAULT 'US',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS orders (
    id           SERIAL PRIMARY KEY,
    customer_id  INT REFERENCES customers(id),
    status       VARCHAR(50) NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending','confirmed','shipped','delivered','cancelled')),
    total_amount NUMERIC(12, 2) NOT NULL DEFAULT 0,
    created_at   TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS order_items (
    id         SERIAL PRIMARY KEY,
    order_id   INT REFERENCES orders(id) ON DELETE CASCADE,
    product_id INT REFERENCES products(id),
    quantity   INT NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0)
);

CREATE TABLE IF NOT EXISTS reviews (
    id          SERIAL PRIMARY KEY,
    product_id  INT REFERENCES products(id),
    customer_id INT REFERENCES customers(id),
    rating      SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    body        TEXT,
    created_at  TIMESTAMP NOT NULL DEFAULT NOW()
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_orders_customer_id  ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_created_at   ON orders(created_at);
CREATE INDEX IF NOT EXISTS idx_order_items_order   ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_product ON order_items(product_id);
CREATE INDEX IF NOT EXISTS idx_reviews_product     ON reviews(product_id);

-- ── Read-only user ─────────────────────────────────────────────────────────────
-- (Skip if the user already exists)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'readonly_user') THEN
        CREATE ROLE readonly_user WITH LOGIN PASSWORD 'readonly_password';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE textsql_db TO readonly_user;
GRANT USAGE ON SCHEMA public TO readonly_user;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO readonly_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO readonly_user;

-- ── Seed data ──────────────────────────────────────────────────────────────────

INSERT INTO categories (name) VALUES
    ('Electronics'),
    ('Clothing'),
    ('Books'),
    ('Home & Kitchen'),
    ('Sports & Outdoors')
ON CONFLICT DO NOTHING;

INSERT INTO products (name, category_id, price, stock_quantity) VALUES
    ('Wireless Headphones',   1,  79.99, 250),
    ('Smartphone Case',       1,  19.99, 500),
    ('Laptop Stand',          1,  45.00, 180),
    ('USB-C Hub',             1,  35.50, 320),
    ('Running Shoes',         5,  89.99, 150),
    ('Yoga Mat',              5,  29.99, 200),
    ('Winter Jacket',         2, 129.00,  90),
    ('Cotton T-Shirt',        2,  15.99, 600),
    ('Python Cookbook',       3,  39.99,  80),
    ('Clean Code',            3,  34.99, 120),
    ('Coffee Maker',          4,  59.99,  70),
    ('Blender Pro',           4,  89.00,  45),
    ('Desk Lamp',             4,  24.99, 300),
    ('Camping Tent',          5, 149.00,  30),
    ('Water Bottle',          5,  14.99, 400)
ON CONFLICT DO NOTHING;

INSERT INTO customers (name, email, city, country) VALUES
    ('Alice Johnson',   'alice@example.com',   'New York',    'US'),
    ('Bob Smith',       'bob@example.com',     'Los Angeles', 'US'),
    ('Carol Williams',  'carol@example.com',   'Chicago',     'US'),
    ('David Brown',     'david@example.com',   'Houston',     'US'),
    ('Eva Martinez',    'eva@example.com',     'Phoenix',     'US'),
    ('Frank Wilson',    'frank@example.com',   'Toronto',     'CA'),
    ('Grace Lee',       'grace@example.com',   'Vancouver',   'CA'),
    ('Henry Taylor',    'henry@example.com',   'London',      'GB'),
    ('Isabelle Moore',  'isabelle@example.com','Paris',       'FR'),
    ('Jack Anderson',   'jack@example.com',    'Berlin',      'DE'),
    ('Karen Thomas',    'karen@example.com',   'Sydney',      'AU'),
    ('Liam Jackson',    'liam@example.com',    'Melbourne',   'AU'),
    ('Mia White',       'mia@example.com',     'Boston',      'US'),
    ('Noah Harris',     'noah@example.com',    'Seattle',     'US'),
    ('Olivia Martin',   'olivia@example.com',  'Denver',      'US')
ON CONFLICT DO NOTHING;

-- Orders spread across several months
INSERT INTO orders (customer_id, status, total_amount, created_at) VALUES
    (1,  'delivered',  99.98,  NOW() - INTERVAL '90 days'),
    (1,  'delivered',  45.00,  NOW() - INTERVAL '60 days'),
    (2,  'delivered',  89.99,  NOW() - INTERVAL '45 days'),
    (3,  'shipped',   164.99,  NOW() - INTERVAL '10 days'),
    (4,  'confirmed',  74.98,  NOW() - INTERVAL '5 days'),
    (5,  'pending',    14.99,  NOW() - INTERVAL '2 days'),
    (6,  'delivered',  79.99,  NOW() - INTERVAL '80 days'),
    (7,  'delivered', 119.98,  NOW() - INTERVAL '70 days'),
    (8,  'cancelled',  34.99,  NOW() - INTERVAL '30 days'),
    (9,  'delivered', 209.00,  NOW() - INTERVAL '20 days'),
    (10, 'shipped',    59.99,  NOW() - INTERVAL '7 days'),
    (11, 'delivered',  54.98,  NOW() - INTERVAL '50 days'),
    (12, 'pending',   149.00,  NOW() - INTERVAL '1 day'),
    (13, 'confirmed',  94.98,  NOW() - INTERVAL '3 days'),
    (14, 'delivered',  74.98,  NOW() - INTERVAL '40 days'),
    (1,  'pending',    35.50,  NOW() - INTERVAL '1 day'),
    (2,  'delivered', 179.98,  NOW() - INTERVAL '15 days'),
    (3,  'shipped',    89.00,  NOW() - INTERVAL '8 days')
ON CONFLICT DO NOTHING;

INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES
    (1,  1, 1,  79.99),
    (1,  3, 1,  19.99),
    (2,  3, 1,  45.00),
    (3,  5, 1,  89.99),
    (4,  7, 1, 129.00),
    (4,  8, 2,  15.99),
    (5,  4, 1,  35.50),
    (5,  8, 2,  15.99),
    (6,  6, 1,  14.99),
    (7,  1, 1,  79.99),
    (8,  2, 2,  19.99),
    (9,  1, 1,  79.99),
    (10, 9, 1,  34.99),
    (11, 7, 1, 129.00),
    (11, 6, 2,  29.99),
    (12, 4, 1,  35.50),
    (12, 2, 1,  24.48),
    (13, 1, 1,  79.99),
    (14, 2, 1,  59.99),
    (15, 8, 2,  15.99),
    (15, 3, 1,  45.00),
    (16, 4, 1,  35.50),
    (17, 1, 1,  79.99),
    (17, 7, 1, 100.00),
    (18, 12, 1, 89.00)
ON CONFLICT DO NOTHING;

INSERT INTO reviews (product_id, customer_id, rating, body) VALUES
    (1,  1, 5, 'Excellent sound quality, very comfortable.'),
    (1,  7, 4, 'Good headphones, slight bass boost.'),
    (3,  2, 5, 'Perfect laptop stand, sturdy and adjustable.'),
    (5,  3, 4, 'Great running shoes, true to size.'),
    (7,  6, 5, 'Very warm winter jacket, worth the price.'),
    (9,  8, 5, 'Best Python reference I own.'),
    (10, 9, 4, 'Good read for experienced devs.'),
    (11, 4, 3, 'Coffee maker is decent but takes long to brew.'),
    (14,13, 5, 'Amazing camping tent, easy to set up.'),
    (1, 14, 5, 'These headphones changed my work-from-home life.')
ON CONFLICT DO NOTHING;
