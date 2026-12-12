#!/usr/bin/env bash
# KentGözü tek sunucu kurulumu (Ubuntu 24.04, ör. AWS EC2 t3.large: 2 vCPU, 8 GB).
# Önkoşul: proje ~/kentgozu/hackathon_proje_1 altında (models/, .env ve frontend/dist-kamu, dist-belediye dahil).
# Kullanım: bash ~/kentgozu/hackathon_proje_1/deploy/sunucu_kur.sh <alan-adı>
#   <alan-adı> yoksa sunucunun genel IP'sinden sslip.io adı üretilir (ör. 3-91-10-20.sslip.io); Caddy
#   Let's Encrypt sertifikasını kendisi alır (telefonda konum ve kamera için HTTPS şart).
set -euo pipefail
P="$HOME/kentgozu/hackathon_proje_1"
IP=$(curl -s https://checkip.amazonaws.com)
ALAN="${1:-$(echo "$IP" | tr . -).sslip.io}"
echo ">> Alan adı: $ALAN"

echo ">> Paketler"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker.io docker-compose-v2 python3-venv python3-pip caddy libgl1 libglib2.0-0
sudo usermod -aG docker "$USER" || true

echo ">> Takas alanı (modeller yüklenirken bellek taşmasın)"
if [ ! -f /swapfile ]; then
  sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo ">> PostGIS (yalnızca sunucunun içinden erişilir)"
cat > "$P/gis/docker-compose.override.yml" <<'EOF'
services:
  db:
    ports: !override
      - "127.0.0.1:5432:5432"
    restart: unless-stopped
EOF
cd "$P/gis" && sudo docker compose up -d
until sudo docker exec kentgozu_db pg_isready -U kentgozu >/dev/null 2>&1; do sleep 2; done

echo ">> Python ortamı (torch CPU)"
cd "$P"
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu
PYTHONUTF8=1 .venv/bin/pip install -q -r backend/requirements.txt -r gis/requirements.txt

echo ">> Veri: OSM kritik noktalar, demo ihbarları, geçmiş, personel hesabı"
cd "$P/gis"
../.venv/bin/python osm_kritik_noktalar.py yukle
../.venv/bin/python demo_verisi.py >/dev/null
../.venv/bin/python demo_gecmis.py
cd "$P" && set -a && . ./.env && set +a && .venv/bin/python -m backend.app.personel --demo

echo ">> Servis (systemd)"
sudo tee /etc/systemd/system/kentgozu.service >/dev/null <<EOF
[Unit]
Description=KentGozu API
After=network-online.target docker.service
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$P
Environment=PYTHONIOENCODING=utf-8
Environment=OPENBLAS_NUM_THREADS=2
Environment=CORS_ADRESLERI=https://$ALAN
ExecStart=$P/.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --proxy-headers
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload && sudo systemctl enable --now kentgozu

echo ">> Caddy (HTTPS)"
sudo tee /etc/caddy/Caddyfile >/dev/null <<EOF
$ALAN {
    encode gzip
    request_body {
        max_size 20MB
    }
    reverse_proxy 127.0.0.1:8000
}
EOF
sudo systemctl restart caddy

echo ">> Backend açılıyor (modeller yükleniyor, 1-3 dk)"
until curl -s -m 3 http://127.0.0.1:8000/saglik >/dev/null; do sleep 5; done
curl -s http://127.0.0.1:8000/saglik; echo
echo
echo "Hazır:"
echo "  Vatandaş uygulaması: https://$ALAN/uygulama/"
echo "  Belediye paneli:     https://$ALAN/belediye/"
