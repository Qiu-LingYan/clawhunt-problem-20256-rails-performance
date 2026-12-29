module Api
  class ProductsController < BaseController
    def index
      page, per_page = pagination_params
      return render_error("invalid_pagination", "page must be >= 1 and per_page must be between 1 and 100", 422) if page.nil?

      products = Product.where(active: true).order(:sku).to_a

      if params[:q].present?
        needle = params[:q].to_s.downcase
        products = products.select do |product|
          product.sku.downcase.include?(needle) || product.name.downcase.include?(needle)
        end
      end

      if params[:category].present?
        category = params[:category].to_s.downcase
        products = products.select { |product| product.category.downcase == category }
      end

      if params[:in_stock].present?
        in_stock = params[:in_stock].to_s
        return render_error("invalid_filter", "in_stock must be true or false", 422) unless %w[true false].include?(in_stock)
        products = products.select { |product| product.available_quantity > 0 } if in_stock == "true"
      end

      total = products.size
      total_pages = (total + per_page - 1) / per_page
      page_items = products.slice((page - 1) * per_page, per_page) || []

      render json: {
        items: page_items.map(&:as_api_json),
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
