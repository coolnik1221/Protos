"""Write funcs_prim.pkl: function starts from GameNative.dll .pdata, without entries that have chained unwind info
(UNW_FLAG_CHAININFO; those entries are chunks of a parent function, not function starts). Used by charptr.py.
Usage: python funcs_prim.py <path to GameNative.dll>   (needs: pip install pefile)"""
import sys, pickle, pefile
pe = pefile.PE(sys.argv[1], fast_load=True)
pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXCEPTION']])
ib = pe.OPTIONAL_HEADER.ImageBase
prim = []
for e in pe.DIRECTORY_ENTRY_EXCEPTION:
    ui = getattr(e, 'unwindinfo', None)
    if ui and ui.Flags & 4:
        continue
    prim.append((ib + e.struct.BeginAddress, ib + e.struct.EndAddress))
pickle.dump(sorted(prim), open('funcs_prim.pkl', 'wb'))
print(len(prim), 'function starts written to funcs_prim.pkl')
