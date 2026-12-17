/**
 * Real Substrate / Bittensor browser extension detector + read-only SS58 hotkey lookup.
 * Uses the standard Substrate `window.injectedWeb3` protocol (Bittensor Wallet, Polkadot.js,
 * Talisman, SubWallet) without faking wallet connections or requesting MetaMask.
 */

export interface SubstrateAccount {
  address: string;
  name?: string;
  source: string;
}

interface InjectedProvider {
  enable: (originName: string) => Promise<{
    accounts: {
      get: () => Promise<Array<{ address: string; name?: string }>>;
    };
  }>;
}

declare global {
  interface Window {
    injectedWeb3?: Record<string, InjectedProvider>;
  }
}

const KNOWN_SUBSTRATE_EXTENSIONS: Array<{ key: string; label: string }> = [
  { key: "bittensor-wallet", label: "Bittensor Wallet" },
  { key: "polkadot-js", label: "Polkadot.js" },
  { key: "talisman", label: "Talisman" },
  { key: "subwallet-js", label: "SubWallet" },
];

export function detectSubstrateExtensions(): Array<{ key: string; label: string }> {
  if (typeof window === "undefined" || !window.injectedWeb3) {
    return [];
  }
  const available: Array<{ key: string; label: string }> = [];
  for (const ext of KNOWN_SUBSTRATE_EXTENSIONS) {
    if (window.injectedWeb3[ext.key]) {
      available.push(ext);
    }
  }
  for (const key of Object.keys(window.injectedWeb3)) {
    if (!available.some((item) => item.key === key)) {
      available.push({ key, label: key });
    }
  }
  return available;
}

export async function connectSubstrateExtension(
  providerKey: string,
): Promise<SubstrateAccount[]> {
  const provider = window.injectedWeb3?.[providerKey];
  if (!provider) {
    throw new Error(`Substrate wallet extension "${providerKey}" was not detected.`);
  }
  const enabled = await provider.enable("Xavo Subnet Explorer");
  const accounts = await enabled.accounts.get();
  return accounts.map((acc) => ({
    address: acc.address,
    name: acc.name,
    source: providerKey,
  }));
}

export function isPlausibleSs58(value: string): boolean {
  const trimmed = value.trim();
  return /^[1-9A-HJ-NP-Za-km-z]{45,50}$/.test(trimmed);
}

export function shortenAddress(address: string, head = 6, tail = 5): string {
  if (address.length <= head + tail + 3) {
    return address;
  }
  return `${address.slice(0, head)}...${address.slice(-tail)}`;
}
