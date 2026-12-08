import unittest

from cisei_scenario_sdk.notebook_app.agent import (
    response_text as render_response,
)


class ScenarioConfirmationMessageTests(unittest.TestCase):

    def setUp(self):
        self.status = {
            "nodes_ready": True,
            "valid": True,
            "complete": True,
            "confirmed": False,
        }

        self.response = {
            "action": "confirm",
            "request": {"type": "confirmation"},
        }

    def render(self):
        return render_response(
            self.response,
            status=self.status,
        )

    def test_CM01_ready_for_confirmation(self):
        self.assertIn(
            "Cenário válido e completo.",
            self.render(),
        )

    def test_CM02_no_false_success(self):
        self.assertNotIn(
            "confirmado com sucesso",
            self.render(),
        )

    def test_CM03_confirmed_scenario(self):
        self.status["confirmed"] = True

        self.assertIn(
            "Cenário confirmado com sucesso.",
            self.render(),
        )

    def test_CM04_invalid_scenario(self):
        self.status["valid"] = False

        self.assertIn(
            "a validação não foi aprovada",
            self.render(),
        )

    def test_CM05_incomplete_scenario(self):
        self.status["complete"] = False

        self.assertIn(
            "existem parâmetros pendentes",
            self.render(),
        )

    def test_CM06_nodes_not_ready(self):
        self.status["nodes_ready"] = False

        self.assertIn(
            "Confirmação bloqueada",
            self.render(),
        )

    def test_CM07_failed_confirmation(self):
        self.response["confirmation_succeeded"] = False

        self.assertIn(
            "Cenário não confirmado.",
            self.render(),
        )

    def test_CM08_missing_status(self):
        self.status = None

        self.assertIn(
            "não foi verificado",
            self.render(),
        )


if __name__ == "__main__":
    unittest.main()
