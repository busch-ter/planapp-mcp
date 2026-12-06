"""Testes integrados das fases NODES e SCENARIO."""

import hashlib
import json
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace

from cisei_scenario_sdk.nodes_compiler import (
    NodesCompiler,
)

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
    ScenarioAgentOpenAIError,
)

from cisei_scenario_sdk.scenario_project_evidence import (
    ScenarioProjectEvidence,
)

from cisei_scenario_sdk.nodes_agent_tools import (
    NodesAgentToolsError,
)


class FakeResponses:

    def __init__(self, actions=()):

        self.actions = list(actions)
        self.calls = []

    def create(self, **kwargs):

        self.calls.append(kwargs)

        if not self.actions:

            raise AssertionError(
                "Chamada inesperada ao modelo."
            )

        action = self.actions.pop(0)

        return SimpleNamespace(
            status="completed",
            output_text=json.dumps(
                action,
                ensure_ascii=False,
            ),
        )


class FakeClient:

    def __init__(self, actions=()):

        self.responses = FakeResponses(actions)


class FakeDomainContext:

    def to_dict(self):

        return {
            "test_context": (
                "CISEI_DOMAIN_CONTEXT_TEST"
            )
        }


class FakeDomainProvider:

    def __init__(self):

        self.calls = []

    def get_context(self, *, sections):

        self.calls.append(sections)

        return FakeDomainContext()


class NodesAgentIntegrationTests(
    unittest.TestCase
):

    def setUp(self):

        self.temporary = (
            tempfile.TemporaryDirectory()
        )

        self.addCleanup(
            self.temporary.cleanup
        )

        self.project = Path(
            self.temporary.name
        )

        self.data = (
            self.project / "data"
        )

        self.data.mkdir()

        self.source = (
            self.data / "inventario.csv"
        )

        self.source.write_text(
            "COD;LATITUDE;LONGITUDE\n"
            "001;-28.7000;-49.5000\n"
            "002;-28.8000;-49.6000\n",
            encoding="utf-8",
        )

        self.nodes = (
            self.project / "nodes.csv"
        )

        self.config = (
            self.project / "nodes_config.toml"
        )

        self.scenario = (
            self.project / "scenario.toml"
        )

    def mapping(self):

        return {
            "compiler": {
                "adapter": "generic",
                "output": "nodes.csv",
                "merge_mode": "concat",
            },
            "sources": [
                {
                    "file": "inventario.csv",
                    "encoding": "utf-8",
                    "delimiter": ";",
                    "columns": {
                        "site_id": "COD",
                        "lat": "LATITUDE",
                        "lon": "LONGITUDE",
                    },
                    "constants": {
                        "device_profile": (
                            "lorawan_meter"
                        ),
                        "kind": "leaf",
                        "mount_height_m": 7.0,
                        "connected": False,
                        "can_route": False,
                        "rank": "inf",
                    },
                }
            ],
        }

    def proposal(self):

        return {
            "action": "propose_nodes_mapping",
            "mapping": self.mapping(),
            "explanation": (
                "Mapeamento explicitamente "
                "definido para este teste."
            ),
        }

    def question(self):

        return {
            "action": "ask_user",
            "question": (
                "Qual a altura de montagem?"
            ),
            "fields": ["mount_height_m"],
        }

    def agent(
        self,
        actions=(),
        provider=None,
    ):

        client = FakeClient(actions)

        agent = ScenarioAgentOpenAI(
            self.project,
            client=client,
            domain_context_provider=provider,
        )

        return agent, client

    def canonical_nodes(self):

        self.nodes.write_text(
            "site_id,device_profile,kind,"
            "lat,lon,x,y,mount_height_m,"
            "connected,can_route,rank\n"
            "001,lorawan_meter,leaf,"
            "-28.7,-49.5,,,7.0,"
            "False,False,inf\n",
            encoding="utf-8",
        )

    def source_hash(self):

        return hashlib.sha256(
            self.source.read_bytes()
        ).hexdigest()

    def assert_no_outputs(self):

        self.assertFalse(
            self.nodes.exists()
        )

        self.assertFalse(
            self.config.exists()
        )

        self.assertFalse(
            self.scenario.exists()
        )

    def test_NI01_existing_nodes_skip_ai(self):

        self.canonical_nodes()

        original = self.nodes.read_bytes()

        agent, client = self.agent()

        self.assertEqual(
            agent.phase,
            "SCENARIO",
        )

        self.assertIsNotNone(
            agent.scenario_agent
        )

        self.assertEqual(
            len(client.responses.calls),
            0,
        )

        self.assertEqual(
            self.nodes.read_bytes(),
            original,
        )

    def test_NI02_missing_nodes_enter_nodes_phase(
        self,
    ):

        agent, client = self.agent()

        self.assertEqual(
            agent.phase,
            "NODES",
        )

        self.assertIsNone(
            agent.scenario_agent
        )

        self.assertFalse(
            agent.scenario_state["nodes_ready"]
        )

        self.assertEqual(
            len(client.responses.calls),
            0,
        )

        self.assert_no_outputs()

    def test_NI03_deterministic_compile_skip_ai(
        self,
    ):

        self.source.write_text(
            "site_id,device_profile,kind,"
            "lat,lon,x,y,mount_height_m,"
            "connected,can_route,rank\n"
            "001,lorawan_meter,leaf,"
            "-28.7,-49.5,,,7.0,"
            "False,False,inf\n",
            encoding="utf-8",
        )

        agent, client = self.agent()

        self.assertEqual(
            agent.phase,
            "SCENARIO",
        )

        self.assertTrue(
            self.nodes.is_file()
        )

        self.assertEqual(
            len(client.responses.calls),
            0,
        )

        self.assertFalse(
            self.scenario.exists()
        )

    def test_NI04_investigation_and_question(
        self,
    ):

        agent, client = self.agent([
            {
                "action": "inspect_nodes_source",
                "tool": "list_sources",
                "arguments": {},
            },
            {
                "action": "inspect_nodes_source",
                "tool": "inspect_source",
                "arguments": {
                    "filename": "inventario.csv",
                    "encoding": "utf-8",
                    "delimiter": ";",
                },
            },
            self.question(),
        ])

        result = agent.chat(
            "Analise os arquivos fornecidos."
        )

        self.assertEqual(
            result["action"],
            "ask_user",
        )

        self.assertEqual(
            result["phase"],
            "NODES",
        )

        self.assertEqual(
            len(client.responses.calls),
            3,
        )

        last_input = json.dumps(
            client.responses.calls[-1]["input"],
            ensure_ascii=False,
        )

        self.assertIn(
            "inventario.csv",
            last_input,
        )

        self.assertIn(
            "LATITUDE",
            last_input,
        )

        self.assert_no_outputs()

    def test_NI05_proposal_does_not_write_project(
        self,
    ):

        original = self.source_hash()

        agent, client = self.agent([
            self.proposal(),
        ])

        result = agent.chat(
            "Use perfil lorawan_meter, altura 7 m, "
            "leaf, connected false, can_route false "
            "e rank inf. COD identifica os sites."
        )

        self.assertEqual(
            result["action"],
            "propose_nodes_mapping",
        )

        self.assertEqual(
            result["preview"]["row_count"],
            2,
        )

        self.assertIsNotNone(
            agent.pending_nodes_mapping
        )

        self.assertEqual(
            self.source_hash(),
            original,
        )

        self.assert_no_outputs()

    def test_NI06_confirm_and_activate_scenario(
        self,
    ):

        original = self.source_hash()

        agent, client = self.agent([
            self.proposal(),
        ])

        proposal = agent.chat(
            "Use o mapeamento de teste."
        )

        self.assertEqual(
            proposal["action"],
            "propose_nodes_mapping",
        )

        result = agent.chat(
            "Confirmo o mapeamento do nodes.csv"
        )

        self.assertEqual(
            result["action"],
            "nodes_ready",
        )

        self.assertEqual(
            agent.phase,
            "SCENARIO",
        )

        self.assertIsNotNone(
            agent.scenario_agent
        )

        self.assertTrue(
            self.nodes.is_file()
        )

        self.assertTrue(
            self.config.is_file()
        )

        rows = NodesCompiler(
            self.project
        ).read_csv(self.nodes)

        self.assertEqual(
            len(rows),
            2,
        )

        self.assertEqual(
            {row["site_id"] for row in rows},
            {"001", "002"},
        )

        for row in rows:

            self.assertEqual(
                float(row["rank"]),
                float("inf"),
            )

        self.assertEqual(
            self.source_hash(),
            original,
        )

        self.assertEqual(
            len(client.responses.calls),
            1,
        )

        self.assertFalse(
            self.scenario.exists()
        )

        self.assertIsNone(
            agent.pending_nodes_mapping
        )

    def test_NI07_generic_confirmation_not_enough(
        self,
    ):

        agent, client = self.agent([
            self.proposal(),
            self.question(),
        ])

        result = agent.chat(
            "Proponha o mapeamento."
        )

        self.assertEqual(
            result["action"],
            "propose_nodes_mapping",
        )

        agent.chat("Confirmo")

        self.assert_no_outputs()

        self.assertEqual(
            agent.phase,
            "NODES",
        )

        self.assertIsNone(
            agent.pending_nodes_mapping
        )

    def test_NI08_source_change_invalidates_proposal(
        self,
    ):

        agent, client = self.agent([
            self.proposal(),
        ])

        result = agent.chat(
            "Proponha o mapeamento."
        )

        self.assertEqual(
            result["action"],
            "propose_nodes_mapping",
        )

        with self.source.open(
            "a",
            encoding="utf-8",
        ) as stream:

            stream.write(
                "003;-28.9;-49.7\n"
            )

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):

            agent.chat(
                "Confirmo o mapeamento do nodes.csv"
            )

        self.assert_no_outputs()

        self.assertIsNone(
            agent.pending_nodes_mapping
        )

    def test_NI09_invalid_mapping_rejected(
        self,
    ):

        proposal = self.proposal()

        proposal["mapping"]["sources"][0][
            "columns"
        ]["lat"] = "COLUNA_INEXISTENTE"

        agent, client = self.agent([
            proposal,
            self.question(),
        ])

        result = agent.chat(
            "Proponha o mapeamento."
        )

        self.assertEqual(
            result["action"],
            "ask_user",
        )

        self.assertIsNone(
            agent.pending_nodes_mapping
        )

        self.assertEqual(
            len(client.responses.calls),
            2,
        )

        self.assertEqual(
            agent.phase,
            "NODES",
        )

        self.assert_no_outputs()

    def test_NI10_forbid_scenario_actions_in_nodes(
        self,
    ):

        agent, client = self.agent([
            {
                "action": "update_scenario",
                "updates": {
                    "scenario": {
                        "working_crs": (
                            "EPSG:31982"
                        )
                    }
                },
            },
        ])

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):

            agent.chat(
                "Configure o cenario."
            )

        self.assert_no_outputs()

    def test_NI22_real_domain_context_in_model_request(self):

        from cisei_scenario_sdk.scenario_domain.providers.cisei_plugin import (
            CISEIPluginDomainContextProvider,
        )

        section_name = "nodes_compilation_specification"

        def extract_domain_context(message):
            decoder = json.JSONDecoder()

            for index, char in enumerate(message):

                if char != "{":
                    continue

                try:
                    context, _ = decoder.raw_decode(
                        message[index:]
                    )
                except json.JSONDecodeError:
                    continue

                if (
                    isinstance(context, dict)
                    and isinstance(
                        context.get("sections"), list
                    )
                ):
                    return context

            self.fail(
                "Objeto JSON de contexto nao encontrado "
                "na requisicao ao modelo."
            )


        provider = CISEIPluginDomainContextProvider()

        reference = (
            provider.references_path
            / "12_NODES_COMPILATION_SPECIFICATION.md"
        ).read_text(encoding="utf-8").strip()

        canonical_header = (
            "site_id,device_profile,kind,lat,lon,x,y,"
            "mount_height_m,connected,can_route,rank"
        )

        agent, client = self.agent(
            [
                self.proposal(),
                self.question(),
            ],
            provider=provider,
        )

        original_source = self.source.read_bytes()

        self.assertEqual(agent.phase, "NODES")

        result = agent.chat(
            "Planejamento LTE em 450 MHz. "
            "Use o mapeamento de teste."
        )

        self.assertEqual(
            result["action"],
            "propose_nodes_mapping",
        )

        self.assertEqual(
            len(client.responses.calls),
            1,
        )

        nodes_input = client.responses.calls[0]["input"]

        nodes_context_messages = [
            message["content"]
            for message in nodes_input
            if isinstance(message.get("content"), str)
            and message["content"].startswith(
                "DOMAIN CONTEXT"
            )
        ]

        self.assertEqual(
            len(nodes_context_messages),
            1,
        )

        nodes_context = extract_domain_context(
            nodes_context_messages[0]
        )

        sections = nodes_context["sections"]

        matching = [
            section
            for section in sections
            if section["name"] == section_name
        ]

        self.assertEqual(len(sections), 6)
        self.assertEqual(len(matching), 1)

        self.assertEqual(
            matching[0]["content"],
            reference,
        )

        self.assertIn(
            canonical_header,
            matching[0]["content"],
        )

        self.assertFalse(self.nodes.exists())
        self.assertFalse(self.config.exists())
        self.assertFalse(self.scenario.exists())

        agent.chat(
            "Confirmo o mapeamento do nodes.csv"
        )

        self.assertEqual(
            agent.phase,
            "SCENARIO",
        )

        self.assertTrue(self.nodes.is_file())
        self.assertTrue(self.config.is_file())
        self.assertFalse(self.scenario.exists())

        nodes_before = self.nodes.read_bytes()

        agent.chat(
            "Continue a configuracao tecnica."
        )

        self.assertEqual(
            len(client.responses.calls),
            2,
        )

        scenario_input = (
            client.responses.calls[-1]["input"]
        )

        scenario_context_messages = [
            message["content"]
            for message in scenario_input
            if isinstance(message.get("content"), str)
            and message["content"].startswith(
                "DOMAIN CONTEXT"
            )
        ]

        self.assertEqual(
            len(scenario_context_messages),
            1,
        )

        scenario_context = extract_domain_context(
            scenario_context_messages[0]
        )

        scenario_names = [
            section["name"]
            for section in scenario_context["sections"]
        ]

        self.assertEqual(len(scenario_names), 5)

        self.assertNotIn(
            section_name,
            scenario_names,
        )

        history = json.dumps(
            scenario_input,
            ensure_ascii=False,
        )

        self.assertIn(
            "Planejamento LTE em 450 MHz",
            history,
        )

        self.assertIn(
            "Confirmo o mapeamento do nodes.csv",
            history,
        )

        self.assertEqual(
            agent.explicit_requirements[
                "radio"
            ]["frequency_mhz"],
            450,
        )

        self.assertEqual(
            self.source.read_bytes(),
            original_source,
        )

        self.assertEqual(
            self.nodes.read_bytes(),
            nodes_before,
        )

        self.assertFalse(self.scenario.exists())


    def test_NI11_domain_context_and_history(
        self,
    ):

        provider = FakeDomainProvider()

        agent, client = self.agent(
            [
                self.proposal(),
                self.question(),
            ],
            provider=provider,
        )

        result = agent.chat(
            "Planejamento LTE em 450 MHz. "
            "Use o mapeamento de teste."
        )

        self.assertEqual(
            result["action"],
            "propose_nodes_mapping",
        )

        agent.chat(
            "Confirmo o mapeamento do nodes.csv"
        )

        agent.chat(
            "Continue a configuracao tecnica."
        )

        self.assertEqual(
            agent.phase,
            "SCENARIO",
        )

        self.assertEqual(
            len(provider.calls),
            2,
        )

        for call in client.responses.calls:

            content = json.dumps(
                call["input"],
                ensure_ascii=False,
            )

            self.assertIn(
                "CISEI_DOMAIN_CONTEXT_TEST",
                content,
            )

        last_input = json.dumps(
            client.responses.calls[-1]["input"],
            ensure_ascii=False,
        )

        self.assertIn(
            "Planejamento LTE em 450 MHz",
            last_input,
        )

        self.assertIn(
            "Confirmo o mapeamento do nodes.csv",
            last_input,
        )

        self.assertEqual(
            agent.explicit_requirements[
                "radio"
            ]["frequency_mhz"],
            450,
        )

    def test_NI12_no_raw_samples_without_permission(
        self,
    ):

        with self.assertRaises(
            NodesAgentToolsError
        ):

            ScenarioProjectEvidence.execute_nodes_tool(
                self.project,
                "sample_rows",
                {
                    "filename": "inventario.csv",
                    "columns": ["COD"],
                    "limit": 2,
                },
            )

        self.assert_no_outputs()

    def test_NI13_authorized_samples(
        self,
    ):

        result = (
            ScenarioProjectEvidence
            .execute_nodes_tool(
                self.project,
                "sample_rows",
                {
                    "filename": "inventario.csv",
                    "columns": ["COD"],
                    "limit": 2,
                    "encoding": "utf-8",
                    "delimiter": ";",
                },
                allow_raw_values=True,
            )
        )

        self.assertTrue(
            result["raw_values_allowed"]
        )

        samples = result["evidence"]["samples"]

        self.assertEqual(
            samples[0]["values"]["COD"],
            "001",
        )

        self.assert_no_outputs()

    def test_NI14_unknown_tool_rejected(
        self,
    ):

        with self.assertRaises(
            NodesAgentToolsError
        ):

            ScenarioProjectEvidence.execute_nodes_tool(
                self.project,
                "write_file",
                {},
            )

        self.assert_no_outputs()

    def test_NI15_confirmation_without_proposal(
        self,
    ):

        agent, client = self.agent()

        with self.assertRaises(
            ScenarioAgentOpenAIError
        ):

            agent.chat(
                "Confirmo o mapeamento do nodes.csv"
            )

        self.assert_no_outputs()

        self.assertEqual(
            len(client.responses.calls),
            0,
        )



    def test_NI16_automatic_mapping_recovery(self):

        original = self.source_hash()

        invalid = self.proposal()

        invalid["mapping"]["sources"][0][
            "columns"
        ]["lat"] = "COLUNA_INEXISTENTE"

        agent, client = self.agent([
            invalid,
            self.proposal(),
        ])

        result = agent.chat(
            "Use perfil lorawan_meter, altura 7 m, "
            "leaf, connected false, can_route false "
            "e rank inf. COD identifica os sites."
        )

        self.assertEqual(
            result["action"],
            "propose_nodes_mapping",
        )

        self.assertEqual(
            result["preview"]["row_count"],
            2,
        )

        self.assertEqual(
            len(client.responses.calls),
            2,
        )

        self.assertIsNotNone(
            agent.pending_nodes_mapping
        )

        self.assertEqual(
            agent.phase,
            "NODES",
        )

        self.assertEqual(
            self.source_hash(),
            original,
        )

        self.assert_no_outputs()


    def test_NI17_mapping_retry_limit(self):

        invalid = self.proposal()

        invalid["mapping"]["sources"][0][
            "columns"
        ]["lat"] = "COLUNA_INEXISTENTE"

        agent, client = self.agent([
            invalid,
            invalid,
            invalid,
            invalid,
        ])

        result = agent.chat(
            "Proponha o mapeamento."
        )

        self.assertEqual(
            result["action"],
            "ask_user",
        )

        self.assertEqual(
            len(client.responses.calls),
            4,
        )

        self.assertEqual(
            agent.MAX_NODES_MAPPING_RETRIES,
            3,
        )

        self.assertIsInstance(
            result.get("mapping_diagnostic"),
            dict,
        )

        self.assertIsNone(
            agent.pending_nodes_mapping
        )

        self.assertEqual(
            agent.phase,
            "NODES",
        )

        self.assert_no_outputs()


    def test_NI18_diagnostic_returned_to_model(self):

        invalid = self.proposal()

        invalid["mapping"]["compiler"][
            "merge_mode"
        ] = "INVALID_MERGE_MODE"

        agent, client = self.agent([
            invalid,
            self.question(),
        ])

        result = agent.chat(
            "Proponha o mapeamento."
        )

        self.assertEqual(
            result["action"],
            "ask_user",
        )

        self.assertEqual(
            len(client.responses.calls),
            2,
        )

        retry_input = json.dumps(
            client.responses.calls[1]["input"],
            ensure_ascii=False,
        )

        self.assertIn(
            "RETORNO INTERNO DO COMPILADOR",
            retry_input,
        )

        self.assertIn(
            "mapping_validation",
            retry_input,
        )

        self.assertIn(
            "contract",
            retry_input,
        )

        self.assertIn(
            "merge_mode",
            retry_input,
        )

        self.assertIsNone(
            agent.pending_nodes_mapping
        )

        self.assert_no_outputs()


    def test_NI19_evidence_preserved_between_turns(self):

        agent, client = self.agent([
            {
                "action": "inspect_nodes_source",
                "tool": "inspect_source",
                "arguments": {
                    "filename": "inventario.csv",
                    "encoding": "utf-8",
                    "delimiter": ";",
                },
            },
            self.question(),
            self.proposal(),
        ])

        first = agent.chat(
            "Investigue as fontes."
        )

        self.assertEqual(
            first["action"],
            "ask_user",
        )

        previous_evidence = json.loads(
            json.dumps(
                agent._nodes_tool_evidence,
                ensure_ascii=False,
            )
        )

        self.assertTrue(previous_evidence)

        self.assert_no_outputs()

        second = agent.chat(
            "Use perfil lorawan_meter, altura 7 m, "
            "leaf, connected false, can_route false "
            "e rank inf."
        )

        self.assertEqual(
            second["action"],
            "propose_nodes_mapping",
        )

        self.assertEqual(
            len(client.responses.calls),
            3,
        )

        for evidence in previous_evidence:

            self.assertIn(
                evidence,
                agent._nodes_tool_evidence,
            )

        last_input = json.dumps(
            client.responses.calls[-1]["input"],
            ensure_ascii=False,
        )

        self.assertIn(
            "LATITUDE",
            last_input,
        )

        self.assertIn(
            "inventario.csv",
            last_input,
        )

        self.assert_no_outputs()


    def test_NI20_recovery_requires_human_confirmation(self):

        original = self.source_hash()

        invalid = self.proposal()

        invalid["mapping"]["sources"][0][
            "columns"
        ]["lat"] = "COLUNA_INEXISTENTE"

        agent, client = self.agent([
            invalid,
            self.proposal(),
        ])

        proposal = agent.chat(
            "Use o mapeamento de teste."
        )

        self.assertEqual(
            proposal["action"],
            "propose_nodes_mapping",
        )

        self.assertEqual(
            agent.phase,
            "NODES",
        )

        self.assertIsNone(
            agent.scenario_agent
        )

        self.assertIsNotNone(
            agent.pending_nodes_mapping
        )

        self.assert_no_outputs()

        result = agent.chat(
            "Confirmo o mapeamento do nodes.csv"
        )

        self.assertEqual(
            result["action"],
            "nodes_ready",
        )

        self.assertEqual(
            agent.phase,
            "SCENARIO",
        )

        self.assertIsNotNone(
            agent.scenario_agent
        )

        self.assertIsNone(
            agent.pending_nodes_mapping
        )

        self.assertTrue(
            self.nodes.is_file()
        )

        self.assertTrue(
            self.config.is_file()
        )

        self.assertFalse(
            self.scenario.exists()
        )

        rows = NodesCompiler(
            self.project
        ).read_csv(self.nodes)

        self.assertEqual(
            len(rows),
            2,
        )

        self.assertEqual(
            {row["site_id"] for row in rows},
            {"001", "002"},
        )

        for row in rows:

            self.assertEqual(
                row["device_profile"],
                "lorawan_meter",
            )

            self.assertEqual(
                float(row["rank"]),
                float("inf"),
            )

        self.assertEqual(
            self.source_hash(),
            original,
        )

        # A confirmacao e deterministica:
        # nenhuma chamada adicional ao LLM.

        self.assertEqual(
            len(client.responses.calls),
            2,
        )


    def test_NI21_sources_preserved_after_repeated_rejections(self):

        original = self.source_hash()

        original_files = {
            str(path.relative_to(self.project)):
            hashlib.sha256(path.read_bytes()).hexdigest()
            for path in self.project.rglob("*")
            if path.is_file()
        }

        invalid = self.proposal()

        invalid["mapping"]["sources"][0][
            "columns"
        ]["lat"] = "COLUNA_INEXISTENTE"

        agent, client = self.agent([
            invalid,
            invalid,
            invalid,
            invalid,
        ])

        result = agent.chat(
            "Proponha o mapeamento."
        )

        self.assertEqual(
            result["action"],
            "ask_user",
        )

        self.assertEqual(
            len(client.responses.calls),
            4,
        )

        self.assertEqual(
            self.source_hash(),
            original,
        )

        final_files = {
            str(path.relative_to(self.project)):
            hashlib.sha256(path.read_bytes()).hexdigest()
            for path in self.project.rglob("*")
            if path.is_file()
        }

        # O arquivo de bloqueio e infraestrutura persistente.
        # Nao representa uma compilacao ou aprovacao de mapeamento.
        import hashlib as _lock_hashlib

        lock_path = (self.project) / ".nodes_transaction.lock"

        self.assertTrue(lock_path.is_file())
        self.assertFalse(lock_path.is_symlink())
        self.assertEqual(lock_path.stat().st_size, 0)

        expected_files = dict(original_files)

        expected_files[".nodes_transaction.lock"] = (
            _lock_hashlib.sha256(b"").hexdigest()
        )

        self.assertEqual(
            final_files,
            expected_files,
        )

        self.assertIsNone(
            agent.pending_nodes_mapping
        )

        self.assertIsNone(
            agent.scenario_agent
        )

        self.assertEqual(
            agent.phase,
            "NODES",
        )

        self.assert_no_outputs()


if __name__ == "__main__":

    unittest.main(verbosity=2)
