"""Exact substitutions for C2. These checks do not advance the spatial solver."""

from fractions import Fraction as F
import unittest


ROOTS = (F(1, 2), F(3, 4), F(1), F(5, 4))
RHO = F(7, 5)
PC = F(3, 10)
V = (F(-2, 5), F(1, 6), F(3, 2))
FIELD = (F(4, 7), F(-1, 5), F(5, 6))
ZERO = (F(0),)*3
GAMMA = F(5, 3)


def scale(s, v):
    return tuple(s*x for x in v)


def dot(u, v):
    return sum(x*y for x, y in zip(u, v))


def newtonian(rho, velocity, pressure, field, normal):
    """Ordinary fixed-face ideal MHD flux in a coordinate direction."""
    vn, bn = velocity[normal], field[normal]
    total = pressure + dot(field, field)/2
    energy = pressure/(GAMMA-1) + (rho*dot(velocity, velocity)+dot(field, field))/2
    mass = rho*vn
    momentum = tuple(mass*v + total*(j == normal) - bn*b
                     for j, (v, b) in enumerate(zip(velocity, field)))
    power = (energy+total)*vn - bn*dot(velocity, field)
    induction = tuple(b*vn - v*bn for b, v in zip(field, velocity))
    return mass, momentum, power, induction


def transformed(root, bc, normal):
    """Invoke the ordinary flux using stars, transform the clock and field back."""
    a = root**2
    m, p, e, b = newtonian(RHO, scale(a, V), a*a*PC, scale(root, bc), normal)
    return m/a**2, scale(1/a**2, p), e/a**2, scale(1/(root*a**2), b)


def cosmic(a, bc, normal):
    """Independent cosmic-time flux using the pressure and variables in §2.2."""
    magnetic = dot(bc, bc)/(2*a)
    ec = PC/(GAMMA-1) + RHO*dot(V, V)/2 + magnetic
    pi = PC+magnetic
    vi, bi = V[normal], bc[normal]
    return (RHO*vi/a,
            tuple(RHO*vi*v - bi*b/a + (j == normal)*pi
                  for j, (v, b) in enumerate(zip(V, bc))),
            a*(ec+pi)*vi - dot(V, bc)*bi,
            tuple((vi*b-bi*v)/a for b, v in zip(bc, V)))


class Conventions(unittest.TestCase):
    def test_fluxes(self):
        for root in ROOTS:
            for bc in (ZERO, FIELD):
                for i in range(3):
                    self.assertEqual(transformed(root, bc, i), cosmic(root**2, bc, i))

    def test_unit_scale(self):
        for i in range(3):
            self.assertEqual(transformed(F(1), FIELD, i), newtonian(RHO, V, PC, FIELD, i))
            full = PC+dot(FIELD, FIELD)
            stress = RHO*V[i]**2 + full - FIELD[i]**2
            self.assertEqual(stress-cosmic(F(1), FIELD, i)[1][i], dot(FIELD, FIELD)/2)

    def test_flux_factors(self):
        # With zero field the different isotropic pressures cannot affect the comparison.
        a = F(1, 4)
        _, p, e, _ = transformed(F(1, 2), ZERO, 0)
        ec = PC/(GAMMA-1) + RHO*dot(V, V)/2
        printed_p = (RHO*V[0]**2+PC)/a
        printed_e = (ec+PC)*V[0]/a
        self.assertEqual(printed_p/p[0], 4)
        self.assertEqual(printed_e/e, 16)
        # Isolate tension power by subtracting the enthalpy flux in each convention.
        _, _, flux, _ = transformed(F(1, 2), FIELD, 0)
        mb = dot(FIELD, FIELD)/(2*a)
        tension = flux-a*(ec+PC+2*mb)*V[0]
        self.assertEqual(tension, -FIELD[0]*dot(V, FIELD))
        self.assertNotEqual(tension/a, tension)

    def test_homogeneous(self):
        q = V
        for root in ROOTS:
            a = root**2
            pressure = PC/a**5
            v = scale(1/a, q)
            density = RHO/a**3
            # Cube the entropy proxy to avoid fractional powers.
            self.assertEqual(pressure**3/density**5, PC**3/RHO**5)
            ec = a**3*pressure/(GAMMA-1) + RHO*dot(v, v)/2 + dot(FIELD, FIELD)/(2*a)
            material = PC/(GAMMA-1)+RHO*dot(q, q)/2
            self.assertEqual(a**2*ec-material, a*dot(FIELD, FIELD)/2)
        a, b = F(1, 4), F(5, 16)
        def scaled_energy(epoch):
            v = scale(1/epoch, q)
            ec = PC/(epoch**2*(GAMMA-1)) + RHO*dot(v, v)/2
            return epoch**2*(ec+dot(FIELD, FIELD)/(2*epoch))

        work = scaled_energy(b)-scaled_energy(a)
        self.assertEqual(work, (dot(FIELD, FIELD)/2)*(b-a))
        # ln(b/a) > 1-a/b for b>a>0. The lower bound alone excludes equality.
        self.assertGreater((1-a/b)*dot(FIELD, FIELD)/2, work)
        self.assertEqual(2-3*(GAMMA-1), 0)

    def test_gauge(self):
        # Independent nonzero entries of the scalar gradient and the two
        # product-rule terms of grad(u_g dot A_c) in each direction.
        u = (F(1, 4), F(3, 8), F(5, 9))
        potential = (F(-3, 7), F(1, 8), F(4, 9))
        for root in ROOTS:
            a = root**2
            q, b = scale(a, V), scale(root, FIELD)
            for i in range(3):
                j, k = (i+1) % 3, (i+2) % 3
                du, da = scale(i+1, FIELD), scale(3-i, V)
                grad = dot(du, potential)+dot(u, da)
                source = (V[j]*FIELD[k]-V[k]*FIELD[j]+V[i]-grad)/a
                star_grad = dot(scale(a, du), scale(root, potential))
                star_grad += dot(scale(a, u), scale(root, da))
                star = q[j]*b[k]-q[k]*b[j]+root**3*V[i]-star_grad
                self.assertEqual(star, root*a**2*source)


if __name__ == "__main__":
    unittest.main()
