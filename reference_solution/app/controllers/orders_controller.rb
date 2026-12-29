class OrdersController < ApplicationController
  PER_PAGE = 20

  def index
    @page = [ params[:page].to_i, 1 ].max
    scope = Order.order(created_at: :desc, id: :desc)
    @total_count = scope.count
    @total_pages = [ (@total_count + PER_PAGE - 1) / PER_PAGE, 1 ].max
    @orders = scope.includes(:customer, :order_items)
                   .offset((@page - 1) * PER_PAGE)
                   .limit(PER_PAGE)
                   .to_a
  end

  def show
    @order = Order.includes(:customer, order_items: :product).find(params[:id])
    @items = @order.order_items.sort_by(&:id)
  end
end
