module Api
  class BaseController < ActionController::Base
    skip_forgery_protection

    rescue_from ActiveRecord::RecordNotFound, with: :render_not_found
    rescue_from ActionDispatch::Http::Parameters::ParseError, with: :render_bad_json

    private

    def render_error(code, message, status_code)
      render json: { error: code, message: message }, status: status_code
    end

    def render_not_found(_error = nil)
      render_error("not_found", "Resource not found", 404)
    end

    def render_bad_json(_error = nil)
      render_error("invalid_json", "Request body must be a JSON object", 400)
    end

    def parse_json_body
      raw = request.raw_post.to_s
      return {} if raw.strip.empty?

      parsed = JSON.parse(raw)
      raise ActionDispatch::Http::Parameters::ParseError, "body is not an object" unless parsed.is_a?(Hash)
      parsed
    rescue JSON::ParserError
      raise ActionDispatch::Http::Parameters::ParseError, "invalid json"
    end

    def pagination_params
      raw_page = params[:page].to_s.strip
      raw_per_page = params[:per_page].to_s.strip
      raw_page = "1" if raw_page.empty?
      raw_per_page = "20" if raw_per_page.empty?
      return nil unless raw_page.match?(/\A\d+\z/) && raw_per_page.match?(/\A\d+\z/)

      page = raw_page.to_i
      per_page = raw_per_page.to_i
      return nil unless page >= 1 && per_page >= 1 && per_page <= 100

      [ page, per_page ]
    end

    def parse_iso_date(value)
      string = value.to_s.strip
      return nil unless string.match?(/\A\d{4}-\d{2}-\d{2}\z/)
      Date.strptime(string, "%Y-%m-%d")
    rescue ArgumentError
      nil
    end
  end
end
