class ProductsController < ApplicationController
  PER_PAGE = 20

  def index
    @query = params[:q].to_s
    @category = params[:category].to_s
    products = Product.where(active: true).order(:sku).to_a

    if @query.present?
      needle = @query.downcase
      products = products.select do |product|
        product.sku.downcase.include?(needle) || product.name.downcase.include?(needle)
      end
    end
    if @category.present?
      products = products.select { |product| product.category.casecmp?(@category) }
    end

    @total_count = products.size
    @products = products.first(PER_PAGE)
    @categories = Product.where(active: true).distinct.order(:category).pluck(:category)
  end
end
