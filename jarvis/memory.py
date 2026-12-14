import sqlite3, os, json
from pathlib import Path
from datetime import datetime

class Memory:
    def __init__(self, path=None):
        path = Path(path or Path(os.getenv('LOCALAPPDATA', str(Path.home()))) / 'JARVIS' / 'memory.sqlite3')
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute('PRAGMA secure_delete=ON')
        self.db.execute('CREATE TABLE IF NOT EXISTS items (kind TEXT, name TEXT, value TEXT, PRIMARY KEY(kind,name))')
        self.db.execute('CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, time TEXT, command TEXT, result TEXT)')
        self.db.commit()
    def put(self, kind, name, value):
        if kind not in ('preference','skill','schedule','verified_plan') or not name.strip() or not value.strip():
            raise ValueError('Некорректная запись')
        self.db.execute('INSERT OR REPLACE INTO items VALUES (?,?,?)',(kind,name.strip(),value.strip()))
        self.db.commit()
    def get(self, kind, name):
        row=self.db.execute('SELECT value FROM items WHERE kind=? AND name=?',(kind,name)).fetchone()
        return row[0] if row else None
    def delete(self, kind, name):
        self.db.execute('DELETE FROM items WHERE kind=? AND name=?',(kind,name)); self.db.commit()
    def items(self):
        return self.db.execute('SELECT kind,name,value FROM items ORDER BY kind,name').fetchall()
    def record(self, command, result='Получена команда'):
        cur=self.db.execute('INSERT INTO history(time,command,result) VALUES (?,?,?)',(datetime.now().isoformat(timespec='seconds'),command,result)); self.db.commit(); return cur.lastrowid
    def finish(self, ident, result):
        self.db.execute('UPDATE history SET result=? WHERE id=?',(result,ident)); self.db.commit()
    def history(self):
        return self.db.execute('SELECT id,time,command,result FROM history ORDER BY id DESC LIMIT 200').fetchall()
    def clear_history(self):
        self.db.execute('DELETE FROM history'); self.db.commit()
    def due(self, now):
        from .adaptive import next_due
        return [(n,v) for k,n,v in self.items() if k=='schedule' and next_due(v,now)[0]]
