"""Adapt mm inputs to the standalone .rt measurement program, with no rounding."""
import json
import math
import os
from decimal import Decimal
from pathlib import Path
import subprocess
import sys


def _decimal(x):
    if isinstance(x,bool) or not isinstance(x,(float,int)) or not math.isfinite(x):
        raise ValueError("测量值与公差必须是有限数值")
    return Decimal(str(x)).normalize()


def measure(spec:dict, dx:float, dy:float, reading_min:float, reading_max:float) -> dict:
    """Check one hole centre and a full-turn indicator range against the design."""
    vals = [_decimal(v) for v in (dx,dy,reading_min,reading_max,spec['position'],spec['runout'])]
    if vals[2]>vals[3]:
        raise ValueError("指示表最小读数不能高于最大读数")
    if vals[4]<0 or vals[5]<0:
        raise ValueError("公差不能为负")
    digits=max(0, *(-x.as_tuple().exponent for x in vals))
    if digits>18:
        raise ValueError("测量值超出支持的小数精度")
    scale=10**digits
    args=[int(v*scale) for v in vals]
    if max(map(abs,args))>10**18:
        raise ValueError("测量值超出十进制量程")
    binary=Path(__file__).resolve().with_name('metrology.exe' if os.name=='nt' else 'metrology')
    if sys.platform=='linux' and binary.with_name('metrology-native').exists():
        binary=binary.with_name('metrology-native')
    proc=subprocess.run([str(binary), *map(str,args),str(scale)], check=True,
                        capture_output=True,timeout=5,
                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return {**json.loads(proc.stdout),'engine':'rattle-native' if binary.name=='metrology-native' else 'rustc-compat'}
