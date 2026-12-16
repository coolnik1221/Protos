import pickle,re,collections,json
base,ins=pickle.load(open('ins.pkl','rb'))
SZ={'byte':1,'word':2,'dword':4,'qword':8,'xmmword':16}
ripld=re.compile(r'^(\w+), qword ptr \[rip ([+-]) (0x[0-9a-f]+)\]$')
# 1) find candidate pointer globals: loads followed by large-disp access
cand=collections.Counter()
for k,(a,s,m,o) in enumerate(ins):
    if m!='mov': continue
    mm=ripld.match(o)
    if not mm: continue
    reg=mm.group(1); t=a+s+(int(mm.group(3),16)*(1 if mm.group(2)=='+' else -1))
    for j in range(k+1,min(k+6,len(ins))):
        o2=ins[j][3]
        m2=re.search(r'ptr \['+reg+r' \+ (0x[0-9a-f]+)\]',o2)
        if m2 and 0x7000<=int(m2.group(1),16)<0x13500: cand[t]+=1; break
print([(hex(t),c) for t,c in cand.most_common(8)])
json.dump([t for t,c in cand.most_common(8)],open('ptrcand.json','w'))
