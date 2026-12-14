import json
import time
import queue
import threading
from pathlib import Path

class VoiceListener:
    """Vosk listener. Wake phrase detection is performed locally."""
    def __init__(self, on_wake, on_command, on_status):
        self.on_wake = on_wake
        self.on_command = on_command
        self.on_status = on_status
        self._stop = threading.Event()
        self._thread = None
        self.context_enabled = False

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        try:
            import sounddevice as sd
            from vosk import Model, KaldiRecognizer
            model_path = Path("models/vosk-model-small-ru-0.22")
            if not model_path.exists():
                self.on_status("Не найдена модель Vosk. Скачайте её по инструкции README.md.")
                return
            model = Model(str(model_path))
            rec = KaldiRecognizer(model, 16000)
            audio_q = queue.Queue()
            armed = False
            deadline = 0

            def callback(indata, frames, time_info, status):
                if status:
                    self.on_status(str(status))
                audio_q.put(bytes(indata))

            self.on_status("Слушаю. Скажите «Джарвис».")
            with sd.RawInputStream(samplerate=16000, blocksize=8000, dtype="int16",
                                   channels=1, callback=callback):
                while not self._stop.is_set():
                    try:
                        data = audio_q.get(timeout=0.25)
                    except queue.Empty:
                        continue
                    if rec.AcceptWaveform(data):
                        result = json.loads(rec.Result()).get("text", "").lower()
                        if not result:
                            continue
                        if any(word in result for word in ("джарвис стоп", "джарвис остановись", "джарвис отмена")):
                            from .automation import stop_automation
                            stop_automation()
                            self.on_command("стоп")
                            armed = False
                            continue
                        if armed and time.monotonic() > deadline: armed = False
                        if not armed and ("джарвис" in result or "джарвес" in result):
                            armed = True
                            deadline = time.monotonic() + 20
                            self.on_wake()
                            remainder = result.replace("джарвис", "").replace("джарвес", "").strip()
                            if remainder:
                                self.on_command(remainder)
                                armed = self.context_enabled
                                deadline = time.monotonic() + 20
                        elif armed:
                            self.on_command(result)
                            armed = self.context_enabled
                            deadline = time.monotonic() + 20
        except Exception as e:
            self.on_status(f"Ошибка микрофона/распознавания: {e}")
