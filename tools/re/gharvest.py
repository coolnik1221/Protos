import pickle,re,collections,json,bisect
base,ins=pickle.load(open('ins.pkl','rb'))
funcs=pickle.load(open('funcs.pkl','rb')); fstarts=[f[0] for f in funcs]
G=0x1808a38e0; N=0x13500
SZ={'byte':1,'word':2,'dword':4,'qword':8,'xmmword':16}
COPYM=('movups','movaps','movsd','movq','movdqu','movdqa','lea','movsb','movsq','rep')
leag=re.compile(r'^(\w+), \[rip ([+-]) (0x[0-9a-f]+)\]$')
mem=re.compile(r'(byte|word|dword|qword|xmmword) ptr \[(\w+)(?: \+ (\w+)(?:\*(\d))?)?(?: ([+-]) (0x[0-9a-f]+|\d+))?\]')
acc=collections.defaultdict(collections.Counter)
greg={}; cur_f=None
def fn(a):
    i=bisect.bisect_right(fstarts,a)-1; return i
for k,(a,s,m,o) in enumerate(ins):
    f=fn(a)
    if f!=cur_f: greg={}; cur_f=f
    if m=='lea':
        mm=leag.match(o)
        if mm:
            t=a+s+(int(mm.group(3),16)*(1 if mm.group(2)=='+' else -1))
            if G<=t<G+N: greg[mm.group(1)]=t-G; continue
    for mr in mem.finditer(o):
        b,ix,sc,sg,d=mr.group(2),mr.group(3),mr.group(4),mr.group(5),mr.group(6)
        d=int(d,0) if d else 0
        if sg=='-': d=-d
        hit=None
        if b in greg: hit=(greg[b]+d, ix is not None)
        elif ix in greg and sc is None: hit=(greg[ix]+d, True)
        if hit and 0<=hit[0]<N and m not in COPYM and not (m=='mov' and SZ[mr.group(1)]==8):
            acc[hit[0]][(SZ[mr.group(1)],hit[1],m)]+=1
    if m=='call': 
        for r in ('rax','rcx','rdx','r8','r9','r10','r11'): greg.pop(r,None)
    dst=o.split(',')[0].strip()
    if dst in greg and not dst.startswith(('byte','word','dword','qword')) and m not in ('cmp','test','lea'):
        greg.pop(dst,None)
print('offsets',len(acc), 'refs',sum(sum(c.values()) for c in acc.values()))
json.dump({hex(d):[[w,i,m,n] for (w,i,m),n in c.items()] for d,c in sorted(acc.items())},open('gacc.json','w'))
# validate against copy fn
copyf={int(k,16):v[0] for k,v in json.load(open('copy_main.json'))['fields'].items()}
ag=dis=0;bad=[]
for d,c in acc.items():
    ws={w for (w,i,mm) in c if not i}
    if d in copyf and copyf[d]<=4 and ws:
        if copyf[d] in ws: ag+=1
        else: dis+=1; bad.append((hex(d),copyf[d],ws))
print('agree',ag,'disagree',dis,bad[:10])
ch=collections.Counter()
for d,c in acc.items():
    if 0x64<=d<0x64+0xbd8 and any(i for (w,i,mm) in c): ch['char-indexed']+=1
print(ch)
