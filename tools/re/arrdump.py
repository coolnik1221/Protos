import pickle,re,collections
base,ins=pickle.load(open('ins.pkl','rb'))
arrays=[(0x76dc,0x76dc+8*101),(0x7a04,0x7a04+52*101),(0x8e88,0x8e88+44*101),(0x9fe4,0x9fe4+16*101),(0xc1f0,0xc1f0+8*72)]
idx=collections.defaultdict(collections.Counter)
for a,s,m,o in ins:
    if m.startswith(('movup','movsd','lea','movap')): continue
    for mm in re.finditer(r'(byte|word|dword) ptr \[\w+ \+ \w+(?:\*\d)? \+ (0x[0-9a-f]+)\]',o):
        d=int(mm.group(2),16)
        for lo,hi in arrays:
            if lo<=d<hi: idx[lo][(d-lo,{'byte':1,'word':2,'dword':4}[mm.group(1)])]+=1
for lo,c in sorted(idx.items()):
    print(hex(lo), sorted((hex(k),w,n) for (k,w),n in c.items()))
