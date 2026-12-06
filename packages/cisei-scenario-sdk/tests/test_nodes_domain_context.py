"""Regression tests for the NODES domain context."""

import json
import unittest

from cisei_scenario_sdk.scenario_domain.providers.cisei_plugin import (
    CISEIPluginDomainContextProvider,
)

from cisei_scenario_sdk.scenario_agent_openai import (
    ScenarioAgentOpenAI,
    DEFAULT_DOMAIN_CONTEXT_SECTIONS,
    NODES_DOMAIN_CONTEXT_SECTION,
)


SECTION = NODES_DOMAIN_CONTEXT_SECTION

CANONICAL_HEADER = (
    "site_id,device_profile,kind,lat,lon,x,y,"
    "mount_height_m,connected,can_route,rank"
)


class NodesDomainContextTests(unittest.TestCase):

    def setUp(self):

        self.provider = CISEIPluginDomainContextProvider()

        self.agent = ScenarioAgentOpenAI.__new__(
            ScenarioAgentOpenAI
        )

        self.agent.domain_context_provider = self.provider

        self.agent.domain_context_sections = (
            DEFAULT_DOMAIN_CONTEXT_SECTIONS
        )

        self.agent.phase = self.agent.PHASE_NODES

    @staticmethod
    def names(context):

        return [
            section["name"]
            for section in context["sections"]
        ]

    def test_ND01_provider_registration(self):

        validation = self.provider.validate_plugin()

        self.assertTrue(validation["valid"])

        self.assertTrue(
            self.provider.supports_section(SECTION)
        )

        self.assertIn(
            SECTION,
            self.provider.available_sections(),
        )

    def test_ND02_complete_reference(self):

        context = self.provider.get_context(
            sections=(SECTION,)
        ).to_dict()

        self.assertEqual(
            len(context["sections"]),
            1,
        )

        section = context["sections"][0]

        path = (
            self.provider.references_path
            / "12_NODES_COMPILATION_SPECIFICATION.md"
        )

        self.assertEqual(
            section["content"],
            path.read_text(encoding="utf-8").strip(),
        )

        self.assertIn(
            CANONICAL_HEADER,
            section["content"],
        )

    def test_ND03_nodes_context_selection(self):

        context = self.agent._domain_context()

        self.assertEqual(
            self.names(context),
            [
                *DEFAULT_DOMAIN_CONTEXT_SECTIONS,
                SECTION,
            ],
        )

    def test_ND04_scenario_context_preserved(self):

        self.agent.phase = self.agent.PHASE_SCENARIO

        context = self.agent._domain_context()

        self.assertEqual(
            self.names(context),
            list(DEFAULT_DOMAIN_CONTEXT_SECTIONS),
        )

        self.assertNotIn(
            SECTION,
            self.names(context),
        )

    def test_ND05_no_duplicate_reference(self):

        self.agent.domain_context_sections = (
            *DEFAULT_DOMAIN_CONTEXT_SECTIONS,
            SECTION,
        )

        context = self.agent._domain_context()

        self.assertEqual(
            self.names(context).count(SECTION),
            1,
        )

    def test_ND06_legacy_provider(self):

        provider = self.provider

        class LegacyProvider:

            def get_context(self, *, sections):

                return provider.get_context(
                    sections=sections
                )

        self.agent.domain_context_provider = (
            LegacyProvider()
        )

        context = self.agent._domain_context()

        self.assertEqual(
            self.names(context),
            list(DEFAULT_DOMAIN_CONTEXT_SECTIONS),
        )

    def test_ND07_unsupported_section(self):

        provider = self.provider

        class UnsupportedProvider:

            def supports_section(self, section):

                return False

            def get_context(self, *, sections):

                return provider.get_context(
                    sections=sections
                )

        self.agent.domain_context_provider = (
            UnsupportedProvider()
        )

        context = self.agent._domain_context()

        self.assertEqual(
            self.names(context),
            list(DEFAULT_DOMAIN_CONTEXT_SECTIONS),
        )

    def test_ND08_no_provider(self):

        self.agent.domain_context_provider = None

        self.assertEqual(
            self.agent._domain_context(),
            {},
        )

    def test_ND09_immutable_canonical_schema(self):

        prompt = self.agent._nodes_system_prompt()

        self.assertIn(
            CANONICAL_HEADER,
            prompt,
        )

        self.assertIn(
            "Nunca introduza uma coluna tech.",
            prompt,
        )

        self.assertIn("rank=inf", prompt)

        self.assertIn(
            "apos a consolidacao",
            prompt,
        )

        self.assertIn(
            "source_crs exige o mapeamento de x e y",
            prompt,
        )

    def test_ND10_domain_prompt_serialization(self):

        context = self.agent._domain_context()

        prompt = self.agent._domain_context_prompt(
            context
        )

        payload = json.dumps(
            context,
            ensure_ascii=False,
            indent=2,
        )

        self.assertIn(payload, prompt)

        self.assertIn(SECTION, prompt)

        self.assertIn(CANONICAL_HEADER, prompt)

    def test_ND11_phase_transition(self):

        nodes_context = self.agent._domain_context()

        self.assertIn(
            SECTION,
            self.names(nodes_context),
        )

        self.agent.phase = self.agent.PHASE_SCENARIO

        scenario_context = self.agent._domain_context()

        self.assertNotIn(
            SECTION,
            self.names(scenario_context),
        )

        self.assertEqual(
            self.agent.domain_context_sections,
            DEFAULT_DOMAIN_CONTEXT_SECTIONS,
        )


if __name__ == "__main__":

    unittest.main()
