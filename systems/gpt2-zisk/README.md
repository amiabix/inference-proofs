# gpt2-zisk adapter

[gpt2-ZisK](https://github.com/amiabix/gpt2-ZisK) proves that GPT-2 small, on its original FP32 weights, gave this
reply to this prompt: "anyone can check a proof that *this* model, with *these* weights, picked exactly those
tokens" ([README.md L3-L5](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L3-L5)).
The model runs as a guest program in ZisK, a zkVM, from the publisher's fork
[amiabix/zisk at `41c591c0131fbeded7e728df9e2fea3d8fede1d5`](https://github.com/amiabix/zisk/tree/41c591c0131fbeded7e728df9e2fea3d8fede1d5),
which adds a `dot_f32` precompile. A request is proved in segments of positions, each its own proof, chained by
SHA-256 fingerprints of the key/value cache. A verifier with no GPU and no weights checks the chain. This adapter runs
it on Level 1's GPT-2 rung, workload `l1-gpt2-p512-o512`. Upstream is licensed MIT or Apache-2.0
([README.md L241-L244](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L241-L244)).

Upstream is pinned at `08c0cb5f4d9569d89ad9528ebfea2995291f4642`; every link below is at that commit unless it names
the fork. The adapter is written by the system's publisher.

## Subcommands and upstream calls

| Subcommand | Upstream tools and every argument (at the pin) |
|---|---|
| `info` | none |
| `setup` | none. The proving key, the guest and its program setup are built into the image (see [Image](#image-and-toolchain-versions)); the model file depends on the weights, so `commit` makes it |
| `commit` | `prepare /models/model.safetensors /io/state/model.fp32` ([README.md L164](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L164)), which refuses any checkpoint but the pinned one ([prepare.rs L50-L54](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/bin/prepare.rs#L50-L54)) and prints `model sha256 <hex>`, the commitment. The SHA-256 of the checkpoint it read is kept in `/io/state/converted.json`. Given a directory holding `model.fp32` (W′ from `perturb`), that file is copied to `/io/state` and its SHA-256 is the commitment |
| `prove` | first, for every request `i`, between the marks `generation.start` and `generation.end` (AD-4): `segments prepare /io/state/model.fp32 /io/work/prompt-i.json /io/work/run-i 16 14`, the native run that writes the reply and the key/value history ([segments/main.rs L4-L7](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/bin/segments/main.rs#L4-L7)); then, a request at a time: `segments worker /io/state/model.fp32 /io/work/run-i 0 1 /src/gpt2-zisk/scripts/prove-segment.sh /usr/local/bin/verify` ([README.md L205-L209](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L205-L209)). The worker proves every segment with `scripts/prove-segment.sh`, which checks the guest's SHA-256 and runs `cargo-zisk-dev prove --asm --gpu -u -e ELF -i JOB.stdin -k provingKey --minimal-memory --max-streams 1 --max-recursive-streams 1 -o OUT` with `PROOFMAN_SETTLE_TIMEOUT_S=7200` ([prove-segment.sh L12-L26](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/scripts/prove-segment.sh#L12-L26)), and keeps a proof only once `verify check-segment` accepts it ([segments/main.rs L215-L260](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/bin/segments/main.rs#L215-L260)). The environment carries the script's three variables (`ZISK_PROVER`, `SEGMENT_ELF`, `PROVING_KEY`), `ZISK_CACHE_DIR=/io/work/zisk-cache` (a copy of the image's) and `TMPDIR=/io/work/tmp`. Each `segment-XXXX/proof.bin` is moved to `/io/proofs/.tmp-req-i/segment-XXXX.proof`, and the directory is renamed `req-i` |
| `verify` | `verify request <commitment_id> /io/verify/prompt.json /io/verify/reply.json <proof_dir>/segment-*.proof`, the parts in name order, which is position order ([verifier/src/main.rs L6](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/verifier/src/main.rs#L6)). The prompt and reply files are written from the harness's request and claimed output; the commitment is the harness's record of `commit` |
| `perturb` (AD-5) | `prepare` on `/models/model.safetensors`, then one FP32 weight of the file it writes changed. See [The MODEL check's weight change](#the-model-checks-weight-change-perturb) |
| `score` (AD-7) | `bench /io/state/model.fp32 /io/work/score-prompt.jsonl /io/work/score-reference.jsonl`, one call a request: the model is fed the prompt and then the given reply, and prints its top token at each of the 512 reply positions ([bench.rs L1-L5](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/bin/bench.rs#L1-L5); [lib.rs L219-L240](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/lib.rs#L219-L240)): row `t` follows the prompt and the reply's first `t` tokens, FI-10's alignment. `bench` prints token IDs and no probability: `top_k` must be 0, and KL prints "not measured". Nothing is proved. A request `bench` exits non-zero on is recorded as failed with its last line |

Not built:
- `logprobs` (AD-2). llama.cpp cannot load the committed file (`model.fp32` is upstream's own layout), so KL prints
  "not measured".
- `mutate_reply` (AD-6). Not needed: the verifier takes the claimed reply as an input.

## Verdict mapping

`verify` is a Rust `main` returning a `Result`: it prints `verified: N segment proofs cover positions 0..1023` and
exits 0 when the chain holds ([main.rs L133-L147](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/verifier/src/main.rs#L133-L147)),
and otherwise exits 1 with `Error: <the error>` on standard error. The adapter reads the error:

| Exit | Output | Verdict |
|---|---|---|
| 0 | a line starting `verified: ` | `accept` |
| 1 | `Error: "proof is for another request, or its outputs are malformed"` (L99), `"segment doesn't continue where the previous one ended"` (L104), `"some positions have no proof"` (L113), `"this proof wasn't made with the dot_f32 setup in keys/"` (L57), `"this proof wasn't made with the dot_f32 setup or our recurser"` (L67), `"this proof is for a different program"` (L71), or `"invalid proof file: ..."` (L55) | `reject` |
| 1 | `Error: TryFromIntError(())`, a proof output that does not fit 32 bits (L74-L76) | `reject` |
| 1 | `Error: <variant>` of `zisk_verifier::verify`'s error (`InvalidProof`, `ProgramMismatch`, `ProofLength`, `Malformed`, ...: the fork's [`verifier/src/verifier.rs` L229-L251](https://github.com/amiabix/zisk/blob/41c591c0131fbeded7e728df9e2fea3d8fede1d5/verifier/src/verifier.rs#L229-L251)) | `reject` |
| 1 | `Error: "expected 512 valid token IDs"` (L30), `"the model commitment must be a SHA-256 in hex (64 characters)"` (L39), the usage line (L149), an I/O error (`Error: Os { ... }`) or a JSON error (`Error: Error(...)`) | `invalid_call` |
| other | anything else, including a panic (exit 101) or exit 0 without the line | the adapter exits non-zero (no verdict guessed) |

Line numbers are of [`verifier/src/main.rs`](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/verifier/src/main.rs).
`raw_last_line` is the last line of standard error, else of standard output, cut to 4,096 characters.
`tests/fixtures/verifier` holds the real verifier's output captured at the pin on upstream's GPU proof of one
segment of an earlier guest, which it refuses as another program, and on cut, flipped and missing variants of it;
its README has the commands. There is no proof of the pinned guest yet, so no accepted segment and no refusal
that only such a proof reaches is captured; no whole reply has been proven either.

Upstream's `verify request` also accepts one proof that folds a request's segments, made by ZisK's recurser
(`gpt2/aggregations/`, `keys/recurser-key.json`;
[main.rs L8-L10](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/verifier/src/main.rs#L8-L10)).
No fold has been run upstream; the adapter hands over the segment proofs and does not fold.

## Commitment, verifier files and prover files

- **`commitment_id`.** The 64 hex digits `prepare` prints: the SHA-256 of the model file, "the commitment to the
  weights" that `verify` takes from its caller
  ([main.rs L12-L14](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/verifier/src/main.rs#L12-L14)).
  For the pinned checkpoint it is `c4bad49dbe0d67c054a1d57e9b49b69e9f3d61b8902333954c70e1905eaddb2f`
  ([gpt2/model.digest](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/model.digest)).
- **`verifier_files`.** `commitment.txt`, which holds that commitment. `verify` checks it against `commitment_id`.
  The verifier needs nothing else: its three keys (`keys/final-key.json`, `keys/program-key.json`, `keys/recurser-key.json`) are
  compiled in ([main.rs L23-L25](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/verifier/src/main.rs#L23-L25)).
- **`prover_files`.** `model.fp32`, 497,759,240 bytes (measured, from upstream's converter on a laptop).
- **Proof directory.** One part per segment, `segment-XXXX.proof` with `XXXX` the segment's first position: 69
  parts a request, 412,800 bytes each (upstream: "412,800 bytes, whatever it holds",
  [README.md L134](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L134)),
  about 28.5 MB a request (derived).

## Values for `system.yaml`

- `granularity: request`, `tokens_covered: prompt_plus_output`. One directory per request, its segment proofs
  covering positions 0 to 1,022: "The model runs on every token but the last"
  ([main.rs L136-L142](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/verifier/src/main.rs#L136-L142)).
  Segments of 16 positions over the prompt (0..511, 32 segments) and 14 over the reply (511..1023, 37 segments),
  upstream's widths ([README.md L195-L198](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L195-L198);
  [segments/main.rs L37-L48](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/bin/segments/main.rs#L37-L48)).
- `incremental_proofs: true`, `steady_boundary: first_proof`, `steady_approximate: false`. Requests are proved one
  after another, and a request's directory is released once its last segment proof is checked.
- `deterministic_proofs: false`. Upstream does not state whether two proofs of one segment are equal.
- `verify_reads: all`. `verify request` reads every part.
- `forbidden_flags: []`. Upstream documents no option that weakens the statement; the adapter refuses every
  control flag.
- `p1_refusals`. `segments` stops with `incorrect checkpoint` on any model file but the pinned one
  ([segments/main.rs L268-L272](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/bin/segments/main.rs#L268-L272)),
  and `prepare` with `wrong checkpoint` on any checkpoint but the pinned one (prepare.rs L50-L54).
- `timeouts_s.prove: 259200` (72 h). Upstream estimates 10 to 11 GPU-hours a reply on one RTX 5090
  ([README.md L18-L21](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L18-L21)),
  so about 50 to 55 hours for a session of five on that card (estimate). An H200 is untested.

## Image and toolchain versions

The Dockerfile follows upstream's "Reproduce it"
([README.md L154-L212](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L154-L212)):
- **Base.** CUDA 12.9 devel on Ubuntu 24.04 (the base of `systems/sash` and `systems/zkvm-inference`); ZisK asks for
  CUDA 12.9 or later and lists its Ubuntu packages
  ([the fork's installation.md L17-L28](https://github.com/amiabix/zisk/blob/41c591c0131fbeded7e728df9e2fea3d8fede1d5/book/getting_started/installation.md#L17-L28)).
- **Rust.** 1.100.1 through rustup 1.29.3 for the fork and the native tools. The fork's `rust-toolchain.toml`
  names `stable`; 1.100.1 was stable when upstream built its key (2026-12-07). The guest is built with ZisK's own
  toolchain, release `zisk-4.1.0` (the highest `zisk-4.x` tag, which `cargo-zisk toolchain install` picks at the
  fork's pin, `cli/src/commands/user/toolchain/support.rs` L64 and L190-L222), installed from its downloaded
  tarball. The guest is built by upstream's `scripts/build-guest.sh`, which maps cargo's source folder to `/cargo`
  so the ELF does not depend on the machine; upstream builds it on Linux x86_64, where its keys hold, and states a
  macOS build differs ([README.md L168-L178](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L168-L178);
  [build-guest.sh](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/scripts/build-guest.sh)).
  The build then requires the guest to hash to the SHA-256 that `scripts/prove-segment.sh` pins,
  `99547af27c3fd3ea0b45587e39cbaca33329714d5c4dd311a38c6c59fcd42ce4`.
- **The fork's tools.** `cargo build --release --bin cargo-zisk --bin cargo-zisk-dev` and `-p ziskclib`, with
  `CUDA_ARCHS=90` (an H200) since no GPU is present at build time (installation.md L116-L131).
- **The proving key.** `scripts/setup-key.sh`, which runs the fork's `tools/test-env/setup_build.sh --hash-mode
  blake3 --setup-jobs 2 --recursive-jobs 1` and diffs every file against `keys/proving-key.sha256`
  ([setup-key.sh](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/scripts/setup-key.sh)).
  The setup needs Node.js 20 or newer (installation.md L192): Node.js 22.23.5. It compiles the PIL with the fork's
  pinned pil2-compiler (`develop-0.14.0`, fork `Cargo.toml` L16), installed by `npm ci` from the lock file npm wrote
  for that spec on the machine that built upstream's key (`pil2-compiler/package-lock.json`, pil2-compiler at
  `503862ca92a7493623bca1bc331cdbfb9398e435`), and the pil2-proofman checkout of the crates.io `proofman`
  1.4.0-alpha (`006cb3a6ce0cb4553ebaab2352e8a0c1f3dff32f`, its `.cargo_vcs_info.json`), placed where the fork's
  script looks for it. Then the GPU expression kernels for sm_90 (`setup_build.sh --gen-exps-only --exps-arch 90`),
  which adds files, so every listed file is checked again; then `cargo-zisk-dev program-setup`, which must print the
  root hash of `keys/program-key.json`.

Every download is pinned: by SHA-256 or full commit in `inputs.lock`, through a `Cargo.lock`, or through
`pil2-compiler/package-lock.json`. rustup checks the Rust release it downloads against the release's manifest.

## CPU binding

Upstream gives no CPU binding advice; the harness's binding is used as it is.

## Deviations from upstream's measuring setup

- **The GPU.** Upstream measured on one RTX 5090 (32 GB); `prover-h200-hosted` binds one H200. Upstream notes the
  limit of one segment, about 4.3 billion steps, is for a 32 GB card
  ([README.md L150-L152](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L150-L152));
  the adapter keeps upstream's widths, 16 and 14.
- **The key's kernels.** The image adds GPU expression kernels for sm_90 to the key. Upstream's key, listed in
  `keys/proving-key.sha256`, has none; every listed file still matches.
- **ZisK's cache.** The guest's program setup is made at image build in `ZISK_HOME/cache`; `prove` copies it to
  `/io/work/zisk-cache` and points `ZISK_CACHE_DIR` there (the fork's `common/src/paths.rs` L43-L105), since the
  image's root is read-only.
- **Generation.** `segments prepare` runs each request natively on the CPU before any proof, about 17 minutes a
  prompt on upstream's machine (README.md L180, for `bench`, the same arithmetic). The bound GPU is idle meanwhile.

## Machine needs

- **The GPU.** One NVIDIA GPU; upstream used an RTX 5090 with 32 GB.
- **`/dev/shm`.** ZisK's assembly emulator (`--asm`) uses shared memory; how much is not stated upstream. Docker
  gives 64 MiB unless `--shm-size` is passed.
- **Disk under `/io`.** About 75 MB of key/value history a request (1,023 positions × 768 × 12 layers × 8 bytes),
  the 498 MB model file, about 28.5 MB of proofs a request, and ZisK's cache (derived).
- **The image build.** About 30 GB of RAM and 64 minutes on 32 cores for the key (upstream's record,
  [keys/README.md L20](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/keys/README.md#L20)),
  network for the fetch stage, and tens of GB of image (the key alone is about 18 GB).
- **The verifier** needs no GPU and no model: about 0.5 s a proof on a laptop
  ([README.md L135](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L135)).

## Expected run times

**What upstream measured** (one RTX 5090, each proof checked, with an earlier macOS build of the guest from the
same source; upstream states the times carry over to the pinned Linux build, while those proof files do not verify
under its program key; [results/proofs.md](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/results/proofs.md)):
- position 0 of board prompt #1: 197.4 s;
- position 1,022: 271.3 s;
- 14 positions in one proof (1,009..1,022, 3.56 B steps): 819.4 s.

**A whole request has not been proven.** Upstream estimates about 69 proofs and 10 to 11 GPU-hours a reply on one
5090 (estimate, README.md L18-L21). A session of five would then hold the GPU about 50 to 55 hours (estimate),
about 270 to 295 USD at the 5.345 USD per H200-hour `systems/zkvm-inference` uses, if an H200 were as fast as a 5090
(estimate). **That is over the rung's session cap of 40 USD** (`levels/L1.yaml` `sessions.cap_usd`), so under
SE-4 a session stops at the cap and records as incomplete with cause `cap`.

## Level 1

### The reply (AD-1, AD-3)

`segments prepare` writes the model's own greedy reply. The guest checks, at every reply position, that the model's
top token is the next reply token, and panics otherwise, so no proof exists
([lib.rs L317-L328](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/lib.rs#L317-L328);
[segment.rs L34](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/bin/segment.rs#L34)).
The end token does not stop the reply: the reply is always 512 tokens. `verify request` requires the chain to cover
every position, so every reply token is checked (AD-1); it takes no range option.

### P1 and C3 (RFC-0008)

- **P1.** The harness hands `prove` the honest state of `commit` with `/models` = W′. `segments prepare` refuses the
  file with `incorrect checkpoint` and `prove` exits non-zero with that line: no proof. `system.yaml` lists the stop
  under `p1_refusals` (CH-1a).
- **C3.** The harness commits W′: `commit` copies W′'s model file and its SHA-256 is the commitment. `verify` of an
  honest proof against it refuses (`proof is for another request`), since the request fingerprint hashes the
  model's SHA-256 ([main.rs L35-L46](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/verifier/src/main.rs#L35-L46)).

### The MODEL check's weight change (`perturb`)

The level's change (`levels/L1-systems.yaml`, `systems.gpt2-zisk.model_change`), on a CPU:
1. Convert `/models/model.safetensors` with `prepare`; its printed digest is `digest_w`.
2. In that file, take element (0, 0) of `h.0.attn.c_attn.weight`: block 0's query, key and value projection, read
   at every position. It sits at byte 157,541,384: the 8-byte magic, then the token embedding (50,257 × 768), the
   position embedding (1,024 × 768) and block 0's first layer norm (2 × 768), all FP32
   ([prepare.rs L60-L68](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/bin/prepare.rs#L60-L68);
   [lib.rs L194-L208](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/gpt2/src/lib.rs#L194-L208)).
   On the pinned checkpoint it is −0.47384840 (measured), the weight upstream's own tamper check changed
   ([results/board-checks.md](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/results/board-checks.md)).
3. Move it one FP32 unit in the last place up and write the file as `/io/perturbed/model.fp32`.
4. `digest_w_prime` is its SHA-256, computed by the adapter: `prepare` converts only the pinned checkpoint, so no
   upstream tool prints it.

W′ is a model file, not a checkpoint, because upstream's tools accept no other checkpoint. A run without `--level`
gets the harness's generic change to the checkpoint instead; `prepare` refuses that checkpoint, so C3's commit
fails.

### Fidelity

Upstream reports a mean of 512.0 of 512 matched leading tokens on the rung's 15 prompts, scored with this
repository's `iproofs` at `5063f86`, from the native run, not from proved replies
([README.md L116-L125](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/README.md#L116-L125);
[results/fidelity/score.json](https://github.com/amiabix/gpt2-ZisK/blob/08c0cb5f4d9569d89ad9528ebfea2995291f4642/results/fidelity/score.json)).
It is not a fidelity run of this project, and it does not count.

## Open items

- **The image is not built.** `system.yaml` holds a placeholder digest; no build or GPU run has used this
  Dockerfile.
- **No whole request has been proven,** through this adapter or upstream's own pipeline.
- **The session cap.** See [Expected run times](#expected-run-times).

## Tests

`uv run pytest systems/gpt2-zisk/tests` runs on a CPU: every upstream process is `tests/gpt2_stub.py`, and
`tests/fixtures/verifier` holds the real verifier's own output (see [Verdict mapping](#verdict-mapping)).
