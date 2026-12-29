#!/bin/sh
set -e
sed "s/__POD_NAME__/${POD_NAME:-unknown}/g; s/__NODE_NAME__/${NODE_NAME:-unknown}/g" /config/index.html > /usr/share/nginx/html/index.html
printf "ok" > /usr/share/nginx/html/healthz
exec nginx -g 'daemon off;'
