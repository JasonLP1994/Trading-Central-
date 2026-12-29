#!/bin/bash
# Downloads past Nasdaq prices from an OANDA PRACTICE (demo) account. Run it on your own Mac:
#
#     bash ~/Downloads/get_oanda_prices.sh          2024 up to yesterday
#     bash ~/Downloads/get_oanda_prices.sh older    2018 to 2023, for checking setups on unseen prices
#     bash ~/Downloads/get_oanda_prices.sh minute   2024 up to yesterday in 1-minute candles (a longer download)
#
# It can only read prices, and only from OANDA's practice address. It cannot place a trade.
# Your key is typed in hidden, kept in memory only while this runs, and never saved or shown.
# Needs nothing installed: it uses the bash, curl and zip that come with every Mac.
set -u
umask 077
ADDRESS="https://api-fxpractice.oanda.com/v3/instruments/NAS100_USD/candles"
START=1704153600                       # 2 January 2024, the first day in our holiday calendar
STEP=$((17 * 86400))                   # 17 days of 5-minute bars stays under OANDA's 5,000 limit
NOW=$(date +%s)
END=$((NOW - NOW % 86400))             # up to midnight (UTC) at the start of today
LABEL=""; SIZE=M5
case "${1:-}" in
  "") ;;
  older) START=1514851200; END=1704067200; LABEL="older-" ;;     # 2 January 2018 to the end of 2023
  minute) SIZE=M1; STEP=$((3 * 86400)); LABEL="1min-" ;;          # 3 days of 1-minute bars is 4,320
  *) echo "STOPPED: use no extra word, or one of these: older, minute"; exit 1 ;;
esac

stop() { echo; echo "STOPPED: $1"; [ -n "${WORK:-}" ] && rm -rf "$WORK"; exit 1; }
trap 'stop "cancelled. Nothing was kept."' INT TERM

echo "Past Nasdaq prices from your OANDA PRACTICE account (read only)."
echo "Use a key made in your DEMO account. Never a real-money key."
echo "Paste the key and press Return. You will not see anything appear; that is normal."
read -r -s -p "Practice key: " KEY; echo
KEY=$(printf '%s' "$KEY" | tr -d '[:space:]')
case "$KEY" in ""|*[!0-9A-Za-z-]*) stop "that does not look like an OANDA key. Nothing was sent.";; esac

WORK=$(mktemp -d "${TMPDIR:-/tmp}/oanda.XXXXXX") || stop "could not make a temporary folder."
TOTAL=$(( (END - START + STEP - 1) / STEP )); PART=0; FROM=$START
while [ "$FROM" -lt "$END" ]; do
  TO=$((FROM + STEP)); [ "$TO" -gt "$END" ] && TO=$END
  PART=$((PART + 1)); FILE=$(printf '%s/part-%03d.json' "$WORK" "$PART")
  printf '\rDownloading part %d of %d ...' "$PART" "$TOTAL"
  # The key goes to curl through a pipe, so it never appears in the list of running programs.
  CODE=$(printf 'header = "Authorization: Bearer %s"\n' "$KEY" | curl -q -sS -K - \
    --proto '=https' --max-time 90 --retry 3 -o "$FILE" -w '%{http_code}' \
    -H "Accept-Datetime-Format: UNIX" \
    "$ADDRESS?price=MBA&granularity=$SIZE&from=$FROM&to=$TO") || stop "could not reach OANDA. Check your internet and try again."
  case "$CODE" in
    200) grep -q '"candles"' "$FILE" || stop "OANDA's answer was not price data." ;;
    401|403) stop "OANDA did not accept this key. Make a new one in your DEMO account and try again." ;;
    400|404) stop "OANDA refused the request ($CODE). Your account may not offer the Nasdaq CFD: $(head -c 300 "$FILE")" ;;
    *) stop "OANDA answered with error $CODE. Please try again later." ;;
  esac
  FROM=$TO
done
unset KEY
echo
OUT="$HOME/oanda-nas100-$LABEL$(date +%Y%m%d-%H%M%S).zip"
(cd "$WORK" && zip -q -X "$OUT" part-*.json) || stop "could not write the zip file."
rm -rf "$WORK"
echo "DONE. Prices saved to: $OUT"
echo "Your key is not in this file. Send the zip to Claude in the chat."
command -v open >/dev/null && open -R "$OUT"
exit 0
