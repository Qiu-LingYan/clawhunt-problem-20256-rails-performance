class AddPerformanceIndexes < ActiveRecord::Migration[8.0]
  def change
    add_index :products, :sku, unique: true
    add_index :products, [ :active, :sku ]
    add_index :products, [ :active, :category ]
    add_index :orders, :customer_id
    add_index :orders, [ :created_at, :id ]
    add_index :orders, [ :status, :created_at ]
    add_index :order_items, :order_id
    add_index :order_items, :product_id
    add_index :order_items, [ :order_id, :product_id ]
  end
end
