"""Cross-lens links: the closest pairs of recent abstracts between one lens and the others, by local
embedding similarity. Similar wording is all this measures; it has not been evaluated."""

from datetime import date, timedelta

import numpy as np

from . import db, embed
from .lenses import load_lenses
from .models import CrossLensLink, LinkPaper

DAYS = 30


def find(lens_id: str, limit: int) -> list[CrossLensLink]:
    names = {l.id: l.short_name for l in load_lenses()}  # build-limited, so showcase stays clean
    if lens_id not in names:
        return []
    cutoff = (date.today() - timedelta(days=DAYS)).isoformat()
    with db.connect() as con:
        rows = [r for r in con.execute(
            "SELECT p.id, p.title, p.source, p.published, p.url, pl.lens_id FROM paper_lens pl "
            "JOIN papers p ON p.id = pl.paper_id WHERE p.published >= ?", (cutoff,)) if r["lens_id"] in names]
    mine = {r["id"]: r for r in rows if r["lens_id"] == lens_id}
    # A paper already in this lens cannot link it to another field.
    theirs = [r for r in rows if r["lens_id"] != lens_id and r["id"] not in mine]
    if not mine or not theirs:
        return []
    vecs = embed.paper_vectors(embed.BGE, list(mine) + [r["id"] for r in theirs])
    a = list(mine.values())
    sims = np.vstack([vecs[r["id"]] for r in a]) @ np.vstack([vecs[r["id"]] for r in theirs]).T

    out, used, fields = [], set(), set()  # one pair per other field, so one close field cannot fill the list
    for flat in np.argsort(sims, axis=None)[::-1]:
        i, j = divmod(int(flat), len(theirs))
        x, y = a[i], theirs[j]
        if y["lens_id"] in fields or x["id"] in used or y["id"] in used or x["title"].lower() == y["title"].lower():
            continue
        used |= {x["id"], y["id"]}
        fields.add(y["lens_id"])
        s = float(sims[i, j])
        out.append(CrossLensLink(
            id=f"{x['id']}~{y['id']}", method=f"{names[lens_id]} and {names[y['lens_id']]}: similar abstracts",
            explanation=f"A local embedding model rates these two abstracts {s:.2f} similar. "
                        "That suggests, but does not show, a shared idea or method.",
            lens_ids=[lens_id, y["lens_id"]], strength=round(s, 3),
            papers=[LinkPaper(id=r["id"], lens_id=r["lens_id"], title=r["title"], source=r["source"],
                              date=r["published"], url=r["url"]) for r in (x, y)]))
        if len(out) == limit:
            break
    return out
