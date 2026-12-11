#!/usr/bin/env bash
# ArduPlane SITL'i başlatır. sim_vehicle.py, MAVProxy üzerinden telemetriyi
# zaten udp:127.0.0.1:14550'ye yollar (ekstra --out vermeyin, mesajlar çiftlenir);
# yer istasyonu varsayılan adresle doğrudan bağlanabilir.
#   ./sim_baslat.sh        -> normal başlat
#   ./sim_baslat.sh -w     -> parametreleri sıfırlayarak başlat
# sim_parametreleri.parm içindeki ayarlar da yüklenir (ör. inişten sonra
# otomatik DISARM kapalı).
DIZIN="$(cd "$(dirname "$0")" && pwd)"
source ~/ardupilot-venv/bin/activate
cd ~/ardupilot
exec Tools/autotest/sim_vehicle.py -v ArduPlane --no-rebuild \
    --add-param-file="$DIZIN/sim_parametreleri.parm" "$@"
