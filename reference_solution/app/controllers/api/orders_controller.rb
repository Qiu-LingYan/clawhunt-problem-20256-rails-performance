module Api
  class OrdersController < BaseController
    ALLOWED_TRANSITIONS = {
      "pending" => %w[paid cancelled],
      "paid" => %w[shipped cancelled],
      "shipped" => [],
      "cancelled" => []
    }.freeze

    def index
      page, per_page = pagination_params
      return render_error("invalid_pagination", "page must be >= 1 and per_page must be between 1 and 100", 422) if page.nil?

      status_filter = params[:status].to_s
      if status_filter.present? && !Order::STATUSES.include?(status_filter)
        return render_error("invalid_status", "status must be one of pending, paid, shipped, cancelled", 422)
      end

      from_date = nil
      to_date = nil
      if params[:from].present?
        from_date = parse_iso_date(params[:from])
        return render_error("invalid_date", "from must be an ISO date (YYYY-MM-DD)", 422) if from_date.nil?
      end
      if params[:to].present?
        to_date = parse_iso_date(params[:to])
        return render_error("invalid_date", "to must be an ISO date (YYYY-MM-DD)", 422) if to_date.nil?
      end
      if from_date && to_date && from_date > to_date
        return render_error("invalid_date", "from must not be after to", 422)
      end

      scope = Order.all
      scope = scope.where(status: status_filter) if status_filter.present?

      if from_date
        from_time = Time.utc(from_date.year, from_date.month, from_date.day)
        scope = scope.where("orders.created_at >= ?", from_time)
      end

      if to_date
        to_time = Time.utc(to_date.year, to_date.month, to_date.day) + 1.day - 1.second
        scope = scope.where("orders.created_at <= ?", to_time)
      end

      if params[:q].present?
        needle = params[:q].to_s.strip.downcase
        if needle.present?
          pattern = "%#{ActiveRecord::Base.sanitize_sql_like(needle)}%"
          conditions = [
            "LOWER(customers.name) LIKE ? ESCAPE '\\'",
            "LOWER(customers.email) LIKE ? ESCAPE '\\'"
          ]
          binds = [ pattern, pattern ]
          if (match = needle.match(/\Aord-(\d{6})\z/))
            conditions << "orders.id = ?"
            binds << match[1].to_i
          end
          scope = scope.joins(:customer).where(conditions.join(" OR "), *binds)
        end
      end

      total = scope.count
      total_pages = (total + per_page - 1) / per_page
      page_items = scope.order(created_at: :desc, id: :desc)
                        .includes(:customer, :order_items)
                        .offset((page - 1) * per_page)
                        .limit(per_page)
                        .to_a

      render json: {
        items: page_items.map { |order| summary_json(order) },
        page: page,
        per_page: per_page,
        total: total,
        total_pages: total_pages
      }
    end

    def show
      order = Order.includes(:customer, order_items: :product).find(params[:id])
      render json: detail_json(order)
    end

    def create
      payload = parse_json_body

      customer = Customer.find_by(id: payload["customer_id"])
      return render_error("customer_not_found", "customer does not exist", 422) if customer.nil?

      raw_items = payload["items"]
      unless raw_items.is_a?(Array) && raw_items.any?
        return render_error("items_required", "items must be a non-empty array", 422)
      end

      normalized = []
      seen_product_ids = {}
      raw_items.each do |raw_item|
        return render_error("invalid_item", "each item must be an object", 422) unless raw_item.is_a?(Hash)

        product_id = raw_item["product_id"]
        quantity = raw_item["quantity"]
        unless product_id.is_a?(Integer) && product_id > 0
          return render_error("invalid_item", "product_id must be a positive integer", 422)
        end
        unless quantity.is_a?(Integer) && quantity > 0
          return render_error("invalid_quantity", "quantity must be a positive integer", 422)
        end
        if seen_product_ids.key?(product_id)
          return render_error("duplicate_product", "each product may appear only once", 422)
        end
        seen_product_ids[product_id] = true
        normalized << [ product_id, quantity ]
      end

      product_ids = normalized.map(&:first)
      products = Product.where(id: product_ids).index_by(&:id)
      reserved = Product.reserved_quantities(product_ids)

      lines = []
      normalized.each do |product_id, quantity|
        product = products[product_id]
        return render_error("product_not_found", "product #{product_id} does not exist", 422) if product.nil?
        return render_error("product_unavailable", "product #{product_id} is not available", 422) unless product.active

        available = product.stock - reserved.fetch(product_id, 0)
        if quantity > available
          return render_error("insufficient_stock", "product #{product_id} has only #{available} available", 422)
        end

        unit_price = product.price_cents
        lines << {
          product: product,
          quantity: quantity,
          unit_price_cents: unit_price,
          line_total_cents: unit_price * quantity
        }
      end

      subtotal = lines.sum { |line| line[:line_total_cents] }
      tax = Order.tax_for(subtotal)
      total = subtotal + tax

      order_id = nil
      ActiveRecord::Base.transaction do
        order = Order.create!(
          customer: customer,
          status: "pending",
          subtotal_cents: subtotal,
          tax_cents: tax,
          total_cents: total
        )
        lines.each do |line|
          order.order_items.create!(
            product: line[:product],
            quantity: line[:quantity],
            unit_price_cents: line[:unit_price_cents],
            line_total_cents: line[:line_total_cents]
          )
        end
        order_id = order.id
      end

      order = Order.includes(:customer, order_items: :product).find(order_id)
      render json: detail_json(order), status: 201
    end

    def status
      order = Order.includes(:customer, order_items: :product).find(params[:id])
      payload = parse_json_body
      target = payload["status"]

      unless target.is_a?(String) && Order::STATUSES.include?(target)
        return render_error("invalid_status", "status must be one of pending, paid, shipped, cancelled", 422)
      end
      unless ALLOWED_TRANSITIONS.fetch(order.status, []).include?(target)
        return render_error("invalid_transition", "cannot change status from #{order.status} to #{target}", 422)
      end

      attributes = { status: target }
      attributes[:cancelled_at] = Time.now.utc if target == "cancelled"
      order.update!(attributes)

      render json: detail_json(order)
    end

    private

    def summary_json(order)
      customer = order.customer
      {
        id: order.id,
        number: order.number,
        customer: {
          id: customer.id,
          name: customer.name,
          email: customer.email
        },
        status: order.status,
        item_count: order.order_items.sum(&:quantity),
        total_cents: order.total_cents,
        created_at: order.created_at.utc.iso8601
      }
    end

    def detail_json(order)
      customer = order.customer
      items = if order.order_items.loaded?
        order.order_items.sort_by(&:id)
      else
        order.order_items.order(:id).to_a
      end
      items = items.map do |item|
        product = item.product
        {
          product_id: item.product_id,
          sku: product.sku,
          name: product.name,
          quantity: item.quantity,
          unit_price_cents: item.unit_price_cents,
          line_total_cents: item.line_total_cents
        }
      end

      {
        id: order.id,
        number: order.number,
        status: order.status,
        customer: {
          id: customer.id,
          name: customer.name,
          email: customer.email
        },
        subtotal_cents: order.subtotal_cents,
        tax_cents: order.tax_cents,
        total_cents: order.total_cents,
        cancelled_at: order.cancelled_at&.utc&.iso8601,
        created_at: order.created_at.utc.iso8601,
        updated_at: order.updated_at.utc.iso8601,
        items: items
      }
    end
  end
end
