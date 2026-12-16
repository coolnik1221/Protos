"""Struct arrays whose member widths are proven by code in GameNative.dll.

Writes maps/graces_f/struct_fields.json. core.load_map merges it after the
per-record regularize step, so these layouts win over inferred and voted widths.
Each member lists the code that proves its width.
"""
import json, os, sys

REC_BASE, REC_STRIDE, REC_COUNT = 0x64, 0xBD8, 10     # character records

STRUCTS = [
    {
        "name": "artes list (per character)",
        "base": 0x6F4, "stride": 12, "count": 64, "in_records": True,
        # 0x1800f6d20: builds pointers rec+0x6F4+12*i (i < number of artes)
        "members": [
            (0, "u8", "flags: 0x1800f6d9e or byte [e],0x19; 0x1800fa043 xor byte [e],2; 0x1800f9e20 movzx byte [e]"),
            (1, "u8", "no code reads it as part of a wider field; byte keeps its order"),
            # 4 slots of {u8 kind, u8 value}; 0x1800fc113 movzx eax, byte [slot]; cmp al,0x94 / cmp al,0xc1
            (2, "u8", "slot 0 kind: 0x1800fc113 byte compare 0x94..0xc1"),
            (3, "u8", "slot 0 value (byte pair, see 0x1800fc0bd movzx byte [slot])"),
            (4, "u8", "slot 1 kind"), (5, "u8", "slot 1 value"),
            (6, "u8", "slot 2 kind"), (7, "u8", "slot 2 value"),
            (8, "u8", "slot 3 kind"), (9, "u8", "slot 3 value"),
            (10, "u16", "usage count: 0x1800fa1a3 movzx word [e+0xa]; copy 0x180098aaa word [..+0x762]"),
        ],
    },
]


def build(size=79104):
    out = []
    for s in STRUCTS:
        bases = [REC_BASE + r * REC_STRIDE + s["base"] for r in range(REC_COUNT)] if s["in_records"] else [s["base"]]
        for b in bases:
            for i in range(s["count"]):
                for off, typ, why in s["members"]:
                    out.append({"offset": hex(b + i * s["stride"] + off), "type": typ, "conf": 1.0,
                                "src": "struct: " + s["name"]})
    return {"size": size, "default": "u32",
            "meta": {"source": "tools/re/structs.py (member widths proven by code, see comments there)",
                     "structs": [dict({k: v for k, v in s.items() if k != "members"}, members=[[o, t, w] for o, t, w in s["members"]]) for s in STRUCTS]},
            "entries": out}


if __name__ == "__main__":
    dst = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "..", "maps", "graces_f", "struct_fields.json")
    json.dump(build(), open(dst, "w"), indent=0)
    print("wrote", dst)
