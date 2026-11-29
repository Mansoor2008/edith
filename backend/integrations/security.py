"""On-demand Microsoft Defender integration for local Windows EDITH."""
import asyncio
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path


MAX_SCAN_FILE_BYTES = 50 * 1024 * 1024
POWERSHELL = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"


class WindowsSecurityController:
    """Ask Windows Defender to scan on demand; EDITH does not install its own AV."""

    @staticmethod
    def is_quick_scan_command(message: str) -> bool:
        normalized = re.sub(r"\s+", " ", message.casefold()).strip()
        direct_scan = re.fullmatch(
            r"(?:please\s+)?(?:run|start|perform|do)\s+(?:(?:a|the)\s+)?"
            r"(?:(?:microsoft\s+)?defender\s+)?(?:quick\s+)?"
            r"(?:(?:anti[- ]?virus|virus|security)\s+)?scan"
            r"(?:\s+(?:on|of)\s+(?:my\s+)?(?:pc|computer|device))?[.!?]*",
            normalized,
        )
        scan_this_device = re.fullmatch(
            r"(?:please\s+)?(?:scan|check)\s+(?:my\s+)?(?:pc|computer|device)"
            r"(?:\s+for\s+(?:viruses|malware))?[.!?]*",
            normalized,
        )
        return bool(direct_scan or scan_this_device)

    @staticmethod
    def _run_powershell(script: str, *, env: dict[str, str] | None = None, timeout: int = 30) -> subprocess.CompletedProcess[str]:
        if os.name != "nt" or not POWERSHELL.is_file():
            raise RuntimeError("Windows PowerShell and Microsoft Defender are available only on Windows.")
        run_env = os.environ.copy()
        if env:
            run_env.update(env)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.run(
            [str(POWERSHELL), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            env=run_env,
            creationflags=flags,
        )

    async def status(self) -> dict:
        script = r"""
$ErrorActionPreference = 'Stop'
$s = Get-MpComputerStatus -ErrorAction Stop
[PSCustomObject]@{
  antivirusEnabled = [bool]$s.AntivirusEnabled
  realTimeProtectionEnabled = [bool]$s.RealTimeProtectionEnabled
  signatureVersion = [string]$s.AntivirusSignatureVersion
  signatureLastUpdated = if ($s.AntivirusSignatureLastUpdated) { $s.AntivirusSignatureLastUpdated.ToString('o') } else { '' }
} | ConvertTo-Json -Compress
"""
        try:
            result = await asyncio.to_thread(self._run_powershell, script, timeout=15)
            if result.returncode != 0:
                detail = (result.stderr or result.stdout).strip()
                return {"available": False, "message": self._friendly_error(detail)}
            status = json.loads(result.stdout.strip().splitlines()[-1])
            status["available"] = True
            status["message"] = (
                "Microsoft Defender real-time protection is on."
                if status.get("antivirusEnabled") and status.get("realTimeProtectionEnabled")
                else "Microsoft Defender is present, but real-time protection is off. Check Windows Security."
            )
            return status
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, IndexError, RuntimeError) as exc:
            return {"available": False, "message": self._friendly_error(str(exc))}

    async def quick_scan(self) -> dict:
        script = r"$ErrorActionPreference = 'Stop'; Start-MpScan -ScanType QuickScan -ErrorAction Stop; 'EDITH_SCAN_REQUESTED'"
        result = await self._run(script, timeout=60)
        return {
            "status": "started",
            "message": "Windows Defender accepted a quick scan request. Check Windows Security for scan progress and any findings.",
            "detail": result,
        }

    async def scan_uploaded_file(self, filename: str, content: bytes) -> dict:
        if len(content) > MAX_SCAN_FILE_BYTES:
            raise ValueError("Choose a file smaller than 50 MB to scan.")
        suffix = Path(filename).suffix[:16]
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(prefix="edith-defender-", suffix=suffix, delete=False) as temp_file:
                temp_file.write(content)
                temp_path = temp_file.name
            result = await self._run(
                r"$ErrorActionPreference = 'Stop'; Start-MpScan -ScanType CustomScan -ScanPath $env:EDITH_SCAN_PATH -ErrorAction Stop; 'EDITH_SCAN_REQUESTED'",
                env={"EDITH_SCAN_PATH": temp_path},
                timeout=60,
            )
            return {
                "status": "started",
                "filename": Path(filename).name,
                "message": "Windows Defender accepted the custom scan. Check Windows Security > Protection history for findings.",
                "detail": result,
            }
        finally:
            if temp_path:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass

    async def _run(self, script: str, *, env: dict[str, str] | None = None, timeout: int = 60) -> str:
        try:
            result = await asyncio.to_thread(self._run_powershell, script, env=env, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
            raise RuntimeError(self._friendly_error(str(exc))) from exc
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise RuntimeError(self._friendly_error(detail))
        return result.stdout.strip()

    @staticmethod
    def _friendly_error(detail: str) -> str:
        lowered = detail.lower()
        if "access denied" in lowered or "permissiondenied" in lowered or "0x80041003" in lowered:
            return "Windows denied EDITH access to Defender. Run the scan from Windows Security > Virus & threat protection."
        if "start-mpscan" in lowered or "not recognized" in lowered or "not available" in lowered:
            return "Microsoft Defender scan controls are unavailable. Check Windows Security and your installed antivirus."
        if "timed out" in lowered or "timeout" in lowered:
            return "The Defender request timed out. Check Windows Security to see whether the scan is still running."
        return "EDITH could not access Microsoft Defender. Open Windows Security to check protection and scan manually."
