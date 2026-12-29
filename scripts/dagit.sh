#!/usr/bin/env bash
# Müşterinin indireceği dosyaları açık dağıtım deposuna (EminAlkan/wa-toplu-surum) sabit adlarla yükler.
# Kullanım: scripts/dagit.sh kaynak:hedef-ad [kaynak:hedef-ad ...]      GH_TOKEN: secrets.SURUM_TOKEN
# SURUM_TOKEN tanımlı değilse hiçbir şey yapmaz (uyarı yazar).
set -euo pipefail
if [ -z "${GH_TOKEN:-}" ]; then echo "::warning::SURUM_TOKEN tanımlı değil; wa-toplu-surum deposuna yüklenmedi (README: Dağıtım deposu)."; exit 0; fi
R=${DAGIT_DEPO:-EminAlkan/wa-toplu-surum}
PY=$(command -v python3 || command -v python)
V=$("$PY" -c "import sys;sys.path.insert(0,'pc');from surum import SURUM;print(SURUM)"); T="v$V"
D="${RUNNER_TEMP:-/tmp}/dagit"; rm -rf "$D"; mkdir -p "$D"
for x in "$@"; do cp "${x%%:*}" "$D/${x#*:}"; done
if ! gh release view "$T" -R "$R" >/dev/null 2>&1; then
  gh release create "$T" -R "$R" --title "WA Toplu Gönderim $V" --notes "WA Toplu Gönderim $V" --latest || true
  sleep 3
fi
gh release upload "$T" -R "$R" "$D"/* --clobber
echo "$R $T: $(ls "$D" | tr '\n' ' ')"
