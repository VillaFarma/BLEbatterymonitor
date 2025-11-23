#!/usr/bin/env python3
"""
BLE Battery Monitor - Debug & Diagnostic Utility

Helps troubleshoot BLE device discovery, connection issues, and data reading.
Run this before reporting issues.

Usage:
    python3 debug_ble.py [--interface hci0] [--scan-time 30]
"""

import asyncio
import sys
import logging
from argparse import ArgumentParser
from typing import Optional

try:
    from bleak import BleakClient, BleakScanner
    from bleak.exc import BleakError
except ImportError:
    print("ERROR: bleak library not installed. Run: pip install bleak", file=sys.stderr)
    sys.exit(1)


# UUIDs for reference
BATTERY_SERVICE_UUID = "0000180f-0000-1000-8000-00805f9b34fb"
BATTERY_LEVEL_UUID = "00002a19-0000-1000-8000-00805f9b34fb"
BATTERY_POWER_STATE_UUID = "00002a1a-0000-1000-8000-00805f9b34fb"
DEVICE_NAME_UUID = "00002a00-0000-1000-8000-00805f9b34fb"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class BLEDebugger:
    """Debug utility for BLE devices."""
    
    def __init__(self, interface: str = "hci0"):
        self.interface = interface
        self.found_devices = {}
    
    async def check_system(self):
        """Check system Bluetooth configuration."""
        print("\n" + "="*60)
        print("SYSTEM BLUETOOTH CHECK")
        print("="*60)
        
        try:
            print(f"Interface: {self.interface}")
            print("Attempting to create scanner...")
            scanner = BleakScanner(adapter=self.interface)
            print("✓ Scanner created successfully")
            
            # Try a quick scan
            print("\nPerforming test scan (5 seconds)...")
            devices = await scanner.discover(timeout=5)
            print(f"✓ Found {len(devices)} BLE devices")
            
            if len(devices) > 0:
                print("\nSample devices:")
                for dev in devices[:3]:
                    print(f"  • {dev.address} - {dev.name} (RSSI: {dev.rssi})")
            
            return True
        
        except Exception as e:
            print(f"✗ ERROR: {e}")
            return False
    
    async def find_battery_devices(self, scan_time: int = 30):
        """Find all devices advertising Battery Service."""
        print("\n" + "="*60)
        print(f"BATTERY SERVICE SCAN ({scan_time}s)")
        print("="*60)
        print("Scanning for BLE devices advertising Battery Service (0x180F)...\n")
        
        scanner = BleakScanner(adapter=self.interface)
        battery_devices = {}
        
        try:
            devices = await scanner.discover(timeout=scan_time)
            
            for device in devices:
                advertised_uuids = device.metadata.get("uuids", [])
                has_battery_service = any(
                    uuid.lower() in [BATTERY_SERVICE_UUID.lower(), "180f"]
                    for uuid in advertised_uuids
                )
                
                if has_battery_service or not advertised_uuids:
                    battery_devices[device.address] = device
                    print(f"Found: {device.address}")
                    print(f"  Name: {device.name or '(unknown)'}")
                    print(f"  RSSI: {device.rssi}")
                    print(f"  UUIDs: {advertised_uuids}")
                    print()
            
            if not battery_devices:
                print("✗ No battery service devices found")
                print("  Ensure devices are powered on and advertising")
            else:
                print(f"✓ Found {len(battery_devices)} potential battery devices\n")
            
            self.found_devices = battery_devices
            return battery_devices
        
        except Exception as e:
            print(f"✗ ERROR: {e}")
            return {}
    
    async def connect_and_inspect(self, device_address: str):
        """Connect to a device and inspect all services/characteristics."""
        print("\n" + "="*60)
        print(f"DEVICE INSPECTION: {device_address}")
        print("="*60)
        
        try:
            print(f"\nConnecting to {device_address}...")
            async with BleakClient(device_address, timeout=15) as client:
                print("✓ Connected successfully!")
                
                # Get all services
                print("\nServices:")
                services = await client.get_services()
                for service in services:
                    print(f"\n  Service: {service.uuid}")
                    print(f"  Description: {service.description}")
                    
                    # Get characteristics
                    for char in service.characteristics:
                        print(f"    • {char.uuid}")
                        print(f"      Properties: {char.properties}")
                        
                        # Try to read if readable
                        if "read" in char.properties:
                            try:
                                data = await client.read_gatt_char(char.uuid)
                                
                                # Try to decode as string
                                try:
                                    decoded = data.decode("utf-8", errors="ignore")
                                    print(f"      Value (str): {decoded}")
                                except:
                                    pass
                                
                                # Show as bytes
                                print(f"      Value (hex): {data.hex()}")
                                
                                # Special handling for battery level
                                if char.uuid == BATTERY_LEVEL_UUID:
                                    print(f"      Battery Level: {data[0]}%")
                                
                                # Special handling for battery power state
                                if char.uuid == BATTERY_POWER_STATE_UUID:
                                    byte_val = data[0]
                                    print(f"      Battery Present: {bool(byte_val & 1)}")
                                    print(f"      Discharging: {bool(byte_val & 2)}")
                                    print(f"      Charging: {bool(byte_val & 4)}")
                            
                            except BleakError as e:
                                print(f"      [Cannot read: {e}]")
                        else:
                            print(f"      (not readable)")
                
                return True
        
        except BleakError as e:
            print(f"✗ Connection failed: {e}")
            return False
        except Exception as e:
            print(f"✗ Error: {e}")
            return False
    
    async def run_full_diagnostic(self, scan_time: int = 30):
        """Run complete diagnostic suite."""
        print("\n" + "="*70)
        print(" "*15 + "BLE BATTERY MONITOR - DIAGNOSTIC REPORT")
        print("="*70)
        
        # System check
        system_ok = await self.check_system()
        if not system_ok:
            print("\n✗ FAILED: System Bluetooth check failed")
            print("  Actions:")
            print("  1. Check Bluetooth hardware: hciconfig")
            print("  2. Enable Bluetooth: sudo rfkill unblock bluetooth")
            print("  3. Restart service: sudo systemctl restart bluetooth")
            return
        
        # Find battery devices
        battery_devices = await self.find_battery_devices(scan_time)
        
        if not battery_devices:
            print("\n✗ WARNING: No battery devices found")
            print("  Actions:")
            print("  1. Check devices are nearby and powered on")
            print("  2. Try: hcitool lescan --duplicates")
            print("  3. Ensure devices advertise Battery Service (0x180F)")
            return
        
        # Try to connect to first device
        first_device = next(iter(battery_devices.keys()))
        await self.connect_and_inspect(first_device)
        
        # Summary
        print("\n" + "="*70)
        print("DIAGNOSTIC SUMMARY")
        print("="*70)
        print(f"✓ Bluetooth interface: {self.interface}")
        print(f"✓ Battery devices found: {len(battery_devices)}")
        print("\nRecommended next steps:")
        print("1. Run main monitor: python3 ble_battery_monitor.py --debug")
        print("2. Check output after 30 seconds")
        print("3. If still having issues, collect debug logs:")
        print("   python3 ble_battery_monitor.py --debug 2>&1 | tee debug.log")


async def main():
    parser = ArgumentParser(description="BLE Battery Monitor - Debug Utility")
    parser.add_argument(
        "--interface",
        default="hci0",
        help="Bluetooth interface (default: hci0)",
    )
    parser.add_argument(
        "--scan-time",
        type=int,
        default=30,
        help="Scan duration in seconds (default: 30)",
    )
    parser.add_argument(
        "--device",
        help="Connect to specific device (MAC address)",
    )
    
    args = parser.parse_args()
    
    debugger = BLEDebugger(interface=args.interface)
    
    if args.device:
        # Connect to specific device
        await debugger.connect_and_inspect(args.device)
    else:
        # Run full diagnostic
        await debugger.run_full_diagnostic(scan_time=args.scan_time)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nDiagnostic cancelled by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n✗ Fatal error: {e}")
        sys.exit(1)
