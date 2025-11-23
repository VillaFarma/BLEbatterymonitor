#!/usr/bin/env bash
#
# BLE Battery Monitor - Installation Helper Script
# Automates setup on Raspberry Pi and Linux systems
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}=== BLE Battery Monitor Installation ===${NC}\n"

# Check if running on Linux
if [[ "$OSTYPE" != "linux-gnu"* ]]; then
    echo -e "${RED}ERROR: This script only works on Linux${NC}"
    exit 1
fi

# Check if Python 3.8+ is installed
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}ERROR: Python 3 is not installed${NC}"
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')
echo -e "${GREEN}✓ Python ${PYTHON_VERSION} found${NC}"

# Check Bluetooth support
echo -e "\n${YELLOW}Checking Bluetooth support...${NC}"
if ! command -v hciconfig &> /dev/null; then
    echo -e "${YELLOW}BlueZ tools not found. Installing...${NC}"
    sudo apt-get update
    sudo apt-get install -y bluez
fi

if hciconfig | grep -q "hci"; then
    echo -e "${GREEN}✓ Bluetooth adapter detected${NC}"
else
    echo -e "${RED}WARNING: No Bluetooth adapter found. Check hardware.${NC}"
fi

# Install Python dependencies
echo -e "\n${YELLOW}Installing Python dependencies...${NC}"
pip install -r requirements.txt
echo -e "${GREEN}✓ Dependencies installed${NC}"

# Add user to bluetooth group
echo -e "\n${YELLOW}Configuring Bluetooth permissions...${NC}"
sudo usermod -a -G bluetooth $USER
echo -e "${GREEN}✓ Added $USER to bluetooth group (restart required)${NC}"

# Option to install systemd service
echo -e "\n${YELLOW}Would you like to install as systemd service? (y/n)${NC}"
read -r INSTALL_SERVICE

if [[ $INSTALL_SERVICE == "y" ]]; then
    SERVICE_DIR="/opt/ble-battery-monitor"
    
    echo -e "${YELLOW}Creating service directory: $SERVICE_DIR${NC}"
    sudo mkdir -p $SERVICE_DIR
    
    echo -e "${YELLOW}Copying files...${NC}"
    sudo cp ble_battery_monitor.py $SERVICE_DIR/
    sudo cp requirements.txt $SERVICE_DIR/
    sudo cp README.md $SERVICE_DIR/
    sudo chown -R $USER:$USER $SERVICE_DIR
    
    echo -e "${YELLOW}Installing systemd service...${NC}"
    sudo cp ble-battery-monitor.service /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable ble-battery-monitor.service
    
    echo -e "${GREEN}✓ Systemd service installed${NC}"
    echo -e "   Start with: sudo systemctl start ble-battery-monitor.service"
    echo -e "   View logs:  sudo journalctl -u ble-battery-monitor.service -f"
fi

# Test run
echo -e "\n${YELLOW}Would you like to test the monitor? (y/n)${NC}"
read -r RUN_TEST

if [[ $RUN_TEST == "y" ]]; then
    echo -e "${YELLOW}Running test (20 seconds, output every 5 seconds)...${NC}"
    python3 ble_battery_monitor.py --interval 5 --timeout 10 &
    TEST_PID=$!
    sleep 20
    kill $TEST_PID 2>/dev/null || true
    echo -e "${GREEN}✓ Test completed${NC}"
fi

echo -e "\n${GREEN}=== Installation Complete ===${NC}"
echo -e "\n${YELLOW}Next steps:${NC}"
echo -e "  1. Log out and log back in (for bluetooth group permissions to take effect)"
echo -e "  2. Run: python3 ble_battery_monitor.py --help"
echo -e "  3. See QUICKSTART.md for integration examples"
echo -e "  4. See README.md for full documentation"

echo -e "\n${YELLOW}To restart the service:${NC}"
echo -e "  sudo systemctl restart ble-battery-monitor.service"
