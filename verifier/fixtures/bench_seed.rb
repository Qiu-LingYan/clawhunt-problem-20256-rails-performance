# Deterministic synthetic seed data for the LumenBooks order hub.
# Run through: bin/bench seed functional|benchmark  (SEED_MODE env var).

mode = ENV.fetch("SEED_MODE", "functional")

ActiveRecord::Base.transaction do
  OrderItem.delete_all
  Order.delete_all
  Customer.delete_all
  Product.delete_all

  if mode == "functional"
    now = Time.utc(2026, 2, 1, 8, 0, 0)

    products = [
      [ 1, "BK-0001", "Atlas of Quiet Maps", "Fiction", 1299, 20, true ],
      [ 2, "BK-0002", "Bramble & Fern", "Fiction", 1599, 8, true ],
      [ 3, "BK-0003", "Cinder Road", "Mystery", 999, 50, true ],
      [ 4, "BK-0004", "Data Structures Field Notes", "Technical", 3499, 15, true ],
      [ 5, "BK-0005", "Echoes in the Archive", "Mystery", 1199, 5, true ],
      [ 6, "BK-0006", "Foundations of SQLite", "Technical", 2799, 40, true ],
      [ 7, "BK-0007", "Garden Almanac 2026", "Lifestyle", 1899, 12, true ],
      [ 8, "BK-0008", "Harbor Lights", "Fiction", 899, 0, true ],
      [ 9, "BK-0009", "Ink and Paper", "Lifestyle", 1399, 30, true ],
      [ 10, "BK-0010", "Jade Lantern (Retired)", "Mystery", 1099, 10, false ]
    ]
    Product.insert_all!(products.map do |id, sku, name, category, price, stock, active|
      {
        id: id, sku: sku, name: name, category: category, price_cents: price,
        stock: stock, active: active, created_at: now, updated_at: now
      }
    end)

    customers = [
      [ 1, "Alice Chen", "alice.chen@example.test" ],
      [ 2, "Bruno Silva", "bruno.silva@example.test" ],
      [ 3, "Carla Okafor", "carla.okafor@example.test" ]
    ]
    Customer.insert_all!(customers.map do |id, name, email|
      { id: id, name: name, email: email, created_at: now, updated_at: now }
    end)

    price_by_product = products.to_h { |row| [ row[0], row[4] ] }

    orders = [
      { id: 1, customer_id: 1, status: "paid", created_at: Time.utc(2026, 2, 1, 10, 0, 0), cancelled_at: nil,
        items: [ [ 1, 2 ], [ 3, 1 ] ] },
      { id: 2, customer_id: 2, status: "shipped", created_at: Time.utc(2026, 2, 2, 11, 30, 0), cancelled_at: nil,
        items: [ [ 2, 1 ], [ 4, 1 ] ] },
      { id: 3, customer_id: 1, status: "pending", created_at: Time.utc(2026, 2, 3, 9, 15, 0), cancelled_at: nil,
        items: [ [ 1, 3 ] ] },
      { id: 4, customer_id: 3, status: "cancelled", created_at: Time.utc(2026, 2, 4, 14, 0, 0),
        cancelled_at: Time.utc(2026, 2, 4, 15, 0, 0), items: [ [ 3, 4 ] ] },
      { id: 5, customer_id: 3, status: "paid", created_at: Time.utc(2026, 2, 5, 16, 45, 0), cancelled_at: nil,
        items: [ [ 5, 1 ], [ 7, 2 ] ] }
    ]

    order_rows = []
    item_rows = []
    item_id = 0
    orders.each do |order|
      subtotal = 0
      order[:items].each do |product_id, qty|
        unit_price = price_by_product.fetch(product_id)
        line_total = unit_price * qty
        subtotal += line_total
        item_id += 1
        item_rows << {
          id: item_id, order_id: order[:id], product_id: product_id, quantity: qty,
          unit_price_cents: unit_price, line_total_cents: line_total,
          created_at: order[:created_at], updated_at: order[:created_at]
        }
      end
      tax = (subtotal * 8 + 50) / 100
      order_rows << {
        id: order[:id], customer_id: order[:customer_id], status: order[:status],
        subtotal_cents: subtotal, tax_cents: tax, total_cents: subtotal + tax,
        cancelled_at: order[:cancelled_at], created_at: order[:created_at], updated_at: order[:created_at]
      }
    end

    Order.insert_all!(order_rows)
    OrderItem.insert_all!(item_rows)
  else
    rng = Random.new(20260101)
    categories = %w[Fiction Mystery Technical Lifestyle Science History Children Business]
    product_count = Integer(ENV.fetch("SEED_PRODUCTS", "4000"))
    customer_count = Integer(ENV.fetch("SEED_CUSTOMERS", "60"))
    order_count = Integer(ENV.fetch("SEED_ORDERS", "900"))
    max_items = Integer(ENV.fetch("SEED_MAX_ITEMS", "4"))

    base_time = Time.utc(2026, 1, 1, 0, 0, 0)
    product_rows = (1..product_count).map do |i|
      stock = (i % 20).zero? ? 0 : rng.rand(40..220)
      {
        id: i,
        sku: format("BK-%05d", i),
        name: "Synthetic Title #{format('%05d', i)}",
        category: categories[(i - 1) % categories.length],
        price_cents: rng.rand(499..4999),
        stock: stock,
        active: true,
        created_at: base_time,
        updated_at: base_time
      }
    end
    Product.insert_all!(product_rows)

    customer_rows = (1..customer_count).map do |i|
      {
        id: i,
        name: format("Synthetic Customer %03d", i),
        email: format("customer%03d@example.test", i),
        created_at: base_time,
        updated_at: base_time
      }
    end
    Customer.insert_all!(customer_rows)

    prices = product_rows.to_h { |p| [ p[:id], p[:price_cents] ] }
    statuses = %w[pending paid paid shipped shipped cancelled]
    order_rows = []
    item_rows = []
    item_id = 0
    (1..order_count).each do |oid|
      created_at = base_time + rng.rand(0..(180 * 24 * 3600 - 1))
      status = statuses[rng.rand(statuses.length)]
      items = []
      max_items.times do
        product_id = rng.rand(1..product_count)
        next if items.any? { |x| x[0] == product_id }
        items << [ product_id, rng.rand(1..2) ]
      end
      items = [ [ rng.rand(1..product_count), 1 ] ] if items.empty?

      subtotal = 0
      items.each do |product_id, qty|
        unit_price = prices.fetch(product_id)
        line_total = unit_price * qty
        subtotal += line_total
        item_id += 1
        item_rows << {
          id: item_id, order_id: oid, product_id: product_id, quantity: qty,
          unit_price_cents: unit_price, line_total_cents: line_total,
          created_at: created_at, updated_at: created_at
        }
      end
      tax = (subtotal * 8 + 50) / 100
      order_rows << {
        id: oid, customer_id: rng.rand(1..customer_count), status: status,
        subtotal_cents: subtotal, tax_cents: tax, total_cents: subtotal + tax,
        cancelled_at: status == "cancelled" ? created_at + 3600 : nil,
        created_at: created_at, updated_at: created_at
      }
    end

    Order.insert_all!(order_rows)
    item_rows.each_slice(500) { |batch| OrderItem.insert_all!(batch) }
  end
end

ActiveRecord::Base.connection.execute("DELETE FROM sqlite_sequence") rescue nil
