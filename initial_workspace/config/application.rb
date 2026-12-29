require_relative "boot"

require "rails"
require "active_model/railtie"
require "active_record/railtie"
require "action_controller/railtie"
require "action_view/railtie"

Bundler.require(*Rails.groups)

module LumenBooks
  class Application < Rails::Application
    config.load_defaults 8.0

    config.autoload_lib(ignore: %w[assets tasks middleware])
    config.time_zone = "UTC"
    config.generators.system_tests = nil

    require_relative "../lib/middleware/sql_count_middleware"
    config.middleware.use SqlCountMiddleware
  end
end
