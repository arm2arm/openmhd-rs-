//! Compile once against each pinned release dependency directory.
//! Check the exact spare capacities used in the publication accounting.
use mhd_io::Encoder;
use mhd_vector_pot::moving3::local_steps::MovingProfile3;
use moving_mesh::three_d::{DriftAssembly3, FaceKey3, SharedFace3, ValidatedGeometry3};

fn main() {
    // Every periodic seal row contains twenty binary64 or u64 words.
    // RowDigest clears its Encoder after the first row reaching 16 KiB.
    let mut capacity = [0; 2];
    for (i, rows) in [102, 103].into_iter().enumerate() {
        let mut block = Encoder::new();
        for _ in 0..rows * 20 {
            block.u64(0);
        }
        let bytes = block.finish();
        assert_eq!(bytes.len(), rows * 160);
        capacity[i] = bytes.capacity();
    }
    let mut planes = [0; 2];
    for (i, faces) in [537, 4061].into_iter().enumerate() {
        let mut block = Encoder::new();
        for _ in 0..faces * 7 {
            block.float(0.);
        }
        let bytes = block.finish();
        assert_eq!(bytes.len(), faces * 56);
        planes[i] = bytes.capacity();
    }
    // The control pushed one transport tuple per retained neighbour
    // before shrinking. Check the growth rule over both fixture ranges.
    let mut transport = Vec::new();
    for count in 1_usize..=4061 {
        transport.push(([0_f64; 5], [0_f64; 3]));
        assert_eq!(transport.capacity(), count.max(4).next_power_of_two());
    }
    for bytes in [
        size_of::<DriftAssembly3>(),
        size_of::<MovingProfile3>(),
        size_of::<ValidatedGeometry3>(),
        size_of::<SharedFace3>(),
        size_of::<Option<[usize; 6]>>(),
        size_of::<([f64; 3], f64)>(),
        size_of::<bool>(),
        size_of::<mhd_io::RowDigest>(),
        size_of::<Option<FaceKey3>>() + 2 * size_of::<Vec<usize>>(),
        capacity[0],
        capacity[1],
        planes[0],
        planes[1],
        size_of::<std::borrow::Cow<'_, SharedFace3>>(),
    ] {
        print!(" {bytes}");
    }
    println!();
}
