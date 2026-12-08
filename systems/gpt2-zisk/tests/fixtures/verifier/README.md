# Captured outputs of upstream's verifier

Each case is one call of `verify` (`verifier/src/main.rs` of amiabix/gpt2-ZisK at
`36821b4393f837e6b9e5773d827f46def82f9750`, built with `cargo build --release` in `verifier/` on a laptop with no
GPU), captured on 2026-12-08: `<case>.exit`, `<case>.stdout`, `<case>.stderr`.

The proof is upstream's GPU proof of board prompt #1 (upstream's name), position 0
(segment 0..1), made with the current guest (`07a969cd…b49b`) on one RTX 5090: 412,800 bytes, the
"honest" proof of upstream's `results/board-checks.md`. `PROMPT` and `REPLY` are that prompt and its
512-token reply; `MODEL` is `gpt2/model.digest`. The proof, the prompt and the reply are not stored here.

| case | command | exit | verdict |
|---|---|---|---|
| `one-segment` | `verify request MODEL PROMPT REPLY proof` | 1 | reject (`some positions have no proof`) |
| `repeated-segment` | `verify request MODEL PROMPT REPLY proof proof` | 1 | reject |
| `reply-changed` | as `one-segment`, reply token 511 plus one | 1 | reject |
| `prompt-changed` | as `one-segment`, prompt token 0 plus one | 1 | reject |
| `other-commitment` | as `one-segment`, MODEL = 64 × `c` | 1 | reject |
| `truncated` | as `one-segment`, the proof's first half | 1 | reject (`invalid proof file: ...`) |
| `bitflip` | as `one-segment`, byte 200,000 of the proof XOR 0xFF | 1 | reject (`InvalidProof`) |
| `missing` | as `one-segment`, a proof path that does not exist | 1 | invalid_call |
| `bad-commitment` | as `one-segment`, MODEL = `nothex` | 1 | invalid_call |
| `reply-short` | as `one-segment`, a reply of 511 tokens | 1 | invalid_call |
| `usage` | `verify request MODEL PROMPT REPLY` (no proof) | 1 | invalid_call |

No accepted `verify request` is captured: no whole reply has been proven yet (upstream README.md L20-L21).
The accept line the adapter reads, `verified: N segment proofs cover positions 0..1023`, is the
verifier's `println!` at `verifier/src/main.rs` L124-L127; the tests' stub prints it.
