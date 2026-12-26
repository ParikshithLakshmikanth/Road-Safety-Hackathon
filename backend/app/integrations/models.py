"""Optional, unprivileged review tools. The simulator never imports this module.

No application credentials, event payloads, raw audio, source files or arbitrary
free text cross the provider boundary. Inputs are generated from a fixed synthetic
case, an independent mathematical rubric and the project's draft translations.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass, field
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from backend.app.multilingual import packs
from backend.app.simulation import create, project

CAPABILITIES = {
    "none": ("explain",),
    "gpt6": ("review",),
    "astra-pro": (),
    "deepseek": ("review",),
    "openrouter": ("review", "wording", "explain"),
    "gemini": ("wording", "explain"),
    "vertex": ("wording", "explain"),
    "qwen": ("wording",),
    "local": ("wording", "explain"),
}
RUBRIC = {
    "math": "Independent oracle: with p=[0.75,0.25], arrival rows [[10,130],[55,25]], "
    "test that the first row wins at loss 40, perfect information saves "
    "26.25 s before asking costs, and zero-mass answers do not change belief.",
    "recovery": "A mistake discovered after 25 s and a new dispatch requiring 55 s "
    "lead to 80 s total. Test against double-counting and unreachable reroutes.",
    "approval": "Test duplicate responses, lost acknowledgements and stale revisions before "
    "an approved shared path diverges. No automatic branch or second assignment.",
}


class Unavailable(RuntimeError):
    pass


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Finding(Strict):
    topic: Literal["math", "recovery", "approval"]
    severity: Literal["low", "medium", "high"]
    risk: str = Field(min_length=1, max_length=350)
    adversarial_test: str = Field(min_length=1, max_length=500)


class Review(Strict):
    findings: list[Finding] = Field(min_length=1, max_length=6)


class Wording(Strict):
    meaning: Literal["equivalent", "changed", "uncertain"]
    concern: Literal[
        "none", "ambiguity", "polarity", "register", "vocabulary", "unknown"
    ]


class Explanation(Strict):
    first: Literal["reason", "cost", "question"]


@dataclass(frozen=True)
class Profile:
    provider: str = "none"
    model: str = ""
    credential: str = field(default="", repr=False)
    project_id: str = ""
    workspace: str = ""
    approved: bool = False
    price_checked: bool = False

    def endpoint(self, task):
        if self.provider == "astra-pro":
            raise Unavailable("Astra Pro model identity and access unverified")
        if task not in CAPABILITIES.get(self.provider, ()):
            raise Unavailable("Unsupported provider capability")
        if self.provider == "none":
            return None
        if not re.fullmatch(r"[a-zA-Z0-9._:/-]{1,140}", self.model):
            raise Unavailable("Set an explicit model identifier")
        if self.provider == "local":
            return "http://127.0.0.1:58003/v1/chat/completions"
        if not self.approved or not self.price_checked:
            raise Unavailable(
                "External use blocked pending explicit approval and pricing review"
            )
        if not self.credential:
            raise Unavailable("Missing provider credential")
        if self.provider == "gpt6" and self.model != "gpt-6.3-astra":
            raise Unavailable("Unverified GPT model identifier")
        if self.provider == "vertex" and not re.fullmatch(
            r"[a-z][a-z0-9-]{4,28}[a-z0-9]", self.project_id
        ):
            raise Unavailable("Set an explicit Vertex project")
        if self.provider == "qwen" and not re.fullmatch(
            r"[a-z0-9-]{2,52}", self.workspace
        ):
            raise Unavailable("Set a Singapore DashScope workspace")
        return {
            "gpt6": "https://api.openai.com/v1/responses",
            "deepseek": "https://api.deepseek.com/chat/completions",
            "openrouter": "https://openrouter.ai/api/v1/chat/completions",
            "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            "qwen": f"https://{self.workspace}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/chat/completions",
            "vertex": f"https://aiplatform.googleapis.com/v1/projects/{self.project_id}/locations/global/endpoints/openapi/chat/completions",
        }[self.provider]


def evidence(language):
    """Never accept arbitrary incident data. Recompute an illustrative S01 observation."""
    translations = packs()
    if language not in translations:
        raise ValueError("Unsupported language")
    state = create("demo", "S01", "isolated-synthetic-example")
    decision = project(state)["decision"]
    question = next(q for q in decision["questions"] if q["id"] == decision["ask"])
    return {
        "reason": decision["reason"],
        "cost": f"Estimated net saving {question['value']:.1f} s",
        "question": translations[language][question["kind"]].format(
            label=question["label"]
        ),
    }


def request_json(profile, endpoint, task, prompt, transport):
    headers = (
        {"Authorization": "Bearer " + profile.credential} if profile.credential else {}
    )
    body = {"model": profile.model}
    if profile.provider == "gpt6":
        body.update(input=prompt, store=False, max_output_tokens=1800)
    else:
        body.update(messages=[{"role": "user", "content": prompt}], max_tokens=1200)
        if profile.provider == "local":
            body.update(
                max_tokens=96,
                temperature=0,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": task.__name__,
                        "strict": True,
                        "schema": task.model_json_schema(),
                    },
                },
            )
    try:
        with (
            httpx.Client(trust_env=False, timeout=15, transport=transport) as client,
            client.stream("POST", endpoint, headers=headers, json=body) as response,
        ):
            if response.status_code == 429:
                raise Unavailable("Rate limited")
            response.raise_for_status()
            raw = bytearray()
            for chunk in response.iter_bytes(8192):
                raw.extend(chunk)
                if len(raw) > 65536:
                    raise Unavailable("Response too large")
        parsed = json.loads(raw)
        if profile.provider == "gpt6":
            text = next(
                part["text"]
                for item in parsed["output"]
                if item["type"] == "message"
                for part in item["content"]
                if part["type"] == "output_text"
            )
        else:
            text = parsed["choices"][0]["message"]["content"]
        return task.model_validate_json(text)
    except httpx.TimeoutException:
        raise Unavailable("Provider timeout") from None
    except httpx.HTTPError:
        raise Unavailable("Provider outage") from None
    except (ValueError, TypeError, KeyError, IndexError, StopIteration):
        raise Unavailable("Malformed or unsupported provider output") from None


def assist(profile: Profile, task="explain", language="en", *, transport=None):
    endpoint = profile.endpoint(task)
    facts = evidence(language)
    schema = {"review": Review, "wording": Wording, "explain": Explanation}[task]
    instruction, inputs = {
        "review": (
            "Critique these engineering tests and propose adversarial checks.",
            RUBRIC,
        ),
        "wording": (
            "Assess equivalence of the two draft phrases. Do not rewrite.",
            {
                "en": evidence("en")["question"],
                "target": facts["question"],
                "language": language,
            },
        ),
        "explain": (
            "Pick the first fact to emphasize. No action or other text.",
            facts,
        ),
    }[task]
    if endpoint:
        prompt = f"{instruction} Return JSON only. Schema {json.dumps(schema.model_json_schema())}. "
        result = request_json(
            profile,
            endpoint,
            schema,
            prompt + json.dumps(inputs, ensure_ascii=False),
            transport,
        )
    else:
        result = Explanation(first="reason")
    if task == "explain":
        # Display only locally generated evidence. The model can change order, never content.
        return {
            k: facts[k]
            for k in [result.first, *[k for k in facts if k != result.first]]
        }
    return result.model_dump()


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("provider", choices=CAPABILITIES.keys(), default="none", nargs="?")
    cli.add_argument(
        "task", choices=["explain", "review", "wording"], default="explain", nargs="?"
    )
    cli.add_argument("--language", default="en")
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    profile = Profile(
        args.provider,
        os.getenv("OQ_MODEL", ""),
        os.getenv("OQ_PROVIDER_TOKEN", "")
        if args.provider not in {"local", "none"}
        else "",
        os.getenv("OQ_PROJECT", ""),
        os.getenv("OQ_WORKSPACE", ""),
        os.getenv("OQ_EXTERNAL_APPROVED") == "yes",
        os.getenv("OQ_PRICING_CHECKED") == "yes",
    )
    try:
        if args.check:
            profile.endpoint(args.task)
            print("Configuration accepted. Availability unverified. No call made.")
        else:
            print(json.dumps(assist(profile, args.task, args.language), indent=2))
    except (Unavailable, ValueError) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
