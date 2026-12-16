import pickle,re,collections,json
base,ins=pickle.load(open('ins.pkl','rb'))
SZ={'byte':1,'word':2,'dword':4,'qword':8,'xmmword':16}
ripld=re.compile(r'^(\w+), qword ptr \[rip ([+-]) (0x[0-9a-f]+)\]$')
copyf={int(k,16):v[0] for k,v in json.load(open('copy_main.json'))['fields'].items()}
COPYM=('movups','movaps','movsd','movq','movdqu','movdqa','lea')
def harvest(P):
    acc=collections.defaultdict(collections.Counter)
    for k,(a,s,m,o) in enumerate(ins):
        if m!='mov': continue
        mm=ripld.match(o)
        if not mm: continue
        reg=mm.group(1); t=a+s+(int(mm.group(3),16)*(1 if mm.group(2)=='+' else -1))
        if t!=P: continue
        for j in range(k+1,min(k+40,len(ins))):
            a2,s2,m2,o2=ins[j]
            for mr in re.finditer(r'(byte|word|dword|qword|xmmword) ptr \['+reg+r'(?: \+ (\w+)(?:\*(\d))?)?(?: ([+-]) (0x[0-9a-f]+|\d+))?\]',o2):
                d=mr.group(5); d=int(d,0) if d else 0
                if mr.group(4)=='-': d=-d
                idx=mr.group(2) is not None
                if m2 in COPYM: continue
                if m2=='mov' and SZ[mr.group(1)]==8: continue
                acc[d][(SZ[mr.group(1)],idx,m2)]+=1
            dst=o2.split(',')[0].strip()
            if m2 in ('call','ret','jmp') or (dst==reg and not o2.startswith(('byte','word','dword','qword'))): break
    return acc
res={}
for P in json.load(open('ptrcand.json'))[:3]:
    acc=harvest(P)
    ag=dis=0
    for d,c in acc.items():
        nonidx=[w for (w,idx,m) in c if not idx]
        if d in copyf and nonidx and copyf[d]<=4:
            if max(nonidx)==copyf[d] or copyf[d] in nonidx: ag+=1
            else: dis+=1
    print(hex(P),'offsets',len(acc),'agree with copy fn',ag,'disagree',dis)
    res[hex(P)]={hex(d):[[w,i,m,n] for (w,i,m),n in c.items()] for d,c in acc.items()}
json.dump(res,open('ptracc.json','w'))
