#!/usr/bin/env bash
set -euo pipefail

# Xavo Bittensor v11 Testnet Deployment Helper
# Prerequisites: Linux/macOS environment with `pip install -e ".[chain]"` (provides `btcli` and `xavo-*`)
# and testnet TAO funded on your owner/validator/miner coldkeys.

NETWORK="${XAVO_CHAIN_NETWORK:-test}"
NETUID="${XAVO_CHAIN_NETUID:-}"
OWNER_WALLET="${XAVO_OWNER_WALLET:-xavo_owner}"
VALIDATOR_WALLET="${XAVO_VALIDATOR_WALLET:-xavo_val}"
VALIDATOR_HOTKEY="${XAVO_VALIDATOR_HOTKEY:-val_hot}"
MINER_WALLET="${XAVO_MINER_WALLET:-xavo_miner}"
MINER_HOTKEY="${XAVO_MINER_HOTKEY:-miner_hot}"
EXTERNAL_IP="${XAVO_MINER_EXTERNAL_IP:-127.0.0.1}"
MINER_PORT="${XAVO_MINER_PORT:-8091}"

echo "==> Step 1: Checking btcli availability"
command -v btcli >/dev/null 2>&1 || { echo "btcli not found. Install with: pip install -e '.[chain]'"; exit 1; }

echo "==> Step 2: Ensure coldkeys and hotkeys exist (safe to re-run; skips existing keys if declined)"
echo "Run manually if creating wallets for the first time:"
echo "  btcli wallet create --name ${OWNER_WALLET} --hotkey owner_hot"
echo "  btcli wallet create --name ${VALIDATOR_WALLET} --hotkey ${VALIDATOR_HOTKEY}"
echo "  btcli wallet create --name ${MINER_WALLET} --hotkey ${MINER_HOTKEY}"

if [[ -z "${NETUID}" ]]; then
  echo "==> Step 3: No XAVO_CHAIN_NETUID provided. Create a testnet subnet first:"
  echo "  btcli subnets create --network ${NETWORK} --wallet ${OWNER_WALLET}"
  echo "Then re-run with: XAVO_CHAIN_NETUID=<your_netuid> bash scripts/testnet_deploy.sh"
  exit 0
fi

echo "==> Step 4: Register validator and miner hotkeys on testnet netuid=${NETUID}"
btcli subnets register --network "${NETWORK}" --netuid "${NETUID}" --wallet "${VALIDATOR_WALLET}" --hotkey "${VALIDATOR_HOTKEY}" || true
btcli subnets register --network "${NETWORK}" --netuid "${NETUID}" --wallet "${MINER_WALLET}" --hotkey "${MINER_HOTKEY}" || true

echo "==> Step 5: Verify metagraph state on netuid=${NETUID}"
btcli subnets metagraph --network "${NETWORK}" --netuid "${NETUID}"

echo "==> Step 6: Launch commands (run each in its own terminal or systemd/tmux session)"
cat <<EOF

# Terminal 1: Start Xavo Miner (publishes ServeAxon and enforces btauth/1 + periodic metagraph sync)
XAVO_CHAIN_BACKEND=bittensor \\
XAVO_CHAIN_NETWORK=${NETWORK} \\
XAVO_CHAIN_NETUID=${NETUID} \\
XAVO_CHAIN_WALLET_NAME=${MINER_WALLET} \\
XAVO_CHAIN_HOTKEY_NAME=${MINER_HOTKEY} \\
XAVO_MINER_PORT=${MINER_PORT} \\
XAVO_MINER_EXTERNAL_IP=${EXTERNAL_IP} \\
XAVO_MINER_EXTERNAL_PORT=${MINER_PORT} \\
XAVO_MINER_SERVE_AXON_ON_STARTUP=true \\
xavo-miner

# Terminal 2: Start Xavo Validator (queries miners over btauth/1, verifies in sandbox, submits SetWeights)
XAVO_CHAIN_BACKEND=bittensor \\
XAVO_CHAIN_NETWORK=${NETWORK} \\
XAVO_CHAIN_NETUID=${NETUID} \\
XAVO_CHAIN_WALLET_NAME=${VALIDATOR_WALLET} \\
XAVO_CHAIN_HOTKEY_NAME=${VALIDATOR_HOTKEY} \\
xavo-validator

# Terminal 3: Start Xavo Telemetry and Corpus API
XAVO_CHAIN_BACKEND=bittensor \\
XAVO_CHAIN_NETWORK=${NETWORK} \\
XAVO_CHAIN_NETUID=${NETUID} \\
XAVO_API_HOST=0.0.0.0 \\
XAVO_API_PORT=8000 \\
xavo-api
EOF
