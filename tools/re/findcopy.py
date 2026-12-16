import pickle,bisect,re,collections
base,ins=pickle.load(open('ins.pkl','rb'))
funcs=pickle.load(open('funcs.pkl','rb'))
addrs=[a for a,_,_,_ in ins]
ld=re.compile(r'^(\w+), (byte|word|dword) ptr \[(\w+)(?: \+ (0x[0-9a-f]+|\d+))?\]$')
stp=re.compile(r'^(byte|word|dword) ptr \[(\w+)(?: \+ (0x[0-9a-f]+|\d+))?\], (\w+)$')
res=[]
for f0,f1 in funcs:
    if f1-f0<300: continue
    i0=bisect.bisect_left(addrs,f0); i1=bisect.bisect_left(addrs,f1)
    pairs=0; maxd=0; base_pair=collections.Counter()
    for k in range(i0,i1-1):
        a,s,m,o=ins[k]; a2,s2,m2,o2=ins[k+1]
        if m in ('movzx','mov'):
            l=ld.match(o); 
            if not l: continue
            for j in (k+1,k+2):
                if j>=i1: break
                sm=stp.match(ins[j][3])
                if ins[j][2]=='mov' and sm and sm.group(1)==l.group(2) and (sm.group(3) or '0')==(l.group(4) or '0') and sm.group(2)!=l.group(3):
                    pairs+=1; d=int(sm.group(3) or '0',0); maxd=max(maxd,d); base_pair[(l.group(3),sm.group(2))]+=1; break
    if pairs>=30: res.append((pairs,maxd,hex(f0),hex(f1),base_pair.most_common(1)))
res.sort(key=lambda r:-r[0])
for r in res[:40]: print(r)
