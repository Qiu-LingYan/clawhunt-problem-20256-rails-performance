class Product < ApplicationRecord
  OPEN_ORDER_STATUSES = %w[pending paid shipped].freeze

  has_many :order_items, dependent: :restrict_with_error

  def reserved_quantity
    order_items.joins(:order).where(orders: { status: OPEN_ORDER_STATUSES }).sum(:quantity)
  end

  def available_quantity
    stock - reserved_quantity
  end

  def as_api_json
    reserved = reserved_quantity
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
