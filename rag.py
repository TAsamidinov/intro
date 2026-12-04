# rag.py -- Block 4: retrieval over the household's rule documents in docs/, every chunk with a citable id.
#   chunk:  each "## Heading" section of docs/<file>.md becomes one chunk with id <file>.md#<heading-slug>
#   index:  `python main.py index` embeds all chunks with nomic-embed-text into index/rules.json
#   search: embed the question, rank chunks by cosine similarity, keep the top K above RAG_MIN_SCORE
import json
import math
import re
import config


def slug(heading):
    return re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")


def chunks(docs_dir=None):
    out = []
    for path in sorted((docs_dir or config.DOCS_DIR).glob("*.md")):
        title, heading, lines = path.stem, None, []

        def flush():
            if heading and lines:
                out.append({"id": f"{path.name}#{slug(heading)}", "text": f"{title} / {heading}: {' '.join(lines)}"})

        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
            elif line.startswith("## "):
                flush()
                heading, lines = line[3:].strip(), []
            elif line.strip():
                lines.append(line.strip())
        flush()
    return out


def embed(llm, texts):
    resp = llm.embeddings.create(model=config.EMBED_MODEL, input=texts)
    usage = getattr(resp, "usage", None)
    tokens = getattr(usage, "prompt_tokens", 0) or sum(len(t) // 4 for t in texts)
    return [d.embedding for d in resp.data], tokens


def build_index(llm):
    items = chunks()
    vectors, _ = embed(llm, [config.DOC_PREFIX + c["text"] for c in items])
    for c, v in zip(items, vectors):
        c["vector"] = v
    config.INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.INDEX_PATH.write_text(json.dumps({"embed_model": config.EMBED_MODEL, "chunks": items}), encoding="utf-8")
    return len(items)


def _cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def search(llm, question, k=None, min_score=None):
    """Return ([(id, score, text)], embedding tokens). Weak matches are dropped: no context beats wrong context."""
    if not config.INDEX_PATH.exists():
        raise FileNotFoundError("rule index missing: run `python main.py index` first")
    index = json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))["chunks"]
    (qv,), tokens = embed(llm, [config.QUERY_PREFIX + question])
    ranked = sorted(((_cosine(qv, c["vector"]), c) for c in index), key=lambda p: -p[0])
    keep = [(c["id"], round(s, 3), c["text"]) for s, c in ranked[:k or config.RAG_TOP_K]
            if s >= (config.RAG_MIN_SCORE if min_score is None else min_score)]
    return keep, tokens
