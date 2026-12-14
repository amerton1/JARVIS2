from PySide6.QtWidgets import QDialog,QVBoxLayout,QPlainTextEdit,QPushButton,QInputDialog,QMessageBox
from datetime import datetime

class MemoryDialog(QDialog):
    def __init__(self, memory, parent=None):
        super().__init__(parent); self.m=memory; self.setWindowTitle('Память JARVIS'); self.resize(720,500)
        layout=QVBoxLayout(self); self.view=QPlainTextEdit(); self.view.setReadOnly(True); layout.addWidget(self.view)
        for title,fn in [('Добавить / изменить',self.edit),('Удалить запись',self.remove),('Очистить историю',self.clear),('Обновить',self.refresh)]:
            b=QPushButton(title); b.clicked.connect(fn); layout.addWidget(b)
        self.refresh()
    def refresh(self):
        self.view.setPlainText('\n'.join(f'{k} | {n}: {v}' for k,n,v in self.m.items())+'\n\nИстория (последние 200):\n'+'\n'.join(map(str,self.m.history())))
    def key(self):
        k,ok=QInputDialog.getItem(self,'Тип','Тип записи',['preference','skill','schedule','verified_plan'],0,False)
        if not ok:return None
        n,ok=QInputDialog.getText(self,'Имя','Имя записи / сценария')
        return (k,n.strip()) if ok and n.strip() else None
    def edit(self):
        key=self.key()
        if not key:return
        hint={'verified_plan':'JSON проверенного плана','preference':'Значение','skill':'Задача для ИИ-планировщика','schedule':'Дата и время YYYY-MM-DD HH:MM (или |daily / |weekly); имя = сценарий'}[key[0]]
        v,ok=QInputDialog.getMultiLineText(self,'Значение',hint,self.m.get(*key) or '')
        if ok:
            try:
                if key[0]=='schedule':
                    d=datetime.fromisoformat(v.partition("|")[0])
                    if v.partition('|')[2] not in ('','daily','weekly'):raise ValueError('Период: daily или weekly')
                    if d.tzinfo:raise ValueError('Используйте местное время без часового пояса')
                    if not self.m.get('skill',key[1]):raise ValueError('Сначала создайте сценарий с таким именем')
                self.m.put(*key,v); self.refresh()
            except Exception as e: QMessageBox.warning(self,'Ошибка',str(e))
    def remove(self):
        key=self.key()
        if key and QMessageBox.question(self,'Удаление','Удалить запись?')==QMessageBox.Yes:self.m.delete(*key); self.refresh()
    def clear(self):
        if QMessageBox.question(self,'История','Очистить всю историю?')==QMessageBox.Yes:self.m.clear_history(); self.refresh()
