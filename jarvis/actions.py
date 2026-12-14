import os
import re
import subprocess
import webbrowser
from pathlib import Path
from datetime import datetime

SAFE_SEARCH_DIRS = [
    Path.home() / "Desktop",
    Path.home() / "Documents",
    Path.home() / "Downloads",
]

def execute_local_command(text: str):
    q = text.lower().strip().replace(",", " ")
    q = re.sub(r"\s+", " ", q)

    if any(x in q for x in ["который час", "сколько времени", "текущее время"]):
        return f"Сейчас {datetime.now().strftime('%H:%M')}."

    if "открой telegram" in q or "запусти telegram" in q:
        os.startfile("tg://")
        return "Открываю Telegram."

    if "открой youtube" in q:
        webbrowser.open("https://www.youtube.com")
        return "Открываю YouTube."

    if "открой браузер" in q or "открой интернет" in q:
        webbrowser.open("https://www.google.com")
        return "Открываю браузер."

    if q.startswith("найди в интернете ") or q.startswith("поищи в интернете "):
        query = q.split(" ", 3)[-1]
        webbrowser.open("https://www.google.com/search?q=" + query.replace(" ", "+"))
        return f"Ищу в интернете: {query}."

    if q.startswith("создай папку "):
        name = text.strip()[len("создай папку "):].strip().strip('"')
        if not name or any(c in name for c in r'\/:*?"<>|'):
            return "Название папки пустое или содержит недопустимые символы."
        target = Path.home() / "Documents" / name
        target.mkdir(parents=True, exist_ok=True)
        return f"Папка создана: {target}"

    if q.startswith("найди файл ") or q.startswith("найди документ "):
        term = q.split(" ", 2)[-1].strip()
        found = []
        for base in SAFE_SEARCH_DIRS:
            if base.exists():
                try:
                    for p in base.rglob("*"):
                        if p.is_file() and term in p.name.lower():
                            found.append(p)
                            if len(found) >= 8:
                                break
                except (PermissionError, OSError):
                    pass
        if not found:
            return f"Не нашёл файлы по запросу «{term}» в Рабочем столе, Документах и Загрузках."
        return "Нашёл:\n" + "\n".join(str(p) for p in found)

    if "выключи компьютер" in q or "заверши работу" in q:
        return "__CONFIRM_SHUTDOWN__"

    if "перезагрузи компьютер" in q or "перезагрузка компьютера" in q:
        return "__CONFIRM_RESTART__"

    return None

def perform_power_action(action: str):
    if action == "shutdown":
        subprocess.Popen(["shutdown", "/s", "/t", "0"])
    elif action == "restart":
        subprocess.Popen(["shutdown", "/r", "/t", "0"])
