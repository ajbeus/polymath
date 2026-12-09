"""Search evaluation that needs no labels of our own (rules in benchmarks/plan.md).

    backend/.venv/Scripts/python eval/bench.py lenses              # title -> abstract, our own papers
    backend/.venv/Scripts/python eval/bench.py fetch scifact       # download one BEIR set (asks the server)
    backend/.venv/Scripts/python eval/bench.py beir scifact        # score the four systems on it
    backend/.venv/Scripts/python eval/bench.py judge               # both judge prompts on TREC-COVID

    backend/.venv/Scripts/python eval/bench.py all                 # lenses and the downloaded small sets

Results are written to benchmarks/results_<name>.json. A stopped run picks up where it left off.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import random
import re
import sqlite3
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

import reranker  # noqa: E402
from app import db, embed  # noqa: E402
from app.service import _fts_query  # noqa: E402

OUT = HERE / "benchmarks"
DATA = OUT / "data"  # git-ignored
SEED, RRF_K, DEPTH = 455, 60, 100
SYSTEMS = ("words", "embeddings", "fused", "reranked")
URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/{}.zip"
MD5 = {"scifact": "5f7d1de60b170fc8027bb7898e2efca1", "nfcorpus": "a89dba18a62ef92f7d323ec890a0d38d",
       "trec-covid": "ce62140cb23feb9becf6270d0d1fe6d1"}  # from the BEIR README


class Index:
    """The four systems over one collection of {id: (title, abstract)}."""

    def __init__(self, docs: dict[str, tuple[str, str]], vectors: np.ndarray | None = None):
        self.docs, self.ids = docs, list(docs)
        self.fts = sqlite3.connect(":memory:")
        self.fts.execute("CREATE VIRTUAL TABLE f USING fts5(id UNINDEXED, title, abstract, tokenize='porter unicode61')")
        self.fts.executemany("INSERT INTO f VALUES (?,?,?)", [(i, t, a) for i, (t, a) in docs.items()])
        if vectors is None:
            texts = [f"{t}. {a}" if t else a for t, a in docs.values()]
            parts = []
            for n in range(0, len(texts), 640):
                parts.append(embed.encode(embed.BGE, texts[n:n + 640]))
                print(f"  embedded {min(n + 640, len(texts))}/{len(texts)}", flush=True)
            vectors = np.vstack(parts)
        self.vectors = vectors

    def words(self, query: str) -> list[str]:
        match, _ = _fts_query(query)
        if not match:
            return []
        return [r[0] for r in self.fts.execute(
            "SELECT id FROM f WHERE f MATCH ? ORDER BY bm25(f, 0, 4.0, 1.0) LIMIT ?", (match, DEPTH))]

    def meaning(self, query: str) -> list[str]:
        q = embed.encode(embed.BGE, [embed.BGE_QUERY_PREFIX + query])[0]
        return [self.ids[i] for i in np.argsort(-(self.vectors @ q))[:DEPTH]]

    def reranked(self, query: str, words: list[str], meaning: list[str]) -> list[str]:
        import torch
        chosen = list(dict.fromkeys(meaning[:reranker.SEMANTIC] + words[:reranker.WORDS]))
        tok, net = reranker.load()
        with torch.no_grad():
            x = tok([[query, f"{self.docs[i][0]}. {self.docs[i][1]}"] for i in chosen],
                    padding=True, truncation=True, max_length=512, return_tensors="pt")
            p = net(**x).logits[:, 0].tolist()
        return [i for i, _ in sorted(zip(chosen, p), key=lambda t: -t[1])]

    def run(self, query: str) -> dict[str, list[str]]:
        """The three quick systems. Reranking is a separate pass (see rerank_pass)."""
        words, meaning = self.words(query), self.meaning(query)
        score: dict[str, float] = {}
        for ranking in (words, meaning):
            for n, i in enumerate(ranking, 1):
                score[i] = score.get(i, 0) + 1 / (RRF_K + n)
        return {"words": words, "embeddings": meaning, "fused": sorted(score, key=lambda i: (-score[i], i))}


def rerank_pass(name: str, index: Index, queries: dict[str, str], quick: dict[str, dict]) -> dict[str, list[str]]:
    """Adds the reranked system, one query at a time, remembering finished queries so a stop loses nothing."""
    DATA.mkdir(parents=True, exist_ok=True)
    cache = DATA / f"rerank_{name}.jsonl"
    done = {}
    if cache.exists():
        for line in cache.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                done[row["q"]] = row["ids"]
            except ValueError:  # a line cut off by a stop
                pass
    order = list(queries)
    random.Random(SEED).shuffle(order)  # so a partial run is a random subset
    with cache.open("a", encoding="utf-8") as f:
        for n, q in enumerate(order, 1):
            if q not in done:
                done[q] = index.reranked(queries[q], quick[q]["words"], quick[q]["embeddings"])[:10]
                f.write(json.dumps({"q": q, "ids": done[q]}) + "\n")
                f.flush()
            if n % 10 == 0 or n == len(order):
                print(f"  {name} reranked {n}/{len(order)}", flush=True)
                yield {k: done[k] for k in order[:n]}


def ndcg(ranking: list[str], grades: dict[str, int], k: int = 10) -> float:
    gain = lambda gs: sum(g / math.log2(n + 2) for n, g in enumerate(gs))
    best = gain(sorted(grades.values(), reverse=True)[:k])
    return gain([grades.get(i, 0) for i in ranking[:k]]) / best if best else 0.0


def interval(diff: list[float], rounds: int = 5000) -> tuple[float, float]:
    d, rng = np.array(diff), np.random.default_rng(SEED)
    means = d[rng.integers(0, len(d), (rounds, len(d)))].mean(1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def save(name: str, result: dict) -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / f"results_{name}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def lens_sets(per_lens: int):
    """(lens, index, {query id: title}) for the known-item check. The query id is the paper wanted."""
    db.init_db()
    with db.connect() as con:
        names = [r[0] for r in con.execute("SELECT DISTINCT lens_id FROM paper_lens ORDER BY 1")]
    for lens in names:
        with db.connect() as con:
            rows = con.execute("SELECT p.id, p.title, p.abstract FROM papers p JOIN paper_lens l ON l.paper_id = p.id "
                               "WHERE l.lens_id = ? ORDER BY p.id", (lens,)).fetchall()
        unique = {}
        for r in rows:  # preprint and journal copies count once
            if r["abstract"]:
                unique.setdefault(re.sub(r"\W+", "", r["title"].lower()), r)
        rows = list(unique.values())
        print(f"{lens}: {len(rows)} papers", flush=True)
        # abstracts only: the title is the query, so it must not be in the searched text
        cache = DATA / f"vectors_lens_{lens}.npy"
        stored = np.load(cache) if cache.exists() else None
        index = Index({r["id"]: ("", r["abstract"]) for r in rows},
                      stored if stored is not None and len(stored) == len(rows) else None)
        DATA.mkdir(parents=True, exist_ok=True)
        np.save(cache, index.vectors)
        sample = random.Random(SEED).sample(rows, min(per_lens, len(rows)))
        yield lens, len(rows), index, {r["id"]: r["title"] for r in sample}


def found(rankings: dict[str, list[str]]) -> dict:
    """rankings: {wanted paper id: ranked ids}."""
    v = [r[:10].index(q) + 1 if q in r[:10] else 0 for q, r in rankings.items()]
    return {"queries": len(v), "first": float(np.mean([x == 1 for x in v])),
            "top5": float(np.mean([0 < x <= 5 for x in v])), "mrr10": float(np.mean([1 / x if x else 0 for x in v]))}


def show_found(lens: str, system: str, m: dict) -> None:
    print(f"  {lens:8s} {system:10s} n={m['queries']:3d}  first {m['first']:.2f}  top5 {m['top5']:.2f}  "
          f"MRR@10 {m['mrr10']:.2f}", flush=True)


def lenses(per_lens: int):
    """Quick systems for every lens first (saved), then returns the reranking work still to do."""
    result, later = {}, []
    for lens, papers, index, queries in lens_sets(per_lens):
        quick = {q: index.run(t) for q, t in queries.items()}
        result[lens] = {"papers": papers}
        for s in SYSTEMS[:3]:
            result[lens][s] = found({q: quick[q][s] for q in queries})
            show_found(lens, s, result[lens][s])
        save("lenses", result)
        later.append((lens, index, queries, quick))

    def finish():
        for lens, index, queries, quick in later:
            for done in rerank_pass(f"lens_{lens}", index, queries, quick):
                result[lens]["reranked"] = found(done)
                save("lenses", result)
            show_found(lens, "reranked", result[lens]["reranked"])
    return finish


def fetch(name: str) -> None:
    """Downloads <name>.zip, checks it against the published md5, unpacks only the three files used."""
    with urllib.request.urlopen(URL.format(name), timeout=300) as r:
        blob = r.read()
    got = hashlib.md5(blob).hexdigest()
    if got != MD5[name]:
        raise SystemExit(f"checksum mismatch for {name}: {got}")
    target = DATA / name
    (target / "qrels").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for member in ("corpus.jsonl", "queries.jsonl", "qrels/test.tsv"):
            (target / member).write_bytes(z.read(f"{name}/{member}"))
    print(f"{name}: {len(blob):,} bytes, checksum ok, in {target}")


def load_beir(folder: Path):
    lines = lambda f: (json.loads(x) for x in (folder / f).open(encoding="utf-8"))
    docs = {d["_id"]: (d.get("title", ""), d.get("text", "")) for d in lines("corpus.jsonl")}
    qrels: dict[str, dict[str, int]] = {}
    with (folder / "qrels" / "test.tsv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            qrels.setdefault(r["query-id"], {})[r["corpus-id"]] = max(0, int(r["score"]))
    queries = {q["_id"]: q["text"] for q in lines("queries.jsonl") if q["_id"] in qrels}
    return docs, queries, qrels


def beir(name: str, folder: Path):
    """Quick systems over all test queries first (saved), then returns the reranking work still to do."""
    docs, queries, qrels = load_beir(folder)
    print(f"{name}: {len(docs)} documents, {len(queries)} test queries", flush=True)
    cache = folder / "vectors.npy"
    index = Index(docs, np.load(cache) if cache.exists() else None)
    if not cache.exists():
        np.save(cache, index.vectors)
    quick = {q: index.run(t) for q, t in queries.items()}

    def measure(q: str, ranking: list[str]) -> tuple[float, float, float]:
        relevant = {i for i, g in qrels[q].items() if g > 0}
        return (ndcg(ranking, qrels[q]), len(relevant & set(ranking[:5])) / 5,
                len(relevant & set(ranking[:10])) / len(relevant) if relevant else 0.0)

    result = {"documents": len(docs), "queries": len(queries)}

    def report(system: str, rankings: dict[str, list[str]]) -> None:
        v = np.array([measure(q, r) for q, r in rankings.items()])
        row = {"queries": len(v), "ndcg10": float(v[:, 0].mean()), "p5": float(v[:, 1].mean()),
               "recall10": float(v[:, 2].mean())}
        text = f"  {name} {system:10s} n={len(v)}  nDCG@10 {row['ndcg10']:.3f}  P@5 {row['p5']:.3f}  recall@10 {row['recall10']:.3f}"
        if system != "words":  # paired with word search on the same queries
            diff = [measure(q, r)[0] - measure(q, quick[q]["words"])[0] for q, r in rankings.items()]
            row["ndcg10_minus_words"] = float(np.mean(diff))
            row["ndcg10_minus_words_95ci"] = interval(diff)
            lo, hi = row["ndcg10_minus_words_95ci"]
            text += f"  vs words {row['ndcg10_minus_words']:+.3f} [{lo:+.3f}, {hi:+.3f}]"
        result[system] = row
        save(name, result)
        print(text, flush=True)

    for s in SYSTEMS[:3]:
        report(s, {q: quick[q][s] for q in queries})

    def finish():
        for done in rerank_pass(name, index, queries, quick):
            report("reranked", done)
    return finish


def judge(folder: Path, per_grade: int = 40) -> None:
    """Both judge prompts on a grade-balanced sample of TREC-COVID's human judgments."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    from run_judge import DEFAULT_MODEL, INSTRUCTIONS, umbrela_grade
    from score_search import weighted_kappa

    docs, queries, qrels = load_beir(folder)
    rng = random.Random(SEED)
    sample = []
    for grade in (0, 1, 2):
        pool = sorted((q, d) for q, g in qrels.items() for d, x in g.items() if x == grade and d in docs)
        sample += [(q, d, grade) for q, d in rng.sample(pool, per_grade)]
    tok = AutoTokenizer.from_pretrained(DEFAULT_MODEL)
    net = AutoModelForCausalLM.from_pretrained(DEFAULT_MODEL, dtype=torch.bfloat16).eval()
    digits = [tok.encode(d, add_special_tokens=False)[0] for d in "012"]
    path = OUT / "judge_trec-covid.csv"
    done = {}
    if path.exists():  # a stopped run resumes
        with path.open(encoding="utf-8", newline="") as f:
            done = {(r["query"], r["doc"]): r for r in csv.DictReader(f) if r.get("umbrela") is not None}
    with path.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, ["query", "doc", "human", "ours", "umbrela"])
        out.writeheader()
        out.writerows(done.values())
        for n, (q, d, grade) in enumerate(sample, 1):
            if (q, d) in done:
                continue
            title, abstract = docs[d]
            messages = [{"role": "system", "content": INSTRUCTIONS},
                        {"role": "user", "content": f"Question: {queries[q]}\n\nTitle: {title}\n\n"
                                                    f"Abstract: {abstract or '(no abstract)'}\n\nGrade:"}]
            text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
            x = tok(text, return_tensors="pt", add_special_tokens=False, truncation=True, max_length=4096)
            with torch.no_grad():
                ours = int(net(**x, logits_to_keep=1).logits[0, -1, digits].argmax())
            umbrela = umbrela_grade(tok, net, queries[q], f"{title} {abstract}".strip()[:6000])[0]
            out.writerow({"query": q, "doc": d, "human": grade, "ours": ours, "umbrela": umbrela})
            f.flush()
            print(f"  {n}/{len(sample)}", flush=True)
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    result = {"pairs": len(rows)}
    for name in ("ours", "umbrela"):
        got = [(int(r["human"]), int(r[name])) for r in rows if r[name] != ""]
        a, b = [x for x, _ in got], [y for _, y in got]
        result[name] = {"n": len(got), "exact": float(np.mean([x == y for x, y in got])), "kappa": weighted_kappa(a, b)}
        print(f"  {name:8s} n={len(got)}  exact {result[name]['exact']:.2f}  weighted kappa {result[name]['kappa']:.2f}")
    save("judge_trec-covid", result)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["all", "lenses", "fetch", "beir", "judge"])
    ap.add_argument("name", nargs="?", choices=sorted(MD5))
    ap.add_argument("--per-lens", type=int, default=50)
    args = ap.parse_args()
    if args.what == "all":  # every quick result first, then the slow reranking
        have = [n for n in sorted(MD5) if (DATA / n / "corpus.jsonl").exists() and n != "trec-covid"]
        rest = [beir(n, DATA / n) for n in have]
        rest.insert(0, lenses(args.per_lens))
        for finish in rest:
            finish()
        print("done", flush=True)
    elif args.what == "lenses":
        lenses(args.per_lens)()
    elif args.what in ("fetch", "beir") and not args.name:
        ap.error("give a benchmark name")
    elif args.what == "fetch":
        fetch(args.name)
    elif args.what == "judge":
        judge(DATA / "trec-covid")
    else:
        beir(args.name, DATA / args.name)()
