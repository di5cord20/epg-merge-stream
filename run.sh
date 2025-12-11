#!/usr/bin/env bash

#
# ==============================================================================
#  EPG Merge Manual Run Script
#  Purpose: Easy manual execution with environment overrides
#
#  Usage:
#    ./run.sh [OPTIONS]
#    ./run.sh --days 3
#    ./run.sh --days 7 --force
#    ./run.sh --epg-source gracenote --days 3
#    ./run.sh --help
#
# ==============================================================================

set -e

# Script directory (handles running from anywhere)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m'

# Help message
show_help() {
    cat << EOF
Usage: ./run.sh [OPTIONS]

Script Options:
  --days {3,7,14}           Days of EPG data (default: from .env DAYS_DEFAULT)
  --force                   Force merge even if no changes detected
  --help                    Show this help message

Environment Override Options (override .env values):
  --epg-source {iptv|gracenote}        Override EPG_SOURCE
  --timezone TIMEZONE                  Override TIMEZONE (e.g. America/Toronto)
  --output-dir DIR                     Override OUTPUT_DIR
  --output-file FILE                   Override OUTPUT_FILE
  --download-dir DIR                   Override DOWNLOAD_DIR
  --archive-dir DIR                    Override ARCHIVE_DIR
  --log-dir DIR                        Override LOG_DIR
  --keep-channels-json FILE            Override KEEP_CHANNELS_JSON
  --xml-sources SOURCE1,SOURCE2        Override XML_SOURCES
  --enable-notification {true|false}   Override ENABLE_NOTIFICATION
  --discord-webhook URL                Override DISCORD_WEBHOOK

Examples:
  ./run.sh                                    # Use all .env defaults
  ./run.sh --days 3                           # 3-day EPG
  ./run.sh --days 7 --force                   # 7-day EPG, force run
  ./run.sh --epg-source gracenote --days 3   # Gracenote source, 3 days
  ./run.sh --epg-source iptv --enable-notification true  # Enable Discord
  ./run.sh --days 14 --timezone America/New_York --force

EOF
}

# Check if help requested
if [[ "$1" == "--help" || "$1" == "-h" ]]; then
    show_help
    exit 0
fi

# Check if .env exists
if [[ ! -f ".env" ]]; then
    echo -e "${RED}✗ Error: .env not found in $SCRIPT_DIR${NC}"
    exit 1
fi

# Check if virtualenv exists
if [[ ! -d "venv" ]]; then
    echo -e "${RED}✗ Error: venv not found. Run installation first.${NC}"
    exit 1
fi

# Initialize environment overrides
ENV_OVERRIDES=()
SCRIPT_ARGS=()

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        # Script-specific options (pass to Python script)
        --days)
            SCRIPT_ARGS+=("$1" "$2")
            shift 2
            ;;
        --force)
            SCRIPT_ARGS+=("$1")
            shift
            ;;
        # Environment overrides
        --epg-source)
            ENV_OVERRIDES+=("EPG_SOURCE=$2")
            shift 2
            ;;
        --timezone)
            ENV_OVERRIDES+=("TIMEZONE=$2")
            shift 2
            ;;
        --output-dir)
            ENV_OVERRIDES+=("OUTPUT_DIR=$2")
            shift 2
            ;;
        --output-file)
            ENV_OVERRIDES+=("OUTPUT_FILE=$2")
            shift 2
            ;;
        --download-dir)
            ENV_OVERRIDES+=("DOWNLOAD_DIR=$2")
            shift 2
            ;;
        --archive-dir)
            ENV_OVERRIDES+=("ARCHIVE_DIR=$2")
            shift 2
            ;;
        --log-dir)
            ENV_OVERRIDES+=("LOG_DIR=$2")
            shift 2
            ;;
        --keep-channels-json)
            ENV_OVERRIDES+=("KEEP_CHANNELS_JSON=$2")
            shift 2
            ;;
        --xml-sources)
            ENV_OVERRIDES+=("XML_SOURCES=$2")
            shift 2
            ;;
        --enable-notification)
            ENV_OVERRIDES+=("ENABLE_NOTIFICATION=$2")
            shift 2
            ;;
        --discord-webhook)
            ENV_OVERRIDES+=("DISCORD_WEBHOOK=$2")
            shift 2
            ;;
        *)
            echo -e "${RED}✗ Unknown option: $1${NC}"
            show_help
            exit 1
            ;;
    esac
done

# Activate virtualenv
source venv/bin/activate

echo -e "${GREEN}✓ Virtual environment activated${NC}"

# Display environment overrides if any
if [[ ${#ENV_OVERRIDES[@]} -gt 0 ]]; then
    echo -e "${BLUE}ℹ Environment overrides:${NC}"
    for override in "${ENV_OVERRIDES[@]}"; do
        echo "  $override"
    done
    echo
fi

# Build and display command
CMD="python3 merge_epg_stream.py ${SCRIPT_ARGS[@]}"
echo -e "${YELLOW}Running: ${ENV_OVERRIDES[@]} $CMD${NC}"
echo

# Run the merge script with environment overrides and arguments
if [[ ${#ENV_OVERRIDES[@]} -gt 0 ]]; then
    env "${ENV_OVERRIDES[@]}" python3 merge_epg_stream.py "${SCRIPT_ARGS[@]}"
else
    python3 merge_epg_stream.py "${SCRIPT_ARGS[@]}"
fi

EXIT_CODE=$?

echo
if [[ $EXIT_CODE -eq 0 ]]; then
    echo -e "${GREEN}✓ Script completed successfully${NC}"
else
    echo -e "${RED}✗ Script failed with exit code $EXIT_CODE${NC}"
fi

exit $EXIT_CODE