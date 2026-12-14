"""Visual UI agent for Windows: UI Automation first, OCR coordinate fallback."""
from __future__ import annotations
import re, time, hashlib


def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-zа-яё]+", " ", (s or "").lower()).strip()


def _active_window():
    from pywinauto import Desktop
    win = Desktop(backend="uia").get_active()
    if not win or not win.exists():
        raise RuntimeError("Не удалось определить активное окно Windows.")
    return win


def _controls():
    win = _active_window()
    found=[]
    try:
        for c in win.descendants():
            try:
                info=c.element_info
                name=(info.name or "").strip()
                ctype=(info.control_type or "").strip()
                rect=info.rectangle
                if name and rect.width() > 0 and rect.height() > 0:
                    found.append({"name":name,"type":ctype,"enabled":bool(c.is_enabled()),"rect":rect,"control":c})
            except Exception:
                continue
    except Exception:
        pass
    return win, found


def describe_active_window(limit=45) -> str:
    win, items = _controls()
    title = (win.window_text() or "Без заголовка").strip()
    lines=[f"Активное окно: {title}"]
    for item in items[:limit]:
        r=item["rect"]
        lines.append(f"{item['type']}: {item['name']} [{ 'доступен' if item['enabled'] else 'недоступен' }] ({r.left},{r.top})")
    if not items:
        lines.append("UI Automation не обнаружил именованных элементов. Можно попробовать поиск текста на изображении экрана.")
    return "\n".join(lines)


def _screen_fingerprint():
    try:
        import mss
        with mss.mss() as sct:
            shot=sct.grab(sct.monitors[1])
            return hashlib.sha256(shot.rgb).hexdigest()
    except Exception:
        return None


def _find_uia(target: str):
    _, items=_controls()
    wanted=_norm(target)
    exact=[]; partial=[]
    for item in items:
        name=_norm(item['name'])
        if not item['enabled']:
            continue
        if name == wanted:
            exact.append(item)
        elif wanted and (wanted in name or name in wanted):
            partial.append(item)
    return (exact or partial)


def _find_ocr(target: str):
    import mss
    from PIL import Image
    import pytesseract
    from pytesseract import Output
    with mss.mss() as sct:
        shot=sct.grab(sct.monitors[1])
        img=Image.frombytes("RGB", shot.size, shot.rgb)
    data=pytesseract.image_to_data(img, lang="rus+eng", output_type=Output.DICT)
    wanted=_norm(target)
    words=[]
    for i, raw in enumerate(data.get('text', [])):
        word=(raw or '').strip()
        try: conf=float(data['conf'][i])
        except Exception: conf=0
        if word and conf >= 35:
            words.append((i, word, conf))
    # Match a phrase over adjacent OCR words, constrained to one OCR line.
    for start, (idx, word, conf) in enumerate(words):
        line=(data['block_num'][idx],data['par_num'][idx],data['line_num'][idx])
        phrase=[]; chosen=[]
        for j in range(start, min(start+8,len(words))):
            k,w,c=words[j]
            if (data['block_num'][k],data['par_num'][k],data['line_num'][k]) != line: break
            phrase.append(w); chosen.append(k)
            joined=_norm(' '.join(phrase))
            if joined == wanted or (wanted and wanted in joined):
                xs=[data['left'][x] for x in chosen]; ys=[data['top'][x] for x in chosen]
                rs=[data['left'][x]+data['width'][x] for x in chosen]
                bs=[data['top'][x]+data['height'][x] for x in chosen]
                return (round((min(xs)+max(rs))/2),round((min(ys)+max(bs))/2), ' '.join(phrase))
    return None


def click_named_element(target: str) -> str:
    if not target.strip():
        return "Укажите название элемента интерфейса. Например: «нажми кнопку Сохранить»."
    before=_screen_fingerprint()
    try:
        matches=_find_uia(target)
    except Exception as exc:
        matches=[]
        uia_error=str(exc)
    else:
        uia_error=""
    if matches:
        item=matches[0]
        control=item['control']
        try:
            # Invoke is preferred for semantic UIA buttons; click_input for other controls.
            if item['type'] == 'Button':
                try: control.invoke()
                except Exception: control.click_input()
            else:
                control.click_input()
            method=f"UI Automation, {item['type']} «{item['name']}»"
        except Exception as exc:
            return f"Нашёл элемент «{item['name']}», но не смог нажать: {exc}"
    else:
        try:
            hit=_find_ocr(target)
        except Exception as exc:
            return f"Не удалось найти элемент через UI Automation или OCR. Проверьте Tesseract и его языки. Детали: {exc}"
        if not hit:
            suffix=f" Ошибка UI Automation: {uia_error}" if uia_error else ""
            return f"Не нашёл на активном окне элемент «{target}». Ничего не нажимал.{suffix}"
        x,y,label=hit
        import pyautogui
        pyautogui.click(x,y)
        method=f"OCR по видимому тексту «{label}» в точке {x},{y}"
    time.sleep(0.7)
    after=_screen_fingerprint()
    if before and after and before != after:
        return f"Нажатие выполнено ({method}). Экран изменился — действие, вероятно, сработало. Проверьте результат."
    return f"Нажатие отправлено ({method}), но изменение экрана не подтверждено. Проверьте активное окно."


def verify_visible_text(expected: str) -> str:
    if not expected.strip(): return "Укажите текст для проверки."
    try:
        _, items=_controls()
        target=_norm(expected)
        for item in items:
            if target in _norm(item['name']):
                return f"Проверка пройдена: найден элемент «{item['name']}» в активном окне."
    except Exception:
        pass
    try:
        hit=_find_ocr(expected)
        if hit:
            return f"Проверка пройдена: на экране найден текст «{hit[2]}»."
    except Exception as exc:
        return f"Не удалось выполнить проверку через OCR: {exc}"
    return f"Проверка не пройдена: текст «{expected}» не найден в активном окне."
