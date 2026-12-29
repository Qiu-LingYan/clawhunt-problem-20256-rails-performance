module Api
  class ReportsController < BaseController
    def sales_by_category
      from_date = parse_iso_date(params[:from])
      to_date = parse_iso_date(params[:to])
      return render_error("invalid_date", "from and to must be ISO dates (YYYY-MM-DD)", 422) if from_date.nil? || to_date.nil?
      return render_error("invalid_range", "from must not be after to", 422) if from_date > to_date

      from_time = Time.utc(from_date.year, from_date.month, from_date.day)
      to_time = Time.utc(to_date.year, to_date.month, to_date.day) + 1.day - 1.second

      orders = Order.all.to_a.select do |order|
        %w[paid shipped].include?(order.status) &&
          order.created_at >= from_time &&
          order.created_at <= to_time
      end

      totals = {}
      orders.each do |order|
        order.order_items.each do |item|
          product = item.product
          entry = totals[product.category] ||= { category: product.category, units: 0, revenue_cents: 0 }
          entry[:units] += item.quantity
          entry[:revenue_cents] += item.line_total_cents
        end
      end

      categories = totals.values.sort_by { |entry| entry[:category] }
      render json: {
        from: from_date.iso8601,
        to: to_date.iso8601,
        categories: categories,
        total_revenue_cents: categories.sum { |entry| entry[:revenue_cents] }
      }
    end
  end
end
