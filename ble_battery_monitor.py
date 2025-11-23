#!/usr/bin/env python3
"""
BLE Battery Monitor - Continuous scanning for BLE devices with Battery Service
Monitors battery levels, charging state, and device information.
Output: JSON array compatible with Home Assistant, Node-RED, Zigbee2MQTT.

Usage:
    python3 ble_battery_monitor.py [--interface hci0] [--interval 30] [--timeout 10]
    
Requirements:
    - Linux/Raspberry Pi with Bluetooth capability
    - bleak library for async BLE operations
    - Python 3.8+
"""

import asyncio
import json
import logging
import sys
from argparse import ArgumentParser
from datetime import datetime, timezone
from typing import Dict, Optional, Set
from dataclasses import dataclass, asdict
import signal

try:
    from bleak import BleakClient, BleakScanner
    from bleak.exc import BleakError
except ImportError:
    print("ERROR: bleak library not installed. Run: pip install bleak", file=sys.stderr)
    sys.exit(1)


# ============================================================================
# Configuration & Constants
# ============================================================================

# BLE UUIDs (Bluetooth SIG standardized)
BATTERY_SERVICE_UUID = "0000180f-0000-1000-8000-00805f9b34fb"  # 0x180F
BATTERY_LEVEL_UUID = "00002a19-0000-1000-8000-00805f9b34fb"    # 0x2A19
BATTERY_POWER_STATE_UUID = "00002a1a-0000-1000-8000-00805f9b34fb"  # 0x2A1A
DEVICE_NAME_UUID = "00002a00-0000-1000-8000-00805f9b34fb"      # 0x2A00

# Battery Power State bits (0x2A1A)
POWER_STATE_BITS = {
    "battery_present": 0,
    "discharging": 1,
    "charging": 2,
    "charge_level_low": 3,
    "charge_level_critical": 4,
}

# Logging configuration
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stderr),
    ],
)
logger = logging.getLogger(__name__)


# ============================================================================
# Data Classes
# ============================================================================

@dataclass
class BatteryDevice:
    """Represents a discovered BLE device with battery information."""
    
    mac: str
    name: Optional[str]
    battery_level: Optional[int]
    charging: Optional[bool]
    discharging: Optional[bool]
    power_state: Optional[str]
    rssi: Optional[int]
    last_seen: str
    
    @property
    def id(self) -> str:
        """Generate unique ID for this device."""
        return f"battery_{self.mac.replace(':', '').lower()}"
    
    @property
    def display_name(self) -> str:
        """Get display name with fallback."""
        if self.name and self.name.strip():
            return f"BLE Battery {self.name} ({self.mac})"
        return f"BLE Battery {self.mac}"
    
    def to_dict(self) -> dict:
        """Convert to JSON-serializable dictionary."""
        return {
            "id": self.id,
            "name": self.display_name,
            "mac": self.mac,
            "battery_level": self.battery_level,
            "charging": self.charging,
            "discharging": self.discharging,
            "power_state": self.power_state,
            "rssi": self.rssi,
            "last_seen": self.last_seen,
        }


# ============================================================================
# BLE Battery Monitor
# ============================================================================

class BLEBatteryMonitor:
    """Main monitoring class for BLE battery devices."""
    
    def __init__(
        self,
        interface: str = "hci0",
        output_interval: int = 30,
        scan_timeout: float = 10.0,
        max_devices: int = 50,
    ):
        """
        Initialize the BLE Battery Monitor.
        
        Args:
            interface: Bluetooth interface to use (e.g., "hci0")
            output_interval: Seconds between JSON output (default 30)
            scan_timeout: Timeout for each BLE scan cycle (default 10)
            max_devices: Maximum devices to track simultaneously
        """
        self.interface = interface
        self.output_interval = output_interval
        self.scan_timeout = scan_timeout
        self.max_devices = max_devices
        
        self.devices: Dict[str, BatteryDevice] = {}
        self.scanner: Optional[BleakScanner] = None
        self.running = False
        self._output_task: Optional[asyncio.Task] = None
        self._scan_task: Optional[asyncio.Task] = None
        
        logger.info(
            f"BLE Battery Monitor initialized: "
            f"interface={interface}, output_interval={output_interval}s, "
            f"scan_timeout={scan_timeout}s, max_devices={max_devices}"
        )
    
    def _parse_battery_power_state(self, data: bytes) -> dict:
        """
        Parse Battery Power State characteristic (0x2A1A).
        
        Bit structure:
            0: Battery Present
            1: Discharging
            2: Charging
            3: Charge Level Low
            4: Charge Level Critical
        
        Args:
            data: Raw bytes from 0x2A1A characteristic
            
        Returns:
            Dictionary with parsed power state information
        """
        if not data:
            return {"charging": None, "discharging": None, "power_state": None}
        
        byte_val = data[0] if isinstance(data, bytes) else ord(data[0])
        
        is_charging = bool(byte_val & (1 << POWER_STATE_BITS["charging"]))
        is_discharging = bool(byte_val & (1 << POWER_STATE_BITS["discharging"]))
        is_present = bool(byte_val & (1 << POWER_STATE_BITS["battery_present"]))
        is_low = bool(byte_val & (1 << POWER_STATE_BITS["charge_level_low"]))
        is_critical = bool(byte_val & (1 << POWER_STATE_BITS["charge_level_critical"]))
        
        # Determine power state string
        if not is_present:
            power_state = "battery_not_present"
        elif is_critical:
            power_state = "charging" if is_charging else "discharging"
        elif is_charging:
            power_state = "charging"
        elif is_discharging:
            power_state = "discharging"
        else:
            power_state = "not_charging"
        
        return {
            "charging": is_charging if is_present else None,
            "discharging": is_discharging if is_present else None,
            "power_state": power_state if is_present else None,
        }
    
    async def _read_battery_characteristics(
        self, 
        client: BleakClient,
        device_mac: str,
    ) -> Dict[str, Optional[any]]:
        """
        Read battery-related characteristics from a connected device.
        
        Args:
            client: Connected BleakClient
            device_mac: MAC address for logging
            
        Returns:
            Dictionary with battery data
        """
        result = {
            "battery_level": None,
            "charging": None,
            "discharging": None,
            "power_state": None,
            "name": None,
        }
        
        try:
            services = await client.get_services()
            battery_service = services.get_service(BATTERY_SERVICE_UUID)
            
            if not battery_service:
                logger.debug(f"{device_mac}: Battery Service (0x180F) not found")
                return result
            
            # Read Battery Level (0x2A19) - mandatory for Battery Service
            try:
                battery_level_data = await client.read_gatt_char(BATTERY_LEVEL_UUID)
                if battery_level_data:
                    result["battery_level"] = battery_level_data[0]
                    logger.debug(f"{device_mac}: Battery Level = {result['battery_level']}%")
            except BleakError as e:
                logger.debug(f"{device_mac}: Failed to read battery level: {e}")
            
            # Read Battery Power State (0x2A1A) - optional
            try:
                power_state_data = await client.read_gatt_char(BATTERY_POWER_STATE_UUID)
                if power_state_data:
                    parsed = self._parse_battery_power_state(power_state_data)
                    result.update(parsed)
                    logger.debug(
                        f"{device_mac}: Power State = {parsed['power_state']}, "
                        f"Charging={parsed['charging']}, Discharging={parsed['discharging']}"
                    )
            except BleakError as e:
                logger.debug(f"{device_mac}: Battery Power State not available: {e}")
            
            # Try to read device name if available
            try:
                name_data = await client.read_gatt_char(DEVICE_NAME_UUID)
                if name_data:
                    result["name"] = name_data.decode("utf-8", errors="ignore")
                    logger.debug(f"{device_mac}: Device Name = {result['name']}")
            except (BleakError, UnicodeDecodeError) as e:
                logger.debug(f"{device_mac}: Device name not available: {e}")
            
            return result
            
        except BleakError as e:
            logger.warning(f"{device_mac}: Error reading battery characteristics: {e}")
            return result
    
    async def _connect_and_read_device(
        self,
        device_address: str,
        device_name: Optional[str],
        rssi: int,
    ) -> Optional[BatteryDevice]:
        """
        Attempt to connect to a device and read battery data.
        
        Args:
            device_address: MAC address of device
            device_name: Device name from advertisement
            rssi: Signal strength
            
        Returns:
            BatteryDevice if successful, None otherwise
        """
        try:
            async with BleakClient(device_address, timeout=10.0) as client:
                logger.info(f"Connected to {device_address}")
                
                # Read battery characteristics
                batt_data = await self._read_battery_characteristics(client, device_address)
                
                # If no battery level, skip this device
                if batt_data["battery_level"] is None:
                    logger.debug(f"{device_address}: No battery level data, skipping")
                    return None
                
                device = BatteryDevice(
                    mac=device_address,
                    name=batt_data.get("name") or device_name,
                    battery_level=batt_data["battery_level"],
                    charging=batt_data["charging"],
                    discharging=batt_data["discharging"],
                    power_state=batt_data["power_state"],
                    rssi=rssi,
                    last_seen=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                )
                
                logger.info(
                    f"Successfully read battery data: {device_address} "
                    f"(Level={device.battery_level}%, Power={device.power_state})"
                )
                return device
                
        except BleakError as e:
            logger.warning(f"Failed to connect to {device_address}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error connecting to {device_address}: {e}")
            return None
    
    async def _scan_and_discover(self) -> None:
        """
        Continuously scan for BLE devices and discover battery service.
        Uses both passive and active scanning for better coverage.
        """
        logger.info("Starting BLE scanning...")
        
        seen_addresses: Set[str] = set()
        
        try:
            # Create scanner instance
            scanner = BleakScanner(adapter=self.interface)
            self.scanner = scanner
            
            while self.running:
                try:
                    logger.debug(f"Starting scan cycle (timeout={self.scan_timeout}s)...")
                    
                    # Perform active scan
                    devices = await scanner.discover(timeout=self.scan_timeout)
                    
                    logger.debug(f"Scan found {len(devices)} devices")
                    
                    # Process each discovered device
                    for device in devices:
                        device_address = device.address
                        
                        # Skip if already attempted recently and failed
                        if device_address in seen_addresses:
                            continue
                        
                        seen_addresses.add(device_address)
                        
                        # Check if device advertises Battery Service in UUID list
                        advertised_uuids = device.metadata.get("uuids", [])
                        
                        # Normalize UUIDs for comparison
                        has_battery_service = any(
                            uuid.lower() in [BATTERY_SERVICE_UUID.lower(), "180f"]
                            for uuid in advertised_uuids
                        )
                        
                        if has_battery_service or not advertised_uuids:
                            # Try to connect and read battery data
                            logger.info(
                                f"Attempting connection to {device_address} "
                                f"(name={device.name}, rssi={device.rssi})"
                            )
                            
                            batt_device = await self._connect_and_read_device(
                                device_address,
                                device.name,
                                device.rssi or -128,
                            )
                            
                            if batt_device:
                                self.devices[device_address] = batt_device
                                logger.info(
                                    f"Added device {device_address}: "
                                    f"{batt_device.battery_level}% battery"
                                )
                                
                                # Limit device count
                                if len(self.devices) > self.max_devices:
                                    oldest_key = min(
                                        self.devices.keys(),
                                        key=lambda k: self.devices[k].last_seen,
                                    )
                                    removed = self.devices.pop(oldest_key)
                                    logger.info(
                                        f"Max devices reached, removed oldest: {removed.mac}"
                                    )
                    
                    # Clear seen addresses periodically to allow retry
                    if len(seen_addresses) > 1000:
                        seen_addresses.clear()
                        logger.debug("Cleared seen addresses cache")
                    
                    # Small delay before next scan
                    await asyncio.sleep(1)
                    
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    logger.error(f"Error during scan cycle: {e}")
                    await asyncio.sleep(5)  # Back off on error
        
        except asyncio.CancelledError:
            logger.info("Scan task cancelled")
        except Exception as e:
            logger.error(f"Fatal error in scan task: {e}")
        finally:
            logger.info("Scan task stopped")
    
    async def _output_json(self) -> None:
        """
        Periodically output device data as JSON to stdout.
        JSON format compatible with Home Assistant, Node-RED, Zigbee2MQTT.
        """
        logger.info(f"Starting JSON output task (interval={self.output_interval}s)")
        
        try:
            while self.running:
                await asyncio.sleep(self.output_interval)
                
                if self.devices:
                    output_data = [
                        device.to_dict()
                        for device in self.devices.values()
                    ]
                    
                    # Output to stdout (without newlines in logging)
                    json_output = json.dumps(output_data, separators=(",", ":"))
                    print(json_output, file=sys.stdout)
                    sys.stdout.flush()
                    
                    logger.debug(f"Output {len(self.devices)} devices")
                else:
                    logger.debug("No devices to output")
        
        except asyncio.CancelledError:
            logger.info("JSON output task cancelled")
        except Exception as e:
            logger.error(f"Error in JSON output task: {e}")
        finally:
            logger.info("JSON output task stopped")
    
    async def start(self) -> None:
        """Start the BLE battery monitor."""
        self.running = True
        logger.info("BLE Battery Monitor starting...")
        
        self._scan_task = asyncio.create_task(self._scan_and_discover())
        self._output_task = asyncio.create_task(self._output_json())
        
        try:
            await asyncio.gather(self._scan_task, self._output_task)
        except asyncio.CancelledError:
            logger.info("Main task cancelled")
        except Exception as e:
            logger.error(f"Fatal error in main loop: {e}")
            raise
    
    async def stop(self) -> None:
        """Gracefully stop the BLE battery monitor."""
        logger.info("Stopping BLE Battery Monitor...")
        self.running = False
        
        if self._scan_task and not self._scan_task.done():
            self._scan_task.cancel()
        if self._output_task and not self._output_task.done():
            self._output_task.cancel()
        
        try:
            await asyncio.gather(self._scan_task, self._output_task)
        except asyncio.CancelledError:
            pass
        
        logger.info("BLE Battery Monitor stopped")


# ============================================================================
# Main Entry Point
# ============================================================================

async def main():
    """Main entry point."""
    parser = ArgumentParser(
        description="BLE Battery Monitor - Scan and monitor BLE battery devices",
    )
    parser.add_argument(
        "--interface",
        default="hci0",
        help="Bluetooth interface (default: hci0)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="JSON output interval in seconds (default: 30)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="BLE scan timeout in seconds (default: 10)",
    )
    parser.add_argument(
        "--max-devices",
        type=int,
        default=50,
        help="Maximum devices to track (default: 50)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging",
    )
    
    args = parser.parse_args()
    
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
        logger.debug("Debug logging enabled")
    
    monitor = BLEBatteryMonitor(
        interface=args.interface,
        output_interval=args.interval,
        scan_timeout=args.timeout,
        max_devices=args.max_devices,
    )
    
    # Handle graceful shutdown
    def signal_handler(signum, frame):
        logger.info(f"Received signal {signum}, shutting down...")
        asyncio.create_task(monitor.stop())
    
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    try:
        await monitor.start()
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        await monitor.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Monitor terminated")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
