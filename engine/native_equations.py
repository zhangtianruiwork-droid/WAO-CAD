"""A bounded arithmetic evaluator for dimension references in cadmpeg designs.
Never evaluates CAD source as application code. Canonical units are mm and rad.
"""
import math
import re

_LENGTH=(1,0)
_ANGLE=(0,1)
_NONE=(0,0)
_UNITS={'mm':(1.,_LENGTH),'cm':(10.,_LENGTH),'m':(1000.,_LENGTH),'in':(25.4,_LENGTH),
        'rad':(1.,_ANGLE),'deg':(math.pi/180,_ANGLE)}
_TYPES={'length':_LENGTH,'angle':_ANGLE,'integer':_NONE}
_NUMBER=r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?'
_TOKEN=re.compile(rf'{_NUMBER}(?:\[[a-z]+\]|[a-z]+)?|\$[0-9]+|pi|[()+*/-]')
_LITERAL=re.compile(rf'([+-]?{_NUMBER})(?:\[([a-z]+)\]|([a-z]+))?')

def require(test,msg):
    if not test:raise ValueError(msg)

def number(x):
    require(type(x) in (int,float) and -100000<=x<=100000,'尺寸或坐标无效')
    return float(x)

def _expression(defn):
    expr=defn['value']
    content=expr['value']
    if expr['kind']=='neutral':
        require(not content.get('measures'),'不支持依赖实时测量的驱动量')
        text=content['text']
        refs=content['refs']
    elif expr['kind']=='source':
        require(content.get('dialect')=={'kind':'solid_works'} and not content.get('unplaced'),'方程含其他方言或未解析引用')
        parts=[]
        refs=[]
        require(len(content['tokens'])<=256,'方程超长')
        for t in content['tokens']:
            if t['kind']=='reference':
                parts.append('$'+str(len(refs)))
                refs.append(t['value'])
            else:
                require(t['kind']=='text' and '$' not in t['value'],'无法解析源方程')
                parts.append(t['value'])
        text=''.join(parts)
    else:raise ValueError('不支持的原生方程类型')
    require(len(text)<=2048 and len(refs)<=128,'方程或引用过多')
    ids=[]
    for r in refs:
        require(set(r)=={'target'} and r['target']['kind']=='parameter','方程依赖外部或未解析的参数')
        ids.append(r['target']['value'])
    return text.strip(),ids

def _literal(match):
    unit=match.group(2) or match.group(3)
    require(unit is None or unit in _UNITS,'不支持此方程单位')
    scale,dim=_UNITS.get(unit,(1.,_NONE))
    result=float(match.group(1))*scale
    require(math.isfinite(result),'驱动量字面数值超限')
    return result,dim

def _solve(text,inputs):
    """Pratt parser on a closed set of tokens. Track dimensions on every node."""
    tokens=[]
    pos=0
    while pos<len(text):
        if text[pos].isspace():
            pos+=1
            continue
        m=_TOKEN.match(text,pos)
        require(m and len(tokens)<256,'方程语法不支持或过长')
        tokens.append(m.group())
        pos=m.end()
    tokens.append('')
    powers={'+':1,'-':1,'*':2,'/':2}
    index=0
    used=set()
    def parse(level,depth):
        nonlocal index
        require(depth<32,'方程嵌套过深')
        t=tokens[index]
        index+=1
        if t in ('+','-'):
            n,unit=parse(3,depth+1)
            if t=='-':n=-n
        elif t=='(':
            n,unit=parse(0,depth+1)
            require(tokens[index]==')','方程缺少右括号')
            index+=1
        elif t.startswith('$'):
            i=int(t[1:])
            require(i<len(inputs),'方程引用越界')
            used.add(i)
            n,unit=inputs[i]
        elif t=='pi':
            n,unit=math.pi,_NONE
        else:
            m=_LITERAL.fullmatch(t)
            require(m,'方程缺少数值')
            n,unit=_literal(m)
        while powers.get(tokens[index],-1)>=level:
            op=tokens[index]
            index+=1
            rhs,d=parse(powers[op]+1,depth+1)
            if op in ('+','-'):
                require(d==unit,'方程加减的量纲不一致')
                n=n+rhs if op=='+' else n-rhs
            elif op=='*':
                n*=rhs
                unit=tuple(a+b for a,b in zip(unit,d))
            else:
                require(rhs!=0,'方程除数为零')
                n/=rhs
                unit=tuple(a-b for a,b in zip(unit,d))
        require(math.isfinite(n),'方程计算越界')
        return n,unit
    answer=parse(0,0)
    require(not tokens[index] and len(used)==len(inputs),'方程存在未解析片段或引用')
    return answer

def _dimension(param):
    t=param['kind']
    if t['kind']=='integer':return _NONE
    require(t['kind']=='quantity','驱动量必须是数量')
    q=t['value']
    require(not q.get('mass') and not q.get('time'),'驱动量含不支持的量纲')
    return q.get('length',0),q.get('angle',0)

class Parameters:
    def __init__(self,rows):
        self.rows=rows
        self.values={}
        self.equations=[]
        self.active=set()
        self.used=set()

    def resolve(self,key):
        self.used.add(key)
        if key in self.values:return self.values[key]
        require(key in self.rows,'缺少原生参数引用')
        require(key not in self.active and len(self.active)<32,'参数依赖循环或过深')
        self.active.add(key)
        try:
            p=self.rows[key]
            unit=_dimension(p)
            raw=p['value']
            require(raw['kind'] in ('number','integer'),'驱动量非数字')
            stored=number(raw['value'])
            val=stored
            defn=p['definition']
            if defn['kind']=='expression':
                text,refs=_expression(defn)
                # A literal's IR value is already converted to the model units.
                # A formula's cached result is never a substitute for evaluation.
                if not refs and (literal:=_LITERAL.fullmatch(text)):
                    _,dim=_literal(literal)
                    require(dim in (unit,_NONE),'驱动量字面单位不一致')
                else:
                    val,dim=_solve(text,[self.resolve(i) for i in refs])
                    require(dim==unit,'驱动方程结果的量纲不一致')
                    val=number(val)
                    self.equations.append(dict(id=key,name=p.get('name'),text=text,refs=refs,
                         value=val,stored=stored,changed=not math.isclose(val,stored,rel_tol=1e-9,abs_tol=1e-10),
                         unit={_LENGTH:'mm',_ANGLE:'rad',_NONE:'1'}.get(unit,str(unit))))
            else:require(defn['kind']=='driven','不支持参数程序或未定义驱动量')
            self.values[key]=(val,unit)
            return val,unit
        finally:self.active.remove(key)

    def scalar(self,v,kind='length'):
        if v['kind'] in ('parameter','negated'):
            key=v['value']
            n,dim=self.resolve(key)
            require(dim==_TYPES[kind],'引用参数量纲与特征不符')
            if v['kind']=='negated':n=-n
        elif v['kind'] in ('number','literal'):n=number(v['value'])
        else:raise ValueError('不支持该尺寸表达式')
        if kind=='integer':
            require(n.is_integer(),'阵列数量应为整数')
            return int(n)
        return n
