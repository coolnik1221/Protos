"""Disassemble GameNative.dll .text into ins.pkl (run in tools/re). Usage: python dis.py <GameNative.dll>"""
import pefile,capstone,pickle,sys
G=sys.argv[1] if len(sys.argv)>1 else "GameNative.dll"   # <PC install>/Tales of Graces f Remastered_Data/Plugins/x86_64/GameNative.dll
pe=pefile.PE(G,fast_load=True)
base=pe.OPTIONAL_HEADER.ImageBase
for s in pe.sections: print(s.Name.rstrip(b'\0'),hex(s.VirtualAddress),hex(s.Misc_VirtualSize))
t=[s for s in pe.sections if s.Name.startswith(b'.text')][0]
code=t.get_data(); va=base+t.VirtualAddress
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64); md.detail=True; md.skipdata=True
ins=[]
for i in md.disasm(code,va):
    ins.append((i.address,i.size,i.mnemonic,i.op_str))
pickle.dump((base,ins),open('ins.pkl','wb'))
print(len(ins))
