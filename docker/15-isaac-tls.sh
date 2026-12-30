#!/bin/sh
set -eu

mkdir -p /etc/nginx/ssl
if [ ! -s /etc/nginx/ssl/isaac.key ] && [ ! -s /etc/nginx/ssl/isaac.crt ]; then
    openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
      -keyout /etc/nginx/ssl/isaac.key \
      -out /etc/nginx/ssl/isaac.crt \
      -subj "/C=US/ST=Local/L=Local/O=Isaac/CN=localhost" \
      -addext "subjectAltName=DNS:localhost,DNS:isaac.local,IP:127.0.0.1"
fi
