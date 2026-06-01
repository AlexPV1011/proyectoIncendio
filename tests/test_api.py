"""
tests/test_api.py — Tests de integración de los endpoints REST.
"""

import json
import pytest
from django.test import TestCase, Client
from simulation.models import Simulation


class TestSimulationAPI(TestCase):
    def setUp(self):
        self.client = Client()

    def _create_sim(self, size=30, p=0.05, f=0.001):
        return self.client.post(
            '/api/simulations/',
            data=json.dumps({'size': size, 'p': p, 'f': f}),
            content_type='application/json',
        )

    # ------------------------------------------------------------------
    # POST /api/simulations/
    # ------------------------------------------------------------------

    def test_create_simulation_returns_201(self):
        r = self._create_sim()
        self.assertEqual(r.status_code, 201)

    def test_create_simulation_returns_uuid(self):
        r = self._create_sim()
        data = r.json()
        self.assertIn('id', data)

    def test_create_simulation_returns_grid(self):
        r = self._create_sim(size=20)
        data = r.json()
        self.assertIn('grid', data)
        self.assertEqual(len(data['grid']), 20)
        self.assertEqual(len(data['grid'][0]), 20)

    def test_create_simulation_invalid_size(self):
        r = self.client.post(
            '/api/simulations/',
            data=json.dumps({'size': 10, 'p': 0.05, 'f': 0.001}),
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 400)

    def test_create_simulation_size_too_large(self):
        r = self.client.post(
            '/api/simulations/',
            data=json.dumps({'size': 201, 'p': 0.05, 'f': 0.001}),
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 400)

    def test_create_simulation_returns_stats(self):
        r = self._create_sim()
        data = r.json()
        for field in ('steps_executed', 'tree_density', 'fire_count', 'fire_histogram', 'p', 'f'):
            self.assertIn(field, data)

    # ------------------------------------------------------------------
    # GET /api/simulations/{id}/
    # ------------------------------------------------------------------

    def test_get_simulation(self):
        create_r = self._create_sim()
        sim_id = create_r.json()['id']
        r = self.client.get(f'/api/simulations/{sim_id}/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['id'], sim_id)

    def test_get_simulation_not_found(self):
        r = self.client.get('/api/simulations/00000000-0000-0000-0000-000000000000/')
        self.assertEqual(r.status_code, 404)

    # ------------------------------------------------------------------
    # POST /api/simulations/{id}/step/
    # ------------------------------------------------------------------

    def test_step_advances_counter(self):
        sim_id = self._create_sim().json()['id']
        r = self.client.post(
            f'/api/simulations/{sim_id}/step/',
            data=json.dumps({'steps': 3}),
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['steps_executed'], 3)

    def test_step_default_is_one(self):
        sim_id = self._create_sim().json()['id']
        r = self.client.post(
            f'/api/simulations/{sim_id}/step/',
            data=json.dumps({}),
            content_type='application/json',
        )
        self.assertEqual(r.json()['steps_executed'], 1)

    # ------------------------------------------------------------------
    # PATCH /api/simulations/{id}/
    # ------------------------------------------------------------------

    def test_patch_p(self):
        sim_id = self._create_sim(p=0.05).json()['id']
        r = self.client.patch(
            f'/api/simulations/{sim_id}/',
            data=json.dumps({'p': 0.1}),
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(r.json()['p'], 0.1)

    def test_patch_preserves_f(self):
        sim_id = self._create_sim(f=0.002).json()['id']
        r = self.client.patch(
            f'/api/simulations/{sim_id}/',
            data=json.dumps({'p': 0.08}),
            content_type='application/json',
        )
        self.assertAlmostEqual(r.json()['f'], 0.002)

    # ------------------------------------------------------------------
    # DELETE /api/simulations/{id}/
    # ------------------------------------------------------------------

    def test_delete_simulation(self):
        sim_id = self._create_sim().json()['id']
        r = self.client.delete(f'/api/simulations/{sim_id}/')
        self.assertEqual(r.status_code, 204)
        # Ya no debe existir
        r2 = self.client.get(f'/api/simulations/{sim_id}/')
        self.assertEqual(r2.status_code, 404)
