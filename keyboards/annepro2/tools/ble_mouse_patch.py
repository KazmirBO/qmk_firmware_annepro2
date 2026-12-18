#!/usr/bin/env python3
"""Patches the stock Bluetooth MCU image BLE 2.05 of the C18 (ap2_c18_0205_ble.bin, not in this repository) with a
mouse: input report 5 of the HID service (buttons, x, y, wheel, pan; 8 bits each), fed by the frame 60 04 <5 B> that
annepro2_ble.c sends with AP2_BLE_MOUSE. docs/07-port-qmk-i-narzedzia.md section 7 describes the changes and the
risks of writing the result to the keyboard.

Usage: python3 -I ble_mouse_patch.py <ap2_c18_0205_ble.bin> <out.bin>
Then check it: python3 -I ble_mouse_check.py <out.bin> <ap2_c18_0205_ble.bin>"""
import hashlib
import struct
import sys

STOCK_SHA256 = '52dc5c6542ad9b30915ea07f042b46ef19cd8acf4f2dce286a0dbdf11ce7cb92'
src = open(sys.argv[1], 'rb').read()
if hashlib.sha256(src).hexdigest() != STOCK_SHA256:
    raise SystemExit('not the stock BLE 2.05 image of the C18 (SHA-256 differs)')
img = bytearray(src)

def f_common(a): return a - 0x2000
def f_bank(b, a): return 0x6000 + (b - 1) * 0x8000 + (a - 0x8000)
def f_x(x):       # init data copied to X:1655..1AF9
    assert 0x1655 <= x <= 0x1AF9; return x - 0x15C3

def expect(off, data, what):
    if bytes(img[off:off + len(data)]) != bytes(data):
        raise SystemExit('unexpected bytes at %#x (%s): %s' % (off, what, img[off:off + len(data)].hex()))

# ---- RAM layout (X:1AFA..1EFF is not referenced by the image; X:1F00.. mirrors IDATA) ----
NEWTBL, NOLD, NNEW = 0x1B00, 37, 41
NEWRPT = 0x1C50
NEWMAP = 0x1CA0
PROPS, REPBUF, CCCDPTR, RR, STATUS, MFLAG = 0x1D80, 0x1D81, 0x1D86, 0x1D88, 0x1D8A, 0x1D8B
OLDTBL, OLDRPT, NRPT = 0x1971, 0x0CA9, 9
assert NEWTBL + 8 * NNEW <= NEWRPT and NEWRPT + 7 * (NRPT + 1) <= NEWMAP

# ---- functions of the image, called through their bank stubs ----
ST_REGSVC = 0x475F   # -> 0:57CE GATTServApp_RegisterService(R2:R3 attrs, R4:R5 n, R1 encKeySize, xstack cbs)
ST_REGRPT = 0x524B   # -> 2:BECC HidDev_RegisterReports(R1 n, R2:R3 map)
ST_REPORT = 0x5251   # -> 2:BEE4 HidDev_Report(R1 id, R2 type, R3 len, R4:R5 data)
ST_ALLOC  = 0x5551   # -> 3:FD61 osal_mem_alloc(R2:R3 size) -> R2:R3
ST_INITCC = 0x5131   # -> 4:83C5 GATTServApp_InitCharCfg(R2:R3 conn, R4:R5 table)
NCONN     = 0x0352   # byte used by the image as the number of CCCD slots (times 3 bytes)
STUB      = 0x4AFB   # unused stub (no reference in the image), repointed to our entry
CODE      = 0x9500   # bank 4, free (0xFF) from file+0x1F481

# ---- tiny assembler ----
class Asm:
    def __init__(s, org): s.org, s.b, s.lab, s.fix = org, bytearray(), {}, []
    def pc(s): return s.org + len(s.b)
    def L(s, n): s.lab[n] = s.pc()
    def e(s, *x): s.b += bytes(x)
    def rel(s, n): s.fix.append(('r', len(s.b), n)); s.b.append(0)
    def abs16(s, n): s.fix.append(('a', len(s.b), n)); s.b += b'\0\0'
    def done(s):
        for k, at, n in s.fix:
            t = s.lab[n]
            if k == 'r':
                d = t - (s.org + at + 1)
                assert -128 <= d <= 127, n
                s.b[at] = d & 0xFF
            else:
                s.b[at], s.b[at + 1] = t >> 8, t & 0xFF
        return bytes(s.b)
    # instructions
    def mov_dptr(s, v): s.e(0x90, v >> 8, v & 0xFF)
    def mov_dptr_l(s, n): s.e(0x90); s.abs16(n)
    def movx_a(s): s.e(0xE0)
    def movx_w(s): s.e(0xF0)
    def inc_dptr(s): s.e(0xA3)
    def mov_a_i(s, v): s.e(0x74, v)
    def mov_r_i(s, r, v): s.e(0x78 + r, v)
    def mov_a_r(s, r): s.e(0xE8 + r)
    def mov_r_a(s, r): s.e(0xF8 + r)
    def lcall(s, a): s.e(0x12, a >> 8, a & 0xFF)
    def lcall_l(s, n): s.e(0x12); s.abs16(n)
    def ljmp(s, a): s.e(0x02, a >> 8, a & 0xFF)
    def ljmp_l(s, n): s.e(0x02); s.abs16(n)
    def sjmp(s, n): s.e(0x80); s.rel(n)
    def jz(s, n): s.e(0x60); s.rel(n)
    def jnz(s, n): s.e(0x70); s.rel(n)
    def cjne_a(s, v, n): s.e(0xB4, v); s.rel(n)
    def djnz(s, r, n): s.e(0xD8 + r); s.rel(n)
    def store(s, x, v):   # X:x = v  (A clobbered)
        s.mov_dptr(x); s.mov_a_i(v); s.movx_w()
    def push_dptr(s): s.e(0xC0, 0x82, 0xC0, 0x83)
    def pop_dptr(s): s.e(0xD0, 0x83, 0xD0, 0x82)

a = Asm(CODE)
BANKRET = 0x25E3       # POP FMAP; RET (end of every banked function)

# entry: R3:R2 = 0xFF01 register service, 0xFF02 register reports, otherwise R3:R2 = frame of a 60 xx command
a.L('entry')
a.push_dptr()
a.mov_a_r(3); a.cjne_a(0xFF, 'frame')
a.mov_a_r(2); a.cjne_a(0x01, 'rpt')
a.lcall_l('regsvc'); a.sjmp('out')
a.L('rpt')
a.lcall_l('regrpt'); a.sjmp('out')
a.L('frame')
a.lcall_l('mouse')
a.L('out')
a.pop_dptr()
a.ljmp(BANKRET)

# xcopy: R1 bytes from X:R3R2 to X:R5R4 (R1 > 0), pointers advance
a.L('xcopy')
a.e(0x8A, 0x82, 0x8B, 0x83)       # MOV DPL,R2 ; MOV DPH,R3
a.movx_a(); a.inc_dptr()
a.e(0xAA, 0x82, 0xAB, 0x83)       # MOV R2,DPL ; MOV R3,DPH
a.e(0x8C, 0x82, 0x8D, 0x83)       # MOV DPL,R4 ; MOV DPH,R5
a.movx_w(); a.inc_dptr()
a.e(0xAC, 0x82, 0xAD, 0x83)       # MOV R4,DPL ; MOV R5,DPH
a.djnz(1, 'xcopy')
a.e(0x22)

# ccopy: R1 bytes from code (bank 4) R3R2 to X:R5R4
a.L('ccopy')
a.e(0x8A, 0x82, 0x8B, 0x83)
a.e(0xE4, 0x93); a.inc_dptr()     # CLR A ; MOVC A,@A+DPTR
a.e(0xAA, 0x82, 0xAB, 0x83)
a.e(0x8C, 0x82, 0x8D, 0x83)
a.movx_w(); a.inc_dptr()
a.e(0xAC, 0x82, 0xAD, 0x83)
a.djnz(1, 'ccopy')
a.e(0x22)

# regsvc: called instead of RegisterService(hidAttrTbl, 37, 16, cbs) in HidKbd_AddService (3:E7E7)
a.L('regsvc')
a.store(MFLAG, 0)
# CCCD table for the new report, as the image allocates the others (3:E6F0)
a.mov_dptr(NCONN); a.movx_a(); a.e(0x75, 0xF0, 0x03, 0xA4)   # MOV B,#3 ; MUL AB
a.mov_r_a(2); a.e(0xAB, 0xF0)                                  # MOV R2,A ; MOV R3,B
a.lcall(ST_ALLOC)
a.mov_a_r(2); a.e(0x4B)                                        # ORL A,R3
a.jnz('alloc_ok')
# no memory: register the stock table, the mouse stays off
a.mov_r_i(1, 0x10); a.mov_r_i(2, OLDTBL & 0xFF); a.mov_r_i(3, OLDTBL >> 8); a.mov_r_i(4, NOLD); a.mov_r_i(5, 0)
a.lcall(ST_REGSVC)
a.e(0x22)
a.L('alloc_ok')
a.mov_dptr(CCCDPTR); a.mov_a_r(2); a.movx_w(); a.inc_dptr(); a.mov_a_r(3); a.movx_w()
a.mov_a_r(2); a.mov_r_a(4); a.mov_a_r(3); a.mov_r_a(5)
a.mov_r_i(2, 0xFF); a.mov_r_i(3, 0xFF)
a.lcall(ST_INITCC)
# small values
a.store(PROPS, 0x12)                    # read | notify
a.store(RR, 0x05); a.store(RR + 1, 0x01)  # Report ID 5, input
for i in range(5): a.store(REPBUF + i, 0)
# table: 37 stock records, then 4 records of the mouse report
a.mov_r_i(2, OLDTBL & 0xFF); a.mov_r_i(3, OLDTBL >> 8); a.mov_r_i(4, NEWTBL & 0xFF); a.mov_r_i(5, NEWTBL >> 8)
a.mov_r_i(1, 148); a.lcall_l('xcopy'); a.mov_r_i(1, 148); a.lcall_l('xcopy')
a.e(0x7A); a.fix.append(('lo', len(a.b), 'recs')); a.e(0)        # MOV R2,#lo(recs)
a.e(0x7B); a.fix.append(('hi', len(a.b), 'recs')); a.e(0)        # MOV R3,#hi(recs)
a.mov_r_i(1, 32); a.lcall_l('ccopy')
# report map: stock map from X:8000 (bank 1 through XBANK), then the mouse collection
a.mov_r_i(2, 0x00); a.mov_r_i(3, 0x80); a.mov_r_i(4, NEWMAP & 0xFF); a.mov_r_i(5, NEWMAP >> 8)
a.mov_r_i(1, 149); a.lcall_l('xcopy')
a.e(0x7A); a.fix.append(('lo', len(a.b), 'mmap')); a.e(0)
a.e(0x7B); a.fix.append(('hi', len(a.b), 'mmap')); a.e(0)
a.e(0x79); a.fix.append(('len', len(a.b), 'mmap')); a.e(0)
a.lcall_l('ccopy')
# record 9 (Report Map) of the new table points to the new map
a.store(NEWTBL + 9 * 8 + 6, NEWMAP & 0xFF); a.store(NEWTBL + 9 * 8 + 7, NEWMAP >> 8)
# register the new table
a.mov_r_i(1, 0x10); a.mov_r_i(2, NEWTBL & 0xFF); a.mov_r_i(3, NEWTBL >> 8); a.mov_r_i(4, NNEW); a.mov_r_i(5, 0)
a.lcall(ST_REGSVC)
a.mov_dptr(STATUS); a.mov_a_r(1); a.movx_w()
a.store(MFLAG, 1)
# copy the handles the stack assigned back into the stock table: HidKbd_AddService reads them from there
a.mov_r_i(2, (NEWTBL + 4) & 0xFF); a.mov_r_i(3, (NEWTBL + 4) >> 8)
a.mov_r_i(4, (OLDTBL + 4) & 0xFF); a.mov_r_i(5, (OLDTBL + 4) >> 8)
a.mov_r_i(0, NOLD)
a.L('cb_loop')
a.mov_r_i(1, 2); a.lcall_l('xcopy')
for r in (2, 4):    # Rr:Rr+1 += 6
    a.mov_a_r(r); a.e(0x24, 6); a.mov_r_a(r); a.mov_a_r(r + 1); a.e(0x34, 0); a.mov_r_a(r + 1)
a.djnz(0, 'cb_loop')
a.mov_dptr(STATUS); a.movx_a(); a.mov_r_a(1)
a.e(0x22)

# regrpt: called instead of HidDev_RegisterReports(9, hidRptMap) (3:E963)
a.L('regrpt')
a.mov_dptr(MFLAG); a.movx_a(); a.jnz('rpt_on')
a.mov_r_i(1, NRPT); a.mov_r_i(2, OLDRPT & 0xFF); a.mov_r_i(3, OLDRPT >> 8)
a.lcall(ST_REGRPT); a.e(0x22)
a.L('rpt_on')
a.mov_r_i(2, OLDRPT & 0xFF); a.mov_r_i(3, OLDRPT >> 8); a.mov_r_i(4, NEWRPT & 0xFF); a.mov_r_i(5, NEWRPT >> 8)
a.mov_r_i(1, NRPT * 7); a.lcall_l('xcopy')
e = NEWRPT + NRPT * 7
a.mov_dptr(NEWTBL + 38 * 8 + 4); a.movx_a(); a.mov_r_a(0); a.inc_dptr(); a.movx_a(); a.mov_r_a(1)
a.mov_dptr(e); a.mov_a_r(0); a.movx_w(); a.inc_dptr(); a.mov_a_r(1); a.movx_w()
cccd_rec = NEWTBL + 39 * 8
a.inc_dptr(); a.mov_a_i(cccd_rec & 0xFF); a.movx_w(); a.inc_dptr(); a.mov_a_i(cccd_rec >> 8); a.movx_w()
a.inc_dptr(); a.mov_a_i(5); a.movx_w()     # id
a.inc_dptr(); a.mov_a_i(1); a.movx_w()     # type: input
a.inc_dptr(); a.mov_a_i(1); a.movx_w()     # mode: report
a.mov_r_i(1, NRPT + 1); a.mov_r_i(2, NEWRPT & 0xFF); a.mov_r_i(3, NEWRPT >> 8)
a.lcall(ST_REGRPT)
a.e(0x22)

# mouse: R3:R2 = frame; 60 04 sends the 5 data bytes as input report 5
a.L('mouse')
a.e(0x8A, 0x82, 0x8B, 0x83)
for _ in range(9): a.inc_dptr()
a.movx_a(); a.cjne_a(0x04, 'm_out')
a.mov_a_r(2); a.e(0x24, 0x13); a.e(0xF5, 0x82); a.e(0xE4); a.e(0x3B); a.e(0xF5, 0x83)   # DPTR = frame + 0x13
a.movx_a(); a.mov_r_a(4); a.inc_dptr(); a.movx_a(); a.mov_r_a(5)
a.mov_r_i(1, 5); a.mov_r_i(2, 1); a.mov_r_i(3, 5)
a.lcall(ST_REPORT)
a.L('m_out')
a.e(0x22)

# constants
def u16le(x): return bytes([x & 0xFF, x >> 8])
tbl = img[f_x(OLDTBL):f_x(OLDTBL) + 8 * NOLD]
uuid = lambda k: tbl[8 * k + 1:8 * k + 3]
rec = lambda ul, up, perm, val: bytes([ul]) + bytes(up) + bytes([perm]) + b'\0\0' + u16le(val)
recs = (rec(2, uuid(2), 0x01, PROPS) + rec(2, uuid(12), tbl[8 * 12 + 3], REPBUF) +
        rec(2, uuid(13), tbl[8 * 13 + 3], CCCDPTR) + rec(2, uuid(14), 0x01, RR))
a.L('recs'); a.b += recs
mmap = bytes.fromhex(
    '05 01 09 02 a1 01 85 05 09 01 a1 00'
    '05 09 19 01 29 08 15 00 25 01 95 08 75 01 81 02'
    '05 01 09 30 09 31 09 38 15 81 25 7f 75 08 95 03 81 06'
    '05 0c 0a 38 02 15 81 25 7f 75 08 95 01 81 06'
    'c0 c0')
a.L('mmap'); a.b += mmap
assert 149 + len(mmap) <= 255 and NEWMAP + 149 + len(mmap) <= PROPS

# resolve the extra fixups (lo/hi/len of labels)
fx = [f for f in a.fix if f[0] in ('lo', 'hi', 'len')]
a.fix = [f for f in a.fix if f[0] not in ('lo', 'hi', 'len')]
code = bytearray(a.done())
for k, at, n in fx:
    t = a.lab[n]
    code[at] = {'lo': t & 0xFF, 'hi': t >> 8, 'len': len(mmap)}[k]

# ---- write into the image ----
off = f_bank(4, CODE)
assert all(b == 0xFF for b in img[off:off + len(code)]) and off >= 0x1F481
img[off:off + len(code)] = code
# stub -> our entry in bank 4
so = f_common(STUB)
expect(so, bytes([0x12, 0x25, 0xE6]), 'stub')
ent = a.lab['entry']
img[so + 3:so + 6] = bytes([ent & 0xFF, ent >> 8, 4])
# HidKbd_AddService: RegisterService call
p = f_bank(3, 0xE7E3)
expect(p, bytes.fromhex('7a717b19 12475f'), 'RegisterService call')
img[p:p + 7] = bytes([0x7A, 0x01, 0x7B, 0xFF, 0x12, STUB >> 8, STUB & 0xFF])
# HidKbd_AddService: RegisterReports call
p = f_bank(3, 0xE95D)
expect(p, bytes.fromhex('7aa97b0c7909 12524b'), 'RegisterReports call')
img[p:p + 9] = bytes([0x7A, 0x02, 0x7B, 0xFF, 0x79, 0x09, 0x12, STUB >> 8, STUB & 0xFF])
# command table X:1878: group 0x60 -> stub
t = f_x(0x1878) + 12 * 3
expect(t, bytes([0x60, 0, 0]), 'command 60')
img[t + 1:t + 3] = u16le(STUB)
# report map length X:1955
expect(f_x(0x1955), bytes([149]), 'report map length')
img[f_x(0x1955)] = 149 + len(mmap)

# CRC-16/XMODEM of the whole file without file+0x90..0x93, stored LE at 0x90
def crc16(data, c=0):
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c
assert crc16(src[:0x90] + src[0x94:]) == struct.unpack_from('<H', src, 0x90)[0], 'stock CRC rule does not hold'
img[0x90:0x92] = struct.pack('<H', crc16(bytes(img[:0x90] + img[0x94:])))

open(sys.argv[2], 'wb').write(img)
print('code %d B at 4:%04X (file %#x), entry 4:%04X, map %d B, recs %#x, mmap %#x' % (
    len(code), CODE, off, ent, 149 + len(mmap), a.lab['recs'], a.lab['mmap']))
