"""Harvest character-record field widths from code that indexes records by i*0xBD8 from the save base.
Per function, linear register tracking: C = constant (rip-relative lea), R = i*0xBD8, CR = const + i*0xBD8."""
import pickle,bisect,re,json,collections,sys
base,ins=pickle.load(open('ins.pkl','rb'))
f=pickle.load(open('funcs.pkl','rb')); starts=sorted(s for s,e in f)
fn=lambda a: starts[bisect.bisect_right(starts,a)-1]
SAVE=0x1808A38E0; REC0=0x64; STRIDE=0xBD8
SZ={'byte':1,'word':2,'dword':4,'qword':8}
R64={}
for r in 'abcd': R64.update({f'e{r}x':f'r{r}x',f'{r}l':f'r{r}x',f'{r}x':f'r{r}x'})
for r in ('si','di','bp'): R64.update({'e'+r:'r'+r,r+'l':'r'+r,r:'r'+r})
for i in range(8,16): R64.update({f'r{i}d':f'r{i}',f'r{i}w':f'r{i}',f'r{i}b':f'r{i}'})
n=lambda r:R64.get(r,r)
hits=collections.defaultdict(collections.Counter); where=collections.defaultdict(set)
cur=None; V={}
VOL={'rax','rcx','rdx','r8','r9','r10','r11'}
memre=re.compile(r'(byte|word|dword|qword) ptr \[([^\]]+)\]')
for a,s,m,o in ins:
    f0=fn(a)
    if f0!=cur: cur=f0; V={}
    mm=memre.search(o)
    if mm and m in('mov','movzx','movsx','movsxd','cmp','add','sub','inc','dec','or','and','test','xor','bt','bts','btr'):
        w=SZ[mm.group(1)]; parts=[p.strip() for p in re.split(r'\s*([+-])\s*',mm.group(2))]
        regs=[]; disp=0; sign=1
        for p in parts:
            if p in '+-': sign=1 if p=='+' else -1; continue
            if re.match(r'^(0x[0-9a-f]+|\d+)$',p): disp+=sign*int(p,0)
            else: regs.append(p)
        kinds=[V.get(r.split('*')[0]) for r in regs]
        if any(k and k[0] in('R','CR') for k in kinds) and not any('*' in r and not r.endswith('*1') for r in regs):
            c=sum(k[1] for k in kinds if k and k[0] in('C','CR'))
            if any(k and k[0] in('C','CR') for k in kinds):
                off=c+disp-SAVE
                if REC0<=off<REC0+STRIDE: hits[off-REC0][w]+=1; where[off-REC0].add(hex(a))
    ops=[x.strip() for x in o.split(',')]
    dst=n(ops[0]) if ops and re.match(r'^\w+$',ops[0]) else None
    if not dst: continue
    mr=re.search(r'\[rip ([+-]) (0x[0-9a-f]+)\]',o)
    if m=='lea' and mr: V[dst]=('C',a+s+(1 if mr.group(1)=='+' else -1)*int(mr.group(2),16)); continue
    if m=='imul' and o.endswith(', 0xbd8'): V[dst]=('R',0); continue
    if m=='mov' and len(ops)==2 and re.match(r'^\w+$',ops[1]) and n(ops[1]) in V: V[dst]=V[n(ops[1])]; continue
    if m=='add' and len(ops)==2 and re.match(r'^\w+$',ops[1]):
        x,y=V.get(dst),V.get(n(ops[1]))
        if x and y and {x[0],y[0]}=={'C','R'}: V[dst]=('CR',(x[1] if x[0]=='C' else y[1])); continue
    if m=='lea':
        ml=re.match(r'^\w+, \[(\w+) \+ (\w+)(?: \+ (0x[0-9a-f]+))?\]$',o)
        if ml and ml.group(1) in V and ml.group(2) in V:
            x,y=V[ml.group(1)],V[ml.group(2)]
            if {x[0],y[0]}=={'C','R'}: V[dst]=('CR',(x[1] if x[0]=='C' else y[1])+int(ml.group(3) or '0',16)); continue
        ml=re.match(r'^\w+, \[(\w+) \+ (0x[0-9a-f]+)\]$',o)
        if ml and ml.group(1) in V and V[ml.group(1)][0] in('C','CR'):
            V[dst]=(V[ml.group(1)][0],V[ml.group(1)][1]+int(ml.group(2),16)); continue
    if m not in('cmp','test','push','bt'): V.pop(dst,None)
    if m=='call':
        for r in VOL: V.pop(r,None)
out={hex(d):dict(c) for d,c in sorted(hits.items())}
json.dump(out,open('recidx.json','w'),indent=0)
print(len(out))
