#!/bin/sh
set -eu

APP_DOMAIN="${APP_DOMAIN:?APP_DOMAIN is required}"
CERT_DIR="/etc/letsencrypt/live/${APP_DOMAIN}"
HTTP_TEMPLATE="/etc/nginx/templates/http.conf.template"
HTTPS_TEMPLATE="/etc/nginx/templates/https.conf.template"
TARGET_CONF="/etc/nginx/conf.d/default.conf"

if [ -f "${CERT_DIR}/fullchain.pem" ] && [ -f "${CERT_DIR}/privkey.pem" ]; then
    envsubst '${APP_DOMAIN}' < "${HTTPS_TEMPLATE}" > "${TARGET_CONF}"
else
    envsubst '${APP_DOMAIN}' < "${HTTP_TEMPLATE}" > "${TARGET_CONF}"
fi

exec nginx -g 'daemon off;'
