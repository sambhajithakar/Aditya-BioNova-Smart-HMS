#!/usr/bin/env bash
# Build the release-candidate package from a committed tree (M9.12).
#
#   scripts/make_release.sh <version> [path/to/demo.apk]
#
# Output in dist/:
#   aditya-bionova-hms-<version>.zip   — the package below, zipped
#   aditya-bionova-hms-<version>/
#     source/aditya-bionova-hms-<version>-source.zip  (git archive of HEAD: tracked files only)
#     docs/        user manual, onboarding, Android install, deployment, security, tests, pilot
#     android/     the demo APK if given (debug-signed; NOT for Play Store or real patients)
#     SHA256SUMS
#
# Uses git archive so that untracked files, local env files and secrets can
# never enter the package. Refuses to run with uncommitted changes.
set -euo pipefail

VERSION="${1:?usage: make_release.sh <version> [demo.apk]}"
APK="${2:-}"
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

if [[ ! "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.]+)?$ ]]; then
  echo "version must look like 1.0.0-rc1" >&2; exit 2
fi
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "commit or stash your changes first: the package is built from HEAD" >&2; exit 1
fi

NAME="aditya-bionova-hms-$VERSION"
OUT="dist/$NAME"
rm -rf "$OUT" "dist/$NAME.zip"
mkdir -p "$OUT/source" "$OUT/docs"

git archive --format=zip --prefix="$NAME/" -o "$OUT/source/$NAME-source.zip" HEAD

DOCS=(README.md CHANGELOG.md DEPLOYMENT.md SECURITY_CHECKLIST.md TEST_RESULTS.md
      MODULE_COMPLETION_MATRIX.md OWNER_DECISIONS_REQUIRED.md PENDING_TASKS.md
      API_DOCUMENTATION.md DATABASE_SCHEMA.md LICENSES.md
      docs/USER_MANUAL.md docs/ONBOARDING_GUIDE.md docs/ANDROID_INSTALL.md
      docs/SECURITY_ASSESSMENT.md docs/PILOT_READINESS_REPORT.md docs/RELEASE_READINESS.md
      docs/COMMERCIAL_FEATURE_MATRIX.md docs/DEMO.md docs/FHIR.md docs/DEVICE_SUPPORT.md
      docs/AI_EVALUATION.md docs/MOBILE_OFFLINE_SYNC.md)
for f in "${DOCS[@]}"; do
  [ -f "$f" ] || { echo "missing document: $f" >&2; exit 1; }
  cp "$f" "$OUT/docs/"
done

if [ -n "$APK" ]; then
  [ -f "$APK" ] || { echo "APK not found: $APK" >&2; exit 1; }
  mkdir -p "$OUT/android"
  cp "$APK" "$OUT/android/$NAME-demo.apk"
  cat > "$OUT/android/README.txt" <<'EOF'
Demo APK — debug-signed, synthetic data only.
Not published to the Play Store and not for real patients.
Install steps: docs/ANDROID_INSTALL.md
EOF
fi

cat > "$OUT/README.txt" <<EOF
Aditya BioNova Smart HMS — $VERSION (release candidate)
Built from commit $(git rev-parse HEAD) on $(date -u +%Y-%m-%dT%H:%M:%SZ).

This is a RELEASE CANDIDATE for a supervised pilot with synthetic or test data.
It is NOT approved for real patient data or commercial production until the
independent security, privacy, clinical and regulatory reviews listed in
docs/SECURITY_ASSESSMENT.md and docs/PILOT_READINESS_REPORT.md are complete.

Start here: docs/PILOT_READINESS_REPORT.md, then docs/DEPLOYMENT.md.
EOF

(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
(cd dist && zip -qr "$NAME.zip" "$NAME")
echo "built dist/$NAME.zip"
sha256sum "dist/$NAME.zip"
