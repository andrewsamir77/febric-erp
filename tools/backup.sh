#!/usr/bin/env bash
# نسخة احتياطية يومية (§10): pg_dump مضغوط، وبنحتفظ بآخر 14 نسخة.
set -euo pipefail
OUT_DIR="${1:-./backups}"
KEEP=14
mkdir -p "$OUT_DIR"
DB_HOST="${PGHOST:-127.0.0.1}"
DB_PORT="${PGPORT:-5432}"
DB_NAME="${PGDATABASE:-fabric}"
DB_USER="${PGUSER:-postgres}"
STAMP="$(date +%Y%m%d-%H%M%S)"
FILE="$OUT_DIR/fabric-$STAMP.sql.gz"
echo "نسخة احتياطية: $FILE"
PGPASSWORD="${PGPASSWORD:-}" pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" \
    --no-owner --no-privileges "$DB_NAME" | gzip -9 > "$FILE"
echo "اتعملت: $(du -h "$FILE" | cut -f1)"
ls -1t "$OUT_DIR"/fabric-*.sql.gz 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm -f
echo "عدد النسخ المحفوظة: $(ls -1 "$OUT_DIR"/fabric-*.sql.gz 2>/dev/null | wc -l)"
echo "للاسترجاع:  gunzip -c $FILE | psql -h $DB_HOST -p $DB_PORT -U $DB_USER $DB_NAME"
