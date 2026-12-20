"""VIDC1 256-colour palette fitting.

In VIDC1 8bpp modes a pixel byte selects colour as follows (see Arculator vidc.c):
  bits 0-3  pick one of 16 palette registers, which supply R bits 0-2, G bits 0-1, B bits 0-2
  bit 4 -> R bit 3, bits 5,6 -> G bits 2,3, bit 7 -> B bit 3
Colours are 4 bits per gun (0-15). A target colour is reproduced exactly when some
register holds its low bits (R&7, G&3, B&7); otherwise we pick the nearest reachable one.
"""
import itertools

# Perceptual weights per gun, plus a hue term: errors that change the balance
# between guns (e.g. adding red to a blue, which reads as purple) cost extra.
WR, WG, WB = 3, 4, 3
WHUE = 2

PATTERNS = [(rl, gl, bl) for rl in range(8) for gl in range(4) for bl in range(8)]

def _best_channel(target, low, step, highs):
    """Closest value high*step+low to target; returns (value, high)."""
    return min(((h * step + low, h) for h in highs), key=lambda vh: abs(vh[0] - target))

def reach(target, pattern):
    """Best colour reachable from a register pattern. Returns (error, rgb4, high_bits)."""
    (r, g, b), (rl, gl, bl) = target, pattern
    rv, rh = _best_channel(r, rl, 8, (0, 1))
    gv, gh = _best_channel(g, gl, 4, (0, 1, 2, 3))
    bv, bh = _best_channel(b, bl, 8, (0, 1))
    dr, dg, db = rv - r, gv - g, bv - b
    err = WR * dr * dr + WG * dg * dg + WB * db * db + WHUE * ((dr - dg) ** 2 + (dg - db) ** 2 + (db - dr) ** 2)
    return err, (rv, gv, bv), (rh, gh, bh)

def fit(targets, weights, nregs=16):
    """Choose nregs register patterns minimising the weighted error over targets.
    targets: list of (r,g,b) 4-bit; weights: matching list of non-negative numbers.
    Returns (patterns, total_error)."""
    # Pre-compute error table: err[t][p]
    err = [[reach(t, p)[0] for p in PATTERNS] for t in targets]

    def cost(sel):
        return sum(w * min(err[i][p] for p in sel) for i, w in enumerate(weights))

    # Greedy: start from the exact patterns of the heaviest colours.
    sel = []
    for i in sorted(range(len(targets)), key=lambda i: -weights[i]):
        r, g, b = targets[i]
        p = PATTERNS.index((r & 7, g & 3, b & 7))
        if p not in sel:
            sel.append(p)
        if len(sel) == nregs:
            break
    while len(sel) < nregs:                      # fewer distinct patterns than registers
        sel.append(next(p for p in range(len(PATTERNS)) if p not in sel))

    # Local search: swap any selected pattern for any other while it improves.
    best = cost(sel)
    improved = True
    while improved:
        improved = False
        for k in range(nregs):
            for p in range(len(PATTERNS)):
                if p in sel:
                    continue
                trial = sel[:k] + [p] + sel[k+1:]
                c = cost(trial)
                if c < best:
                    sel, best, improved = trial, c, True
    return [PATTERNS[p] for p in sel], best

def mapping(targets, patterns):
    """For each target colour: (pixel_byte, displayed_rgb4)."""
    out = []
    for t in targets:
        e, rgb, (rh, gh, bh), reg = min((reach(t, p) + (k,) for k, p in enumerate(patterns)), key=lambda x: x[0])
        byte = reg | (rh << 4) | ((gh & 1) << 5) | ((gh >> 1) << 6) | (bh << 7)
        out.append((byte, rgb))
    return out

def register_rgb(pattern):
    """A register value as 4-bit guns; high bits are irrelevant (overridden by the pixel)."""
    rl, gl, bl = pattern
    return rl, gl, bl

def displayed(byte, patterns):
    """Simulate VIDC1: the 4-bit RGB shown for a pixel byte."""
    rl, gl, bl = patterns[byte & 15]
    return (rl | (8 if byte & 0x10 else 0),
            gl | (4 if byte & 0x20 else 0) | (8 if byte & 0x40 else 0),
            bl | (8 if byte & 0x80 else 0))
