import unittest

import numpy as np
from divergence_attribution import endpoint_geometry, evaluate
from m2b_periodic_geometry import cartesian, generators


class DivergenceAttributionTests(unittest.TestCase):
    def test_periodic_constant_has_zero_flux_and_derivative(self):
        n = 4
        mesh = cartesian(n,generators(n,False))
        field = np.tile([.5,-.25,.125],(n**3,1))
        result,limited = evaluate(mesh,[field])
        np.testing.assert_array_equal(result,0.)
        np.testing.assert_array_equal(limited,[0])

    def test_cubic_discrete_sinusoid_and_independent_multiple_fields(self):
        n = 8
        mesh = cartesian(n,generators(n,False))
        field = np.zeros((n**3,3))
        field[:,0] = np.sin(2*np.pi*mesh["cell"][:,0])
        expected = n*np.sin(2*np.pi/n)*np.cos(2*np.pi*mesh["cell"][:,0])
        result,_ = evaluate(mesh,[field,2*field])
        np.testing.assert_allclose(result[0,:,0],expected,rtol=0,atol=4e-13)
        np.testing.assert_allclose(result[0,:,1],expected,rtol=0,atol=4e-13)
        np.testing.assert_allclose(result[1],2*result[0],rtol=0,atol=4e-13)

    def test_one_dimensional_extremum_limiter_and_periodic_flux(self):
        n = 8
        mesh = cartesian(n,generators(n,False))
        q = np.array([0.,1.,2.,8.,4.,2.,1.,0.])
        field = np.zeros((n**3,3))
        field[:,0] = np.repeat(q,n*n)
        diff = (np.roll(q,-1)-np.roll(q,1))/2
        neighbours = np.stack((np.roll(q,1),q,np.roll(q,-1)))
        cap = 2*np.minimum(neighbours.max(axis=0)-q,q-neighbours.min(axis=0))
        limited = np.sign(diff)*np.minimum(np.abs(diff),cap)
        right = (q+np.roll(q,-1))/2+(limited-np.roll(limited,-1))/4
        expected = np.repeat(n*(right-np.roll(right,1)),n*n)
        result,count = evaluate(mesh,[field])
        self.assertGreater(count[0],0)
        self.assertGreater(float(np.max(np.abs(result[0,:,1]-expected))),.1)
        np.testing.assert_allclose(result[0,:,2],expected,rtol=0,atol=3e-12)
        self.assertAlmostEqual(float(np.dot(mesh["vol"],result[0,:,2])),0.,places=13)

    def test_steady_replay_rejects_wrong_geometry_hash_in_both_charts(self):
        sites = generators(8,False)
        journal = [dict(time=0.,response=["ready","1"],input_sha256="0"*64),
                   dict(command="steady",response=["at","1"]),dict(command="finish")]
        for motion in ("fixed","comoving"):
            with self.subTest(motion=motion):
                selection = dict(n=8,mesh="regular",mean="zero",motion=motion)
                with self.assertRaisesRegex(ValueError,"original accepted native geometry hash"):
                    endpoint_geometry(sites,selection,journal)
