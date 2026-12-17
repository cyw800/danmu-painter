#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""弹幕绘画机器人 - 备份/回滚工具

用法（在 danmu_painter 项目目录下）:
  python tools/backup_restore.py backup            # 备份当前状态（自动带时间戳）
  python tools/backup_restore.py list              # 列出所有备份
  python tools/backup_restore.py restore           # 交互式回滚（先列出备份再选序号）
  python tools/backup_restore.py restore 3         # 直接回滚到第 3 个备份

安全设计:
  - 回滚前自动把当前状态再备份一份，防止回滚后悔
  - 自动保留最近 MAX_BACKUPS 份备份，旧的自动清理
  - 只备份项目代码/配置/素材，不碰 backups 目录本身和 __pycache__
"""
import argparse
import datetime
import os
import shutil
import sys
import zipfile

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKUP_DIR = os.path.join(PROJECT_DIR, "backups")
MAX_BACKUPS = 30  # 最多保留 30 份备份，超出自动清理最旧的

# 要备份的目录/文件（相对项目根）
INCLUDE = [
    "core", "serial_io", "web", "draw", "danmaku",
    "firmware", "static", "tools",
    "config.json", "start.bat", "README.md", "TEST_REPORT.md",
]
EXCLUDE_DIRS = {"__pycache__", "backups", "node_modules", ".git", "out"}
EXCLUDE_FILES = {"server.log", ".DS_Store"}


def timestamp():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def make_backup(name=None):
    """打包当前项目状态到 backups/backup_<ts>.zip，返回 zip 路径。"""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = name or timestamp()
    zip_path = os.path.join(BACKUP_DIR, f"backup_{ts}.zip")
    count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in INCLUDE:
            src = os.path.join(PROJECT_DIR, item)
            if not os.path.exists(src):
                print(f"  跳过(不存在): {item}")
                continue
            if os.path.isfile(src):
                zf.write(src, item)
                count += 1
            else:
                for root, dirs, files in os.walk(src):
                    dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
                    for f in files:
                        if f in EXCLUDE_FILES:
                            continue
                        full = os.path.join(root, f)
                        rel = os.path.relpath(full, PROJECT_DIR)
                        zf.write(full, rel)
                        count += 1
    size_kb = os.path.getsize(zip_path) / 1024
    print(f"✅ 备份完成: backup_{ts}.zip ({size_kb:.0f} KB, {count} 个文件)")
    # 清理旧备份，只保留最近 MAX_BACKUPS 份
    backups = sorted(b for b in os.listdir(BACKUP_DIR) if b.endswith(".zip"))
    while len(backups) > MAX_BACKUPS:
        old = os.path.join(BACKUP_DIR, backups.pop(0))
        os.remove(old)
        print(f"  清理旧备份: {os.path.basename(old)}")
    return zip_path


def list_backups():
    if not os.path.isdir(BACKUP_DIR):
        print("还没有任何备份。")
        return []
    backups = sorted(b for b in os.listdir(BACKUP_DIR) if b.endswith(".zip"))
    if not backups:
        print("还没有任何备份。")
        return []
    print(f"共 {len(backups)} 份备份：")
    for i, b in enumerate(backups, 1):
        size_kb = os.path.getsize(os.path.join(BACKUP_DIR, b)) / 1024
        mtime = datetime.datetime.fromtimestamp(
            os.path.getmtime(os.path.join(BACKUP_DIR, b))
        ).strftime("%Y-%m-%d %H:%M")
        print(f"  [{i}] {b}  ({size_kb:.0f} KB, {mtime})")
    return backups


def restore(index=None):
    backups = list_backups()
    if not backups:
        return False
    if index is None:
        try:
            raw = input("请输入要回滚到的备份序号 (1~%d): " % len(backups)).strip()
            index = int(raw)
        except (ValueError, EOFError):
            print("❌ 已取消。")
            return False
    try:
        chosen = backups[int(index) - 1]
    except (ValueError, IndexError):
        print(f"❌ 无效序号，请输入 1~{len(backups)}")
        return False

    # 回滚前先自动备份当前状态（防止后悔）
    print("\n⚠️ 回滚前先自动备份当前状态…")
    make_backup("pre_rollback_" + timestamp())

    print(f"\n⚠️  即将回滚到: {chosen}")
    print("    会覆盖: 代码 / 配置 config.json / 素材库")
    try:
        confirm = input("确认回滚? 输入 yes 继续: ").strip().lower()
    except EOFError:
        confirm = ""
    if confirm != "yes":
        print("已取消回滚，未做任何改动。")
        return False

    zip_path = os.path.join(BACKUP_DIR, chosen)
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.namelist():
            target = os.path.join(PROJECT_DIR, member)
            if member.endswith("/"):
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(member) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
    print(f"✅ 回滚完成: {chosen}")
    print("   请重启服务器使改动生效。")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="弹幕绘画机器人 备份/回滚工具")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("backup", help="备份当前状态")
    sub.add_parser("list", help="列出所有备份")
    r = sub.add_parser("restore", help="回滚到某个备份（不带序号则交互选择）")
    r.add_argument("index", nargs="?", help="备份序号（见 list）")
    args = parser.parse_args()

    if args.cmd == "backup":
        make_backup()
    elif args.cmd == "list":
        list_backups()
    elif args.cmd == "restore":
        restore(args.index)
    else:
        parser.print_help()
