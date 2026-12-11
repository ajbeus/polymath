# Picking this up on another computer

Written 2026-12-10. Chat history and Claude's memory do not travel; this file, `CLAUDE.md`, `README.md`,
`NOTES.md` and `PRESENTATION.md` carry what matters.

## Not in git: bring these yourself
| What | Why | How |
|---|---|---|
| `backend\data\polymath.transfer.sqlite` | Papers, embeddings, saved feedback and the Claude scores (which cost money to make) | Copy by USB or cloud drive, and rename to `polymath.sqlite` |
| API key | Only needed to run new Claude scoring | Add to `.env` by hand; never commit or paste it into a chat |

Everything else that is ignored (`.venv`, `node_modules`, benchmark downloads, model files) is rebuilt.

## Set up (Windows, PowerShell)
Install Git and Docker Desktop. For work without Docker also install Python 3.12 or newer and Node 24.

```powershell
git clone https://github.com/ajbeus/polymath
cd polymath
Copy-Item .env.example .env
New-Item -ItemType Directory -Force backend\data
```

Put the database copy at `backend\data\polymath.sqlite`, then:

```powershell
$env:POLYMATH_BUILD = "full"
docker compose up -d --build
```

Open http://localhost:5180. The first build downloads a few things and takes a while.

For development and the evaluation scripts:

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
npm --prefix frontend install
```

The embedding model downloads itself on first use.

## Where things stand
- Built and pushed: digest, hybrid question search, rubric estimates, related fields, system page, Docker,
  cited answers, link explanations and the paper map. The map needs `python -m app.papermap` (from `backend\`) and
  the local answer writer needs the Qwen3-4B model (about 8 GB). Saved demo answers live only in the database.
- The digest shows the last 7 days, so pull new papers before presenting (stop the containers first):

```powershell
docker compose stop
cd backend; $env:POLYMATH_BUILD = "full"; .venv\Scripts\python -m app.ingest --source all; .venv\Scripts\python -m app.embed; cd ..
docker compose up -d
```

- Still open: find out what the course wants handed in; run through the demo in `PRESENTATION.md`; the
  license in `README.md` is TBD.
- Optional ideas: checking cited answers for faithfulness, the LLM judge on TREC-COVID
  (`eval/bench.py`, needs a 74 MB download) or with a larger model on a GPU.

## How we have been working
- Give commands in PowerShell.
- No more hand labeling by the project owner; use public benchmarks (`eval/benchmarks/plan.md`).
- Write the pass rule down before looking at a result, and report failures.
- Ask before anything that costs money, downloads files, or commits and pushes.

## A first message for the new session
> Read HANDOFF.md, CLAUDE.md and NOTES.md, check that the app runs, then tell me what is left to finish.
