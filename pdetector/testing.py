"""One regression inventory shared by CLI and fresh evidence audit."""
import unittest


def suite():
    return unittest.defaultTestLoader.loadTestsFromNames([
        'fvm_carriers_1d.test_solver','apd1dsolver.test_solver','reference.test_reference',
        'simulator.test_workflows','pdetector.test_framework','pdetector.test_round1',
        'pdetector.test_one_layer','pdetector.test_fabrication','pdetector.test_validation_r2','pdetector.test_localization','pdetector.test_launcher','pdetector.test_update'])
