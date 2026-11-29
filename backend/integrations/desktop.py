"""Small, explicit Windows desktop actions for EDITH.

This controller opens common folders, documents and Start Menu applications,
or navigates the default browser. It never executes text as a shell command.
"""
import os
import re
import subprocess
import sys
import webbrowser
from pathlib import Path
from urllib.parse import quote, urlsplit


_OPEN_RE = re.compile(r"^(?:please\s+)?(?:open|launch|start)\s+(?:the\s+|my\s+)?(.+?)\s*[.!?]*$", re.I)
_BROWSE_RE = re.compile(r"^(?:please\s+)?(?:browse|visit|go\s+to|navigate\s+to)\s+(.+?)\s*[.!?]*$", re.I)
_SEARCH_RE = re.compile(r"^(?:search\s+(?:the\s+)?(?:web|browser)\s+for|browse\s+for)\s+(.+?)\s*[.!?]*$", re.I)

_APP_COMMANDS = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "file explorer": ["explorer.exe"],
    "explorer": ["explorer.exe"],
    "task manager": ["taskmgr.exe"],
    "paint": ["mspaint.exe"],
    "snipping tool": ["snippingtool.exe"],
    "settings": ["ms-settings:"],
}
_SITE_URLS = {
    "google": "https://www.google.com/",
    "youtube": "https://www.youtube.com/",
    "gmail": "https://mail.google.com/",
    "google docs": "https://docs.google.com/",
    "google drive": "https://drive.google.com/",
    "wikipedia": "https://www.wikipedia.org/",
    "github": "https://github.com/",
    "spotify": "https://open.spotify.com/",
    "chatgpt": "https://chatgpt.com/",
    "linkedin": "https://www.linkedin.com/",
    "reddit": "https://www.reddit.com/",
}
_FOLDER_NAMES = {
    "downloads": "Downloads",
    "documents": "Documents",
    "desktop": "Desktop",
    "pictures": "Pictures",
    "music": "Music",
    "videos": "Videos",
}
_OPENABLE_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".xls", ".xlsx",
    ".csv", ".ppt", ".pptx", ".png", ".jpg", ".jpeg", ".webp", ".gif",
    ".mp3", ".wav", ".mp4", ".mov", ".zip",
}
_START_MENU_ROOTS = (
    Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    / "Microsoft/Windows/Start Menu/Programs",
    Path(os.environ.get("PROGRAMDATA", "C:/ProgramData"))
    / "Microsoft/Windows/Start Menu/Programs",
)


class DesktopController:
    """Open user-requested apps, known folders, files, and web destinations."""

    @staticmethod
    def is_desktop_command(message: str) -> bool:
        return bool(_OPEN_RE.match(message.strip()) or _BROWSE_RE.match(message.strip()) or _SEARCH_RE.match(message.strip()))

    def execute(self, message: str) -> str:
        message = message.strip()
        match = _OPEN_RE.match(message)
        kind = "open"
        if match:
            target = match.group(1).strip()
        else:
            match = _BROWSE_RE.match(message)
            if match:
                target = match.group(1).strip()
                kind = "browse"
            else:
                match = _SEARCH_RE.match(message)
                if not match:
                    return "I couldn't identify what you want me to open."
                target = match.group(1).strip()
                kind = "search"

        target = re.sub(r"^(?:the|my)\s+", "", target, flags=re.I).strip().rstrip(".!?")
        target = re.sub(r"\s+folder$", "", target, flags=re.I).strip()
        normalized = re.sub(r"\s+", " ", target.casefold())

        if kind == "open" and normalized in {"browser", "web browser", "internet", "a browser"}:
            return self._open_url("https://www.google.com/", "your browser")

        if kind == "open" and normalized in _APP_COMMANDS:
            return self._launch_app(normalized)

        if kind == "open" and normalized in _FOLDER_NAMES:
            folder = Path.home() / _FOLDER_NAMES[normalized]
            if folder.is_dir():
                return self._open_path(folder, _FOLDER_NAMES[normalized])
            return f"I couldn't find your {_FOLDER_NAMES[normalized]} folder."

        if kind == "open":
            file_path = self._find_user_file(target)
            if file_path:
                return self._open_path(file_path, file_path.name)
            shortcut_result = self._open_start_menu_app(target)
            if shortcut_result:
                return shortcut_result

        site = _SITE_URLS.get(normalized)
        if site and kind != "search":
            return self._open_url(site, target)

        if kind in {"open", "browse"} and self._looks_like_web_url(target) and self._is_safe_web_url(target):
            url = target if urlsplit(target).scheme else f"https://{target}"
            return self._open_url(url, target)

        # Unknown names become a browser search. No text is passed to a shell.
        query = target
        if kind == "open":
            query = f"{target} app or website"
        return self._open_url(f"https://www.google.com/search?q={quote(query)}", f"search for {query}")

    def _launch_app(self, name: str) -> str:
        args = _APP_COMMANDS[name]
        try:
            if args[0].startswith("ms-settings:"):
                if sys.platform == "win32":
                    os.startfile(args[0])
                else:
                    return "Windows Settings is available only on Windows."
            else:
                subprocess.Popen(args, shell=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return f"Opening {name.title()}."
        except OSError as exc:
            return f"I couldn't open {name.title()}: {exc.strerror or 'the app is unavailable'}"

    def _open_start_menu_app(self, requested_name: str) -> str | None:
        if sys.platform != "win32":
            return None
        wanted = re.sub(r"[^a-z0-9]+", "", requested_name.casefold())
        if not wanted or len(wanted) > 80:
            return None
        for root in _START_MENU_ROOTS:
            if not root.is_dir():
                continue
            try:
                for shortcut in root.rglob("*.lnk"):
                    title = re.sub(r"[^a-z0-9]+", "", shortcut.stem.casefold())
                    if title == wanted:
                        os.startfile(str(shortcut))
                        return f"Opening {shortcut.stem}."
            except OSError:
                continue
        return None

    @staticmethod
    def _find_user_file(name: str) -> Path | None:
        candidate_name = Path(name).name
        if candidate_name != name or Path(candidate_name).suffix.casefold() not in _OPENABLE_EXTENSIONS:
            return None
        roots = [Path.home() / folder for folder in ("Downloads", "Documents", "Desktop")]
        for root in roots:
            candidate = root / candidate_name
            try:
                if candidate.is_file() and candidate.resolve().parent == root.resolve():
                    return candidate
            except OSError:
                continue
        return None

    @staticmethod
    def _open_path(path: Path, label: str) -> str:
        try:
            resolved = path.resolve(strict=True)
            if sys.platform == "win32":
                os.startfile(str(resolved))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(resolved)], shell=False)
            else:
                subprocess.Popen(["xdg-open", str(resolved)], shell=False)
            return f"Opening {label}."
        except (OSError, RuntimeError) as exc:
            return f"I couldn't open {label}: {exc}"

    @staticmethod
    def _is_safe_web_url(value: str) -> bool:
        if not value or len(value) > 2048 or re.search(r"[\s\x00-\x1f]", value):
            return False
        parsed = urlsplit(value if "://" in value else f"https://{value}")
        return parsed.scheme in {"http", "https"} and bool(parsed.hostname) and not parsed.username and not parsed.password

    @staticmethod
    def _looks_like_web_url(value: str) -> bool:
        return bool(
            re.match(r"^https?://", value, re.I)
            or re.match(r"^(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?(?:/[^\s]*)?$", value, re.I)
        )

    @staticmethod
    def _open_url(url: str, label: str) -> str:
        try:
            if not webbrowser.open_new_tab(url):
                return "I couldn't open a browser on this computer."
            return f"Opening {label} in your browser."
        except webbrowser.Error as exc:
            return f"I couldn't open your browser: {exc}"
