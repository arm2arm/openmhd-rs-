// OpenMHD-RS fixtures for a separately built Athena++ v24.0 reference.
#include <cmath>
#include <stdexcept>
#include <string>

#include "../athena.hpp"
#include "../coordinates/coordinates.hpp"
#include "../eos/eos.hpp"
#include "../field/field.hpp"
#include "../hydro/hydro.hpp"
#include "../mesh/mesh.hpp"
#include "../parameter_input.hpp"

#if !MAGNETIC_FIELDS_ENABLED || !NON_BAROTROPIC_EOS
#error "The C03 reference requires adiabatic ideal MHD"
#endif

namespace {
constexpr Real kEpsilon = 0.2;

struct Sinusoid {
  Real mean;
  Real square_mean;
};

Sinusoid sine_moments(Real lower, Real upper, Real wave_number) {
  const Real a = wave_number * lower;
  const Real b = wave_number * upper;
  return {(std::cos(a) - std::cos(b)) / (b - a),
          0.5 - (std::sin(2 * b) - std::sin(2 * a)) / (4 * (b - a))};
}
}  // namespace

void MeshBlock::InitUserMeshBlockData(ParameterInput *) {
  AllocateUserOutputVariables(1);
  SetUserOutputVariableName(0, "ct_divergence");
}

void MeshBlock::ProblemGenerator(ParameterInput *pin) {
  static_assert(sizeof(Real) == 8, "The C03 reference requires binary64");
  if (std::string(COORDINATE_SYSTEM) != "cartesian") {
    throw std::invalid_argument("The C03 fixture requires Cartesian coordinates");
  }
  const auto fixture = pin->GetString("problem", "fixture");
  const bool blast = fixture == "periodic-blast-v1";
  if (!blast && fixture != "periodic-orszag-tang-v1") {
    throw std::invalid_argument("Unknown C03 reference fixture");
  }
  const Real gamma = peos->GetGamma();
  const Real pi = std::acos(-1.0);
  const Real tau = 2 * pi;
  const Real density = blast ? 1.0 : gamma * gamma / (4 * pi);
  const Real amplitude = 1.0 / std::sqrt(4 * pi);
  const Real guide = 10.0 / std::sqrt(2.0);
  auto &face = pfield->b;
  auto &conserved = phydro->u;

  for (int k = ks; k <= ke; ++k) {
    const auto sz = sine_moments(pcoord->x3f(k), pcoord->x3f(k+1), tau);
    const Real z = pcoord->x3v(k) - 0.5;
    for (int j = js; j <= je; ++j) {
      const auto sy = sine_moments(pcoord->x2f(j), pcoord->x2f(j+1), tau);
      const Real y = pcoord->x2v(j) - 0.5;
      const Real bx = blast ? guide : -amplitude * sy.mean;
      for (int i = is; i <= ie; ++i) {
        const Real x = pcoord->x1v(i) - 0.5;
        const auto sx = sine_moments(pcoord->x1f(i), pcoord->x1f(i+1), tau);
        const Real mean_sin_2x =
            sine_moments(pcoord->x1f(i), pcoord->x1f(i+1), 2 * tau).mean;
        const Real by = blast ? 0.0 : amplitude * mean_sin_2x;
        const Real bz = blast ? guide : 0.0;
        Real vx = 0.0, vy = 0.0, vz = 0.0, mean_speed_squared = 0.0;
        const Real pressure = blast
            ? (x*x + y*y + z*z < 1.0/64 ? 100.0 : 1.0)
            : gamma / (4 * pi);
        if (!blast) {
          const Real vertical = kEpsilon * sz.mean;
          const Real vertical_squared = kEpsilon * kEpsilon * sz.square_mean;
          vx = -(1 + vertical) * sy.mean;
          vy = (1 + vertical) * sx.mean;
          vz = vertical;
          mean_speed_squared =
              (1 + 2 * vertical + vertical_squared) * (sx.square_mean + sy.square_mean)
              + vertical_squared;
        }

        // These analytic face averages are independent of their normal
        // coordinate. Each cell has the same field on its two opposing faces.
        face.x1f(k,j,i) = bx;
        face.x2f(k,j,i) = by;
        face.x3f(k,j,i) = bz;
        if (i == ie) face.x1f(k,j,i+1) = bx;
        if (j == je) face.x2f(k,j+1,i) = by;
        if (k == ke) face.x3f(k+1,j,i) = bz;

        conserved(IDN,k,j,i) = density;
        conserved(IM1,k,j,i) = density * vx;
        conserved(IM2,k,j,i) = density * vy;
        conserved(IM3,k,j,i) = density * vz;
        conserved(IEN,k,j,i) = pressure / (gamma - 1)
            + 0.5 * (density * mean_speed_squared + bx*bx + by*by + bz*bz);
      }
    }
  }
}

void MeshBlock::UserWorkBeforeOutput(ParameterInput *) {
  const auto &face = pfield->b;
  for (int k = ks; k <= ke; ++k) {
    for (int j = js; j <= je; ++j) {
      for (int i = is; i <= ie; ++i) {
        user_out_var(0,k,j,i) =
            (face.x1f(k,j,i+1) - face.x1f(k,j,i)) / pcoord->dx1f(i)
            + (face.x2f(k,j+1,i) - face.x2f(k,j,i)) / pcoord->dx2f(j)
            + (face.x3f(k+1,j,i) - face.x3f(k,j,i)) / pcoord->dx3f(k);
      }
    }
  }
}
