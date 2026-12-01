#!/usr/bin/env bash
set -euo pipefail

REPO=Botirocky/kozgaz-fm
NEV=kozgaz-fm-szerver
ITT=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || pwd)
FELHASZNALO=""
KULCS=""
DEB=""
VERZIO=latest

hasznalat() {
    cat <<EOF
Közgáz FM szerver telepítő (Debian / Ubuntu / Raspberry Pi OS)

  sudo bash szerver-telepito.sh [beállítások]
  curl -fsSL https://raw.githubusercontent.com/$REPO/main/szerver-telepito.sh | sudo bash

  --felhasznalo NÉV   kinek a hangrendszerén szóljon (alap: aki a sudo-t hívta,
                      ha nincs ilyen, létrehozza a "kozgazfm" felhasználót)
  --zenekeres FÁJL    zenekérés bekapcsolása ezzel a kulcsfájllal
                      (alap: a mellette lévő zenekeres-kulcs.txt, ha van)
  --deb FÁJL          ezt a .deb-et telepíti letöltés helyett
  --verzio vX.Y.Z     ezt a kiadást tölti le (alap: a legújabb)
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --felhasznalo) FELHASZNALO=${2:?}; shift 2 ;;
        --zenekeres) KULCS=${2:?}; shift 2 ;;
        --deb) DEB=${2:?}; shift 2 ;;
        --verzio) VERZIO=${2:?}; shift 2 ;;
        -h|--help) hasznalat; exit 0 ;;
        *) echo "Ismeretlen beállítás: $1" >&2; hasznalat >&2; exit 2 ;;
    esac
done

lepes() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
hiba() { printf '\033[31mHIBA:\033[0m %s\n' "$*" >&2; exit 1; }

if [ "$(id -u)" -ne 0 ]; then
    [ -f "${BASH_SOURCE[0]:-}" ] || hiba "rootként kell futtatni: curl ... | sudo bash"
    exec sudo bash "${BASH_SOURCE[0]}" "$@"
fi
command -v apt-get >/dev/null || hiba "ez a telepítő apt-alapú rendszerre való (Debian, Ubuntu, Raspberry Pi OS)"
command -v systemctl >/dev/null && [ -d /run/systemd/system ] || hiba "systemd nem fut ezen a gépen"
export DEBIAN_FRONTEND=noninteractive

lepes "Felhasználó kiválasztása"
if [ -z "$FELHASZNALO" ] && [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != root ]; then
    FELHASZNALO=$SUDO_USER
fi
if [ -z "$FELHASZNALO" ] && [ -s /etc/$NEV/fm-felhasznalo ]; then
    FELHASZNALO=$(cat /etc/$NEV/fm-felhasznalo)
fi
if [ -z "$FELHASZNALO" ]; then
    mapfile -t EMBEREK < <(getent passwd | awk -F: '$3 >= 1000 && $3 < 60000 && $7 !~ /(nologin|false)$/ { print $1 }')
    if [ "${#EMBEREK[@]}" -eq 1 ]; then
        FELHASZNALO=${EMBEREK[0]}
    else
        FELHASZNALO=kozgazfm
    fi
fi
if ! getent passwd "$FELHASZNALO" >/dev/null; then
    useradd --create-home --shell /bin/bash "$FELHASZNALO"
    echo "Létrehozva: $FELHASZNALO"
fi
echo "A hang a(z) $FELHASZNALO felhasználó hangrendszerén szól."

lepes "Alapcsomagok"
apt-get update -q
apt-get install -y -q curl ca-certificates

lepes "Közgáz FM szervercsomag"
if [ -z "$DEB" ]; then
    DEB=$(ls -1 "$ITT"/${NEV}_*_all.deb 2>/dev/null | sort -V | tail -n 1 || true)
fi
if [ -n "$DEB" ]; then
    [ -r "$DEB" ] || hiba "nem olvasható: $DEB"
    DEB=$(readlink -f "$DEB")
    echo "Helyi csomag: $DEB"
else
    if [ "$VERZIO" = latest ]; then API=https://api.github.com/repos/$REPO/releases/latest; else API=https://api.github.com/repos/$REPO/releases/tags/$VERZIO; fi
    INFO=$(curl -fsSL "$API") || hiba "a GitHub nem érhető el ($API)"
    URL=$(grep -o "https://[^\"]*/${NEV}_[^\"]*_all\.deb" <<<"$INFO" | head -n 1)
    SUMS=$(grep -o 'https://[^"]*/SHA256SUMS\.txt' <<<"$INFO" | head -n 1)
    [ -n "$URL" ] || hiba "a kiadásban nincs $NEV csomag"
    TMP=$(mktemp -d)
    trap 'rm -rf "$TMP"' EXIT
    DEB=$TMP/$(basename "$URL")
    echo "Letöltés: $URL"
    curl -fL --retry 3 -o "$DEB" "$URL"
    if [ -n "$SUMS" ]; then
        curl -fsSL --retry 3 -o "$TMP/SHA256SUMS.txt" "$SUMS"
        (cd "$TMP" && grep " \*\?$(basename "$DEB")\$" SHA256SUMS.txt | sha256sum -c -) || hiba "a letöltött csomag ellenőrzőösszege nem egyezik"
    fi
    chmod 644 "$DEB"
    chmod 755 "$TMP"
fi
apt-get install -y -q "$DEB" pipewire pipewire-pulse wireplumber
usermod -aG audio "$FELHASZNALO"

lepes "Hangrendszer (PipeWire) bekapcsolása"
UID_=$(id -u "$FELHASZNALO")
loginctl enable-linger "$FELHASZNALO"
systemctl start "user@$UID_.service" || true
for _ in $(seq 20); do [ -S "/run/user/$UID_/bus" ] && break; sleep 0.5; done
felhasznaloi() {
    runuser -u "$FELHASZNALO" -- env XDG_RUNTIME_DIR="/run/user/$UID_" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$UID_/bus" systemctl --user "$@"
}
felhasznaloi daemon-reload
felhasznaloi enable --now pipewire.socket pipewire-pulse.socket wireplumber.service || echo "A PipeWire nem indult el, a hang a következő bejelentkezéskor indul" >&2
for _ in $(seq 20); do [ -S "/run/user/$UID_/pulse/native" ] && break; sleep 0.5; done
[ -S "/run/user/$UID_/pulse/native" ] && echo "A hangszerver fut." || echo "A hangszerver még nem válaszol (nincs hangkártya?)" >&2

lepes "Webes Közgáz FM indítása"
KIMENET=$("$NEV" fm-be "$FELHASZNALO")
echo "$KIMENET"
PORT=$(sed -n 's/^KFM_WEB_PORT=//p' /etc/$NEV/fm.env 2>/dev/null | tail -n 1)
PORT=${PORT:-8080}

if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active"; then
    ufw allow "$PORT/tcp" >/dev/null && echo "Tűzfal (ufw): a $PORT-es port megnyitva"
elif command -v firewall-cmd >/dev/null && firewall-cmd --state >/dev/null 2>&1; then
    firewall-cmd --permanent --add-port="$PORT/tcp" >/dev/null && firewall-cmd --reload >/dev/null && echo "Tűzfal (firewalld): a $PORT-es port megnyitva"
fi

lepes "Ellenőrzés"
FUT=""
for _ in $(seq 30); do
    if curl -fsS -o /dev/null "http://127.0.0.1:$PORT/" 2>/dev/null; then FUT=1; break; fi
    sleep 1
done
[ -n "$FUT" ] || hiba "a webes felület 30 mp alatt nem indult el. Napló: sudo $NEV fm-naplo 50"
systemctl is-active --quiet "kozgaz-fm-demon@$FELHASZNALO.service" || hiba "a lejátszó-démon nem fut. Napló: sudo $NEV fm-naplo 50"
echo "A webes felület válaszol, a lejátszó-démon fut."

if [ -z "$KULCS" ] && [ -s "$ITT/zenekeres-kulcs.txt" ]; then
    KULCS=$ITT/zenekeres-kulcs.txt
fi
if [ -n "$KULCS" ]; then
    lepes "Zenekérés bekapcsolása"
    "$NEV" zenekeres-be "$KULCS" || echo "A zenekérés most nem kapcsolt be, később: sudo $NEV zenekeres-be $KULCS" >&2
fi

lepes "Kész"
echo "A Közgáz FM fut, és újraindítás után is magától elindul."
echo "Nyisd meg böngészőben:"
grep -E '^\s+http' <<<"$KIMENET" || echo "  http://$(hostname -I | awk '{print $1}'):$PORT"
grep -E '^Kezdő jelszó' <<<"$KIMENET" || echo "A jelszó a korábbi telepítésből maradt. Új jelszó: sudo $NEV jelszo-torles"
echo
echo "Hasznos parancsok: sudo $NEV fm-naplo 50 | sudo $NEV fm-ki | $NEV allapot"
