module Api
  class ReportsController < BaseController
    def sales_by_category
      from_date = parse_iso_date(params[:from])
      to_date = parse_iso_date(params[:to])
      return render_error("invalid_date", "from and to must be ISO dates (YYYY-MM-DD)", 422) if from_date.nil? || to_date.nil?
      return render_error("invalid_range", "from must not be after to", 422) if from_date > to_date

      from_time = Time.utc(from_date.year, from_date.month, from_date.day)
      to_time = Time.utc(to_date.year, to_date.month, to_date.day) + 1.day - 1.second

      rows = OrderItem.joins(:order, :product)
                      .where(orders: { status: %w[paid shipped], created_at: from_time..to_time })
                      .group("products.category")
                      .pluck(
                        "products.category",
                        Arel.sql("SUM(order_items.quantity)"),
                        Arel.sql("SUM(order_items.line_total_cents)")
                      )
                      .sort_by(&:first)

      categories = rows.map do |category, units, revenue_cents|
        { category: category, units: units.to_i, revenue_cents: revenue_cents.to_i }
      end

      render json: {
        from: from_date.iso8601,
        to: to_date.iso8601,
        categories: categories,
        total_revenue_cents: categories.sum { |entry| entry[:revenue_cents] }
      }
    end
  end
end
