"""Offline Whisper demonstration. No microphone, audio upload, remote service or freeform input."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

from backend.app.schemas import Command
from backend.app.simulation import create, project, transition

WEIGHTS = Path(".local/ggml-tiny.en.bin")
SHA256 = "921e4cf8686fdd993dcd081a5da5b6c365bfde1162e72b08d75ac75289920b1f"
URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.en.bin"
WAV = Path(".local/whisper-synthetic.wav")
PHRASE = "Yes. The accident is on the flyover deck."


def prepare():
    WEIGHTS.parent.mkdir(exist_ok=True)
    if not WEIGHTS.exists():
        import httpx

        tmp = WEIGHTS.with_suffix(".part")
        with (
            httpx.stream(
                "GET", URL, timeout=30, follow_redirects=True, trust_env=False
            ) as response,
            tmp.open("wb") as out,
        ):
            response.raise_for_status()
            if response.url.scheme != "https":
                raise ValueError("HTTPS required")
            for chunk in response.iter_bytes(65536):
                if out.tell() + len(chunk) > 77_704_715:
                    raise ValueError("Model too large")
                out.write(chunk)
        verify(tmp)
        tmp.replace(WEIGHTS)
    verify(WEIGHTS)
    print("Verified local Whisper tiny.en weights")


def verify(model: Path):
    with model.open("rb") as weights:
        if hashlib.file_digest(weights, "sha256").hexdigest() != SHA256:
            raise ValueError("Whisper weight checksum mismatch")


def synthesize():
    if os.name == "nt":
        command = """
            $ErrorActionPreference='Stop'
            Add-Type -AssemblyName System.Speech
            $voice=New-Object System.Speech.Synthesis.SpeechSynthesizer
            $fmt=New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,16,1)
            $voice.SetOutputToWaveFile($env:OQ_SYNTHETIC_PATH,$fmt)
            $voice.Speak($env:OQ_SYNTHETIC_PHRASE)
            $voice.Dispose()
        """
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            env={
                **os.environ,
                "OQ_SYNTHETIC_PATH": str(WAV.resolve()),
                "OQ_SYNTHETIC_PHRASE": PHRASE,
            },
            check=True,
            timeout=20,
        )
    elif engine := (shutil.which("espeak-ng") or shutil.which("espeak")):
        subprocess.run([engine, "-w", str(WAV), PHRASE], timeout=20, check=True)
    else:
        raise RuntimeError("Install a local espeak-ng or use Windows System.Speech")
    with wave.open(str(WAV), "rb") as source:
        n, rate = source.getnframes(), source.getframerate()
        if (
            source.getnchannels() != 1
            or source.getsampwidth() != 2
            or not 8000 <= rate <= 48000
            or not 0 < n <= rate * 10
        ):
            raise ValueError("Expected up to ten seconds of mono PCM16")
        pcm = (
            np.frombuffer(source.readframes(n), dtype="<i2").astype(np.float32) / 32768
        )
        if rate != 16000:
            pcm = np.interp(
                np.arange(round(n * 16000 / rate)) * rate / 16000, np.arange(n), pcm
            ).astype(np.float32)
        return np.pad(pcm, 8000)


def transcribe():
    from pywhispercpp.model import Model

    verify(WEIGHTS)
    samples = synthesize()
    model = Model(str(WEIGHTS.resolve()), n_threads=2, redirect_whispercpp_logs_to=None)
    result = model.transcribe(samples, language="en", print_realtime=False)
    text = " ".join(s.text.strip() for s in result).strip()
    if not text or len(text) > 400 or not text.isprintable():
        raise ValueError("Rejected transcript")
    return text


def confirmed(state, transcript, answer, consent):
    if consent is not True or not transcript.strip() or not transcript.isprintable():
        raise PermissionError(
            "Review the transcript and explicitly confirm before submission"
        )
    question = project(state)["decision"]["ask"]
    if not question:
        raise ValueError("No pending question")
    return transition(
        state,
        Command(
            revision=state["revision"],
            key="whisper-human-1",
            kind="answer",
            answer=answer,
            question=question,
            source="human-confirmed-synthetic",
        ),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "smoke", "review"])
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
        return
    state = create("whisper-demo", "S01", "isolated-synthetic-audio")
    print("SIMULATION ONLY", project(state)["decision"]["ask"])
    transcript = transcribe()
    print("Whisper draft", json.dumps(transcript))
    if args.action == "smoke":
        print("Awaiting review. No observations recorded.")
        return
    answer = input("Reviewed answer [yes/no/unsure], or enter to discard > ").strip()
    if (
        answer in {"yes", "no", "unsure"}
        and input(f"Type CONFIRM to record {answer} > ") == "CONFIRM"
    ):
        updated = confirmed(state, transcript, answer, True)
        print("Reviewed synthetic posterior", updated["p"])
    else:
        print("Discarded")


if __name__ == "__main__":
    main()
