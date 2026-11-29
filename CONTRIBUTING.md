# Contributing to OpenMHD-RS

## Submit a change

Start a branch from `main` and open a pull request against `main`. Link the issue or describe the problem, explain the change, and give the commands and results a reviewer can reproduce. For documentation, check the changed links and examples. For dependency or FFI changes, identify the versions, enabled features, native libraries, licensing and any new `unsafe` boundary. The maintainer reviews contributions and decides when to merge. [Current roadmap](docs/ROADMAP.md)

## Scientific changes

1. Identify the physical or numerical claim and its scope. For a paper-derived operation, specify the paper version, equation or page, the discrete stencil, and any engineering choices. Record units, boundary conditions, precision, mesh and timestep assumptions relevant to the change.
2. Provide a small deterministic regression for the changed behavior. For new physical claims, register the reference, grids and acceptance thresholds before running the campaign. Select applicable convergence, conservation, boost and magnetic-divergence checks. Name the discrete divergence operator used.
3. Use the pinned toolchain. The workspace checks are `cargo fmt --check`, `cargo clippy --all-targets --all-features -- -D warnings` and `cargo test --workspace --locked`. Run new tests and evolutions on REANA. Submit independent benchmark cases as separate workflows with declared threads and memory. Respect the build and preflight dependencies. [REANA execution](docs/REANA.md)
4. Link the source revision, exact configuration, workflow receipts, measured results and reproduction instructions. Preserve failed checks and explain the limits of the result. For milestone acceptance, a separate reviewer checks the source and evidence against the registered criteria, and the maintainer or delegated coordinator records the decision. Identify the reviewer and label AI-assisted and independent human reviews accurately. [Validation guide](docs/VALIDATION.md) · [Example acceptance record](tests/reference/m1_final_acceptance/acceptance.json)

## License and third-party material

By submitting original code, you agree to license your contribution under the project's MIT license. Contributors retain copyright in their work. Preserve existing copyright and license notices. Use the SPDX expression `MIT` in the Cargo manifest of a new original crate (`license.workspace = true` for a workspace member). [MIT license](LICENSE)

Before adding a dependency, copied passage of code, dataset, figure or other third-party material, identify the upstream source, revision, applicable grant and intended use. Check the actual files, transitive dependencies, enabled features and notices for the source or binary being distributed. Document the result and preserve required text and attribution alongside the material. If redistribution rights are unresolved, reference the source or arrange authorized access before adding a copy. [Dependency review and inventory](docs/DEPENDENCIES.md) · [Third-party notices](THIRD_PARTY.md)

## Credit and citation

Git history records contributions. Credit code, data, analysis and review in the relevant pull request or report, using contributors' preferred names. For a publication, agree authorship with the people who contributed substantially and who review and take responsibility for the manuscript. Acknowledge other contributions with permission. Identify AI assistance in the methods or review record and name the responsible human or project decision-maker.

When reporting results, cite OpenMHD-RS with the tag or full commit used and link the benchmark configuration or evidence. Cite Springel, Mayer & Pakmor for the numerical method and the upstream authors of any external solver, dataset or figure you use. [Software citation](CITATION.cff) · [Method paper](https://arxiv.org/abs/2609.35989) · [Reference sources](docs/REFERENCES.md)
