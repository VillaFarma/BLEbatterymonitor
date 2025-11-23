# Quick Start Guide - BLE Battery Monitor

## 30-Second Setup (Raspberry Pi)

### 1. Prerequisites Check
```bash
# Verify Python 3.8+
python3 --version

# Verify Bluetooth hardware
hciconfig
# Should show: hci0: Type: Primary  Bus: USB
```

### 2. Install Dependencies
```bash
pip install bleak
```

### 3. Test Run
```bash
# Run with debug output
python3 ble_battery_monitor.py --debug --interval 5

# After 5 seconds, you should see JSON output like:
# [{"id":"battery_aabbccddeeff","name":"BLE Battery AA:BB:CC:DD:EE:FF",...}]
```

If you see JSON output → Success! Skip to "Production Deployment"

If no output after 30 seconds → See "Troubleshooting" section

---

## Production Deployment

### Option A: Manual Background Process (Simple)

```bash
# Run in background, output to file
python3 ble_battery_monitor.py --interval 30 > battery_data.jsonl 2>> battery.log &

# Check it's running
ps aux | grep ble_battery

# Check output
tail -f battery_data.jsonl
```

### Option B: Systemd Service (Recommended)

```bash
# Copy files to standard location
sudo mkdir -p /opt/ble-battery-monitor
sudo cp ble_battery_monitor.py /opt/ble-battery-monitor/
sudo cp requirements.txt /opt/ble-battery-monitor/
sudo cp ble-battery-monitor.service /etc/systemd/system/

# Install dependencies system-wide
sudo pip install -r /opt/ble-battery-monitor/requirements.txt

# Enable and start service
sudo systemctl daemon-reload
sudo systemctl enable ble-battery-monitor.service
sudo systemctl start ble-battery-monitor.service

# Verify it's running
sudo systemctl status ble-battery-monitor.service

# View live logs
sudo journalctl -u ble-battery-monitor.service -f

# Output location: /var/run/ble-battery-monitor.sock or piped elsewhere
```

---

## Integration Examples

### Home Assistant via MQTT

```bash
# Install mosquitto-clients
sudo apt-get install mosquitto-clients

# In one terminal, start the monitor
python3 ble_battery_monitor.py --interval 30 > /dev/null

# In another terminal, pipe output to MQTT
python3 ble_battery_monitor.py --interval 30 | while read json; do
  mosquitto_pub -h 192.168.1.100 -t home/ble/battery -m "$json"
done
```

**Home Assistant automation:**
```yaml
automation:
  - alias: "Update BLE Battery Sensors"
    trigger:
      platform: mqtt
      topic: home/ble/battery
    action:
      service: mqtt.publish
      data_template:
        topic: "homeassistant/sensor/ble_battery/state"
        payload: "{{ trigger.payload_json }}"
```

### Node-RED HTTP Endpoint

1. In Node-RED, create HTTP In → Function → HTTP Response
2. Function code:
```javascript
var batteries = JSON.parse(msg.payload);
msg.statusCode = 200;
msg.payload = batteries;
return msg;
```
3. Connect HTTP In endpoint and expose: http://localhost:1880/ble-battery
4. Call from script:
```bash
curl http://localhost:1880/ble-battery
```

### InfluxDB + Grafana Monitoring

```bash
# Pipe JSON to InfluxDB line protocol
python3 ble_battery_monitor.py | while read json; do
  echo "$json" | jq -r '.[] | "battery,mac=\(.mac),id=\(.id) level=\(.battery_level),rssi=\(.rssi)"' | \
    curl --data-binary @- http://localhost:8086/api/v1/write?db=iot
done
```

---

## Common Issues & Fixes

### "No module named 'bleak'"
```bash
pip install bleak
# Or for system Python:
sudo apt-get install python3-bleak
```

### "Bluetooth adapter not found"
```bash
# Check interface
hciconfig

# If nothing shows, enable Bluetooth:
sudo rfkill unblock bluetooth
sudo systemctl restart bluetooth

# Verify again
hciconfig
```

### "Permission denied" (Bluetooth access)
```bash
# Add current user to bluetooth group
sudo usermod -a -G bluetooth $USER

# Then log out and back in, or:
newgrp bluetooth
```

### No devices appearing
1. Ensure BLE devices are nearby and powered on
2. Check if devices are advertising:
   ```bash
   hcitool lescan
   ```
3. Enable debug mode:
   ```bash
   python3 ble_battery_monitor.py --debug
   ```

### High CPU usage
```bash
# Reduce scanning frequency
python3 ble_battery_monitor.py --timeout 5 --interval 60

# Or run with resource limits
systemd-run --scope -p MemoryLimit=200M -p CPUQuota=25% python3 ble_battery_monitor.py
```

---

## Next Steps

1. **Read Full Documentation**: See `README.md` for comprehensive details
2. **Configure Systemd**: Use `ble-battery-monitor.service` for auto-start
3. **Set Up Integration**: Connect to Home Assistant, Node-RED, or InfluxDB
4. **Monitor Performance**: Check logs with `journalctl -u ble-battery-monitor.service -f`
5. **Adjust Parameters**: Tune `--interval` and `--timeout` for your use case

---

## File Locations Reference

| File | Purpose | Location |
|------|---------|----------|
| `ble_battery_monitor.py` | Main script | `/opt/ble-battery-monitor/` |
| `requirements.txt` | Python dependencies | `/opt/ble-battery-monitor/` |
| `README.md` | Full documentation | `/opt/ble-battery-monitor/` |
| `ble-battery-monitor.service` | Systemd service | `/etc/systemd/system/` |
| Logs | Service logs | `journalctl -u ble-battery-monitor` |
| Output | JSON to STDOUT or file | Configure in systemd/shell |

---

## Performance Tuning

**For battery-critical environments** (long-lived BLE devices):
```bash
# Scan less frequently, conserve power
python3 ble_battery_monitor.py --interval 300 --timeout 5
```

**For active monitoring** (frequent updates):
```bash
# Aggressive scanning
python3 ble_battery_monitor.py --interval 10 --timeout 15
```

**For limited hardware** (Raspberry Pi Zero):
```bash
# Conservative resource usage
python3 ble_battery_monitor.py --interval 60 --timeout 5 --max-devices 10
```

---

For more details, see `README.md` or run:
```bash
python3 ble_battery_monitor.py --help
```
