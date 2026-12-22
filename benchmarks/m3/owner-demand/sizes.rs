//! Compile against each release build alongside the owner-publication probe.
use mhd_io::{Decoder, RowDigest};
use mhd_vector_pot::moving3::local_steps::MovingProfile3;
use moving_mesh::three_d::{DriftAssembly3, SharedFace3, ValidatedGeometry3};

// Mirror the MPI packet collector. Its outer capacity may exceed the
// contributor count, even when each individual byte vector is exact.
fn packet_headers(n: usize) -> usize {
    let assembled: Vec<Option<Result<Vec<u8>, String>>> =
        (0..n).map(|_| Some(Ok(Vec::new()))).collect();
    let packets: Result<Vec<Vec<u8>>, String> = assembled
        .into_iter()
        .map(|row| row.ok_or_else(|| String::from("missing MPI row"))?)
        .collect();
    packets.unwrap().capacity() * size_of::<Vec<u8>>()
}

fn main() {
    for width in [
        size_of::<DriftAssembly3>(),
        size_of::<MovingProfile3>(),
        size_of::<ValidatedGeometry3>(),
        size_of::<SharedFace3>(),
        size_of::<Option<[usize; 7]>>(),
        size_of::<Decoder<'_>>(),
        size_of::<(Decoder<'_>, usize)>(),
        size_of::<Vec<usize>>(),
        size_of::<usize>(),
        size_of::<RowDigest>(),
        size_of::<Option<Box<RowDigest>>>(),
        packet_headers(1),
        packet_headers(4),
        packet_headers(8),
    ] {
        print!(" {width}");
    }
    println!();
}
