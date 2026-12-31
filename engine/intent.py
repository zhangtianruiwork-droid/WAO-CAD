"""Constrained on-device commands via intent.rt, with no network or model API."""
from pathlib import Path
import json
import os
import subprocess
import sys


def parse(text:str) -> dict:
    if not isinstance(text,str) or not text.strip() or len(text)>500 or any(ord(c)<32 for c in text):
        raise ValueError("请用一行输入指令，限 500 个字符。")
    root = Path(__file__).resolve().parent
    binary = root / ('intent.exe' if os.name=='nt' else 'intent')
    if sys.platform=='linux' and (root/'intent-native').exists():
        binary = root/'intent-native'
    p = subprocess.run([str(binary),text],timeout=5,capture_output=True,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode:
        raise ValueError(p.stderr.decode('utf-8',errors='replace').strip()[:240] or "无法解析指令。")
    return {'changes':json.loads(p.stdout),
            'engine':'rattle-native' if binary.name=='intent-native' else 'rustc-compat'}
