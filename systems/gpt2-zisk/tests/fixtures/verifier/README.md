# Captured outputs of upstream's verifier

Each case is one call of `verify` (`verifier/src/main.rs` of amiabix/gpt2-ZisK at
`08c0cb5f4d9569d89ad9528ebfea2995291f4642`, built with `cargo build --release` in `verifier/` on a laptop with no
GPU), captured on 2026-12-08: `<case>.exit`, `<case>.stdout`, `<case>.stderr`.

There is no proof of the pinned guest (`99547af2…2ce4`) yet. The proof used is upstream's GPU proof of one
segment (positions 0..1 of board prompt #1, upstream's name) of an earlier guest built on macOS, 412,800 bytes;
the verifier at the pin refuses it as a proof of another program. `PROMPT` and `REPLY` are that prompt and its
512-token reply; `MODEL` is `gpt2/model.digest`. The proof, the prompt and the reply are not stored here.

| case | command | exit | verdict |
|---|---|---|---|
| `other-program` | `verify request MODEL PROMPT REPLY proof` (the earlier guest's proof) | 1 | reject (`this proof is for a different program`) |
| `truncated` | as `other-program`, the proof's first half | 1 | reject (`invalid proof file: ...`) |
| `bitflip` | as `other-program`, byte 200,000 of the proof XOR 0xFF | 1 | reject (`InvalidProof`) |
| `missing` | as `other-program`, a proof path that does not exist | 1 | invalid_call |
| `bad-commitment` | as `other-program`, MODEL = `nothex` | 1 | invalid_call |
| `reply-short` | as `other-program`, a reply of 511 tokens | 1 | invalid_call |
| `usage` | `verify request MODEL PROMPT REPLY` (no proof) | 1 | invalid_call |

The same call with a changed reply or prompt token, another commitment, or the proof twice also prints
`this proof is for a different program`: the program check comes before the request is compared.

Not captured, awaiting a proof of guest `99547af2…2ce4`: an accepted segment, and the request-level refusals
that only a proof of the pinned program reaches (`proof is for another request, or its outputs are malformed`,
`segment doesn't continue where the previous one ended`, `some positions have no proof`). No accepted
`verify request` exists either: no whole reply has been proven (upstream README.md L20-L21). The accept line the
adapter reads, `verified: N segment proofs cover positions 0..1023`, is the verifier's `println!` at
`verifier/src/main.rs` L143-L146; the tests' stub prints it.
