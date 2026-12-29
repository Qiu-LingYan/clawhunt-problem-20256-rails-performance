Rails.application.configure do
  config.enable_reloading = false
  config.eager_load = false
  config.consider_all_requests_local = true
  config.action_controller.perform_caching = false
  config.cache_store = :memory_store
  config.secret_key_base = "benchmark-only-test-secret-key-base-0000000000000000000000000000000000000000000000000000000000"
end
