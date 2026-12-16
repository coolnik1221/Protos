import pickle,re,collections,json
base,ins=pickle.load(open('ins.pkl','rb'))
N=0x13500
SZ={'byte':1,'word':2,'dword':4,'qword':8}
pat=re.compile(r'(byte|word|dword|qword) ptr \[(r\w+|e\w+)(?: \+ (r\w+)(?:\*\d)?)? \+ (0x[0-9a-f]+)\]')
GOOD={'movzx','movsx','cmp','add','sub','inc','dec','and','or','xor','test','imul','mul','bt','bts','btr','movsxd','shl','shr','sar','neg','not','idiv','div','cvtsi2ss','cvtsi2sd','movss','comiss','ucomiss','addss','subss','mulss','divss','maxss','minss'}
acc=collections.defaultdict(collections.Counter)
for a,s,m,o in ins:
    if m.startswith(('movup','movap','movdq','movsd','movq','lea','rep','movs','vmov')): 
        if m!='movss' and m!='movsx' and m!='movsxd': continue
    for mm in pat.finditer(o):
        d=int(mm.group(4),16)
        if d>=N: continue
        sz=SZ[mm.group(1)]
        idx=mm.group(3) is not None
        if m in GOOD or (m=='mov' and sz in (1,2,4)):
            q='f' if m.endswith('ss') else ''
            acc[d][(sz,q,idx)]+=1
json.dump({k:[[s,q,i,c] for (s,q,i),c in v.items()] for k,v in acc.items()},open('acc2.json','w'))
print(len(acc))
