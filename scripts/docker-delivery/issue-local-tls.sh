#!/bin/sh
# Run inside the offline build container. Issuer keys stay in this scratch mount.
set -eu
umask 077
cd /issue
days=$1
source_name=$2
floor_name=$3
feed_name=$4
generation=$5

authority() {
  mkdir "$1"
  openssl genpkey -algorithm ED25519 -out "$1/ca.key"
  openssl req -new -x509 -key "$1/ca.key" -out "$1/ca.pem" -days "$((days + 1))" \
    -subj "/CN=aprime-$1-$generation" -addext 'basicConstraints=critical,CA:TRUE' \
    -addext 'keyUsage=critical,keyCertSign,cRLSign'
}

leaf() {
  domain=$1
  name=$2
  cn=$3
  purpose=$4
  base="$domain/$name"
  openssl genpkey -algorithm ED25519 -out "$base.key"
  openssl req -new -key "$base.key" -out "$base.csr" -subj "/CN=$cn"
  printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=%s\n' "$purpose" > "$base.ext"
  if [ "$purpose" = serverAuth ]; then
    printf 'subjectAltName=DNS:%s\n' "$cn" >> "$base.ext"
  fi
  openssl x509 -req -in "$base.csr" -CA "$domain/ca.pem" -CAkey "$domain/ca.key" \
    -set_serial "0x$(openssl rand -hex 16)" -days "$days" -extfile "$base.ext" -out "$base.pem"
  openssl verify -CAfile "$domain/ca.pem" "$base.pem" >/dev/null
  openssl pkey -in "$base.key" -pubout -outform DER -out "$base.spki"
}

authority source
authority floor
authority feed
leaf source server "$source_name" serverAuth
leaf source reader pod_relay_reader clientAuth
leaf source publisher pod_publish_witness clientAuth
leaf floor server "$floor_name" serverAuth
leaf floor enqueuer pod_relay_enqueuer clientAuth
leaf floor writer pod_consumer_floor clientAuth
leaf feed server "$feed_name" serverAuth
leaf feed reader feed_reader clientAuth
