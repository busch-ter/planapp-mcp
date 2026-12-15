"""Integration tests for conversational mesh preparation."""

import json
import unittest
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import test_poles_inventory_approval as fixtures

from test_nodes_agent_integration import (
    FakeClient,
    FakeDomainProvider,
)

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
    ScenarioAgentOpenAIError,
)

from cisei_scenario_sdk.poles_inventory_approval import (
    PolesApprovalError,
)

from cisei_scenario_sdk.poles_compiler import (
    PolesCompiler,
)


class MeshAgentIntegrationTests(unittest.TestCase):

    def setUp(self):

        fixture = fixtures.TestPolesInventoryApproval()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()

        self.fixture = fixture
        self.project = fixture.project
        self.nodes = fixture.nodes
        self.poles = fixture.poles
        self.source = fixture.source
        self.config = fixture.config
        self.confirmation = fixture.confirmation

        self.original_nodes = self.nodes.read_bytes()
        self.original_source = self.source.read_bytes()

    def proposal_action(self):

        return {
            "action": "propose_poles_inventory",
            "mapping": asdict(self.config),
            "explanation": "Mapeamento autorizado para teste.",
        }

    def question_action(self):

        return {
            "action": "ask_user",
            "question": "Qual informacao deseja complementar?",
            "fields": [],
        }

    def create_agent(self, actions=()):

        client = FakeClient(actions)

        agent = ScenarioAgentOpenAI(
            self.project,
            client=client,
            preferred_planner="mesh",
            domain_context_provider=FakeDomainProvider(),
        )

        return agent, client

    def propose(self, agent):

        return agent.chat(
            "Utilize original_poles.csv. "
            "Mapeie id para pole_id, latitude para lat, "
            "longitude para lon e height para mount_height_m. "
            "Todos os postes possuem perfil mesh_node. "
            "Arquivo UTF-8 separado por virgulas."
        )

    def assert_originals_preserved(self):

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original_nodes,
        )

        self.assertEqual(
            self.source.read_bytes(),
            self.original_source,
        )

    def test_MA01_wait_for_poles(self):

        agent, client = self.create_agent()

        self.assertEqual(agent.phase, agent.PHASE_NODES)
        self.assertTrue(agent._awaiting_poles())
        self.assertFalse(agent.scenario_state["nodes_ready"])

        self.assertEqual(
            agent.scenario_state["next_action"],
            "prepare_poles",
        )

        self.assertEqual(len(client.responses.calls), 0)

    def test_MA02_poles_context(self):

        agent, _ = self.create_agent()

        prompt = agent._system_prompt()

        self.assertIn(
            "PREPARACAO DO INVENTARIO DE POSTES",
            prompt,
        )

        self.assertIn(
            "propose_poles_inventory",
            prompt,
        )

        self.assertEqual(
            agent._application_context()["preferred_planner"],
            "mesh",
        )

    def test_MA03_proposal_without_publication(self):

        agent, client = self.create_agent([
            self.proposal_action(),
        ])

        result = self.propose(agent)

        self.assertEqual(
            result["action"],
            "propose_poles_inventory",
        )

        self.assertEqual(
            result["preview"]["row_count"],
            2,
        )

        self.assertIsNotNone(
            agent.pending_poles_inventory,
        )

        self.assertFalse(self.poles.exists())

        self.assertFalse(
            (self.project / "poles_inventory.json").exists()
        )

        self.assertEqual(len(client.responses.calls), 1)

        self.assert_originals_preserved()

    def test_MA04_explicit_approval_and_activation(self):

        agent, client = self.create_agent([
            self.proposal_action(),
        ])

        self.propose(agent)

        result = agent.chat(self.confirmation)

        self.assertEqual(result["action"], "poles_ready")

        self.assertEqual(
            agent.phase,
            agent.PHASE_SCENARIO,
        )

        self.assertTrue(result["nodes_ready"])
        self.assertTrue(result["poles_ready"])

        self.assertTrue(self.poles.is_file())

        self.assertTrue(
            (self.project / "poles_inventory.json").is_file()
        )

        rows = PolesCompiler.validate_csv(
            self.poles,
            node_ids={"access01", "terminal01"},
        )

        self.assertEqual(len(rows), 2)

        self.assertIsNone(
            agent.pending_poles_inventory,
        )

        self.assertFalse(
            (self.project / ".poles_transaction").exists()
        )

        self.assertFalse(
            (self.project / "scenario.toml").exists()
        )

        # A confirmacao nao deve consultar a LLM.
        self.assertEqual(len(client.responses.calls), 1)

        self.assert_originals_preserved()

    def test_MA05_generic_confirmation_does_not_publish(self):

        agent, client = self.create_agent([
            self.proposal_action(),
            self.question_action(),
        ])

        self.propose(agent)

        agent.chat("Sim, pode continuar.")

        self.assertFalse(self.poles.exists())

        self.assertIsNone(
            agent.pending_poles_inventory,
        )

        self.assertEqual(agent.phase, agent.PHASE_NODES)
        self.assertEqual(len(client.responses.calls), 2)

    def test_MA06_confirmation_without_proposal(self):

        agent, client = self.create_agent()

        with self.assertRaises(ScenarioAgentOpenAIError):

            agent.chat(self.confirmation)

        self.assertFalse(self.poles.exists())
        self.assertEqual(len(client.responses.calls), 0)

    def test_MA07_source_changed_after_proposal(self):

        agent, _ = self.create_agent([
            self.proposal_action(),
        ])

        self.propose(agent)

        with self.source.open(
            "a",
            encoding="utf-8",
        ) as stream:

            stream.write(
                "pole03,-25.4300,-49.3000,8\n"
            )

        with self.assertRaises(PolesApprovalError):

            agent.chat(self.confirmation)

        self.assertFalse(self.poles.exists())

        self.assertEqual(
            self.nodes.read_bytes(),
            self.original_nodes,
        )

    def test_MA08_existing_valid_poles(self):

        preview = self.fixture.prepare().preview

        self.poles.write_bytes(preview.csv_content)

        original_poles = self.poles.read_bytes()

        agent, client = self.create_agent()

        self.assertEqual(
            agent.phase,
            agent.PHASE_SCENARIO,
        )

        self.assertEqual(
            self.poles.read_bytes(),
            original_poles,
        )

        self.assertEqual(len(client.responses.calls), 0)

        self.assert_originals_preserved()

    def test_MA09_scenario_mesh_context(self):

        preview = self.fixture.prepare().preview

        self.poles.write_bytes(preview.csv_content)

        agent, _ = self.create_agent()

        prompt = agent._system_prompt()

        for value in (
            "CONTRATO TECNICO MESH",
            "max_repeaters",
            "max_candidates",
            "segment_threshold",
            "search_heuristic",
            "search_midpoint",
            "[mesh.poles]",
            "[mesh.network]",
            "parent_candidates",
            "corridor_m",
            "final_degree",
        ):

            with self.subTest(value=value):
                self.assertIn(value, prompt)

    def test_MA10_conventional_project_rejects_poles(self):

        with TemporaryDirectory() as directory:

            project = Path(directory)

            (project / "data").mkdir()

            client = FakeClient()

            agent = ScenarioAgentOpenAI(
                project,
                client=client,
                preferred_planner="cell",
                domain_context_provider=FakeDomainProvider(),
            )

            self.assertEqual(
                agent._mesh_preference_prompt(),
                "",
            )

            with self.assertRaises(ScenarioAgentOpenAIError):

                agent._decode_nodes_response(
                    json.dumps(self.proposal_action())
                )

            self.assertFalse(
                (project / "poles.csv").exists()
            )

    def test_MA11_invalid_action_fields(self):

        agent, _ = self.create_agent()

        action = self.proposal_action()

        action["approved"] = True

        with self.assertRaises(ScenarioAgentOpenAIError):

            agent._decode_nodes_response(
                json.dumps(action)
            )

        self.assertFalse(self.poles.exists())

    def test_MA12_pending_transaction_blocks_activation(self):

        from cisei_scenario_sdk.project_planner import (
            ProjectPlannerError,
        )

        preview = self.fixture.prepare().preview

        self.poles.write_bytes(preview.csv_content)

        original_poles = self.poles.read_bytes()

        journal = self.project / ".poles_transaction"
        journal.mkdir()

        client = FakeClient()

        with self.assertRaisesRegex(
            ProjectPlannerError,
            r"\.poles_transaction",
        ):

            ScenarioAgentOpenAI(
                self.project,
                client=client,
                preferred_planner="mesh",
                domain_context_provider=FakeDomainProvider(),
            )

        self.assertEqual(len(client.responses.calls), 0)

        self.assertTrue(journal.is_dir())

        self.assertEqual(
            self.poles.read_bytes(),
            original_poles,
        )

        self.assertFalse(
            (self.project / "scenario.toml").exists()
        )

        self.assert_originals_preserved()


    def test_MA13_poles_evidence_available(self):

        preview = self.fixture.prepare().preview

        self.poles.write_bytes(preview.csv_content)

        agent, client = self.create_agent()

        context = agent._application_context()

        evidence = context["project_evidence"]["poles_csv"]

        self.assertTrue(evidence["available"])
        self.assertTrue(evidence["validated"])
        self.assertTrue(evidence["read_only"])

        self.assertEqual(evidence["row_count"], 2)

        self.assertEqual(
            evidence["device_profile_counts"],
            {"mesh_node": 2},
        )

        self.assertEqual(len(client.responses.calls), 0)

    def test_MA14_required_profiles_union(self):

        preview = self.fixture.prepare().preview

        self.poles.write_bytes(preview.csv_content)

        agent, _ = self.create_agent()

        evidence = agent._poles_csv_summary()

        self.assertEqual(
            evidence["all_required_device_profiles"],
            ["mesh_node", "mesh_terminal"],
        )

        self.assertEqual(
            evidence["profiles_shared_with_nodes"],
            ["mesh_node"],
        )

        self.assertEqual(
            evidence["profiles_exclusive_to_poles"],
            [],
        )

    def test_MA15_exclusive_pole_profile(self):

        preview = self.fixture.prepare().preview

        content = preview.csv_content.decode("utf-8")

        content = content.replace(
            "mesh_node",
            "wisun_node",
            1,
        )

        self.poles.write_text(content, encoding="utf-8")

        agent, _ = self.create_agent()

        evidence = agent._poles_csv_summary()

        self.assertTrue(evidence["validated"])

        self.assertEqual(
            evidence["profiles_exclusive_to_poles"],
            ["wisun_node"],
        )

        self.assertEqual(
            evidence["all_required_device_profiles"],
            ["mesh_node", "mesh_terminal", "wisun_node"],
        )

    def test_MA16_poles_evidence_refresh(self):

        preview = self.fixture.prepare().preview

        self.poles.write_bytes(preview.csv_content)

        agent, _ = self.create_agent()

        before = agent._application_context()[
            "project_evidence"
        ]["poles_csv"]

        self.assertTrue(before["available"])

        self.poles.unlink()

        after = agent._application_context()[
            "project_evidence"
        ]["poles_csv"]

        self.assertFalse(after["available"])
        self.assertFalse(after["validated"])

    def test_MA17_evidence_preserves_artifacts(self):

        preview = self.fixture.prepare().preview

        self.poles.write_bytes(preview.csv_content)

        original_poles = self.poles.read_bytes()
        original_inode = self.poles.stat().st_ino

        agent, client = self.create_agent()

        evidence = agent._application_context()[
            "project_evidence"
        ]["poles_csv"]

        self.assertEqual(
            evidence["mount_height_m_by_profile"],
            {
                "mesh_node": {
                    "min": 7.0,
                    "max": 9.0,
                }
            },
        )

        self.assertEqual(
            self.poles.read_bytes(),
            original_poles,
        )

        self.assertEqual(
            self.poles.stat().st_ino,
            original_inode,
        )

        self.assertEqual(len(client.responses.calls), 0)

        self.assertFalse(
            (self.project / "scenario.toml").exists()
        )

        self.assert_originals_preserved()



if __name__ == "__main__":
    unittest.main()
