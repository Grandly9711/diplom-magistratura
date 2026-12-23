#!/usr/bin/env python3
"""Local operator registry for the NeGNU HTTPS panel. Only the host owner can provision accounts."""
import argparse
from contextlib import closing
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
PRIVATE = ROOT / "private"
DB = PRIVATE / "operators.sqlite3"
ROLES = ("admin", "operator", "auditor")
NAME = re.compile(r"[a-z][a-z0-9_.-]{1,47}")
ACTIONS = {
    "admin": {"a","b","down","restore","sample","scan","edit","sign","replay","policy","pause","audit","export"},
    "operator": {"a","b","down","restore","sample","scan","edit","sign","replay"},
    "auditor": {"audit","export"},
    "probe": {"sample"},
}


def derive(password, salt):
    """Use a unique salt per password and a fixed, memory-hard scrypt profile."""
    return hashlib.scrypt(password.encode(), salt=salt, n=131072, r=8, p=1, maxmem=192*1024*1024, dklen=32)


def connect():
    return sqlite3.connect(f"file:{DB}?mode=rw", uri=True, timeout=5)


def initialize(name):
    """Bootstrap an account without a usable password. Never recreate a lost file."""
    if not NAME.fullmatch(name) or name=='probe' or (PRIVATE/'probe.token').exists():
        raise ValueError('Проверьте логин и отсутствие старых данных')
    if DB.exists():
        raise ValueError('Реестр уже существует')
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("""CREATE TABLE accounts (
            name TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('admin','operator','auditor')),
            salt BLOB, secret BLOB, enabled INTEGER NOT NULL DEFAULT 1, version INTEGER NOT NULL DEFAULT 1,
            failures INTEGER NOT NULL DEFAULT 0, retry_after INTEGER NOT NULL DEFAULT 0)""")
        db.execute("INSERT INTO accounts(name,role) VALUES(?,'admin')",(name,))
    with (PRIVATE/'probe.token').open('x') as token:
        token.write(secrets.token_hex(32))


def authenticate(name,password):
    """Check the local credential, throttle repeated failures and return a revocable identity."""
    now=int(time.time())
    with closing(connect()) as db, db:
        row=db.execute("SELECT role,salt,secret,enabled,version,failures,retry_after FROM accounts WHERE name=?",(name,)).fetchone()
        if row and row[6]>now:
            return None
        candidate=derive(password, row[1] if row and row[1] else bytes(16))
        if not row or not row[2] or not row[3] or not hmac.compare_digest(candidate,row[2]):
            if row:
                db.execute("UPDATE accounts SET failures=?,retry_after=? WHERE name=? AND version=?",
                           ((row[5]+1)%5, now+60 if row[5]>=4 else 0, name,row[4]))
            return None
        if not db.execute("UPDATE accounts SET failures=0,retry_after=0 WHERE name=? AND version=? AND enabled=1",
                          (name,row[4])).rowcount:
            return None
        return dict(name=name,role=row[0],version=row[4])


def current(identity):
    with closing(connect()) as db:
        return bool(db.execute("SELECT 1 FROM accounts WHERE name=? AND role=? AND version=? AND enabled=1",
                               (identity['name'],identity['role'],identity['version'])).fetchone())


def audit_admin(action,name,role,trace,phase):
    """Use a single trace for the request and completion, without credential material."""
    event=dict(Kind='action_requested' if phase=='requested' else 'panel_event', Subject='lab/panel/access',
               Payload=dict(case='account_'+action,operator='os:'+str(os.getuid()),account=name,
                            role=role,trace=trace,event_id=secrets.token_hex(16),phase=phase,title='Управление доступом · '+action))
    with tempfile.NamedTemporaryFile(mode='w',dir=PRIVATE) as f:
        json.dump(event,f)
        f.flush()
        try:
            subprocess.run([ROOT/'tools/negnu','audit-append',PRIVATE/'audit-panel.url',f.name],
                           check=True,stdout=subprocess.DEVNULL,timeout=12)
        except (OSError,subprocess.SubprocessError):
            if action!='disable' and phase=='requested':
                raise
            # A DB outage must never prevent emergency revocation or hide a committed change.
            outbox=PRIVATE/'pending-audit'
            outbox.mkdir(exist_ok=True,mode=0o700)
            os.fsync(f.fileno())
            os.link(f.name,outbox/f"{time.time_ns()}-{trace}-{phase}.json")


def change(action,name,role=None,password=None):
    if not NAME.fullmatch(name) or name=='probe':
        raise ValueError("Логин от 2 до 48 символов, латиница в нижнем регистре")
    if action in ('add','role') and role not in ROLES:
        raise ValueError("Нет такой роли")
    if action in ('add','passwd'):
        if not password or not 15<=len(password)<=128:
            raise ValueError("Длина пароля от 15 до 128 символов")
        salt=secrets.token_bytes(16)
        secret=derive(password,salt)
    if action!='disable':
        subprocess.run([ROOT/'anchor.py','check'],check=True,stdout=subprocess.DEVNULL,timeout=90)
    trace=secrets.token_hex(16)
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        previous=db.execute("SELECT role FROM accounts WHERE name=?",(name,)).fetchone()
        if (action=='add') == bool(previous):
            raise ValueError('Проверьте логин и действие')
        role=role or previous[0]
        audit_admin(action,name,role,trace,'requested')
        if action=='add':
            db.execute("INSERT INTO accounts(name,role,salt,secret) VALUES(?,?,?,?)",(name,role,salt,secret))
        elif action=='passwd':
            db.execute("UPDATE accounts SET salt=?,secret=?,failures=0,retry_after=0,version=version+1 WHERE name=?",
                       (salt,secret,name))
        elif action=='role':
            db.execute("UPDATE accounts SET role=?,version=version+1 WHERE name=?",(role,name))
        elif action in ('enable','disable'):
            db.execute("UPDATE accounts SET enabled=?,version=version+1 WHERE name=?",(action=='enable',name))
        else:
            raise ValueError("Неизвестная операция")
        if not db.execute("SELECT 1 FROM accounts WHERE role='admin' AND enabled=1").fetchone():
            raise ValueError("Требуется хотя бы один администратор")
    audit_admin(action,name,role,trace,'completed')


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    cmd=parser.add_subparsers(dest="action",required=True)
    for action in ("init","list","add","passwd","role","enable","disable"):
        sub=cmd.add_parser(action)
        if action!="list":
            sub.add_argument("name")
        if action in ("add","role"):
            sub.add_argument("role",choices=ROLES)
    args=parser.parse_args()
    if args.action=="init":
        initialize(args.name)
    elif args.action=="list":
        with closing(connect()) as db:
            for name,role,enabled,ready in db.execute("SELECT name,role,enabled,secret IS NOT NULL FROM accounts ORDER BY name"):
                print(name,role,("активна" if ready else "нужен пароль") if enabled else "отключена")
    else:
        password=None
        if args.action in ("add","passwd"):
            if not os.isatty(0):
                raise ValueError("Задайте пароль в интерактивном терминале")
            password=getpass.getpass("Пароль (15–128 символов): ")
            if password!=getpass.getpass("Повторите пароль: "):
                raise ValueError("Пароли различаются")
        change(args.action,args.name,getattr(args,"role",None),password)
        print("Сохранено",args.name)


if __name__=="__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc))
