#!/usr/bin/env sh
# Descarga (si falta) el CLI standalone de Tailwind en una versión fijada, verifica su
# checksum y compila backend/static_src/app.css -> backend/static/css/app.css.
#
# Uso: scripts/tailwind.sh           compila minificado
#      scripts/tailwind.sh --watch   recompila al guardar
set -eu

VERSION="v4.3.5"
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"

case "$(uname -s)-$(uname -m)" in
  Linux-x86_64)  ASSET="tailwindcss-linux-x64";   SHA="e47695cee3f0d90623a91f3939b08bdee610eb5ad99340adff9d4145b284d6cc" ;;
  Linux-aarch64) ASSET="tailwindcss-linux-arm64"; SHA="ffcd0d21dbd7c605dc12743ff0c0b47debc963c86b399674084c1c8f2c96ecad" ;;
  Darwin-arm64)  ASSET="tailwindcss-macos-arm64"; SHA="f3f4f5d1727e2b693b8f1c9a1492b5dd87008c86ea286bee1589cb458e6235fc" ;;
  Darwin-x86_64) ASSET="tailwindcss-macos-x64";   SHA="a63702686a3ed048b3135d84a73be49ea9d47f880c9b20e54b3ef60934ad8cdf" ;;
  *) echo "Plataforma no soportada: $(uname -s)-$(uname -m)" >&2; exit 1 ;;
esac

BIN="$RAIZ/bin/tailwindcss-$VERSION"
if [ ! -x "$BIN" ]; then
  mkdir -p "$RAIZ/bin"
  TMP="$BIN.descarga"
  curl -fsSL -o "$TMP" "https://github.com/tailwindlabs/tailwindcss/releases/download/$VERSION/$ASSET"
  if command -v sha256sum >/dev/null 2>&1; then
    OBTENIDO="$(sha256sum "$TMP" | cut -d' ' -f1)"
  else
    OBTENIDO="$(shasum -a 256 "$TMP" | cut -d' ' -f1)"
  fi
  if [ "$OBTENIDO" != "$SHA" ]; then
    rm -f "$TMP"
    echo "Checksum inválido para $ASSET ($OBTENIDO)" >&2
    exit 1
  fi
  chmod +x "$TMP"
  mv "$TMP" "$BIN"
fi

cd "$RAIZ/backend"
if [ "${1:-}" = "--watch" ]; then
  exec "$BIN" -i static_src/app.css -o static/css/app.css --watch
fi
exec "$BIN" -i static_src/app.css -o static/css/app.css --minify
