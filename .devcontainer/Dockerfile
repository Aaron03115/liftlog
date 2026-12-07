# Development container: Python 3.12 with the PostgreSQL client tools.
FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# The base image lists Yarn's apt repository, whose signing key is missing, which makes
# apt-get update fail. This project doesn't use Yarn, so remove that repository first.
RUN rm -f /etc/apt/sources.list.d/yarn.list /etc/apt/sources.list.d/yarn.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*
