class Product < ApplicationRecord
  OPEN_ORDER_STATUSES = %w[pending paid shipped].freeze

  has_many :order_items, dependent: :restrict_with_error

  def self.reserved_subquery_sql
    statuses = OPEN_ORDER_STATUSES.map { |status| connection.quote(status) }.join(", ")
    "COALESCE((SELECT SUM(order_items.quantity) FROM order_items " \
      "INNER JOIN orders ON orders.id = order_items.order_id " \
      "WHERE order_items.product_id = products.id AND orders.status IN (#{statuses})), 0)"
  end

  def self.reserved_quantities(product_ids)
    ids = Array(product_ids).compact.uniq
    return {} if ids.empty?

    OrderItem.joins(:order)
             .where(product_id: ids, orders: { status: OPEN_ORDER_STATUSES })
             .group(:product_id)
             .sum(:quantity)
  end

  def reserved_quantity
    order_items.joins(:order).where(orders: { status: OPEN_ORDER_STATUSES }).sum(:quantity)
  end

  def available_quantity
    stock - reserved_quantity
  end

  def as_api_json(reserved = nil)
    reserved = reserved_quantity if reserved.nil?
    {
      id: id,
      sku: sku,
      name: name,
      category: category,
      price_cents: price_cents,
      stock: stock,
      reserved: reserved,
      available: stock - reserved,
      active: active
    }
  end
end
