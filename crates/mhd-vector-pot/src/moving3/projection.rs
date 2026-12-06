//! S10–S12. Cache the shared-face curl rows for both actions in each normal solve.
use super::*;
use mhd_core::cross;

mod spectral;
use spectral::PeriodicScreen;

pub(super) struct ScreenedCurl {
    rows: Vec<Vec<(usize, Vec3)>>,
    // Each entry addresses a row and a term in that row. Keep incoming
    // entries in ascending row order, exactly as in the original scatter.
    transpose: Vec<Vec<[u32; 2]>>,
    volumes: Vec<f64>,
    diagonal: Vec<Vec3>,
    screen_scales: Option<Vec<f64>>,
    periodic: Option<PeriodicScreen>,
    #[cfg(feature = "jittered-fft-preconditioner")]
    jittered_preconditioner: Option<PeriodicScreen>,
    method: InductionCorrection3,
}

const CELL_GRAIN: NonZeroUsize = NonZeroUsize::new(64).unwrap();
const FACE_BATCH: NonZeroUsize = NonZeroUsize::new(1024).unwrap();
const SOLVE_TOLERANCE: f64 = 1e-11;

fn inner(a: &[Vec3], b: &[Vec3]) -> f64 {
    a.iter().zip(b).map(|(&x, &y)| dot(x, y)).sum()
}

impl ScreenedCurl {
    pub(super) fn new(op: &SharedFaceCurl3, method: InductionCorrection3) -> Result<Self> {
        let mesh = op.mesh();
        let volumes: Vec<_> = mesh.cells().iter().map(|c| c.volume).collect();
        let mut cell_rows = vec![BTreeMap::<usize, Vec3>::new(); volumes.len()];
        // Evaluate each shared-face row once. Accumulate its two oriented
        // contributions in face order, including across batch boundaries.
        parallel::visit_ordered(
            mesh.faces().len(),
            FACE_BATCH,
            NonZeroUsize::MIN,
            |j| -> Result<_> {
                let f = &mesh.faces()[j];
                let right = f.right.ok_or("periodic face without neighbour")?;
                if f.left == right {
                    return Ok(None);
                }
                Ok(Some((right, op.face_weights(j)?)))
            },
            |j, computed| -> Result<()> {
                let Some((right, weights)) = computed? else {
                    return Ok(());
                };
                let f = &mesh.faces()[j];
                for (i, oriented_area) in [(f.left, f.area), (right, -f.area)] {
                    for (&source, &weight) in &weights {
                        let g = cell_rows[i].entry(source).or_default();
                        for (x, n) in g.iter_mut().zip(f.normal) {
                            *x += oriented_area * n * weight;
                        }
                    }
                }
                Ok(())
            },
        )?;
        let mut operator = Self::from_rows(volumes, cell_rows, method)?;
        if let Some(scales) = &operator.screen_scales {
            operator.periodic = PeriodicScreen::build(
                mesh,
                &operator.rows[0],
                &operator.volumes,
                operator.diagonal[0].map(|d| d * scales[0]),
            );
            #[cfg(feature = "jittered-fft-preconditioner")]
            if operator.periodic.is_none() {
                operator.jittered_preconditioner = PeriodicScreen::build_jittered_preconditioner(
                    mesh,
                    &operator.rows,
                    &operator.volumes,
                    &operator.diagonal,
                    scales,
                );
            }
        }
        Ok(operator)
    }

    pub(super) fn from_rows(
        volumes: Vec<f64>,
        cell_rows: Vec<BTreeMap<usize, Vec3>>,
        method: InductionCorrection3,
    ) -> Result<Self> {
        let mut diagonal = vec![[0.; 3]; volumes.len()];
        let mut incoming = vec![0; volumes.len()];
        let rows: Vec<Vec<_>> = cell_rows
            .into_iter()
            .zip(&volumes)
            .map(|(row, &v)| {
                row.into_iter()
                    .map(|(j, w)| {
                        let g = w.map(|x| x / v);
                        incoming[j] += 1;
                        for (k, d) in diagonal[j].iter_mut().enumerate() {
                            *d += v * (g[(k + 1) % 3].powi(2) + g[(k + 2) % 3].powi(2));
                        }
                        (j, g)
                    })
                    .collect()
            })
            .collect();
        let peak = diagonal.iter().flatten().copied().fold(0., f64::max);
        if diagonal
            .iter()
            .flatten()
            .any(|&d| !d.is_finite() || (d > 0. && d < 1e-14 * peak))
        {
            return Err("screened curl has a nonfinite or poorly scaled column".into());
        }
        let screen_scales = if method == InductionCorrection3::MeshScaledResidual {
            let total: f64 = volumes.iter().sum();
            if !total.is_finite() || total <= 0. {
                return Err("invalid box volume for mesh-scaled curl screen".into());
            }
            let scales: Vec<_> = volumes
                .iter()
                .map(|&volume| (volume / total).cbrt().powi(2))
                .collect();
            if scales
                .iter()
                .zip(&volumes)
                .zip(&diagonal)
                .any(|((&scale, &v), d)| {
                    v <= 0.
                        || !scale.is_finite()
                        || scale <= 0.
                        || d.iter().any(|&v| v > 0. && v * scale == 0.)
                })
            {
                return Err("invalid mesh-scaled curl screen".into());
            }
            Some(scales)
        } else {
            None
        };
        let mut transpose: Vec<_> = incoming.into_iter().map(Vec::with_capacity).collect();
        for (i, row) in rows.iter().enumerate() {
            let i = u32::try_from(i)?;
            for (term, &(j, _)) in row.iter().enumerate() {
                transpose[j].push([i, u32::try_from(term)?]);
            }
        }
        Ok(Self {
            rows,
            transpose,
            volumes,
            diagonal,
            screen_scales,
            periodic: None,
            #[cfg(feature = "jittered-fft-preconditioner")]
            jittered_preconditioner: None,
            method,
        })
    }
    fn curl_row(&self, x: &[Vec3], i: usize) -> Vec3 {
        self.rows[i]
            .iter()
            .fold([0.; 3], |s, &(j, g)| add(s, cross(g, x[j])))
    }
    fn curl(&self, x: &[Vec3]) -> Vec<Vec3> {
        parallel::map_indexed(self.rows.len(), CELL_GRAIN, |i| self.curl_row(x, i))
    }
    fn dual_column(&self, weighted: &[Vec3], j: usize) -> Vec3 {
        self.transpose[j].iter().fold([0.; 3], |sum, &[i, term]| {
            let i = i as usize;
            add(sum, cross(weighted[i], self.rows[i][term as usize].1))
        })
    }
    fn dual(&self, x: &[Vec3]) -> Vec<Vec3> {
        let weighted = parallel::map_indexed(self.rows.len(), CELL_GRAIN, |i| {
            x[i].map(|b| self.volumes[i] * b)
        });
        parallel::map_indexed(self.transpose.len(), CELL_GRAIN, |j| {
            self.dual_column(&weighted, j)
        })
    }
    fn normal_into(&self, x: &[Vec3], weighted: &mut [Vec3], output: &mut [Vec3]) {
        parallel::fill_indexed(weighted, CELL_GRAIN, |i| {
            self.curl_row(x, i).map(|b| self.volumes[i] * b)
        });
        parallel::fill_indexed(output, CELL_GRAIN, |i| {
            let y = self.dual_column(weighted, i);
            let scale = self.screen_scales.as_ref().map_or(1., |scales| scales[i]);
            std::array::from_fn(|k| y[k] + (scale * self.diagonal[i][k]) * x[i][k])
        });
    }
    fn residual_norm(
        &self,
        x: &[Vec3],
        b: &[Vec3],
        weighted: &mut [Vec3],
        work: &mut [Vec3],
    ) -> f64 {
        self.normal_into(x, weighted, work);
        for (value, &rhs) in work.iter_mut().zip(b) {
            *value = sub(rhs, *value);
        }
        inner(work, work).sqrt()
    }
    fn precondition_into(&self, x: &[Vec3], output: &mut [Vec3]) {
        #[cfg(feature = "jittered-fft-preconditioner")]
        if let Some(preconditioner) = &self.jittered_preconditioner {
            preconditioner.solve(x, output);
            return;
        }
        for (i, ((slot, r), &column)) in output.iter_mut().zip(x).zip(&self.diagonal).enumerate() {
            let d = self.screen_scales.as_ref().map_or(column, |scales| {
                column.map(|value| value + scales[i] * value)
            });
            *slot = std::array::from_fn(|k| if d[k] == 0. { 0. } else { r[k] / d[k] });
        }
    }
    pub(super) fn correction(
        &self,
        defect: &[Vec3],
        interval: f64,
    ) -> Result<(Vec<Vec3>, SolveReport)> {
        let (mut correction, report) = self.solve(defect, interval)?;
        if self.method == InductionCorrection3::Screened {
            return Ok((correction, report));
        }
        // Both normal solves use the same SPD operator. The second RHS is
        // the physical target remaining after the first curl increment.
        let remaining: Vec<_> = defect
            .iter()
            .zip(self.curl(&correction))
            .map(|(&error, actual)| sub(error.map(|x| interval * x), actual))
            .collect();
        let (increment, next) = self.solve(&remaining, 1.)?;
        for (total, extra) in correction.iter_mut().zip(increment) {
            *total = add(*total, extra);
        }
        Ok((
            correction,
            SolveReport {
                iterations: report.iterations + next.iterations,
                rhs_norm: report.rhs_norm.max(next.rhs_norm),
                true_residual: report.true_residual.max(next.true_residual),
            },
        ))
    }

    fn solve(&self, defect: &[Vec3], interval: f64) -> Result<(Vec<Vec3>, SolveReport)> {
        let b: Vec<_> = self
            .dual(defect)
            .into_iter()
            .map(|v| v.map(|x| interval * x))
            .collect();
        let norm = inner(&b, &b).sqrt();
        if !norm.is_finite()
            || b.iter()
                .flatten()
                .zip(self.diagonal.iter().flatten())
                .any(|(&x, &d)| d == 0. && x != 0.)
        {
            return Err("inconsistent screened induction RHS".into());
        }
        let mut x = vec![[0.; 3]; b.len()];
        if norm <= 1e-30 {
            return Ok((
                x,
                SolveReport {
                    iterations: 0,
                    rhs_norm: norm,
                    true_residual: norm,
                },
            ));
        }
        let mut weighted = vec![[0.; 3]; b.len()];
        let mut hp = vec![[0.; 3]; b.len()];
        if let Some(periodic) = &self.periodic {
            periodic.solve(&b, &mut x);
            // Certify the result against the assembled sparse operator.
            // Geometry and reconstruction roundoff can break convolution symmetry.
            let true_residual = self.residual_norm(&x, &b, &mut weighted, &mut hp) / norm;
            if true_residual <= SOLVE_TOLERANCE {
                return Ok((
                    x,
                    SolveReport {
                        iterations: 0,
                        rhs_norm: norm,
                        true_residual,
                    },
                ));
            }
            x.fill([0.; 3]);
        }
        let mut r = b.clone();
        let mut p = vec![[0.; 3]; b.len()];
        let mut z = vec![[0.; 3]; b.len()];
        self.precondition_into(&r, &mut p);
        let mut rz = inner(&r, &p);
        for iterations in 1..=24 * b.len() {
            self.normal_into(&p, &mut weighted, &mut hp);
            let curvature = inner(&p, &hp);
            if !(curvature.is_finite() && curvature > 0. && rz.is_finite() && rz > 0.) {
                return Err("invalid screened induction curvature".into());
            }
            let alpha = rz / curvature;
            for i in 0..x.len() {
                x[i] = axpy(x[i], alpha, p[i]);
                r[i] = axpy(r[i], -alpha, hp[i]);
            }
            if inner(&r, &r).sqrt() <= SOLVE_TOLERANCE * norm {
                let true_residual = self.residual_norm(&x, &b, &mut weighted, &mut hp) / norm;
                if !true_residual.is_finite() || true_residual > 1e-9 {
                    return Err("screened induction true residual exceeds tolerance".into());
                }
                return Ok((
                    x,
                    SolveReport {
                        iterations,
                        rhs_norm: norm,
                        true_residual,
                    },
                ));
            }
            self.precondition_into(&r, &mut z);
            let next = inner(&r, &z);
            for (direction, &v) in p.iter_mut().zip(&z) {
                *direction = axpy(v, next / rz, *direction);
            }
            rz = next;
        }
        Err("screened induction iteration limit".into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::parallel::{team_size, with_threads};
    use moving_mesh::three_d::fit::SampleKey3;

    #[test]
    fn mesh_scaled_screen_matches_the_periodic_fourier_defect() {
        let n = 8_usize;
        let h = 1. / n as f64;
        let volume = h.powi(3);
        let cell_count = n.pow(3);
        let volumes = vec![volume; cell_count];
        let coefficient = volume / (2. * h);
        let rows: Vec<_> = (0..cell_count)
            .map(|i| {
                let x = i % n;
                let row = i - x;
                let left = row + (x + n - 1) % n;
                let right = row + (x + 1) % n;
                BTreeMap::from([
                    (left, [-coefficient, 0., 0.]),
                    (right, [coefficient, 0., 0.]),
                ])
            })
            .collect();
        let angle = std::f64::consts::TAU * h;
        let potential: Vec<_> = (0..cell_count)
            .map(|i| [0., (angle * (i % n) as f64).sin(), 0.])
            .collect();
        let measure = |method, scale: f64| {
            let screen = ScreenedCurl::from_rows(volumes.clone(), rows.clone(), method).unwrap();
            let target = screen.curl(&potential);
            let (increment, solve) = screen.correction(&target, 1.).unwrap();
            assert!(solve.iterations >= 2 && solve.true_residual <= 1e-9);
            let corrected = screen.curl(&increment);
            let remaining: Vec<_> = target
                .iter()
                .zip(&corrected)
                .map(|(&expected, &actual)| sub(expected, actual))
                .collect();
            let fraction = (inner(&remaining, &remaining) / inner(&target, &target)).sqrt();
            let diagonal = volume * scale / (2. * h * h);
            let eigenvalue = volume * (angle.sin() / h).powi(2);
            let predicted = (diagonal / (eigenvalue + diagonal)).powi(2);
            assert!((fraction - predicted).abs() < 1e-10);
            let mean = corrected
                .iter()
                .fold([0.; 3], |sum, &row| axpy(sum, volume, row));
            assert!(dot(mean, mean).sqrt() < 1e-13);
            fraction
        };
        let original = measure(InductionCorrection3::RefineResidual, 1.);
        let scaled = measure(InductionCorrection3::MeshScaledResidual, h * h);
        assert!(scaled < 0.01 * original);
    }

    fn shuffled_uniform_screen() -> (ScreenedCurl, Vec<Vec3>) {
        let n = 8_usize;
        let cells = n.pow(3);
        let sites: Vec<_> = (0..cells)
            .map(|owner| {
                let slot = (73 * owner + 19) % cells;
                Generator3 {
                    id: SampleKey3::from_words(7, owner as u64, Image3::ZERO).owner,
                    position: [slot % n, slot / n % n, slot / n / n]
                        .map(|x| (x as f64 + 0.5) / n as f64),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        let geometry = HalfSpaceOracle3::try_supported_product(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
        )
        .unwrap()
        .unwrap();
        let op = SharedFaceCurl3::from_validated(geometry.geometry()).unwrap();
        let defect = (0..cells)
            .map(|i| std::array::from_fn(|k| ((13 * i * (k + 1) + 37 * k) % 97) as f64 / 64.))
            .collect();
        let screen = ScreenedCurl::new(&op, InductionCorrection3::MeshScaledResidual).unwrap();
        assert!(screen.periodic.is_some());
        (screen, defect)
    }

    #[test]
    fn periodic_screen_matches_cg_on_shuffled_owners() {
        let (mut screen, defect) = shuffled_uniform_screen();
        let (direct, direct_report) = screen.correction(&defect, 1. / 32.).unwrap();
        assert_eq!(direct_report.iterations, 0);
        assert!(direct_report.rhs_norm > 1e-30 && direct_report.true_residual <= 1e-11);

        screen.periodic = None;
        let (cg, cg_report) = screen.correction(&defect, 1. / 32.).unwrap();
        assert!(cg_report.iterations > 0);
        let error = direct
            .iter()
            .zip(&cg)
            .map(|(&actual, &expected)| sub(actual, expected))
            .collect::<Vec<_>>();
        assert!(inner(&error, &error).sqrt() <= 1e-9 * inner(&cg, &cg).sqrt());
    }

    #[cfg(feature = "jittered-fft-preconditioner")]
    #[test]
    fn jittered_fft_preserves_the_sparse_screen_solution() {
        let n = 4_usize;
        let count = n.pow(3);
        let sites: Vec<_> = (0..count)
            .map(|owner| {
                let slot = (29 * owner + 7) % count;
                let coordinates = [slot % n, slot / n % n, slot / n / n];
                Generator3 {
                    id: SampleKey3::from_words(7, owner as u64, Image3::ZERO).owner,
                    position: std::array::from_fn(|axis| {
                        let offset = ((slot * (7 + 4 * axis) + 3 * axis) % 11) as f64 - 5.;
                        (coordinates[axis] as f64 + 0.5 + 0.012 * offset) / n as f64
                    }),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        let geometry = HalfSpaceOracle3::build_supported_periodic(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
        )
        .unwrap();
        let operator = SharedFaceCurl3::from_validated(geometry.geometry()).unwrap();
        let mut screen =
            ScreenedCurl::new(&operator, InductionCorrection3::MeshScaledResidual).unwrap();
        assert!(screen.periodic.is_none() && screen.jittered_preconditioner.is_some());
        let defect: Vec<Vec3> = (0..count)
            .map(|i| std::array::from_fn(|k| ((13 * i * (k + 1) + 37 * k) % 97) as f64 / 64.))
            .collect();
        let (actual, report) = screen.correction(&defect, 1. / 32.).unwrap();
        screen.jittered_preconditioner = None;
        let (reference, diagonal_report) = screen.correction(&defect, 1. / 32.).unwrap();
        assert!(report.iterations > 0 && diagonal_report.iterations > 0);
        assert!(report.true_residual <= 1e-9 && diagonal_report.true_residual <= 1e-9);
        let field = screen.curl(&actual);
        let reference_field = screen.curl(&reference);
        let differences: Vec<_> = field
            .iter()
            .zip(&reference_field)
            .map(|(&a, &b)| sub(a, b))
            .collect();
        assert!(
            inner(&differences, &differences).sqrt()
                <= 1e-8 * inner(&reference_field, &reference_field).sqrt()
        );
    }

    #[test]
    fn periodic_screen_rejects_mismatched_sparse_rows() {
        let (mut screen, defect) = shuffled_uniform_screen();
        // Keep the representative Fourier row but change another row of the
        // actual operator. This simulates a stencil that varies by owner.
        screen.rows[1][0].1[0] += 1.;
        let (fallback, fallback_report) = screen.solve(&defect, 1. / 32.).unwrap();
        assert!(fallback_report.iterations > 0);

        screen.periodic = None;
        let (cg, cg_report) = screen.solve(&defect, 1. / 32.).unwrap();
        assert_eq!(fallback_report.iterations, cg_report.iterations);
        assert_eq!(
            fallback_report.true_residual.to_bits(),
            cg_report.true_residual.to_bits()
        );
        for (a, b) in fallback.into_iter().zip(cg) {
            assert_eq!(a.map(f64::to_bits), b.map(f64::to_bits));
        }
    }

    #[test]
    fn cubic_screened_normal_residual_matches_face_actions() {
        use crate::operators3::MovingCubicFaceCurl3;
        use moving_mesh::three_d::operator_mesh::MetricRadius3;

        let sites: Vec<_> = (0..27)
            .map(|i| Generator3 {
                id: SampleKey3::from_words(19, i as u64, Image3::ZERO).owner,
                position: [i % 3, i / 3 % 3, i / 9].map(|j| [0.125, 0.4375, 0.8125][j]),
                winding: Image3::ZERO,
            })
            .collect();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let velocity =
            BTreeMap::from_iter(sites.iter().map(|g| (g.id, [g.position[1] / 8., 0., 0.])));
        let mesh = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let (stage, _) = MagneticStage::build(
            &mesh,
            &velocity,
            MagneticReconstruction3::PeriodicMetricCubic,
        )
        .unwrap();
        let screen = stage.screen(InductionCorrection3::Screened).unwrap();
        let root = CubicCartesianDeparture3::build_cubic(&mesh, &velocity, DepartureSide3::Future)
            .unwrap();
        let motion =
            PrescribedCubicPolygonRates3::from_cartesian_departure(&mesh, &velocity, &root)
                .unwrap();
        let direct = MovingCubicFaceCurl3::assemble_cartesian_departure(
            &mesh,
            &motion,
            &root,
            MetricRadius3::TwoAndAHalfWidths,
        )
        .unwrap();
        let target: Vec<_> = (0..sites.len())
            .map(|i| std::array::from_fn(|k| ((7 * i + 11 * k + 1) % 19) as f64 / 16. - 9. / 16.))
            .collect();
        let dt = 1. / 32.;
        let (z, solve) = screen.correction(&target, dt).unwrap();
        let physical: Vec<_> = direct
            .apply(&mesh, &motion, &z)
            .unwrap()
            .field
            .into_iter()
            .zip(&target)
            .zip(mesh.geometry().cells())
            .map(|((actual, &b), c)| axpy(actual, -dt, b).map(|x| c.volume * x))
            .collect();
        let zero = vec![[0.; 3]; sites.len()];
        let mut defect = direct.transpose(&mesh, &motion, &physical, &zero).unwrap();
        let diagonal = direct.gram_diagonal(&mesh, &motion).unwrap();
        for ((r, d), x) in defect.iter_mut().zip(diagonal).zip(z) {
            for k in 0..3 {
                r[k] += d[k] * x[k];
            }
        }
        let independent = inner(&defect, &defect).sqrt() / solve.rhs_norm;
        println!(
            "CUBIC_COUPLED_NORMAL {} {independent:.17e}",
            solve.iterations
        );
        assert!(solve.iterations > 0 && independent <= 1e-9);
    }

    #[test]
    fn screened_curl_parallel_solve_preserves_scatter_and_serial_words() {
        const N: usize = 8;
        let sites: Vec<_> = (0..N.pow(3))
            .map(|i| Generator3 {
                id: SampleKey3::from_words(19, i as u64, Image3::ZERO).owner,
                position: [i / (N * N), (i / N) % N, i % N].map(|q| (q as f64 + 0.5) / N as f64),
                winding: Image3::ZERO,
            })
            .collect();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let mesh = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let op = SharedFaceCurl3::from_validated(mesh.geometry()).unwrap();
        let cached = ScreenedCurl::new(&op, InductionCorrection3::Screened).unwrap();
        let input: Vec<Vec3> = (0..sites.len())
            .map(|i| std::array::from_fn(|k| (((37 * i + 13 * k) % 199) as f64 - 97.) / 31.))
            .collect();
        let mut scatter = vec![[0.; 3]; input.len()];
        let mut serial_curl = Vec::new();
        for (i, row) in cached.rows.iter().enumerate() {
            let weighted = input[i].map(|x| cached.volumes[i] * x);
            let mut field = [0.; 3];
            for &(j, g) in row {
                scatter[j] = add(scatter[j], cross(weighted, g));
                field = add(field, cross(g, input[j]));
            }
            serial_curl.push(field);
        }
        let words =
            |values: &[Vec3]| -> Vec<_> { values.iter().flatten().map(|x| x.to_bits()).collect() };
        let (serial_correction, serial_report) = cached.correction(&input, 1. / 32.).unwrap();
        assert!(serial_report.iterations > 0);
        for threads in [1, 2] {
            with_threads(threads, || {
                assert_eq!(team_size(), threads);
                let threaded = ScreenedCurl::new(&op, InductionCorrection3::Screened).unwrap();
                assert_eq!(threaded.rows.len(), cached.rows.len());
                for (actual, expected) in threaded.rows.iter().zip(&cached.rows) {
                    assert!(
                        actual
                            .iter()
                            .map(|(i, v)| (i, v.map(f64::to_bits)))
                            .eq(expected.iter().map(|(i, v)| (i, v.map(f64::to_bits))))
                    );
                }
                assert_eq!(threaded.transpose, cached.transpose);
                assert_eq!(words(&threaded.diagonal), words(&cached.diagonal));
                assert_eq!(words(&threaded.dual(&input)), words(&scatter));
                assert_eq!(words(&threaded.curl(&input)), words(&serial_curl));
                let expected: Vec<_> = cached
                    .dual(&serial_curl)
                    .into_iter()
                    .enumerate()
                    .map(|(i, y)| {
                        std::array::from_fn(|k| y[k] + cached.diagonal[i][k] * input[i][k])
                    })
                    .collect();
                let mut weighted = vec![[f64::NAN; 3]; input.len()];
                let mut normal = vec![[f64::NAN; 3]; input.len()];
                threaded.normal_into(&input, &mut weighted, &mut normal);
                assert_eq!(words(&normal), words(&expected));
                let (correction, report) = threaded.correction(&input, 1. / 32.).unwrap();
                assert_eq!(words(&correction), words(&serial_correction));
                assert_eq!(report.iterations, serial_report.iterations);
                assert_eq!(report.rhs_norm.to_bits(), serial_report.rhs_norm.to_bits());
                assert_eq!(
                    report.true_residual.to_bits(),
                    serial_report.true_residual.to_bits()
                );
            })
            .unwrap();
        }
    }

    #[test]
    fn moving_screen_matches_independent_face_actions_and_normal_residual() {
        let sites: Vec<_> = include_str!("../../tests/fixtures/m2c_shared_jitter.bits")
            .lines()
            .enumerate()
            .map(|(i, row)| {
                let x: Vec<_> = row
                    .split_whitespace()
                    .map(|v| f64::from_bits(u64::from_str_radix(v, 16).unwrap()))
                    .collect();
                Generator3 {
                    id: SampleKey3::from_words(7, i as u64, Image3::ZERO).owner,
                    position: x.try_into().unwrap(),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        let g = HalfSpaceOracle3::build_supported_periodic(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
        )
        .unwrap();
        let op = SharedFaceCurl3::from_validated(g.geometry()).unwrap();
        let cached = ScreenedCurl::new(&op, InductionCorrection3::Screened).unwrap();
        let scaled_screen =
            ScreenedCurl::new(&op, InductionCorrection3::MeshScaledResidual).unwrap();
        assert!(scaled_screen.periodic.is_none());
        let a: Vec<Vec3> = (0..sites.len())
            .map(|i| std::array::from_fn(|k| (((7 * i + 11 * k + 1) % 19) as f64 - 9.) / 16.))
            .collect();
        let direct = op.apply(&a).unwrap();
        let gram = op.gram_diagonal().unwrap();
        let worst = |v: &[Vec3], w: &[Vec3]| {
            v.iter()
                .flatten()
                .zip(w.iter().flatten())
                .map(|(a, b)| (a - b).abs())
                .fold(0., f64::max)
        };
        assert!(worst(&direct, &cached.curl(&a)) < 1e-12);
        assert!(worst(&gram, &cached.diagonal) < 1e-12);
        let dt = 1. / 32.;
        let (z, report) = cached.correction(&a, dt).unwrap();
        let scaled = |b: &[Vec3]| {
            b.iter()
                .zip(&cached.volumes)
                .map(|(v, h)| v.map(|x| x * h))
                .collect::<Vec<_>>()
        };
        let physical: Vec<_> = op
            .apply(&z)
            .unwrap()
            .iter()
            .zip(&a)
            .map(|(&v, &target)| axpy(v, -dt, target))
            .collect();
        let mut residual = op.transpose(&scaled(&physical)).unwrap();
        for ((v, d), x) in residual.iter_mut().zip(gram).zip(z) {
            for k in 0..3 {
                v[k] += d[k] * x[k];
            }
        }
        assert!(inner(&residual, &residual).sqrt() / report.rhs_norm < 1e-9);
        assert!(inner(&physical, &physical).sqrt() > 1e-4 && report.iterations > 0);
        let (zero, sol) = cached.correction(&a, 0.).unwrap();
        assert!(zero.iter().flatten().all(|x| *x == 0.));
        assert_eq!(sol.iterations, 0);

        let refined = ScreenedCurl::new(&op, InductionCorrection3::RefineResidual).unwrap();
        let (z, report_refined) = refined.correction(&a, dt).unwrap();
        let induced = op.apply(&z).unwrap();
        let remaining: Vec<_> = induced
            .iter()
            .zip(&a)
            .map(|(&actual, &target)| axpy(actual, -dt, target))
            .collect();
        let norm = |rows: &[Vec3]| inner(rows, &scaled(rows)).sqrt();
        assert!(norm(&remaining) < norm(&physical));
        assert!(report_refined.iterations > report.iterations);
        assert!(report_refined.true_residual <= 1e-9);
        let mean = induced
            .iter()
            .zip(&cached.volumes)
            .fold([0.; 3], |sum, (&row, &volume)| axpy(sum, volume, row));
        assert!(mean.iter().all(|x| x.abs() < 1e-12));
        let (zero, report_zero) = refined.correction(&a, 0.).unwrap();
        assert!(zero.iter().flatten().all(|&x| x == 0.));
        assert_eq!(report_zero.iterations, 0);
    }
}
