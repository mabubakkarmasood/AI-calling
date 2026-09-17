#!/bin/sh

# Bind-mounted ./backend on Windows/Docker Desktop often leaves data/ owned by root.
# Fix ownership once at container start, then drop to appuser for the app process.
fix_data_permissions() {
  mkdir -p \
    /app/data/catalog_dictionary/projects \
    /app/data/chat_ml_models \
    /app/uploads

  if [ "$(id -u)" = "0" ]; then
    chown -R appuser:appuser /app/data/catalog_dictionary /app/data/chat_ml_models /app/uploads 2>/dev/null || true
    chmod -R u+rwX,g+rwX /app/data/catalog_dictionary /app/data/chat_ml_models 2>/dev/null || true
    chmod -R a+rwX /app/data/catalog_dictionary /app/data/chat_ml_models 2>/dev/null || true
  fi
}

fix_data_permissions

if [ "$(id -u)" = "0" ]; then
  # "--" is required: without it su parses flags from the target command
  # (e.g. "celery -A ...") as its own options and refuses to start.
  exec su appuser -s /bin/sh -c 'exec "$@"' -- sh "$@"
fi

exec "$@"
