import pickle,re,collections,json,bisect
base,ins=pickle.load(open('ins.pkl','rb'))
funcs=pickle.load(open('funcs.pkl','rb'))
addrs=[a for a,_,_,_ in ins]
P=0x180617c38; CB=0x64; CS=0xbd8; N=0x13500
SZ={'byte':1,'word':2,'dword':4,'qword':8,'xmmword':16}
COPYM=('movups','movaps','movsd','movq','movdqu','movdqa','lea','rep')
R32={'eax':'rax','ebx':'rbx','ecx':'rcx','edx':'rdx','esi':'rsi','edi':'rdi','ebp':'rbp','esp':'rsp'}
for i in range(8,16): R32[f'r{i}d']=f'r{i}'
def nr(r): return R32.get(r,r)
memre=re.compile(r'(byte|word|dword|qword|xmmword) ptr \[(\w+)(?: \+ ([a-z]\w*)(?:\*(\d))?)?(?: ([+-]) (0x[0-9a-f]+|\d+))?\]')
ripq=re.compile(r'^(\w+), qword ptr \[rip ([+-]) (0x[0-9a-f]+)\]$')
leare=re.compile(r'^(\w+), \[(\w+)(?: \+ ([a-z]\w*)(?:\*(\d))?)?(?: ([+-]) (0x[0-9a-f]+|\d+))?\]$')
S_acc=collections.defaultdict(collections.Counter)   # struct offset
C_acc=collections.defaultdict(collections.Counter)   # char rel offset
X_acc=collections.defaultdict(collections.Counter)   # indexed (array) accesses
callee_args=collections.defaultdict(dict)
def run(f0,f1,init):
    i0=bisect.bisect_left(addrs,f0); i1=bisect.bisect_left(addrs,f1)
    t=dict(init)
    for k in range(i0,i1):
        a,s,m,o=ins[k]
        ops=[x.strip() for x in o.split(',')]
        # memory accesses
        if m not in COPYM:
            for mr in memre.finditer(o):
                b,ix,sc,sg,d=mr.group(2),mr.group(3),mr.group(4),mr.group(5),mr.group(6)
                d=int(d,0) if d else 0
                if sg=='-': d=-d
                w=SZ[mr.group(1)]
                if m=='mov' and w==8: continue
                tb=t.get(b); ti=t.get(ix) if ix else None
                if tb and tb[0]=='S' and ti and ti[0]=='IDX':
                    C_acc[tb[1]+d-CB][(w,m)]+=1
                elif tb and tb[0]=='S' and not ix:
                    if 0<=tb[1]+d<N: S_acc[tb[1]+d][(w,m)]+=1
                elif tb and tb[0]=='S' and ix:
                    if 0<=tb[1]+d<N: X_acc[tb[1]+d][(w,m)]+=1
                elif ti and ti[0]=='S' and not sc:
                    if 0<=ti[1]+d<N: X_acc[ti[1]+d][(w,m)]+=1
                elif tb and tb[0]=='C' and not ix:
                    C_acc[tb[1]+d][(w,m)]+=1
        dst=nr(ops[0]) if ops else None
        newtag=None; handled=False
        if m=='mov' and len(ops)==2:
            mm=ripq.match(o)
            if mm:
                tt=a+s+(int(mm.group(3),16)*(1 if mm.group(2)=='+' else -1))
                if tt==P: newtag=('S',0)
                else: t.pop(dst,None)
                handled=True
            elif 'ptr' not in o and nr(ops[1]) in t:
                newtag=t[nr(ops[1])]; handled=True
        elif m=='lea':
            mm=leare.match(o)
            if mm:
                d0,b,ix,sc,sg,d=mm.groups(); d=int(d,0) if d else 0
                if sg=='-': d=-d
                tb=t.get(b); ti=t.get(ix) if ix else None
                if tb and tb[0]=='S' and ti and ti[0]=='IDX': newtag=('C',tb[1]+d-CB)
                elif tb and tb[0]=='S' and not ix: newtag=('S',tb[1]+d)
                elif tb and tb[0]=='C' and not ix: newtag=('C',tb[1]+d)
                elif ti and ti[0]=='IDX' and tb and tb[0]=='S': newtag=('C',tb[1]+d-CB)
            handled=True
        elif m=='imul' and len(ops)==3 and ops[2]==hex(CS):
            newtag=('IDX',0); handled=True
        elif m=='add' and len(ops)==2 and dst in t:
            src=nr(ops[1])
            if re.match(r'^-?(0x[0-9a-f]+|\d+)$',ops[1]):
                v=int(ops[1],0); tg=t[dst]
                if tg[0] in ('S','C'): newtag=(tg[0],tg[1]+v)
            elif src in t and t[src][0]=='IDX' and t[dst][0]=='S':
                newtag=('C',t[dst][1]-CB)
            handled=True
        elif m=='add' and len(ops)==2 and nr(ops[1]) in t and t[nr(ops[1])][0]=='S' and dst not in t:
            pass
        if m=='call':
            if ops[0].startswith('0x'):
                ca=int(ops[0],16)
                args={r:t[r] for r in ('rcx','rdx','r8','r9') if r in t and t[r][0] in ('S','C')}
                if args: callee_args[ca].update(args)
            for r in ('rax','rcx','rdx','r8','r9','r10','r11'): t.pop(r,None)
            continue
        if newtag is not None: t[dst]=newtag
        elif dst in t and not o.startswith(('byte','word','dword','qword','xmmword')) and m not in ('cmp','test','push','bt'):
            t.pop(dst,None)
for f0,f1 in funcs: run(f0,f1,{})
fmap={f0:f1 for f0,f1 in funcs}
for it in range(3):
    pending=dict(callee_args); callee_args.clear(); n=0
    for ca,args in pending.items():
        if ca in fmap: run(ca,fmap[ca],args); n+=1
    print('pass',it,'callees',n,'S',len(S_acc),'C',len(C_acc))
json.dump({'S':{hex(k):[[w,m,c] for (w,m),c in v.items()] for k,v in sorted(S_acc.items())},
           'X':{hex(k):[[w,m,c] for (w,m),c in v.items()] for k,v in sorted(X_acc.items())},
           'C':{hex(k):[[w,m,c] for (w,m),c in v.items()] for k,v in sorted(C_acc.items()) if 0<=k<CS}},open('flow.json','w'))
copyf={int(k,16):v[0] for k,v in json.load(open('copy_main.json'))['fields'].items()}
ag=dis=0;bad=[]
for d,c in S_acc.items():
    ws={w for (w,mm) in c}
    if d in copyf and copyf[d]<=4:
        if copyf[d] in ws: ag+=1
        else: dis+=1; bad.append((hex(d),copyf[d],dict(c)))
print('S agree',ag,'disagree',dis,bad[:8])
