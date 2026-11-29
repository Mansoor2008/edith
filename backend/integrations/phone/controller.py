"""
EDITH - Phone Control Module
Supports both Android (ADB) and iOS (pymobiledevice3)
"""
import asyncio
import ipaddress
import os
import subprocess
import sys
from typing import Optional, Literal
from rich import print as rprint

from backend.core.config import settings


class PhoneController:
    def __init__(self):
        self.android = AndroidController()
        self.ios = IOSController()
        rprint("[bold magenta]📱 Phone Controller initialized[/bold magenta]")

    async def detect_device(self) -> dict:
        """Auto-detect connected devices"""
        devices = {"android": [], "ios": []}

        # Check Android
        android_devices = await self.android.list_devices()
        devices["android"] = android_devices

        # Check iOS
        ios_devices = await self.ios.list_devices()
        devices["ios"] = ios_devices

        return devices

    async def execute_command(self, command: str, device_type: str = "auto") -> str:
        """Execute a natural language phone command"""
        command_lower = command.lower()

        # Detect which phone to use
        if device_type == "auto":
            device_type = await self._detect_best_device()

        if device_type == "android":
            return await self.android.execute(command_lower)
        elif device_type == "ios":
            return await self.ios.execute(command_lower)
        else:
            return "No device connected. Please connect your phone."

    async def _detect_best_device(self) -> str:
        """Detect which device is available"""
        android_devices = await self.android.list_devices()
        if android_devices:
            return "android"
        ios_devices = await self.ios.list_devices()
        if ios_devices:
            return "ios"
        return "none"


class AndroidController:
    """Control Android devices via ADB"""

    def __init__(self):
        self.adb_host = settings.android_adb_host
        self.adb_port = settings.android_adb_port
        self._connected = False

    async def _run_adb(self, *args) -> tuple[str, str]:
        """Run an ADB command"""
        # Prefer the copy bundled with EDITH so users do not need to edit PATH.
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        bundled_adb = os.path.join(
            project_root,
            "platform-tools",
            "adb.exe" if sys.platform == "win32" else "adb",
        )
        cmd = [bundled_adb if os.path.isfile(bundled_adb) else "adb"]
        if self.adb_host:
            cmd += ["-H", self.adb_host, "-P", str(self.adb_port)]
        cmd += list(args)

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
            return stdout.decode().strip(), stderr.decode().strip()
        except FileNotFoundError:
            return "", "ADB not found. Install Android Platform Tools."
        except Exception as e:
            return "", str(e)

    async def list_devices(self) -> list:
        """List connected Android devices"""
        stdout, _ = await self._run_adb("devices")
        devices = []
        for line in stdout.split('\n')[1:]:
            fields = line.split()
            if len(fields) >= 2 and fields[1] == "device":
                devices.append(fields[0])
        return devices

    async def connect_wifi(self, ip: str, port: int = 5555, pairing_port: Optional[int] = None, pairing_code: Optional[str] = None) -> str:
        """Connect to a reachable Android device over ADB TCP/IP."""
        try:
            address = str(ipaddress.ip_address(ip.strip()))
        except ValueError:
            return "Enter a valid phone IP address, such as 192.168.1.5."
        if not 1 <= port <= 65535:
            return "ADB port must be between 1 and 65535."

        if bool(pairing_port) != bool(pairing_code):
            return "Enter both the wireless pairing port and pairing code, or leave both blank for port 5555."
        if pairing_port is not None:
            if not 1 <= pairing_port <= 65535:
                return "Pairing port must be between 1 and 65535."
            if not pairing_code.isdigit() or len(pairing_code) != 6:
                return "The Android wireless pairing code must contain six digits."
            paired, pair_error = await self._run_adb("pair", f"{address}:{pairing_port}", pairing_code)
            if "successfully paired" not in paired.lower():
                return f"Android pairing failed. {paired or pair_error or 'Check the pairing code and pairing port shown on your phone.'}"

        stdout, stderr = await self._run_adb("connect", f"{address}:{port}")
        output = stdout or stderr
        if "connected to" not in output.lower() and "already connected to" not in output.lower():
            return f"Could not connect to {address}:{port}. {output or 'Check that Wireless debugging is enabled and that you used the connection port shown on the phone. Pairing and connection ports are different.'}"

        # Give the ADB server a moment to expose the newly connected device.
        for _ in range(5):
            devices = await self.list_devices()
            if f"{address}:{port}" in devices:
                return f"Connected to Android at {address}:{port}."
            await asyncio.sleep(0.4)
        return f"ADB accepted {address}:{port}, but the device is not authorized yet. Unlock the phone and accept its debugging prompt."

    async def unlock_screen(self) -> str:
        """Unlock the phone screen"""
        # Wake up the screen
        await self._run_adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
        await asyncio.sleep(0.5)
        # Swipe to unlock (swipe up)
        await self._run_adb("shell", "input", "swipe", "540", "1800", "540", "900")
        return "Screen unlocked"

    async def lock_screen(self) -> str:
        """Lock the phone screen"""
        await self._run_adb("shell", "input", "keyevent", "KEYCODE_SLEEP")
        return "Screen locked"

    async def take_screenshot(self) -> bytes:
        """Take a screenshot and return image bytes"""
        await self._run_adb("shell", "screencap", "-p", "/sdcard/edith_screenshot.png")
        stdout, _ = await self._run_adb("pull", "/sdcard/edith_screenshot.png", "./screenshot.png")
        try:
            with open("screenshot.png", "rb") as f:
                return f.read()
        except:
            return b""

    async def open_app(self, package_name: str) -> str:
        """Open an app by package name"""
        stdout, stderr = await self._run_adb(
            "shell", "monkey", "-p", package_name, "-c",
            "android.intent.category.LAUNCHER", "1"
        )
        return f"Opened {package_name}" if not stderr else stderr

    async def set_volume(self, level: int) -> str:
        """Set media volume (0-15)"""
        # First set to 0, then set to desired level
        for _ in range(15):
            await self._run_adb("shell", "input", "keyevent", "KEYCODE_VOLUME_DOWN")
        for _ in range(level):
            await self._run_adb("shell", "input", "keyevent", "KEYCODE_VOLUME_UP")
        return f"Volume set to {level}/15"

    async def send_text(self, text: str) -> str:
        """Type text on the phone"""
        text_escaped = text.replace(' ', '%s')
        await self._run_adb("shell", "input", "text", text_escaped)
        return f"Typed: {text}"

    async def get_battery_level(self) -> str:
        """Get battery percentage"""
        stdout, _ = await self._run_adb("shell", "dumpsys", "battery")
        for line in stdout.split('\n'):
            if 'level' in line:
                return f"Battery: {line.strip()}"
        return "Could not get battery level"

    async def get_notifications(self) -> str:
        """Get current notifications"""
        stdout, _ = await self._run_adb("shell", "dumpsys", "notification", "--noredact")
        return stdout[:2000] if stdout else "No notifications"

    async def execute(self, command: str) -> str:
        """Execute natural language command"""
        if any(w in command for w in ["unlock", "wake", "open screen"]):
            return await self.unlock_screen()
        elif any(w in command for w in ["lock", "sleep", "close screen"]):
            return await self.lock_screen()
        elif any(w in command for w in ["screenshot", "screen capture", "capture screen"]):
            await self.take_screenshot()
            return "Screenshot taken and saved"
        elif any(w in command for w in ["battery", "charge"]):
            return await self.get_battery_level()
        elif any(w in command for w in ["notification", "alerts"]):
            return await self.get_notifications()
        elif "volume" in command:
            # Try to extract volume level
            import re
            numbers = re.findall(r'\d+', command)
            level = int(numbers[0]) if numbers else 8
            return await self.set_volume(min(level, 15))
        elif any(w in command for w in ["open", "launch", "start"]):
            # Try to map common app names to packages
            app_map = {
                "youtube": "com.google.android.youtube",
                "whatsapp": "com.whatsapp",
                "instagram": "com.instagram.android",
                "chrome": "com.android.chrome",
                "spotify": "com.spotify.music",
                "camera": "com.android.camera2",
                "maps": "com.google.android.apps.maps",
                "gmail": "com.google.android.gm",
            }
            for app, package in app_map.items():
                if app in command:
                    return await self.open_app(package)
            return "App not recognized. Please provide package name."
        else:
            return f"Android command not recognized: {command}"


class IOSController:
    """Control iOS devices via pymobiledevice3"""

    def __init__(self):
        self.udid = settings.ios_udid
        self._device = None

    async def list_devices(self) -> list:
        """List connected iOS devices"""
        try:
            from pymobiledevice3.usbmux import list_devices
            loop = asyncio.get_event_loop()
            devices = await loop.run_in_executor(None, list_devices)
            return [d.serial for d in devices]
        except Exception as e:
            return []

    async def _get_device(self):
        """Get iOS device connection"""
        if self._device:
            return self._device
        try:
            from pymobiledevice3.lockdown import create_using_usbmux
            loop = asyncio.get_event_loop()
            self._device = await loop.run_in_executor(None, create_using_usbmux, self.udid)
            return self._device
        except Exception as e:
            rprint(f"[red]iOS connection error: {e}[/red]")
            return None

    async def get_battery_level(self) -> str:
        """Get iOS battery level"""
        try:
            device = await self._get_device()
            if not device:
                return "Could not connect to iOS device"
            from pymobiledevice3.services.diagnostics import DiagnosticsService
            loop = asyncio.get_event_loop()
            service = DiagnosticsService(device)
            info = await loop.run_in_executor(None, service.get_battery_info)
            level = info.get('BatteryCurrentCapacity', 'Unknown')
            return f"Battery: {level}%"
        except Exception as e:
            return f"iOS battery error: {e}"

    async def take_screenshot(self) -> bytes:
        """Take iOS screenshot"""
        try:
            device = await self._get_device()
            if not device:
                return b""
            from pymobiledevice3.services.screenshot import ScreenshotService
            loop = asyncio.get_event_loop()
            service = ScreenshotService(device)
            screenshot = await loop.run_in_executor(None, service.take_screenshot)
            return screenshot
        except Exception as e:
            rprint(f"[red]iOS screenshot error: {e}[/red]")
            return b""

    async def execute(self, command: str) -> str:
        """Execute natural language iOS command"""
        if any(w in command for w in ["screenshot", "screen capture"]):
            data = await self.take_screenshot()
            if data:
                with open("ios_screenshot.png", "wb") as f:
                    f.write(data)
                return "iOS screenshot taken"
            return "Failed to take screenshot"
        elif any(w in command for w in ["battery", "charge"]):
            return await self.get_battery_level()
        elif any(w in command for w in ["unlock"]):
            return "⚠️ iOS unlock requires physical interaction due to Apple security restrictions. Use Face ID or Touch ID on the device."
        else:
            return f"iOS command not fully supported yet: {command}"
