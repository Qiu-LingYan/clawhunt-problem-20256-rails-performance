class DashboardController < ApplicationController
  LOW_STOCK_THRESHOLD = 10

  def show
    paid_statuses = %w[paid shipped]

    @product_count = Product.where(active: true).count
    @order_count = Order.count
    @revenue_cents = Order.where(status: paid_statuses).sum(:total_cents)

    reserved_sql = Product.reserved_subquery_sql
    @low_stock_count = Product.where(active: true)
                              .where("#{reserved_sql} >= products.stock - ?", LOW_STOCK_THRESHOLD)
                              .count

    @top_products = OrderItem.joins(:order, :product)
                             .where(orders: { status: paid_statuses })
                             .group("products.id", "products.sku", "products.name")
                             .select(
                               "products.sku AS sku, products.name AS name, " \
                               "SUM(order_items.quantity) AS units, " \
                               "SUM(order_items.line_total_cents) AS revenue_cents"
                             )
                             .order(Arel.sql("SUM(order_items.quantity) DESC"), Arel.sql("products.sku ASC"))
                             .limit(5)
                             .map do |row|
      {
        sku: row.sku,
        name: row.name,
        units: row.units.to_i,
        revenue_cents: row.revenue_cents.to_i
      }
    end
  end
end
