"""Recover member widths from a compiler-generated, field-by-field struct copy."""
import pickle,bisect,re,json,sys
base,ins=pickle.load(open('ins.pkl','rb'))
addrs=[a for a,_,_,_ in ins]
F0=int(sys.argv[1],16); F1=int(sys.argv[2],16); DST=sys.argv[3]  # dst base reg
i0=bisect.bisect_left(addrs,F0); i1=bisect.bisect_left(addrs,F1)
body=ins[i0:i1]
SZ={'byte':1,'word':2,'dword':4,'qword':8,'xmmword':16}
st=re.compile(r'^(byte|word|dword|qword|xmmword) ptr \[(\w+)(?: ([+-]) (0x[0-9a-f]+|\d+))?\], (\w+)$')
fields={}   # offset -> (width, kind)
def put(off,w,kind):
    fields.setdefault(off,(w,kind))
regs={}     # reg -> offset relative to DST base (pointer regs)
cnt={}      # counter regs -> int
memcpys=[]
loops=[]
def norm(r):
    m={'r8d':'r8','r9d':'r9','r10d':'r10','r11d':'r11','ecx':'rcx','eax':'rax','edx':'rdx'}
    return m.get(r,r)
k=0
while k<len(body):
    a,s,m,o=body[k]
    ops=[x.strip() for x in o.split(',')]
    if m=='lea':
        mm=re.match(r'(\w+), \[(\w+)(?: ([+-]) (0x[0-9a-f]+|\d+))?\]$',o)
        if mm:
            dst,b,sg,d=mm.groups(); d=int(d,0) if d else 0; d=-d if sg=='-' else d
            if b==DST: regs[dst]=d
            elif b in regs and b==dst: regs[dst]=regs[b]+d
            elif dst in regs: regs.pop(dst)
    elif m=='mov' and len(ops)==2 and re.match(r'^(0x[0-9a-f]+|\d+)$',ops[1]):
        cnt[norm(ops[0])]=int(ops[1],0)
    elif m=='mov' and len(ops)==2 and norm(ops[1]) in cnt and 'ptr' not in o:
        cnt[norm(ops[0])]=cnt[norm(ops[1])]
    elif m=='call':
        # memcpy(rcx=dst, rdx=src, r8=size)
        if 'rcx' in regs and 'r8' in cnt: memcpys.append((regs['rcx'],cnt['r8']))
    # loop detection: look ahead for a backward jne to an address <= current, starting here
    mst=st.match(o) if m.startswith('mov') else None
    if mst:
        w=SZ[mst.group(1)]; b=mst.group(2); d=mst.group(4); d=int(d,0) if d else 0
        if mst.group(3)=='-': d=-d
        if b==DST: put(d,w,m)
    # loops
    if m=='jne':
        t=int(o,16)
        if t<a:
            j0=bisect.bisect_left(addrs,t)-i0
            loop=body[j0:k+1]
            # counter reg = 'sub X, 1' in loop
            creg=None
            for _,_,mm2,oo in loop:
                if mm2=='sub' and oo.endswith(', 1'): creg=norm(oo.split(',')[0])
            n=cnt.get(creg)
            start=regs.get('rcx')
            # rcx at loop start: undo increments that we applied while scanning the body
            shift=0; stores=[]
            for _,_,mm2,oo in loop:
                l2=re.match(r'rcx, \[rcx ([+-]) (0x[0-9a-f]+|\d+)\]$',oo)
                if mm2=='lea' and l2:
                    v=int(l2.group(2),0); shift+= v if l2.group(1)=='+' else -v
                ms=st.match(oo) if mm2.startswith('mov') else None
                if ms and ms.group(2)=='rcx':
                    d=ms.group(4); d=int(d,0) if d else 0
                    if ms.group(3)=='-': d=-d
                    stores.append((shift+d,SZ[ms.group(1)],mm2))
            if start is not None and n:
                s0=start-shift
                for it in range(n):
                    for d,w,mk in stores: put(s0+it*shift+d,w,mk+'@loop')
                regs['rcx']=s0+n*shift
                loops.append((s0,shift,n))
    k+=1
out={'fields':{hex(k):v for k,v in sorted(fields.items())},'memcpy':[(hex(a),hex(n)) for a,n in memcpys],'loops':[(hex(a),b,c) for a,b,c in loops]}
json.dump(out,open(sys.argv[4],'w'),indent=0)
print('fields',len(fields),'memcpy',len(memcpys),out['memcpy'][:20])
