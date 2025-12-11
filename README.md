# EPG Merge Stream - Custom IPTV EPG Generator

Tired of bloated EPG files with thousands of channels you don't watch? **EPG Merge Stream** downloads multiple XMLTV EPG sources, filters them to only the channels you care about, and generates a lean, customized `merged.xml.gz` file—automatically, on schedule.

This script piggy-backs on the amazing work [jesmann](https://share.jesmann.com/) has built and leverages the epgs he creates daily. This scirpt is intended for users who want to filter jesmann's provided epgs to the channels you want thus reducing file size (potentially significantly).

**EPG Merge Stream** lets you:

✅ Select **which countries/sources** you want  
✅ Choose **exactly which channels** to keep  
✅ Automatically **download and filter** on a schedule  
✅ Receive **Discord notifications** on success/failure  
✅ Track **run metrics** (channels, programs, file size, runtime)  
✅ Detect **missing or dropped channels** with alerts  

Result: A lean, fast EPG file with **only the channels you need**.

---

## Quick Start (5 minutes)

### Step 1: Download and Run the Installer

As **root**, run this single command:

```bash
curl -fsSL https://raw.githubusercontent.com/di5cord20/epg-merge-script/main/install.sh | bash
```

Or if you prefer to review the script first:

```bash
curl -fsSL https://raw.githubusercontent.com/di5cord20/epg-merge-script/main/install.sh -o install.sh
# Review the script
cat install.sh
# Run it
bash install.sh
```

**What the installer does:**
- Installs Python 3, pip, virtualenv, and dependencies
- Creates directory structure (`logs/`, `downloads/`, `archive/`, `iptv/epgs/`)
- Downloads `merge_epg_stream.py`, `run.sh`, and `README.md` from GitHub
- Downloads `.env.example` and `keep_channels.json.example` templates
- Creates a Python virtual environment with required packages
- Optionally sets up a daily cron job at 4 PM

### Step 2: Create Configuration Files

```bash
cd /path/to/epg-merge-stream

# Copy templates to actual config files
cp .env.example .env
cp keep_channels.json.example keep_channels.json
```

### Step 3: Edit Configuration

**Edit `.env`:**
```bash
nano .env
```

Key settings to configure:
- `EPG_SOURCE`: `iptv` or `gracenote` (default: `iptv`)
- `TIMEZONE`: Your timezone (default: `America/Toronto`)
- `XML_SOURCES`: Which countries to download (e.g., `NorthAmerica.xml.gz,UnitedKingdom.xml.gz`)

**Edit `keep_channels.json`:**
```bash
nano keep_channels.json
```

Add your channels, grouped by source file. Each channel needs both IPTV and Gracenote IDs:

```json
{
  "NorthAmerica.xml.gz": [
    {
      "iptv": "GlobalTorontoHD(GLOBAL)(CIIIDT).ca",
      "gracenote": "44792"
    },
    {
      "iptv": "CTVTorontoHD(CTV)(CFTODT).ca",
      "gracenote": "44784"
    }
  ],
  "UnitedKingdom.xml.gz": [
    {
      "iptv": "BBC_One(BBC)(BBCONE).uk",
      "gracenote": "52001"
    }
  ]
}
```

The script uses the channel ID matching your `EPG_SOURCE` setting.

### Step 4: Test the Script

```bash
./run.sh --days 3 --force
```

Check the log output and verify `iptv/epgs/merged.xml.gz` was created:

```bash
ls -lh iptv/epgs/merged.xml.gz
tail -50 logs/merge_log.txt
```

### Step 5: (Optional) Enable Discord Notifications

1. Create a Discord webhook (right-click channel → Edit Channel → Integrations → Webhooks)
2. Edit `.env`:
   ```properties
   ENABLE_NOTIFICATION=true
   DISCORD_WEBHOOK=https://discord.com/api/webhooks/YOUR_ID/YOUR_TOKEN
   ```
3. Test: `./run.sh --force`

---

## Features

- 🌍 **Multi-source support**: Combine EPGs from multiple countries/sources
- 🔧 **Flexible filtering**: JSON-based channel mapping with readable names
- ⚡ **Streaming merge**: Low memory footprint (efficient for lightweight devices)
- 🗜️ **Auto compression**: Output as `.xml.gz` for instant app loading
- 📅 **Smart scheduling**: Cron-friendly with change detection (skips redundant runs)
- 💾 **Archive rotation**: Keeps recent backups, auto-cleans old files
- 📊 **Detailed logging**: Human-readable logs with metrics
- 🔔 **Discord alerts**: Rich embeds with run status and alerts
- 🛡️ **Graceful failure handling**: Detects and reports errors
- 🌐 **Dual EPG support**: IPTV or Gracenote sources (with 3/7/14-day options)

---

## Configuration Reference

### `.env` Parameters

| Parameter | Default | Purpose |
|-----------|---------|---------|
| `DAYS_DEFAULT` | `3` | Default EPG days (3, 7, or 14) |
| `TIMEZONE` | `America/Toronto` | Timezone for logging and scheduling |
| `XML_SOURCES` | `NorthAmerica.xml.gz,UnitedKingdom.xml.gz` | Comma-separated EPG source files |
| `EPG_SOURCE` | `iptv` | Which channel ID type to use: `iptv` or `gracenote` |
| `REMOTE_INDEX` | `https://share.jesmann.com/` | Base URL for EPG files |
| `DOWNLOAD_DIR` | `downloads` | Where to store downloaded XML files |
| `OUTPUT_DIR` | `iptv/epgs` | Where to write final merged.xml.gz |
| `OUTPUT_FILE` | `merged.xml.gz` | Output filename |
| `ARCHIVE_DIR` | `archive` | Where to store backups |
| `LOG_DIR` | `logs` | Where to write logs |
| `KEEP_CHANNELS_JSON` | `keep_channels.json` | Your channel mapping file |
| `ENABLE_NOTIFICATION` | `false` | Enable Discord webhooks |
| `DISCORD_WEBHOOK` | `` | Discord webhook URL |
| `ENABLE_CHANNEL_DROP_ALERT` | `true` | Alert if channels drop below threshold |
| `CHANNEL_DROP_TYPE` | `percent` | Measure drops as `percent` or `absolute` |
| `CHANNEL_DROP_THRESHOLD` | `10` | Drop threshold (10% or 10 channels) |
| `LOG_RETENTION_DAYS` | `30` | Days to keep log files |
| `ROTATE_MERGED` | `5` | Keep this many merged output backups |
| `ROTATE_XML` | `3` | Keep this many downloaded XML backups |
| `STATE_FILE` | `state.json` | File for storing run metrics |

### CLI Flags (via `run.sh`)

```bash
./run.sh                              # Use .env defaults
./run.sh --days 3                     # Override days
./run.sh --days 7 --force             # Force merge even if unchanged
./run.sh --epg-source gracenote       # Switch EPG source
./run.sh --enable-notification true   # Enable Discord for this run
./run.sh --help                       # Show all options
```

Any `.env` setting can be overridden at runtime:

```bash
./run.sh --timezone America/New_York --output-dir /mnt/storage/epgs
./run.sh --xml-sources Canada.xml.gz,UK.xml.gz --days 7
```

---

## Directory Structure

After installation and first run:

```
epg-merge-stream/
├── merge_epg_stream.py              # Main script (downloaded)
├── run.sh                           # Wrapper (downloaded)
├── README.md                        # Documentation (downloaded)
├── .env                             # Your configuration
├── keep_channels.json               # Your channel list
├── state.json                       # Run metrics (auto-created)
├── venv/                            # Python virtual environment
├── downloads/                       # Downloaded XML files
├── iptv/epgs/
│   └── merged.xml.gz                # ← Your final EPG file
├── archive/                         # Backups
└── logs/
    ├── merge_log.txt                # Detailed logs
    └── missing_keep_channels_*.txt  # Missing channel reports
```

---

## Usage Examples

### Run Manually

```bash
# Test with 3-day EPG, force run
./run.sh --days 3 --force

# Download 7-day EPG
./run.sh --days 7

# Switch to Gracenote source
./run.sh --epg-source gracenote --days 3

# Check what options are available
./run.sh --help
```

### View Logs

```bash
# Last 50 lines of merge log
tail -50 logs/merge_log.txt

# Follow logs in real-time
tail -f logs/merge_log.txt

# View missing channels
cat logs/missing_keep_channels_*.txt

# Check last run metrics
cat state.json | jq '.'
```

### Schedule with Cron

If you didn't enable cron during installation:

```bash
crontab -e
```

Add this line to run daily at 4 PM:

```cron
TZ=America/Toronto
0 16 * * * cd /path/to/epg-merge-stream && ./run.sh >> logs/cron.log 2>&1
```

---

## Troubleshooting

### Script won't run / "permission denied"

```bash
chmod +x run.sh merge_epg_stream.py
```

### "No files downloaded"

Check your `.env`:
- `XML_SOURCES` must match available files at `REMOTE_INDEX`
- `REMOTE_INDEX` must be accessible
- Test: `curl https://share.jesmann.com/3dayiptv/`

### "Failed to load channel mapping"

Validate your `input_keep_channels.json`:
- Check at [jsonlint.com](https://www.jsonlint.com/)
- Source filenames must match `XML_SOURCES` exactly
- Channel IDs must be quoted strings

### "Invalid merge (channels=0, programs=0)"

- Verify channels in your JSON exist in the remote source
- Confirm `EPG_SOURCE` (iptv vs gracenote) matches your JSON
- Check that source files were actually downloaded

### Cron job not running

```bash
# Verify crontab entry
crontab -l

# Check system cron logs
journalctl -u cron -f    # systemd systems
tail -f /var/log/syslog  # syslog systems

# Test script manually
cd /path/to/epg-merge-stream && ./run.sh --days 3
```

---

## Performance Tips

### Large EPG files?
- Use 3-day option: `./run.sh --days 3`
- Limit channels in `keep_channels.json`
- Run at off-peak hours (edit cron to 2 AM)

### Slow/limited devices?
- Reduce archive retention: `ROTATE_XML=2`
- Run weekly instead of daily
- Use 7-day EPG instead of 14-day

### Bandwidth-conscious?
- Mix 3-day daily runs with 7-day weekly runs
- Only download sources you need in `XML_SOURCES`
- Set `ROTATE_XML=2` to keep only recent downloads

---

## License

MIT License - Free to use, modify, and distribute.

---

## Acknowledgments

Built on top of the excellent public EPG sources from [jesmann](https://share.jesmann.com/).