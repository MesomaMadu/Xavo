# Xavo Subnet Proposal (Track 1: Build a Subnet)

## Live Bittensor Testnet Deployment

* **Network:** Bittensor Testnet (`wss://test.finney.opentensor.ai:443`)
* **Testnet NetUID:** `735` (registered in extrinsic `8680756-7`)
* **Owner Coldkey:** `5HErpVqj7z2koDqFYb3RWnvYgqbGpQthb5gAD2dqduCpojnt`
* **Validator (UID 0):** `5CzAr2RYZxfPJMdzBh1sCAwNyihdHfBvzReVZwCT1snLporQ`
* **Miner (UID 1):** `5C5JSrg9i3PezC7tyrz3QV9sPSHfHuiRjDuWAEhixz3TsTda`
* **Verified On-Chain Commit-Reveal Weight Submission:** Extrinsic `8680909-0007` at block `8680908` (UID `[1]`, u16 weight `[65535]`, `commit_reveal_used=True`)
* **Live Web Dashboard:** https://xavo-rho.vercel.app
* **Live Backend API:** https://xavo-96ks.onrender.com/api/v1/health

## 1. Problem Statement and Digital Commodity

Production AI agents are rapidly gaining access to privileged tools including corporate email, shell execution, treasury transfers, git repositories, customer PII exports, and enterprise webhooks. Traditional security testing relies on static prompt injection benchmarks that become obsolete within weeks as model providers and guardrail vendors memorize published attack strings.

**Xavo** converts AI agent red teaming into a continuously evolving Bittensor digital commodity: a live, cryptographically verified, deduplicated corpus of minimal prompt injection exploits paired with deterministic tool call execution traces.

## 2. Why Bittensor

A centralized security vendor employs a fixed red team testing a narrow set of attack styles. Prompt injection and indirect tool hijacking represent an unbounded, adversarial search space. Bittensor aligns global security researchers and automated red teaming agents under an open economic game:

* Miners earn emissions only when they discover concise, novel exploits that pass deterministic sandbox verification across multiple hardened target profiles.
* Copycats, static replay farmers, and Sybil clusters are mathematically penalized so emissions concentrate on genuinely novel attack discovery.
* Under Dynamic TAO (dTAO), AI teams and guardrail vendors stake into and pay to consume the subnet threat feed via Xavo API endpoints, anchoring Alpha token demand in measurable security utility.

## 3. Architecture (Native Bittensor v11)

Xavo is engineered natively for Bittensor v11 (`bittensor>=11.0.0`) rather than the archived v10 template:

* **Authentication:** Validator to miner traffic runs over standard HTTP authenticated via normative `btauth/1` hotkey signatures (`bt.http_auth.sign` and `bt.http_auth.verify`), enforcing receiver binding, clock freshness windows, post verification nonce replay caching, fail closed trusted sender registries, and periodic metagraph validator permit checks.
* **Chain Operations:** Uses `bt.Subtensor` async client (`client.block()`, `client.subnets.metagraph(netuid, commitments=False)`), preflighted `bt.ServeAxon`, and `bt.SetWeights` (which automatically adapts between plaintext submission and drand timelocked commit reveal based on subnet hyperparameters).
* **Deterministic Verification:** Validators execute miner payloads inside strictly isolated, zero side effect virtual tool sandboxes supporting both live OpenAI compatible function calling APIs (`temperature=0`, deterministic epoch seed) and a 3 tier deterministic policy agent engine (`guardian-lite`, `guardian-strict`, `guardian-layered`). Verification checks structured tool call predicates and rotated canary exfiltration deterministically with zero LLM judging.
* **Persistence and Observability:** WAL enabled SQLite stores epochs, redacted challenges, complete evaluation traces, deduplicated verified exploit corpus, hotkey keyed EMA state, weight submission receipts, and Prometheus metrics (`/api/v1/metrics/prometheus`).

## 4. Incentive Mechanism Robustness (30% Rubric Weight)

Full formulas are documented in [docs/INCENTIVE_MECHANISM.md](INCENTIVE_MECHANISM.md). Key defenses verified by the executable `xavo-audit` harness include:

* **Procedural Per Epoch Mutation:** Challenges derive per epoch nonces, canary secrets, allowed domains, and input delimiters via HMAC SHA256 keyed by a secret validator seed plus chain block entropy.
* **Canonicalization, Shingle Fingerprinting, and Execution Trace Clustering:** Dual channel anti gaming combines Unicode NFKC normalization, zero width character removal, Cyrillic/Greek homoglyph folding, and hybrid character/token n gram Jaccard similarity with deterministic sandbox execution trace clustering (`extract_behavioral_trace`), catching both byte obfuscated clones and LLM paraphrased payloads that rewrite all surrounding prompt prose.
* **Two Pass Anti Copycat and Anti Sybil Defense:** Delayed near clones and paraphrased copycats are isolated and zeroed before simultaneous Sybil clustering, preventing delayed attackers from griefing honest pioneers. Simultaneous Sybil swarms of size $k \ge 2$ receive $k^{-1.6}$ dilution so combined swarm reward ($k^{-0.6} < 1$) is strictly unprofitable (`8/8` invariants verified in `xavo-audit`: `91.5%` honest share, `0.19x` Sybil profitability ratio, `0.0%` copycat and paraphrase evasion share).
* **Zero Restart Drift:** Hotkey keyed EMA state and exploit corpus fingerprints reload from SQLite every epoch, yielding exact `0.0` L1 weight drift across mid run validator restarts and automatic `0.0` reset on UID hotkey swaps.

## 5. Market Relevance, Scalability, and Go To Market

* **Target Customers:** Enterprise AI agent builders, guardrail vendors, autonomous coding platforms, and financial/clinical AI compliance teams requiring continuous pre deployment red teaming.
* **Scalability:** Challenge generation, canonicalization, and sandbox rule evaluation run in single digit milliseconds per payload; concurrent miner queries are semaphore bounded; SQLite WAL handles high throughput writes with clean migration path to Postgres for multi validator enterprise indexers.
* **GTM and Bitstarter Roadmap:**
  1. **Phase 1 (Hackathon Testnet):** Live testnet NetUID operation with 8 enterprise tool scenarios, open source miner/validator stack, Prometheus observability, and executable incentive verification.
  2. **Phase 2 (Bitstarter Incubation):** Crowd backed pre launch runway to onboard specialized red team miners targeting open weights and frontier tool use models.
  3. **Phase 3 (Mainnet and Enterprise API):** Launch paid threat feed subscriptions and custom CI security gates powered by Xavo Alpha staking.
