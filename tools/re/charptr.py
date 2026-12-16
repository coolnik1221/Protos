"""Harvest char-record field widths through the runtime character table (entries at 0x180758728, stride 0x68,
qword record pointer at entry+8). Functions that receive a table entry in an argument register are followed
(call targets, iterated to a fixed point); jump-table blocks restart from the entry state.
Linear per-function register tracking: T = regs holding a table-entry address, P = regs holding a record pointer.
v3 (12-16): function starts = .pdata entries without chained unwind info (funcs_prim.pkl) + call targets;
image-base relative table address (lea r,[base+rva]); entry pointers stored into struct fields (offset >= 0x100,
e.g. battle actor +0xD778) or globals are followed when loaded again; jump-table cases start from the dispatch state;
every field read with one width only is pinned, so the data-weighted record vote cannot change it."""
import os as _os
ROOT=_os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)),'..','..'))   # repository root
import os
import pickle,bisect,re,json,collections,sys
base,ins=pickle.load(open('ins.pkl','rb'))
f=pickle.load(open('funcs_prim.pkl','rb'))   # .pdata entries without chained unwind info (chained entries are chunks of a parent function)
_ct={int(o,16) for a,s_,m,o in ins if m=='call' and re.match(r'^0x[0-9a-f]+$',o)}
starts=sorted({s for s,e in f}|_ct)   # direct call targets are function starts too
fn=lambda a: starts[bisect.bisect_right(starts,a)-1]
TAB=0x180758728; STR=0x68; NREC=10   # entry base; qword record pointer at entry+8
SZ={'byte':1,'word':2,'dword':4,'qword':8}
R64={}
for r in 'abcd': R64.update({f'e{r}x':f'r{r}x',f'{r}l':f'r{r}x',f'{r}x':f'r{r}x'})
for r in ('si','di','bp'): R64.update({'e'+r:'r'+r,r+'l':'r'+r})
for i in range(8,16): R64.update({f'r{i}d':f'r{i}',f'r{i}w':f'r{i}',f'r{i}b':f'r{i}'})
n=lambda r:R64.get(r,r)
WR=collections.Counter()   # (func, reg) -> number of writes
_cur=None
for a,s_,m,o in ins:
    _o=[x.strip() for x in o.split(',',1)]
    if _o and re.match(r'^\w+$',_o[0]) and m not in ('cmp','test','push','call','jmp','ret') and not m.startswith('j'):
        WR[(fn(a),n(_o[0]))]+=1
    if m=='pop' and _o: WR[(fn(a),n(_o[0]))]+=0
CS={'rbx','rbp','rsi','rdi','r12','r13','r14','r15'}
def harvest(ENTRY,HOLD=frozenset(),GHOLD=frozenset(),STAB=None):
    """HOLD: struct-field offsets (>=0x40) that code stores a table-entry pointer into; GHOLD: globals that hold one.
    A qword load from such a slot yields a table entry again (field-sensitive propagation)."""
    hits=collections.defaultdict(collections.Counter); NEW=collections.defaultdict(set)
    NH=collections.Counter(); NG=set(); TD=collections.Counter(); PD=collections.Counter()
    STAB=STAB or ({},{})
    cur=None; T=set(); P=set(); T8=set()
    last=None
    for a,s,m,o in ins:
        if last:
            if last[1] in T: TD[last]+=1
            if last[1] in P: PD[last]+=1
            last=None
        f0=fn(a)
        if f0!=cur:
            cur=f0; T=set(); P=set(); T8=set(); DISP=None
            for r in ENTRY.get(f0,()): T.add(r)
        if m=='jmp' and not re.match(r'^0x[0-9a-f]+$',o):
            DISP=(set(T),set(P))                                   # jump-table dispatch: every case starts from this state
            continue
        if DISP and (m=='ret' or (m=='jmp' and re.match(r'^0x[0-9a-f]+$',o))):
            T,P=set(DISP[0]),set(DISP[1]); T8=set()
            continue
        if m in ('ret',):
            keepT={r for r in T if r in CS and STAB[0].get((f0,r))}; keepP={r for r in P if r in CS and STAB[1].get((f0,r))}
            T=set(ENTRY.get(f0,()))|keepT; P=keepP; T8=set()          # next block starts from the entry state; callee-saved regs whose only defs are entry/record defs keep their state
        if m in ('call','jmp') and re.match(r'^0x[0-9a-f]+$',o):
            for r in ('rcx','rdx','r8','r9'):
                if r in T: NEW[int(o,16)].add(r)
        ops=[x.strip() for x in o.split(',',1)]
        dst=n(ops[0]) if ops and re.match(r'^\w+$',ops[0]) else None
        if dst and m not in ('cmp','test','push','call','jmp','ret') and not m.startswith('j'): last=(f0,dst)
        mm=re.search(r'\[rip ([+-]) (0x[0-9a-f]+)\]',o)
        tgt=a+s+(1 if mm.group(1)=='+' else -1)*int(mm.group(2),16) if mm else None
        # entry pointer stored into a struct field / global
        ms=re.match(r'^qword ptr \[(\w+) \+ (0x[0-9a-f]+)\], (\w+)$',o)
        if m=='mov' and ms and n(ms.group(3)) in T and ms.group(1) not in ('rsp','rbp','rip') and int(ms.group(2),16)>=0x100:
            NH[int(ms.group(2),16)]+=1
        mg=re.match(r'^qword ptr \[rip [+-] 0x[0-9a-f]+\], (\w+)$',o)
        if m=='mov' and mg and n(mg.group(1)) in T and tgt is not None: NG.add(tgt)
        # record field access via P
        for mem in re.finditer(r'(byte|word|dword|qword) ptr \[(\w+) \+ (0x[0-9a-f]+)\]',o):
            w,r,d=mem.group(1),mem.group(2),int(mem.group(3),16)
            if r in P and d<0xbd8 and m in('mov','movzx','movsx','movsxd','cmp','add','sub','inc','dec','or','and','test'):
                hits[d][SZ[w]]+=1
        if dst:
            if m=='lea' and tgt is not None and TAB<=tgt<TAB+STR*NREC and (tgt-TAB)%STR==0: T.add(dst); P.discard(dst); T8.discard(dst); continue
            if m=='lea' and tgt is not None and TAB<=tgt<TAB+STR*NREC and (tgt-TAB)%STR==8: T8.add(dst); P.discard(dst); T.discard(dst); continue
            mb=re.match(r'^\w+, \[(\w+) \+ (0x[0-9a-f]+)\]$',o)   # image-base relative: lea r, [base + table_rva(-stride)], then add r, index*stride
            if m=='lea' and mb and 0x180000000+int(mb.group(2),16) in range(TAB-STR,TAB+STR*NREC) and (0x180000000+int(mb.group(2),16)-TAB)%STR==0 and mb.group(1) not in('rsp','rbp'):
                T.add(dst); P.discard(dst); T8.discard(dst); continue
            m8=re.match(r'^\w+, qword ptr \[(\w+)\]$',o)
            if m=='mov' and m8 and m8.group(1) in T8: P.add(dst); T.discard(dst); T8.discard(dst); continue
            if m=='add' and dst in T8 and re.match(r'^\w+, \w+$',o): continue
            if m=='add' and len(ops)==2 and re.match(r'^\w+$',ops[1]) and n(ops[1]) in T8: T8.add(dst); continue
            if m=='mov' and tgt is not None and TAB<=tgt<TAB+STR*NREC and (tgt-TAB)%STR==8 and 'qword' in o: P.add(dst); T.discard(dst); continue
            ml=re.match(r'^\w+, qword ptr \[(\w+) \+ (0x[0-9a-f]+)\]$',o)
            if m=='mov' and ml and ml.group(1) not in ('rsp','rbp','rip') and int(ml.group(2),16) in HOLD: T.add(dst); P.discard(dst); T8.discard(dst); continue
            if m=='mov' and tgt is not None and tgt in GHOLD and 'qword' in o: T.add(dst); P.discard(dst); T8.discard(dst); continue
            mq=re.match(r'^\w+, qword ptr \[(\w+) \+ 8\]$',o)
            if m=='mov' and mq and mq.group(1) in T: P.add(dst); T.discard(dst); continue
            if m=='add' and dst in T and re.match(r'^\w+, \w+$',o): continue
            if m in('lea','add') and len(ops)==2 and re.match(r'^\w+$',ops[1]) and n(ops[1]) in T and m=='add': T.add(dst); continue
            mr=re.match(r'^\w+, (\w+)$',o)
            if m=='mov' and mr and n(mr.group(1)) in P: P.add(dst); T.discard(dst); continue
            if m=='mov' and mr and n(mr.group(1)) in T: T.add(dst); P.discard(dst); continue
            if m not in('cmp','test','push'): T.discard(dst); P.discard(dst); T8.discard(dst)
        if m=='call': T-= {'rax','rcx','rdx','r8','r9','r10','r11'}; P-={'rax','rcx','rdx','r8','r9','r10','r11'}; T8-={'rax','rcx','rdx','r8','r9','r10','r11'}
    stT={k:True for k,c in TD.items() if c==WR[k] and k[1] in CS}; stP={k:True for k,c in PD.items() if c==WR[k] and k[1] in CS}
    return hits,NEW,NH,NG,(stT,stP)
ENTRY={}; HOLD=frozenset(); GHOLD=frozenset(); STAB=({},{})
for it in range(10):
    hits,NEW,NH,NG,st=harvest(ENTRY,HOLD,GHOLD,STAB)
    same_st=(set(st[0]),set(st[1]))==(set(STAB[0]),set(STAB[1])); STAB=st
    nn={k:set(v) for k,v in NEW.items()}; nh=frozenset(NH); ng=frozenset(NG)
    print('pass',it,'entry funcs',len(nn),'fields',len(hits),'holder fields',sorted(map(hex,nh)),'holder globals',len(ng))
    if nn==ENTRY and nh==HOLD and ng==GHOLD and same_st: break
    ENTRY,HOLD,GHOLD=nn,nh,ng
out={hex(d):dict(c) for d,c in sorted(hits.items())}
json.dump(out,open('charptr.json','w'),indent=0)
print(len(out)); print({k:v for k,v in list(out.items())})

# ---- decide fields: only where the map disagrees in a way that cannot be right ----
sys.path.insert(0,ROOT)
from protos import core
from protos.fieldmap import WIDTH
REC0,RSTR,RN=0x64,0xBD8,10
import os; _p=os.path.join(ROOT,'maps','graces_f','')+'record_ptr_fields.json'
os.path.exists(_p) and os.remove(_p)
fm=core.load_map(core.map_dir('graces_f'))
t=fm.types_per_byte()
dom={d:int(max(c,key=lambda k:(c[k],int(k)))) for d,c in hits.items()}
pure={d:w for d,w in dom.items() if len(hits[d])==1}   # one width only
out=[]
for d,w in sorted(pure.items()):
    o=REC0+d; typ,st=t[o]; mw=WIDTH[typ]
    why=None
    if typ=='str': continue                                          # text field: any read width is fine
    if st==o and mw==w: why='confirmed (pinned against data-weighted voting)'
    elif st==o and mw<w: why='map narrower than code read'           # e.g. u16+u8+u8 under a u32 read
    elif mw>w and st<=o and any((st-REC0)<=d2<(st-REC0)+mw and d2!=d for d2 in pure if pure[d2]==w):
        why='code reads several fields inside one map field'
    elif st!=o and mw>w and (o-st)%w==0 and mw%w==0:
        why='code read starts inside a map field'
    if why:
        pieces=[(o,w)]
        if why=='code read starts inside a map field' or why=='code reads several fields inside one map field':
            pieces=[(st+i,w) for i in range(0,mw,w)] if mw%w==0 and (o-st)%w==0 else [(o,w)]
        for po,pw in pieces:
            for k in range(RN):
                out.append({'offset':hex(po+k*RSTR),'type':{1:'u8',2:'u16',4:'u32',8:'u64'}[pw],'conf':1.0,'src':'record-ptr: '+why})
        print(hex(d),w,typ,hex(st-REC0),why)
json.dump({'size':79104,'default':'u32','meta':{'source':'tools/re/charptr.py: accesses through the runtime character table at 0x180758728 (stride 0x68, record pointer at +8), followed into callees','record':[REC0,RSTR,RN]},'entries':out},
          open(os.path.join(ROOT,'maps','graces_f','')+'record_ptr_fields.json','w'),indent=0)
print(len(out),'entries')
