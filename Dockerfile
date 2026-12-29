FROM ruby:3.3-slim

ENV PATH="/usr/local/bundle/bin:${PATH}" \
    BUNDLE_SILENCE_ROOT_WARNING=1

RUN apt-get update -qq && apt-get install -y --no-install-recommends \
      build-essential libsqlite3-dev libyaml-dev && \
    rm -rf /var/lib/apt/lists/*

RUN gem install rails -v 8.0.2.1 --no-document && \
    gem install sqlite3 -v 2.4.1 --no-document && \
    gem install puma -v 6.6.1 --no-document

WORKDIR /app
