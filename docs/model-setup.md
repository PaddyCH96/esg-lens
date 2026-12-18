# Prepare Hugging Face models

After installing the NLP dependencies and `en_core_web_sm`, prepare the models
before starting the API:

```sh
export HF_HOME=/workspace/.cache/huggingface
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
In a fresh chat verify the cache with `HF_HUB_OFFLINE=1` and check app health;
a matching environment version alone does not verify restored files.
