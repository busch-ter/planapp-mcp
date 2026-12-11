"""Permanent functional regression tests.

Reference implementation: Scenario SDK 0.1.3.
"""

import contextlib
import io
import unittest


class TestConversationTemplatesNodes(unittest.TestCase):
    def test_functional_matrix(self):
        with contextlib.redirect_stdout(io.StringIO()):
            from dataclasses import replace
            from pathlib import Path
            from types import ModuleType

            from cisei_scenario_sdk.conversation_templates import (
                TemplateContext,
                TemplatePhase,
                SourceAvailability,
            )

            from cisei_scenario_sdk.conversation_templates_nodes import (
                build_nodes_sequence,
            )


            # Carrega a implementacao original em memoria.
            # Nenhum arquivo instalado sera substituido.

            baseline = ModuleType(
                "cisei_scenario_sdk._baseline_nodes"
            )

            baseline.__package__ = "cisei_scenario_sdk"

            source = Path(
                str(Path(__file__).resolve().parent / "fixtures" / "conversation_templates_v013" / "baseline_nodes.py")
            ).read_text(encoding="utf-8")

            exec(
                compile(
                    source,
                    "baseline_nodes.py",
                    "exec",
                ),
                baseline.__dict__,
            )


            technologies = {
                None: None,
                "lte": "LTE",
                "lorawan": "LoRaWAN",
                "wisun": "Wi-SUN",
                "fhss": "FHSS",
            }

            languages = ("pt", "en", "es")

            expected_counts = {
                SourceAvailability.ABSENT: 5,
                SourceAvailability.AVAILABLE: 6,
                SourceAvailability.INSUFFICIENT: 7,
                SourceAvailability.UNKNOWN: 1,
            }

            expected_headings = {
                "pt": "Preferência tecnológica inicial:",
                "en": "Initial technology preference:",
                "es": "Preferencia tecnológica inicial:",
            }

            expected_roles = {
                "lte": {
                    "pt": "estações-base e dispositivos remotos",
                    "en": "base stations and remote devices",
                    "es": "estaciones base y dispositivos remotos",
                },
                "lorawan": {
                    "pt": "gateways e dispositivos finais",
                    "en": "gateways and end devices",
                    "es": "gateways y dispositivos finales",
                },
                "wisun": {
                    "pt": "gateways, roteadores e dispositivos finais",
                    "en": "gateways, routers and end devices",
                    "es": "gateways, routers y dispositivos finales",
                },
                "fhss": {
                    "pt": "concentradores e terminais",
                    "en": "concentrators and terminals",
                    "es": "concentradores y terminales",
                },
            }

            combinations = 0
            unchanged = 0
            contextualized = 0
            confirmations = 0


            for language in languages:

                for availability in SourceAvailability:

                    base_context = TemplateContext(
                        project_name="teste_contexto_nodes",
                        language=language,
                        phase=TemplatePhase.NODES,
                        source_availability=availability,
                        nodes_valid=False,
                    )

                    reference = baseline.build_nodes_sequence(
                        base_context
                    )

                    assert len(reference.messages) == (
                        expected_counts[availability]
                    )

                    for technology, label in technologies.items():

                        context = replace(
                            base_context,
                            preferred_technology=technology,
                        )

                        result = build_nodes_sequence(context)

                        # Identidade e estrutura da sequencia.

                        assert result.sequence_id == reference.sequence_id
                        assert result.phase == reference.phase
                        assert result.language == reference.language

                        assert len(result.messages) == len(
                            reference.messages
                        )

                        # A preferencia nao cria associacoes explicitas.

                        assert context.technology_assignments == ()

                        # Sem preferencia, toda a sequencia deve
                        # permanecer exatamente igual.

                        if technology is None:

                            assert result == reference

                            unchanged += 1

                        else:

                            first = result.messages[0]
                            original = reference.messages[0]

                            assert first.message_id in (
                                "nodes.inspect",
                                "nodes.inventory",
                            )

                            assert first.text.startswith(
                                original.text + "\n\n"
                            )

                            guidance = first.text[
                                len(original.text) + 2:
                            ]

                            assert guidance.startswith(
                                expected_headings[language]
                                + " "
                                + label
                                + "."
                            )

                            assert (
                                expected_roles[technology][language]
                                in guidance
                            )

                            # Verifica quebras de linha reais.
                            # Detecta barras invertidas indevidas.

                            assert "\\n" not in guidance, (
                                "Quebra de linha literal",
                                language,
                                technology,
                                availability,
                                repr(guidance),
                            )

                            assert guidance.count("\n") == 6

                            # Nenhum atributo da mensagem pode mudar,
                            # exceto o complemento textual.

                            assert replace(
                                first,
                                text=original.text,
                            ) == original

                            # Todas as mensagens seguintes devem
                            # permanecer integralmente identicas.

                            assert (
                                result.messages[1:]
                                == reference.messages[1:]
                            )

                            contextualized += 1

                        # Confirma preservacao de mensagens
                        # que exigem revisao explicita.

                        for current, previous in zip(
                            result.messages,
                            reference.messages,
                        ):

                            assert current.message_id == previous.message_id
                            assert current.title == previous.title

                            assert (
                                current.requires_user_input
                                == previous.requires_user_input
                            )

                            assert (
                                current.requires_review
                                == previous.requires_review
                            )

                            if (
                                "approve" in current.message_id
                                or "confirm" in current.message_id
                            ):

                                assert current == previous

                                confirmations += 1

                        combinations += 1

                        print(
                            "OK:",
                            language,
                            availability.value,
                            technology or "none",
                            f"messages={len(result.messages)}",
                        )


            assert combinations == 60
            assert unchanged == 12
            assert contextualized == 48

            # ABSENT, AVAILABLE e INSUFFICIENT possuem
            # mensagens de aprovacao nas sequencias originais.

            assert confirmations == 45, confirmations


            print()
            print("===== VALIDANDO TECNOLOGIAS INVALIDAS =====")

            invalid_values = (
                "",
                "unknown",
                "dts",
                "LTE",
                "5g",
                123,
            )

            invalid_checks = 0

            for value in invalid_values:

                try:

                    replace(
                        base_context,
                        preferred_technology=value,
                    )

                except (ValueError, TypeError):

                    invalid_checks += 1

                    print("Rejeitado corretamente:", repr(value))

                else:

                    raise AssertionError(
                        f"Preferencia invalida aceita: {value!r}"
                    )


            assert invalid_checks == len(invalid_values)

            print()
            print("===== RESUMO FUNCIONAL NODES =====")

            print("Combinacoes aprovadas:", combinations)
            print("Sem preferencia, identicas a 0.1.3:", unchanged)
            print("Com contextualizacao:", contextualized)
            print("Confirmacoes preservadas:", confirmations)
            print("Preferencias invalidas rejeitadas:", invalid_checks)

            print()
            print("TEMPLATES NODES: APROVADOS")


if __name__ == "__main__":
    unittest.main()
