#!/bin/bash
set -euo pipefail
umask 077
cd /etc/pxe-console
if ! command -v openssl >/dev/null || ! /usr/bin/python3 -c 'import cryptography.fernet' 2>/dev/null; then
    apt-get update
    apt-get install -y openssl python3-cryptography
fi
ip=$(/usr/bin/python3 -c 'import ipaddress,json,urllib.parse; print(ipaddress.IPv4Address(urllib.parse.urlsplit(json.load(open("agent.json"))["url"]).hostname))')
if [[ ! -f fleet.crt ]]; then
    openssl req -x509 -newkey rsa:3072 -nodes -days 1825 -subj "/CN=$ip" -addext "subjectAltName=IP:$ip" -keyout fleet.key -out fleet.crt
fi
openssl x509 -in fleet.crt -checkip "$ip" -noout | grep -q 'does match' || { echo "TLS certificate IP mismatch"; exit 1; }
test -s fleet.key
if [[ ! -s vault.key ]]; then
    /usr/bin/python3 -c 'from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())' >vault.key
fi
test -s bmc.token || openssl rand -hex 32 >bmc.token
chmod 600 fleet.key vault.key bmc.token
echo "https://$ip:8443/  BMC authorization: sudo cat /etc/pxe-console/bmc.token"
openssl x509 -in fleet.crt -noout -fingerprint -sha256
/usr/bin/python3 - <<'PY'
import ssl
from cryptography.fernet import Fernet
ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain("fleet.crt","fleet.key")
Fernet(open("vault.key","rb").read().strip())
PY
