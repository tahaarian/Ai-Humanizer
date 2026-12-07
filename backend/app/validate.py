import re
W = re.compile(r"[A-Za-z']+")
def length_ratio(a, b):
    la, lb = len(W.findall(a)), len(W.findall(b))
    return lb / la if la else 1
def keyword_overlap(a, b):
    ka = {w.lower()[:6] for w in W.findall(a) if len(w) > 5}
    kb = {w.lower()[:6] for w in W.findall(b)}
    return len(ka & kb) / len(ka) if ka else 1.0

# These terms often encode study design, comparison, or calibrated scientific claims.
# Exact preservation is intentionally conservative: false positives keep the source text.
CRITICAL_TERMS = [
    "retrospective", "prospective", "cross-sectional", "longitudinal", "randomized",
    "randomised", "observational", "external", "internal", "independent", "multicenter",
    "multicentre", "single-center", "single-centre", "validation", "test set", "training set",
    "held-out", "patient-level", "site-level", "cohort", "comparator", "baseline",
    "unimodal", "multimodal", "missing modality", "data leakage", "endpoint", "end point",
    "overall survival", "progression-free survival", "disease-free survival", "response rate",
    "area under the curve", "concordance index", "sensitivity", "specificity",
    "not", "no", "never", "only", "may", "might", "could", "cannot", "does not",
    "did not", "suggest", "suggests", "indicate", "indicates", "demonstrate", "demonstrates",
    "prove", "proves", "limited", "uncertain", "unclear", "preliminary", "selected",
    "heterogeneous", "small sample", "sample size",
]
def critical_terms_missing(a, b):
    """Return source qualifiers/design terms omitted from the rewrite (case-insensitive)."""
    la, lb = a.lower(), b.lower()
    missing = []
    for term in CRITICAL_TERMS:
        rx = re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", re.I)
        if rx.search(la) and not rx.search(lb):
            missing.append(term)
    return missing

SPLIT = re.compile(r"(?<=[.!?])\s+")
def hedges_missing(a, b):
    return critical_terms_missing(a, b)
def hedges_kept(a, b):
    return not hedges_missing(a, b)
def invented(orig, new):
    """Flag sentences with very low lexical overlap; this is a heuristic, not semantic proof."""
    ko = {w.lower()[:6] for w in W.findall(orig) if len(w) > 4}
    bad = []
    for s in SPLIT.split(new.strip()):
        kw = [w.lower()[:6] for w in W.findall(s) if len(w) > 4]
        if len(kw) >= 4 and sum(k in ko for k in kw) / len(kw) < 0.5: bad.append(s)
    return bad
def ok(orig, new):
    if invented(orig, new) or not hedges_kept(orig, new): return False
    r = length_ratio(orig, new)
    return 0.6 <= r <= 1.4 and keyword_overlap(orig, new) >= 0.35

def reasons(orig, new):
    out = []
    if invented(orig, new): out.append("added sentence with new content")
    miss = hedges_missing(orig, new)
    if miss: out.append("scientific qualifier/design term dropped: " + ", ".join(miss))
    r = length_ratio(orig, new)
    if not 0.6 <= r <= 1.4: out.append(f"length changed too much ({r:.2f}x)")
    if keyword_overlap(orig, new) < 0.35: out.append("meaning drifted (low keyword overlap)")
    return out
