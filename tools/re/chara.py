import pickle,re,collections,json
base,ins=pickle.load(open('ins.pkl','rb'))
SZ={'byte':1,'word':2,'dword':4,'qword':8}
memre=re.compile(r'(byte|word|dword|qword) ptr \[([a-z]\w*)(?: ([+-]) (0x[0-9a-f]+|\d+))?\]')
ld8=re.compile(r'^(\w+), qword ptr \[(\w+) \+ 8\]$')
COPYM=('movups','movaps','movsd','movq','lea','movdqu')
acc=collections.defaultdict(collections.Counter)
for k,(a,s,m,o) in enumerate(ins):
    if not (0x1800f0000<=a<0x180100000): continue
    if m!='mov': continue
    mm=ld8.match(o)
    if not mm: continue
    r=mm.group(1)
    for j in range(k+1,min(k+25,len(ins))):
        a2,s2,m2,o2=ins[j]
        for mr in memre.finditer(o2):
            if mr.group(2)==r and m2 not in COPYM:
                d=int(mr.group(4),0) if mr.group(4) else 0
                if mr.group(3)=='-': continue
                w=SZ[mr.group(1)]
                if m2=='mov' and w==8: continue
                if d<0xbd8: acc[d][(w,m2)]+=1
        dst=o2.split(',')[0].strip()
        if dst==r or m2 in ('call','ret','jmp'): break
json.dump({hex(k):[[w,m,c] for (w,m),c in v.items()] for k,v in sorted(acc.items())},open('chara.json','w'))
print(len(acc))
for d in [0x20,0x24,0x28,0x38,0x40,0x60,0xa6,0xa8,0xaa]:
    print(hex(d),dict(acc.get(d,{})))
