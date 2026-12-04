PORT="${PORT:-47321}"
export CORS_ALLOW_ORIGIN="http://localhost:5173;http://localhost:$PORT"
uvicorn open_webui.main:app --port "$PORT" --host 127.0.0.1 --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}" --ws-per-message-deflate "${UVICORN_WS_PER_MESSAGE_DEFLATE:-true}" --reload
