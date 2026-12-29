Rails.application.configure do
  config.enable_reloading = true
  config.eager_load = false
  config.consider_all_requests_local = true
  config.action_controller.perform_caching = false
  config.cache_store = :memory_store
  config.assume_ssl = false
  config.force_ssl = false
  config.logger = ActiveSupport::TaggedLogging.logger(STDOUT)
  config.log_level = ENV.fetch("RAILS_LOG_LEVEL", "info")
  config.secret_key_base = "benchmark-only-development-secret-key-base-000000000000000000000000000000000000000000000000000000"
  config.hosts.clear
end
