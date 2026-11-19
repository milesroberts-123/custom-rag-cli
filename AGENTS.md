# AGENTS.md

This repository has three independent Python projects: the Snakemake workflow
at the repository root (`workflow/`, `config/`, `.test/`), the Streamlit review
app in `review_app/`, and the original LlamaIndex RAG CLI in `src/`. The RAG CLI
has no tests or packaging; the Snakemake workflow and review app have
lint/format/test checks in CI.

## Running

- Entrypoint: `src/custom_rag_cli.py`. Invoke it with an interpreter that has
  the conda env from `setup.yaml`; the shebang is a hardcoded Savio/GCP path
  (`/global/scratch/users/milesroberts/envs/ollama/bin/python`) and the local
  `python3` does not have `llama_index`.
- Ollama must already be running (`ollama serve`), with the requested model
  pulled. No host is configured in code, so the LlamaIndex Ollama client uses
  its default `http://localhost:11434`.
- `--files` is a directory, not a file. The README example uses `papers/`, but
  that directory is not checked in, so it must exist and contain PDFs first.
- `context_window=1024` is set intentionally in `custom_rag_cli.py` to limit
  memory. Do not raise it without a reason.
- The Click decorator above `main()` is separated from it by commented-out
  `cli` code. It still decorates `main`, and `main()` at the bottom is the
  Click entrypoint; do not "clean up" that block without rewiring the CLI.

## Paper retrieval

- `src/retrive_k-mer_papers.py` is a separate script, not part of the RAG CLI.
  It requires the `pypaperretriever` package in its Python environment,
  searches PubMed, downloads PDFs into `PDFs/`, and extracts images. It makes
  live network calls and writes files; only run it intentionally. No
  environment file for it is checked in.
- Filename and env spellings (`retrive`, `pypaperretriver`) are inconsistent.
  Keep existing paths unless you are deliberately renaming them.

## Snakemake workflow

- Run from the repo root; `config/` holds curated inputs, `results/` holds everything fetched or generated.
- Before committing under `workflow/`, `config/`, or `.test/`: `snakefmt --check workflow/`, `scripts/lint-snakemake.sh`, and `ruff check` / `ruff format --check` for Python.
- Models run locally on the Savio H200 node (`workflow/savio/run.sh` starts the server job); Slurm logs live in `.snakemake/slurm_logs/`.
- Savio sync is git-only: commit and push locally, then `git pull` in the scratch clone.
- **Read `docs/snakemake.md` before editing any rule, config key, labeler, or fetch step.** It records the DAG shape, batching contracts, labeler evidence rules, and the failures those rules prevent. Update it when behavior changes; keep this file to commands and constraints.
## Review app

- `review_app/` is a Streamlit app backed by SQLite at
  `results/review/review.db`. It reads `results/labels.tsv` and the fetched
  caches under `results/metadata/`; it must never modify `labels.tsv`.
- Start it with `bash review_app/run.sh`, or
  `streamlit run review_app/app.py`. Export with
  `python -m review_app.export`.
- SQLite assumes one shared app process. Do not run multiple app hosts against
  the same database on a network filesystem.
- Reviewer names are self-declared, not authenticated. Do not describe the
  event log as compliance-grade attribution.
- After changing the app or its data layer, run
  `pytest -q review_app/tests workflow/tests` and
  `ruff check review_app workflow/scripts workflow/tests`.

## Session transcripts

- Before every `git push`, run `scripts/export-session.sh <session-name>` and
  commit the new `transcripts/*.json.xz` with that push. The script uses
  `OPENCODE_SESSION_ID` for the current session.
- The default export is complete; `--sanitize` redacts tool inputs and outputs
  and should only be used when the transcript leaves the repo.

## Environment files

- `setup.yaml` is a `conda env export` snapshot with a hardcoded `prefix:`
  value for the Berkeley Savio cluster. Treat it as a reproducible spec for
  that cluster, not a portable lockfile.
- Verification is end-to-end: run the CLI against a small PDF directory with
  Ollama and the model available. There is no faster test target.
