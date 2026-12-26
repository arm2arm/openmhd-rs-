# Dependency license review

OpenMHD-RS distributes its original Rust code under MIT. External components keep their own licenses. The original review at `3841743` covered 126 distinct crates.io name/version pairs. The 26 December inventory at `4c0681af` covers 131 pairs in four active Cargo builds, including locked build, optional and target-specific packages. Each published archive was checked against the SHA-256 in every lockfile that uses it. For the exact declaration, version, checksum and build membership, see the [package inventory](licenses/cargo-inventory.tsv).

| Cargo build | Registry packages in lock | Principal uses |
| --- | ---: | --- |
| [Workspace](../Cargo.lock) | 85 | Rayon kernels, Fourier transforms, SHA-256 checkpoints, faer sparse linear algebra, exact geometry |
| [MPI executable](../apps/openmhd-mpi/Cargo.lock) | 111 | Workspace libraries, rsmpi, bindgen and native library discovery |
| [3D backend comparison](../benchmarks/m2/backend/Cargo.lock) | 46 | Project mesh compared with meshless_voronoi using ibig |
| [Gravity threading comparison](../benchmarks/m3/gravity-threading/Cargo.lock) | 6 | Rayon static library linked with the C benchmark |

Counts overlap. The thirteen workspace members and three standalone project crates declare MIT in their manifests. Frozen manifests in scientific evidence packets describe the original runs. The current lockfiles describe possible packages across targets. Determine what a given release contains from its actual build, enabled features and distributed files.

## Compatibility and attribution

The package declarations support combining these dependencies with the project's MIT code while honoring the component terms. Use the MIT option where offered, subject to the file and feature conditions below. For exact package versions covered by the existing benchmark notice packet, its documented elections and supplied grants can be reused. Cargo's legacy slash-separated alternatives appear verbatim in the inventory. Apache-2.0, BSD-3-Clause and ISC components retain their license texts, applicable notices and conditions. [Cargo license expressions](https://doc.rust-lang.org/cargo/reference/manifest.html#the-license-and-license-file-fields) · [Benchmark license elections](galaxy/dependency_audit/release_notice_candidate/THIRD_PARTY.md)

| Component | Terms and action |
| --- | --- |
| faer 0.22.6 | The package declares MIT. Two Eigen-derived files, `tridiag_evd.rs` and `bidiag_svd.rs`, are MPL-2.0. AMD and COLAMD carry SuiteSparse BSD-3-Clause notices. Preserve the file headers. When distributing an executable containing MPL-covered code, tell recipients where to obtain the corresponding covered source, including any modifications, under MPL-2.0. The unmodified corresponding source for this pin is the [faer 0.22.6 archive](https://static.crates.io/crates/faer/faer-0.22.6.crate). The project’s separately written files can remain MIT. [Four original notices](licenses/upstream-notices.md) · [Mozilla license, §§3.1–3.3](https://www.mozilla.org/en-US/MPL/2.0/) |
| meshless_voronoi 0.7.2 | Its README ties licensing to the integer backend. The benchmark disables defaults and enables only `ibig`, which permits MIT or Apache-2.0. The reviewed notice packet selects Apache-2.0. Recheck the grant if backend selection changes. [Manifest](../benchmarks/m2/backend/Cargo.toml) · [Original grant](galaxy/dependency_audit/release_notice_candidate/licenses/meshless_voronoi-0.7.2/README.md) |
| MPI build dependencies | `bindgen` is BSD-3-Clause, `clang-sys` is Apache-2.0 and `libloading` is ISC. The rsmpi family offers MIT or Apache-2.0. Two published rsmpi helper archives omit the standalone license file. The matching upstream MIT text is retained with the corresponding equator, faer and nano-gemm upstream supplements. [Upstream texts and revisions](licenses/upstream-notices.md) |
| Data and incorporated routines | Retain the Unicode license for `unicode-ident` in addition to its Rust code license and the Unicode data notice for `regex-syntax` tables. Preserve glam’s `ATTRIBUTION.md`, libm’s source notices, and minimal-lexical’s BSD notice for its Go-derived compact conversion and Sun notice for its bundled math routine when including those parts. [Reviewed glam and libm materials](galaxy/dependency_audit/release_notice_candidate/THIRD_PARTY.md) · [Unicode tables](https://docs.rs/crate/regex-syntax/0.8.12/source/src/unicode_tables/LICENSE-UNICODE) · [minimal-lexical attribution](https://docs.rs/crate/minimal-lexical/0.2.1/source/LICENSE.md) · [Math source notice](https://docs.rs/crate/minimal-lexical/0.2.1/source/src/libm.rs) |
| Platform packages | For r-efi retain its README grant and AUTHORS. Matching upstream-root supplements for rstar and wasip2 are in the existing mesh review, with package versions and chosen license options. [Readable notices](galaxy/dependency_audit/release_notice_candidate/THIRD_PARTY.md) |

The mesh review covers 33 versions from an earlier isolated lock. Match each name, version and checksum before reusing its material. For a vendored source tree preserve upstream sources, copyright notices, complete license texts and applicable change notices. For a binary, installer or container, include the readable notices and corresponding-source information for its actual components. Review the native libraries and data separately. [Third-party notices](../THIRD_PARTY.md)

### Periodic Fourier solver

The periodic normal solver pins RustFFT 6.4.1 with its optional SIMD
features disabled. The workspace and MPI lockfiles also add num-integer
0.1.47, primal-check 0.3.4, strength_reduce 0.2.4 and transpose 0.2.3.
All five archive hashes match the two lockfiles. The published manifests
offer MIT or Apache-2.0 for each package. Retain the published license
and copyright notices for the chosen terms when distributing them.
The five checksum-matched archives each contain `LICENSE-MIT` and
`LICENSE-APACHE`. The workspace's magnetic, mesh, cosmology and galaxy
crates all use the same RustFFT version without default features.
[Workspace lock](../Cargo.lock) · [MPI lock](../apps/openmhd-mpi/Cargo.lock).

## Reproduce or update the inventory

The [offline CI check](../.github/scripts/test_cargo_inventory.py) compares
names, versions, checksums and build membership against all four lockfiles.
Verifying the declared terms requires the published archives. At release,
check the notices against the actual artifacts and enabled features.

Run from the repository root with Cargo and Python 3.11 or newer. Fetching populates Cargo’s registry cache without running build scripts. The inventory reader checks archive hashes and reads the published manifests. A changed row calls for a fresh review of its actual license files, headers and enabled features.

```sh
for manifest in Cargo.toml apps/openmhd-mpi/Cargo.toml benchmarks/m2/backend/Cargo.toml benchmarks/m3/gravity-threading/Cargo.toml
do
    cargo fetch --locked --manifest-path "$manifest" || exit 1
done
python3 scripts/cargo_license_inventory.py > /tmp/openmhd-cargo-licenses.tsv
diff -u docs/licenses/cargo-inventory.tsv /tmp/openmhd-cargo-licenses.tsv
```

For a specific target, use `cargo tree --locked --manifest-path <Cargo.toml> --target <target> -e features` and inspect the files included in the distribution. For a new Git dependency or vendored import, record its immutable source, license and notices separately before merging it.
