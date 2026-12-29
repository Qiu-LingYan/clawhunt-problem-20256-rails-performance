class ProductsController < ApplicationController
  PER_PAGE = 20

  def index
    @query = params[:q].to_s
    @category = params[:category].to_s

    scope = Product.where(active: true)
    if @query.present?
      pattern = "%#{Product.sanitize_sql_like(@query.downcase)}%"
      scope = scope.where("LOWER(sku) LIKE ? ESCAPE '\\' OR LOWER(name) LIKE ? ESCAPE '\\'", pattern, pattern)
    end
    if @category.present?
      scope = scope.where("LOWER(category) = ?", @category.downcase)
    end

    @total_count = scope.count
    @products = scope.order(:sku).limit(PER_PAGE).to_a
    @reserved = Product.reserved_quantities(@products.map(&:id))
    @categories = Product.where(active: true).distinct.order(:category).pluck(:category)
  end
end
