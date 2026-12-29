class SqlCountMiddleware
  IGNORED_NAMES = [ "SCHEMA", "TRANSACTION" ].freeze

  def initialize(app)
    @app = app
  end

  def call(env)
    count = 0
    subscriber = ActiveSupport::Notifications.subscribe("sql.active_record") do |_name, _start, _finish, _id, payload|
      next if payload[:cached]
      next if IGNORED_NAMES.include?(payload[:name])
      count += 1
    end

    status, headers, body = @app.call(env)
    headers["X-Sql-Count"] = count.to_s
    [ status, headers, body ]
  ensure
    ActiveSupport::Notifications.unsubscribe(subscriber) if subscriber
  end
end
