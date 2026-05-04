-- =============================================================================
-- Step 2 of 2: Schema + users + grants + full seed data
-- Run connected to textsql_db as the postgres superuser
--
--   psql -U postgres -d textsql_db -f scripts/local_setup.sql
-- =============================================================================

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

-- ── Indexes ───────────────────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_orders_customer_id  ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_created_at   ON orders(created_at);
CREATE INDEX IF NOT EXISTS idx_order_items_order   ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_product ON order_items(product_id);
CREATE INDEX IF NOT EXISTS idx_reviews_product     ON reviews(product_id);

-- ── Read-only user ─────────────────────────────────────────────────────────────

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'readonly_user') THEN
        CREATE ROLE readonly_user WITH LOGIN PASSWORD 'readonly_password';
    END IF;
END
$$;

GRANT CONNECT  ON DATABASE textsql_db TO readonly_user;
GRANT USAGE    ON SCHEMA public        TO readonly_user;
GRANT SELECT   ON ALL TABLES IN SCHEMA public TO readonly_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO readonly_user;

-- ── Seed data — Categories (10) ───────────────────────────────────────────────

TRUNCATE reviews, order_items, orders, products, customers, categories
    RESTART IDENTITY CASCADE;

INSERT INTO categories (name) VALUES
    ('Electronics'),
    ('Clothing'),
    ('Books'),
    ('Home & Kitchen'),
    ('Sports & Outdoors'),
    ('Beauty & Personal Care'),
    ('Toys & Games'),
    ('Automotive'),
    ('Garden & Outdoor'),
    ('Office Supplies');

-- ── Seed data — Products (80) ─────────────────────────────────────────────────

INSERT INTO products (name, category_id, price, stock_quantity, created_at) VALUES
-- Electronics (cat 1)
('Wireless Noise-Cancelling Headphones',  1, 199.99, 120, NOW() - INTERVAL '400 days'),
('True Wireless Earbuds',                 1,  79.99, 350, NOW() - INTERVAL '380 days'),
('Bluetooth Speaker Portable',            1,  59.99, 280, NOW() - INTERVAL '360 days'),
('USB-C 7-in-1 Hub',                      1,  45.00, 400, NOW() - INTERVAL '350 days'),
('Mechanical Keyboard TKL',               1, 129.00, 175, NOW() - INTERVAL '340 days'),
('Ergonomic Wireless Mouse',              1,  49.99, 260, NOW() - INTERVAL '330 days'),
('27" 4K IPS Monitor',                    1, 449.00,  60, NOW() - INTERVAL '320 days'),
('Laptop Stand Aluminium',                1,  42.00, 300, NOW() - INTERVAL '310 days'),
('65W GaN USB-C Charger',                 1,  35.00, 500, NOW() - INTERVAL '300 days'),
('Webcam 1080p HD',                       1,  69.99, 220, NOW() - INTERVAL '290 days'),
('Smart LED Strip 5m',                    1,  29.99, 600, NOW() - INTERVAL '280 days'),
('Portable Power Bank 20000mAh',          1,  39.99, 310, NOW() - INTERVAL '270 days'),
('Smartwatch Fitness Tracker',            1, 149.99,  90, NOW() - INTERVAL '260 days'),
('Wireless Charging Pad 15W',             1,  25.00, 450, NOW() - INTERVAL '250 days'),
('E-Reader 6-inch',                       1, 119.99,  80, NOW() - INTERVAL '240 days'),
-- Clothing (cat 2)
('Classic White Oxford Shirt',            2,  34.99, 400, NOW() - INTERVAL '400 days'),
('Slim-Fit Chinos Navy',                  2,  44.99, 350, NOW() - INTERVAL '390 days'),
('Merino Wool Sweater',                   2,  89.99, 150, NOW() - INTERVAL '380 days'),
('Waterproof Hiking Jacket',              2, 149.00, 100, NOW() - INTERVAL '370 days'),
('Athletic Jogger Pants',                 2,  39.99, 280, NOW() - INTERVAL '360 days'),
('Compression Running Shorts',            2,  24.99, 500, NOW() - INTERVAL '350 days'),
('Thermal Base Layer Top',                2,  29.99, 200, NOW() - INTERVAL '340 days'),
('Linen Summer Dress',                    2,  54.99, 170, NOW() - INTERVAL '330 days'),
('Puffer Vest Lightweight',               2,  69.99, 130, NOW() - INTERVAL '320 days'),
('Cashmere Blend Scarf',                  2,  49.99, 220, NOW() - INTERVAL '310 days'),
-- Books (cat 3)
('Python Crash Course 3rd Ed',            3,  39.99,  90, NOW() - INTERVAL '400 days'),
('Designing Data-Intensive Apps',         3,  54.99,  75, NOW() - INTERVAL '390 days'),
('The Pragmatic Programmer 20th Ed',      3,  49.99,  80, NOW() - INTERVAL '380 days'),
('Clean Architecture',                    3,  44.99,  85, NOW() - INTERVAL '370 days'),
('Refactoring 2nd Edition',               3,  49.99,  70, NOW() - INTERVAL '360 days'),
('SQL Performance Explained',             3,  34.99,  60, NOW() - INTERVAL '350 days'),
('The Art of Unix Programming',           3,  29.99,  55, NOW() - INTERVAL '340 days'),
('Kubernetes in Action 2nd Ed',           3,  59.99,  65, NOW() - INTERVAL '330 days'),
('Staff Engineer',                        3,  39.99,  80, NOW() - INTERVAL '320 days'),
('System Design Interview Vol 2',         3,  44.99,  95, NOW() - INTERVAL '310 days'),
-- Home & Kitchen (cat 4)
('Pour-Over Coffee Set',                  4,  49.99,  90, NOW() - INTERVAL '400 days'),
('Stainless Steel Blender 1000W',         4,  79.99,  80, NOW() - INTERVAL '390 days'),
('Cast Iron Skillet 12-inch',             4,  54.99, 100, NOW() - INTERVAL '380 days'),
('French Press 1L',                       4,  34.99, 120, NOW() - INTERVAL '370 days'),
('Bamboo Cutting Board Set',              4,  29.99, 200, NOW() - INTERVAL '360 days'),
('Instant Pot Duo 6Qt',                   4, 119.99,  60, NOW() - INTERVAL '350 days'),
('Ceramic Non-Stick Pan 28cm',            4,  44.99, 140, NOW() - INTERVAL '340 days'),
('Vacuum Insulated Water Bottle 1L',      4,  24.99, 450, NOW() - INTERVAL '330 days'),
('Kitchen Scale Digital',                 4,  19.99, 300, NOW() - INTERVAL '320 days'),
('Silicone Baking Mat Set',               4,  14.99, 350, NOW() - INTERVAL '310 days'),
-- Sports & Outdoors (cat 5)
('Trail Running Shoes',                   5,  99.99, 130, NOW() - INTERVAL '400 days'),
('Yoga Mat Premium 6mm',                  5,  34.99, 280, NOW() - INTERVAL '390 days'),
('Resistance Band Set 5pcs',              5,  19.99, 600, NOW() - INTERVAL '380 days'),
('Adjustable Dumbbell 24kg',              5, 189.00,  40, NOW() - INTERVAL '370 days'),
('Foam Roller High-Density',              5,  22.99, 350, NOW() - INTERVAL '360 days'),
('Camping Hammock Ultralight',            5,  49.99, 160, NOW() - INTERVAL '350 days'),
('Hydration Running Vest',                5,  64.99,  90, NOW() - INTERVAL '340 days'),
('GPS Sports Watch',                      5, 249.99,  50, NOW() - INTERVAL '330 days'),
('Jump Rope Speed Cable',                 5,  14.99, 700, NOW() - INTERVAL '320 days'),
('Pull-Up Bar Doorway',                   5,  39.99, 200, NOW() - INTERVAL '310 days'),
-- Beauty & Personal Care (cat 6)
('Vitamin C Serum 30ml',                  6,  24.99, 400, NOW() - INTERVAL '400 days'),
('Hyaluronic Acid Moisturizer',           6,  19.99, 500, NOW() - INTERVAL '390 days'),
('SPF 50 Sunscreen 100ml',                6,  14.99, 600, NOW() - INTERVAL '380 days'),
('Retinol Night Cream',                   6,  29.99, 300, NOW() - INTERVAL '370 days'),
('Charcoal Face Mask',                    6,   9.99, 800, NOW() - INTERVAL '360 days'),
-- Toys & Games (cat 7)
('LEGO Architecture Set 1000pcs',         7,  89.99,  70, NOW() - INTERVAL '400 days'),
('Strategy Board Game',                   7,  44.99, 120, NOW() - INTERVAL '390 days'),
('Remote Control Car Offroad',            7,  59.99,  80, NOW() - INTERVAL '380 days'),
('Educational Coding Robot',              7,  79.99,  55, NOW() - INTERVAL '370 days'),
('Magnetic Building Tiles 60pcs',         7,  39.99, 150, NOW() - INTERVAL '360 days'),
-- Automotive (cat 8)
('Car Phone Mount Magnetic',              8,  18.99, 600, NOW() - INTERVAL '400 days'),
('Dash Cam 4K Front & Rear',              8, 129.99,  80, NOW() - INTERVAL '390 days'),
('Portable Tyre Inflator',                8,  44.99, 150, NOW() - INTERVAL '380 days'),
('Car Vacuum Cordless',                   8,  39.99, 180, NOW() - INTERVAL '370 days'),
('Seat Gap Organiser',                    8,  12.99, 700, NOW() - INTERVAL '360 days'),
-- Garden & Outdoor (cat 9)
('Raised Garden Bed Cedar 4x4',           9,  79.99,  50, NOW() - INTERVAL '400 days'),
('Drip Irrigation Kit 50 Plants',         9,  34.99, 120, NOW() - INTERVAL '390 days'),
('Stainless Pruning Shears',              9,  19.99, 300, NOW() - INTERVAL '380 days'),
('Solar Garden Lights 8-pack',            9,  29.99, 250, NOW() - INTERVAL '370 days'),
('Compost Bin 60L',                       9,  44.99,  80, NOW() - INTERVAL '360 days'),
-- Office Supplies (cat 10)
('Ergonomic Lumbar Support Cushion',     10,  34.99, 250, NOW() - INTERVAL '400 days'),
('Dual Monitor Arm Desk Mount',          10,  59.99, 110, NOW() - INTERVAL '390 days'),
('Wireless Desk Organiser Charging',     10,  49.99, 160, NOW() - INTERVAL '380 days'),
('Whiteboard 90x60cm',                   10,  39.99, 130, NOW() - INTERVAL '370 days'),
('Paper Shredder Cross-Cut 8 Sheet',     10,  69.99,  75, NOW() - INTERVAL '360 days');

-- ── Seed data — Customers (200) ───────────────────────────────────────────────

INSERT INTO customers (name, email, city, country, created_at) VALUES
('Alice Johnson',       'alice.johnson@example.com',     'New York',       'US', NOW() - INTERVAL '730 days'),
('Bob Smith',           'bob.smith@example.com',         'Los Angeles',    'US', NOW() - INTERVAL '720 days'),
('Carol Williams',      'carol.williams@example.com',    'Chicago',        'US', NOW() - INTERVAL '710 days'),
('David Brown',         'david.brown@example.com',       'Houston',        'US', NOW() - INTERVAL '700 days'),
('Eva Martinez',        'eva.martinez@example.com',      'Phoenix',        'US', NOW() - INTERVAL '690 days'),
('Frank Wilson',        'frank.wilson@example.com',      'Toronto',        'CA', NOW() - INTERVAL '680 days'),
('Grace Lee',           'grace.lee@example.com',         'Vancouver',      'CA', NOW() - INTERVAL '670 days'),
('Henry Taylor',        'henry.taylor@example.com',      'London',         'GB', NOW() - INTERVAL '660 days'),
('Isabelle Moore',      'isabelle.moore@example.com',    'Paris',          'FR', NOW() - INTERVAL '650 days'),
('Jack Anderson',       'jack.anderson@example.com',     'Berlin',         'DE', NOW() - INTERVAL '640 days'),
('Karen Thomas',        'karen.thomas@example.com',      'Sydney',         'AU', NOW() - INTERVAL '630 days'),
('Liam Jackson',        'liam.jackson@example.com',      'Melbourne',      'AU', NOW() - INTERVAL '620 days'),
('Mia White',           'mia.white@example.com',         'Boston',         'US', NOW() - INTERVAL '610 days'),
('Noah Harris',         'noah.harris@example.com',       'Seattle',        'US', NOW() - INTERVAL '600 days'),
('Olivia Martin',       'olivia.martin@example.com',     'Denver',         'US', NOW() - INTERVAL '590 days'),
('Peter Garcia',        'peter.garcia@example.com',      'San Francisco',  'US', NOW() - INTERVAL '580 days'),
('Quinn Robinson',      'quinn.robinson@example.com',    'Austin',         'US', NOW() - INTERVAL '570 days'),
('Rachel Clark',        'rachel.clark@example.com',      'Portland',       'US', NOW() - INTERVAL '560 days'),
('Sam Lewis',           'sam.lewis@example.com',         'Atlanta',        'US', NOW() - INTERVAL '550 days'),
('Tina Walker',         'tina.walker@example.com',       'Miami',          'US', NOW() - INTERVAL '540 days'),
('Umar Hall',           'umar.hall@example.com',         'Dallas',         'US', NOW() - INTERVAL '530 days'),
('Victoria Allen',      'victoria.allen@example.com',    'Minneapolis',    'US', NOW() - INTERVAL '520 days'),
('William Young',       'william.young@example.com',     'Detroit',        'US', NOW() - INTERVAL '510 days'),
('Xena Hernandez',      'xena.hernandez@example.com',   'Nashville',      'US', NOW() - INTERVAL '500 days'),
('Yusuf King',          'yusuf.king@example.com',        'Charlotte',      'US', NOW() - INTERVAL '490 days'),
('Zoe Wright',          'zoe.wright@example.com',        'Columbus',       'US', NOW() - INTERVAL '480 days'),
('Aaron Scott',         'aaron.scott@example.com',       'Indianapolis',   'US', NOW() - INTERVAL '470 days'),
('Bella Torres',        'bella.torres@example.com',      'San Jose',       'US', NOW() - INTERVAL '460 days'),
('Carlos Nguyen',       'carlos.nguyen@example.com',     'San Diego',      'US', NOW() - INTERVAL '450 days'),
('Diana Hill',          'diana.hill@example.com',        'Jacksonville',   'US', NOW() - INTERVAL '440 days'),
('Ethan Rivera',        'ethan.rivera@example.com',      'San Antonio',    'US', NOW() - INTERVAL '430 days'),
('Fatima Campbell',     'fatima.campbell@example.com',   'Fort Worth',     'US', NOW() - INTERVAL '420 days'),
('George Mitchell',     'george.mitchell@example.com',   'Memphis',        'US', NOW() - INTERVAL '410 days'),
('Hannah Roberts',      'hannah.roberts@example.com',    'Baltimore',      'US', NOW() - INTERVAL '400 days'),
('Ivan Carter',         'ivan.carter@example.com',       'Louisville',     'US', NOW() - INTERVAL '390 days'),
('Julia Phillips',      'julia.phillips@example.com',    'Milwaukee',      'US', NOW() - INTERVAL '380 days'),
('Kevin Evans',         'kevin.evans@example.com',       'Albuquerque',    'US', NOW() - INTERVAL '370 days'),
('Laura Turner',        'laura.turner@example.com',      'Tucson',         'US', NOW() - INTERVAL '360 days'),
('Marcus Collins',      'marcus.collins@example.com',    'Fresno',         'US', NOW() - INTERVAL '350 days'),
('Nina Edwards',        'nina.edwards@example.com',      'Sacramento',     'US', NOW() - INTERVAL '340 days'),
('Oscar Stewart',       'oscar.stewart@example.com',     'Mesa',           'US', NOW() - INTERVAL '330 days'),
('Priya Sanchez',       'priya.sanchez@example.com',     'Kansas City',    'US', NOW() - INTERVAL '320 days'),
('Ryan Morris',         'ryan.morris@example.com',       'Colorado Spgs',  'US', NOW() - INTERVAL '310 days'),
('Sofia Rogers',        'sofia.rogers@example.com',      'Raleigh',        'US', NOW() - INTERVAL '300 days'),
('Tyler Reed',          'tyler.reed@example.com',        'Omaha',          'US', NOW() - INTERVAL '290 days'),
('Uma Cook',            'uma.cook@example.com',          'Long Beach',     'US', NOW() - INTERVAL '280 days'),
('Vera Morgan',         'vera.morgan@example.com',       'Virginia Beach', 'US', NOW() - INTERVAL '270 days'),
('Wesley Bell',         'wesley.bell@example.com',       'Oakland',        'US', NOW() - INTERVAL '260 days'),
('Xiomara Murphy',      'xiomara.murphy@example.com',    'Tampa',          'US', NOW() - INTERVAL '250 days'),
('Yasmin Bailey',       'yasmin.bailey@example.com',     'New Orleans',    'US', NOW() - INTERVAL '240 days'),
('Zachary Rivera',      'zachary.rivera@example.com',    'Arlington',      'US', NOW() - INTERVAL '230 days'),
-- International customers
('Amelia Clarke',       'amelia.clarke@example.com',     'Manchester',     'GB', NOW() - INTERVAL '730 days'),
('Benjamin Davies',     'benjamin.davies@example.com',   'Birmingham',     'GB', NOW() - INTERVAL '720 days'),
('Charlotte Evans',     'charlotte.evans@example.com',   'Leeds',          'GB', NOW() - INTERVAL '710 days'),
('Daniel Hughes',       'daniel.hughes@example.com',     'Edinburgh',      'GB', NOW() - INTERVAL '700 days'),
('Eleanor Price',       'eleanor.price@example.com',     'Bristol',        'GB', NOW() - INTERVAL '690 days'),
('Francois Dupont',     'francois.dupont@example.com',   'Lyon',           'FR', NOW() - INTERVAL '680 days'),
('Gabrielle Martin',    'gabrielle.martin@example.com',  'Marseille',      'FR', NOW() - INTERVAL '670 days'),
('Hugo Bernard',        'hugo.bernard@example.com',      'Toulouse',       'FR', NOW() - INTERVAL '660 days'),
('Ingrid Weber',        'ingrid.weber@example.com',      'Munich',         'DE', NOW() - INTERVAL '650 days'),
('Jonas Müller',        'jonas.muller@example.com',      'Hamburg',        'DE', NOW() - INTERVAL '640 days'),
('Katja Schneider',     'katja.schneider@example.com',   'Frankfurt',      'DE', NOW() - INTERVAL '630 days'),
('Lars Fischer',        'lars.fischer@example.com',      'Cologne',        'DE', NOW() - INTERVAL '620 days'),
('Maria Santos',        'maria.santos@example.com',      'São Paulo',      'BR', NOW() - INTERVAL '610 days'),
('Nicolas Oliveira',    'nicolas.oliveira@example.com',  'Rio de Janeiro', 'BR', NOW() - INTERVAL '600 days'),
('Camila Costa',        'camila.costa@example.com',      'Brasília',       'BR', NOW() - INTERVAL '590 days'),
('Raj Patel',           'raj.patel@example.com',         'Mumbai',         'IN', NOW() - INTERVAL '580 days'),
('Priyanka Sharma',     'priyanka.sharma@example.com',   'Delhi',          'IN', NOW() - INTERVAL '570 days'),
('Arjun Kumar',         'arjun.kumar@example.com',       'Bangalore',      'IN', NOW() - INTERVAL '560 days'),
('Yuki Tanaka',         'yuki.tanaka@example.com',       'Tokyo',          'JP', NOW() - INTERVAL '550 days'),
('Hana Yamamoto',       'hana.yamamoto@example.com',     'Osaka',          'JP', NOW() - INTERVAL '540 days'),
('Kenji Sato',          'kenji.sato@example.com',        'Kyoto',          'JP', NOW() - INTERVAL '530 days'),
('Min-jun Lee',         'minjun.lee@example.com',        'Seoul',          'KR', NOW() - INTERVAL '520 days'),
('Ji-yeon Park',        'jiyeon.park@example.com',       'Busan',          'KR', NOW() - INTERVAL '510 days'),
('Wei Zhang',           'wei.zhang@example.com',         'Beijing',        'CN', NOW() - INTERVAL '500 days'),
('Fang Liu',            'fang.liu@example.com',          'Shanghai',       'CN', NOW() - INTERVAL '490 days'),
('Mei Chen',            'mei.chen@example.com',          'Shenzhen',       'CN', NOW() - INTERVAL '480 days'),
('Ahmed Hassan',        'ahmed.hassan@example.com',      'Cairo',          'EG', NOW() - INTERVAL '470 days'),
('Fatou Diallo',        'fatou.diallo@example.com',      'Dakar',          'SN', NOW() - INTERVAL '460 days'),
('Chioma Okafor',       'chioma.okafor@example.com',     'Lagos',          'NG', NOW() - INTERVAL '450 days'),
('Emeka Eze',           'emeka.eze@example.com',         'Abuja',          'NG', NOW() - INTERVAL '440 days'),
('Juan Carlos Ruiz',    'juancarlos.ruiz@example.com',   'Madrid',         'ES', NOW() - INTERVAL '430 days'),
('Ana García',          'ana.garcia@example.com',        'Barcelona',      'ES', NOW() - INTERVAL '420 days'),
('Marco Rossi',         'marco.rossi@example.com',       'Rome',           'IT', NOW() - INTERVAL '410 days'),
('Giulia Ferrari',      'giulia.ferrari@example.com',    'Milan',          'IT', NOW() - INTERVAL '400 days'),
('Luca Conti',          'luca.conti@example.com',        'Naples',         'IT', NOW() - INTERVAL '390 days'),
('Erik Andersen',       'erik.andersen@example.com',     'Copenhagen',     'DK', NOW() - INTERVAL '380 days'),
('Astrid Nielsen',      'astrid.nielsen@example.com',    'Aarhus',         'DK', NOW() - INTERVAL '370 days'),
('Bjorn Larsson',       'bjorn.larsson@example.com',     'Stockholm',      'SE', NOW() - INTERVAL '360 days'),
('Sigrid Johansson',    'sigrid.johansson@example.com',  'Gothenburg',     'SE', NOW() - INTERVAL '350 days'),
('Piotr Nowak',         'piotr.nowak@example.com',       'Warsaw',         'PL', NOW() - INTERVAL '340 days'),
('Anna Kowalska',       'anna.kowalska@example.com',     'Krakow',         'PL', NOW() - INTERVAL '330 days'),
('Mehmet Yilmaz',       'mehmet.yilmaz@example.com',     'Istanbul',       'TR', NOW() - INTERVAL '320 days'),
('Zeynep Kaya',         'zeynep.kaya@example.com',       'Ankara',         'TR', NOW() - INTERVAL '310 days'),
('Aleksandr Petrov',    'aleksandr.petrov@example.com',  'Moscow',         'RU', NOW() - INTERVAL '300 days'),
('Natasha Ivanova',     'natasha.ivanova@example.com',   'St Petersburg',  'RU', NOW() - INTERVAL '290 days'),
('Omar Khalid',         'omar.khalid@example.com',       'Dubai',          'AE', NOW() - INTERVAL '280 days'),
('Layla Ahmed',         'layla.ahmed@example.com',       'Abu Dhabi',      'AE', NOW() - INTERVAL '270 days'),
('Nadia El-Amin',       'nadia.elamin@example.com',      'Casablanca',     'MA', NOW() - INTERVAL '260 days'),
('Carlos Mendoza',      'carlos.mendoza@example.com',    'Mexico City',    'MX', NOW() - INTERVAL '250 days'),
('Sofia Herrera',       'sofia.herrera@example.com',     'Guadalajara',    'MX', NOW() - INTERVAL '240 days'),
-- More US customers
('Adrian Foster',       'adrian.foster@example.com',     'Philadelphia',   'US', NOW() - INTERVAL '365 days'),
('Brianna Cox',         'brianna.cox@example.com',       'Phoenix',        'US', NOW() - INTERVAL '355 days'),
('Connor Ward',         'connor.ward@example.com',       'San Antonio',    'US', NOW() - INTERVAL '345 days'),
('Daphne Simmons',      'daphne.simmons@example.com',    'San Diego',      'US', NOW() - INTERVAL '335 days'),
('Eli Jordan',          'eli.jordan@example.com',        'Dallas',         'US', NOW() - INTERVAL '325 days'),
('Felicity Warren',     'felicity.warren@example.com',   'Jacksonville',   'US', NOW() - INTERVAL '315 days'),
('Gideon Patterson',    'gideon.patterson@example.com',  'Austin',         'US', NOW() - INTERVAL '305 days'),
('Harriet Gonzalez',    'harriet.gonzalez@example.com',  'Fort Worth',     'US', NOW() - INTERVAL '295 days'),
('Ignacio Hudson',      'ignacio.hudson@example.com',    'San Jose',       'US', NOW() - INTERVAL '285 days'),
('Jasmine Diaz',        'jasmine.diaz@example.com',      'Columbus',       'US', NOW() - INTERVAL '275 days'),
('Kendall Webb',        'kendall.webb@example.com',      'Charlotte',      'US', NOW() - INTERVAL '265 days'),
('Lennon Ruiz',         'lennon.ruiz@example.com',       'Indianapolis',   'US', NOW() - INTERVAL '255 days'),
('Margot Long',         'margot.long@example.com',       'San Francisco',  'US', NOW() - INTERVAL '245 days'),
('Nolan Hughes',        'nolan.hughes@example.com',      'Seattle',        'US', NOW() - INTERVAL '235 days'),
('Ophelia Price',       'ophelia.price@example.com',     'Denver',         'US', NOW() - INTERVAL '225 days'),
('Preston Gray',        'preston.gray@example.com',      'Boston',         'US', NOW() - INTERVAL '215 days'),
('Roselyn Myers',       'roselyn.myers@example.com',     'Nashville',      'US', NOW() - INTERVAL '205 days'),
('Sterling James',      'sterling.james@example.com',    'Baltimore',      'US', NOW() - INTERVAL '195 days'),
('Tabitha Watson',      'tabitha.watson@example.com',    'Memphis',        'US', NOW() - INTERVAL '185 days'),
('Ulysses Brooks',      'ulysses.brooks@example.com',    'Louisville',     'US', NOW() - INTERVAL '175 days'),
('Vanessa Kelly',       'vanessa.kelly@example.com',     'Portland',       'US', NOW() - INTERVAL '165 days'),
('Walter Sanders',      'walter.sanders@example.com',    'Las Vegas',      'US', NOW() - INTERVAL '155 days'),
('Xiulan Price',        'xiulan.price@example.com',      'Sacramento',     'US', NOW() - INTERVAL '145 days'),
('Yolanda Coleman',     'yolanda.coleman@example.com',   'Oakland',        'US', NOW() - INTERVAL '135 days'),
('Zachariah Jenkins',   'zachariah.jenkins@example.com', 'Tulsa',          'US', NOW() - INTERVAL '125 days'),
('Abigail Wood',        'abigail.wood@example.com',      'Minneapolis',    'US', NOW() - INTERVAL '115 days'),
('Benjamin Barnes',     'benjamin.barnes@example.com',   'Tampa',          'US', NOW() - INTERVAL '105 days'),
('Chloe Ross',          'chloe.ross@example.com',        'Arlington',      'US', NOW() - INTERVAL '95 days'),
('Dominic Henderson',   'dominic.henderson@example.com', 'New Orleans',    'US', NOW() - INTERVAL '85 days'),
('Elise Coleman',       'elise.coleman@example.com',     'Wichita',        'US', NOW() - INTERVAL '75 days'),
('Finnegan Butler',     'finnegan.butler@example.com',   'Bakersfield',    'US', NOW() - INTERVAL '65 days'),
('Georgia Simmons',     'georgia.simmons@example.com',   'Aurora',         'US', NOW() - INTERVAL '55 days'),
('Holden Foster',       'holden.foster@example.com',     'Anaheim',        'US', NOW() - INTERVAL '45 days'),
('Imani Russell',       'imani.russell@example.com',     'Santa Ana',      'US', NOW() - INTERVAL '35 days'),
('Jerome Griffin',      'jerome.griffin@example.com',    'Corpus Christi', 'US', NOW() - INTERVAL '25 days'),
('Kira Diaz',           'kira.diaz@example.com',         'Riverside',      'US', NOW() - INTERVAL '20 days'),
('Leo Flores',          'leo.flores@example.com',        'Lexington',      'US', NOW() - INTERVAL '15 days'),
('Maya Washington',     'maya.washington@example.com',   'Stockton',       'US', NOW() - INTERVAL '10 days'),
-- Canada extras
('Nathan Kim',          'nathan.kim@example.com',        'Calgary',        'CA', NOW() - INTERVAL '200 days'),
('Olivia Tremblay',     'olivia.tremblay@example.com',   'Montreal',       'CA', NOW() - INTERVAL '190 days'),
('Philippe Gagnon',     'philippe.gagnon@example.com',   'Quebec City',    'CA', NOW() - INTERVAL '180 days'),
('Renee Bouchard',      'renee.bouchard@example.com',    'Ottawa',         'CA', NOW() - INTERVAL '170 days'),
-- Australia extras
('Sean Murphy',         'sean.murphy@example.com',       'Brisbane',       'AU', NOW() - INTERVAL '200 days'),
('Tara O''Brien',       'tara.obrien@example.com',       'Perth',          'AU', NOW() - INTERVAL '190 days'),
-- More internationals
('Hiroshi Nakamura',    'hiroshi.nakamura@example.com',  'Nagoya',         'JP', NOW() - INTERVAL '180 days'),
('Lin Wei',             'lin.wei@example.com',           'Chengdu',        'CN', NOW() - INTERVAL '170 days'),
('Sunita Rao',          'sunita.rao@example.com',        'Chennai',        'IN', NOW() - INTERVAL '160 days'),
('Vikram Singh',        'vikram.singh@example.com',      'Pune',           'IN', NOW() - INTERVAL '150 days'),
('Yara Hassan',         'yara.hassan@example.com',       'Riyadh',         'SA', NOW() - INTERVAL '140 days'),
('Zaid Al-Farsi',       'zaid.alfarsi@example.com',      'Kuwait City',    'KW', NOW() - INTERVAL '130 days'),
('Ayasha Redcloud',     'ayasha.redcloud@example.com',   'Albuquerque',    'US', NOW() - INTERVAL '120 days'),
('Brennan Wolfe',       'brennan.wolfe@example.com',     'Boise',          'US', NOW() - INTERVAL '110 days'),
('Celeste Fontaine',    'celeste.fontaine@example.com',  'New Orleans',    'US', NOW() - INTERVAL '100 days'),
('Dashiell Cross',      'dashiell.cross@example.com',    'Salt Lake City', 'US', NOW() - INTERVAL '90 days'),
('Ember Rhodes',        'ember.rhodes@example.com',      'Richmond',       'US', NOW() - INTERVAL '80 days'),
('Fletcher Stone',      'fletcher.stone@example.com',    'Spokane',        'US', NOW() - INTERVAL '70 days'),
('Gemma Holt',          'gemma.holt@example.com',        'Tacoma',         'US', NOW() - INTERVAL '60 days'),
('Heath Norris',        'heath.norris@example.com',      'Chattanooga',    'US', NOW() - INTERVAL '50 days'),
('Isla Marsh',          'isla.marsh@example.com',        'Knoxville',      'US', NOW() - INTERVAL '40 days'),
('Joss Wilder',         'joss.wilder@example.com',       'Worcester',      'US', NOW() - INTERVAL '30 days'),
('Kenna Blaine',        'kenna.blaine@example.com',      'Greensboro',     'US', NOW() - INTERVAL '22 days'),
('Lachlan Frost',       'lachlan.frost@example.com',     'Adelaide',       'AU', NOW() - INTERVAL '15 days'),
('Madelief Bakker',     'madelief.bakker@example.com',   'Amsterdam',      'NL', NOW() - INTERVAL '10 days'),
('Niels de Vries',      'niels.devries@example.com',     'Rotterdam',      'NL', NOW() - INTERVAL '5 days');

-- ── Seed data — Orders (~650) ─────────────────────────────────────────────────

-- 3 orders per customer = ~600 orders
INSERT INTO orders (customer_id, status, total_amount, created_at, updated_at)
SELECT
    c.id,
    (ARRAY['pending','confirmed','shipped','delivered','delivered','delivered','cancelled'])[
        floor(random()*7+1)::int
    ],
    round((random()*400 + 15)::numeric, 2),
    NOW() - (random() * INTERVAL '730 days'),
    NOW() - (random() * INTERVAL '10 days')
FROM customers c, generate_series(1, 3);

-- Extra orders for top 20 customers
INSERT INTO orders (customer_id, status, total_amount, created_at, updated_at)
SELECT
    c.id,
    (ARRAY['delivered','delivered','shipped','confirmed'])[floor(random()*4+1)::int],
    round((random()*800 + 50)::numeric, 2),
    NOW() - (random() * INTERVAL '365 days'),
    NOW() - (random() * INTERVAL '5 days')
FROM customers c, generate_series(1, 2)
WHERE c.id <= 20;

-- 50 recent orders (last 30 days) — pick from real customer IDs
INSERT INTO orders (customer_id, status, total_amount, created_at, updated_at)
SELECT
    c.id,
    (ARRAY['pending','confirmed','shipped'])[floor(random()*3+1)::int],
    round((random()*250 + 20)::numeric, 2),
    NOW() - (random() * INTERVAL '30 days'),
    NOW() - (random() * INTERVAL '2 days')
FROM (SELECT id FROM customers ORDER BY random() LIMIT 50) c;

-- ── Seed data — Order Items (~1,400) ─────────────────────────────────────────

-- First item on every order — product id and price always from the same row
INSERT INTO order_items (order_id, product_id, quantity, unit_price)
SELECT
    o.id,
    p.id,
    floor(random()*3 + 1)::int,
    p.price
FROM orders o
JOIN LATERAL (SELECT id, price FROM products ORDER BY random() LIMIT 1) p ON true;

-- Second item on 70% of orders
INSERT INTO order_items (order_id, product_id, quantity, unit_price)
SELECT
    o.id,
    p.id,
    floor(random()*2 + 1)::int,
    p.price
FROM orders o
JOIN LATERAL (SELECT id, price FROM products ORDER BY random() LIMIT 1) p ON true
WHERE random() > 0.3;

-- Third item on 30% of orders
INSERT INTO order_items (order_id, product_id, quantity, unit_price)
SELECT
    o.id,
    p.id,
    1,
    p.price
FROM orders o
JOIN LATERAL (SELECT id, price FROM products ORDER BY random() LIMIT 1) p ON true
WHERE random() > 0.7;

-- ── Seed data — Reviews (300) ────────────────────────────────────────────────

INSERT INTO reviews (product_id, customer_id, rating, body, created_at)
SELECT
    p.id,
    c.id,
    floor(random()*5 + 1)::smallint,
    (ARRAY[
        'Absolutely love this product, exceeded all expectations!',
        'Great value for money. Would definitely recommend.',
        'Solid build quality, arrived well packaged.',
        'Works exactly as described. Very satisfied.',
        'Good product overall. Minor issues but nothing deal-breaking.',
        'Average quality for the price. Expected a bit more.',
        'Delivery was fast, product is fine.',
        'Not what I expected but still usable.',
        'Outstanding product! Best purchase I''ve made this year.',
        'The quality is top-notch and it arrived ahead of schedule.',
        'Five stars without hesitation. Will buy again.',
        'Good but could be improved in a couple of areas.',
        'Exactly what I needed. Simple and effective.',
        'Brilliant product, highly recommend to everyone.',
        'Decent quality but shipping took longer than expected.',
        'Perfect gift idea. Recipient was very happy.',
        'Feels premium and works flawlessly.',
        'A bit pricier than alternatives but worth it.',
        'Would give 6 stars if possible. Truly exceptional.',
        'Satisfied with purchase. Customer service was helpful too.'
    ])[floor(random()*20 + 1)::int],
    NOW() - (random() * INTERVAL '700 days')
FROM generate_series(1, 300) gs
JOIN LATERAL (SELECT id FROM customers ORDER BY random() LIMIT 1) c ON true
JOIN LATERAL (SELECT id FROM products ORDER BY random() LIMIT 1) p ON true;

-- ── Recalculate order totals from actual line items ───────────────────────────

UPDATE orders o
SET total_amount = sub.line_total
FROM (
    SELECT order_id, SUM(quantity * unit_price) AS line_total
    FROM order_items
    GROUP BY order_id
) sub
WHERE o.id = sub.order_id;

-- ── Final row counts ──────────────────────────────────────────────────────────

SELECT tbl, cnt FROM (VALUES
    ('categories',  (SELECT COUNT(*)::int FROM categories)),
    ('products',    (SELECT COUNT(*)::int FROM products)),
    ('customers',   (SELECT COUNT(*)::int FROM customers)),
    ('orders',      (SELECT COUNT(*)::int FROM orders)),
    ('order_items', (SELECT COUNT(*)::int FROM order_items)),
    ('reviews',     (SELECT COUNT(*)::int FROM reviews))
) AS t(tbl, cnt);
