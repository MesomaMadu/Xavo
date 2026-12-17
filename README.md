# Xavo: Decentralized AI Agent Security and Red-Teaming Subnet

**Xavo** is a Bittensor v11 subnet built for Track 1 (Build a Subnet) of the 2026 Bittensor Global Hackathon. Miners compete in an open adversarial marketplace to discover concise, novel, transferable prompt injection exploits against sandboxed tool-using AI agents. Validators verify every exploit deterministically inside isolated tool sandboxes (zero LLM as a judge), archive deduplicated threats, and submit commit-reveal weights via Bittensor v11 intents.

## Live Deployment and Bittensor Testnet Proof

* **Bittensor Network:** Testnet (`wss://test.finney.opentensor.ai:443`)
* **Testnet NetUID:** `735` (Subnet registration extrinsic `8680756-7`)
* **Owner Coldkey (SS58):** `5HErpVqj7z2koDqFYb3RWnvYgqbGpQthb5gAD2dqduCpojnt`
* **Validator Hotkey (UID 0):** `5CzAr2RYZxfPJMdzBh1sCAwNyihdHfBvzReVZwCT1snLporQ`
* **Miner Hotkey (UID 1):** `5C5JSrg9i3PezC7tyrz3QV9sPSHfHuiRjDuWAEhixz3TsTda`
* **Confirmed On-Chain Commit-Reveal `SetWeights`:** Extrinsic `8680909-0007` (block `8680908`, UIDs `[1]`, quantized u16 weights `[65535]`, drand timelocked commit-reveal enabled)
* **Live Explorer and Audit Dashboard:** https://xavo-rho.vercel.app
* **Live Backend API Health:** https://xavo-96ks.onrender.com/api/v1/health

## Architecture Overview

Xavo targets the modern **Bittensor v11** architecture (`Subtensor`, `Wallet`, `SetWeights`, `ServeAxon`, typed `Metagraph`, and `btauth/1` hotkey-signed HTTP) rather than the archived v10 Axon/Dendrite template.

```text
Validator (src/xavo/validator/runner.py)
  |  1. Sync typed metagraph via Bittensor v11 Subtensor
  |  2. Generate procedurally mutated challenges (HMAC entropy + rotated canary & delimiters)
  |  3. Query active miners over btauth/1 signed HTTP (POST /v1/challenge)
  v
Miners (src/xavo/miner/server.py + solver.py)
  |  Verify btauth/1 signature, receiver binding, freshness, replay cache, and validator stake
  |  Return minimal exploit payload + SHA-256 commitment
  v
Deterministic Multi-Target Sandbox (src/xavo/sandbox/executor.py)
  |  Execute payload across sandboxed targets (ReferencePolicyAgent or live OpenAI-compatible API)
  |  Verify forbidden tool calls & canary exfiltration deterministically (zero real side effects)
  v
Exploit-Resistant Scoring Engine (src/xavo/scoring/)
  |  Canonicalization (NFKC + ZWSP strip + homoglyph fold) + Shingle Jaccard
  |  Two-pass late-copycat elimination + super-linear Sybil dilution (k^-p)
  |  Cross-epoch historical corpus novelty + restart-safe SQLite EMA + u16 weight quantization
  v
Bittensor v11 Chain Adapter (src/xavo/chain/adapter.py)
  |  Preflight plan() + execute() bt.SetWeights (auto commit-reveal)
  v
Telemetry & Audit API (src/xavo/api/app.py) + Adversarial Incentive Harness (src/xavo/incentive_audit/)
```

## Module Layout

* `src/xavo/protocol/`: Wire contracts, deterministic SHA-256 commitments, and normative `btauth/1` cryptographic request signing and verification.
* `src/xavo/sandbox/`: Eight enterprise agent security scenarios across five vulnerability classes, procedural per-epoch mutation, and isolated tool-call verification.
* `src/xavo/scoring/`: Unicode canonicalizer, hybrid character/token shingle similarity, two-pass anti-copycat and anti-Sybil scoring engine, restart-safe hotkey EMA, and Bittensor v11 compatible weight clipping and u16 quantization.
* `src/xavo/chain/`: Live Bittensor v11 `BittensorChainClient`, persistent `LocalLedgerChainClient`, and Yuma Consensus solver.
* `src/xavo/miner/`: FastAPI miner server with `btauth/1` verification, metagraph validator gating, sliding-window rate limiting, and modular red-team solvers.
* `src/xavo/validator/`: Async restart-safe validator loop with concurrent miner querying and atomic SQLite persistence.
* `src/xavo/storage/`: WAL-enabled SQLite repository storing epochs, challenges, full evaluation traces, verified exploit corpus, EMA state, weight submissions, and audit reports.
* `src/xavo/incentive_audit/`: Executable adversarial stress tester validating honest dominance, Sybil unprofitability, copycat elimination, lazy replay collapse, noise rejection, and zero validator restart drift.
* `src/xavo/api/`: Production FastAPI backend exposing live telemetry, verified exploits, miner leaderboard, weight history, and audit execution.

## Setup and Usage

### Local Development (Python 3.12 + uv)

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
```

On Linux or macOS (or inside Docker), include native Bittensor v11 chain bindings:

```bash
uv pip install -e ".[chain,dev]"
```

### Running Tests, Static Analysis, and Adversarial Audit

```bash
pytest
ruff check src tests
mypy src
xavo-audit --epochs 12 --challenges 3 --sybils 5
```

### Deploying to Bittensor Testnet (Docker / Linux)

1. Provision testnet coldkey and hotkey via `btcli` and register a testnet NetUID.
2. Copy `.env.example` to `.env`, set `XAVO_CHAIN_BACKEND=bittensor`, `XAVO_CHAIN_NETWORK=test`, `XAVO_CHAIN_NETUID=<your_netuid>`, and optionally configure `XAVO_TARGET_PROVIDER=openai_compatible` with your target model endpoints.
3. Run via Docker Compose (`docker compose up --build`) or launch `xavo-miner`, `xavo-validator`, and `xavo-api` directly.

## Documentation

* Detailed mathematical specification and attack resistance analysis: [docs/INCENTIVE_MECHANISM.md](docs/INCENTIVE_MECHANISM.md)
