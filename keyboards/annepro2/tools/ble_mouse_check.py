#!/usr/bin/env python3
"""Runs the code that ble_mouse_patch.py adds to bank 4 in a small 8051 emulator, with the stack functions it calls
replaced by Python models, and checks what it leaves in XDATA: the new attribute table, the handles copied back, the
report map, the report table and the report sent for 60 04. Only the opcodes of that code are implemented.

Usage: python3 -I ble_mouse_check.py <patched.bin> <ap2_c18_0205_ble.bin>; exit status 0 when every check passes."""
import sys
img = open(sys.argv[1], 'rb').read()
stock = open(sys.argv[2], 'rb').read()

def foff(bank, a): return a - 0x2000 if a < 0x8000 else 0x6000 + (bank - 1) * 0x8000 + (a - 0x8000)

X = bytearray(0x10000)
X[0x1655:0x1AFA] = img[0x92:0x537]               # init data
X[0x8000:0x10000] = img[0x6000:0xE000]            # XBANK = 1
X[0x0352] = 3                                     # connections
I = bytearray(256)
st = dict(A=0, B=0, DPTR=0, PC=0, SP=0x3F, C=0, FMAP=4)
log = []
sp_at_exit = []
next_handle = [0x0010]

def R(n): return I[n]
def setR(n, v): I[n] = v & 0xFF
def push(v): st['SP'] += 1; I[st['SP']] = v & 0xFF
def pop(): v = I[st['SP']]; st['SP'] -= 1; return v
def code(a): return img[foff(st['FMAP'] if a >= 0x8000 else 0, a)]
def r16(lo, hi): return R(lo) | R(hi) << 8

STUBS = {}
def stub(addr):
    def deco(f): STUBS[addr] = f; return f
    return deco

@stub(0x475F)
def regsvc():
    tbl, n = r16(2, 3), r16(4, 5)
    log.append(('RegisterService', hex(tbl), n, R(1)))
    for k in range(n):
        h = next_handle[0]; next_handle[0] += 1
        X[tbl + 8 * k + 4] = h & 0xFF; X[tbl + 8 * k + 5] = h >> 8
    setR(1, 0)
@stub(0x524B)
def regrpt(): log.append(('RegisterReports', R(1), hex(r16(2, 3))))
@stub(0x5251)
def report(): log.append(('HidDev_Report', R(1), R(2), R(3), bytes(X[r16(4, 5):r16(4, 5) + R(3)]).hex()))
@stub(0x5551)
def alloc(): log.append(('alloc', r16(2, 3))); setR(2, 0x00); setR(3, 0x05)
@stub(0x5131)
def initcc(): log.append(('InitCharCfg', hex(r16(2, 3)), hex(r16(4, 5))))

SFR = {0x82: 'DPL', 0x83: 'DPH', 0xE0: 'A', 0xF0: 'B'}
def rd(d):
    if d < 0x80: return I[d]
    if d == 0x82: return st['DPTR'] & 0xFF
    if d == 0x83: return st['DPTR'] >> 8
    if d == 0xE0: return st['A']
    if d == 0xF0: return st['B']
    raise Exception('sfr %x' % d)
def wr(d, v):
    v &= 0xFF
    if d < 0x80: I[d] = v
    elif d == 0x82: st['DPTR'] = st['DPTR'] & 0xFF00 | v
    elif d == 0x83: st['DPTR'] = st['DPTR'] & 0xFF | v << 8
    elif d == 0xE0: st['A'] = v
    elif d == 0xF0: st['B'] = v
    else: raise Exception('sfr %x' % d)
def s8(x): return x - 256 if x > 127 else x

def run(entry, r2, r3):
    setR(2, r2); setR(3, r3)
    st['PC'] = entry; st['SP'] = 0x3F
    push(0xEE); push(0xEE)       # fake return
    steps = 0
    while True:
        steps += 1; assert steps < 200000
        pc = st['PC']; op = code(pc); b1 = code(pc + 1); b2 = code(pc + 2)
        A = st['A']
        if op == 0x02:
            t = b1 << 8 | b2
            if t == 0x25E3:      # POP FMAP; RET of the trampoline: only our 2-byte fake frame may be left
                sp_at_exit.append(st['SP']); return
            st['PC'] = t; continue
        if op == 0x12:
            t = b1 << 8 | b2
            if t in STUBS: STUBS[t](); st['PC'] = pc + 3; continue
            ret = pc + 3; push(ret & 0xFF); push(ret >> 8); st['PC'] = t; continue
        if op == 0x22:
            hi = pop(); lo = pop(); st['PC'] = hi << 8 | lo
            if st['PC'] == 0xEEEE: return
            continue
        n = 1
        if op == 0xC0: push(rd(b1)); n = 2
        elif op == 0xD0: wr(b1, pop()); n = 2
        elif 0xE8 <= op <= 0xEF: st['A'] = R(op & 7)
        elif 0xF8 <= op <= 0xFF: setR(op & 7, A)
        elif 0x78 <= op <= 0x7F: setR(op & 7, b1); n = 2
        elif op == 0x74: st['A'] = b1; n = 2
        elif op == 0x75: wr(b1, b2); n = 3
        elif op == 0x90: st['DPTR'] = b1 << 8 | b2; n = 3
        elif op == 0xE0: st['A'] = X[st['DPTR']]
        elif op == 0xF0: X[st['DPTR']] = A
        elif op == 0xA3: st['DPTR'] = (st['DPTR'] + 1) & 0xFFFF
        elif op == 0xE4: st['A'] = 0
        elif op == 0x93: st['A'] = code((st['DPTR'] + A) & 0xFFFF)
        elif 0x88 <= op <= 0x8F: wr(b1, R(op & 7)); n = 2
        elif 0xA8 <= op <= 0xAF: setR(op & 7, rd(b1)); n = 2
        elif op == 0xF5: wr(b1, A); n = 2
        elif op == 0xA4: p = A * st['B']; st['A'] = p & 0xFF; st['B'] = p >> 8; st['C'] = 0
        elif 0x48 <= op <= 0x4F: st['A'] = A | R(op & 7)
        elif op == 0x24: s = A + b1; st['C'] = s >> 8; st['A'] = s & 0xFF; n = 2
        elif op == 0x34: s = A + b1 + st['C']; st['C'] = s >> 8; st['A'] = s & 0xFF; n = 2
        elif 0x38 <= op <= 0x3F: s = A + R(op & 7) + st['C']; st['C'] = s >> 8; st['A'] = s & 0xFF
        elif op == 0xB4:
            st['C'] = 1 if A < b1 else 0
            st['PC'] = pc + 3 + (s8(b2) if A != b1 else 0); continue
        elif 0xD8 <= op <= 0xDF:
            setR(op & 7, R(op & 7) - 1)
            st['PC'] = pc + 2 + (s8(b1) if R(op & 7) else 0); continue
        elif op in (0x60, 0x70, 0x80):
            take = op == 0x80 or (op == 0x60 and A == 0) or (op == 0x70 and A != 0)
            st['PC'] = pc + 2 + (s8(b1) if take else 0); continue
        else: raise Exception('opcode %02x at %04x' % (op, pc))
        st['PC'] = pc + n

ENTRY = 0x9500
old = bytes(X[0x1971:0x1971 + 37 * 8])
run(ENTRY, 0x01, 0xFF)
print('R1 after regsvc', R(1))
# fill the stock rpt map as HidKbd_AddService would, from the copied-back handles
for k in range(9 * 7): X[0x0CA9 + k] = (k * 7 + 3) & 0xFF
run(ENTRY, 0x02, 0xFF)
# frame: sub at +9, data pointer at +0x13
fr = 0x0C60
X[fr + 9] = 0x04; X[fr + 0x13] = 0x00; X[fr + 0x14] = 0x0D; X[0x0D00:0x0D05] = bytes([1, 5, 0xFD, 1, 0x81])
run(ENTRY, fr & 0xFF, fr >> 8)
X[fr + 9] = 0x03
run(ENTRY, fr & 0xFF, fr >> 8)
for l in log: print(l)

ok = True
def check(cond, what):
    global ok
    print(('ok   ' if cond else 'FAIL ') + what); ok &= cond
new = 0x1B00
for k in range(37):
    o, nn = X[0x1971 + 8 * k:0x1971 + 8 * k + 8], X[new + 8 * k:new + 8 * k + 8]
    exp = bytearray(old[8 * k:8 * k + 8]); exp[4:6] = nn[4:6]
    if k == 9: exp[6:8] = b'\xa0\x1c'
    if bytes(nn) != bytes(exp): check(False, 'record %d copied' % k)
    if o[4:6] != nn[4:6]: check(False, 'handle %d copied back' % k)
check(all(X[0x1971 + 8 * k + 4] | X[0x1971 + 8 * k + 5] << 8 == 0x10 + k for k in range(37)), 'stock table has handles 0x10..')
check(X[new + 9 * 8 + 6:new + 9 * 8 + 8] == b'\xa0\x1c', 'report map record points to X:1CA0')
recs = [X[new + 8 * k:new + 8 * k + 8].hex() for k in range(37, 41)]
print(recs)
check(bytes(X[0x1CA0:0x1CA0 + 149]) == stock[0x6000:0x6095], 'stock report map copied')
check(X[0x1CA0 + 149:0x1CA0 + 149 + 4] == bytes.fromhex('05010902'), 'mouse collection after it')
check(X[0x1955] == 212 and stock[0x392] == 149, 'report map length 149 -> 212')
check(bytes(X[0x1C50:0x1C50 + 63]) == bytes((k * 7 + 3) & 0xFF for k in range(63)), 'rpt map copied')
e = X[0x1C8F:0x1C96]
check(e == bytes([0x10 + 38, 0, 0x38, 0x1C, 5, 1, 1]), 'mouse rpt entry %s' % e.hex())
check(('RegisterReports', 10, '0x1c50') in log, 'RegisterReports(10, X:1C50)')
check(('HidDev_Report', 5, 1, 5, '0105fd0181') in log, 'HidDev_Report(5, input, 5 B)')
check(sum(1 for l in log if l[0] == 'HidDev_Report') == 1, 'sub 03 ignored')
check(X[0x1D86:0x1D88] == b'\x00\x05' and X[0x1D80] == 0x12 and X[0x1D88:0x1D8A] == b'\x05\x01', 'cccd ptr, props, report ref')
check(sp_at_exit == [0x41] * 4, 'stack balanced on every exit %s' % sp_at_exit)
sys.exit(0 if ok else 1)
