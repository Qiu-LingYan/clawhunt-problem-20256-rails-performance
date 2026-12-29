class DashboardController < ApplicationController
  LOW_STOCK_THRESHOLD = 10

  def show
    @product_count = Product.where(active: true).count
    @order_count = Order.count
    @revenue_cents = Order.where(status: %w[paid shipped]).to_a.sum { |order| order.total_cents }
    @low_stock_count = Product.where(active: true).to_a.count { |product| product.available_quantity <= LOW_STOCK_THRESHOLD }

    units_by_product = Hash.new(0)
    revenue_by_product = Hash.new(0)
    Order.where(status: %w[paid shipped]).each do |order|
      order.order_items.each do |item|
        units_by_product[item.product_id] += item.quantity
        revenue_by_product[item.product_id] += item.line_total_cents
      end
    end

    products = Product.where(id: units_by_product.keys).index_by(&:id)
    @top_products = units_by_product.map do |product_id, units|
      product = products.fetch(product_id)
      {
        sku: product.sku,
        name: product.name,
        units: units,
        revenue_cents: revenue_by_product[product_id]
      }
    end.sort_by { |row| [ -row[:units], row[:sku] ] }.first(5)
  end
end
