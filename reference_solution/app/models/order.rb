class Order < ApplicationRecord
  STATUSES = %w[pending paid shipped cancelled].freeze
  OPEN_STATUSES = %w[pending paid shipped].freeze
  TAX_RATE_PERCENT = 8

  belongs_to :customer
  has_many :order_items, dependent: :destroy

  def self.tax_for(subtotal_cents)
    (subtotal_cents * TAX_RATE_PERCENT + 50) / 100
  end

  def number
    format("ORD-%06d", id)
  end
end
