module Api
  class ProductsController < BaseController
    def index
      page, per_page = pagination_params
      return render_error("invalid_pagination", "page must be >= 1 and per_page must be between 1 and 100", 422) if page.nil?

      in_stock = params[:in_stock].to_s
      if params[:in_stock].present? && !%w[true false].include?(in_stock)
        return render_error("invalid_filter", "in_stock must be true or false", 422)
      end

      scope = Product.where(active: true)
      if params[:q].present?
        pattern = "%#{Product.sanitize_sql_like(params[:q].to_s.downcase)}%"
        scope = scope.where("LOWER(sku) LIKE ? ESCAPE '\\' OR LOWER(name) LIKE ? ESCAPE '\\'", pattern, pattern)
      end
      if params[:category].present?
        scope = scope.where("LOWER(category) = ?", params[:category].to_s.downcase)
      end
      if in_stock == "true"
        scope = scope.where("products.stock > #{Product.reserved_subquery_sql}")
      end

      total = scope.count
      total_pages = (total + per_page - 1) / per_page
      page_items = scope.order(:sku).offset((page - 1) * per_page).limit(per_page).to_a
      reserved = Product.reserved_quantities(page_items.map(&:id))

      render json: {
        items: page_items.map { |product| product.as_api_json(reserved.fetch(product.id, 0)) },
        page: page,
        per_page: per_page,
        total: total,
        total_pages: total_pages
      }
    end

    def show
      product = Product.where(active: true).find(params[:id])
      render json: product.as_api_json
    end
  end
end
