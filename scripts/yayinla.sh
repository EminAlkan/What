#!/usr/bin/env bash
# Derlenen dosyaları bu deponun sürüm sayfasına (v<SÜRÜM>) yükler. Yapıt (artifact) deposu kullanılmaz.
# Kullanım: scripts/yayinla.sh dosya1 [dosya2 ...]        GH_TOKEN: github.token
# Sürüm tek yerde: pc/surum.py (Android build.gradle.kts aynı olmalı; derleme bunu denetler)
set -euo pipefail
PY=$(command -v python3 || command -v python)
V=$("$PY" -c "import sys;sys.path.insert(0,'pc');from surum import SURUM;print(SURUM)"); T="v$V"
N="${RUNNER_TEMP:-/tmp}/notlar.md"
printf 'WA Toplu Gönderim %s\n\n- Windows: **WaToplu-Kurulum.exe** (kurulum; açılışta güncellemeyi kendisi sorar)\n- Android: **WaToplu.apk**\n\nLisans: MC Yönetim > Lisans Paneli. Yeni sürümü duyurmak için Lisans Paneli > Uygulamalar > WA Toplu Gönderim > Güncelleme > "GitHub%s dan doldur" > Yayınla.\n' "$V" "'" > "$N"
if ! gh release view "$T" >/dev/null 2>&1; then
  gh release create "$T" --target "${GITHUB_SHA:-main}" --title "WA Toplu Gönderim $V" --notes-file "$N" --latest || true
  sleep 3
fi
gh release upload "$T" "$@" --clobber
echo "Sürüm $T: $* yüklendi"
