import os
import json

SYSTEM = """Ты голосовой помощник Windows по имени Джарвис.
Преобразуй запрос пользователя в один безопасный инструмент.
Верни только JSON вида {"say":"короткий ответ","action":"none|open_browser|open_telegram|search_web|tell_time","query":""}.
Не предлагай произвольное выполнение команд оболочки, PowerShell, скриптов, удаление файлов или изменение системных настроек.
Если запрос неоднозначен, action=none и задай уточняющий вопрос в поле say.
"""

def interpret_with_openai(text: str):
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None
    try:
        from openai import OpenAI
        client = OpenAI(api_key=key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role":"system","content":SYSTEM},{"role":"user","content":text}],
            temperature=0.1,
            response_format={"type":"json_object"},
        )
        return json.loads(response.choices[0].message.content)
    except Exception:
        return None
