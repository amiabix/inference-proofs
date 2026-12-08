#!/usr/bin/env python3
"""A CPU stand-in for gpt2-ZisK's programs, for the adapter's tests: `prepare`, `segments`, `verify`
and `bench`, picked by the name of the program the adapter runs (argv[1]).

It keeps the upstream behaviours the adapter depends on: `prepare` converts only the pinned
checkpoint and prints `model sha256 <hex>`; `segments` refuses any model file but the pinned one
(`Error: "incorrect checkpoint"`), writes reply.json, and one segment-XXXX/proof.bin per segment
of widths 16 and 14; `verify request` binds the model digest, prompt and reply, walks the chain and
prints the real verifier's words (tests/fixtures/verifier); `bench` prints the model's top token
at each reply position. The pinned checkpoint is the file IPROOFS_GPT2_STUB_CHECKPOINT names.
"""

import hashlib
import json
import os
import struct
import sys
from pathlib import Path

VOCAB, WIDTH, CONTEXT = 50257, 768, 1024
OFFSET = 8 + 4 * (VOCAB * WIDTH + CONTEXT * WIDTH + 2 * WIDTH)


def fail(message: str, code: int = 1) -> None:
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(code)


def model_bytes(checkpoint: bytes) -> bytes:
    """What the stub's `prepare` writes: the magic, zeros up to the perturbed weight, that weight
    (block 0's first query/key/value weight in the real file), then the checkpoint's bytes."""
    return (b"GPT2FP01" + bytes(OFFSET - 8) + struct.pack("<f", -0.4738484025001526)
            + checkpoint)  # fmt: skip


def pinned_model() -> str:
    checkpoint = Path(os.environ["IPROOFS_GPT2_STUB_CHECKPOINT"]).read_bytes()
    return hashlib.sha256(model_bytes(checkpoint)).hexdigest()


def tokens(path: str) -> list[int]:
    ids = json.loads(Path(path).read_text())
    if len(ids) != 512 or any(i >= VOCAB for i in ids):
        fail('"expected 512 valid token IDs"')
    return ids


def greedy(prompt: list[int], history: list[int] | None = None) -> list[int]:
    """The stub model: the top token after any prefix is a function of the token before it; the
    end token 50256 comes up and does not stop the reply."""
    out, last = [], prompt[-1]
    for t in range(512):
        out.append((last * 31 + 7) % VOCAB if last % 97 else 50256)
        last = history[t] if history is not None else out[-1]
    return out


def digest(model: str, prompt: list[int], reply: list[int]) -> str:
    return hashlib.sha256(f"{model}{prompt}{reply}".encode()).hexdigest()


def ranges() -> list[tuple[int, int]]:
    jobs = []
    for begin, limit, width in ((0, 511, 16), (511, 1023, 14)):
        jobs += [(s, min(s + width, limit)) for s in range(begin, limit, width)]
    return jobs


def check_model(path: str) -> str:
    sha = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if sha != pinned_model():
        fail('"incorrect checkpoint"')
    return sha


def prepare(checkpoint: str, out: str) -> None:
    raw = Path(checkpoint).read_bytes()
    if (
        hashlib.sha256(raw).digest()
        != hashlib.sha256(Path(os.environ["IPROOFS_GPT2_STUB_CHECKPOINT"]).read_bytes()).digest()
    ):
        print("thread 'main' panicked at src/bin/prepare.rs:50:5:\nassertion `left == right` "
              "failed: wrong checkpoint", file=sys.stderr)  # fmt: skip
        sys.exit(101)
    data = model_bytes(raw)
    Path(out).write_bytes(data)
    print(f"model sha256 {hashlib.sha256(data).hexdigest()}")


def segments(args: list[str]) -> None:
    op, model = args[0], args[1]
    sha = check_model(model)
    if op == "prepare":
        prompt, run = tokens(args[2]), Path(args[3])
        if run.exists():
            fail('"run directory already exists"')
        run.mkdir()
        (run / "prompt.json").write_text(json.dumps(prompt))
        (run / "reply.json").write_text(json.dumps(greedy(prompt)))
        (run / "plan.json").write_text(json.dumps([[int(args[4]), int(args[5])], "0" * 64]))
        return
    run = Path(args[2])
    prompt, reply = tokens(str(run / "prompt.json")), tokens(str(run / "reply.json"))
    if os.environ.get("IPROOFS_GPT2_STUB_FAIL") == "worker":
        fail('"prover failed for segment-0016/proof.partial"')
    for start, end in ranges():
        d = run / f"segment-{start:04d}"
        d.mkdir(exist_ok=True)
        proof = {"request": digest(sha, prompt, reply), "start": start, "end": end}
        (d / "proof.bin").write_text(json.dumps(proof))
        print(f"verified positions {start}..{end}", file=sys.stderr)


def verify(args: list[str]) -> None:
    if len(args) < 5 or args[0] != "request":
        fail('"usage: verify digest MODEL_SHA256 PROMPT REPLY | check-segment EXPECTED.public '
             'PROOF | request MODEL_SHA256 PROMPT REPLY PROOF..."')  # fmt: skip
    model, prompt, reply, proofs = args[1], tokens(args[2]), tokens(args[3]), args[4:]
    if len(model) != 64:
        fail('"the model commitment must be a SHA-256 in hex (64 characters)"')
    position = 0
    for path in proofs:
        if not Path(path).is_file():
            fail('Os { code: 2, kind: NotFound, message: "No such file or directory" }')
        try:
            proof = json.loads(Path(path).read_text())
        except ValueError:
            fail("InvalidProof")
        if proof["request"] != digest(model, prompt, reply):
            fail('"proof is for another request, or its outputs are malformed"')
        if proof["start"] != position:
            fail('"segment doesn\'t continue where the previous one ended"')
        position = proof["end"]
    if position != 1023:
        fail('"some positions have no proof"')
    print(f"verified: {len(proofs)} segment proofs cover positions 0..1023")


def bench(args: list[str]) -> None:
    check_model(args[0])
    if os.environ.get("IPROOFS_GPT2_STUB_FAIL") == "bench":
        fail('"expected JSONL with 512 GPT-2 token IDs per row"')
    prompts = [json.loads(ln) for ln in Path(args[1]).read_text().splitlines() if ln.strip()]
    refs = [json.loads(ln) for ln in Path(args[2]).read_text().splitlines() if ln.strip()]
    for p, r in zip(prompts, refs, strict=True):
        print(json.dumps(greedy(p, r)))


def main() -> None:
    program, args = Path(sys.argv[1]).name, sys.argv[2:]
    if program == "prepare":
        prepare(*args)
    elif program == "segments":
        segments(args)
    elif program == "verify":
        verify(args)
    elif program == "bench":
        bench(args)
    else:
        fail(f"the stub has no program {program}", 2)


if __name__ == "__main__":
    main()
