#!/usr/bin/env python3

"""
================================================================================
 Script Name: merge_epg_stream.py

 Description:
   Downloads multiple XMLTV EPG sources from a remote index, merges and filters
   them by channel id, outputs a compressed merged file, archives older outputs,
   records run metrics into state.json, and optionally sends Discord rich embed
   notifications. Uses a .env file and JSON-based channel mapping as the single
   source of configuration.

 Key Features:
   • Configuration from .env only (no extra txt lists)
   • JSON-based channel mapping (input_keep_channels.json) with source grouping
   • Source-aware channel filtering (IPTV vs Gracenote)
   • Support for IPTV and Gracenote EPG sources
   • Streamed XML merge for low memory
   • Local timezone everywhere via TIMEZONE in .env
   • Parallel downloads saved to DOWNLOAD_DIR
   • Output written directly into OUTPUT_DIR
   • Archive rotation using ROTATE_MERGED + ROTATE_XML
   • Log rotation and retention based on LOG_RETENTION_DAYS
   • Full run metrics (RAM, runtime, size)
   • Discord alerts (enable/disable, rich embed)
   • Missing keep channel detection with source hints
   • Channel drop alert with threshold (absolute or percent)
   • Exactly one Discord notification per script execution

 Requirements:
   Python 3.8+
   pip install requests psutil beautifulsoup4

================================================================================
"""

import os
import sys
import json
import time
import gzip
import copy
import shutil
import hashlib
import argparse
import logging
import requests
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor, as_completed
import psutil
from bs4 import BeautifulSoup


# ---------------------------
# ENV LOADER
# ---------------------------
def load_env(path=".env"):
    cfg = {}
    p = Path(path)
    if not p.exists():
        return cfg
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        if "#" in val:
            val = val.split("#", 1)[0].strip()
        cfg[key.strip()] = val.strip()
    return cfg


ENV = load_env(".env")


def env(key, default=""):
    # Check environment variable first (command line override)
    if key in os.environ:
        return os.environ[key]
    # Fall back to .env file
    return ENV.get(key, default)


# ---------------------------
# TIMEZONE support
# ---------------------------
try:
    from zoneinfo import ZoneInfo  # Python 3.9+
    TZ = ZoneInfo(env("TIMEZONE", "America/Toronto"))
except ImportError:
    import pytz
    TZ = pytz.timezone(env("TIMEZONE", "America/Toronto"))


def now():
    return datetime.now(TZ)


# ---------------------------
# CONFIG (lazy-loaded to respect env overrides)
# ---------------------------
_config = None

def get_config():
    global _config
    if _config is not None:
        return _config
    
    _config = {
        "DAYS_DEFAULT": int(env("DAYS_DEFAULT", "3")),
        "XML_SOURCES": [s.strip() for s in env("XML_SOURCES", "").split(",") if s.strip()],
        "REMOTE_INDEX": env("REMOTE_INDEX", "https://share.jesmann.com/"),
        "EPG_SOURCE": env("EPG_SOURCE", "iptv").lower(),
        "DOWNLOAD_DIR": env("DOWNLOAD_DIR", "downloads"),
        "OUTPUT_DIR": env("OUTPUT_DIR", "iptv/epgs"),
        "OUTPUT_FILE": env("OUTPUT_FILE", "merged.xml.gz"),
        "ARCHIVE_DIR": env("ARCHIVE_DIR", "archive"),
        "LOG_DIR": env("LOG_DIR", "logs"),
        "KEEP_CHANNELS_JSON": env("KEEP_CHANNELS_JSON", "input_keep_channels.json"),
        "ENABLE_NOTIFICATION": env("ENABLE_NOTIFICATION", "false").lower() == "true",
        "DISCORD_WEBHOOK": env("DISCORD_WEBHOOK", "").strip(),
        "ENABLE_CHANNEL_DROP_ALERT": env("ENABLE_CHANNEL_DROP_ALERT", "true").lower() == "true",
        "CHANNEL_DROP_TYPE": env("CHANNEL_DROP_TYPE", "percent").lower(),
        "CHANNEL_DROP_THRESHOLD": float(env("CHANNEL_DROP_THRESHOLD", "10")),
        "LOG_RETENTION_DAYS": int(env("LOG_RETENTION_DAYS", "30")),
        "ROTATE_MERGED": int(env("ROTATE_MERGED", "5")),
        "ROTATE_XML": int(env("ROTATE_XML", "3")),
        "STATE_FILE": env("STATE_FILE", "state.json"),
    }
    
    os.makedirs(_config["LOG_DIR"], exist_ok=True)
    os.makedirs(_config["ARCHIVE_DIR"], exist_ok=True)
    os.makedirs(_config["OUTPUT_DIR"], exist_ok=True)
    os.makedirs(_config["DOWNLOAD_DIR"], exist_ok=True)
    
    return _config


# ---------------------------
# LOGGING
# ---------------------------
def setup_logging():
    cfg = get_config()
    log_file = os.path.join(cfg["LOG_DIR"], "merge_log.txt")
    
    logging.basicConfig(
        filename=log_file,
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )


log = None
warn = None
err = None

def get_logger():
    global log, warn, err
    if log is None:
        setup_logging()
        log = logging.getLogger("merge_epg").info
        warn = logging.getLogger("merge_epg").warning
        err = logging.getLogger("merge_epg").error
    return log, warn, err


def separator():
    cfg = get_config()
    l, w, e = get_logger()
    line = "=" * 100
    header = f"\n{line}\n🕒 New Run Started: {now().strftime('%Y-%m-%d %H:%M:%S')} [{cfg['EPG_SOURCE'].upper()}]\n{line}\n"
    l(header)
    print(header)


# ---------------------------
# STATE HELPERS
# ---------------------------
def load_state():
    cfg = get_config()
    if not os.path.exists(cfg["STATE_FILE"]):
        return {}
    try:
        return json.load(open(cfg["STATE_FILE"]))
    except:
        return {}


def save_state(state):
    cfg = get_config()
    tmp = cfg["STATE_FILE"] + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp, cfg["STATE_FILE"])


# ---------------------------
# JSON CHANNEL MAPPING
# ---------------------------
def load_keep_channels_json(json_path):
    """
    Load JSON channel mapping file and return structure.
    
    Expected format:
    {
      "SourceFile.xml.gz": [
        {"iptv": "channel_id_1", "gracenote": "12345"},
        {"iptv": "channel_id_2", "gracenote": "67890"}
      ],
      ...
    }
    
    Returns: dict of source_file -> list of channel dicts
    """
    l, w, e = get_logger()
    
    if not os.path.exists(json_path):
        msg = f"Channel mapping file not found: {json_path}"
        e(msg)
        return None
    
    try:
        with open(json_path, "r") as f:
            data = json.load(f)
        l(f"✅ Loaded channel mapping from {json_path}")
        return data
    except json.JSONDecodeError as ex:
        e(f"❌ Invalid JSON in {json_path}: {ex}")
        return None
    except Exception as ex:
        e(f"❌ Failed to load {json_path}: {ex}")
        return None


def build_keep_set(json_data, source, xml_sources):
    """
    Build a keep set of channel IDs for the active EPG source.
    
    Args:
        json_data: dict from JSON file
        source: "iptv" or "gracenote"
        xml_sources: list of XML source files to process
    
    Returns:
        tuple: (keep_set, channel_hints)
        - keep_set: set of channel IDs to keep
        - channel_hints: dict mapping channel_id -> (source_file, iptv_name/gracenote_id)
    """
    l, w, e = get_logger()
    
    keep_set = set()
    channel_hints = {}
    
    for xml_file in xml_sources:
        if xml_file not in json_data:
            w(f"⚠️ No channel mapping found for {xml_file}")
            continue
        
        channels = json_data[xml_file]
        if not isinstance(channels, list):
            w(f"⚠️ Invalid channel list for {xml_file}")
            continue
        
        for ch in channels:
            if not isinstance(ch, dict):
                w(f"⚠️ Invalid channel entry in {xml_file}")
                continue
            
            if source not in ch:
                w(f"⚠️ Missing '{source}' key in {xml_file}: {ch}")
                continue
            
            channel_id = ch[source].strip()
            if channel_id:
                keep_set.add(channel_id)
                # Store hint: (source_file, display_name)
                # For IPTV, use the IPTV name; for Gracenote, use the IPTV name if available
                display = ch.get("iptv", ch.get("gracenote", channel_id))
                channel_hints[channel_id] = (xml_file, display)
    
    l(f"🔎 Built keep set for '{source}' source: {len(keep_set)} channels across {len(xml_sources)} files")
    return keep_set, channel_hints


# ---------------------------
# REMOTE INDEX
# ---------------------------
def get_remote_index(days, source):
    cfg = get_config()
    base = cfg["REMOTE_INDEX"]
    
    if source == "gracenote":
        if days == 3:
            return urljoin(base, "3daygracenote/")
        if days == 7:
            return urljoin(base, "7daygracenote/")
        if days == 14:
            return urljoin(base, "")
    else:  # iptv (default)
        if days == 3:
            return urljoin(base, "3dayiptv/")
        if days == 7:
            return urljoin(base, "7dayiptv/")
        if days == 14:
            return urljoin(base, "iptv/")
    
    return base


# ---------------------------
# HASH
# ---------------------------
def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------
# REMOTE TIMESTAMPS
# ---------------------------
def get_remote_timestamps(remote, xml_names):
    ts = {}
    try:
        r = requests.get(remote, timeout=30)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for tr in soup.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) < 3:
                continue
            link = tds[1].find("a")
            if not link:
                continue
            fn = link.text.strip()
            if fn not in xml_names:
                continue
            try:
                dt = datetime.strptime(tds[2].text.strip(), "%Y-%m-%d %H:%M")
                dt = dt.replace(tzinfo=TZ)
                ts[fn] = dt
            except:
                pass
    except Exception as e:
        warn(f"⚠️ Could not retrieve timestamps: {e}")
    return ts


# ---------------------------
# DOWNLOADING
# ---------------------------
def download_file(url, dest):
    fn = os.path.basename(url)
    path = os.path.join(dest, fn)
    try:
        r = requests.get(url, timeout=120, stream=True)
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_content(8192):
                if chunk:
                    f.write(chunk)
        log(f"✅ Downloaded: {url}")
        return path
    except Exception as e:
        err(f"❌ Download failed {url}: {e}")
        return None


def parallel_download(urls, dest):
    results = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(download_file, u, dest): u for u in urls}
        for f in as_completed(futs):
            res = f.result()
            if res:
                results.append(res)
    return results


# ---------------------------
# MERGE XML STREAMING
# ---------------------------
def open_xml(path):
    return gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")


def merge_stream(files, keep, channel_hints):
    """
    Merge multiple XML files using streamed parsing.
    
    Args:
        files: list of file paths to merge
        keep: set of channel IDs to keep
        channel_hints: dict mapping channel_id -> (source_file, display_name)
    
    Returns:
        tuple: (root_element, present_channels, total_channels, total_programs)
    """
    l, w, e = get_logger()
    channels = []
    programmes = []
    seen_ch = set()
    seen_prog = set()
    tc = tp = 0

    for fp in files:
        try:
            for event, elem in ET.iterparse(open_xml(fp), events=("end",)):
                tag = elem.tag
                if "}" in tag:
                    tag = tag.split("}", 1)[1]

                if tag == "channel":
                    cid = elem.get("id")
                    if cid in keep and cid not in seen_ch:
                        channels.append(copy.deepcopy(elem))
                        seen_ch.add(cid)
                        # Log with source hint if available
                        hint = ""
                        if cid in channel_hints:
                            src_file, display = channel_hints[cid]
                            hint = f" ({display} from {src_file})"
                        l(f"  ✓ Channel: {cid}{hint}")
                        tc += 1
                    elem.clear()

                elif tag == "programme":
                    cid = elem.get("channel")
                    key = (cid, elem.get("start"))
                    if cid in keep and key not in seen_prog:
                        programmes.append(copy.deepcopy(elem))
                        seen_prog.add(key)
                        tp += 1
                    elem.clear()

        except Exception as e:
            warn(f"⚠️ Skipped malformed XML {fp}: {e}")

    root = ET.Element("tv")
    for ch in channels:
        root.append(ch)
    for prog in programmes:
        root.append(prog)

    return root, seen_ch, tc, tp


def write_gzip(root, path):
    tree = ET.ElementTree(root)
    with gzip.open(path, "wb") as f:
        tree.write(f, encoding="utf-8", xml_declaration=True)


# ---------------------------
# DISCORD
# ---------------------------
def send_discord_embed(title, desc=None, fields=None, color=0x2ECC71):
    cfg = get_config()
    if not cfg["ENABLE_NOTIFICATION"] or not cfg["DISCORD_WEBHOOK"]:
        return
    ts_utc = now().astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    embed = {
        "title": title,
        "color": color,
        "timestamp": ts_utc,
        "fields": fields or []
    }
    try:
        requests.post(cfg["DISCORD_WEBHOOK"], json={"embeds": [embed]}, timeout=10)
        l, w, e = get_logger()
        l("📣 Discord embed sent")
    except Exception as ex:
        l, w, e = get_logger()
        w(f"⚠️ Discord failed: {ex}")


# ---------------------------
# ALERT HELPERS
# ---------------------------
def missing_keep(keep, present):
    return sorted([c for c in keep if c not in present])


def channel_drop(prev, cur):
    cfg = get_config()
    if prev is None:
        return False, 0
    if cfg["CHANNEL_DROP_TYPE"] == "absolute":
        d = prev - cur
        return d >= cfg["CHANNEL_DROP_THRESHOLD"], d
    if prev == 0:
        return False, 0
    pct = ((prev - cur) / prev) * 100
    return pct >= cfg["CHANNEL_DROP_THRESHOLD"], round(pct, 2)


# ---------------------------
# ARCHIVE ROTATION
# ---------------------------
def rotate(pattern, limit):
    cfg = get_config()
    files = sorted(Path(cfg["ARCHIVE_DIR"]).glob(f"{pattern}.*"), reverse=True)
    l, w, e = get_logger()
    for f in files[limit:]:
        try:
            f.unlink()
            l(f"🧹 Deleted old archive: {f.name}")
        except:
            pass


# ---------------------------
# FINAL DISCORD + STATE
# ---------------------------
def send_final(state, days, start, tc, tp, alerts, channel_hints, keep_set, success=True, unchanged=False):
    cfg = get_config()
    l, w, e = get_logger()
    
    duration = round(time.time() - start, 2)
    mem = round(psutil.Process().memory_info().rss / 1024 / 1024, 2)
    out = os.path.join(cfg["OUTPUT_DIR"], cfg["OUTPUT_FILE"])
    size = round(os.path.getsize(out) / 1024 / 1024, 2) if os.path.exists(out) else 0

    status = "SUCCESS" if success else "FAILURE"
    if unchanged:
        status = "NO CHANGE"

    state.update({
        "last_status": status,
        "last_success": now().isoformat(),
        "channels": tc,
        "programs": tp,
        "duration_seconds": duration,
        "memory_mb": mem,
        "output_size_mb": size,
        "days_used": days,
        "epg_source": cfg["EPG_SOURCE"]
    })
    save_state(state)

    fields = [
        {"name": "Source", "value": cfg["EPG_SOURCE"].upper(), "inline": True},
        {"name": "Days", "value": str(days), "inline": True},
        {"name": "Channels", "value": str(tc), "inline": True},
        {"name": "Programs", "value": str(tp), "inline": True},
        {"name": "Size (MB)", "value": f"{size}", "inline": True},
        {"name": "RAM (MB)", "value": f"{mem}", "inline": True},
        {"name": "Runtime (s)", "value": f"{duration}", "inline": True},
    ]

    for a in alerts:
        fields.append({"name": a["title"], "value": a["value"], "inline": False})
        if "file" in a:
            fields.append({"name": "File", "value": a["file"], "inline": False})

    send_discord_embed(
        f"EPG Merge {status}",
        fields=fields,
        color=0x2ECC71 if success else 0xE74C3C
    )

    l("🏁 Merge process complete")


# ---------------------------
# MAIN
# ---------------------------
def main(days, force):
    cfg = get_config()
    l, w, e = get_logger()
    
    separator()
    
    state = load_state()
    start = time.time()

    previous = state.get("channels")
    alerts = []

    # Load JSON channel mapping
    json_data = load_keep_channels_json(cfg["KEEP_CHANNELS_JSON"])
    if json_data is None:
        msg = f"Failed to load channel mapping: {cfg['KEEP_CHANNELS_JSON']}"
        e(msg)
        alerts.append({"title": "Configuration Error", "value": msg})
        send_final(state, days, start, 0, 0, alerts, {}, set(), success=False)
        return

    # Build keep set for active EPG source
    keep_set, channel_hints = build_keep_set(json_data, cfg["EPG_SOURCE"], cfg["XML_SOURCES"])
    if not keep_set:
        msg = f"No channels found for source '{cfg['EPG_SOURCE']}' in {cfg['KEEP_CHANNELS_JSON']}"
        e(msg)
        alerts.append({"title": "Configuration Error", "value": msg})
        send_final(state, days, start, 0, 0, alerts, channel_hints, keep_set, success=False)
        return

    remote = get_remote_index(days, cfg["EPG_SOURCE"])
    urls = [urljoin(remote, s) for s in cfg["XML_SOURCES"]]
    l(f"🚀 Starting EPG merge from {remote} (source: {cfg['EPG_SOURCE']}, channels: {len(keep_set)})")

    state_days = state.get("days_used")
    state_source = state.get("epg_source", "iptv")
    
    if not force and (state_days is not None and state_days != days):
        l(f"ℹ️ days_changed detected (previous={state_days}, current={days}) — forcing merge")
        force = True
    
    if not force and state_source != cfg["EPG_SOURCE"]:
        l(f"ℹ️ EPG source changed (previous={state_source}, current={cfg['EPG_SOURCE']}) — forcing merge")
        force = True

    if not force:
        ts = get_remote_timestamps(remote, cfg["XML_SOURCES"])
        if ts:
            latest = max(ts.values())
            last = None
            if state.get("last_success"):
                try:
                    last = datetime.fromisoformat(state["last_success"])
                except:
                    pass
            if last and last >= latest:
                l("ℹ️ No change detected — exiting")
                return

    l("⬇️ Downloading sources...")
    files = parallel_download(urls, cfg["DOWNLOAD_DIR"])
    if not files:
        msg = "No files downloaded"
        e(msg)
        alerts.append({"title": "Merge Error", "value": msg})
        send_final(state, days, start, 0, 0, alerts, channel_hints, keep_set, success=False)
        return

    l(f"📝 Merging XML files with channel filtering...")
    root, present, tc, tp = merge_stream(files, keep_set, channel_hints)
    l(f"📊 Merge complete: {tc} channels, {tp} programs")

    if tc == 0 or tp == 0:
        msg = f"Invalid merge (channels={tc}, programs={tp})"
        e(msg)
        alerts.append({"title": "Merge Error", "value": msg})
        send_final(state, days, start, tc, tp, alerts, channel_hints, keep_set, success=False)
        return

    out = os.path.join(cfg["OUTPUT_DIR"], cfg["OUTPUT_FILE"])
    tmp = out + ".tmp"
    write_gzip(root, tmp)

    newhash = file_hash(tmp)
    oldhash = file_hash(out) if os.path.exists(out) else None

    if newhash == oldhash and not force:
        os.remove(tmp)
        alerts.append({"title": "No Change", "value": "Output unchanged"})
        send_final(state, days, start, tc, tp, alerts, channel_hints, keep_set, unchanged=True)
        return

    os.replace(tmp, out)

    ts = now().strftime("%Y%m%d_%H%M%S")
    for fp in files:
        base = os.path.basename(fp)
        arch = os.path.join(cfg["ARCHIVE_DIR"], f"{base}.{ts}")
        shutil.copy2(fp, arch)
        l(f"📦 Archived {base} -> {arch}")
        rotate(base, cfg["ROTATE_XML"])

    missing = missing_keep(keep_set, present)
    if missing:
        w(f"⚠️ Missing keep channels: {len(missing)} items")
        ts2 = now().strftime("%Y%m%d_%H%M%S")
        miss_file = os.path.join(cfg["LOG_DIR"], f"missing_keep_channels_{ts2}.txt")
        with open(miss_file, "w") as f:
            for ch_id in missing:
                # Include source hint if available
                hint = ""
                if ch_id in channel_hints:
                    src_file, display = channel_hints[ch_id]
                    hint = f" (from {src_file}, display: {display})"
                f.write(f"{ch_id}{hint}\n")
        alerts.append({
            "title": "Missing keep channels",
            "value": f"{len(missing)} missing",
            "file": miss_file
        })

    if cfg["ENABLE_CHANNEL_DROP_ALERT"]:
        dropped, val = channel_drop(previous, tc)
        if dropped:
            alerts.append({"title": "Channel Drop", "value": f"{val} ({cfg['CHANNEL_DROP_TYPE']})"})

    send_final(state, days, start, tc, tp, alerts, channel_hints, keep_set, success=True)


# ---------------------------
# ENTRYPOINT
# ---------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=None, choices=[3, 7, 14])
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    cfg = get_config()
    l, w, e = get_logger()
    
    days = args.days if args.days is not None else cfg["DAYS_DEFAULT"]
    
    if cfg["EPG_SOURCE"] not in ["iptv", "gracenote"]:
        e(f"Invalid EPG_SOURCE: {cfg['EPG_SOURCE']}. Must be 'iptv' or 'gracenote'")
        sys.exit(1)

    try:
        main(days, args.force)
    except Exception as ex:
        l, w, e = get_logger()
        e(f"Unhandled exception: {ex}")
        send_discord_embed("EPG Merge FAILED", str(ex), color=0xE74C3C)
        sys.exit(1)