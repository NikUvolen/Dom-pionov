"""Baseline for a new kiosk database."""

from alembic import op

revision = "20261213_kiosk"
down_revision = None


def upgrade():
    op.execute("""CREATE TABLE bouquet_templates (
    id SERIAL NOT NULL,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    photo_url TEXT,
    published BOOLEAN NOT NULL,
    PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE flower_varieties (
    id SERIAL NOT NULL,
    code VARCHAR(100) NOT NULL,
    name VARCHAR(200) NOT NULL,
    color_group VARCHAR(100) NOT NULL,
    description TEXT,
    photo_url TEXT,
    unit_price NUMERIC(12, 2) NOT NULL,
    priority BOOLEAN NOT NULL,
    active BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    CHECK (unit_price >= 0),
    UNIQUE (code)
)""")
    op.execute("""CREATE TABLE loyalty_rules (
    id SERIAL NOT NULL,
    min_orders INTEGER NOT NULL,
    discount_percent NUMERIC(5, 2) NOT NULL,
    PRIMARY KEY (id),
    CHECK (min_orders >= 0 AND discount_percent BETWEEN 0 AND 100),
    UNIQUE (min_orders)
)""")
    op.execute("""CREATE TABLE materials (
    id SERIAL NOT NULL,
    code VARCHAR(100) NOT NULL,
    name VARCHAR(200) NOT NULL,
    kind VARCHAR(100) NOT NULL,
    color VARCHAR(100) NOT NULL,
    unit VARCHAR(30) NOT NULL,
    unit_price NUMERIC(12, 2) NOT NULL,
    stock NUMERIC(12, 3) NOT NULL,
    active BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    CHECK (unit_price >= 0 AND stock >= 0),
    UNIQUE (code)
)""")
    op.execute("""CREATE TABLE plots (
    id SERIAL NOT NULL,
    code VARCHAR(100) NOT NULL,
    name VARCHAR(200) NOT NULL,
    note TEXT,
    PRIMARY KEY (id),
    UNIQUE (code)
)""")
    op.execute("""CREATE TABLE season_plans (
    id SERIAL NOT NULL,
    year INTEGER NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    planned_revenue NUMERIC(12, 2) NOT NULL,
    PRIMARY KEY (id),
    CHECK (start_date <= end_date AND planned_revenue >= 0),
    UNIQUE (year)
)""")
    op.execute("""CREATE TABLE users (
    id SERIAL NOT NULL,
    phone VARCHAR(32) NOT NULL,
    name VARCHAR(200) NOT NULL,
    password_hash VARCHAR(256),
    telegram_id BIGINT,
    role VARCHAR(20) NOT NULL,
    is_active BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    CHECK (role IN ('BUYER','SELLER')),
    UNIQUE (phone),
    UNIQUE (telegram_id)
)""")
    op.execute("""CREATE TABLE bouquet_template_flowers (
    id SERIAL NOT NULL,
    template_id INTEGER NOT NULL,
    variety_id INTEGER NOT NULL,
    stage VARCHAR(10) NOT NULL,
    quantity INTEGER NOT NULL,
    PRIMARY KEY (id),
    CHECK (stage IN ('BUD','OPEN') AND quantity > 0),
    UNIQUE (template_id, variety_id, stage),
    FOREIGN KEY(template_id) REFERENCES bouquet_templates (id) ON DELETE CASCADE,
    FOREIGN KEY(variety_id) REFERENCES flower_varieties (id)
)""")
    op.execute("""CREATE TABLE bouquet_template_materials (
    id SERIAL NOT NULL,
    template_id INTEGER NOT NULL,
    material_id INTEGER NOT NULL,
    quantity NUMERIC(12, 3) NOT NULL,
    PRIMARY KEY (id),
    CHECK (quantity > 0),
    UNIQUE (template_id, material_id),
    FOREIGN KEY(template_id) REFERENCES bouquet_templates (id) ON DELETE CASCADE,
    FOREIGN KEY(material_id) REFERENCES materials (id)
)""")
    op.execute("""CREATE TABLE bushes (
    id SERIAL NOT NULL,
    code VARCHAR(100) NOT NULL,
    plot_id INTEGER NOT NULL,
    variety_id INTEGER NOT NULL,
    x_norm NUMERIC(7, 6) NOT NULL,
    y_norm NUMERIC(7, 6) NOT NULL,
    is_active BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    CHECK (x_norm BETWEEN 0 AND 1 AND y_norm BETWEEN 0 AND 1),
    UNIQUE (code),
    FOREIGN KEY(plot_id) REFERENCES plots (id),
    FOREIGN KEY(variety_id) REFERENCES flower_varieties (id)
)""")
    op.execute("""CREATE TABLE customers (
    id SERIAL NOT NULL,
    user_id INTEGER,
    name VARCHAR(200) NOT NULL,
    phone VARCHAR(32) NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (user_id),
    FOREIGN KEY(user_id) REFERENCES users (id),
    UNIQUE (phone)
)""")
    op.execute("""CREATE TABLE material_movements (
    id SERIAL NOT NULL,
    material_id INTEGER NOT NULL,
    operation_kind VARCHAR(20) NOT NULL,
    quantity NUMERIC(12, 3) NOT NULL,
    moved_on DATE NOT NULL,
    comment TEXT,
    PRIMARY KEY (id),
    CHECK (quantity > 0),
    CHECK (operation_kind IN ('IN','OUT')),
    FOREIGN KEY(material_id) REFERENCES materials (id)
)""")
    op.execute("""CREATE TABLE user_sessions (
    id SERIAL NOT NULL,
    user_id INTEGER NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    revoked BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (token_hash)
)""")
    op.execute("""CREATE TABLE cut_batches (
    id SERIAL NOT NULL,
    variety_id INTEGER NOT NULL,
    bush_id INTEGER,
    stage VARCHAR(10) NOT NULL,
    cut_date DATE NOT NULL,
    initial_qty INTEGER NOT NULL,
    stock INTEGER NOT NULL,
    PRIMARY KEY (id),
    CHECK (stage IN ('BUD','OPEN')),
    CHECK (initial_qty > 0 AND stock >= 0 AND stock <= initial_qty),
    FOREIGN KEY(variety_id) REFERENCES flower_varieties (id),
    FOREIGN KEY(bush_id) REFERENCES bushes (id)
)""")
    op.execute("""CREATE INDEX ix_cut_batches_variety_id ON cut_batches (variety_id)""")
    op.execute("""CREATE TABLE orders (
    id SERIAL NOT NULL,
    customer_id INTEGER,
    status VARCHAR(30) NOT NULL,
    is_paid BOOLEAN NOT NULL,
    is_preorder BOOLEAN NOT NULL,
    channel VARCHAR(30) NOT NULL,
    fulfillment VARCHAR(20) NOT NULL,
    desired_date DATE NOT NULL,
    recipient_name VARCHAR(200),
    recipient_phone VARCHAR(32),
    comment TEXT,
    discount_percent NUMERIC(5, 2) NOT NULL,
    discount_amount NUMERIC(12, 2) NOT NULL,
    total NUMERIC(12, 2) NOT NULL,
    photo_url TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    completed_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    CHECK (discount_percent BETWEEN 0 AND 100 AND discount_amount >= 0 AND total >= 0),
    CHECK (status IN ('CREATED','CONFIRMED','ASSEMBLING','ASSEMBLED','DELIVERY_PENDING','COMPLETED','CANCELLED')),
    CHECK (fulfillment IN ('PICKUP','TAXI')),
    FOREIGN KEY(customer_id) REFERENCES customers (id)
)""")
    op.execute("""CREATE INDEX ix_orders_status ON orders (status)""")
    op.execute("""CREATE TABLE flower_write_offs (
    id SERIAL NOT NULL,
    batch_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    reason TEXT NOT NULL,
    write_off_date DATE NOT NULL,
    PRIMARY KEY (id),
    CHECK (quantity > 0),
    FOREIGN KEY(batch_id) REFERENCES cut_batches (id)
)""")
    op.execute("""CREATE TABLE order_items (
    id SERIAL NOT NULL,
    order_id INTEGER NOT NULL,
    kind VARCHAR(30) NOT NULL,
    source VARCHAR(30) NOT NULL,
    template_id INTEGER,
    title_snapshot VARCHAR(200) NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE,
    FOREIGN KEY(template_id) REFERENCES bouquet_templates (id)
)""")
    op.execute("""CREATE TABLE order_item_flowers (
    id SERIAL NOT NULL,
    item_id INTEGER NOT NULL,
    variety_id INTEGER NOT NULL,
    stage VARCHAR(10) NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price_snapshot NUMERIC(12, 2) NOT NULL,
    PRIMARY KEY (id),
    CHECK (stage IN ('BUD','OPEN') AND quantity > 0 AND unit_price_snapshot >= 0),
    FOREIGN KEY(item_id) REFERENCES order_items (id) ON DELETE CASCADE,
    FOREIGN KEY(variety_id) REFERENCES flower_varieties (id)
)""")
    op.execute("""CREATE TABLE order_item_materials (
    id SERIAL NOT NULL,
    item_id INTEGER NOT NULL,
    material_id INTEGER NOT NULL,
    quantity NUMERIC(12, 3) NOT NULL,
    unit_price_snapshot NUMERIC(12, 2) NOT NULL,
    PRIMARY KEY (id),
    CHECK (quantity > 0 AND unit_price_snapshot >= 0),
    FOREIGN KEY(item_id) REFERENCES order_items (id) ON DELETE CASCADE,
    FOREIGN KEY(material_id) REFERENCES materials (id)
)""")


def downgrade():
    op.drop_table("order_item_materials")
    op.drop_table("order_item_flowers")
    op.drop_table("order_items")
    op.drop_table("flower_write_offs")
    op.drop_table("orders")
    op.drop_table("cut_batches")
    op.drop_table("user_sessions")
    op.drop_table("material_movements")
    op.drop_table("customers")
    op.drop_table("bushes")
    op.drop_table("bouquet_template_materials")
    op.drop_table("bouquet_template_flowers")
    op.drop_table("users")
    op.drop_table("season_plans")
    op.drop_table("plots")
    op.drop_table("materials")
    op.drop_table("loyalty_rules")
    op.drop_table("flower_varieties")
    op.drop_table("bouquet_templates")
