import threading

class SpeechOutput:
    """Text-to-speech in a dedicated thread so the GUI remains responsive."""
    def __init__(self):
        self._lock = threading.Lock()

    def say(self, text: str):
        clean = (text or "").strip()
        if not clean:
            return
        threading.Thread(target=self._speak, args=(clean,), daemon=True).start()

    def _speak(self, text: str):
        try:
            import pyttsx3
            with self._lock:
                engine = pyttsx3.init()
                engine.setProperty("rate", 175)
                engine.setProperty("volume", 1.0)
                # Use an installed Russian voice when available.
                for voice in engine.getProperty("voices"):
                    desc = (voice.name + " " + voice.id).lower()
                    if "russian" in desc or "ru-" in desc or "рус" in desc:
                        engine.setProperty("voice", voice.id)
                        break
                engine.say(text)
                engine.runAndWait()
                engine.stop()
        except Exception:
            # Speech is optional; the response remains visible in the app log.
            pass
