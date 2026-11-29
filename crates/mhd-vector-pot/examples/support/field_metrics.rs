//! Periodic M2CF shared-face metric records in a single owner chart.
use mhd_io::Decoder;
use moving_mesh::three_d::{
    Domain3, Image3, Tensor3, Vec3,
    fit::SampleKey3,
    operator_mesh::{OperatorCell3, OperatorFace3, OperatorMesh3},
};
use std::error::Error;

pub struct MetricField3 {
    pub mesh: OperatorMesh3,
    pub covariance: Vec<Tensor3>,
    pub values: Vec<Vec3>,
    pub mean: Vec3,
}

pub fn read(
    r: &mut Decoder<'_>,
    n: usize,
    domain: Domain3,
) -> Result<MetricField3, Box<dyn Error + Send + Sync>> {
    let nf = r.usize()?;
    if nf > 64 * n || nf == 0 {
        return Err("face count".into());
    }
    let mean: Vec3 = r.floats()?;
    if !mean.iter().all(|x| x.is_finite()) {
        return Err("harmonic field".into());
    }
    let mut cells = Vec::with_capacity(n);
    let mut a = Vec::with_capacity(n);
    for i in 0..n {
        cells.push(OperatorCell3 {
            id: SampleKey3::from_words(0x49, i as u64, Image3::ZERO).owner,
            winding: Image3::ZERO,
            volume: r.float()?,
            centroid: r.floats()?,
        });
        a.push(r.floats()?);
    }
    let mut faces = Vec::with_capacity(nf);
    let mut cov = Vec::with_capacity(nf);
    for _ in 0..nf {
        faces.push(OperatorFace3 {
            left: r.usize()?,
            right: Some(r.usize()?),
            right_image: Image3([r.i32()?.into(), r.i32()?.into(), r.i32()?.into()]),
            area: r.float()?,
            normal: r.floats()?,
            centroid: r.floats()?,
        });
        cov.push([r.floats()?, r.floats()?, r.floats()?]);
    }
    let mesh = OperatorMesh3::from_metrics(domain, cells, faces)?;
    Ok(MetricField3 {
        mesh,
        covariance: cov,
        values: a,
        mean,
    })
}
