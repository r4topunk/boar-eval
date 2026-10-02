"""Seeded statistics, ported 1:1 from vendor/eval-lib/judge-core.mjs (mulberry32, percentile, bootstrapCI) so a
Python bootstrap equals the JS one bit for bit (tests/test_stats.py checks it against node). Used for the CIs the
JS core does not compute: truthfulness mean, retrieval recall, and the paired quality-ratio difference."""
import math

M32 = 0xFFFFFFFF


def rng(seed):
    """mulberry32, identical to judge-core.mjs rng()."""
    a = seed & M32

    def nxt():
        nonlocal a
        a = (a + 0x6D2B79F5) & M32
        t = a
        t = ((t ^ (t >> 15)) * (t | 1)) & M32
        t = t ^ ((t + (((t ^ (t >> 7)) * (t | 61)) & M32)) & M32)
        return ((t ^ (t >> 14)) & M32) / 4294967296
    return nxt


def percentile(sorted_xs, p):
    if not sorted_xs:
        return math.nan
    i = (len(sorted_xs) - 1) * p
    lo, hi = math.floor(i), math.ceil(i)
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (i - lo)


def bootstrap_ci(items, stat, seed=1, n=2000):
    """Percentile bootstrap 95% CI of stat(sample), resampling items with replacement (judge-core bootstrapCI)."""
    if not items:
        return [math.nan, math.nan]
    r = rng(seed)
    k = len(items)
    stats = []
    for _ in range(n):
        sample = [items[math.floor(r() * k)] for _ in range(k)]
        stats.append(stat(sample))
    stats.sort()
    return [percentile(stats, 0.025), percentile(stats, 0.975)]


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def ratio(pairs):
    """Quality ratio over (boarMean, refMean) pairs: sum boar / sum ref (judge-core summarize ratio)."""
    num = 0
    den = 0
    for b, r in pairs:
        num += b
        den += r
    return num / den


def paired_ratio_diff(a, b, seed=11, n=2000):
    """Paired bootstrap of ratio(B) - ratio(A) over the items judged in both arms.
    a, b: {item id: (boarMean, refMean)}. Items are resampled jointly (same draw for both arms)."""
    ids = [i for i in a if i in b]
    items = [(a[i], b[i]) for i in ids]
    if not items:
        return None
    stat = lambda s: ratio([y for _, y in s]) - ratio([x for x, _ in s])
    ci = bootstrap_ci(items, stat, seed=seed, n=n)
    return {"n": len(items), "ratio_a": ratio([x for x, _ in items]), "ratio_b": ratio([y for _, y in items]),
            "diff": stat(items), "diff_ci95": ci, "seed": seed, "resamples": n,
            "verdict": ("B better (CI > 0)" if ci[0] > 0 else "B worse (CI < 0)" if ci[1] < 0 else "no detectable difference (CI contains 0)")}


def pctl(xs, p):
    """Linear-interpolated percentile of the non-null values (judge-core percentile), None when empty."""
    xs = sorted(x for x in xs if x is not None)
    return percentile(xs, p) if xs else None
