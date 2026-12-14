"""Desktop automation for JARVIS v3. Conservative, allow-listed Windows actions."""
from __future__ import annotations
import os
import re
import subprocess
import threading
import time
import webbrowser
from pathlib import Path

try:
    import pyautogui
    pyautogui.FAILSAFE = True  # move pointer to top-left to abort
    pyautogui.PAUSE = 0.25
except Exception:
    pyautogui = None

STOP = threading.Event()

APP_ALIASES = {
    "блокнот": ["notepad.exe"], "notepad": ["notepad.exe"],
    "калькулятор": ["calc.exe"], "кальк": ["calc.exe"],
    "проводник": ["explorer.exe"], "папки": ["explorer.exe"],
    "paint": ["mspaint.exe"], "паинт": ["mspaint.exe"], "пейнт": ["mspaint.exe"],
}


def stop_automation():
    STOP.set()


def _check_stop():
    if STOP.is_set():
        raise RuntimeError("Выполнение остановлено голосовой командой.")


def launch_app(name: str) -> str | None:
    key = name.lower().strip()
    if key in APP_ALIASES:
        subprocess.Popen(APP_ALIASES[key], shell=False)
        return f"Запускаю {name}."
    # Arbitrary executable paths are deliberately not accepted.
    if key in ("браузер", "chrome", "google chrome", "edge", "microsoft edge"):
        webbrowser.open("https://www.google.com")
        return "Открываю браузер."
    if key in ("telegram", "телеграм"):
        try:
            os.startfile("tg://")
            return "Открываю Telegram."
        except OSError:
            webbrowser.open("https://web.telegram.org")
            return "Открываю Telegram Web."
    return None


def screen_text() -> str:
    try:
        import mss
        from PIL import Image
        import pytesseract
        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[1])
            img = Image.frombytes("RGB", shot.size, shot.rgb)
        # Tesseract executable must be installed separately on Windows.
        text = pytesseract.image_to_string(img, lang="rus+eng")
        return text.strip() or "На экране не удалось распознать текст."
    except ImportError:
        return "Для чтения экрана установите зависимости Pillow, mss, pytesseract и отдельно Tesseract OCR."
    except Exception as exc:
        return f"Не удалось прочитать экран: {exc}"


def _type_text(value: str):
    _need_gui()
    import pyperclip
    pyperclip.copy(value)
    pyautogui.hotkey("ctrl", "v")


def _need_gui():
    if pyautogui is None:
        raise RuntimeError("Управление мышью/клавиатурой недоступно: установите зависимости проекта.")


def _run_steps(steps):
    STOP.clear()
    done = []
    for description, action in steps:
        _check_stop()
        action()
        done.append(description)
        time.sleep(0.35)
    return "Готово. Выполнено: " + ", ".join(done) + "."


def execute_automation(command: str):
    q = re.sub(r"\s+", " ", command.lower().strip())
    if q in ("стоп", "остановись", "отмена", "прекрати", "джарвис стоп"):
        stop_automation()
        return "Останавливаю текущие действия."

    if "что на экране" in q or "прочитай экран" in q or "посмотри на экран" in q:
        return screen_text()

    if q in ("покажи элементы окна", "покажи элементы", "что умеет активное окно", "проанализируй окно"):
        try:
            from .visual_agent import describe_active_window
            return describe_active_window()
        except Exception as exc:
            return f"Не удалось проанализировать активное окно: {exc}. Установите pywinauto и запустите JARVIS в обычном режиме пользователя."

    m = re.match(r"(?:нажми|кликни|выбери) (?:кнопку|элемент|пункт меню|поле) (.+)$", q)
    if m:
        try:
            from .visual_agent import click_named_element
            return click_named_element(m.group(1).strip())
        except Exception as exc:
            return f"Ошибка визуального управления: {exc}"

    m = re.match(r"(?:проверь|убедись),? (?:что )?(?:на экране )?(?:есть|появился|появилась|содержит) (.+)$", q)
    if m:
        try:
            from .visual_agent import verify_visible_text
            return verify_visible_text(m.group(1).strip())
        except Exception as exc:
            return f"Ошибка проверки результата: {exc}"

    if q in ("подготовь рабочее место", "открой рабочее место"):
        steps = [("Проводник", lambda: subprocess.Popen(["explorer.exe"], shell=False)), ("Блокнот", lambda: subprocess.Popen(["notepad.exe"], shell=False)), ("браузер", lambda: webbrowser.open("https://www.google.com"))]
        try:
            return _run_steps(steps)
        except Exception as exc:
            return str(exc)

    m = re.match(r"(?:запусти|открой)\s+(.+)$", q)
    if m:
        return launch_app(m.group(1))

    if q.startswith("нажми клавишу "): 
        _need_gui()
        key = q.removeprefix("нажми клавишу ").strip()
        aliases = {"ввод": "enter", "энтер": "enter", "пробел": "space", "эскейп": "esc", "таб": "tab"}
        key = aliases.get(key, key)
        if key not in {"enter", "space", "esc", "tab", "up", "down", "left", "right", "backspace", "delete"}:
            return "Эта клавиша не разрешена для голосового нажатия."
        pyautogui.press(key)
        return f"Нажимаю {key}."

    if q.startswith("введи текст "):
        _need_gui()
        value = command.strip()[len("введи текст "):]
        _type_text(value)
        return "Текст введён."

    if q in ("кликни", "нажми мышью", "щелкни"):
        _need_gui()
        pyautogui.click()
        return "Щелчок выполнен."
    if q in ("двойной клик", "двойным щелчком"):
        _need_gui()
        pyautogui.doubleClick()
        return "Двойной щелчок выполнен."
    if q in ("прокрути вниз", "прокрути вверх"):
        _need_gui()
        pyautogui.scroll(-5 if "вниз" in q else 5)
        return "Прокрутка выполнена."
    m = re.match(r"(?:перемести мышь|наведи курсор) на (\d+) (\d+)$", q)
    if m:
        _need_gui()
        x, y = int(m.group(1)), int(m.group(2))
        width, height = pyautogui.size()
        if not (0 <= x < width and 0 <= y < height):
            return f"Координаты вне экрана ({width}×{height})."
        pyautogui.moveTo(x, y, duration=0.25)
        return f"Курсор перемещён в точку {x}, {y}."

    if q.startswith("сценарий "):
        _need_gui()
        # Explicit, bounded chain syntax: "сценарий открой блокнот; введи текст ...; нажми клавишу enter"
        raw_steps = [x.strip() for x in command[len("сценарий "):].split(";") if x.strip()]
        if not raw_steps or len(raw_steps) > 8:
            return "Сценарий должен содержать от 1 до 8 шагов, разделённых точкой с запятой."
        plan = []
        for item in raw_steps:
            low = item.lower()
            if low.startswith(("открой ", "запусти ")):
                app = re.sub(r"^(открой|запусти)\s+", "", item, flags=re.I)
                if app.lower() not in APP_ALIASES and app.lower() not in ("браузер", "chrome", "edge", "telegram", "телеграм"):
                    return f"В сценарии запрещено запускать приложение «{app}»: его нет в списке разрешённых."
                plan.append((f"запуск {app}", lambda app=app: launch_app(app)))
            elif low.startswith("введи текст "):
                value = item[len("введи текст "):]
                plan.append(("ввод текста", lambda value=value: _type_text(value)))
            elif low.startswith("нажми клавишу "):
                key = low[len("нажми клавишу "):].strip()
                if key not in ("enter", "ввод", "энтер", "tab", "пробел", "space", "esc", "эскейп"):
                    return f"Клавиша «{key}» не разрешена в сценарии."
                key = {"ввод":"enter", "энтер":"enter", "пробел":"space", "эскейп":"esc"}.get(key,key)
                plan.append((f"нажатие {key}", lambda key=key: pyautogui.press(key)))
            elif low == "подожди":
                plan.append(("пауза", lambda: time.sleep(1)))
            else:
                return f"Неизвестный шаг сценария: {item}. Поддерживаются запуск приложения, ввод текста и нажатие разрешённой клавиши."
        try:
            return _run_steps(plan)
        except Exception as exc:
            return str(exc)

    return None
