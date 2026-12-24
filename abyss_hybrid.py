#!/usr/bin/env python3
"""Make the Japanese Tales of the Abyss (PS2) with the battles of the US release: its new mystic artes, with Japanese text and voices.

    abyss_hybrid.py JP.iso UNDUB.iso OUT.iso
    abyss_hybrid.py JP.iso UNDUB.iso --files DIRECTORY      only write the files that change

JP.iso     SLPS-25586, the game that the result is based on
UNDUB.iso  the US version (SLUS-21386) with Japanese voices, for the code and data of battles. The US version itself won't do: it has
           other voices for the new mystic artes and some enemies, which the Japanese version doesn't have

Needs Python 3.8 and a C compiler (cc). OUT.iso takes 4.4 GB, and PCSX2 identifies it as SLPS-25586, CRC F56A9C03.

The US battle overlay (the code of battles, loaded at a fixed address) replaces the Japanese one, moved to its address, with everything
that it uses of the executable translated to the Japanese one. Its text, and that of the battle data, is replaced with the Japanese."""
import argparse, bisect, collections, concurrent.futures, ctypes, difflib, hashlib, os, re, shutil, struct, subprocess, sys, tempfile

SECTOR = 2048
MD5 = {'SLPS_255.86': '5465b1bb178d2b6a395c14431f7ecad6', 'OV_PDVD_BTL_US.OVL': '8e453175a88e7c075432e6a9a6d249dc',
       '_SP_.DAT': 'dbfb4f7fffd1faf6e3454099f5c8b638'}
US_MD5 = '5687edaa1da9492b3d64f8f44838c63b'       # of SLUS_213.86, which the undub changes


# ---- ISO files, and the CVM files in them: a header of 0x1800 bytes, and another ISO 9660 volume ----

class Volume:
    """The files in the root directory of a volume. file: a binary file, or a bytearray. files: {name: File}"""
    File = collections.namedtuple('File', 'record offset size')         # offsets in the file, of the directory record and the data

    def __init__(self, file, base=0):
        self.file, self.base = file, base
        root = self.read(base + 16 * SECTOR + 156, 34)
        start, size = base + struct.unpack_from('<I', root, 2)[0] * SECTOR, struct.unpack_from('<I', root, 10)[0]
        directory = self.read(start, size)
        self.files = {}
        p = 0
        while p < size:
            if not directory[p]:                                        # records don't cross sectors
                p += SECTOR - p % SECTOR
                continue
            name = directory[p + 33:p + 33 + directory[p + 32]].decode('latin-1').split(';')[0]
            sector, length = struct.unpack_from('<I', directory, p + 2)[0], struct.unpack_from('<I', directory, p + 10)[0]
            self.files[name] = self.File(start + p, base + sector * SECTOR, length)
            p += directory[p]

    def read(self, offset, size):
        if isinstance(self.file, bytearray):
            return bytes(self.file[offset:offset + size])
        self.file.seek(offset)
        return self.file.read(size)

    def write(self, offset, data):
        if isinstance(self.file, bytearray):
            self.file[offset:offset + len(data)] = data
        else:
            self.file.seek(offset)
            self.file.write(data)

    def get(self, name):
        if name not in self.files:
            sys.exit(f'{name} not found: is this the right ISO?')
        return self.read(*self.files[name][1:])

    def room(self, offset, end):
        """from the start of a file to the next one, or to the end of the volume"""
        return min((f.offset for f in self.files.values() if f.offset > offset), default=end) - offset

    def put(self, name, data, offset):
        """Write a file at offset, padded to a sector, and point its directory record there"""
        self.write(offset, data + bytes(-len(data) % SECTOR))
        sector = (offset - self.base) // SECTOR
        record = self.files[name].record
        self.files[name] = self.File(record, offset, len(data))
        self.write(record + 2, struct.pack('<I', sector) + struct.pack('>I', sector)
                   + struct.pack('<I', len(data)) + struct.pack('>I', len(data)))

    def resize(self, end):
        blocks = (end - self.base) // SECTOR
        self.write(self.base + 16 * SECTOR + 80, struct.pack('<I', blocks) + struct.pack('>I', blocks))


class Disc(Volume):
    def __init__(self, path):
        super().__init__(open(path, 'rb'))
        self.path = path

    def original(self, name, cvm=None):
        """A file that has to be the one of the original game"""
        volume = self.cvm(cvm) if cvm else self
        if name not in volume.files or hashlib.md5(volume.get(name)).hexdigest() != MD5[name]:
            sys.exit(f'{self.path}: {name} is not the expected one: is this the right ISO?')
        return volume.get(name)

    def cvm(self, name):
        if name not in self.files:
            sys.exit(f'{name} not found: is this the right ISO?')
        return Volume(self.file, self.files[name].offset + 0x1800)


# ---- Compressed blocks: a method (3), the packed and unpacked sizes, and LZSS with a 4096-byte ring ----

CODEC = r"""
#include <stdlib.h>
#include <string.h>

enum { RING = 4096, START = RING - 17, MAX_LENGTH = 17, CHAIN = 512, HASHES = 1 << 16 };
typedef unsigned char u8;

/* The ring starts with patterns. A token is a literal, or 2 bytes: position in the ring & 0xff, position >> 8 << 4 | length - 3. Length 15
   is a run: of n + 3 of the first byte, with n in place of the position's high bits, or if 0, of the first byte + 19 of the next byte.
   A byte before each 8 tokens has the bits of the literals. Method 1 has no runs, and starts a byte before. */
static void preload(u8 *ring) {
    memset(ring, 0, RING);
    for (int i = 0; i < 256; i++)
        for (int k = 0; k < 8; k++)
            *ring++ = k & 1 ? 0 : i;
    for (int i = 0; i < 256; i++)
        for (int k = 0; k < 7; k++)
            *ring++ = k & 1 ? 255 : i;
}

size_t unpack(const u8 *in, size_t size, u8 *out, size_t capacity) {
    u8 ring[RING];
    preload(ring);
    int runs = in[0] == 3, flags = 0;
    size_t n = 0, p = runs ? START : START - 1;
#define EMIT(byte) do { u8 b = byte; if (n == capacity) return n; out[n++] = ring[p++ % RING] = b; } while (0)
    for (size_t i = 9, bits = 0; i < size; bits--) {
        if (!bits) {
            flags = in[i++];
            bits = 8;
        }
        int literal = flags & 1;
        flags >>= 1;
        if (literal) {
            if (i >= size) break;
            EMIT(in[i++]);
            continue;
        }
        if (i + 1 >= size) break;
        int a = in[i++], b = in[i++], length = (b & 15) + 3, high = b >> 4;
        if (runs && length == 18) {
            int count = high ? high + 3 : a + 19, value = high ? a : in[i++];
            while (count--) EMIT(value);
        } else {
            for (int k = 0; k < length; k++) EMIT(ring[(a + (high << 8) + k) % RING]);
        }
    }
    return n;
}

typedef struct { u8 *data; int *head, *previous; size_t end; } Search;
static unsigned hash(const u8 *p) { return (p[0] << 10 ^ p[1] << 5 ^ p[2]) & (HASHES - 1); }

static void find(const Search *s, size_t at, int *run, int *length, int *from) {
    const u8 *data = s->data;
    size_t left = s->end - at;
    int longest = left < MAX_LENGTH ? left : MAX_LENGTH, chain = CHAIN;
    *run = 1;
    while (*run < 274 && *run < left && data[at + *run] == data[at]) ++*run;
    *length = *from = 0;
    if (left < 3) return;
    for (int j = s->head[hash(data + at)]; j >= 0 && (size_t)j + RING >= at && chain--; j = s->previous[j]) {
        int n = 0;
        while (n < longest && data[j + n] == data[at + n]) n++;
        if (n > *length) {
            *length = n;
            *from = j;
            if (n == longest) break;
        }
    }
}

size_t pack(const u8 *in, size_t size, u8 *out, size_t capacity) {
    Search s = {calloc(START + size + MAX_LENGTH + 4, 1), malloc(HASHES * sizeof(int)), malloc((START + size + 1) * sizeof(int)), START + size};
    size_t n = 9, flags = 0, at = START;
    int bits = 8;
    preload(s.data);
    memcpy(s.data + START, in, size);
    memset(s.head, -1, HASHES * sizeof(int));
#define INSERT(j) do { unsigned h = hash(s.data + (j)); s.previous[j] = s.head[h]; s.head[h] = j; } while (0)
#define TOKEN(literal) do { if (bits == 8) { flags = n++; out[flags] = bits = 0; } out[flags] |= (literal) << bits++; } while (0)
    for (size_t j = 0; j + 2 < START; j++) INSERT(j);
    while (at < s.end) {
        int run, length, from, step;
        find(&s, at, &run, &length, &from);
        if (length >= 3 && length < MAX_LENGTH && run < 4 && at + 1 < s.end) {       /* a literal, if what follows can be longer */
            int next_run, next_length, next_from;
            find(&s, at + 1, &next_run, &next_length, &next_from);
            if (next_length > length + 1 || (next_run >= 4 && next_run > length + 1)) length = 0;
        }
        if (run >= 19) {
            TOKEN(0);
            out[n++] = run - 19;
            out[n++] = 15;
            out[n++] = s.data[at];
            step = run;
        } else if (run >= 4 && run > length) {
            TOKEN(0);
            out[n++] = s.data[at];
            out[n++] = (run - 3) << 4 | 15;
            step = run;
        } else if (length >= 3) {
            TOKEN(0);
            out[n++] = from % RING & 0xff;
            out[n++] = (from % RING >> 8) << 4 | (length - 3);
            step = length;
        } else {
            TOKEN(1);
            out[n++] = s.data[at];
            step = 1;
        }
        while (step--) {
            INSERT(at);
            at++;
        }
    }
    out[0] = 3;
    for (int i = 0; i < 4; i++) {
        out[1 + i] = (n - 9) >> 8 * i;
        out[5 + i] = size >> 8 * i;
    }
    free(s.data);
    free(s.head);
    free(s.previous);
    return n;
}
"""


class Codec:
    def __enter__(self):
        self.dir = tempfile.TemporaryDirectory(prefix='abyss-hybrid-')
        source, library = f'{self.dir.name}/lz.c', f'{self.dir.name}/lz.so'
        with open(source, 'w') as f:
            f.write(CODEC)
        subprocess.run(['cc', '-O2', '-shared', '-fPIC', '-o', library, source], check=True)
        self.lib = ctypes.CDLL(library)
        for f in self.lib.pack, self.lib.unpack:
            f.argtypes = ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t
            f.restype = ctypes.c_size_t
        return self

    def __exit__(self, *_):
        self.dir.cleanup()

    def unpack(self, block):
        packed, size = struct.unpack_from('<II', block, 1)
        out = ctypes.create_string_buffer(size)
        if block[0] not in (1, 3) or self.lib.unpack(block, 9 + packed, out, size) != size:
            sys.exit('Bad compressed data')
        return out.raw

    def pack(self, data):
        out = ctypes.create_string_buffer(len(data) + len(data) // 8 + 64)
        size = self.lib.pack(data, len(data), out, len(out))
        block = out.raw[:size]
        if self.unpack(block) != data:
            sys.exit('Compression failed')
        return block


# ---- MIPS code ----

def s16(v): return v - 0x10000 if v & 0x8000 else v
def op(x): return x >> 26
def rs(x): return (x >> 21) & 31
def rt(x): return (x >> 16) & 31
def rd(x): return (x >> 11) & 31
def fn(x): return x & 63

LOADS = {0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x37, 0x1a, 0x1b, 0x1e}
STORES = {0x28, 0x29, 0x2a, 0x2b, 0x2c, 0x2d, 0x2e, 0x3f, 0x1f}
FLOAT_MEMORY = {0x31, 0x39, 0x36, 0x3e, 0x2f, 0x33}                     # and cache, pref
IMMEDIATE = {0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f, 0x18, 0x19}
CALLER_SAVED = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 24, 25, 31}


def is_branch(x):
    return op(x) in (1, 4, 5, 6, 7, 0x14, 0x15, 0x16, 0x17) or op(x) in (0x10, 0x11, 0x12) and rs(x) == 8


def is_call(x):
    return op(x) == 3 or op(x) == 0 and fn(x) == 9 or op(x) == 1 and rt(x) in (0x10, 0x11, 0x12, 0x13)


def written(x):
    """The register that an instruction writes, or None"""
    o = op(x)
    if o == 0:
        return None if fn(x) in {0x08, 0x0c, 0x0d, 0x0f, 0x11, 0x13, 0x1a, 0x1b, 0x1e, 0x1f, *range(0x30, 0x37)} else rd(x)
    if o in IMMEDIATE or o in LOADS or o in (0x10, 0x11, 0x12) and rs(x) in (0, 1, 2):
        return rt(x)
    if is_call(x):
        return 31
    return rd(x) if o == 0x1c else None


def address_pairs(words, base, start, end, max_steps=400):
    """{index of a lui: [(index, signed)]}: the instructions that add the low half of an address to its value (signed) or combine it
    (ori), found by following its register, also when saved on the stack, through every path."""
    pairs = {}
    for i in range(start, end):
        lui = words[i]
        if op(lui) != 0x0f or not rt(lui):
            continue
        uses, steps, seen = set(), 0, set()
        registers = frozenset([rt(lui)])
        before = words[i - 1]                                           # if a lui is in a delay slot
        paths = [(i + 1, registers, None)]
        if op(before) == 4 and not rs(before) and not rt(before):
            paths = [(i + s16(before & 0xffff), registers, None)]
        elif is_branch(before):
            paths.append((i + s16(before & 0xffff), registers, None))
        elif op(before) == 2 and start <= (target := ((before & 0x3ffffff) * 4 - base) // 4) < end:
            paths = [(target, registers, None)]
        elif op(before) == 0 and fn(before) == 8:
            paths = []
        elif is_call(before):
            paths = [(i + 1, registers - CALLER_SAVED, None)]
        while paths and steps < max_steps:
            j, registers, pending = paths.pop()                         # pending: the jump whose delay slot j is
            while start <= j < end and registers and steps < max_steps and (j, registers, pending) not in seen:
                seen.add((j, registers, pending))
                steps += 1
                x = words[j]
                o, w = op(x), written(x)
                if rs(x) == 29 and (o in STORES or o in LOADS):
                    slot = 'stack', s16(x & 0xffff)
                    if o in STORES:
                        registers = registers | {slot} if rt(x) in registers else registers - {slot}
                    elif slot in registers:
                        registers, w = registers | {rt(x)}, None
                elif (o in LOADS or o in STORES or o in FLOAT_MEMORY or o in (0x08, 0x09, 0x18, 0x19)) and rs(x) in registers:
                    uses.add((j, True))
                elif o == 0x0d and rs(x) in registers:
                    uses.add((j, False))
                elif o == 0 and fn(x) in (0x20, 0x21, 0x25, 0x2d) and (rs(x) in registers) != (rt(x) in registers):
                    registers, w = registers | {rd(x)}, None            # base + index
                after = registers - {w}
                if pending:
                    kind, target = pending
                    pending = None
                    if kind == 'return':
                        break
                    if kind == 'call':
                        after -= CALLER_SAVED
                    elif kind == 'branch':
                        paths.append((target, after, None))
                    else:
                        j, registers = target, after
                        continue
                elif op(x) == 4 and not rs(x) and not rt(x):
                    pending = 'jump', j + 1 + s16(x & 0xffff)
                elif is_branch(x):
                    pending = 'branch', j + 1 + s16(x & 0xffff)
                elif o == 2:
                    pending = 'jump', (((x & 0x3ffffff) << 2) - base) // 4
                elif o == 0 and fn(x) == 8:
                    pending = 'return', None
                elif is_call(x):
                    pending = 'call', None
                j, registers = j + 1, after
        pairs[i] = sorted(uses)
    return pairs


def split_address(address, signed=True):
    high = (address + 0x8000 if signed else address) >> 16
    return high, address - (high << 16) & 0xffff


class Overlay:
    """header: +8 address, +0xc size of the code, from 0x40, +0x18 and +0x1c the table of the static constructors, which are code too,
    in the data right before it"""
    def __init__(self, data):
        self.words = list(struct.unpack(f'<{len(data) // 4}I', data))
        _, _, self.base, size, _, _, table, table_end = self.words[:8]
        first = min(self.words[self.index(a)] for a in range(table, table_end, 4))
        self.data_start = (0x40 + size) // 4
        self.code = [(0x10, self.data_start), (self.index(first), self.index(table))]

    def index(self, address):
        return (address - self.base) // 4

    def code_indices(self):
        return [i for start, end in self.code for i in range(start, end)]

    def data_indices(self):
        return [i for i in range(self.data_start, len(self.words)) if not any(start <= i < end for start, end in self.code)]

    def pairs(self):
        return {k: v for start, end in self.code for k, v in address_pairs(self.words, self.base, start, end).items()}

    def bytes(self):
        return struct.pack(f'<{len(self.words)}I', *self.words)

    def patch(self, address, old, new, mask=0xffffffff):
        i = self.index(address)
        assert self.words[i] & mask == old, f'{address:x}: {self.words[i]:x}'
        self.words[i] = self.words[i] & ~mask | new


def set_low(words, i, value):
    words[i] = words[i] & 0xffff0000 | value & 0xffff


# ---- The battle overlay ----

US, JP = 0x64b880, 0x64e000                         # where overlays are loaded
MOVE = JP - US
US_END, JP_END = 0x6d0580, 0x6cf600                 # of the memory that they use, and where the heap starts
US_GP, JP_GP = 0x5dd4f0, 0x5df5f0

# Small data of the overlays, in the executable, where $gp reaches it: battle, skit (also the casino's minigames) and field, one after
# the other. The US battle part is 0x4c bytes bigger, so the Japanese skit and field parts move into the padding that follows.
US_SMALL, US_SMALL_END, JP_SMALL = 0x5d6ab8, 0x5d7748, 0x5d8bd8
JP_OTHERS, JP_OTHERS_END, OTHERS_MOVE = 0x5d9818, 0x5d9890, 0x50
# And the uninitialized: 2 variables, at the same offsets, and an object per source file that nothing reads (std::ios_base::Init). The
# US version has 10 more of those, which are put over the first ones.
US_SMALL_BSS, US_SMALL_BSS_END, JP_SMALL_BSS, JP_SMALL_BSS_END = 0x5d8620, 0x5d8f28, 0x5da780, 0x5db060


def shifted(groups):
    return {a: a + shift for shift, addresses in groups.items() for a in addresses}


# What the US battle overlay uses of the US executable, by the distance to the same thing in the Japanese one: functions, variables,
# and variables by their offset from $gp
EXE_CODE = shifted({
    0x0: [0x100230, 0x100260, 0x100280, 0x1002b0, 0x105b88, 0x112480, 0x116b78, 0x116fd0, 0x117090, 0x1172e0, 0x117580,
        0x117630, 0x117700],
    0xe340: [0x118500, 0x118530, 0x118560],
    0xe320: [0x11e670, 0x167478, 0x16aa30, 0x18b5b8, 0x18b7f8, 0x18baf0, 0x18bd50, 0x18be68, 0x18f768, 0x18f830, 0x18f930,
        0x18f9b0, 0x1941f8, 0x194218, 0x194238, 0x195a00, 0x195a80, 0x1961b0, 0x1961f0, 0x199b20, 0x199b58, 0x1a5028, 0x1b1700,
        0x1b17e0, 0x1bf7a8, 0x1bff70, 0x1c04b0, 0x1c0640, 0x1c0b98, 0x1c0c40, 0x1e1780, 0x207470, 0x207dc0, 0x207f80, 0x208730,
        0x208a40, 0x208ad0, 0x208bb0, 0x20a520, 0x20a550],
    0xe380: [0x20b080, 0x20b2a0, 0x20b5f0, 0x20b950, 0x20ba70, 0x20c9c0, 0x20cb00, 0x20efe0],
    0xe350: [0x20f0f0, 0x20f180, 0x20f2d0, 0x20f330, 0x20f420, 0x213810, 0x214710],
    0xe310: [0x22f5c0, 0x22fb20, 0x22fb40, 0x2300d0, 0x2300f0, 0x2301b0, 0x230710, 0x2307b0, 0x230980, 0x230a40, 0x230b50,
        0x231520],
    0xe1f0: [0x26e330, 0x26e650, 0x26e890, 0x26ebb0, 0x27d450, 0x27d530, 0x27db38, 0x27dfa0, 0x27e1f0, 0x27e318, 0x27e390,
        0x27e3c0, 0x27e438, 0x27fdd8, 0x281d28, 0x281ee0, 0x284668, 0x284a08, 0x284cc8, 0x284e10, 0x284f28, 0x289810, 0x2898e0,
        0x289a30, 0x289bc0, 0x289c40, 0x289d00, 0x289e90, 0x28a0d0, 0x28a270, 0x28a2f0, 0x28a630, 0x28a690, 0x28a7a0, 0x28a7d0,
        0x28a890, 0x28a9d0, 0x28ad20, 0x28b070, 0x28b0e0, 0x28b570, 0x28b590, 0x28ba50, 0x28ba60, 0x28c140, 0x28c2a0, 0x291470,
        0x2914a0, 0x2914d0, 0x291500, 0x291510, 0x291540, 0x291580, 0x2915b0, 0x2915c0, 0x2915e0, 0x291630, 0x291680, 0x2916d0,
        0x291710, 0x291750, 0x2917a0, 0x291800, 0x291860, 0x2918a0, 0x2918f0, 0x291940, 0x291980, 0x291a30, 0x293630],
    0xe1c0: [0x2a42d0, 0x2a4300, 0x2a4510, 0x2a45a0, 0x2a4610, 0x2a4680, 0x2a4ff0, 0x2a52c0, 0x2a53f0, 0x2a62a0, 0x2a6500,
        0x2a6910, 0x2a69c0],
    0x9adc0: [0x2b34d0, 0x2b34e0, 0x2b3670, 0x2b3b90, 0x2b3c40, 0x2b4300, 0x2c77b0, 0x2c8110, 0x2c8150, 0x2c81e0, 0x2c8220],
    0x9adb0: [0x2d5530, 0x2d5550, 0x2d5580, 0x2d8350, 0x2d87e0, 0x2d87f0, 0x2d92b0, 0x2d95e0, 0x2d9610, 0x2d9670, 0x2d96b0],
    0x9d040: [0x2ffce0, 0x2fff30, 0x3017d0],
    -0x213050: [0x32aa70, 0x32aab0, 0x32afe0, 0x32bf20, 0x32bf80, 0x32c1b0, 0x32c2e0, 0x32c660, 0x32c6c0, 0x32c760, 0x32c920,
        0x32cb70, 0x32cc20, 0x32ccb0, 0x330200, 0x330260, 0x3326a0, 0x334040, 0x334220, 0x334440, 0x334eb0, 0x334f10],
    -0x212fb0: [0x335100, 0x3351b0, 0x336780, 0x336840, 0x336e50, 0x336fb0, 0x3378b0, 0x337f60, 0x338110, 0x338120, 0x338290],
    -0x7dd90: [0x33c8f0],
    -0x7dfb0: [0x33cbf0, 0x33cf90, 0x33d180, 0x33d1b0, 0x33d4b0, 0x33d550, 0x33d600],
    -0x7dfa0: [0x33d710],
    -0x7de90: [0x33e930, 0x33ee10],
    -0x7dc00: [0x340dd0, 0x340ed0, 0x340fa0, 0x340fe0, 0x341020, 0x341060, 0x3410a0, 0x3410f0, 0x341130],
    -0x7d970: [0x367e80, 0x368080, 0x368580, 0x3685a0],
    -0x7e530: [0x3a7440, 0x3a7510, 0x3a7580, 0x3a75e0, 0x3a7670, 0x3a76b0, 0x3a76e0, 0x3a76f0],
    -0x42d70: [0x3c1d40, 0x3c1f90, 0x3c20e0, 0x3c2100, 0x3c2440],
})
EXE_DATA = shifted({
    0x5be0: [0x538750],
    -0x47720: [0x5b7070],
    0x18b0: [0x5d2050, 0x5d2060],
    0x2910: [0x5e5400, 0x5e55f0, 0x5e5740, 0x5e5748, 0x5e574c, 0x5e5960, 0x5e6390, 0x5e8c40, 0x5e8c48, 0x5e8c58, 0x5e8c5c],
    0x2900: [0x5f4dec],
    0x36ed0: [0x615660, 0x615670],
    -0x1eb80: [0x638a00, 0x638a04, 0x638a08, 0x63b12c, 0x63c638, 0x63c63c],
})
EXE_GP = shifted({
    -0x122c: [-0x6c44],
    0xc8: [-0x5ce8, -0x5ce4, -0x5cd4, -0x5cd0, -0x5b60, -0x5980, -0x594c, -0x593c],
    0x680: [-0x5554],
    -0x7f8: [-0x54c4, -0x5480, -0x547c, -0x5478],
})

# Uses of the overlay in the Japanese executable: lui, addiu (None: a jump), US address
EXE_TO_BATTLE = [(0x127a58, 0x127a64, 0x64b910), (0x127a5c, 0x127a68, 0x64b900), (0x1281e4, 0x1281e8, 0x67d3a0), (0x1281ec, 0x1281f4, 0x67d360),
                 (0x1281f0, 0x1281f8, 0x67d310), (0x24b8ac, None, 0x64b900), (0x25a598, None, 0x64b900)]

# The overlay's own menus confirm with × (0x40) and cancel with ○ (0x20): swap them
BUTTON_TESTS = [0x64d3a8, 0x680998, 0x6809b0, 0x68119c, 0x6811b4, 0x6820e0, 0x6820f8, 0x6824e0, 0x6824fc, 0x693350, 0x6a5af0]

# The results screen's buttons (料理 Cook, 詳細 Details), with the Japanese positions and sizes: address, US word, Japanese word
CALL = None
RESULTS = [
    (0x692b00, 0x24050073, 0x24050075),             # the prompt's icon: ×, ○
    # Boxes: 詳細 x, width, text x, y; 料理 x, text x, y
    (0x693000, 0x3c0243e6, 0x3c0243f6), (0x693020, 0x3c024300, 0x3c0242c0), (0x69305c, 0x3c024403, 0x3c024407), (0x69306c, 0x3c0243bd, 0x3c0243bb),
    (0x693088, 0x3c02439a, 0x3c0243aa), (0x6930e4, 0x3c0243be, 0x3c0243ce), (0x6930f4, 0x3c0243bd, 0x3c0243bb),
    # Labels: no space after the icon, x, size, y
    (0x6934fc, CALL, 0), (0x693538, 0x3c0243be, 0x3c0243ce), (0x69353c, 0x2406000e, 0x24060014), (0x693550, 0x3c0243bd, 0x3c0243bb),
    (0x696bc8, CALL, 0), (0x696c08, 0x3c024403, 0x3c024407), (0x696c0c, 0x2406000e, 0x24060014), (0x696c20, 0x3c0243bd, 0x3c0243bb),
    (0x696c58, CALL, 0), (0x696c98, 0x3c0243be, 0x3c0243ce), (0x696c9c, 0x2406000e, 0x24060014), (0x696cb0, 0x3c0243bd, 0x3c0243bb),
]
# The window of スペクタクルズ (Magic Lens): text sizes, 16 -> 20, and x of the labels, 7 pairs of floats
LENS_SIZES, LENS_X, LENS_LABELS = [0x6a4f38, 0x6a5064, 0x6a50b8, 0x6a510c, 0x6a5160], 0x6c3120, [68] + [65] * 6

# The overlay's strings, by US address, with the text that the Japanese overlay has for the same use. Those that it has in English too are
# not here.
STRINGS = {
    0x6c5580: '全滅した', 0x6c5590: '逃走した', 0x6c5598: 'ターゲット選択',
    0x6c55c8: '-修得-', 0x6c55d8: '-秘奥義-', 0x6c55e8: '-オーバーリミッツ-',
    0x6c55f8: '-秘奥義-',            # 'Divine Skill' (arte 303); JP: -秘奥義- for all
    0x6c5608: '-秘奥義-', 0x6c5618: '-修得-', 0x6c5628: '-ＦＯＦ変化-', 0x6c5638: '-譜術-',
    0x6c5ab0: 'ターゲット選択', 0x6c5ae0: 'ズーム設定',
    0x6c61f0: 'その他いろいろ', 0x6c6228: 'を料理しました', 0x6c6260: '〒〒〒〒 グレード 〒〒〒〒',
    0x6c6270: '２０秒以内に戦闘終了', 0x6c6290: '戦闘ランクボーナス　×１．２５',
    0x6c62b0: '戦闘ランクボーナス　×１．５', 0x6c62d0: '戦闘ランクボーナス　×２．０',
    0x6c62f8: 'ボス撃破', 0x6c6310: '１０秒以内に戦闘終了', 0x6c6330: '敵撃破時のヒット数',
    0x6c6348: '攻撃を受けた', 0x6c6360: '攻撃を受けなかった', 0x6c6370: '攻撃を防御した',
    0x6c6380: '術攻撃をマジックガードした', 0x6c63a0: '耐性のある攻撃をおこなった',
    0x6c63c0: '操作キャラが戦闘不能になった', 0x6c63e0: '１０ヒット与えた', 0x6c63f0: '２５ヒット与えた',
    0x6c6400: '５０ヒット与えた', 0x6c6410: '１００ヒット与えた', 0x6c6420: '術技のＦＯＦ変化発動',
    0x6c6430: '秘奥義が発動', 0x6c6450: '回復アイテムを使用', 0x6c6470: '戦闘終了時にＨＰが最大',
    0x6c6490: '戦闘終了時にＴＰが最大', 0x6c64b0: 'の最大ＨＰが上昇', 0x6c64d0: 'の最大ＴＰが上昇',
    0x6c64f0: '%sが「%s」を修得', 0x6c6500: '術技「%s」を修得。',
    0x6c6510: '%sがＡＤスキル「%s」を修得', 0x6c6530: 'ＡＤスキル「%s」を修得。',
    0x6c6550: 'レベルが%dになりました。', 0x6c6568: '%dの経験値を取得しました。',
    0x6c6578: '詳細', 0x6c6580: '料理', 0x6c6588: '「%s」を盗んだ',
    0x6c6640: '-ＦＯＦ変化-', 0x6c6650: '-奥義-',            # 'Sacred Skill' (arte 301)
    0x6c6660: '-奥義-', 0x6c6670: '-兵器-', 0x6c6680: '-秘奥義-', 0x6c6690: '-秘奥義-',
    0x6c66c8: '物理攻撃', 0x6c66d0: '物理防御', 0x6c66d8: '譜術攻撃', 0x6c66e0: '譜術防御',
    0x6c66e8: '弱点属性', 0x6c66f8: '耐性属性',
    0x6c5e78: 'エクスプロード',      # banner of enemy 303 (Philia)'s arte 227: US-only special case, JP uses the data name
    0x6c68e0: '-秘奥義-', 0x6c68f0: '-20000ガルド消費した-', 0x6c6908: '-秘奥義-', 0x6c6b38: '-秘奥義-',
    0x6c6b70: '-エネルギーを吸収した-', 0x6c6b90: '-闇属性の譜術で撃破した-',
    0x6c6bc0: '-光属性の譜術で撃破した-', 0x6c6be8: '極光壁',
}


def translate(address):
    """An address that the US battle overlay uses, in the Japanese game. None if it isn't known to be an address"""
    if US <= address <= US_END:
        return address + MOVE
    if US_SMALL <= address < US_SMALL_END:
        return address - US_SMALL + JP_SMALL
    return EXE_CODE.get(address, EXE_DATA.get(address))


def is_text(word, size=4):
    return all(0x20 <= c < 0x7f for c in struct.pack('<I', word)[:size])


def relocate_battle(overlay):
    old, new = overlay.words, list(overlay.words)
    pairs = overlay.pairs()
    new[2] = JP
    new[6] += MOVE
    new[7] += MOVE
    for i in overlay.code_indices():
        x = old[i]
        if op(x) in (2, 3):
            new[i] = x & 0xfc000000 | translate((x & 0x3ffffff) << 2) >> 2
        elif rs(x) == 28 and (op(x) >= 0x20 or op(x) in (0x09, 0x19, 0x1a, 0x1b, 0x1e, 0x1f)):
            address = US_GP + s16(x & 0xffff)
            if US_SMALL <= address < US_SMALL_END:
                offset = translate(address) - JP_GP
            elif US_SMALL_BSS <= address < US_SMALL_BSS_END:
                offset = JP_SMALL_BSS + (address - US_SMALL_BSS) % (JP_SMALL_BSS_END - JP_SMALL_BSS) - JP_GP
            else:
                offset = EXE_GP[s16(x & 0xffff)]
            set_low(new, i, offset)
    for i, uses in pairs.items():
        highs = set()
        for j, signed in uses:
            address = ((old[i] & 0xffff) << 16) + (s16(old[j] & 0xffff) if signed else old[j] & 0xffff)
            to = translate(address) if signed or US <= address < US_END else None
            high, low = split_address(address if to is None else to, signed)            # None: a constant
            highs.add(high)
            set_low(new, j, low)
        if uses:
            high, = highs
            set_low(new, i, high)
    # Pointers read as "??d\0", so the end of a string can look like one
    for i in overlay.data_indices():
        if (US <= old[i] < US_END or US_SMALL <= old[i] < US_SMALL_END) and not (is_text(old[i - 1]) and is_text(old[i], 3)):
            new[i] = translate(old[i])
    overlay.words, overlay.base = new, JP


def patch_battle(overlay):
    for address in BUTTON_TESTS:
        i = overlay.index(address + MOVE)
        assert overlay.words[i] & 0xffff in (0x20, 0x40)
        overlay.words[i] ^= 0x60
    for address, old, new in RESULTS:
        if old is CALL:
            overlay.patch(address + MOVE, 3 << 26, 0, 0xfc000000)
            overlay.words[overlay.index(address + MOVE)] = 0
        else:
            overlay.patch(address + MOVE, old, new)
    for address in LENS_SIZES:
        overlay.patch(address + MOVE, 16, 20, 0xffff)
    for i, x in enumerate(LENS_LABELS):
        overlay.words[overlay.index(LENS_X + MOVE) + 2 * i], = struct.unpack('<I', struct.pack('<f', x))


def translate_strings(overlay):
    """Write STRINGS over the English ones, or, if they don't fit, over debug messages, which are only printed on the console"""
    data, words, pairs = bytearray(overlay.bytes()), overlay.words, overlay.pairs()
    code = set(overlay.code_indices())
    slots = {}                                      # address: string, size up to the next one
    p, end = overlay.index(min(STRINGS) + MOVE) * 4 - 0x300, overlay.index(max(STRINGS) + MOVE) * 4 + 0x100
    while p < end:
        if not data[p]:
            p += 1
            continue
        terminator = next_ = data.index(0, p)
        while next_ < len(data) and not data[next_]:
            next_ += 1
        slots[JP + p] = bytes(data[p:terminator]), next_ - p
        p = next_
    debug = sorted(a for a, (s, _) in slots.items() if s.startswith(b'>>') or s.endswith(b'\n') and s[0] >= 0x80)
    empty = next(a + len(s) for a, (s, size) in sorted(slots.items()) if a not in debug and len(s) < size)
    uses, pointers, strings_of = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(set)
    for i, lows in pairs.items():
        for j, signed in lows:
            address = ((words[i] & 0xffff) << 16) + (s16(words[j] & 0xffff) if signed else words[j] & 0xffff)
            uses[address].append((i, j))
            strings_of[i].add(address)
    for i, w in enumerate(words):
        if w in slots and i not in code:
            pointers[w].append(i)
    changed = {}

    def point(old, new):
        high, low = split_address(new)
        for i, j in uses[old]:
            assert words[i] & 0xffff == high or strings_of[i] == {old}
            changed[i] = words[i] & 0xffff0000 | high
            changed[j] = words[j] & 0xffff0000 | low
        for i in pointers[old]:
            changed[i] = new

    free = []
    for address in debug:
        assert address not in pointers
        size = slots[address][1]
        point(address, empty)
        data[address - JP:address - JP + size] = bytes(size)
        free.append([address, size])
    for address, text in sorted(STRINGS.items()):
        address += MOVE
        text = text.encode('shift_jis') + b'\0'
        size = slots[address][1]
        if len(text) <= size:
            data[address - JP:address - JP + size] = text.ljust(size, b'\0')
            continue
        place = next(f for f in free if f[1] >= len(text))
        data[place[0] - JP:place[0] - JP + len(text)] = text
        point(address, place[0])
        used = -(-len(text) // 4) * 4
        place[0] += used
        place[1] -= used
    overlay.words = list(struct.unpack(f'<{len(words)}I', data))
    for i, w in changed.items():
        overlay.words[i] = w


# ---- The rest of the Japanese code ----

def move_small_data(overlay):
    """For the skit and field overlays"""
    words, pairs = overlay.words, overlay.pairs()
    start, end = JP_OTHERS - 4, JP_OTHERS_END
    code = overlay.code_indices()
    for i, uses in pairs.items():
        addresses = [(j, ((words[i] & 0xffff) << 16) + s16(words[j] & 0xffff)) for j, signed in uses if signed]
        if any(start <= a < end for _, a in addresses):
            assert all(start <= a < end for _, a in addresses)
            for j, a in addresses:
                high, low = split_address(a + OTHERS_MOVE)
                set_low(words, j, low)
            set_low(words, i, high)
    for i in code:
        x = words[i]
        if rs(x) == 28 and (op(x) >= 0x20 or op(x) == 9) and start <= JP_GP + s16(x & 0xffff) < end:
            set_low(words, i, x + OTHERS_MOVE)
    for i in overlay.data_indices():
        if start <= words[i] < end:
            words[i] += OTHERS_MOVE


def patch_executable(jp, us):
    exe = bytearray(jp)

    def offset(address):
        return address - 0x100000 + 0x100

    def get(address):
        return struct.unpack_from('<I', exe, offset(address))[0]

    def put(address, value):
        struct.pack_into('<I', exe, offset(address), value)

    def put_address(lui, addiu, value):
        high, low = split_address(value)
        put(lui, get(lui) & 0xffff0000 | high)
        put(addiu, get(addiu) & 0xffff0000 | low)

    for lui, addiu, target in EXE_TO_BATTLE:
        if addiu:
            put_address(lui, addiu, target + MOVE)
        else:
            put(lui, get(lui) & 0xfc000000 | target + MOVE >> 2)

    others = exe[offset(JP_OTHERS):offset(JP_OTHERS_END)]
    exe[offset(JP_OTHERS):offset(JP_OTHERS_END)] = bytes(len(others))
    small = [translate(w) if US <= w < US_END or US_SMALL <= w < US_SMALL_END else w
             for w, in struct.iter_unpack('<I', us[offset(US_SMALL):offset(US_SMALL_END)])]
    struct.pack_into(f'<{len(small)}I', exe, offset(JP_SMALL), *small)
    exe[offset(JP_OTHERS + OTHERS_MOVE):offset(JP_OTHERS_END + OTHERS_MOVE)] = others

    # The memory that overlays use ends later: where the start code stops to clear it and starts the heap, and the kernel library's break
    end = US_END + MOVE
    put_address(0x100120, 0x100128, end)
    put_address(0x1001d0, 0x1001d8, end)
    assert get(0x3f56a4) == JP_END
    put(0x3f56a4, end)
    # ELF headers: size of the battle overlay's segment, addresses of an empty segment and of a section
    segments, sections = struct.unpack_from('<II', exe, 0x1c)
    for at, old, new in ((segments + 32 + 20, JP_END - JP, end - JP), (segments + 32 * 5 + 8, JP_END, end), (segments + 32 * 5 + 12, JP_END, end),
                         (sections + 40 * 9 + 12, JP_END, end)):
        assert struct.unpack_from('<I', exe, at)[0] == old
        struct.pack_into('<I', exe, at, new)
    return bytes(exe)


# ---- The arte table: a header (+8 count), records of 0x3c bytes (+0 name, +0x38 description), strings ----

ARTE_HEADER, ARTE_SIZE = 0x30, 0x3c
NEW_ARTES = {
    'Sacred Penance': 'セイクリッドブレイム',
    'Burning Phoenix': '緋凰絶炎衝',
    'Ion': 'イオン召喚',
    'Fragmented End': 'エンド・オブ・フラグメント',     # with a placeholder in the Japanese version, like the next
    'Celestial Elegy': '神葬星条破',
}


def read_artes(data):
    """[(record, name, description)]"""
    def string(p):
        return data[p:data.index(0, p)] if p else None
    for i in range(struct.unpack_from('<I', data, 8)[0]):
        record = data[ARTE_HEADER + i * ARTE_SIZE:][:ARTE_SIZE]
        yield record, string(struct.unpack_from('<I', record)[0]), string(struct.unpack_from('<I', record, 0x38)[0])


def merge_artes(jp, us):
    """The US records, with the Japanese text"""
    header, jp, us = us[:ARTE_HEADER], list(read_artes(jp)), list(read_artes(us))
    names = {}
    for (_, name, _), (_, us_name, _) in zip(jp, us):
        names.setdefault(us_name, name)
    records, strings, places = bytearray(header), bytearray(), {None: 0}
    start = ARTE_HEADER + len(us) * ARTE_SIZE
    start += -start % 16

    def place(s):
        if s not in places:
            places[s] = start + len(strings)
            strings.extend(s + b'\0')
            strings.extend(bytes(-len(strings) % 4))
        return places[s]
    for i, (record, name, description) in enumerate(us):
        if name.decode('latin-1') in NEW_ARTES:
            name = NEW_ARTES[name.decode('latin-1')].encode('shift_jis')
        elif i < len(jp):
            _, name, description = jp[i]
        else:
            name = names.get(name, name)            # a second copy of an arte
        records += struct.pack('<I', place(name)) + record[4:0x38] + struct.pack('<I', place(description))
    data = bytes(records).ljust(start, b'\0') + bytes(strings)
    return data + bytes(-len(data) % 16)


# ---- Battle data: BTL_ENM.BIN has a compressed block per enemy, with its names, artes, scripts and what it says, and BTL_USU.BIN sections,
# of which 0 has images (compressed), 10 the offsets of BTL_ENM.BIN's blocks, and 14 the scripts of battle events ----

ENGLISH = re.compile(rb"[A-Z'\".][A-Za-z0-9 '\"!?.,:;()&/\n-]*\Z")
STRING = re.compile(rb'(?:(?<=[\x00-\x09\x0b-\x1f\x80-\xff])|^)[\x20-\x7e\n]{2,}\x00')


def string_at(data, p):
    end = data.find(b'\0', p)
    return data[p:end] if end >= 0 else b''


def is_english(s):
    return len(s) >= 3 and ENGLISH.match(s) and re.search(rb'[a-z]', s) and not re.search(rb'[A-Z]{5}', s)      # not data or an identifier


def is_japanese(s):
    if not s or s[0] < 0x81 and s[:2] != b'\x04\x01':                   # which stands for the hero's name
        return False
    try:
        codes = [ord(c) for c in s.replace(b'\x04\x01', b'').decode('shift_jis')]
    except UnicodeDecodeError:
        return False
    # Not half-width katakana, which other data can look like
    valid = all(0x20 <= c < 0x7f or c == 10 or any(a <= c <= b for a, b in (
        (0x2010, 0x2026), (0x25a0, 0x266f), (0x3000, 0x30ff), (0x4e00, 0x9fff), (0xff01, 0xff5e))) for c in codes)
    return valid and any(0x3040 <= c <= 0x9fff for c in codes) and 2 * sum(c >= 0x2010 for c in codes) >= len(codes)


def pair_strings(us, jp):
    """{offset of an English string: offset of the Japanese one} in the same section of an enemy: at the same offset, or after the same 8
    bytes, in order, if as many places have them, or as far from the nearest pair. The rest are new artes."""
    def japanese_at(p):
        return 0 <= p < len(jp) and (p == 0 or jp[p - 1] == 0) and is_japanese(string_at(jp, p))

    def after(data, context, wanted):
        return [p for p in (m.start() + 8 for m in re.finditer(re.escape(context), data)) if wanted(p)]
    english = [m.start() for m in STRING.finditer(us) if is_english(m[0][:-1]) and jp[m.start():m.start() + len(m[0])] != m[0]]
    pairs = {p: p for p in english if japanese_at(p)}
    for p in english:
        if p not in pairs and p >= 8:
            context = us[p - 8:p]
            theirs, ours = after(jp, context, japanese_at), after(us, context, lambda q: is_english(string_at(us, q)))
            if theirs and len(ours) == len(theirs) and p in ours:
                pairs[p] = theirs[ours.index(p)]
    anchors = sorted(pairs.items())
    for p in english:
        if p not in pairs and anchors:
            a, b = anchors[max(bisect.bisect(anchors, (p,)) - 1, 0)]
            if japanese_at(p + b - a):
                pairs[p] = p + b - a
    return pairs


def enemy_sections(data):
    offsets = []
    for p in range(8, 256, 4):
        offset, = struct.unpack_from('<I', data, p)
        if not offset:
            break
        offsets.append(offset)
    return offsets + [len(data)]


def pair_sections(us, jp):
    """By their sizes, since the US version has more"""
    us, jp = ([b - a for a, b in zip(s, s[1:])] for s in (us, jp))
    if len(us) == len(jp):
        return [(i, i) for i in range(len(us))]
    return [pair for kind, j1, j2, u1, u2 in difflib.SequenceMatcher(None, jp, us, autojunk=False).get_opcodes()
            if kind == 'equal' or kind == 'replace' and j2 - j1 == u2 - u1 for pair in zip(range(u1, u2), range(j1, j2))]


def translate_enemy(us, jp):
    """(data, strings replaced, strings without room)"""
    out, replaced, long = bytearray(us), 0, 0
    us_sections, jp_sections = enemy_sections(us), enemy_sections(jp)
    for i, j in pair_sections(us_sections, jp_sections):
        start, end = us_sections[i:i + 2]
        a, b = us[start:end], jp[jp_sections[j]:jp_sections[j + 1]]
        for p, q in sorted(pair_strings(a, b).items()):
            old, new = string_at(a, p), string_at(b, q)
            room = len(old)
            while p + room + 1 < len(a) and not a[p + room] and room <= len(new):
                room += 1
            if len(new) >= room:
                long += 1
                continue
            out[start + p:start + p + max(len(old), len(new))] = new.ljust(len(old), b'\0')
            replaced += 1
    return bytes(out), replaced, long


def enemy_blocks(data):
    """[(offset, block)]"""
    blocks, p = [], 0
    while p + 9 <= len(data):
        method, packed, size = struct.unpack_from('<BII', data, p)
        if method in (1, 3) and packed >= 16 and p + 9 + packed <= len(data) and size:
            blocks.append((p, data[p:p + 9 + packed]))
            p += 9 + packed
            p += -p % SECTOR
        else:
            p += SECTOR
    return blocks


def split(data):
    """A count, offsets, padding, and sections -> (what is before the sections, sections)"""
    count, = struct.unpack_from('<I', data)
    offsets = [*struct.unpack_from(f'<{count}I', data, 4), len(data)]
    return data[:offsets[0]], [data[a:b] for a, b in zip(offsets, offsets[1:])]


def join(head, sections):
    offsets = [len(head)]
    for s in sections[:-1]:
        offsets.append(offsets[-1] + len(s))
    return struct.pack(f'<{len(offsets) + 1}I', len(offsets), *offsets) + head[4 + 4 * len(offsets):] + b''.join(sections)


def merge_battle_data(jp, undub, codec):
    """The undub's TO7BTL.CVM with Japanese text"""
    cvm = bytearray(undub.read(undub.files['TO7BTL.CVM'].offset, undub.files['TO7BTL.CVM'].size))
    volume, jp = Volume(cvm, 0x1800), jp.cvm('TO7BTL.CVM')

    old = volume.get('BTL_ENM.BIN')
    us_blocks, jp_blocks = enemy_blocks(old), enemy_blocks(jp.get('BTL_ENM.BIN'))
    assert len(us_blocks) == len(jp_blocks)

    def convert(blocks):
        us, jp = blocks
        data, replaced, long = translate_enemy(codec.unpack(us[1]), codec.unpack(jp[1]))
        return codec.pack(data) if replaced else us[1], replaced, long
    with concurrent.futures.ThreadPoolExecutor() as pool:
        converted = list(pool.map(convert, zip(us_blocks, jp_blocks)))
    enemies, offsets = bytearray(), {}
    for (offset, _), (block, _, _) in zip(us_blocks, converted):
        offsets[offset] = len(enemies)
        enemies += block + bytes(-len(block) % SECTOR)
    offsets[len(old)] = len(enemies)
    print(f'{sum(c[1] for c in converted)} strings of enemies translated, {sum(c[2] for c in converted)} too long')

    head, sections = split(volume.get('BTL_USU.BIN'))
    _, jp_sections = split(jp.get('BTL_USU.BIN'))
    images_head, images = split(codec.unpack(sections[0]))
    images[2] = split(codec.unpack(jp_sections[0]))[1][2]               # the labels of the battle menu
    packed = codec.pack(join(images_head, images))
    sections[0] = packed + bytes(-len(packed) % 32)
    table = [w for w, in struct.iter_unpack('<I', sections[10])]
    sections[10] = struct.pack(f'<{len(table)}I', *(offsets[w] if w or not i else 0 for i, w in enumerate(table)))
    assert len(sections[14]) == len(jp_sections[14])
    sections[14] = jp_sections[14]

    # The scenes in the last battle, whose scripts only differ in the text
    files = {'BTL_ENM.BIN': bytes(enemies), 'BTL_USU.BIN': join(head, sections),
             **{name: jp.get(name) for name in volume.files if name.startswith('EP')}}
    for name, data in files.items():
        offset = volume.files[name].offset
        room = volume.room(offset, len(cvm))
        if len(data) <= room:
            volume.write(offset, bytes(room))
        else:
            offset = len(cvm)
        volume.put(name, data, offset)
    volume.resize(len(cvm))
    struct.pack_into('>Q', cvm, 0x1c, len(cvm))
    return bytes(cvm)


# ---- The ISO ----

def build(jp, undub):
    """{(CVM or None, name): data}"""
    if hashlib.md5(undub.get('SLUS_213.86')).hexdigest() == US_MD5:
        sys.exit(f'{undub.path} is the US version, not the undub: it has English voices')
    executable, overlays = jp.original('SLPS_255.86'), jp.cvm('TO7ROOT.CVM')
    battle = Overlay(undub.original('OV_PDVD_BTL_US.OVL', 'TO7ROOT.CVM'))
    artes = undub.original('_SP_.DAT', 'TO7ROOT.CVM')
    relocate_battle(battle)
    patch_battle(battle)
    translate_strings(battle)
    files = {(None, 'SLPS_255.86'): patch_executable(executable, undub.get('SLUS_213.86')),
             ('TO7ROOT.CVM', 'OV_PDVD_BTL.OVL'): battle.bytes(),
             ('TO7ROOT.CVM', '_SP_.DAT'): merge_artes(overlays.get('_SP_.DAT'), artes)}
    for name in 'OV_PDVD_FIELD.OVL', 'OV_PDVD_SKIT.OVL':
        overlay = Overlay(overlays.get(name))
        move_small_data(overlay)
        files['TO7ROOT.CVM', name] = overlay.bytes()
    print('Code done')
    with Codec() as codec:
        files[None, 'TO7BTL.CVM'] = merge_battle_data(jp, undub, codec)
    return files


def write(path, files):
    with open(path, 'r+b') as f:
        disc = Volume(f)
        end = f.seek(0, 2)
        for (cvm, name), data in files.items():
            volume = Volume(f, disc.files[cvm].offset + 0x1800) if cvm else disc
            offset = volume.files[name].offset
            if name == 'OV_PDVD_BTL.OVL':
                offset = volume.files['OV_D_BTL.OVL'].offset            # of a debug build, never loaded, and bigger
            if len(data) > volume.room(offset, end):
                assert not cvm
                offset = end
                end += len(data)
            volume.put(name, data, offset)
        disc.resize(end)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in 'JP.iso', 'UNDUB.iso':
        p.add_argument(name)
    p.add_argument('OUT.iso', nargs='?')
    p.add_argument('--files', metavar='DIRECTORY')
    args = vars(p.parse_args())
    out, directory = args['OUT.iso'], args['files']
    if bool(out) == bool(directory):
        p.error('give either OUT.iso or --files')
    if out and os.path.exists(out):
        p.error(f'{out} exists')
    files = build(Disc(args['JP.iso']), Disc(args['UNDUB.iso']))
    if directory:
        os.makedirs(directory, exist_ok=True)
        for (cvm, name), data in files.items():
            with open(f'{directory}/{name}', 'wb') as f:
                f.write(data)
        return
    print(f'Writing {out}')
    try:
        shutil.copyfile(args['JP.iso'], out)
        write(out, files)
    except BaseException:
        if os.path.exists(out):
            os.remove(out)
        raise


if __name__ == '__main__':
    main()
