# BLE Battery Monitor - Configuration Examples
#
# This file contains example configurations for different use cases.
# Copy the appropriate section and adapt to your needs.

# ============================================================================
# EXAMPLE 1: Home Assistant Integration (30s interval, standard settings)
# ============================================================================
# Recommended for typical home automation setups
#
# Command:
#   python3 ble_battery_monitor.py --interval 30 --timeout 10
#
# Setup script for piping to MQTT:
#   #!/bin/bash
#   BROKER="192.168.1.100"
#   TOPIC="homeassistant/sensor/ble_battery"
#
#   python3 ble_battery_monitor.py --interval 30 | while read json; do
#     mosquitto_pub -h $BROKER -t $TOPIC -m "$json"
#   done


# ============================================================================
# EXAMPLE 2: Raspberry Pi Zero / Low Power (60s interval, conservative)
# ============================================================================
# For devices with limited CPU/memory
#
# Command:
#   python3 ble_battery_monitor.py \
#     --interface hci0 \
#     --interval 60 \
#     --timeout 5 \
#     --max-devices 20
#
# Systemd service override:
#   [Service]
#   MemoryLimit=128M
#   CPUQuota=25%
#   ExecStart=/usr/bin/python3 /opt/ble-battery-monitor/ble_battery_monitor.py \
#       --interval 60 --timeout 5 --max-devices 20


# ============================================================================
# EXAMPLE 3: Active Office Monitoring (10s interval, aggressive)
# ============================================================================
# For frequently-changing battery states (rapid charging detection)
#
# Command:
#   python3 ble_battery_monitor.py \
#     --interval 10 \
#     --timeout 15 \
#     --max-devices 100
#
# Use case: Office with many wireless peripherals (mice, keyboards, headsets)


# ============================================================================
# EXAMPLE 4: InfluxDB Time-Series Logging
# ============================================================================
# Store battery data in InfluxDB for Grafana visualization
#
# Script:
#   #!/bin/bash
#   INFLUX_HOST="localhost"
#   INFLUX_PORT="8086"
#   INFLUX_DB="iot"
#
#   python3 ble_battery_monitor.py --interval 30 | while read json; do
#     # Convert JSON to InfluxDB line protocol
#     echo "$json" | jq -r '.[] | 
#       "battery,mac=\(.mac),id=\(.id) " +
#       "battery_level=\(.battery_level),rssi=\(.rssi)"' | \
#     curl --data-binary @- \
#       "http://$INFLUX_HOST:$INFLUX_PORT/api/v1/write?db=$INFLUX_DB"
#   done


# ============================================================================
# EXAMPLE 5: Node-RED HTTP Server
# ============================================================================
# Expose battery data via HTTP endpoint for Node-RED integration
#
# Python wrapper script:
#   #!/usr/bin/env python3
#   import json
#   import subprocess
#   from flask import Flask, jsonify
#
#   app = Flask(__name__)
#   latest_data = []
#
#   def update_data():
#       global latest_data
#       proc = subprocess.Popen(
#           ['python3', 'ble_battery_monitor.py', '--interval', '30'],
#           stdout=subprocess.PIPE,
#           text=True
#       )
#       for line in proc.stdout:
#           latest_data = json.loads(line)
#
#   @app.route('/api/batteries')
#   def get_batteries():
#       return jsonify(latest_data)
#
#   if __name__ == '__main__':
#       import threading
#       thread = threading.Thread(target=update_data, daemon=True)
#       thread.start()
#       app.run(host='0.0.0.0', port=5000)


# ============================================================================
# EXAMPLE 6: Multiple Bluetooth Adapters (Mesh Coverage)
# ============================================================================
# Use multiple Bluetooth interfaces for wider coverage
#
# Start on hci0:
#   python3 ble_battery_monitor.py --interface hci0 --interval 30 > hci0.jsonl &
#
# Start on hci1:
#   python3 ble_battery_monitor.py --interface hci1 --interval 30 > hci1.jsonl &
#
# Merge and deduplicate by MAC address:
#   #!/bin/bash
#   python3 << 'EOF'
#   import json
#   import sys
#   from collections import OrderedDict
#
#   devices = OrderedDict()
#   
#   for line in sys.stdin:
#       try:
#           data = json.loads(line)
#           for dev in data:
#               # Keep device with best RSSI
#               if dev['mac'] not in devices or \
#                  dev['rssi'] > devices[dev['mac']]['rssi']:
#                   devices[dev['mac']] = dev
#           print(json.dumps(list(devices.values())))
#       except json.JSONDecodeError:
#           pass
#   EOF


# ============================================================================
# EXAMPLE 7: Environmental Sensor Integration
# ============================================================================
# Monitor battery devices alongside environmental sensors
#
# Composite data structure:
#   {
#     "timestamp": "2025-11-23T12:34:56Z",
#     "location": "Living Room",
#     "environment": {
#       "temperature": 21.5,
#       "humidity": 45
#     },
#     "batteries": [...]
#   }


# ============================================================================
# EXAMPLE 8: Docker Deployment
# ============================================================================
# Dockerfile:
#   FROM python:3.10-slim
#   RUN apt-get update && apt-get install -y bluez
#   WORKDIR /app
#   COPY requirements.txt .
#   RUN pip install -r requirements.txt
#   COPY ble_battery_monitor.py .
#   ENTRYPOINT ["python3", "ble_battery_monitor.py"]
#   CMD ["--interval", "30"]
#
# docker-compose.yml:
#   version: '3.8'
#   services:
#     ble-monitor:
#       build: .
#       network_mode: host
#       devices:
#         - /dev/mem:/dev/mem
#       privileged: true
#       restart: unless-stopped
#       command: --interface hci0 --interval 30
#       volumes:
#         - ./output:/app/output


# ============================================================================
# EXAMPLE 9: Filter Specific Device Types
# ============================================================================
# Monitor only known devices (whitelist)
#
# Python wrapper:
#   #!/usr/bin/env python3
#   import json
#   import sys
#
#   KNOWN_DEVICES = {
#       "AA:BB:CC:DD:EE:FF": "Office Mouse",
#       "11:22:33:44:55:66": "Keyboard",
#   }
#
#   for line in sys.stdin:
#       try:
#           data = json.loads(line)
#           filtered = [d for d in data if d['mac'] in KNOWN_DEVICES]
#           print(json.dumps(filtered))
#       except:
#           pass


# ============================================================================
# EXAMPLE 10: Systemd Socket Activation
# ============================================================================
# Advanced: Run as socket-activated service
#
# /etc/systemd/system/ble-battery-monitor.socket:
#   [Unit]
#   Description=BLE Battery Monitor Socket
#
#   [Socket]
#   ListenFIFO=/run/ble-battery-monitor/data.fifo
#   Accept=no
#
#   [Install]
#   WantedBy=sockets.target
#
# /etc/systemd/system/ble-battery-monitor.service:
#   [Unit]
#   Description=BLE Battery Monitor
#   Requires=ble-battery-monitor.socket
#
#   [Service]
#   ExecStart=/usr/bin/python3 /opt/ble-battery-monitor/ble_battery_monitor.py


# ============================================================================
# PERFORMANCE TUNING GUIDE
# ============================================================================
#
# Parameter Effects:
#
# --interval (output frequency):
#   10s   → Fast updates, high throughput, more CPU
#   30s   → Balanced (recommended)
#   60s   → Low throughput, minimal CPU
#
# --timeout (scan duration):
#   5s    → Quick scans, lower latency, fewer devices discovered
#   10s   → Balanced (default)
#   15s   → Thorough scans, higher latency
#
# --max-devices:
#   10    → Memory-constrained environments
#   50    → Typical use (default)
#   100+  → Large installations
#
# Memory usage:
#   ~2-3 MB per tracked device
#   Base: ~30 MB
#   50 devices: ~150-180 MB
#   100 devices: ~250-300 MB
#
# CPU impact (on RPi 4):
#   idle state: <1%
#   active scan: 5-15%
#   output: <1%


# ============================================================================
# TROUBLESHOOTING CHECKLIST
# ============================================================================
#
# Problem: No devices discovered
#   ✓ Check Bluetooth is powered: sudo rfkill list
#   ✓ Check devices are advertising: hcitool lescan
#   ✓ Check service UUID 0x180F with: sudo hcitool lescan --duplicates
#
# Problem: Permission denied
#   ✓ Check group membership: groups
#   ✓ Add user: sudo usermod -a -G bluetooth $USER
#   ✓ Log out and back in
#
# Problem: High CPU usage
#   ✓ Increase --timeout (5s instead of 10s)
#   ✓ Increase --interval (60s instead of 30s)
#   ✓ Reduce --max-devices
#
# Problem: Connection timeouts
#   ✓ Some devices require pairing: bluetoothctl
#   ✓ Pre-pair with: bluetoothctl pair MAC_ADDRESS
#   ✓ Trust device: bluetoothctl trust MAC_ADDRESS
#
# Problem: JSON not outputting
#   ✓ Check stderr for errors: program 2>&1
#   ✓ Enable debug: --debug flag
#   ✓ Check stdout isn't buffered


# For production deployments, refer to:
# - README.md - Full documentation
# - QUICKSTART.md - Quick setup guide
# - ble-battery-monitor.service - Systemd template
