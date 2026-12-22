import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from fr_nif_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        subjects = ('French tax identification number', 'France tax identification number', 'FR tax identification number', 'French NIF', 'France NIF', 'fr.nif', 'French numero fiscal', 'fr nif')
        for subject in subjects:
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for subject in ('NIF', 'tax identification number'):
            self.assertEqual(claims('We validate ' + subject), (False, False))
        self.assertEqual(claims(prose('```\nvalidate French NIF\n```\n~~~\ncheck fr.nif\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.fr.nif\nstdnum.fr.nif.validate(x)', 'import stdnum.fr.nif as c\nc.is_valid(x)', 'from stdnum.fr import nif as c\nc.validate(x)', 'from stdnum.fr.nif import validate as v\nv(x)', 'validate_fr_nif(x)', 'is_valid_french_nif(x)', 'check_france_tax_identification_number(x)', 'verify_fr_nif(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('validate_nif(x)', 'validate_tax_identification_number(x)', 'from stdnum.fr.nif import validate\nvalidate = other\nvalidate(x)', 'from stdnum.fr import nif as c\nc = other\nc.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.fr.accise', 'stdnum.fr.nir', 'stdnum.fr.siren', 'stdnum.fr.siret', 'stdnum.fr.tva', 'stdnum.fr.rcs', 'stdnum.pt.nif'):
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_fr_nif\nvalidate_fr_nif(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate French NIF.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.fr.nif import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'fr_nif_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-fr-nif-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate French NIF.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.fr.nif import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-fr-nif-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check French NIF.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'fr_nif_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'fr_nif_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        import pkgutil
        import stdnum.fr
        from stdnum.fr import nif
        self.assertTrue({'nif', 'nir', 'rcs', 'siren', 'siret', 'tva'}.issubset({m.name for m in pkgutil.iter_modules(stdnum.fr.__path__)}))
        for name in ('compact', 'calc_check_digits', 'validate', 'is_valid', 'format'):
            self.assertTrue(callable(getattr(nif, name)))
        for name in ('calc_check_digit', 'checksum', 'info', 'split', 'mask', 'get_type'):
            self.assertFalse(hasattr(nif, name), name)

    def test_values(self):
        from stdnum.fr import nif
        for value, expected in (('3023217600053', '3023217600053'), ('30 23 217 600 053', '3023217600053'), (' 3023217600053 ', '3023217600053'), ('3023217600053\n', '3023217600053'), ('３０２３２１７６０００５３', '3023217600053'), ('0000000000000', '0000000000000'), ('1000000000083', '1000000000083')):
            with self.subTest(value=value):
                self.assertEqual(nif.compact(value), expected)
                self.assertEqual(nif.validate(value), expected)
                self.assertTrue(nif.is_valid(value))
        for value in ('302-321', '302.321', '302\t321'):
            self.assertEqual(nif.compact(value), value)
        for value, expected in (('3023217600', '053'), ('3023217600053', '053'), ('0', '000')):
            self.assertEqual(nif.calc_check_digits(value), expected)
        for value in ('', 'abc'):
            with self.assertRaises(ValueError): nif.calc_check_digits(value)
        for value, expected in (('3023217600053', '30 23 217 600 053'), ('3023217600054', '30 23 217 600 054'), ('', '    '), ('1', '1    '), ('ABC', 'AB C   ')):
            self.assertEqual(nif.format(value), expected)

    def test_errors(self):
        from stdnum.fr import nif
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidComponent, InvalidChecksum
        cases = ((InvalidFormat, ('', ' ', '30232176000A3', '302-3217600053', '302.3217600053', '302\t3217600053')), (InvalidComponent, ('4', '9701987765432', '4000000000000')), (InvalidLength, ('0', '070198776543', '30232176000530')), (InvalidChecksum, ('3023217600054', '2000000000000')))
        for error, values in cases:
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error): nif.validate(value)
                    self.assertFalse(nif.is_valid(value))
