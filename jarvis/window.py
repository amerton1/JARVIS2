from PySide6.QtCore import Qt, Signal, QObject, QTimer
from PySide6.QtGui import QIcon, QAction
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QLineEdit, QMessageBox, QSystemTrayIcon, QMenu, QCheckBox
)
from pathlib import Path
from .voice import VoiceListener
from .actions import execute_local_command, perform_power_action
from .ai import interpret_with_openai
from .speech import SpeechOutput
from .automation import execute_automation, stop_automation, STOP
from .planner import create_plan, execute_plan
import webbrowser
import os
import sys
import threading
import html
import json
from .adaptive import validated, candidate, next_due, safe_auto
from .research import research
from .memory import Memory
from .memory_ui import MemoryDialog
from datetime import datetime

class Bridge(QObject):
    wake = Signal()
    command = Signal(str)
    status = Signal(str)
    research_done = Signal(str, str)

def set_startup_enabled(enabled: bool):
    """Create/remove a per-user Startup shortcut (no administrator rights)."""
    startup = Path(os.getenv("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup"
    startup.mkdir(parents=True, exist_ok=True)
    shortcut = startup / "JARVIS Assistant.lnk"
    if enabled:
        import pythoncom
        from win32com.client import Dispatch
        python = sys.executable
        script = str(Path(__file__).resolve().parent.parent / "main.py")
        shell = Dispatch("WScript.Shell")
        link = shell.CreateShortCut(str(shortcut))
        link.Targetpath = python
        link.Arguments = "" if getattr(sys, "frozen", False) else f'"{script}"'
        link.WorkingDirectory = str(Path(sys.executable).parent) if getattr(sys, "frozen", False) else str(Path(script).parent)
        link.Description = "JARVIS Desktop Assistant"
        link.save()
    elif shortcut.exists():
        shortcut.unlink()

class JarvisWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("JARVIS — Desktop Assistant")
        self.resize(760, 580)
        self.speech = SpeechOutput()
        self.bridge = Bridge()
        self.bridge.wake.connect(self.on_wake)
        self.bridge.command.connect(self.handle_command)
        self.bridge.status.connect(self.set_status)
        self.bridge.research_done.connect(self.finish_research)
        self.research_busy = False
        self.memory = Memory()
        self.command_busy = False
        self.history_id = None
        self.last_task = ""

        root = QWidget()
        layout = QVBoxLayout(root)
        title = QLabel("J.A.R.V.I.S.")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 30px; font-weight: 700; color: #79baff;")
        subtitle = QLabel("Голосовой помощник Windows · скажите «Джарвис»")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("color: #aab8ca;")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self.status_label = QLabel("Голосовой модуль не запущен.")
        self.status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        self.listen_btn = QPushButton("Включить голосовое управление")
        self.listen_btn.clicked.connect(self.start_voice)
        buttons.addWidget(self.listen_btn)
        stop_btn = QPushButton("Остановить микрофон")
        stop_btn.clicked.connect(self.stop_voice)
        buttons.addWidget(stop_btn)
        layout.addLayout(buttons)
        memory_btn = QPushButton("Память и сценарии")
        memory_btn.clicked.connect(lambda: MemoryDialog(self.memory, self).exec())
        layout.addWidget(memory_btn)
        from .agent9 import Panel
        self.agent9 = Panel(self)
        agent_btn = QPushButton("Фоновые службы v9")
        agent_btn.clicked.connect(self.agent9.show)
        layout.addWidget(agent_btn)
        self.history_check = QCheckBox("Сохранять историю команд (локально)")
        layout.addWidget(self.history_check)
        self.learn_check = QCheckBox("Сохранять подтверждённые планы и результаты")
        layout.addWidget(self.learn_check)
        self.auto_check = QCheckBox("Автономность: разрешить только ожидание и проверку текста без подтверждения")
        layout.addWidget(self.auto_check)
        self.context_check = QCheckBox("Диалог: 20 секунд без повторной активации")
        layout.addWidget(self.context_check)
        self.context_check.toggled.connect(lambda enabled: setattr(self.listener, 'context_enabled', enabled))
        stop_task = QPushButton("Стоп — отменить задачу")
        stop_task.clicked.connect(stop_automation)
        layout.addWidget(stop_task)
        self.schedule_timer = QTimer(self)
        self.schedule_timer.timeout.connect(self.check_schedule)
        self.schedule_timer.start(15000)

        self.startup_check = QCheckBox("Запускать JARVIS автоматически при входе в Windows")
        self.startup_check.setToolTip("Создаёт ярлык в папке автозагрузки текущего пользователя.")
        self.startup_check.toggled.connect(self.toggle_startup)
        layout.addWidget(self.startup_check)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Здесь появятся команды и голосовые ответы Джарвиса.")
        layout.addWidget(self.log, 1)

        entry = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Введите команду для теста…")
        self.input.returnPressed.connect(self.submit_text)
        entry.addWidget(self.input, 1)
        send = QPushButton("Выполнить")
        send.clicked.connect(self.submit_text)
        entry.addWidget(send)
        layout.addLayout(entry)

        self.setCentralWidget(root)
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #101722; color: #e8eef7; font-size: 14px; }
            QPushButton { background: #1d3858; border: 1px solid #31577e; padding: 10px; border-radius: 7px; }
            QPushButton:hover { background: #28517d; }
            QLineEdit, QTextEdit { background: #172333; border: 1px solid #30445e; border-radius: 7px; padding: 8px; }
            QCheckBox { padding: 6px; }
        """)

        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip("JARVIS Desktop Assistant")
        self.tray.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon))
        menu = QMenu()
        show_action = QAction("Открыть JARVIS", self)
        show_action.triggered.connect(self.show_window)
        menu.addAction(show_action)
        listen_action = QAction("Включить голосовое управление", self)
        listen_action.triggered.connect(self.start_voice)
        menu.addAction(listen_action)
        menu.addSeparator()
        quit_action = QAction("Полностью закрыть", self)
        quit_action.triggered.connect(self.quit_app)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.on_tray_activated)
        self.tray.show()

        self.listener = VoiceListener(
            lambda: self.bridge.wake.emit(),
            lambda s: self.bridge.command.emit(s),
            lambda s: self.bridge.status.emit(s)
        )
        self.log.append("<i>Закрытие окна сворачивает JARVIS в системный трей. Для выхода выберите «Полностью закрыть» в меню значка.</i>")

    def toggle_startup(self, enabled):
        try:
            set_startup_enabled(enabled)
            self.log.append("Автозапуск Windows включён." if enabled else "Автозапуск Windows выключен.")
        except Exception as e:
            self.startup_check.blockSignals(True)
            self.startup_check.setChecked(False)
            self.startup_check.blockSignals(False)
            QMessageBox.warning(self, "Автозагрузка", f"Не удалось изменить автозагрузку: {e}")

    def on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_window()

    def show_window(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.tray.showMessage("JARVIS работает", "Помощник продолжает работать в фоне.", QSystemTrayIcon.MessageIcon.Information, 2500)

    def quit_app(self):
        self.listener.stop()
        self.tray.hide()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    def start_voice(self):
        self.listener.start()
        self.set_status("Запускаю голосовой модуль…")
        self.speech.say("Голосовое управление включено.")

    def stop_voice(self):
        stop_automation()
        self.listener.stop()
        self.set_status("Голосовое управление остановлено.")
        self.speech.say("Микрофон остановлен.")

    def on_wake(self):
        self.log.append("<b style='color:#79baff'>Джарвис:</b> Слушаю команду.")
        self.speech.say("Слушаю.")

    def set_status(self, text):
        self.status_label.setText(text)

    def submit_text(self):
        text = self.input.text().strip()
        self.input.clear()
        if text:
            self.handle_command(text)


    def run_ai_task(self, task):
        if not task:
            self.respond("Сформулируйте задачу после слов «задача» или «выполни задачу».")
            return
        self.set_status("Составляю безопасный план…")
        try:
            match = candidate(self.memory, task)
            if match and QMessageBox.question(self, "Навык", "Использовать похожий навык: " + match[1] + "?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                stored = self.memory.get('verified_plan', match[1])
                steps = validated(json.loads(stored)) if stored else create_plan(match[2])
            else:
                steps = create_plan(task)
        except Exception as exc:
            self.set_status("Планирование не выполнено.")
            self.respond(f"Не удалось составить план: {exc}")
            return

        lines = [f"{i}. {step['action']} {step['args']} — {step.get('reason', '')}".rstrip(" —")
                 for i, step in enumerate(steps, 1)]
        plan_text = "Задача: " + task + "\n\nПлан выполнения:\n" + "\n".join(lines)
        plan_text += "\n\nДжарвис выполнит только перечисленные действия. Продолжить?"
        answer = QMessageBox.Yes if self.auto_check.isChecked() and safe_auto(steps) else QMessageBox.question(
            self, "Подтверждение плана", plan_text,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if answer != QMessageBox.Yes:
            self.set_status("План отменён.")
            self.respond("План отменён. Ничего не выполнял.")
            return

        STOP.clear()
        self.set_status("Выполняю утверждённый план…")
        try:
            result = execute_plan(steps, stop_event=STOP, progress=self.set_status)
        except Exception as exc:
            result = f"Ошибка выполнения плана: {exc}"
        self.log.append("<b>Отчёт выполнения:</b><br>" + html.escape(result).replace("\n", "<br>"))
        if self.history_id is not None: self.memory.finish(self.history_id, result)
        self.last_task = task
        success = not STOP.is_set() and result.count('✓ ') == len(steps) and '✗ ' not in result
        if self.learn_check.isChecked():
            self.memory.record(task, result)
            if success and any(s['action']=='verify_text' for s in steps) and steps[-1]['action']=='verify_text':
                if QMessageBox.question(self, 'Навык', 'Сохранить проверенный план?', QMessageBox.Yes | QMessageBox.No, QMessageBox.No)==QMessageBox.Yes:
                    self.memory.put('verified_plan', task, json.dumps(steps,ensure_ascii=False))
        if '✗ ' in result and not STOP.is_set():
            if QMessageBox.question(self, 'Восстановление', 'Составить один альтернативный план? Отчёт об ошибке будет отправлен в API.', QMessageBox.Yes | QMessageBox.No, QMessageBox.No)==QMessageBox.Yes:
                try:
                    alternative = create_plan('Исходная задача: '+task+'\nОтчёт: '+result[:1200]+'\nПредложи только оставшиеся безопасные действия, не повторяй выполненные.')
                    if any(s['action'] not in ('wait','inspect_screen','verify_text') for s in alternative):
                        raise ValueError('Автовосстановление ограничено диагностикой без изменения интерфейса')
                    if QMessageBox.question(self,'Альтернативный план',json.dumps(alternative,ensure_ascii=False),QMessageBox.Yes | QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
                        self.log.append(html.escape(execute_plan(alternative,STOP,self.set_status)))
                except Exception as exc: self.log.append(html.escape(str(exc)))
        self.tray.showMessage('JARVIS', 'План завершён' if success else 'План не завершён; проверьте журнал')
        self.set_status("Выполнение плана завершено.")
        self.speech.say("Выполнение плана завершено. Проверьте отчёт в окне Джарвиса.")

    def respond(self, text):
        if self.history_id is not None:
            self.memory.finish(self.history_id, str(text))
        self.log.append(f"<b style='color:#79baff'>Джарвис:</b> {text}")
        self.speech.say(text)

    def run_research(self, topic):
        if not topic or len(topic) > 500:
            self.respond("Укажите тему исследования до 500 символов.")
            return
        if QMessageBox.question(self, "Исследование", "Отправить тему поисковому сервису и тексты публичных страниц в OpenAI API? Создать локальный DOCX?\n\n" + topic, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        STOP.clear()
        self.research_busy = True
        def worker():
            try:
                path = research(topic, STOP, self.bridge.status.emit)
                self.bridge.research_done.emit(str(path), "")
            except Exception as exc:
                self.bridge.research_done.emit("", str(exc))
        threading.Thread(target=worker, daemon=True).start()

    def finish_research(self, path, error):
        self.research_busy = False
        self.set_status("Исследование завершено" if path else "Исследование не завершено")
        if error:
            self.respond(html.escape(error))
        else:
            self.respond("Документ создан.")
            self.log.append(html.escape(path))
            if QMessageBox.question(self, "Отчёт", "Открыть созданный документ?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                try:
                    os.startfile(path)
                except OSError as exc:
                    self.respond(html.escape(str(exc)))

    def check_schedule(self):
        if self.command_busy or self.research_busy or not self.isEnabled():
            return
        for name, value in self.memory.due(datetime.now()):
            _, following = next_due(value, datetime.now())
            if following: self.memory.put('schedule', name, following)
            else: self.memory.delete('schedule', name)
            self.tray.showMessage('JARVIS', 'Наступило время сценария: ' + name)
            self.show_window()
            self.handle_command('сценарий памяти ' + name)
            break

    def handle_command(self, text):
        if text.lower().strip() in ("стоп", "остановись", "отмена"):
            STOP.set(); return
        if self.command_busy or self.research_busy:
            return
        self.command_busy = True
        self.history_id = None
        try:
            if self.history_check.isChecked() and not text.lower().startswith('запомни '):
                self.history_id = self.memory.record(text)
            low = text.lower()
            if low.startswith("уточни ") and self.last_task:
                self.run_ai_task(self.last_task + "\nУточнение: " + text[7:]); return
            if low.startswith('запомни ') or low.startswith('сохрани навык '):
                kind = 'preference' if low.startswith('запомни ') else 'skill'
                payload = text[8:] if kind == 'preference' else text[len('сохрани навык '):]
                name, sep, value = payload.partition('=')
                if not sep:
                    self.respond('Используйте формат имя = значение.'); return
                self.memory.put(kind,name,value); self.respond('Запись сохранена локально.'); return
            if low.startswith('вспомни '):
                self.respond(self.memory.get('preference',text[8:].strip()) or 'Запись не найдена.'); return
            if low.startswith('сценарий памяти '):
                task = self.memory.get('skill',text[len('сценарий памяти '):].strip())
                if task: self.run_ai_task(task)
                else: self.respond('Сценарий не найден.')
                return
            self._handle_command(text)
        except Exception as exc:
            self.respond('Ошибка: ' + str(exc))
        finally:
            self.command_busy = False
            self.history_id = None

    def _handle_command(self, text):
        if text.lower().strip() in ("стоп", "остановись", "отмена"):
            STOP.set()
            self.respond("Запрошена остановка.")
            return
        if self.research_busy:
            self.respond("Исследование выполняется. Для отмены скажите стоп.")
            return
        for prefix in ("исследуй ", "исследование ", "подготовь отчёт ", "подготовь отчет "):
            if text.lower().startswith(prefix):
                self.run_research(text[len(prefix):].strip())
                return
        self.log.append(f"<b>Вы:</b> {text}")

        # Natural-language multi-step tasks are planned, displayed and approved first.
        planner_prefixes = ("задача ", "выполни задачу ", "спланируй ")
        if text.lower().startswith(planner_prefixes):
            task = text
            for prefix in planner_prefixes:
                if task.lower().startswith(prefix):
                    task = task[len(prefix):].strip()
                    break
            self.run_ai_task(task)
            return

        try:
            result = execute_automation(text)
        except Exception as e:
            result = f"Не удалось выполнить действие: {e}"
        if result is None:
            result = execute_local_command(text)
        if result == "__CONFIRM_SHUTDOWN__":
            answer = QMessageBox.question(self, "Подтверждение",
                "Вы действительно хотите выключить компьютер?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer == QMessageBox.Yes:
                perform_power_action("shutdown")
                self.respond("Выключаю компьютер.")
            else:
                self.respond("Отменено.")
            return
        if result == "__CONFIRM_RESTART__":
            answer = QMessageBox.question(self, "Подтверждение",
                "Вы действительно хотите перезагрузить компьютер?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer == QMessageBox.Yes:
                perform_power_action("restart")
                self.respond("Перезагружаю компьютер.")
            else:
                self.respond("Отменено.")
            return

        if result is None:
            ai = interpret_with_openai(text)
            if ai:
                action = ai.get("action", "none")
                query = ai.get("query", "")
                if action == "open_browser":
                    webbrowser.open("https://www.google.com")
                elif action == "open_telegram":
                    os.startfile("tg://")
                elif action == "search_web" and query:
                    webbrowser.open("https://www.google.com/search?q=" + query.replace(" ", "+"))
                result = ai.get("say", "Не удалось выполнить команду.")
            else:
                result = "Пока не знаю эту команду. Попробуйте открыть Telegram, открыть браузер или найти файл."
        self.respond(result)
