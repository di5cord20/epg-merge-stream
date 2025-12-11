#!/usr/bin/env bash

#
# ==============================================================================
#  EPG Merge Installer for Proxmox LXC
#  Purpose:
#   - Installs system dependencies
#   - Creates directory structure
#   - Downloads scripts and configuration from GitHub
#   - Installs Python virtualenv and packages
#   - Schedules daily cron job at 4 PM
#   - Outputs installation summary
#
#  Usage:
#   bash install.sh
#   OR
#   curl -fsSL https://raw.githubusercontent.com/di5cord20/epg-merge-script/main/install.sh | bash
#
#  Note: Run as root inside your Proxmox LXC
#
# ==============================================================================

set -e

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Styling functions
info() {
    echo -e "${BLUE}ℹ${NC}  $1"
}

success() {
    echo -e "${GREEN}✓${NC}  $1"
}

warn() {
    echo -e "${YELLOW}⚠${NC}  $1"
}

error() {
    echo -e "${RED}✗${NC}  $1"
}

echo "============================================================"
echo " XMLTV IPTV EPG Merge Setup Script"
echo " Proxmox LXC Edition"
echo "============================================================"
echo

# ---------------------------------
# Confirm run location
# ---------------------------------
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
info "Installing in directory: $DIR"
echo

# ---------------------------------
# Check if running as root
# ---------------------------------
if [[ $EUID -ne 0 ]]; then
   error "This script must be run as root"
   exit 1
fi

# ---------------------------------
# Configuration
# ---------------------------------
GITHUB_REPO="https://raw.githubusercontent.com/di5cord20/epg-merge-script/main"
SCRIPTS=(
    "merge_epg_stream.py"
    "run.sh"
    "README.md"
)
CONFIG_FILES=(
    ".env.example"
    "keep_channels.json.example"
)

# ---------------------------------
# Install system dependencies
# ---------------------------------
echo -e "${YELLOW}[1/7] Installing system packages...${NC}"
apt-get update > /dev/null 2>&1 || true
apt-get install -y python3 python3-venv python3-pip cron curl > /dev/null 2>&1
success "System packages installed"

# ---------------------------------
# Create Python virtual environment
# ---------------------------------
echo -e "${YELLOW}[2/7] Creating Python virtualenv...${NC}"
cd "$DIR"
python3 -m venv venv
source venv/bin/activate
success "Virtual environment created"

# ---------------------------------
# Install Python packages
# ---------------------------------
echo -e "${YELLOW}[3/7] Installing Python dependencies...${NC}"
pip install --quiet requests psutil beautifulsoup4
success "Python packages installed"

# ---------------------------------
# Create directory structure
# ---------------------------------
echo -e "${YELLOW}[4/7] Creating directories...${NC}"
mkdir -p logs downloads archive iptv/epgs
success "Directories created"

# ---------------------------------
# Download scripts from GitHub
# ---------------------------------
echo -e "${YELLOW}[5/7] Downloading scripts from GitHub...${NC}"
for script in "${SCRIPTS[@]}"; do
    url="$GITHUB_REPO/$script"
    dest="$DIR/$script"
    info "Downloading $script..."
    if curl -fsSL "$url" -o "$dest"; then
        chmod +x "$dest" 2>/dev/null || true
        success "Downloaded $script"
    else
        error "Failed to download $script from $url"
        exit 1
    fi
done

# ---------------------------------
# Download configuration templates
# ---------------------------------
echo -e "${YELLOW}[6/7] Downloading configuration templates...${NC}"
for config in "${CONFIG_FILES[@]}"; do
    url="$GITHUB_REPO/$config"
    dest="$DIR/$config"
    info "Downloading $config..."
    if curl -fsSL "$url" -o "$dest"; then
        success "Downloaded $config"
    else
        error "Failed to download $config from $url"
        exit 1
    fi
done

# ---------------------------------
# Prompt for cron setup
# ---------------------------------
echo
read -p "Do you want to add a daily cron job (4 PM local time, days=3)? [y/N]: " RESP
if [[ "$RESP" =~ ^[Yy]$ ]]; then
    CRON_CMD="cd $DIR && ./run.sh --days 3 >> logs/cron.log 2>&1"
    (crontab -l 2>/dev/null || echo ""; echo "# EPG Merge - Daily at 4 PM"; echo "0 16 * * * $CRON_CMD") | crontab -
    success "Cron job created (daily at 16:00 = 4 PM)"
    CRON_SET=true
else
    warn "Cron job not configured"
    CRON_SET=false
fi

# ---------------------------------
# Final summary
# ---------------------------------
echo
echo "============================================================"
echo " INSTALL COMPLETE ✓"
echo "============================================================"
echo
info "Installation directory: $DIR"
echo
info "Downloaded from GitHub:"
for script in "${SCRIPTS[@]}"; do
    echo "   $script"
done
echo
info "Downloaded configuration templates:"
for config in "${CONFIG_FILES[@]}"; do
    echo "   $config"
done
echo
info "Created directories:"
echo "   logs/  downloads/  archive/  iptv/epgs/"
echo
info "Python dependencies installed:"
echo "   requests, psutil, beautifulsoup4"
echo
if $CRON_SET; then
    info "Cron job configured:"
    echo "   0 16 * * * cd $DIR && ./run.sh --days 3 >> logs/cron.log 2>&1"
else
    info "Cron job: NOT configured (optional)"
fi
echo
info "Next steps:"
echo
echo "   1. Create configuration files from templates:"
echo "      cd $DIR"
echo "      cp .env.example .env"
echo "      cp keep_channels.json.example keep_channels.json"
echo
echo "   2. Edit .env with your settings:"
echo "      nano .env"
echo "      - Set EPG_SOURCE (iptv or gracenote)"
echo "      - Set XML_SOURCES (countries to download)"
echo "      - Set TIMEZONE (your timezone)"
echo "      - Configure other paths/settings as needed"
echo
echo "   3. Edit keep_channels.json with your channels:"
echo "      nano keep_channels.json"
echo "      - Add or remove channel entries"
echo "      - Include both IPTV and Gracenote IDs for flexibility"
echo
echo "   4. Test the script manually:"
echo "      ./run.sh --days 3 --force"
echo
echo "   5. Check logs for results:"
echo "      tail -50 logs/merge_log.txt"
echo
echo "   6. Read full documentation:"
echo "      less README.md"
echo
echo "============================================================"
echo
success "Setup complete! Start with step 1 above."
echo