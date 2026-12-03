"""Compile and list the frozen C1 example and controls on REANA."""

from m2c_smooth_build import main


if __name__ == "__main__":
    main(package="cosmology", example="cosmology-box", integration="periodic_box",
         unit_prefix="mesh::tests::", output_dir="cosmology")
