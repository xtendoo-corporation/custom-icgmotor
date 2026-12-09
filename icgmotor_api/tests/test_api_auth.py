# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo.tests import HttpCase, new_test_user, tagged

URL = "/api/icgmotor/v1/connection/test"


@tagged("post_install", "-at_install")
class TestApiAuth(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login="icgmotor_api_user")
        cls.token = cls.env["icgmotor.api.token"].create(
            {"name": "Test", "user_id": cls.user.id}
        )

    def _get(self, headers=None):
        return self.url_open(URL, headers=headers or {})

    def test_generated_token(self):
        self.assertGreaterEqual(len(self.token.token), 32)

    def test_missing_token(self):
        res = self._get()
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json()["code"], "MISSING_TOKEN")

    def test_invalid_token(self):
        res = self._get({"Authorization": "Bearer " + "x" * 43})
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json()["code"], "INVALID_TOKEN")

    def test_archived_token(self):
        self.token.active = False
        res = self._get({"Authorization": f"Bearer {self.token.token}"})
        self.assertEqual(res.status_code, 401)

    def test_ok_bearer_and_header(self):
        for headers in (
            {"Authorization": f"Bearer {self.token.token}"},
            {"X-API-Token": self.token.token},
        ):
            res = self._get(headers)
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()
            self.assertTrue(data["success"])
            self.assertEqual(data["usuario"], self.user.name)
        self.assertTrue(self.token.last_used_at)
        logs = self.env["icgmotor.api.log"].search([("token_id", "=", self.token.id)])
        self.assertEqual(len(logs), 2)
        self.assertTrue(all(logs.mapped("success")))

    def test_regenerate(self):
        old = self.token.token
        self.token.action_regenerate_token()
        self.assertNotEqual(old, self.token.token)
