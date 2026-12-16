import pickle,re,collections,json,sys
base,ins=pickle.load(open('ins.pkl','rb'))
G=0x1802bebed+0x5e4cf3; N=0x13500
print('global',hex(G))
SZ={'byte':1,'word':2,'dword':4,'qword':8,'xmmword':16,'ymmword':32}
rip=re.compile(r'(byte|word|dword|qword|xmmword) ptr \[rip ([+-]) (0x[0-9a-f]+)\]')
ripany=re.compile(r'\[rip ([+-]) (0x[0-9a-f]+)\]')
memreg=re.compile(r'(byte|word|dword|qword|xmmword) ptr \[(r\w+)(?: \+ (0x[0-9a-f]+|\d+))?\]')
acc=collections.defaultdict(collections.Counter)   # offset -> Counter(size,mnemonic-class)
refs=0
for k,(a,s,m,o) in enumerate(ins):
    nxt=a+s
    mm=rip.search(o)
    if mm:
        t=nxt+(int(mm.group(3),16)*(1 if mm.group(2)=='+' else -1))
        if G<=t<G+N:
            acc[t-G][(SZ[mm.group(1)],m)]+=1; refs+=1
        continue
    if m=='lea':
        m2=ripany.search(o)
        if not m2: continue
        t=nxt+(int(m2.group(2),16)*(1 if m2.group(1)=='+' else -1))
        if not (G<=t<G+N): continue
        reg=o.split(',')[0].strip(); off0=t-G
        # follow up to 40 instructions while reg unchanged
        for j in range(k+1,min(k+40,len(ins))):
            a2,s2,m2n,o2=ins[j]
            for mr in memreg.finditer(o2):
                if mr.group(2)==reg:
                    d=mr.group(3); d=int(d,0) if d else 0
                    if 0<=off0+d<N: acc[off0+d][(SZ[mr.group(1)],m2n)]+=1; refs+=1
            dst=o2.split(',')[0].strip()
            if dst==reg and m2n not in ('cmp','test') or m2n in ('call','ret','jmp'):
                break
print('refs',refs,'offsets',len(acc))
out={hex(k):[[s,m,c] for (s,m),c in v.items()] for k,v in sorted(acc.items())}
json.dump(out,open('access.json','w'))
