"""Permanent functional regression tests.

Reference implementation: Scenario SDK 0.1.3.
"""

import contextlib
import io
import unittest


class TestConversationTemplatesScenario(unittest.TestCase):
    def test_functional_matrix(self):
        with contextlib.redirect_stdout(io.StringIO()):
            from dataclasses import replace
            from itertools import combinations, product
            from pathlib import Path
            from types import ModuleType

            import sys

            from cisei_scenario_sdk.conversation_templates import (
                ProfileSummary,
                SourceAvailability,
                TemplateContext,
                TemplatePhase,
            )

            from cisei_scenario_sdk.conversation_templates_scenario import (
                build_scenario_sequence,
            )


            # Carrega a implementacao estavel sem alterar o SDK.
            module_name = "cisei_scenario_sdk._baseline_scenario"

            baseline = ModuleType(module_name)
            baseline.__package__ = "cisei_scenario_sdk"
            baseline.__file__ = str(Path(__file__).resolve().parent / "fixtures" / "conversation_templates_v013" / "baseline_scenario.py")

            sys.modules[module_name] = baseline

            exec(
                compile(
                    Path(baseline.__file__).read_text(encoding="utf-8"),
                    baseline.__file__,
                    "exec",
                ),
                baseline.__dict__,
            )


            TECHNOLOGIES = (
                "lte",
                "lorawan",
                "wisun",
                "fhss",
            )

            LANGUAGES = ("pt", "en", "es")

            PREFERENCES = (None, *TECHNOLOGIES)

            LABELS = {
                "lte": "LTE",
                "lorawan": "LoRaWAN",
                "wisun": "Wi-SUN",
                "fhss": "FHSS",
            }

            HEADINGS = {
                "pt": "Preferência tecnológica inicial:",
                "en": "Initial technology preference:",
                "es": "Preferencia tecnológica inicial:",
            }

            STATUS_TEXT = {
                "pt": {
                    "clarification": "não resolve automaticamente",
                    "compatible": "é compatível",
                    "different": "difere das tecnologias",
                },
                "en": {
                    "clarification": "does not automatically resolve",
                    "compatible": "is consistent with",
                    "different": "differs from",
                },
                "es": {
                    "clarification": "no resuelve automáticamente",
                    "compatible": "es compatible",
                    "different": "difiere de las tecnologías",
                },
            }


            def profile(name):
                return ProfileSummary(
                    profile_id=name,
                    count=10,
                )


            cases = []


            # 4 inventarios homogeneos.
            for tech in TECHNOLOGIES:
                cases.append((
                    f"single-{tech}",
                    (profile(f"{tech}_meter"),),
                    (),
                    (tech,),
                    False,
                ))


            # 6 combinacoes de duas tecnologias.
            for first, second in combinations(TECHNOLOGIES, 2):
                cases.append((
                    f"mixed-{first}-{second}",
                    (
                        profile(f"{first}_meter"),
                        profile(f"{second}_meter"),
                    ),
                    (),
                    tuple(sorted((first, second))),
                    False,
                ))


            # Inventario com todas as tecnologias.
            cases.append((
                "mixed-all",
                tuple(profile(f"{tech}_meter") for tech in TECHNOLOGIES),
                (),
                tuple(sorted(TECHNOLOGIES)),
                False,
            ))


            # Perfil desconhecido.
            cases.append((
                "unknown",
                (profile("remote_device"),),
                (),
                (),
                True,
            ))


            # Perfil com duas evidencias tecnologicas.
            cases.append((
                "ambiguous",
                (profile("lte_lorawan_meter"),),
                (),
                ("lorawan", "lte"),
                True,
            ))


            # 4 inventarios parcialmente resolvidos.
            for tech in TECHNOLOGIES:
                cases.append((
                    f"partial-{tech}",
                    (
                        profile(f"{tech}_meter"),
                        profile("remote_device"),
                    ),
                    (),
                    (tech,),
                    True,
                ))


            # 4 associacoes explicitas.
            for tech in TECHNOLOGIES:
                cases.append((
                    f"explicit-{tech}",
                    (profile("remote_device"),),
                    (("remote_device", tech),),
                    (tech,),
                    False,
                ))


            assert len(cases) == 21

            counts = {
                "total": 0,
                "unchanged": 0,
                "contextualized": 0,
                "clarification": 0,
                "compatible": 0,
                "different": 0,
                "reviews": 0,
                "empty_rejected": 0,
            }


            for language, case, preference in product(
                LANGUAGES,
                cases,
                PREFERENCES,
            ):
                name, profiles, assignments, expected_techs, unresolved = case

                original_context = TemplateContext(
                    project_name="technology-test",
                    language=language,
                    phase=TemplatePhase.SCENARIO,
                    source_availability=SourceAvailability.AVAILABLE,
                    nodes_valid=True,
                    profiles=profiles,
                    technology_assignments=assignments,
                )

                context = replace(
                    original_context,
                    preferred_technology=preference,
                )

                evidence = context.technology_evidence

                assert evidence == original_context.technology_evidence
                assert evidence.technologies == tuple(sorted(expected_techs))
                assert evidence.requires_clarification == unresolved

                original = baseline.build_scenario_sequence(original_context)
                current = build_scenario_sequence(context)

                assert current.sequence_id == original.sequence_id
                assert current.phase == original.phase
                assert current.language == original.language
                assert len(current.messages) == len(original.messages)

                if unresolved:
                    assert current.sequence_id == "scenario.clarification"
                    assert len(current.messages) == 1
                    assert current.messages[0].message_id == "scenario.clarify"
                    assert current.messages[0].requires_user_input

                else:
                    assert current.messages[0].message_id == "scenario.overview"
                    assert current.messages[-1].message_id == "scenario.review"
                    assert current.messages[-1].requires_review

                    assert current.messages[-1] == original.messages[-1]

                    counts["reviews"] += 1

                    for tech in TECHNOLOGIES:
                        technical_messages = [
                            message
                            for message in current.messages
                            if message.message_id.startswith(f"scenario.{tech}.")
                        ]

                        assert len(technical_messages) == (
                            5 if tech in expected_techs else 0
                        )

                    assert any(
                        message.message_id == "scenario.mixed.integration"
                        for message in current.messages
                    ) == (len(expected_techs) > 1)

                if preference is None:
                    assert current == original
                    counts["unchanged"] += 1

                else:
                    first = current.messages[0]
                    original_first = original.messages[0]

                    prefix = original_first.text + "\n\n"

                    assert first.text.startswith(prefix)

                    guidance = first.text[len(prefix):]

                    assert guidance.startswith(
                        f"{HEADINGS[language]} {LABELS[preference]}."
                    )

                    assert r"\n" not in guidance
                    assert guidance.count("\n") == 2

                    if unresolved:
                        status = "clarification"
                    elif preference in expected_techs:
                        status = "compatible"
                    else:
                        status = "different"

                    assert STATUS_TEXT[language][status] in guidance

                    assert replace(
                        first,
                        text=original_first.text,
                    ) == original_first

                    assert current.messages[1:] == original.messages[1:]

                    counts["contextualized"] += 1
                    counts[status] += 1

                counts["total"] += 1

                print(
                    f"OK: {language} {name} "
                    f"{preference or 'none'} "
                    f"messages={len(current.messages)}"
                )


            print()
            print("===== VALIDANDO INVENTARIOS VAZIOS =====")

            for language, preference in product(LANGUAGES, PREFERENCES):
                context = TemplateContext(
                    project_name="empty-test",
                    language=language,
                    phase=TemplatePhase.SCENARIO,
                    source_availability=SourceAvailability.AVAILABLE,
                    nodes_valid=True,
                    profiles=(),
                    preferred_technology=preference,
                )

                assert context.technology_evidence.requires_clarification

                try:
                    build_scenario_sequence(context)
                except ValueError as exc:
                    assert str(exc) == "Observed device profiles required"
                    counts["empty_rejected"] += 1
                else:
                    raise AssertionError("Inventario vazio aceito")


            assert counts == {
                "total": 315,
                "unchanged": 63,
                "contextualized": 252,
                "clarification": 72,
                "compatible": 72,
                "different": 108,
                "reviews": 225,
                "empty_rejected": 15,
            }, counts


            print()
            print("===== RESUMO FUNCIONAL SCENARIO =====")

            for key, value in counts.items():
                print(f"{key}: {value}")

            print()
            print("TEMPLATES SCENARIO: APROVADOS")


if __name__ == "__main__":
    unittest.main()
