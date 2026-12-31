"""A3 flange drawing and a 1:1 DXF of through-cut contours, in millimetres."""
from html import escape
from math import cos, pi, sin, sqrt, tau
from pathlib import Path


INK, BLUE, GRID, TEAL = '#162e43', '#16589a', '#98abbc', '#007874'
MATERIAL = {'steel': '45 钢', 'aluminum': '6061 铝', 'stainless': '304 不锈钢'}
CHAIN = '7 1.5 1 1.5'


def number(n):
    return f'{n:.6f}'.rstrip('0').rstrip('.') or '0'


def bolt_centres(s):
    for i in range(s['count']):
        a = tau * i / s['count']
        yield s['pcd'] / 2 * cos(a), s['pcd'] / 2 * sin(a)


class Sheet:
    def __init__(self):
        self.items = ['''<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm"
 viewBox="0 0 420 297" font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif"
 stroke-linecap="round" stroke-linejoin="round">
<title>凸台法兰 · A3 零件图 · 设计草案</title>
<desc>俯视图与通过中心轴和首个螺栓孔轴线的纵向全剖视图，尺寸单位毫米。</desc>
<style>@page{size:A3 landscape;margin:0}</style>
<defs>
 <pattern id="axis-cut-lines" patternUnits="userSpaceOnUse" width="2.6" height="2.6">
  <path d="M0 2.6 L2.6 0" fill="none" stroke="#58768d" stroke-width="0.23"/>
 </pattern>
</defs>
<rect width="420" height="297" fill="white"/>''']

    def path(self, d, colour=INK, width=.36, fill='none', dash=''):
        stroke = f'stroke-dasharray="{dash}"' if dash else ''
        self.items.append(f'<path d="{d}" stroke="{colour}" stroke-width="{width}" fill="{fill}" {stroke}/>')

    def line(self, x1, y1, x2, y2, colour=GRID, width=.23, dash=''):
        self.path(f'M{x1} {y1}L{x2} {y2}', colour, width, dash=dash)

    def rect(self, x, y, w, h, stroke=INK, fill='none', width=.3):
        self.items.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" stroke="{stroke}" fill="{fill}" stroke-width="{width}"/>')

    def circle(self, x, y, r, colour=INK, width=.52, dash=''):
        attr = f'stroke-dasharray="{dash}"' if dash else ''
        self.items.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="none" stroke="{colour}" stroke-width="{width}" {attr}/>')

    def text(self, x, y, value, size=3.6, colour=INK, anchor='start', weight=400, rotate=False):
        tr = f'transform="rotate(-90 {x} {y})"' if rotate else ''
        self.items.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{colour}" font-weight="{weight}" {tr}>{escape(str(value))}</text>')

    def arrow(self, x, y, dx, dy, colour=BLUE):
        d = max(1e-9, (dx*dx + dy*dy)**.5)
        u, v = dx/d, dy/d
        a, b = x - 3.1*u, y - 3.1*v
        self.path(f'M{x} {y} L{a-.5*v} {b+.5*u} L{a+.5*v} {b-.5*u} Z', colour, .12, colour)

    def hdim(self, x1, x2, source, y, label):
        q = 1 if y > source else -1
        for x in (x1, x2):
            self.line(x, source + q*.7, x, y + q*1.7, BLUE)
        self.line(x1, y, x2, y, BLUE, .26)
        self.arrow(x1, y, -1, 0)
        self.arrow(x2, y, 1, 0)
        size = min(3.9, (x2-x1-1)/(.61*len(label)))
        self.text((x1+x2)/2, y-1.5, label, size, BLUE, 'middle', 600)

    def vdim(self, x, y1, y2, label, side=0):
        self.line(x, y1, x, y2, BLUE, .26)
        gap = y2-y1
        # The first and second heights share one extension line. When the span
        # is short, move the label outside without occupying its neighbour.
        for y, sign in [(y1,-1), (y2,1)]:
            if gap<7 and side==sign:
                self.line(x,y,x,y+sign*4,BLUE,.26)
                self.arrow(x,y,0,-sign)
            else:
                self.arrow(x,y,0,sign)
        if gap < len(label)*2.2+1:
            sign = side or -1
            base = y1 if sign==-1 else y2
            self.line(x,base,x,base+sign*(14 if sign==1 else 6),BLUE,.26)
            if side:
                self.text(x,base+(-7.2 if sign==-1 else 18.5),label,3.3,BLUE,'middle',600)
            else:
                self.text(x-1.5,base-7,label,3.5,BLUE,'start',600,True)
        else:
            self.text(x-1.2,(y1+y2)/2,label,3.7,BLUE,'middle',600,True)

    def frame(self, x, y, val, position):
        # Datum references and the characteristic symbols are vector geometry.
        cells = [7, 17, 7, 7] if position else [7, 16, 7]
        h = 7
        self.rect(x, y, sum(cells), h, BLUE, 'white', .33)
        for i in range(1, len(cells)):
            xx = x + sum(cells[:i])
            self.line(xx, y, xx, y+h, BLUE, .3)
        cx, cy = x+3.5, y+3.5
        if position:
            self.circle(cx, cy, 1.68, BLUE, .3)
            self.line(cx-2.5, cy, cx+2.5, cy, BLUE, .3)
            self.line(cx, cy-2.5, cx, cy+2.5, BLUE, .3)
        else:
            self.line(cx-1.7, cy+2, cx+1.5, cy-2, BLUE, .32)
            self.arrow(cx+1.5, cy-2, 3.2, -4)
        self.text(x+7+cells[1]/2, y+4.85, ('Ø' if position else '')+number(val), 3.45, BLUE, 'middle')
        for i, letter in enumerate('AB' if position else 'B'):
            self.text(x+7+cells[1]+3.5+i*7, y+4.85, letter, 3.5, BLUE, 'middle', 600)

    def datum(self, x, y, name):
        if name=='B':
            self.path(f'M{x} {y-1.7} v3.4 l3.1 -1.7 Z', BLUE, .25, BLUE)
            self.line(x+3.1, y, x+7, y, BLUE, .3)
            x += 10.5
        else:
            self.path(f'M{x-1.7} {y} h3.4 l-1.7 3.1 Z', BLUE, .25, BLUE)
            self.line(x, y+3.1, x, y+6, BLUE, .3)
            y += 9.5
        self.rect(x-3.5, y-3.5, 7, 7, BLUE, 'white', .33)
        self.text(x, y+1.4, name, 3.9, BLUE, 'middle', 600)


def _top(d, s, k):
    cx, cy = 109, 134
    ro, rb, r, h, f = (s[n]*k/2 for n in ('outer','boss','pcd','hole','bore'))
    d.circle(cx,cy,ro)
    if s['fillet']:
        d.circle(cx,cy,ro-k*s['fillet'],INK,.28)
    d.circle(cx,cy,rb)
    d.circle(cx,cy,f)
    d.circle(cx,cy,r,BLUE,.24,CHAIN)
    for x,y in bolt_centres(s):
        xx,yy = cx+x*k, cy-y*k
        d.circle(xx,yy,h)
        u, v = (xx-cx)/r, (yy-cy)/r
        d.line(xx-(h+1.8)*u,yy-(h+1.8)*v,xx+(h+1.8)*u,yy+(h+1.8)*v,BLUE,.2)
    d.line(cx,cy-ro-5,cx,cy+ro+5,BLUE,.24,CHAIN)
    d.line(cx-ro-10,cy,cx+ro+10,cy,BLUE,.27,CHAIN)
    for sign in (-1,1):
        ax = cx+sign*(ro+8)
        d.line(ax,cy,ax,cy+8,INK,.45)
        d.arrow(ax,cy,0,-1,INK)
        d.line(ax+sign*3,cy,ax-sign*4,cy,INK,.6)
        d.text(ax,cy+13,'A',4.4,INK,'middle',600)
    # Target one hole. The array indicator + basic pitch diameter constrain the pattern.
    qx, qy = cx+r+h/sqrt(2),cy-h/sqrt(2)
    x, y = 195, 52
    d.path(f'M{qx} {qy}L{x} {y}H{x-45}',BLUE,.28)
    d.arrow(qx,qy,qx-x,qy-y)
    d.text(x-22.5,y-2,f"{s['count']} × Ø{number(s['hole'])}  通孔",3.8,BLUE,'middle',600)
    d.frame(x-45,y,s['position'],True)
    # Choose a point midway between bolt holes to avoid an ambiguous witness.
    a = min(((i+.5)*tau/s['count'] for i in range(s['count'])),key=lambda t:abs(t-2.38))
    if abs(sin(a)*cos(a)) < 1e-6:
        a = 2.38
    px,py = cx+r*cos(a),cy+r*sin(a)
    x, y = 51,218
    d.path(f'M{px} {py}L{x} {y}H19',BLUE,.27)
    d.arrow(px,py,px-x,py-y)
    d.rect(19,208,27,8,BLUE,'white',.28)
    d.text(32.5,213.6,'Ø'+number(s['pcd']),4,BLUE,'middle',600)
    d.text(19,225,'孔组分度圆',3.55,BLUE)
    d.text(109,225,'均布角',3.5,BLUE,'end')
    d.rect(112,219.4,29,8,BLUE,'white',.28)
    d.text(126.5,225,'360° / '+str(s['count']),3.65,BLUE,'middle',600)


def _section(d, s, k):
    cx = 310
    ro, rb, p, hole, b = (s[n]*k/2 for n in ('outer','boss','pcd','hole','bore'))
    fillet = s['fillet']*k
    t, h = s['thickness']*k, s['rise']*k
    top, bottom = 110-(h+t)/2, 110+(h+t)/2
    deck = top+h
    left, right = cx-ro, cx+ro
    for sign in (-1,1):
        ext, boss, bore = cx+sign*ro,cx+sign*rb,cx+sign*b
        tangent = ext-sign*fillet
        outline = f'M{bore} {bottom} V{top} H{boss} V{deck} H{tangent} '
        if fillet:
            sweep = 1 if sign==1 else 0
            arc = f'A{fillet} {fillet} 0 0 {sweep} '
            outline += f'{arc}{ext} {deck+fillet} V{bottom-fillet} {arc}{tangent} {bottom} Z'
        else:
            outline += f'V{bottom} Z'
        d.path(outline,INK,.52,'url(#axis-cut-lines)')
        if sign==1 or s['count']%2==0:
            a = cx+sign*p
            d.rect(a-hole,deck-.5,2*hole,t+1,'none','white')
            for x in (a-hole,a+hole):
                d.line(x,deck,x,bottom,INK,.52)
            d.line(a,deck-3.5,a,bottom+3.5,BLUE,.23,CHAIN)
    d.line(cx,top-6,cx,bottom+5.5,BLUE,.24,CHAIN)
    d.hdim(cx-rb,cx+rb,top,top-10,'Ø'+number(s['boss']))
    d.hdim(cx-b,cx+b,bottom,bottom+11,'Ø'+number(s['bore'])+' ±'+number(s['tol']))
    d.datum(cx+b,bottom+11,'B')
    d.hdim(left,right,bottom-fillet,bottom+27,'Ø'+number(s['outer']))
    # Independently dimension the two extrusions. A parenthesized height is derived.
    for x, y in ((cx+rb,top),(right-fillet,deck),(right-fillet,bottom)):
        d.line(x+.8,y,right+(12 if y==deck else 22),y,BLUE)
    d.vdim(right+10,top,deck,number(s['rise']),-1)
    d.vdim(right+10,deck,bottom,number(s['thickness']),1)
    d.vdim(right+20,top,bottom,'('+number(s['rise']+s['thickness'])+')')
    d.datum(right+5,bottom,'A')
    # Runout measured on the upper annulus relative to the bore axis.
    d.line(left-6,top,cx-rb-1,top,BLUE)
    d.line(left-4,top-8,left-4,top,BLUE,.28)
    d.arrow(left-4,top,0,1)
    d.frame(left-20,top-15,s['runout'],False)
    if fillet:
        q = fillet*(1-1/sqrt(2))
        d.path(f'M{left+q} {bottom-q}L{left-6} {bottom+6}H{left-23}',BLUE,.26)
        d.arrow(left+q,bottom-q,1,-1)
        radius='2×R'+number(s['fillet'])
        d.text(left-23,bottom+4.8,radius,min(3.55,27/len(radius)),BLUE,'start',600)


def _inspection(d,s):
    x1, x2, x3, x4 = 218,266,325,403
    d.rect(x1,193,x4-x1,11,'none','#eaf0f5')
    for x, title in zip((x1,x2,x3), ('检验项目','图样要求 · mm','基准或尺寸极限')):
        d.text(x+4,200.4,title,3.45,INK,'start',600)
    tol, b = s['tol'],s['bore']
    rows = [
        ('中心通孔', f'Ø{number(b)} ±{number(tol)}', f'{number(b-tol)}  –  {number(b+tol)} mm'),
        ('均布孔位置度', 'Ø'+number(s['position']),'安装底面 A  /  中心孔轴线 B'),
        ('凸台端面圆跳动', number(s['runout']), '中心孔轴线 B')]
    for row,values in enumerate(rows):
        y=204+11.5*row
        for x,value in zip((x1,x2,x3),values):
            d.text(x+4,y+7.1,value,3.45,BLUE if x==x2 else INK)
        d.line(x1,y+11.5,x4,y+11.5)


def _border(d,s,report,revision,scale):
    d.rect(10,8,400,281,INK,'none',.55)
    d.line(10,25,410,25,INK,.41)
    d.line(211,25,211,289,INK,.33)
    d.line(10,245,410,245,INK,.5)
    d.rect(16,13,1.35,7,'none',TEAL)
    d.text(21,18.8,'凸台法兰',5.85,INK,'start',700)
    d.text(53,18.3,'零件图    /    同轴支承组件',3.85,INK)
    d.text(303,18.2,'设计草案 · 待工程复核',3.8,TEAL,'start',600)
    d.text(403,18.2,'A3    /    01  —  01',3.7,INK,'end',600)
    for x,ix,title in [(17,'01','俯视图'),(218,'02','A–A   全剖视图')]:
        d.text(x,36.6,ix,4,TEAL,'start',700)
        d.text(x+9,36.6,title,4,INK,'start',600)
    d.text(17,253.5,'图样说明',4,TEAL,'start',600)
    notes=[
        '剖切面通过中心轴及首个均布孔轴线。奇数孔阵列只剖到一个孔。',
        '基准 A 为安装底面，基准 B 为中心孔轴线。孔组整体转角自由。',
        '方框内为理论正确尺寸，括号内为参考尺寸。未注公差及表面要求待定。',
        '公差为设计要求，实际合格性需检验。请勿直接用于投产。']
    for i,txt in enumerate(notes):
        d.text(17,261+i*7.6,str(i+1).zfill(2),3.45,TEAL)
        d.text(26,261+i*7.6,txt,3.45)
    for y in (260,275):
        d.line(211,y,410,y,INK,.27)
    for x in (277,353):
        d.line(x,245,x,289,INK,.27)
    volume=report['parts']['flange']['volume_mm3']
    status={'interference':'草案 · 装配干涉', 'review':'草案 · 规则提醒'}.get(report.get('status'),'草案')
    fields=[
        ('零件名称','凸台法兰'),('材料',MATERIAL[s['material']]),('比例',scale),
        ('零件代号','AX-01'),('模型体积',f'{volume:,.2f} mm³'),('长度单位','mm'),
        ('版本',str(revision)),('几何表示','B-Rep  /  名义几何'),('状态',status)]
    for i,(label,value) in enumerate(fields):
        x, y = (211,277,353)[i%3],(245,260,275)[i//3]
        d.text(x+4,y+9,label,3.3,TEAL)
        size = min(3.95, 56/max(1,len(value))) if i==6 else 3.95
        d.text(x+23,y+9.1,value,size,INK,'start',600)


def _dxf(s):
    """World coordinates centred on the spindle, one drawing unit equals 1 mm."""
    pairs = []
    def group(code, value):
        pairs.extend((str(code), str(value)))
    group(999, 'Flange nominal through contours only. No fillets, boss steps or tool compensation.')
    group(0,'SECTION'); group(2,'HEADER')
    group(9,'$ACADVER'); group(1,'AC1015')
    group(9,'$INSUNITS'); group(70,4)
    group(9,'$MEASUREMENT'); group(70,1)
    group(0,'ENDSEC'); group(0,'SECTION'); group(2,'ENTITIES')
    rings=[(0,0,s['outer']/2),(0,0,s['bore']/2)]
    rings.extend((x,y,s['hole']/2) for x,y in bolt_centres(s))
    for i,(x,y,r) in enumerate(rings):
        group(0,'CIRCLE'); group(5,format(256+i,'X'))
        group(100,'AcDbEntity'); group(8,'0'); group(100,'AcDbCircle')
        group(10,f'{x:.10f}'); group(20,f'{y:.10f}'); group(30,'0.0')
        group(40,f'{r:.10f}')
    group(0,'ENDSEC'); group(0,'EOF')
    return '\r\n'.join(pairs)+'\r\n'


def generate(spec:dict, report:dict, folder:Path, revision:str) -> None:
    """Write the drawing and nominal contour geometry for one validated part."""
    d = Sheet()
    a,b = next((a,b) for a,b in [(3,2),(5,4),(1,1),(4,5),(1,2)]
               if spec['outer']*a/b <= 144)
    _border(d,spec,report,revision,f'{a} : {b}')
    _top(d,spec,a/b)
    _section(d,spec,a/b)
    _inspection(d,spec)
    folder = Path(folder)
    (folder/'drawing.svg').write_text('\n'.join(d.items+['</svg>']),encoding='utf-8')
    (folder/'flange.dxf').write_bytes(_dxf(spec).encode('ascii'))
