#!/bin/sh
set -eu

CERT_DIR="${CERT_DIR:-/certs}"
TLS_DOMAIN="${TLS_DOMAIN:-ai.islagaia.pt}"
CERT_DAYS="${CERT_DAYS:-365}"

mkdir -p "$CERT_DIR"

if [ -s "$CERT_DIR/fullchain.pem" ] && [ -s "$CERT_DIR/privkey.pem" ]; then
  echo "[tls-init] Certificados já existem em $CERT_DIR (mantidos intactos)."
  exit 0
fi

if ! command -v openssl >/dev/null 2>&1; then
  apk add --no-cache openssl >/dev/null
fi

echo "[tls-init] A gerar certificados TLS auto-assinados para ${TLS_DOMAIN}, localhost e 127.0.0.1..."
openssl req -x509 -nodes -newkey rsa:2048 \
  -days "$CERT_DAYS" \
  -keyout "$CERT_DIR/privkey.pem" \
  -out "$CERT_DIR/fullchain.pem" \
  -subj "/C=PT/ST=Porto/L=Vila Nova de Gaia/O=ISLA Gaia/CN=${TLS_DOMAIN}" \
  -addext "subjectAltName=DNS:${TLS_DOMAIN},DNS:localhost,IP:127.0.0.1"

chmod 600 "$CERT_DIR/privkey.pem"
chmod 644 "$CERT_DIR/fullchain.pem"
echo "[tls-init] Certificados criados com sucesso em $CERT_DIR."
