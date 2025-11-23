#!/usr/bin/env python3
"""
Home Assistant Integration Example - BLE Battery Monitor via MQTT

This script shows how to pipe battery data to Home Assistant using MQTT.

Requirements:
    pip install paho-mqtt

Setup:
    1. Ensure MQTT broker is running on Home Assistant
    2. Edit CONFIG below with your broker details
    3. Run this script alongside the monitor
    
Usage:
    python3 integrate_ha_mqtt.py
    
Or as a systemd service (see ble-battery-monitor-mqtt.service template)
"""

import asyncio
import json
import subprocess
import sys
from argparse import ArgumentParser
from datetime import datetime

try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("ERROR: paho-mqtt not installed. Run: pip install paho-mqtt", file=sys.stderr)
    sys.exit(1)


# ============================================================================
# Configuration
# ============================================================================

MQTT_BROKER = "192.168.1.100"  # Change to your Home Assistant IP
MQTT_PORT = 1883
MQTT_USERNAME = "homeassistant"  # Optional
MQTT_PASSWORD = "password"  # Optional
MQTT_TOPIC_ROOT = "homeassistant"

MONITOR_INTERVAL = 30  # Seconds


# ============================================================================
# MQTT Publisher
# ============================================================================

class BatteryMQTTPublisher:
    """Publishes battery data from BLE monitor to MQTT."""
    
    def __init__(self, broker, port, username=None, password=None):
        self.broker = broker
        self.port = port
        self.username = username
        self.password = password
        self.client = None
        self.connected = False
        self._setup_client()
    
    def _setup_client(self):
        """Initialize MQTT client."""
        self.client = mqtt.Client(client_id="ble-battery-monitor")
        
        if self.username and self.password:
            self.client.username_pw_set(self.username, self.password)
        
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_publish = self._on_publish
    
    def _on_connect(self, client, userdata, flags, rc):
        """Handle MQTT connection."""
        if rc == 0:
            print("✓ Connected to MQTT broker")
            self.connected = True
        else:
            print(f"✗ MQTT connection failed: {rc}")
            self.connected = False
    
    def _on_disconnect(self, client, userdata, rc):
        """Handle MQTT disconnection."""
        if rc != 0:
            print(f"✗ MQTT disconnected unexpectedly: {rc}")
            self.connected = False
    
    def _on_publish(self, client, userdata, mid):
        """Handle successful publish."""
        pass  # Silent
    
    def connect(self):
        """Connect to MQTT broker."""
        try:
            print(f"Connecting to MQTT broker {self.broker}:{self.port}...")
            self.client.connect(self.broker, self.port, keepalive=60)
            self.client.loop_start()
        except Exception as e:
            print(f"✗ Failed to connect to MQTT: {e}")
            raise
    
    def publish_devices(self, devices_json):
        """
        Publish device data to MQTT.
        
        Args:
            devices_json: JSON string containing array of devices
        """
        if not self.connected:
            print("✗ MQTT not connected, skipping publish")
            return
        
        try:
            devices = json.loads(devices_json)
            
            # Publish raw JSON to main topic
            self.client.publish(
                f"{MQTT_TOPIC_ROOT}/sensor/ble_battery/state",
                devices_json,
                qos=0,
                retain=False
            )
            
            # Publish individual device updates with MQTT Discovery
            for device in devices:
                device_id = device["id"]
                
                # Publish to individual device topic
                self.client.publish(
                    f"{MQTT_TOPIC_ROOT}/sensor/{device_id}/state",
                    json.dumps(device),
                    qos=0,
                    retain=True
                )
                
                # Publish battery level to separate topic for easy templating
                if device["battery_level"] is not None:
                    self.client.publish(
                        f"{MQTT_TOPIC_ROOT}/sensor/{device_id}/battery_level",
                        str(device["battery_level"]),
                        qos=0,
                        retain=True
                    )
                
                # Publish charging state if available
                if device["charging"] is not None:
                    self.client.publish(
                        f"{MQTT_TOPIC_ROOT}/sensor/{device_id}/charging",
                        "true" if device["charging"] else "false",
                        qos=0,
                        retain=True
                    )
            
        except json.JSONDecodeError as e:
            print(f"✗ Invalid JSON received: {e}")
        except Exception as e:
            print(f"✗ Error publishing to MQTT: {e}")
    
    def publish_discovery(self, devices_json):
        """
        Publish MQTT Discovery configuration for Home Assistant.
        Enables automatic sensor creation without manual configuration.
        
        Args:
            devices_json: JSON string containing array of devices
        """
        if not self.connected:
            return
        
        try:
            devices = json.loads(devices_json)
            
            for device in devices:
                device_id = device["id"]
                mac = device["mac"]
                
                # Battery level sensor discovery
                discovery_config = {
                    "name": f"Battery Level {mac}",
                    "unique_id": f"{device_id}_battery_level",
                    "device_class": "battery",
                    "unit_of_measurement": "%",
                    "state_topic": f"{MQTT_TOPIC_ROOT}/sensor/{device_id}/battery_level",
                    "value_template": "{{ value }}",
                    "device": {
                        "identifiers": [device_id],
                        "name": device["name"],
                        "model": "BLE Battery",
                        "manufacturer": "Unknown",
                    },
                    "availability_topic": f"{MQTT_TOPIC_ROOT}/sensor/{device_id}/available",
                    "payload_available": "online",
                    "payload_not_available": "offline",
                }
                
                # Publish discovery message
                discovery_topic = (
                    f"homeassistant/sensor/{device_id}/battery_level/config"
                )
                self.client.publish(
                    discovery_topic,
                    json.dumps(discovery_config),
                    qos=0,
                    retain=True
                )
                
                # Charging state binary sensor discovery (if available)
                if "charging" in device and device["charging"] is not None:
                    charging_config = {
                        "name": f"Charging {mac}",
                        "unique_id": f"{device_id}_charging",
                        "device_class": "plug",
                        "state_topic": f"{MQTT_TOPIC_ROOT}/sensor/{device_id}/charging",
                        "value_template": "{{ value }}",
                        "device": {
                            "identifiers": [device_id],
                            "name": device["name"],
                        },
                    }
                    
                    discovery_topic = (
                        f"homeassistant/binary_sensor/{device_id}/charging/config"
                    )
                    self.client.publish(
                        discovery_topic,
                        json.dumps(charging_config),
                        qos=0,
                        retain=True
                    )
                
        except Exception as e:
            print(f"✗ Error publishing discovery: {e}")


# ============================================================================
# Monitor Runner
# ============================================================================

async def run_monitor_with_mqtt(
    monitor_interval: int = 30,
    broker: str = MQTT_BROKER,
    port: int = MQTT_PORT,
    username: str = None,
    password: str = None,
    interface: str = "hci0",
):
    """
    Run BLE battery monitor and publish to MQTT.
    
    Args:
        monitor_interval: Output interval in seconds
        broker: MQTT broker address
        port: MQTT broker port
        username: MQTT username
        password: MQTT password
        interface: Bluetooth interface
    """
    
    # Connect to MQTT
    publisher = BatteryMQTTPublisher(
        broker=broker,
        port=port,
        username=username,
        password=password,
    )
    publisher.connect()
    
    # Publish discovery once
    print("Publishing MQTT Discovery configuration...")
    
    # Start monitor process
    print(f"Starting BLE monitor (interval={monitor_interval}s)...")
    
    cmd = [
        "python3",
        "ble_battery_monitor.py",
        "--interface", interface,
        "--interval", str(monitor_interval),
    ]
    
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        
        # Read output and publish to MQTT
        for line in process.stdout:
            line = line.strip()
            if line:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Publishing {len(line)} bytes to MQTT")
                publisher.publish_devices(line)
                
                # Publish discovery on first run
                publisher.publish_discovery(line)
    
    except KeyboardInterrupt:
        print("\nShutting down...")
        process.terminate()
    except Exception as e:
        print(f"✗ Error: {e}")
    finally:
        if process:
            process.terminate()
            process.wait()
        publisher.client.loop_stop()


# ============================================================================
# Main
# ============================================================================

async def main():
    """Main entry point."""
    parser = ArgumentParser(
        description="Home Assistant MQTT Integration for BLE Battery Monitor"
    )
    parser.add_argument(
        "--broker",
        default=MQTT_BROKER,
        help=f"MQTT broker address (default: {MQTT_BROKER})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=MQTT_PORT,
        help=f"MQTT broker port (default: {MQTT_PORT})",
    )
    parser.add_argument(
        "--username",
        default=MQTT_USERNAME,
        help="MQTT username",
    )
    parser.add_argument(
        "--password",
        default=MQTT_PASSWORD,
        help="MQTT password",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=MONITOR_INTERVAL,
        help=f"Monitor output interval in seconds (default: {MONITOR_INTERVAL})",
    )
    parser.add_argument(
        "--interface",
        default="hci0",
        help="Bluetooth interface (default: hci0)",
    )
    
    args = parser.parse_args()
    
    await run_monitor_with_mqtt(
        monitor_interval=args.interval,
        broker=args.broker,
        port=args.port,
        username=args.username,
        password=args.password,
        interface=args.interface,
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nIntegration terminated")
        sys.exit(0)
    except Exception as e:
        print(f"✗ Fatal error: {e}")
        sys.exit(1)
