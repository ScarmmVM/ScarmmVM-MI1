"""SCUMM v4 bytecode disassembler (Monkey Island 1, Amiga).

Operand decoding mirrors ScummVM's ScummEngine_v5 / _v4 handlers (engines/scumm/script_v5.cpp,
script_v4.cpp): v4 uses the v5 table with o4_* overrides and GF_SMALL_HEADER behaviour.

  - getVarOrDirectByte/Word(mask): variable reference if the opcode has `mask` set, else a
    literal byte / signed word. PARAM_1=0x80, PARAM_2=0x40, PARAM_3=0x20.
  - variable reference: u16; 0x8000 bit variable, 0x4000 local, 0x2000 indexed (next word:
    0x2000 set -> index is another variable, else literal & 0xFFF), else global.
  - getResultPos: a variable reference that receives the result.
  - word vararg lists: (opcode byte, value) pairs until 0xFF; value uses PARAM_1 of that byte.
  - strings: bytes until 0; 0xFF escapes take a 2-byte operand except codes 1, 2, 3, 8.
"""
import struct

P1, P2, P3 = 0x80, 0x40, 0x20


class DecodeError(Exception):
    pass


class Reader:
    def __init__(self, code, pc=0):
        self.code, self.pc = code, pc

    def byte(self):
        if self.pc >= len(self.code):
            raise DecodeError('ran off the end of the script')
        b = self.code[self.pc]; self.pc += 1
        return b

    def word(self):
        if self.pc + 2 > len(self.code):
            raise DecodeError('ran off the end of the script')
        w = struct.unpack_from('<H', self.code, self.pc)[0]; self.pc += 2
        return w

    def sword(self):
        w = self.word()
        return w - 0x10000 if w & 0x8000 else w


def varname(v, r=None):
    """Name a variable reference; consumes the index word for 0x2000 references."""
    if v & 0x2000:
        a = r.word()
        idx = varname(a & ~0x2000, r) if a & 0x2000 else str(a & 0xFFF)
        return f'{varname(v & ~0x2000)}[{idx}]'
    if v & 0x8000:
        return f'B{v & 0x7FFF}'
    if v & 0x4000:
        return f'L{v & 0xFFF}'
    return f'V{v}'


class Op:
    """Decodes one instruction's operands for a given opcode byte."""
    def __init__(self, r, opcode):
        self.r, self.op = r, opcode

    def var(self):
        return varname(self.r.word(), self.r)

    def vb(self, mask):
        return self.var() if self.op & mask else str(self.r.byte())

    def vw(self, mask):
        return self.var() if self.op & mask else str(self.r.sword())

    def result(self):
        return self.var()

    def jump(self):
        off = self.r.sword()
        return f'-> {self.r.pc + off:04x}'

    def varargs(self):
        out = []
        while True:
            b = self.r.byte()
            if b == 0xFF:
                return '[' + ', '.join(out) + ']'
            out.append(self.var() if b & P1 else str(self.r.sword()))

    def string(self):
        s = []
        while True:
            c = self.r.byte()
            if c == 0:
                return '"' + ''.join(s) + '"'
            if c == 0xFF:
                code = self.r.byte()
                if code in (1, 2, 3, 8):
                    s.append({1: '\\n', 2: '\\keep', 3: '\\wait', 8: '\\8'}[code])
                else:
                    s.append(f'\\{code}({self.r.word()})')
            elif 32 <= c < 127:
                s.append(chr(c))
            else:
                s.append(f'\\x{c:02x}')

    def subop(self):
        """Read a sub-opcode byte; it becomes the mask source for following operands."""
        self.op = self.r.byte()
        return self.op


# ------------------------------------------------------------------ handlers
# Each returns the operand text; `o` is an Op.

def _act(o):           return f'{o.vb(P1)}'


def h_actorOps(o):
    conv = [1, 0, 0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 20]   # GF_SMALL_HEADER
    act = o.vb(P1)
    parts = []
    while True:
        b = o.r.byte()
        if b == 0xFF:
            break
        if not 1 <= (b & 0x1F) <= 20:
            raise DecodeError(f'actorOps subop {b & 0x1F}')
        o.op = (b & 0xE0) | conv[(b & 0x1F) - 1]
        s = o.op & 0x1F
        names = {0: 'dummy', 1: 'costume', 2: 'stepDist', 3: 'sound', 4: 'walkAnim', 5: 'talkAnim',
                 6: 'standAnim', 7: 'animation', 8: 'default', 9: 'elevation', 10: 'animDefault',
                 11: 'palette', 12: 'talkColor', 13: 'name', 14: 'initAnim', 16: 'width', 17: 'scale',
                 18: 'neverZClip', 19: 'zClip', 20: 'ignoreBoxes', 21: 'followBoxes', 22: 'animSpeed',
                 23: 'shadow'}
        if s in (0, 1, 3, 4, 6, 12, 14, 16, 22, 23, 19, 17):   # 17 scale: one operand in v4
            a = [o.vb(P1)]
        elif s in (2, 5, 11):
            a = [o.vb(P1), o.vb(P2)]
        elif s == 7:
            a = [o.vb(P1), o.vb(P2), o.vb(P3)]
        elif s == 9:
            a = [o.vw(P1)]
        elif s == 13:
            a = [o.string()]
        elif s in (8, 10, 18, 20, 21):
            a = []
        else:
            raise DecodeError(f'actorOps subop {s}')
        parts.append(f'{names.get(s, s)}({", ".join(a)})')
    return f'{act} ' + ' '.join(parts)


def h_cursorCommand(o):
    s = o.subop() & 0x1F
    names = {1: 'cursorOn', 2: 'cursorOff', 3: 'userputOn', 4: 'userputOff', 5: 'cursorSoftOn',
             6: 'cursorSoftOff', 7: 'userputSoftOn', 8: 'userputSoftOff', 10: 'cursorImage',
             11: 'cursorHotspot', 12: 'cursorSet', 13: 'charsetSet', 14: 'charsetColors'}
    if s in range(1, 9):
        a = []
    elif s == 10:
        a = [o.vb(P1), o.vb(P2)]
    elif s == 11:
        a = [o.vb(P1), o.vb(P2), o.vb(P3)]
    elif s in (12, 13):
        a = [o.vb(P1)]
    elif s == 14:
        a = [o.varargs()]
    else:
        raise DecodeError(f'cursorCommand subop {s}')
    return f'{names[s]}({", ".join(a)})'


def h_doSentence(o):
    verb = o.vb(P1)
    if verb == '254':                  # 0xFE: stop the sentence script; no object operands
        return 'stop'
    return f'{verb} {o.vw(P2)} {o.vw(P3)}'


def h_drawObject(o):         # GF_SMALL_HEADER form
    return f'{o.vw(P1)} at {o.vw(P2)},{o.vw(P3)}'


def h_expression(o):
    res = o.result()
    items = []
    while True:
        b = o.r.byte()
        if b == 0xFF:
            break
        o.op = b
        s = b & 0x1F
        if s == 1:
            items.append(o.vw(P1))
        elif s in (2, 3, 4, 5):
            items.append('+-*/'[s - 2])
        elif s == 6:
            sub = o.r.byte()
            name, text = decode_op(o.r, sub)
            items.append(f'({name} {text})')
        else:
            raise DecodeError(f'expression item {s}')
    return f'{res} = rpn[{" ".join(items)}]'


def h_isEqual(o, sym):
    a = o.var()
    b = o.vw(P1)
    return f'unless ({a} {sym} {b}) {o.jump()}'


def h_matrixOps(o):
    s = o.subop() & 0x1F
    if s in (1, 2, 3):
        return f'{["", "setBoxFlags", "setBoxScale", "setBoxScale2"][s]}({o.vb(P1)}, {o.vb(P2)})'
    if s == 4:
        return 'createBoxMatrix()'
    raise DecodeError(f'matrixOps subop {s}')


def h_print(o, ego=False):
    who = 'ego' if ego else o.vb(P1)
    parts = []
    while True:
        b = o.r.byte()
        if b == 0xFF:
            break
        o.op = b
        s = b & 0xF
        if s == 0:
            parts.append(f'at({o.vw(P1)}, {o.vw(P2)})')
        elif s == 1:
            parts.append(f'color({o.vb(P1)})')
        elif s == 2:
            parts.append(f'clipped({o.vw(P1)})')
        elif s == 3:
            parts.append(f'erase({o.vw(P1)}, {o.vw(P2)})')
        elif s == 4:
            parts.append('center')
        elif s == 6:
            parts.append(f'left({o.vw(P1)})' if False else 'left')
        elif s == 7:
            parts.append('overhead')
        elif s == 8:
            parts.append(f'sayVoice({o.vw(P1)}, {o.vw(P2)})')
        elif s == 15:
            parts.append(o.string())
            break                                    # SO_TEXTSTRING ends the list
        else:
            raise DecodeError(f'print subop {s}')
    return f'{who} ' + ' '.join(parts)


def h_resourceRoutines(o):
    s = o.subop()
    names = {1: 'loadScript', 2: 'loadSound', 3: 'loadCostume', 4: 'loadRoom', 5: 'nukeScript',
             6: 'nukeSound', 7: 'nukeCostume', 8: 'nukeRoom', 9: 'lockScript', 10: 'lockSound',
             11: 'lockCostume', 12: 'lockRoom', 13: 'unlockScript', 14: 'unlockSound',
             15: 'unlockCostume', 16: 'unlockRoom', 17: 'clearHeap', 18: 'loadCharset',
             19: 'nukeCharset', 20: 'loadObject'}
    if s == 17:
        return 'clearHeap()'
    res = o.vb(P1)
    op = s & 0x3F
    if op == 20:
        return f'loadObject({res}, {o.vw(P2)})'
    if op not in names:
        raise DecodeError(f'resourceRoutines subop {op}')
    return f'{names[op]}({res})'


def h_roomOps(o):
    s = o.subop() & 0x1F
    names = {1: 'roomScroll', 2: 'roomColor', 3: 'setScreen', 4: 'setPalColor', 5: 'shakeOn',
             6: 'shakeOff', 7: 'roomScale', 8: 'roomIntensity', 9: 'saveGame', 10: 'roomFade',
             11: 'rgbIntensity', 12: 'roomShadow', 13: 'saveString', 14: 'loadString',
             15: 'roomTransform', 16: 'cycleSpeed'}
    if s in (1, 2, 3, 4):
        a = [o.vw(P1), o.vw(P2)]
    elif s in (5, 6):
        a = []
    elif s == 7:
        a = [o.vb(P1), o.vb(P2)]
        o.subop(); a += [o.vb(P1), o.vb(P2)]
        o.subop(); a += [o.vb(P2)]
    elif s == 8:
        a = [o.vb(P1), o.vb(P2), o.vb(P3)]
    elif s == 9:
        a = [o.vb(P1), o.vb(P2)]
    elif s == 10:
        a = [o.vw(P1)]
    elif s in (11, 12):
        a = [o.vw(P1), o.vw(P2), o.vw(P3)]
        o.subop(); a += [o.vb(P1), o.vb(P2)]
    elif s in (13, 14):
        a = [o.vb(P1), o.string()]
    elif s == 15:
        a = [o.vb(P1)]
        o.subop(); a += [o.vb(P1), o.vb(P2)]
        o.subop(); a += [o.vb(P1)]
    elif s == 16:
        a = [o.vb(P1), o.vb(P2)]
    else:
        raise DecodeError(f'roomOps subop {s}')
    return f'{names[s]}({", ".join(a)})'


def h_saveRestoreVerbs(o):
    s = o.subop()
    return f'{["", "saveVerbs", "restoreVerbs", "deleteVerbs"][s] if s in (1, 2, 3) else s}' \
           f'({o.vb(P1)}, {o.vb(P2)}, {o.vb(P3)})'


def h_setVarRange(o):
    res = o.result()
    n = o.r.byte()
    vals = [str(o.r.sword() if o.op & 0x80 else o.r.byte()) for _ in range(n)]
    return f'{res}.. = [{", ".join(vals)}]'


def h_stringOps(o):
    s = o.subop() & 0x1F
    if s == 1:
        return f'loadString({o.vb(P1)}, {o.string()})'
    if s == 2:
        return f'copyString({o.vb(P1)}, {o.vb(P2)})'
    if s == 3:
        return f'setStringChar({o.vb(P1)}, {o.vb(P2)}, {o.vb(P3)})'
    if s == 4:
        res = o.result()
        return f'{res} = getStringChar({o.vb(P1)}, {o.vb(P2)})'
    if s == 5:
        return f'createString({o.vb(P1)}, {o.vb(P2)})'
    raise DecodeError(f'stringOps subop {s}')


def h_verbOps(o):
    verb = o.vb(P1)
    parts = []
    while True:
        b = o.r.byte()
        if b == 0xFF:
            break
        o.op = b
        s = b & 0x1F
        if s == 1:
            parts.append(f'image({o.vw(P1)})')
        elif s == 2:
            parts.append(f'name({o.string()})')
        elif s in (3, 4, 16, 18, 23):
            parts.append(f'{ {3: "color", 4: "hicolor", 16: "dimcolor", 18: "key", 23: "bkcolor"}[s]}({o.vb(P1)})')
        elif s == 5:
            parts.append(f'at({o.vw(P1)}, {o.vw(P2)})')
        elif s in (6, 7, 8, 9, 17, 19):
            parts.append({6: 'on', 7: 'off', 8: 'delete', 9: 'new', 17: 'dim', 19: 'center'}[s])
        elif s == 20:
            parts.append(f'nameStr({o.vw(P1)})')
        elif s == 22:
            parts.append(f'assignObject({o.vw(P1)}, {o.vb(P2)})')
        else:
            raise DecodeError(f'verbOps subop {s}')
    return f'{verb} ' + ' '.join(parts)


def h_wait(o):
    s = o.subop() & 0x1F
    if s == 1:
        return f'forActor({o.vb(P1)})'
    if s in (2, 3, 4):
        return {2: 'forMessage', 3: 'forCamera', 4: 'forSentence'}[s] + '()'
    raise DecodeError(f'wait subop {s}')


def h_oldRoomEffect(o):
    s = o.subop() & 0x1F
    if s == 3:
        return f'setEffect({o.vw(P1)})'
    return f'subop{s}()'


def h_saveLoadVars(o):
    mode = o.r.byte()
    parts = []
    while True:
        b = o.r.byte()
        if b == 0:
            break
        o.op = b
        s = b & 0x1F
        if s == 1:
            parts.append(f'vars({o.result()}..{o.result()})')
        elif s == 2:
            parts.append(f'strings({o.vb(P1)}..{o.vb(P2)})')
        elif s == 3:
            parts.append(f'file({o.string()})')
        elif s in (4, 0x1F):
            parts.append('close' if s == 0x1F else 'op4')
            if s == 0x1F:
                break
        else:
            raise DecodeError(f'saveLoadVars subop {s}')
    return f'{"load" if mode == 1 else "save"} ' + ' '.join(parts)


# (handler name) -> function(Op) -> text. Simple ones as operand-pattern strings:
#   r = result, B1/B2/B3 = vb(P1..), W1/W2/W3 = vw(P1..), b = literal byte, w = literal word,
#   v = variable, j = jump, A = varargs, S = string
SIMPLE = {
    'actorFollowCamera': 'B1', 'actorFromPos': 'r W1 W2', 'add': 'r W1', 'and': 'r W1',
    'animateActor': 'B1 B2', 'breakHere': '', 'chainScript': 'B1 A', 'cutscene': 'A',
    'endCutscene': '', 'debug': 'W1', 'decrement': 'r', 'delayVariable': 'v',
    'divide': 'r W1', 'faceActor': 'B1 W2',
    'findInventory': 'r B1 B2', 'findObject': 'r B1 B2', 'freezeScripts': 'B1',
    'getActorCostume': 'r B1', 'getActorElevation': 'r B1', 'getActorFacing': 'r B1',
    'getActorMoving': 'r B1', 'getActorRoom': 'r B1', 'getActorScale': 'r B1',
    'getActorWalkBox': 'r B1', 'getActorWidth': 'r B1', 'getActorX': 'r W1', 'getActorY': 'r W1',
    'getAnimCounter': 'r B1', 'getClosestObjActor': 'r W1', 'getDist': 'r W1 W2',
    'getInventoryCount': 'r B1', 'getObjectOwner': 'r W1', 'getObjectState': 'r W1',
    'getRandomNr': 'r B1', 'isScriptRunning': 'r B1', 'getVerbEntrypoint': 'r W1 W2',
    'getStringWidth': 'r B1', 'increment': 'r', 'isActorInBox': 'B1 B2 j',
    'isGreater': 'v W1 j', 'isGreaterEqual': 'v W1 j', 'isLess': 'v W1 j',
    'isLessEqual': 'v W1 j', 'isNotEqual': 'v W1 j', 'notEqualZero': 'v j', 'equalZero': 'v j',
    'jumpRelative': 'j', 'lights': 'B1 b b', 'loadRoom': 'B1', 'loadRoomWithEgo': 'W1 B2 w w',
    'move': 'r W1', 'multiply': 'r W1', 'or': 'r W1', 'beginOverride': 'b', 'panCameraTo': 'W1',
    'pickupObject': 'W1', 'putActor': 'B1 W2 W3', 'putActorAtObject': 'B1 W2',
    'putActorInRoom': 'B1 B2', 'setCameraAt': 'W1', 'setObjectName': 'W1 S', 'setOwnerOf': 'W1 B2',
    'setState': 'W1 B2', 'startMusic': 'B1', 'startSound': 'B1', 'stopMusic': '', 'stopSound': 'B1',
    'isSoundRunning': 'r B1', 'soundKludge': 'A', 'startObject': 'W1 B2 A', 'startScript': 'B1 A',
    'stopObjectCode': '', 'stopObjectScript': 'W1', 'stopScript': 'B1', 'subtract': 'r W1',
    'walkActorTo': 'B1 W2 W3', 'walkActorToActor': 'B1 B2 b', 'walkActorToObject': 'B1 W2',
    'setClass': 'W1 A', 'ifClassOfIs': 'W1 A j', 'ifState': 'W1 B2 j', 'ifNotState': 'W1 B2 j',
    'drawBox': 'W1 W2 sub W1 W2 B3', 'pseudoRoom': 'pseudo', 'systemOps': 'b', 'dummy': '',
    'delay': 'delay', 'saveLoadGame': 'r B1', 'pickupObjectOld': 'W1',
}

COMPLEX = {
    'actorOps': h_actorOps, 'cursorCommand': h_cursorCommand, 'drawObject': h_drawObject,
    'doSentence': h_doSentence,
    'expression': h_expression, 'isEqual': lambda o: h_isEqual(o, '=='),
    'matrixOps': h_matrixOps, 'print': h_print, 'printEgo': lambda o: h_print(o, True),
    'resourceRoutines': h_resourceRoutines, 'roomOps': h_roomOps,
    'saveRestoreVerbs': h_saveRestoreVerbs, 'setVarRange': h_setVarRange,
    'stringOps': h_stringOps, 'verbOps': h_verbOps, 'wait': h_wait,
    'oldRoomEffect': h_oldRoomEffect, 'saveLoadVars': h_saveLoadVars,
}

# Ends the current script/stream when executed unconditionally.
TERMINATORS = {'stopObjectCode', 'endCutscene'}


def simple(o, pattern):
    out = []
    for t in pattern.split():
        if t == 'r':
            out.append(o.result() + ' =')
        elif t[0] in 'BW':
            out.append((o.vb if t[0] == 'B' else o.vw)({'1': P1, '2': P2, '3': P3}[t[1]]))
        elif t == 'b':
            out.append(str(o.r.byte()))
        elif t == 'w':
            out.append(str(o.r.sword()))
        elif t == 'v':
            out.append(o.var())
        elif t == 'j':
            out.append(o.jump())
        elif t == 'A':
            out.append(o.varargs())
        elif t == 'S':
            out.append(o.string())
        elif t == 'sub':
            o.subop()
        elif t == 'delay':
            d = o.r.byte() | (o.r.byte() << 8) | (o.r.byte() << 16)
            out.append(str(d))
        elif t == 'pseudo':
            first = o.r.byte(); rest = []
            while True:
                j = o.r.byte()
                if j == 0:
                    break
                rest.append(j)
            out.append(f'{first} {rest}')
    return ' '.join(out)


TABLE = {}


def load_table(path):
    """Opcode table: build/o5_table.txt lines 'hex name' from ScummVM's setupOpcodes, then v4 overrides."""
    for line in open(path):
        h, name = line.split()
        TABLE[int(h, 16)] = name
    for h in (0x25, 0x45, 0x65, 0xa5, 0xc5, 0xe5):
        TABLE[h] = 'drawObject'
    for h in (0x50, 0xd0):
        TABLE[h] = 'pickupObject'
    for h in (0x5c, 0xdc):
        TABLE[h] = 'oldRoomEffect'
    for h in (0x0f, 0x4f, 0x8f, 0xcf):
        TABLE[h] = 'ifState'
    for h in (0x2f, 0x6f, 0xaf, 0xef):
        TABLE[h] = 'ifNotState'
    TABLE[0xa7] = 'saveLoadVars'
    for h in (0x22, 0xa2):
        TABLE[h] = 'saveLoadGame'
    for h in (0x3b, 0x4c, 0xbb):
        TABLE.pop(h, None)


def decode_op(r, opcode):
    name = TABLE.get(opcode)
    if name is None:
        raise DecodeError(f'unknown opcode {opcode:#04x}')
    o = Op(r, opcode)
    if name in COMPLEX:
        return name, COMPLEX[name](o)
    if name in SIMPLE:
        return name, simple(o, SIMPLE[name])
    raise DecodeError(f'no decoder for {name}')


def disassemble(code, start=0, end=None):
    """Linear disassembly. Yields (pc, name, text, raw bytes); stops at the end or on an error."""
    r = Reader(code if end is None else code[:end], start)
    while r.pc < len(r.code):
        pc = r.pc
        op = r.byte()
        try:
            name, text = decode_op(r, op)
        except DecodeError as e:
            yield pc, 'ERROR', f'{e} (opcode {op:#04x})', r.code[pc:pc + 8]
            return
        yield pc, name, text, r.code[pc:r.pc]
