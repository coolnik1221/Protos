"""Merge code evidence into exact field entries (graces_f)."""
import os as _os
ROOT=_os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)),'..','..'))   # repository root
import os
import pickle,re,json,collections
base,ins=pickle.load(open('ins.pkl','rb'))
N=0x13500
copyj=json.load(open('copy_main.json')); fl=json.load(open('flow.json')); ch=json.load(open('chara.json'))
T={1:'u8',2:'u16',4:'u32'}
field={}   # byte -> (start,w,src)
def put(o,w,src,force=False):
    if o<0 or o+w>N: return
    if not force and any(b in field for b in range(o,o+w)): return
    if force:
        for b in range(o,o+w):
            if b in field:
                s0,w0,_=field[b]
                for bb in range(s0,s0+w0): field.pop(bb,None)
    for b in range(o,o+w): field[b]=(o,w,src)
def majority(lst,minc=2,share=0.75):
    c=collections.Counter()
    for w,m,n in lst:
        if w in (1,2,4): c[w]+=n
    if not c: return None
    w,n=c.most_common(1)[0]
    tot=sum(c.values())
    return w if n>=minc and n/tot>=share else None
# 1. arrays: element layouts folded from indexed accessors (arrdump.py), one layout per element
ARR=[(0x76dc,4,202,{0:2,2:1,3:1}),
     (0x7a04,26,202,{0:2,2:2,4:2,6:2,8:1,9:1,0xa:2,**{k:1 for k in range(0xc,0x14)},0x14:2,0x16:2,0x18:2}),
     (0x8e88,22,202,{0:2,2:2,4:2,6:2,8:2,**{k:1 for k in range(0xa,0x12)},0x12:2,0x14:2}),
     (0x9fe4,8,202,{0:2,**{k:1 for k in range(2,8)}})]
arrinfo=[(hex(lo),st,n,sorted((hex(k),w) for k,w in lay.items())) for lo,st,n,lay in ARR]
for lo,st,n,lay in ARR:
    for e in range(n):
        for k,w in lay.items(): put(lo+e*st+k,w,'array-accessor')
# 1b. per-character title list: 190 (0xBE) x {u32 progress, u16 title id, u8, u8} at rec+0xB0
#     count from the title loops in GameNative 0x18023DB80 (mov ecx/r12d, 0xBE)
# (data pattern: ids run 1,2,3.. in every record of the PS3 save; PC sample rec 7 agrees)
for r in range(10):
    for e in range(0xBE):
        o=0x64+r*0xbd8+0xb0+e*8
        put(o,4,'title-list'); put(o+4,2,'title-list'); put(o+6,1,'title-list'); put(o+7,1,'title-list')
COPYFN=[(0x180098000,0x1800a1000),(0x1800ac000,0x1800ae000)]
narrow=collections.defaultdict(set)
narrowc=collections.defaultdict(collections.Counter)
WD={'byte':1,'word':2,'dword':4}
for a,s_,m,o in ins:
    if any(lo<=a<hi for lo,hi in COPYFN) or m.startswith(('lea','movup','movap','movsd')): continue
    for mm in re.finditer(r'(byte|word|dword) ptr \[[a-z]\w* \+ (0x[0-9a-f]+)\]',o):
        d=int(mm.group(2),16)
        if 0x7600<=d<N: narrow[d].add(WD[mm.group(1)]); narrowc[d][WD[mm.group(1)]]+=1
# 1c. other indexed arrays: base from the save-pointer dataflow (flow X), stride from the
# index scale seen at that displacement; an array runs until the next array base.
scale=collections.defaultdict(collections.Counter)
for a,s_,m,o in ins:
    for mm in re.finditer(r'(byte|word|dword) ptr \[\w+ \+ \w+\*(\d) \+ (0x[0-9a-f]+)\]',o):
        scale[int(mm.group(3),16)][int(mm.group(2))]+=1
xs={}
for k,v in fl['X'].items():
    d=int(k,16); w=majority(v,minc=1,share=1.0)
    if w and d>=0xa600 and scale.get(d): xs[d]=(w,scale[d].most_common(1)[0][0])
groups=[]
for d in sorted(xs):
    w,st=xs[d]
    if groups and d<groups[-1]['base']+groups[-1]['stride'] and st==groups[-1]['stride']:
        groups[-1]['lay'][d-groups[-1]['base']]=w
    else:
        groups.append({'base':d,'stride':st,'lay':{0:w}})
bounds=sorted(set(int(k,16) for k in fl['X'])|set(d for d in scale if 0xa600<=d<0x13500)|set(xs))
for i,g in enumerate(groups):
    nxt=[b for b in bounds if b>=g['base']+g['stride'] and b-g['base'] not in g['lay']]
    end=nxt[0] if nxt else g['base']+g['stride']
    end=min(end,g['base']+0x400)
    if any(k+w>g['stride'] for k,w in g['lay'].items()): continue
    if len(g['lay'])==1:
        w0=g['lay'][0]
        for k2,(cw,_) in sorted((int(k,16),v) for k,v in copyj['fields'].items()):
            if g['base']<k2<end and cw!=w0 and cw in (1,2,4): end=k2; break
    for d2 in range(g['base']+g['stride'],end):
        ws=narrow.get(d2)
        if not ws: continue
        rel=(d2-g['base'])%g['stride']
        lw=g['lay'].get(rel)
        bad=[w for w in ws if w!=lw and narrowc[d2][w]>=3]
        if (lw is None and any(narrowc[d2][w]>=3 for w in ws)) or (lw is not None and bad):
            end=d2-rel; break
    n=max(1,(end-g['base'])//g['stride'])
    g['count']=n
    for e in range(n):
        for k,w in g['lay'].items(): put(g['base']+e*g['stride']+k,w,'save-array')
arrinfo+= [(hex(g['base']),g['stride'],g.get('count'),sorted((hex(k),w) for k,w in g['lay'].items())) for g in groups]
# 2. scalar members of the top-level copy (outside loop-copied arrays): exact
loopr=[(int(a,16),int(a,16)+st*n) for a,st,n in copyj['loops']]
for k,(w,m) in copyj['fields'].items():
    o=int(k,16)
    if w==4 and o>=0x7600 and not any(lo<=o<hi for lo,hi in loopr):
        nw=[narrow.get(o+k,set()) for k in range(4)]
        if 4 in nw[0] or not any(x & {1,2} for x in nw): continue
        for h in (0,2):
            if 2 in nw[h]: put(o+h,2,'copy-split')
            elif 1 in nw[h] or 1 in nw[h+1]: put(o+h,1,'copy-split'); put(o+h+1,1,'copy-split')
            else: put(o+h,2,'copy-split')
for k,(w,m) in copyj['fields'].items():
    o=int(k,16)
    if w in (1,2,4) and not any(lo<=o<hi for lo,hi in loopr): put(o,w,'copy-member')
for k,(w,m) in copyj['fields'].items():
    if w==1: put(int(k,16),1,'copy-byte')
# 3. character record fields (chara methods), replicated x10
for k,v in ch.items():
    w=majority(v,minc=2,share=0.8)
    if w:
        for r in range(10): put(0x64+r*0xbd8+int(k,16),w,'chara-method')
# 4. flow accesses through the save pointer
for k,v in fl['S'].items():
    o=int(k,16)
    if o<0x60: continue
    w=majority(v,minc=1,share=1.0)
    if w: put(o,w,'save-ptr-access')
for k,v in fl['X'].items():
    o=int(k,16)
    w=majority(v,minc=1,share=1.0)
    if w and o>=0x60: put(o,w,'save-ptr-indexed')
# 5. gaps: plain [reg+disp] accesses outside the copy routines, one consistent width, >=2 hits
rawc=collections.defaultdict(collections.Counter)
for a,s_,m,o in ins:
    if any(lo<=a<hi for lo,hi in COPYFN) or m.startswith(('lea','movup','movap','movsd')): continue
    for mm in re.finditer(r'(byte|word|dword) ptr \[[a-z]\w* \+ (0x[0-9a-f]+)\]',o):
        d=int(mm.group(2),16)
        if 0x7600<=d<N: rawc[d][WD[mm.group(1)]]+=1
for d,c in sorted(rawc.items()):
    if len(c)==1:
        (w,n),=c.items()
        if n>=2: put(d,w,'raw-access')
# known header fields (from listParam / disasm): 0x18 u32 scenario
put(0x18,4,'listParam',force=True); put(0x10500,4,'to10 cmp',force=True)
ents=[]; seen=set()
for b,(o,w,src) in sorted(field.items()):
    if o in seen: continue
    seen.add(o); ents.append({"offset":hex(o),"type":T[w],"conf":1.0,"src":src})
json.dump({"size":N,"default":"u32","meta":{"note":"exact fields from GameNative.dll","arrays":arrinfo},"entries":ents},open(os.path.join(ROOT,'maps','graces_f','')+'code_fields.json','w'),indent=0)
print('entries',len(ents)); print(arrinfo)
print(collections.Counter(e['src'] for e in ents))
