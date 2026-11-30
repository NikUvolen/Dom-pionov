#!/bin/bash
cd "$(dirname "$0")"
PORT=8765
python3 -m http.server "$PORT" >/tmp/pion_as_server.log 2>&1 &
sleep 1
open "http://localhost:$PORT/index.html"
echo "Дом пионов открыта в браузере."
echo "Чтобы остановить сервер: pkill -f 'http.server 8765'"
