# Prepare Hugging Face models

After installing the NLP dependencies and `en_core_web_sm`, prepare the models
before starting the API:

```sh
export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
.venv/bin/python scripts/prepare_models.py
```

This loads spaCy and downloads both public FinBERT models using the application's
registry, then runs real ESG and sentiment inference on CPU. A token is not
required. Keep TLS verification enabled. Restricted environments must allow
`huggingface.co`, `*.huggingface.co`, and `*.hf.co` for metadata and model weights.

Verify the cache in a new process:

```sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python scripts/prepare_models.py
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/uvicorn esg_lens.api.main:app --host 127.0.0.1 --port 8010
```

Require `/api/v1/healthz` to return HTTP 200 with `models_loaded=true` before
submitting analyses. A working dashboard alone does not establish readiness.
Keep the same `HF_HOME` during preparation and startup. Include model preparation
in reusable environment setup before saving the prepared environment for future
chats; settings alone do not preserve models downloaded in a regular chat.

## Reusable environment setup

Use `bash scripts/setup_environment.sh` as the setup command. It installs CPU
dependencies, prepares both models, verifies offline inference, and runs the
offline suite. Run it in environment setup, then choose **Save for future chats**.
On a fresh instance, before installing packages or downloading weights, run
`bash scripts/verify_restore.sh`. The command uses the same default cache
location as setup. If setup used a custom HF_HOME, export it first.

Record the instance and saved setup version alongside the output. The script
checks package versions, prints the scoring configuration hash, runs both
classifiers offline and executes the test suite. It then waits for the real
application to report model and database readiness using a temporary database.
Running it in the original instance confirms local readiness only.

## Local setup and recovery

On a clean checkout with Python 3.12, run the following from the repository root.
The setup script uses the Linux CPU wheel index only on Linux. On macOS the
project pins select the native PyPI wheel. The default cache root is
`$HOME/.cache`, or `/workspace/.cache` inside a managed /workspace checkout.
Set HF_HOME explicitly before setup and reuse that value across shells.

```sh
export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
bash scripts/setup_environment.sh
.venv/bin/python -m pip check
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -m scripts.prepare_models
```

If startup stays at HTTP 503, check the model load log, verify the cache location
and run the preparation command online once before retrying offline. If startup
fails during database initialization, stop the app and make a SQLite backup
before retrying with a new build. Use a new output filename for each backup.
Never upload the database, model cache or .env to Git.

```sh
db="${DB_PATH:-data/esg_lens.db}"
backup="$(mktemp -d)/before-upgrade.db"
sqlite3 -readonly "$db" ".backup '$backup'"
sqlite3 -readonly "$backup" 'PRAGMA integrity_check; PRAGMA foreign_key_check;'
echo "$backup"
```

Expect `ok` and no foreign key rows. Keep a durable copy outside temporary
storage. Test startup on another copy by setting DB_PATH to the copy path.
For rollback, use the previous build with a separate copy of the pre-upgrade
backup. Keep the original untouched until row counts and references agree.
