# Day Trader (Android)

Compose app that starts/stops and monitors the Python agent in `../robinhood-day-agent`.
The agent can't run on the phone, so the app talks to `server.py` (added to the agent repo) over HTTPS (cleartext is disabled).

## Run
1. Set up `robinhood-day-agent` as described in its README. From that directory, start the server with
   `.venv/bin/python server.py --paper` on macOS/Linux or `.\.venv\Scripts\python.exe server.py --paper` on Windows
   (simulated; omit `--paper` for LIVE, which logs a warning but does not ask for confirmation).
   It creates a self-signed certificate in `certs/` (needs `openssl`), then prints an access token,
   the certificate SHA-256 fingerprint and the URLs. It listens on port 8787.
2. `./gradlew :app:installDebug`, open the app, tap **Server**, and enter the URL, token and the
   **Certificate SHA-256** printed by the server. The app trusts only that exact certificate.
   The default URL is `https://192.168.1.241:8787`. On an emulator, use `https://10.0.2.2:8787`
   to reach the host machine. A saved URL that still uses the old port 9090 is switched to 8787 on launch.
   Leave the fingerprint empty only if the server has a publicly trusted certificate.
   Deleting `certs/` regenerates the certificate and changes the fingerprint.

## Screens
- **Live**: Start/Stop, mode, P&L, what each market (stocks/crypto) is doing right now (screening, trading,
  closed) and the symbol being analyzed, open positions, approved symbols with distance to their buy zone,
  and a live activity feed (analyzing / approved / denied / bought / sold).
  Each stock/crypto card shows its change today next to the symbol and a small price chart underneath
  (dashed line = entry or buy price). The day starts at midnight ET: the change is measured from the last
  price before midnight ET (the previous close for stocks, the 12:00 AM ET price for crypto).
- **History**: filter All / Bought / Sold / Analyzed (approved + denied) / Screening history, with prices, shares,
  targets, stops, entry/exit, P&L and win rate, and the reason for every denial.
  **Screening history** lists every symbol approved during screening with its price, predicted buy/sell
  prices, expected gain, swing days, average swing, average volume and sentiment.
- **Details**: tap any stock/crypto (Live cards, activity feed, History) for its price, change today and a larger
  chart; today's open (with % change since the open)/high/low/volume and day range; 52-week range, 1-year change, average volume, market cap
  (stocks) and 50/200-day averages; your position and the agent's prediction when present; and the agent's
  recent activity for that symbol. Refreshes every 5 seconds while open.

Stopping with open positions asks whether to sell them or keep them (kept positions are not monitored until restart).

## Test
`./gradlew :app:testDebugUnitTest`

## Directory archive tool

Requires Python 3.12 or newer; no third-party packages. From this repository:

```sh
# Pack all of ~/robinhood-day-agent into an extensionless binary file.
python3 tools/directory_archive.py pack ~/a7f2

# Restore into a new directory, retaining original filenames and extensions.
python3 tools/directory_archive.py restore ~/a7f2 ~/robinhood-day-agent-restored

# Optionally choose a different source directory.
python3 tools/directory_archive.py pack ~/b8e3 --source /path/to/source
```

The file is a gzip-compressed tar archive, **not encrypted**: anyone with access can
read its contents using standard archive tools. All entries, including hidden files
(potentially credentials), binary files, and empty directories, are included.
Internal relative symbolic links, hard links, modification times, and executable
permissions are retained. Special files and unsafe links are rejected; safe extraction
does not restore ownership or privileged permission bits. The source is unchanged.
Output files must be outside the source and must not already exist. Restoration
requires a nonexistent destination with an existing parent directory; corrupt or
unsafe archives are rejected before publishing the restored directory.

Tool tests: `python3 -B -m unittest discover -s tools -p 'test_*.py'`.
