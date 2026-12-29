threads_count = 1
threads threads_count, threads_count
workers 0
port ENV.fetch("PORT", 3000)
environment ENV.fetch("RAILS_ENV", "production")
plugin :tmp_restart
pidfile ENV["PIDFILE"] if ENV["PIDFILE"]
