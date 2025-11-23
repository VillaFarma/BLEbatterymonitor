# BLE Battery Monitor - Usage Examples & Commands Reference

Quick reference for common usage patterns and commands.

## 🚀 Basic Usage

### Run Monitor (Foreground)
```bash
python3 ble_battery_monitor.py
# Output to stdout every 30 seconds
# Debug logs to stderr
```

### Run with Debug Output
```bash
python3 ble_battery_monitor.py --debug
# Verbose logging showing all device connections and reads
```

### Run with Custom Interval
```bash
# Output every 10 seconds
python3 ble_battery_monitor.py --interval 10

# Output every 60 seconds (less frequent)
python3 ble_battery_monitor.py --interval 60
```

### Run in Background
```bash
python3 ble_battery_monitor.py > battery_data.jsonl &

# Get PID
jobs -l

# Stop it
kill %1
```

---

## 🔧 Advanced Options

### Use Alternate Bluetooth Interface
```bash
# If you have multiple Bluetooth adapters
python3 ble_battery_monitor.py --interface hci1

# List available interfaces
hciconfig
```

### Adjust Scan Timeout
```bash
# Faster but fewer devices
python3 ble_battery_monitor.py --timeout 5

# Thorough but slower
python3 ble_battery_monitor.py --timeout 15
```

### Limit Device Tracking
```bash
# Only track first 20 devices (good for low-memory devices)
python3 ble_battery_monitor.py --max-devices 20

# Track many devices
python3 ble_battery_monitor.py --max-devices 200
```

### Combine Multiple Options
```bash
python3 ble_battery_monitor.py \
  --interface hci0 \
  --interval 15 \
  --timeout 8 \
  --max-devices 100 \
  --debug
```

---

## 🏠 Home Assistant Integration

### MQTT Piping (Simplest)
```bash
# Requires mosquitto-clients: sudo apt install mosquitto-clients

python3 ble_battery_monitor.py | while read json; do
  mosquitto_pub -h 192.168.1.100 -t home/ble/battery -m "$json"
done
```

### Using Integration Script
```bash
# Automatic discovery and per-device topics
python3 integrate_ha_mqtt.py --broker 192.168.1.100
```

### REST API Endpoint
```bash
# Start web server exposing battery data
python3 << 'EOF'
import json
from flask import Flask, jsonify
import subprocess

app = Flask(__name__)
data = []

def update_data():
    global data
    proc = subprocess.Popen(
        ['python3', 'ble_battery_monitor.py', '--interval', '30'],
        stdout=subprocess.PIPE, text=True
    )
    for line in proc.stdout:
        data = json.loads(line)

@app.route('/api/batteries')
def batteries():
    return jsonify(data)

if __name__ == '__main__':
    from threading import Thread
    Thread(target=update_data, daemon=True).start()
    app.run(host='0.0.0.0', port=5000)
EOF

# Access at: http://localhost:5000/api/batteries
```

---

## 🔍 Diagnostics & Troubleshooting

### Run System Check
```bash
python3 debug_ble.py
# Tests: Bluetooth interface, device discovery, connections
```

### Inspect Specific Device
```bash
python3 debug_ble.py --device AA:BB:CC:DD:EE:FF
# Shows all services and readable characteristics
```

### Scan for Available Devices
```bash
hcitool lescan
# Shows all nearby BLE devices
hcitool lescan --duplicates
# Shows duplicates (more detailed)
```

### Check Bluetooth Status
```bash
systemctl status bluetooth

# Restart Bluetooth service
sudo systemctl restart bluetooth

# Enable Bluetooth on boot
sudo systemctl enable bluetooth
```

### Monitor Service Logs
```bash
sudo journalctl -u ble-battery-monitor.service -f
# Follow logs in real-time

sudo journalctl -u ble-battery-monitor.service --since "10 minutes ago"
# Show logs from last 10 minutes

sudo journalctl -u ble-battery-monitor.service -n 100
# Show last 100 log lines
```

---

## 📊 Data Logging & Analysis

### Log to File
```bash
# Append all output to file
python3 ble_battery_monitor.py >> battery_data.jsonl

# Capture both stdout and stderr
python3 ble_battery_monitor.py >> battery_data.log 2>&1

# Log with timestamp
python3 ble_battery_monitor.py | while read line; do
  echo "[$(date +'%Y-%m-%d %H:%M:%S')] $line" >> battery.log
done
```

### Query JSON Log File
```bash
# Pretty print
jq '.' battery_data.jsonl

# Get all device names
jq '.[].name' battery_data.jsonl

# Filter devices above 50% battery
jq '.[] | select(.battery_level >= 50)' battery_data.jsonl

# Get MAC addresses
jq '.[].mac' battery_data.jsonl

# Count devices
jq 'length' battery_data.jsonl
```

### Parse with Python
```bash
python3 << 'EOF'
import json

with open('battery_data.jsonl', 'r') as f:
    for line in f:
        devices = json.loads(line)
        for dev in devices:
            print(f"{dev['mac']}: {dev['battery_level']}%")
EOF
```

### InfluxDB Time-Series
```bash
python3 ble_battery_monitor.py | while read json; do
  echo "$json" | jq -r '.[] | 
    "battery,mac=\(.mac) level=\(.battery_level),rssi=\(.rssi)"' | \
    curl --data-binary @- \
      "http://localhost:8086/api/v1/write?db=iot"
done
```

---

## 🖥️ Systemd Service Management

### Install as Service
```bash
# Copy files
sudo mkdir -p /opt/ble-battery-monitor
sudo cp ble_battery_monitor.py /opt/ble-battery-monitor/
sudo cp ble-battery-monitor.service /etc/systemd/system/

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable ble-battery-monitor.service
sudo systemctl start ble-battery-monitor.service
```

### Service Control
```bash
# Status
sudo systemctl status ble-battery-monitor.service

# Stop
sudo systemctl stop ble-battery-monitor.service

# Restart
sudo systemctl restart ble-battery-monitor.service

# Reload config
sudo systemctl daemon-reload

# View logs
sudo journalctl -u ble-battery-monitor.service -f
```

### Modify Service Parameters
```bash
# Edit service file
sudo nano /etc/systemd/system/ble-battery-monitor.service

# Change this line under [Service]:
# ExecStart=/usr/bin/python3 /opt/ble-battery-monitor/ble_battery_monitor.py --interval 60

# Reload and restart
sudo systemctl daemon-reload
sudo systemctl restart ble-battery-monitor.service
```

---

## 🐍 Python Integration

### Import as Module (Future)
```python
# From another Python script
import asyncio
from ble_battery_monitor import BLEBatteryMonitor

async def main():
    monitor = BLEBatteryMonitor(interface="hci0", output_interval=30)
    await monitor.start()

asyncio.run(main())
```

### Parse Output in Real-Time
```python
import json
import subprocess

process = subprocess.Popen(
    ["python3", "ble_battery_monitor.py"],
    stdout=subprocess.PIPE,
    text=True
)

for line in process.stdout:
    devices = json.loads(line)
    for dev in devices:
        print(f"Device: {dev['name']}, Battery: {dev['battery_level']}%")
```

### Watch for Low Battery
```python
import json
import subprocess

THRESHOLD = 20

process = subprocess.Popen(
    ["python3", "ble_battery_monitor.py"],
    stdout=subprocess.PIPE,
    text=True
)

for line in process.stdout:
    devices = json.loads(line)
    for dev in devices:
        if dev['battery_level'] and dev['battery_level'] < THRESHOLD:
            print(f"⚠️  LOW BATTERY: {dev['name']} ({dev['battery_level']}%)")
```

---

## 🐳 Docker Usage

### Run in Container
```bash
docker run -it --network host --device /dev/mem \
  --privileged \
  -v /var/run/dbus:/var/run/dbus \
  ble-monitor:latest
```

### Docker Compose
```yaml
version: '3.8'
services:
  ble-monitor:
    build: .
    network_mode: host
    privileged: true
    devices:
      - /dev/mem:/dev/mem
    volumes:
      - /var/run/dbus:/var/run/dbus
    environment:
      - BLE_INTERVAL=30
      - BLE_INTERFACE=hci0
    restart: unless-stopped
```

Start with: `docker-compose up -d`

---

## 📱 Node-RED Integration

### HTTP Input Node
1. Add "http in" node → GET /ble-battery
2. Add "exec" node → `python3 ble_battery_monitor.py --interval 5`
3. Add "json" node
4. Add "http response" node
5. Connect and deploy

### MQTT Input Node
1. Add "mqtt in" node → Topic: `home/ble/battery`
2. Payload type: JSON
3. Connect to Home Assistant dashboard

### Processing Example
```javascript
// Node-RED function node
var devices = JSON.parse(msg.payload);
var low_battery = devices.filter(d => d.battery_level < 30);

if (low_battery.length > 0) {
    msg.payload = "Low battery: " + 
        low_battery.map(d => d.name).join(", ");
    return msg;
}
```

---

## 🎯 Cron/Scheduling

### Hourly Data Collection
```bash
# Add to crontab (crontab -e)
0 * * * * /usr/bin/python3 /home/pi/ble_battery_monitor.py --interval 5 >> /tmp/battery_hourly.jsonl
```

### Daily Report
```bash
# Create daily_report.sh
#!/bin/bash
DATE=$(date +%Y-%m-%d)
python3 ble_battery_monitor.py --interval 5 > battery_$DATE.jsonl
echo "Battery report for $DATE saved"

# Add to crontab
0 0 * * * /home/pi/daily_report.sh
```

### Cleanup Old Logs
```bash
# Remove logs older than 7 days
0 2 * * * find /tmp/battery_*.jsonl -mtime +7 -delete
```

---

## 🔐 Security Hardening

### Run with Limited Permissions
```bash
# Create dedicated user
sudo useradd -r -s /bin/false ble-monitor

# Set ownership
sudo chown ble-monitor:ble-monitor /opt/ble-battery-monitor
sudo chown ble-monitor:ble-monitor /var/log/ble-battery

# Add to bluetooth group
sudo usermod -a -G bluetooth ble-monitor

# Update systemd service User field
# User=ble-monitor
```

### AppArmor Profile (Optional)
```bash
# /etc/apparmor.d/ble-battery-monitor
#include <tunables/global>

/opt/ble-battery-monitor/ble_battery_monitor.py {
  #include <abstractions/base>
  
  /opt/ble-battery-monitor/** r,
  /sys/class/bluetooth/** r,
  /dev/mem rw,
  /run/dbus/system_bus_socket rw,
}
```

---

## 📈 Performance Monitoring

### CPU Usage
```bash
# Monitor while running
top -p $(pgrep -f ble_battery_monitor.py)

# Log CPU stats
while true; do
  ps aux | grep ble_battery_monitor | grep -v grep
  sleep 60
done >> cpu_stats.log
```

### Memory Usage
```bash
# Check current
ps aux | grep ble_battery_monitor

# Monitor over time
watch -n 1 'ps aux | grep ble_battery_monitor'
```

### Bluetooth Stats
```bash
# Check adapter stats
hcitool stat

# Monitor scan activity
sudo btmon | grep -i "scan\|connect"
```

---

## 🆘 Emergency Troubleshooting

### Bluetooth Won't Start
```bash
# Kill any hanging processes
sudo pkill -f ble_battery_monitor

# Reset Bluetooth
sudo systemctl restart bluetooth
sudo rfkill unblock bluetooth

# Check logs
dmesg | tail -20
sudo journalctl -u bluetooth -f
```

### High CPU Caught in Loop
```bash
# Kill the process
pkill -f ble_battery_monitor

# Start with conservative settings
python3 ble_battery_monitor.py --timeout 5 --interval 60
```

### Permission Issues
```bash
# Fix bluetooth group access
sudo usermod -a -G bluetooth $USER
# Must log out and back in!

# Or use sudo temporarily
sudo python3 ble_battery_monitor.py
```

### No Output After Start
```bash
# Check if process is running
ps aux | grep ble_battery_monitor

# Check stderr for errors
python3 ble_battery_monitor.py 2>&1 | head -20

# Enable debug
python3 ble_battery_monitor.py --debug
```

---

## 📞 Getting Help

### Enable Full Debugging
```bash
python3 ble_battery_monitor.py --debug 2>&1 | tee full_debug.log
# Run for 2-3 minutes, then share the log
```

### Run Diagnostics
```bash
python3 debug_ble.py > diagnostics.txt
# Captures system info and device details
```

### Collect System Info
```bash
echo "=== System Info ===" > system_info.txt
uname -a >> system_info.txt
python3 --version >> system_info.txt
pip list | grep bleak >> system_info.txt

echo "=== Bluetooth ===" >> system_info.txt
hciconfig >> system_info.txt

echo "=== Errors ===" >> system_info.txt
python3 ble_battery_monitor.py --debug 2>&1 | head -50 >> system_info.txt
```

---

## 📋 Command Cheat Sheet

| Task | Command |
|------|---------|
| Test installation | `python3 debug_ble.py` |
| Basic run | `python3 ble_battery_monitor.py` |
| Debug mode | `python3 ble_battery_monitor.py --debug` |
| Fast updates | `python3 ble_battery_monitor.py --interval 10` |
| Slow updates | `python3 ble_battery_monitor.py --interval 60` |
| Install service | `./install.sh` |
| Start service | `sudo systemctl start ble-battery-monitor.service` |
| View logs | `sudo journalctl -u ble-battery-monitor -f` |
| MQTT bridge | `python3 integrate_ha_mqtt.py --broker 192.168.1.100` |
| Save to file | `python3 ble_battery_monitor.py >> data.jsonl` |
| Parse JSON | `jq '.[] | .name' data.jsonl` |

---

For more information, see:
- **QUICKSTART.md** - 5-minute setup
- **README.md** - Full documentation
- **CONFIG_EXAMPLES.md** - Configuration examples
- **PROJECT_OVERVIEW.md** - Architecture and design
