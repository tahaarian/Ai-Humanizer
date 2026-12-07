import logging, re
from . import prompts, protect, validate, llm
from .config import get_settings

log = logging.getLogger(__name__)

def chunks(text, max_words=220):
    out, cur, n = [], [], 0
    for para in re.split(r"\n\s*\n", text.strip()):
        w = len(para.split())
        if cur and n + w > max_words:
            out.append("\n\n".join(cur)); cur, n = [], 0
        cur.append(para); n += w
    if cur: out.append("\n\n".join(cur))
    return out

SENT = re.compile(r"(?<=[.!?])\s+")

def groups(para, size=3):
    ss = [x for x in SENT.split(para.strip()) if x]
    return [" ".join(ss[i:i + size]) for i in range(0, len(ss), size)]

def _cost(orig, cand):
    """Editorial selection score; deliberately independent of AI-detector/analyzer scores."""
    words = len(cand.split())
    base = max(1, len(orig.split()))
    ratio = words / base
    sentences = [s for s in SENT.split(cand.strip()) if s]
    lengths = [len(s.split()) for s in sentences]
    overlong = sum(max(0, n - 30) for n in lengths)
    starters = [re.sub(r"[^a-z]", "", s.split()[0].lower()) for s in sentences if s.split()]
    repeated_starters = len(starters) - len(set(starters))
    repeated_words = len(re.findall(r"\b(\w+)\s+\1\b", cand, re.I))
    # Prefer restrained edits, readable sentence length and fewer mechanical repetitions.
    return (5.0 * abs(ratio - 1.0) + 0.8 * overlong +
            1.5 * repeated_starters + 2.0 * repeated_words)

async def _best_of(unit, style, extra, n):
    """Generate validated candidates and select by basic editorial quality, not detector scores."""
    masked, store = protect.mask(unit)
    system = prompts.SYSTEM.format(style=prompts.STYLES.get(style, prompts.STYLES["academic"]), extra=extra)
    good, feedback = [], ""
    for i in range(n + 2):
        if len(good) >= n: break
        out = await llm.chat(system + feedback, masked, temperature=0.5 + 0.1 * (i % 3))
        if not protect.intact(out, store):
            feedback = "\n- Keep ALL protected tokens exactly."; continue
        cand = protect.unmask(out, store)
        bad = validate.reasons(unit, cand)
        if bad:
            log.info("candidate rejected: %s", "; ".join(bad))
            feedback = f"\n- Previous attempt rejected: {'; '.join(bad)}. Keep the original's content and qualifiers."; continue
        good.append(cand)
    return min(good, key=lambda c: _cost(unit, c)) if good else None

async def humanize_chunk(chunk, style, sample):
    cfg = get_settings()
    extra = prompts.SAMPLE.format(sample=sample[:1200]) if sample else ""
    paras = []
    for para in re.split(r"\n\s*\n", chunk.strip()):
        outs = []
        for g in groups(para):
            best = await _best_of(g, style, extra, cfg.candidates)
            if best is None:
                parts = []
                for sent in SENT.split(g):
                    r = await _best_of(sent, style, extra, 1)
                    parts.append(r or sent)
                best = " ".join(parts)
                if best == g: log.warning("group kept unchanged: %.60s", g)
            outs.append(best)
        paras.append(" ".join(outs))
    return "\n\n".join(paras)
