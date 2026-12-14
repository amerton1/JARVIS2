"""Constrained AI task planner for JARVIS Desktop.

The model may propose only allow-listed desktop actions. The user must approve
the complete plan before any step is executed.
"""
from __future__ import annotations

import json
import os
import re
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote

MAX_STEPS = 8
ALLOWED_ACTIONS = {
    "open_app", "search_web", "open_url", "wait",
    "inspect_screen", "click_element", "type_text",
    "press_key", "save_screen_report", "verify_text",
}
BLOCKED_CLICK_WORDS = (
    "удал", "delete", "remove", "формат", "format", "отправ", "send",
    "оплат", "куп", "buy", "purchase", "подтверд", "confirm",
    "выключ", "shutdown", "перезагруз", "restart", "публикац", "publish",
)
KEYS = {"enter", "tab", "esc", "space", "ctrl", "alt", "shift",
        "backspace", "up", "down", "left", "right", "home", "end"}


def _client():
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise RuntimeError(
            "Не задан OPENAI_API_KEY. Добавьте ключ OpenAI API в переменные среды Windows."
        )
    from openai import OpenAI
    return OpenAI(api_key=key)


def create_plan(task: str) -> list[dict]:
    """Ask the model for a small JSON plan; validate every field locally."""
    system = """
Ты планировщик задач Windows для JARVIS. Верни только JSON:
{"summary":"...","steps":[{"action":"...","args":{},"reason":"..."}]}
Разрешены ТОЛЬКО действия:
- open_app {"name":"блокнот|калькулятор|проводник|paint|браузер|telegram"}
- search_web {"query":"..."}
- open_url {"url":"https://..."} (только http/https)
- wait {"seconds":1..8}
- inspect_screen {}
- click_element {"target":"точное имя кнопки/элемента"}
- type_text {"text":"..."}
- press_key {"key":"enter|tab|esc|space|ctrl|alt|shift|backspace|up|down|left|right|home|end"}
- save_screen_report {"filename":"короткое имя без пути"}
- verify_text {"text":"ожидаемый видимый текст"}
Ограничения:
1) Не придумывай инструменты, shell, PowerShell, Python-код, URL-схемы, пути или произвольные команды.
2) Для поиска: search_web, wait, inspect_screen, затем save_screen_report если пользователь просит сохранить найденное.
3) save_screen_report сохраняет только текст, распознанный с текущего экрана; не утверждай, что это полная статья.
4) Не создавай шаги для отправки сообщений, публикации, покупок, платежей, удаления, системных настроек или выключения ПК.
5) Не нажимай элементы с опасным/необратимым смыслом.
6) Максимум 8 шагов. Если цель не может быть выполнена безопасно доступными действиями, верни пустой steps и объясни это в summary.
7) Для открытия браузера используй open_app name=браузер; для интернет-поиска search_web.
"""
    response = _client().chat.completions.create(
        model=os.getenv("JARVIS_PLANNER_MODEL", "gpt-4o-mini"),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": task[:3000]},
        ],
        temperature=0.1,
        response_format={"type": "json_object"},
    )
    payload = json.loads(response.choices[0].message.content or "{}")
    steps = payload.get("steps", [])
    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise ValueError(f"План должен содержать не более {MAX_STEPS} шагов.")
    clean = []
    for item in steps:
        if not isinstance(item, dict):
            raise ValueError("Некорректный шаг плана.")
        action = item.get("action")
        args = item.get("args", {})
        if action not in ALLOWED_ACTIONS or not isinstance(args, dict):
            raise ValueError(f"Запрещённое действие в плане: {action!r}")
        clean.append({
            "action": action,
            "args": _validate_args(action, args),
            "reason": str(item.get("reason", ""))[:240],
        })
    payload["summary"] = str(payload.get("summary", "План действий"))[:500]
    if not clean:
        raise ValueError(payload["summary"] or "ИИ не смог составить безопасный план.")
    return clean


def _validate_args(action: str, args: dict) -> dict:
    def required(name, max_len=500):
        value = args.get(name)
        if not isinstance(value, str) or not value.strip() or len(value) > max_len:
            raise ValueError(f"Некорректный параметр {name} для {action}.")
        return value.strip()

    if action == "open_app":
        name = required("name", 40).lower()
        if name not in {"блокнот", "калькулятор", "проводник", "paint", "браузер", "telegram"}:
            raise ValueError(f"Приложение «{name}» отсутствует в списке разрешённых.")
        return {"name": name}
    if action == "search_web":
        return {"query": required("query", 300)}
    if action == "open_url":
        from urllib.parse import urlparse
        url = required("url", 1000)
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Разрешены только обычные HTTP/HTTPS адреса.")
        return {"url": url}
    if action == "wait":
        seconds = args.get("seconds", 2)
        if not isinstance(seconds, (int, float)) or not 0 <= seconds <= 8:
            raise ValueError("Пауза должна быть от 0 до 8 секунд.")
        return {"seconds": float(seconds)}
    if action == "inspect_screen":
        return {}
    if action == "click_element":
        target = required("target", 120)
        low = target.lower()
        if any(word in low for word in BLOCKED_CLICK_WORDS):
            raise ValueError("План содержит потенциально опасное нажатие. Оно заблокировано.")
        return {"target": target}
    if action == "type_text":
        return {"text": required("text", 1500)}
    if action == "press_key":
        key = required("key", 20).lower()
        if key not in KEYS:
            raise ValueError(f"Клавиша {key} не разрешена.")
        return {"key": key}
    if action == "save_screen_report":
        filename = required("filename", 80)
        filename = re.sub(r"[^0-9a-zа-яё _.-]", "", filename, flags=re.I).strip(" .")
        if not filename:
            raise ValueError("Некорректное имя файла.")
        return {"filename": filename[:70]}
    if action == "verify_text":
        return {"text": required("text", 200)}
    raise ValueError("Неизвестное действие.")


def execute_plan(steps: list[dict], stop_event=None, progress=None) -> str:
    """Execute approved steps sequentially and report each checkpoint."""
    import subprocess
    from .automation import launch_app, screen_text, _type_text
    from .visual_agent import click_named_element, verify_visible_text

    stop_event = stop_event
    latest_screen = ""
    results = []
    reports_dir = Path.home() / "Documents" / "JARVIS_Reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    for index, step in enumerate(steps, 1):
        if stop_event is not None and stop_event.is_set():
            return "Выполнение остановлено. Выполнено шагов: " + str(index - 1) + "."
        action, args = step["action"], step["args"]
        if progress:
            progress(f"Шаг {index}/{len(steps)}: {action}")
        try:
            if action == "open_app":
                result = launch_app(args["name"])
                if not result:
                    raise RuntimeError("Приложение не удалось запустить.")
            elif action == "search_web":
                webbrowser.open("https://www.google.com/search?q=" + quote(args["query"]))
                result = "Поиск открыт в браузере."
            elif action == "open_url":
                webbrowser.open(args["url"])
                result = "Адрес открыт в браузере."
            elif action == "wait":
                time.sleep(args["seconds"])
                result = "Пауза завершена."
            elif action == "inspect_screen":
                latest_screen = screen_text()
                if not latest_screen or "не удалось" in latest_screen.lower():
                    raise RuntimeError(latest_screen or "Экран не прочитан.")
                result = "Экран прочитан; распознано символов: " + str(len(latest_screen))
            elif action == "click_element":
                result = click_named_element(args["target"])
                low = result.lower()
                if "не наш" in low or "не смог" in low or "не удалось" in low:
                    raise RuntimeError(result)
                if "не подтвержден" in low or "не подтвержд" in low:
                    raise RuntimeError("Клик отправлен, но результат не подтверждён: " + result)
            elif action == "type_text":
                _type_text(args["text"])
                result = "Текст введён."
            elif action == "press_key":
                import pyautogui
                pyautogui.press(args["key"])
                result = "Клавиша нажата."
            elif action == "save_screen_report":
                if not latest_screen:
                    raise RuntimeError("Сначала нужно прочитать экран.")
                path = reports_dir / (args["filename"] + ".txt")
                # Avoid overwriting an existing report.
                if path.exists():
                    stamp = time.strftime("%Y%m%d_%H%M%S")
                    path = reports_dir / (args["filename"] + "_" + stamp + ".txt")
                path.write_text(
                    "Отчёт JARVIS: текст, распознанный с экрана\n"
                    "Примечание: OCR может пропускать или искажать содержимое.\n\n"
                    + latest_screen,
                    encoding="utf-8",
                )
                result = f"Отчёт сохранён: {path}"
            elif action == "verify_text":
                result = verify_visible_text(args["text"])
                if "проверка пройдена" not in result.lower():
                    raise RuntimeError(result)
            else:
                raise RuntimeError("Действие не поддерживается.")
            results.append(f"✓ {index}. {result}")
            if progress:
                progress(f"Шаг {index}/{len(steps)} завершён.")
        except Exception as exc:
            results.append(f"✗ {index}. Ошибка: {exc}")
            results.append("Остальные шаги отменены, чтобы не продолжать после сбоя.")
            break
    return "\n".join(results)
