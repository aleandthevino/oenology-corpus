#!/usr/bin/env bash
# Guardia su cio' che va online. Esce con 1 se trova qualcosa che non deve essere pubblicato.
#   scripts/guard.sh            controlla tutti i file tracciati + la storia git
#   scripts/guard.sh --staged   controlla solo cio' che sta per essere committato
# Parole vietate aggiuntive, solo locali e mai pubblicate: .git/info/guard-denylist (una regex per riga).
set -u
cd "$(git rev-parse --show-toplevel)" || exit 2
MODE="${1:-all}"
FAIL=0
bad() { echo "GUARD: $1"; FAIL=1; }

if [ "$MODE" = "--staged" ]; then
  mapfile -t FILES < <(git diff --cached --name-only --diff-filter=ACMR)
else
  mapfile -t FILES < <(git ls-files)
fi

MAX_BYTES=$((50 * 1024 * 1024))
ALLOWED_AUTHOR='@users\.noreply\.github\.com$'
EMAIL_RE='[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
EMAIL_OK='@users\.noreply\.github\.com|@example\.(com|org)|git@github\.com|noreply@github\.com'
SECRET_RE='(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|hf_[A-Za-z0-9]{30,})'
HOME_RE='(/home/[a-z][a-z0-9_-]*/|/Users/[A-Za-z][A-Za-z0-9_-]*/|/media/[a-z][a-z0-9_-]*/)'
NAME_RE='(^|/)(\.env(\..*)?|.*\.(pem|key|p12|pfx|kdbx|sqlite|db)|id_(rsa|ed25519|ecdsa)|credentials(\.json)?|secrets?\.(json|ya?ml|toml))$'

for f in "${FILES[@]}"; do
  [ -f "$f" ] || continue
  if [[ "$f" =~ $NAME_RE ]] && [[ "$f" != ".env.example" ]]; then bad "file che non va pubblicato: $f"; fi
  case "$f" in *.pdf|*.PDF) bad "PDF nel repo (gli originali non si ridistribuiscono qui): $f";; esac
  size=$(stat -c %s "$f")
  [ "$size" -gt "$MAX_BYTES" ] && bad "file sopra 50 MB: $f"
  grep -Iq . "$f" 2>/dev/null || continue          # salta binari e vuoti
  [ "$f" = "scripts/guard.sh" ] && continue        # questo file contiene i pattern stessi
  hits=$(grep -nE "$SECRET_RE" "$f" | cut -c1-80)
  [ -n "$hits" ] && bad "possibile chiave o token in $f: $(echo "$hits" | cut -d: -f1 | tr '\n' ' ')"
  hits=$(grep -nE "$HOME_RE" "$f" | cut -c1-120)
  [ -n "$hits" ] && bad "percorso personale in $f: $hits"
  case "$f" in corpus/*) ;; *)                     # i testi del corpus possono citare le mail degli autori
    hits=$(grep -noE "$EMAIL_RE" "$f" | grep -vE "$EMAIL_OK")
    [ -n "$hits" ] && bad "indirizzo mail in $f: $hits";;
  esac
  if [ -f .git/info/guard-denylist ]; then
    hits=$(grep -niEf .git/info/guard-denylist "$f" | cut -c1-120)
    [ -n "$hits" ] && bad "parola vietata (elenco locale) in $f: $hits"
  fi
done

# Firma dei commit: solo indirizzo noreply di GitHub.
if [ "$MODE" = "--staged" ]; then
  me=$(git config user.email || true)
  [[ "$me" =~ $ALLOWED_AUTHOR ]] || bad "user.email del repo non e' un noreply di GitHub: ${me:-<vuoto>}"
else
  if git rev-parse -q --verify HEAD >/dev/null; then
    others=$(git log --all --format='%ae%n%ce' | sort -u | grep -vE "$ALLOWED_AUTHOR|^noreply@github\.com$")
    [ -n "$others" ] && bad "firme non ammesse nella storia: $(echo "$others" | tr '\n' ' ')"
  fi
fi

# Segreti con gitleaks (storia completa, oppure solo lo staged).
if [ "${GUARD_SKIP_GITLEAKS:-0}" != "1" ]; then
  if command -v gitleaks >/dev/null; then
    if [ "$MODE" = "--staged" ]; then
      gitleaks protect --staged --no-banner --redact >/dev/null 2>&1 || bad "gitleaks ha trovato un segreto nello staged (gitleaks protect --staged --redact -v)"
    else
      gitleaks detect --no-banner --redact >/dev/null 2>&1 || bad "gitleaks ha trovato un segreto nella storia (gitleaks detect --redact -v)"
    fi
  else
    bad "gitleaks non installato: controllo segreti non eseguito"
  fi
fi

[ "$FAIL" -eq 0 ] && echo "GUARD: pulito (${#FILES[@]} file)"
exit "$FAIL"
