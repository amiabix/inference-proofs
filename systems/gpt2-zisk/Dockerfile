# gpt2-zisk adapter (RFC-0005), built by the RFC-0014 rules and following upstream's README.md "Reproduce it"
# at the pin: the ZisK fork's cargo-zisk and cargo-zisk-dev (GPU build), ZisK's Rust toolchain zisk-4.1.0, the
# guest built with `cargo-zisk build --release --bin segment` and checked against the SHA-256 that
# scripts/prove-segment.sh pins, the native tools (prepare, segments, bench) and the verifier, then the proving
# key made by upstream's scripts/setup-key.sh, which diffs every file against keys/proving-key.sha256, and the
# program key checked against keys/program-key.json. B1 every FROM by digest; B2 one `fetch` stage, every
# download in inputs.lock, a Cargo.lock or pil2-compiler/package-lock.json; B3 `RUN --network=none` after it;
# B4 no patch or sed over upstream source; B5 /opt/iproofs/inputs.json; B6 the adapter commit and dirty flag as
# build arguments. The build needs about 30 GB of RAM and 64 minutes on 32 cores for the key (upstream's
# record, keys/README.md L19) and leaves an image of tens of GB (the key alone is about 18 GB).
#
# Build with the systems/ directory as context:
#   docker build --build-arg IPROOFS_ADAPTER_COMMIT=$(git rev-parse HEAD) \
#     --build-arg IPROOFS_ADAPTER_DIRTY=$(test -z "$(git status --porcelain)" && echo false || echo true) \
#     -f systems/gpt2-zisk/Dockerfile systems
FROM docker.io/nvidia/cuda@sha256:020bc241a628776338f4d4053fed4c38f6f7f3d7eb5919fecb8de313bb8ba47c AS fetch
ENV DEBIAN_FRONTEND=noninteractive
# The base image of systems/sash and systems/zkvm-inference (CUDA 12.9 devel, Ubuntu 24.04); ZisK asks for CUDA
# 12.9 or later. The packages are the list of ZisK's installation page at the fork's pin
# (book/getting_started/installation.md L28) less qemu-system (ZisK's tests only), plus git, python3,
# ca-certificates, libssl-dev and strace (the runner traces each verify call's file opens, RFC-0018 CH-4).
# At the exact versions the base image's archive served on 2026-12-08 (gate G7, PIN-5); the three whose
# versions read like an address to gate G9 are named by build arguments.
ARG CA_CERTIFICATES_VERSION=20261130ubuntu0.24.04.1
ARG JQ_VERSION=1.7.1-3ubuntu0.24.04.3
ARG LIBSODIUM_DEV_VERSION=1.0.18-1ubuntu0.24.04.1
RUN rm -f /etc/apt/sources.list.d/cuda*.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
    build-essential=12.10ubuntu1 ca-certificates=${CA_CERTIFICATES_VERSION} clang=1:18.0-59~exp2 \
    curl=8.5.0-2ubuntu10.16 gcc-riscv64-unknown-elf=13.2.0-11ubuntu1+12 git=1:2.43.0-1ubuntu7.5 \
    jq=${JQ_VERSION} libclang-dev=1:18.0-59~exp2 libgmp-dev=2:6.3.0+dfsg-2ubuntu6.1 \
    libgrpc++-dev=1.51.1-4.1build5 libomp-dev=1:18.0-59~exp2 libopenmpi-dev=4.1.6-7ubuntu2 \
    libpqxx-dev=7.8.1-2.1build1 libsecp256k1-dev=0.2.0-2 libsodium-dev=${LIBSODIUM_DEV_VERSION} \
    libssl-dev=3.0.13-0ubuntu3.18 nasm=2.16.01-1build1 nlohmann-json3-dev=3.11.3-1 \
    openmpi-bin=4.1.6-7ubuntu2 openmpi-common=4.1.6-7ubuntu2 pkg-config=1.8.1-2build1 \
    protobuf-compiler=3.21.12-8.2ubuntu0.4 python3=3.12.3-0ubuntu2.1 strace=6.8-0ubuntu2 \
    uuid-dev=2.39.3-9ubuntu6.7 xz-utils=5.6.1+really5.4.5-1ubuntu0.4 \
 && rm -rf /var/lib/apt/lists/*
COPY gpt2-zisk/inputs.lock /fetch/inputs.lock
ADD --keep-git-dir=true https://github.com/amiabix/gpt2-ZisK.git#36821b4393f837e6b9e5773d827f46def82f9750 /src/gpt2-zisk
ADD --keep-git-dir=true https://github.com/amiabix/zisk.git#41c591c0131fbeded7e728df9e2fea3d8fede1d5 /src/zisk
ADD --keep-git-dir=true https://github.com/0xPolygonHermez/pil2-proofman.git#006cb3a6ce0cb4553ebaab2352e8a0c1f3dff32f /opt/pil2-proofman/006cb3a6ce0cb4553ebaab2352e8a0c1f3dff32f
ADD --checksum=sha256:b1c8cb14e30889e7e2999e6b69e62d9e9b9ffc0f4df8180564d306d9680e6c55 https://static.rust-lang.org/rustup/archive/1.29.3/x86_64-unknown-linux-gnu/rustup-init /fetch/
ADD --checksum=sha256:9a9921a558ca652dfc46e5043a92aa70a8ef8ec1be1bbb0f3c392dd7c0b5cfe1 https://github.com/0xPolygonHermez/rust/releases/download/zisk-4.1.0/rust-toolchain-x86_64-unknown-linux-gnu.tar.gz /fetch/zisk-toolchain/
ADD --checksum=sha256:cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8 https://nodejs.org/dist/v22.23.5/node-v22.23.5-linux-x64.tar.xz /fetch/
# setup_build.sh installs pil2-compiler into tmp/pil2-compiler-override/<sha256 of its spec> and skips npm when
# pil2com is there (tools/test-env/setup_build.sh L261-L292); the spec is the fork's
# `gha_pil2_compiler_branch = "develop-0.14.0"` (Cargo.toml L16). The lock file is the one npm wrote for that
# spec on the machine that made upstream's key: pil2-compiler at 503862ca92a7493623bca1bc331cdbfb9398e435.
COPY gpt2-zisk/pil2-compiler/ /src/zisk/tmp/pil2-compiler-override/cf4563b01500c37dab69a1a4737ab83a0e3c37fab72c4002020e6eb05d144ed8/
# RUSTUP_TOOLCHAIN overrides the fork's rust-toolchain.toml (`stable`) with the stable release of the key's
# build date; the guest is built with `+zisk` (ziskbuild/src/command.rs L14), which overrides it in turn.
# rustup checks what it downloads against the release's own manifest. ZISK_PROOFMAN_CACHE_DIR is where
# setup_common.sh looks for the pil2-proofman checkout of the crates.io proofman (setup_common.sh L97-L134).
ENV CARGO_HOME=/opt/cargo RUSTUP_HOME=/opt/rustup RUSTUP_TOOLCHAIN=1.100.1 \
    PATH=/opt/cargo/bin:/opt/node/bin:/usr/local/cuda/bin:$PATH \
    ZISK_HOME=/opt/zisk-home ZISK_PROOFMAN_CACHE_DIR=/opt/pil2-proofman CUDA_ARCHS=90
RUN check() { test "$(git -C "$1" rev-parse HEAD)" = "$2" \
      && test "sha256:$(git -C "$1" archive --format=tar HEAD | sha256sum | cut -d' ' -f1)" \
              = "$(awk -F'\t' -v n="$3" '$1 == n {print $3}' /fetch/inputs.lock)"; } \
 && check /src/gpt2-zisk 36821b4393f837e6b9e5773d827f46def82f9750 gpt2-zisk \
 && check /src/zisk 41c591c0131fbeded7e728df9e2fea3d8fede1d5 zisk \
 && check /opt/pil2-proofman/006cb3a6ce0cb4553ebaab2352e8a0c1f3dff32f 006cb3a6ce0cb4553ebaab2352e8a0c1f3dff32f pil2-proofman \
 && touch /opt/pil2-proofman/006cb3a6ce0cb4553ebaab2352e8a0c1f3dff32f/.git/zisk_fetch_ok \
 && chmod +x /fetch/rustup-init \
 && /fetch/rustup-init -y --no-modify-path --profile minimal --default-toolchain 1.100.1 \
 && tar -xJf /fetch/node-v22.23.5-linux-x64.tar.xz -C /opt && mv /opt/node-v22.23.5-linux-x64 /opt/node \
 && (cd /src/zisk/tmp/pil2-compiler-override/cf4563b01500c37dab69a1a4737ab83a0e3c37fab72c4002020e6eb05d144ed8 \
     && npm ci && test -f node_modules/.bin/pil2com) \
 && cargo fetch --locked --manifest-path /src/zisk/Cargo.toml \
 && cargo fetch --locked --manifest-path /opt/pil2-proofman/006cb3a6ce0cb4553ebaab2352e8a0c1f3dff32f/Cargo.toml \
 && cargo fetch --locked --manifest-path /src/gpt2-zisk/gpt2/Cargo.toml \
 && cargo fetch --locked --manifest-path /src/gpt2-zisk/verifier/Cargo.toml

FROM fetch
ENV CARGO_NET_OFFLINE=true
# The fork's tools (README.md L172; libziskclib.a for ~/.zisk/bin, L201), then ZisK's Rust toolchain from the
# downloaded tarball (ZISK_TOOLCHAIN_SOURCE_DIR, cli/src/commands/user/toolchain/install.rs L77-L84; the
# command empties ZISK_HOME first, so it runs before anything is placed there), then ZISK_HOME's two paths
# (README.md L198-L201)
WORKDIR /src/zisk
RUN --network=none cargo build --release --locked --bin cargo-zisk --bin cargo-zisk-dev \
 && cargo build --release --locked -p ziskclib \
 && ZISK_TOOLCHAIN_SOURCE_DIR=/fetch/zisk-toolchain target/release/cargo-zisk toolchain install \
 && mkdir -p /opt/zisk-home/bin \
 && cp target/release/libziskclib.a /opt/zisk-home/bin/ \
 && ln -s /src/zisk /opt/zisk-home/zisk
# The native tools, the verifier and the guest (README.md L159-L176), the guest checked against the SHA-256
# scripts/prove-segment.sh L13 pins
WORKDIR /src/gpt2-zisk
RUN --network=none cargo build --release --locked --manifest-path gpt2/Cargo.toml \
 && cargo build --release --locked --manifest-path verifier/Cargo.toml \
 && (cd gpt2 && /src/zisk/target/release/cargo-zisk build --release --bin segment) \
 && echo "$(sed -n 's/^expected=//p' scripts/prove-segment.sh)  gpt2/target/elf/riscv64ima-zisk-zkvm-elf/release/segment" \
    | sha256sum -c - \
 && mkdir -p /opt/gpt2-zisk \
 && cp gpt2/target/elf/riscv64ima-zisk-zkvm-elf/release/segment /opt/gpt2-zisk/segment.elf \
 && cp gpt2/target/release/prepare gpt2/target/release/segments gpt2/target/release/bench \
    verifier/target/release/verify /usr/local/bin/ \
 && rm -rf gpt2/target verifier/target
# The proving key by upstream's script, which diffs every file against keys/proving-key.sha256
# (scripts/setup-key.sh L18-L24); then the GPU expression kernels for sm_90 (an H200) by the fork's documented
# --gen-exps-only mode (setup_build.sh L22-L24, L141-L145), which adds files, so every listed file is checked
# again; then the program key, which must print the root hash of keys/program-key.json (README.md L185-L191).
# program-setup writes the guest's ROM files into ZISK_HOME/cache, which `prove` copies to /io/work.
RUN --network=none scripts/setup-key.sh /src/zisk /opt/gpt2-zisk/key \
 && (cd /src/zisk && tools/test-env/setup_build.sh --build-dir /opt/gpt2-zisk/key --gen-exps-only --exps-arch 90) \
 && (cd /opt/gpt2-zisk/key/provingKey && sha256sum --quiet -c /src/gpt2-zisk/keys/proving-key.sha256) \
 && /src/zisk/target/release/cargo-zisk-dev program-setup -e /opt/gpt2-zisk/segment.elf \
    -k /opt/gpt2-zisk/key/provingKey > /tmp/program-setup.log 2>&1 \
 && grep -qF "Root hash: $(cat keys/program-key.json)" /tmp/program-setup.log \
 && rm /tmp/program-setup.log \
 && chmod -R a+rX /opt /src
COPY fake/write_inputs.py /opt/iproofs/write_inputs.py
COPY gpt2-zisk/entrypoint /opt/gpt2-zisk-adapter/entrypoint
RUN --network=none useradd --uid 10001 --home-dir /opt/gpt2-zisk-home --create-home adapter \
 && python3 /opt/iproofs/write_inputs.py /fetch/inputs.lock /opt/iproofs/inputs.json \
    rust="$(rustc --version)" cargo="$(cargo --version)" zisk_rust="$(rustc +zisk --version)" \
    node="$(node --version)" nvcc="$(nvcc --version | tail -1)" strace="$(strace -V | head -1)" \
    cargo_zisk="$(/src/zisk/target/release/cargo-zisk --version)"
ARG IPROOFS_ADAPTER_COMMIT=unknown
ARG IPROOFS_ADAPTER_DIRTY=true
ENV IPROOFS_ADAPTER_COMMIT=${IPROOFS_ADAPTER_COMMIT} IPROOFS_ADAPTER_DIRTY=${IPROOFS_ADAPTER_DIRTY} \
    HOME=/opt/gpt2-zisk-home
USER 10001
ENTRYPOINT ["python3", "/opt/gpt2-zisk-adapter/entrypoint"]
