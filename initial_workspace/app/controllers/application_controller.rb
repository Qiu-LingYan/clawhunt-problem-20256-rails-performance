class ApplicationController < ActionController::Base
  helper_method :money

  private

  def money(cents)
    cents = cents.to_i
    format("$%d.%02d", cents / 100, cents % 100)
  end
end
