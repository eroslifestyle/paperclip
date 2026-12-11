import importlib.util, urllib.error, unittest
from unittest import mock
spec = importlib.util.spec_from_file_location("ec", __file__.replace("test_etichetta_cliente_retry.py", "etichetta-cliente.py"))
ec = importlib.util.module_from_spec(spec); spec.loader.exec_module(ec)


class Retry(unittest.TestCase):
    def test_riprende_dopo_riavvio_api(self):
        ok = mock.MagicMock(); ok.__enter__.return_value.read.return_value = b'{"a":1}'
        err = urllib.error.URLError("Connection refused")
        with mock.patch.object(ec.urllib.request, "urlopen", side_effect=[err, err, err, err, ok]), \
             mock.patch.object(ec.time, "sleep") as sl:
            self.assertEqual(ec.api_get("/x"), {"a": 1})
            self.assertEqual(sl.call_count, 4)

    def test_fallisce_se_api_resta_giu(self):
        err = urllib.error.URLError("Connection refused")
        with mock.patch.object(ec.urllib.request, "urlopen", side_effect=err), mock.patch.object(ec.time, "sleep"):
            with self.assertRaises(OSError):
                ec.api_get("/x")


if __name__ == "__main__":
    unittest.main()
