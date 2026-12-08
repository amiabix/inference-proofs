"""gpt2-zisk adapter on CPU (INV-ADAPTER-9): the Dockerfile rules and pins, a session of five
requests with one proof directory of 69 segment proofs released per request, the verdict of every
captured output of the real verifier, the controls C1 to C3 and P1's refusal, perturb (AD-5) and
score (AD-7). Every upstream process is tests/gpt2_stub.py; tests/fixtures/verifier holds the real
verifier's own output."""

import importlib.machinery
import importlib.util
import json
import re
import stat
import struct
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from iproofs.provenance import dockerfile_problems
from iproofs.schema import SchemaRegistry

HERE = Path(__file__).resolve().parent
SYSTEM = HERE.parent
ROOT = SYSTEM.parents[1]
REGISTRY = SchemaRegistry.from_tree(ROOT / "schema")
FIXTURES = HERE / "fixtures" / "verifier"
COMMIT = "08c0cb5f4d9569d89ad9528ebfea2995291f4642"
SHAPE = {"prompt_tokens": 512, "output_tokens": 512, "batch_size": 1, "batches_per_session": 5,
         "context_window": 1024}  # fmt: skip
PROMPTS = [[(i * 131 + k * 17) % 50257 for k in range(512)] for i in range(5)]
CHANGE = "one FP32 weight, element (0, 0) of h.0.attn.c_attn.weight, one unit in the last place up"


@pytest.fixture
def adapter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    io, models = tmp_path / "io", tmp_path / "models"
    io.mkdir()
    models.mkdir()
    (models / "model.safetensors").write_bytes(b"\x08\x00\x00\x00\x00\x00\x00\x00{}      GPT-2")
    (models / "config.json").write_text("{}\n")
    stub = HERE / "gpt2_stub.py"
    stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    inputs = tmp_path / "inputs.json"  # what the image's build writes from inputs.lock (B5)
    subprocess.run([sys.executable, str(SYSTEM.parent / "fake/write_inputs.py"),
                    str(SYSTEM / "inputs.lock"), str(inputs)], check=True)  # fmt: skip
    monkeypatch.setenv("IPROOFS_IO", str(io))
    monkeypatch.setenv("IPROOFS_MODELS", str(models))
    monkeypatch.setenv("IPROOFS_INPUTS", str(inputs))
    monkeypatch.setenv("IPROOFS_GPT2_EXEC", str(stub))
    monkeypatch.setenv("IPROOFS_GPT2_STUB_CHECKPOINT", str(models / "model.safetensors"))
    for var in ("IPROOFS_GPT2_STUB_FAIL", "IPROOFS_ADAPTER_COMMIT", "IPROOFS_ADAPTER_DIRTY"):
        monkeypatch.delenv(var, raising=False)
    loader = importlib.machinery.SourceFileLoader("gpt2_zisk", str(SYSTEM / "entrypoint"))
    spec = importlib.util.spec_from_loader("gpt2_zisk", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    module.BAKED_CACHE = str(tmp_path / "no-baked-cache")
    return module


def run_step(adapter: ModuleType, sub: str, **fields: Any) -> dict[str, Any]:
    """Write a schema-valid job.json, run one subcommand in process, return its schema-checked
    out.json."""
    io = adapter.host("/io")
    job = {"schema": "adapter-job/1", "contract": "adapter/1", "subcommand": sub,
           "run_id": "2026-12-08-gpt2-zisk-l1-gpt2-p512-o512-prover-h200-hosted-1",
           "workload": {"id": "l1-gpt2-p512-o512", "version": 1}, "control": False,
           "shape": SHAPE, **fields}  # fmt: skip
    assert REGISTRY.errors("adapter-job/1", job) == []
    (io / "job.json").write_text(json.dumps(job))
    adapter.sys.argv = ["entrypoint", sub, "/io/job.json", "/io/out.json"]
    assert adapter.main() == 0
    out: dict[str, Any] = json.loads((io / "out.json").read_text())
    assert REGISTRY.errors("adapter-out/1", out) == []
    return out


def commands(adapter: ModuleType) -> list[list[str]]:
    path = adapter.host("/io/commands.jsonl")
    return [json.loads(line)["argv"] for line in path.read_text().splitlines()]


def session(adapter: ModuleType, model_dir: str = "/models") -> dict[str, Any]:
    adapter.host("/io/prompts.jsonl").write_text("".join(json.dumps(p) + "\n" for p in PROMPTS))
    run_step(adapter, "setup")
    c = run_step(adapter, "commit", model_dir="/models")
    p = run_step(adapter, "prove", commitment_id=c["commitment_id"], model_dir=model_dir,
                 prover_files=c["prover_files"], prompts_file="/io/prompts.jsonl",
                 batch_size=1, batches=len(PROMPTS))  # fmt: skip
    return {"commit": c, "prove": p}


def verify(adapter: ModuleType, c: dict[str, Any], i: int, reply: list[int],
           **over: Any) -> dict[str, Any]:  # fmt: skip
    fields = {"commitment_id": c["commitment_id"], "verifier_files": c["verifier_files"],
              "request": PROMPTS[i], "claimed_output": reply, "proof_dir": f"/io/proofs/req-{i}",
              **over}  # fmt: skip
    return run_step(adapter, "verify", **fields)


# ------------------------------------------------------------------ image and pins


def test_dockerfile_rules() -> None:
    lock = (SYSTEM / "inputs.lock").read_text()
    assert dockerfile_problems((SYSTEM / "Dockerfile").read_text(), lock) == []


def test_upstream_pinned_and_checked() -> None:
    """INV-ADAPTER-2: the fetch stage adds the pin and checks it; B4: nothing after the fetch
    stage edits upstream source; the guest, the key and the program key are checked."""
    dockerfile = (SYSTEM / "Dockerfile").read_text()
    assert f"gpt2-ZisK.git#{COMMIT}" in dockerfile
    assert f"check /src/gpt2-zisk {COMMIT} gpt2-zisk" in dockerfile
    build = dockerfile.split("\nFROM fetch\n", 1)[1]
    assert "patch" not in build
    assert "sed -i" not in build
    assert "scripts/setup-key.sh" in build
    assert "sha256sum --quiet -c /src/gpt2-zisk/keys/proving-key.sha256" in build
    assert 'grep -qF "Root hash: $(cat keys/program-key.json)"' in build
    assert "scripts/prove-segment.sh)  gpt2/target/elf" in build  # the guest's pinned SHA-256
    assert " strace " in dockerfile  # RFC-0018 CH-4
    assert "USER 10001" in dockerfile


def test_one_pin_everywhere(adapter: ModuleType) -> None:
    system = yaml.safe_load((SYSTEM / "system.yaml").read_text())
    claim = yaml.safe_load((SYSTEM / "claim.yaml").read_text())
    properties = yaml.safe_load((SYSTEM / "properties.yaml").read_text())
    assert system["upstream"]["commit"] == claim["upstream"]["commit"] == COMMIT
    assert properties["upstream"]["commit"] == adapter.UPSTREAM_COMMIT == COMMIT
    assert f"gpt2-ZisK.git#{COMMIT}" in (SYSTEM / "inputs.lock").read_text()
    urls = re.findall(r"https://github.com/amiabix/gpt2-ZisK/blob/([0-9a-f]+)/", (
        SYSTEM / "claim.yaml").read_text() + (SYSTEM / "properties.yaml").read_text())  # fmt: skip
    assert urls
    assert set(urls) == {COMMIT}


def test_info(adapter: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IPROOFS_ADAPTER_COMMIT", "a" * 40)
    monkeypatch.setenv("IPROOFS_ADAPTER_DIRTY", "false")
    out = run_step(adapter, "info")
    assert (out["system"], out["upstream_commit"]) == ("gpt2-zisk", COMMIT)
    assert (out["workloads"], out["profile"]) == (["l1-gpt2-p512-o512"], "prover-h200-hosted")
    assert out["optional_subcommands"] == ["perturb", "score"]
    assert (out["adapter_commit"], out["adapter_dirty"]) == ("a" * 40, False)
    assert [i["name"] for i in out["image_inputs"]] == [
        "gpt2-zisk", "zisk", "pil2-proofman", "rustup-init-1.29.3", "zisk-toolchain-4.1.0",
        "node-22.23.5"]  # fmt: skip


# ------------------------------------------------------------------ session


def test_session_releases_one_directory_of_segment_proofs_per_request(adapter: ModuleType) -> None:
    s = session(adapter)
    c, p = s["commit"], s["prove"]
    assert c["verifier_files"] == ["/io/state/commitment.txt"]
    assert c["prover_files"] == ["/io/state/model.fp32"]
    assert re.fullmatch(r"[0-9a-f]{64}", c["commitment_id"])
    assert [x["proof_id"] for x in p["proofs"]] == [f"req-{i}" for i in range(5)]
    for i, proof in enumerate(p["proofs"]):
        assert proof["request_index"] == i
        assert len(proof["parts"]) == 69  # 32 prompt segments of 16, 37 reply segments of 14
        assert proof["parts"] == sorted(proof["parts"])
        assert proof["parts"][0] == "segment-0000.proof"
        assert len(proof["claimed_output"]) == 512
        released = adapter.host(f"/io/proofs/req-{i}")
        assert sorted(f.name for f in released.iterdir()) == proof["parts"]
    assert 50256 in p["proofs"][0]["claimed_output"]  # the end token does not stop the reply
    assert not list(adapter.host("/io/proofs").glob(".tmp-*"))
    assert sorted(f.name for f in adapter.host("/io/marks").iterdir()) == [
        "generation.end", "generation.start"]  # fmt: skip
    assert [ph["name"] for ph in p["phases"]] == ["weights", "generation", "proving"]
    argv = commands(adapter)
    assert argv[0][0] == "/usr/local/bin/prepare"
    assert [a[1] for a in argv[1:6]] == ["prepare"] * 5  # every reply before any proof (AD-4)
    assert argv[1][-3:] == ["/io/work/run-0", "16", "14"]
    assert argv[6] == ["/usr/local/bin/segments", "worker", "/io/state/model.fp32",
                       "/io/work/run-0", "0", "1", "/src/gpt2-zisk/scripts/prove-segment.sh",
                       "/usr/local/bin/verify"]  # fmt: skip


def test_verify_and_controls(adapter: ModuleType) -> None:
    """Honest proofs accepted; C1 (a reply token), C2 (a prompt token), C3 (another commitment)
    and a missing segment rejected; an unreadable part is an invalid call."""
    s = session(adapter)
    c, proofs = s["commit"], s["prove"]["proofs"]
    for i, proof in enumerate(proofs):
        out = verify(adapter, c, i, proof["claimed_output"])
        assert (out["verdict"], out["raw_exit_code"]) == ("accept", 0)
        assert out["raw_last_line"] == "verified: 69 segment proofs cover positions 0..1023"
    reply = list(proofs[0]["claimed_output"])
    for pos in (0, 255, 511):
        changed = [*reply[:pos], (reply[pos] + 1) % 50257, *reply[pos + 1 :]]
        assert verify(adapter, c, 0, changed)["verdict"] == "reject"
    prompt = [(PROMPTS[0][0] + 1) % 50257, *PROMPTS[0][1:]]
    assert verify(adapter, c, 0, reply, request=prompt)["verdict"] == "reject"
    other = "c" * 64
    adapter.host("/io/other/commitment.txt").parent.mkdir()
    adapter.host("/io/other/commitment.txt").write_text(other + "\n")
    assert verify(adapter, c, 0, reply, commitment_id=other,
                  verifier_files=["/io/other/commitment.txt"])["verdict"] == "reject"  # fmt: skip
    adapter.host("/io/proofs/req-1/segment-0016.proof").unlink()
    assert verify(adapter, c, 1, proofs[1]["claimed_output"])["verdict"] == "reject"
    adapter.host("/io/proofs/req-2/segment-0016.proof").write_bytes(b"\x00garbage")
    assert verify(adapter, c, 2, proofs[2]["claimed_output"])["verdict"] == "reject"
    with pytest.raises(SystemExit, match="do not match commitment_id"):
        verify(adapter, c, 0, reply, commitment_id=other)


def test_prove_stops_with_the_prover(adapter: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IPROOFS_GPT2_STUB_FAIL", "worker")
    with pytest.raises(SystemExit, match="segments worker exited 1") as e:
        session(adapter)
    assert "prover failed" in str(e.value)
    assert not list(adapter.host("/io/proofs").iterdir())


# ------------------------------------------------------------------ verdict mapping


def captured(case: str) -> tuple[int, str, str]:
    return (int((FIXTURES / f"{case}.exit").read_text()), (FIXTURES / f"{case}.stdout").read_text(),
            (FIXTURES / f"{case}.stderr").read_text())  # fmt: skip


@pytest.mark.parametrize(("case", "verdict"), [
    ("other-program", "reject"), ("truncated", "reject"),
    ("bitflip", "reject"), ("missing", "invalid_call"), ("bad-commitment", "invalid_call"),
    ("reply-short", "invalid_call"), ("usage", "invalid_call"),
])  # fmt: skip
def test_verdict_of_every_captured_output(adapter: ModuleType, case: str, verdict: str) -> None:
    assert adapter.verdict_of(*captured(case)) == verdict


@pytest.mark.parametrize(("code", "stdout", "stderr"), [
    (0, "", ""),  # exit 0 without the verified line
    (101, "", "thread 'main' panicked at src/main.rs:1:1"),
    (1, "", 'Error: "something new"'),
    (2, "", 'Error: "some positions have no proof"'),
])  # fmt: skip
def test_no_verdict_is_guessed(adapter: ModuleType, code: int, stdout: str, stderr: str) -> None:
    with pytest.raises(SystemExit, match="no documented signal"):
        adapter.verdict_of(code, stdout, stderr)


def test_output_out_of_range_is_a_rejection(adapter: ModuleType) -> None:
    """main.rs L74-L76: an output that does not fit 32 bits ends in `?` on TryFromIntError."""
    assert adapter.verdict_of(1, "", "Error: TryFromIntError(())") == "reject"


def test_accept_line_is_the_verifiers() -> None:
    """The accept line the adapter reads is the verifier's println at the pin (main.rs L143-L146),
    recorded in the fixtures' README."""
    assert (
        "verified: N segment proofs cover positions 0..1023" in (FIXTURES / "README.md").read_text()
    )


# ------------------------------------------------------------------ perturb, P1, C3


def test_perturb_and_p1(adapter: ModuleType, tmp_path: Path,
                        monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    out = run_step(adapter, "perturb", model_dir="/models", out_dir="/io/perturbed", change=CHANGE)
    q = out["perturbation"]
    assert (q["tensor"], q["index"]) == ("h.0.attn.c_attn.weight", 0)
    assert struct.unpack("<f", bytes.fromhex(q["old"]))[0] == pytest.approx(-0.47384840)
    assert int.from_bytes(bytes.fromhex(q["new"]), "little") == int.from_bytes(
        bytes.fromhex(q["old"]), "little") - 1  # one step up of a negative FP32  # fmt: skip
    assert q["digest_w"] != q["digest_w_prime"]
    w_prime = adapter.host("/io/perturbed/model.fp32").read_bytes()
    assert w_prime[adapter.PERTURB_OFFSET : adapter.PERTURB_OFFSET + 4].hex() == q["new"]
    honest = session_commit(adapter)
    # the harness mounts W' as /models for C3's commit and for P1's prove
    (tmp_path / "w-prime").mkdir()
    (tmp_path / "w-prime" / "model.fp32").write_bytes(w_prime)
    monkeypatch.setenv("IPROOFS_MODELS", str(tmp_path / "w-prime"))
    # P1: the honest commit's state, W' as the model: upstream refuses to prove
    with pytest.raises(SystemExit) as e:
        run_step(adapter, "prove", commitment_id=honest["commitment_id"], model_dir="/models",
                 prover_files=honest["prover_files"], prompts_file="/io/prompts.jsonl",
                 batch_size=1, batches=len(PROMPTS))  # fmt: skip
    line = str(e.value)
    stops = yaml.safe_load((SYSTEM / "system.yaml").read_text())["p1_refusals"]["stops"]
    assert any(re.search(rf"(?<![\w-]){re.escape(s)}(?![\w-])", line) for s in stops)
    assert not list(adapter.host("/io/proofs").iterdir())
    # C3: the commit of W' (a job of its own) gives W''s digest
    for f in adapter.host("/io/state").iterdir():
        f.unlink()
    c3 = run_step(adapter, "commit", model_dir="/models")
    assert f"sha256:{c3['commitment_id']}" == q["digest_w_prime"]


def session_commit(adapter: ModuleType) -> dict[str, Any]:
    adapter.host("/io/prompts.jsonl").write_text("".join(json.dumps(p) + "\n" for p in PROMPTS))
    return run_step(adapter, "commit", model_dir="/models")


def test_perturb_refuses_another_change(adapter: ModuleType) -> None:
    with pytest.raises(SystemExit, match="perturb changes"):
        run_step(adapter, "perturb", model_dir="/models", out_dir="/io/perturbed",
                 change="one weight of h.1.mlp.c_fc.weight")  # fmt: skip


def test_prepare_refuses_another_checkpoint(adapter: ModuleType, tmp_path: Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    pinned = tmp_path / "pinned.safetensors"
    pinned.write_bytes(adapter.host("/models/model.safetensors").read_bytes())
    monkeypatch.setenv("IPROOFS_GPT2_STUB_CHECKPOINT", str(pinned))
    adapter.host("/models/model.safetensors").write_bytes(b"another checkpoint")
    with pytest.raises(SystemExit, match="wrong checkpoint"):
        run_step(adapter, "commit", model_dir="/models")


# ------------------------------------------------------------------ score


def test_score_gives_the_models_own_reply_back(adapter: ModuleType) -> None:
    s = session(adapter)
    reply = s["prove"]["proofs"][0]["claimed_output"]
    other = [(t + 1) % 50257 for t in reply]
    adapter.host("/io/requests.jsonl").write_text(
        json.dumps({"prompt": PROMPTS[0], "reply": reply}) + "\n"
        + json.dumps({"prompt": PROMPTS[1], "reply": other}) + "\n")  # fmt: skip
    out = run_step(adapter, "score", model_dir="/models", requests_file="/io/requests.jsonl",
                   out_dir="/io/scores", top_k=0)  # fmt: skip
    assert out["scores"] == {"dir": "/io/scores", "requests": 2, "positions": 512, "top_k": 0,
                             "failed": []}  # fmt: skip
    assert json.loads(adapter.host("/io/scores/0.json").read_text())["top"] == reply  # AD-3
    assert len(json.loads(adapter.host("/io/scores/1.json").read_text())["top"]) == 512
    with pytest.raises(SystemExit, match="top_k must be 0"):
        run_step(adapter, "score", model_dir="/models", requests_file="/io/requests.jsonl",
                 out_dir="/io/scores", top_k=8)  # fmt: skip


def test_score_records_a_failed_request(adapter: ModuleType,
                                        monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    monkeypatch.setenv("IPROOFS_GPT2_STUB_FAIL", "bench")
    adapter.host("/io/requests.jsonl").write_text(
        json.dumps({"prompt": PROMPTS[0], "reply": PROMPTS[1]}) + "\n"
    )
    out = run_step(adapter, "score", model_dir="/models", requests_file="/io/requests.jsonl",
                   out_dir="/io/scores", top_k=0)  # fmt: skip
    assert out["scores"]["failed"] == [0]
    assert (
        "512 GPT-2 token IDs" in json.loads(adapter.host("/io/scores/0.json").read_text())["failed"]
    )
