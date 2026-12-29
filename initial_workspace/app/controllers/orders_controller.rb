class OrdersController < ApplicationController
  PER_PAGE = 20

  def index
    @page = [ params[:page].to_i, 1 ].max
    all_orders = Order.order(created_at: :desc, id: :desc).to_a
    @total_count = all_orders.size
    @total_pages = [ (@total_count + PER_PAGE - 1) / PER_PAGE, 1 ].max
    @orders = all_orders.slice((@page - 1) * PER_PAGE, PER_PAGE) || []
  end

  def show
    @order = Order.includes(:customer).find(params[:id])
    @items = @order.order_items.order(:id).to_a
  end
end
