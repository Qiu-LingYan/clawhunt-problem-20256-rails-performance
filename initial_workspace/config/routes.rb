Rails.application.routes.draw do
  get "up" => "rails/health#show", as: :rails_health_check

  root "dashboard#show"
  resources :orders, only: [ :index, :show ]
  resources :products, only: [ :index ]

  namespace :api do
    resources :products, only: [ :index, :show ]
    resources :orders, only: [ :index, :show, :create ] do
      member do
        patch :status
      end
    end
    get "reports/sales_by_category", to: "reports#sales_by_category"
  end
end
