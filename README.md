# VerifyHash

[![Website](https://img.shields.io/badge/web-verifyhash.com-2563eb)](https://verifyhash.com/)
[![Sponsor on GitHub](https://img.shields.io/badge/sponsor-%E2%9D%A4-db61a2?logo=githubsponsors)](https://github.com/sponsors/verifyhash)

Independent research publishing **explicit, independently verifiable cryptographic and mathematical constructions** — all MIT-licensed, shipped with zero-dependency standalone verifiers, Zenodo DOIs, RFC-3161 timestamps, and OpenTimestamps proofs.

Research and optimization pipelines are **AI-assisted, human-steered, and deterministically verified**: every result is checked by an exact standalone script from first principles (no unverified claims). Corrections and shorter/smaller constructions are always welcome.

## Consolidated Repositories

All new releases are published in these topic repositories *(earlier single-construction repositories remain online as immutable archives so Zenodo DOIs and upstream references never break)*:

| Repository | Scope |
| --- | --- |
| [`verifyhash/addition-chains`](https://github.com/verifyhash/addition-chains) | Constant-time addition chains for elliptic-curve, pairing, and ZK/STARK fields |
| [`verifyhash/boolean-circuits`](https://github.com/verifyhash/boolean-circuits) | Low-AND, low-depth, and compact cryptographic, PQC, ZK, and arithmetic Boolean circuits |
| [`verifyhash/bilinear-and-fmm`](https://github.com/verifyhash/bilinear-and-fmm) | Finite-field bilinear complexity & fast matrix multiplication tensors |
| [`verifyhash/primitives`](https://github.com/verifyhash/primitives) | Zero-dependency `#![no_std]` Rust and single-header C99 drop-in primitives |
| [`verifyhash/coding-theory-records`](https://github.com/verifyhash/coding-theory-records) | Explicit constructions & bounds for linear, LCD, self-orthogonal, constant-weight, and subspace codes |
| [`verifyhash/combinatorial-designs`](https://github.com/verifyhash/combinatorial-designs) | Explicit constructions & bounds for covering arrays, covering designs, MOLS, and weighing matrices |
| [`verifyhash/finite-geometry-records`](https://github.com/verifyhash/finite-geometry-records) | Explicit constructions & bounds for projective caps, covering codes, and finite geometry |
| [`verifyhash/records`](https://github.com/verifyhash/records) | Master index tracking published results and current record holders — corrections welcome |

## Selected Upstream & Public Records

- **Merged upstream:**
  - `randombit/botan` — shorter constant-time scalar inversion chains for `secp384r1` ([#6213](https://github.com/randombit/botan/pull/6213)), `secp256r1`, and `secp256k1` ([#6217](https://github.com/randombit/botan/pull/6217))
  - `RustCrypto/block-ciphers` — Kuznyechik `l_step` palindromic L-coefficient optimization ([#616](https://github.com/RustCrypto/block-ciphers/pull/616))
- **Approved upstream:**
  - `openssl/openssl` — shorter constant-time P-256 scalar inversion chain in `ecp_nistz256` ([#34359](https://github.com/openssl/openssl/pull/34359))
  - `Consensys-Incorporated/gnark-crypto` — shared reduced partial sums in BabyBear/KoalaBear E6 `Mul` & `Square` ([#1002](https://github.com/Consensys-Incorporated/gnark-crypto/pull/1002))
- **Listed on [`additionchains.com`](https://additionchains.com/LargeChains.html):** current shortest listed chains for NIST P-256 (`281`), Curve25519 (`275`), secp256k1 (`282`), NIST P-384 (`418`) scalar inversions, and Vesta `Fp` Tonelli–Shanks (`238`).

## Feedback & Suggestions

We're still learning and refining how we publish and contribute, so **please don't hesitate to speak up** if you spot a mistake, missing attribution, an outdated record, or anything we should change or do differently (in our repositories, benchmarks, or upstream PRs). Open an issue anywhere, reply directly on a PR, or email `hello@verifyhash.com` — honest feedback and suggestions are always appreciated.

---

*Contact:* `hello@verifyhash.com`
