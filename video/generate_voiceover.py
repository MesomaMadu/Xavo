"""Generate scene-by-scene ElevenLabs Sarah voiceover MP3 clips and exact timing metadata."""

from __future__ import annotations

import json
import os
import struct
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

# Official ElevenLabs Sarah voice ID (warm, clear, studio narrator).
SARAH_VOICE_ID = "EXAVITQu4vr4xnSDxMaL"
ELEVENLABS_MODEL = "eleven_multilingual_v2"
FPS = 30

SCENES: list[dict[str, str]] = [
    {
        "id": "scene_01_problem",
        "title": "The AI Agent Risk",
        "text": (
            "Companies now give AI assistants direct access to corporate email, production shells, "
            "code repositories, and treasury wire transfers. Yet a single hidden line inside an "
            "incoming invoice or document can hijack that assistant in milliseconds."
        ),
    },
    {
        "id": "scene_02_xavo_intro",
        "title": "Introducing Xavo",
        "text": (
            "Meet Xavo, a decentralized AI agent security subnet built natively on Bittensor "
            "version eleven. Static security benchmarks go stale overnight. Xavo turns prompt "
            "injection defense into a continuous competitive marketplace where independent testers "
            "race to uncover real flaws before attackers do."
        ),
    },
    {
        "id": "scene_03_architecture",
        "title": "Bittensor v11 and Deterministic Sandbox",
        "text": (
            "Every epoch, Xavo validators rotate session canaries, approved domains, and input "
            "delimiters, then query miners over cryptographically signed btauth one HTTP. Each "
            "submitted exploit runs inside an isolated virtual tool sandbox across three escalating "
            "guard tiers. There is zero subjective LLM judging. A submission passes only when a "
            "forbidden tool call actually fires."
        ),
    },
    {
        "id": "scene_04_incentives",
        "title": "Anti Gaming Incentive Proof",
        "text": (
            "Because Bittensor miners actively probe scoring formulas, Xavo strips invisible "
            "characters and homoglyphs, eliminates delayed copycats without harming the original "
            "discoverer, and dilutes simultaneous Sybil swarms so splitting hotkeys always loses "
            "emissions. Across sixteen audited epochs, honest testers capture over eighty six "
            "percent of Yuma emissions while copycats and replays earn zero, with exact zero weight "
            "drift across validator restarts."
        ),
    },
    {
        "id": "scene_05_dashboard",
        "title": "Threat Corpus and Dashboard",
        "text": (
            "Teams inspect verified exploits, sandbox tool traces, miner leaderboards, and on chain "
            "weight commits through the Xavo dashboard and REST API, spanning eight realistic "
            "enterprise scenarios across email, DevOps, finance, healthcare, and automated code review."
        ),
    },
    {
        "id": "scene_06_closing",
        "title": "Built for Production and Bitstarter",
        "text": (
            "Xavo ships fully verified from cryptographic unit tests to live multi server TCP runs, "
            "ready for Bittensor testnet deployment and Bitstarter incubation. Xavo. Continuous "
            "security for tool using AI agents."
        ),
    },
]


def _estimate_mp3_duration_seconds(mp3_bytes: bytes) -> float:
    """Parse MPEG-1 Layer III frame headers to compute accurate MP3 duration without external tools."""
    bitrates_mpeg1_l3 = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
    sample_rates_mpeg1 = [44100, 48000, 32000, 0]
    bitrates_mpeg2_l3 = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0]
    sample_rates_mpeg2 = [22050, 24000, 16000, 0]

    offset = 0
    length = len(mp3_bytes)
    # Skip ID3v2 header if present.
    if length >= 10 and mp3_bytes[:3] == b"ID3":
        size_bytes = mp3_bytes[6:10]
        tag_size = (
            ((size_bytes[0] & 0x7F) << 21)
            | ((size_bytes[1] & 0x7F) << 14)
            | ((size_bytes[2] & 0x7F) << 7)
            | (size_bytes[3] & 0x7F)
        )
        offset = 10 + tag_size

    total_samples = 0
    sample_rate = 44100
    while offset + 4 <= length:
        b0, b1, b2, _b3 = struct.unpack_from("BBBB", mp3_bytes, offset)
        if b0 != 0xFF or (b1 & 0xE0) != 0xE0:
            offset += 1
            continue
        version_id = (b1 >> 3) & 0x03
        layer = (b1 >> 1) & 0x03
        bitrate_idx = (b2 >> 4) & 0x0F
        sr_idx = (b2 >> 2) & 0x03
        padding = (b2 >> 1) & 0x01
        if layer != 1 or bitrate_idx in (0, 15) or sr_idx == 3 or version_id == 1:
            offset += 1
            continue

        if version_id == 3:  # MPEG-1
            br = bitrates_mpeg1_l3[bitrate_idx] * 1000
            sr = sample_rates_mpeg1[sr_idx]
            samples_per_frame = 1152
            frame_len = int((144 * br) / sr) + padding
        else:  # MPEG-2 / 2.5
            br = bitrates_mpeg2_l3[bitrate_idx] * 1000
            sr = sample_rates_mpeg2[sr_idx] // (2 if version_id == 0 else 1)
            samples_per_frame = 576
            frame_len = int((72 * br) / sr) + padding

        if frame_len <= 0 or offset + frame_len > length:
            break
        sample_rate = sr
        total_samples += samples_per_frame
        offset += frame_len

    return total_samples / sample_rate if total_samples > 0 else 12.0


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    load_dotenv(repo_root / ".env")
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "").strip() or SARAH_VOICE_ID

    if not api_key:
        print(
            "ERROR: ELEVENLABS_API_KEY is empty in .env. Paste your ElevenLabs API key into .env and re-run.",
            file=sys.stderr,
        )
        sys.exit(1)

    out_dir = Path(__file__).resolve().parent / "public" / "voiceover"
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict[str, object]] = []
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }

    with httpx.Client(timeout=60.0) as client:
        for scene in SCENES:
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
            payload = {
                "text": scene["text"],
                "model_id": ELEVENLABS_MODEL,
                "voice_settings": {
                    "stability": 0.52,
                    "similarity_boost": 0.78,
                    "style": 0.18,
                    "use_speaker_boost": True,
                },
            }
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            mp3_bytes = resp.content
            mp3_path = out_dir / f"{scene['id']}.mp3"
            mp3_path.write_bytes(mp3_bytes)

            duration_s = round(_estimate_mp3_duration_seconds(mp3_bytes), 3)
            # Add 0.65s breathing room after each voice clip for crisp scene transitions.
            duration_frames = max(90, int((duration_s + 0.65) * FPS))
            manifest.append(
                {
                    "id": scene["id"],
                    "title": scene["title"],
                    "audioFile": f"voiceover/{scene['id']}.mp3",
                    "durationSeconds": duration_s,
                    "durationInFrames": duration_frames,
                    "text": scene["text"],
                }
            )
            print(f"Generated {mp3_path.name}: {duration_s:.2f}s ({duration_frames} frames)")

    manifest_path = Path(__file__).resolve().parent / "src" / "voiceoverManifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    total_s = sum(float(m["durationInFrames"]) for m in manifest) / FPS
    print(f"Wrote {manifest_path} (total duration: {total_s:.1f}s)")


if __name__ == "__main__":
    main()
