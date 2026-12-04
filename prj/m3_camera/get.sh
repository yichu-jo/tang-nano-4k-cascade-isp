#!/bin/sh
# usage: get.sh <url> <dest>
u="$1"; d="$2"
i=0
while [ $i -lt 6 ]; do
  i=$((i+1))
  curl -sS -L --retry 2 -m 60 "$u" -o "$d" 2>/dev/null
  s=$(stat -c%s "$d" 2>/dev/null || echo 0)
  if [ "$s" -gt 200 ]; then echo "OK   $s  $d"; exit 0; fi
  sleep 2
done
echo "FAIL $d"
