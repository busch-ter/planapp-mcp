
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

from cisei_scenario_sdk.notebook_app import planning_app as app


class MeshPlanningAppTests(unittest.TestCase):

    def setUp(self):
        self.scenario = Mock()

        self.patcher = patch.multiple(
            app,
            create=True,
            scenario=self.scenario,
            active={
                "planner": "mesh",
                "geo_timeout": 7200,
                "geo_pool_size": 1,
                "batch_size": 20,
            },
            _mesh_stage=None,
            solution=None,
            metrics=None,
            saved_result=None,
        )

        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_MP01_metrics_require_candidates(self):
        with self.assertRaises(RuntimeError):
            app.compute_metrics()

        self.scenario.compute_metrics.assert_not_called()

    def test_MP02_metrics_success(self):
        app._mesh_stage = "candidates_ready"

        app.compute_metrics()

        self.scenario.compute_metrics.assert_called_once()
        self.assertEqual(app._mesh_stage, "metrics_ready")

        kwargs = self.scenario.compute_metrics.call_args.kwargs

        self.assertEqual(
            kwargs["geo_base_url"],
            "http://features:8080",
        )

    def test_MP03_metrics_failure(self):
        app._mesh_stage = "candidates_ready"

        self.scenario.compute_metrics.side_effect = RuntimeError(
            "Falha simulada"
        )

        with self.assertRaises(RuntimeError):
            app.compute_metrics()

        self.assertEqual(app._mesh_stage, "candidates_ready")

    def test_MP04_solve_requires_metrics(self):
        app._mesh_stage = "candidates_ready"

        with self.assertRaises(RuntimeError):
            app.solve()

        self.scenario.solve.assert_not_called()

    def test_MP05_solve_success(self):
        app._mesh_stage = "metrics_ready"

        app.solve()

        self.scenario.solve.assert_called_once_with()
        self.assertEqual(app._mesh_stage, "solved")

    def test_MP06_solve_failure(self):
        app._mesh_stage = "metrics_ready"

        self.scenario.solve.side_effect = RuntimeError(
            "Falha simulada"
        )

        with self.assertRaises(RuntimeError):
            app.solve()

        self.assertEqual(app._mesh_stage, "metrics_ready")

    def test_MP07_save_requires_solution(self):
        app._mesh_stage = "metrics_ready"

        with self.assertRaises(RuntimeError):
            app.evaluate_and_save()

        self.scenario.remove_unused_repeaters.assert_not_called()
        self.scenario.save_result.assert_not_called()

    def test_MP08_prune_and_save(self):
        app._mesh_stage = "solved"

        app.evaluate_and_save()

        self.assertEqual(
            [call[0] for call in self.scenario.method_calls],
            ["remove_unused_repeaters", "save_result"],
        )

        self.assertEqual(app._mesh_stage, "saved")

    def test_MP09_prune_failure(self):
        app._mesh_stage = "solved"

        self.scenario.remove_unused_repeaters.side_effect = (
            RuntimeError("Falha simulada")
        )

        with self.assertRaises(RuntimeError):
            app.evaluate_and_save()

        self.assertEqual(app._mesh_stage, "solved")
        self.scenario.save_result.assert_not_called()

    def test_MP10_save_retry(self):
        app._mesh_stage = "solved"

        self.scenario.save_result.side_effect = [
            RuntimeError("Falha simulada"),
            None,
        ]

        with self.assertRaises(RuntimeError):
            app.evaluate_and_save()

        self.assertEqual(app._mesh_stage, "pruned")

        app.evaluate_and_save()

        self.scenario.remove_unused_repeaters.assert_called_once()
        self.assertEqual(self.scenario.save_result.call_count, 2)
        self.assertEqual(app._mesh_stage, "saved")

    def test_MP11_saved_network_requires_saved(self):
        app._mesh_stage = "solved"

        with self.assertRaises(RuntimeError):
            app.show_saved_network()

        self.scenario.load_result.assert_not_called()

    def test_MP12_saved_network(self):
        app._mesh_stage = "saved"

        app.show_saved_network()

        self.scenario.load_result.assert_called_once_with()
        self.scenario.show_network.assert_called_once_with()

    def test_MP13_mesh_study(self):
        app._mesh_stage = "repeaters_ready"

        app.show_mesh_study(
            1,
            attempt=1,
            kind="candidate",
        )

        self.scenario.show_mesh_study.assert_called_once_with(
            1,
            attempt=1,
            kind="candidate",
        )

    def test_MP14_mesh_study_invalid_parameters(self):
        app._mesh_stage = "repeaters_ready"

        for iteration, attempt, kind in [
            (0, 1, "candidate"),
            (1, 0, "candidate"),
            (1, 1, "invalid"),
            (True, 1, "final"),
        ]:
            with self.subTest(
                iteration=iteration,
                attempt=attempt,
                kind=kind,
            ):
                with self.assertRaises(ValueError):
                    app.show_mesh_study(
                        iteration,
                        attempt=attempt,
                        kind=kind,
                    )

        self.scenario.show_mesh_study.assert_not_called()

    def test_MP15_mesh_study_rejects_graph(self):
        app.active["planner"] = "graph"

        with self.assertRaises(RuntimeError):
            app.show_mesh_study(
                1,
                attempt=1,
                kind="candidate",
            )

        self.scenario.show_mesh_study.assert_not_called()



class MeshOpeningTests(unittest.TestCase):

    def setUp(self):
        self.root = Path("/tmp/mesh_test_project")
        self.scenario = Mock()
        self.client = Mock()
        self.client.open_project.return_value = self.scenario

        self.project = Mock()
        self.project.path = self.root

        self.client_factory = Mock(return_value=self.client)
        self.project_factory = Mock(return_value=self.project)

        self.patcher = patch.multiple(
            app,
            create=True,
            config={
                "path": self.root,
                "planner": "mesh",
                "geo_timeout": 7200,
                "geo_pool_size": 1,
                "batch_size": 20,
            },
            active=None,
            scenario=None,
            candidates=None,
            geo=None,
            client=None,
            project=None,
            WORKSPACE=self.root.parent,
            PlanningClient=self.client_factory,
            PlanningProject=self.project_factory,
            _mesh_stage=None,
        )

        self.patcher.start()
        self.addCleanup(self.patcher.stop)

        guard = patch(
            "cisei_scenario_sdk.planning_guard.planning_access",
            side_effect=lambda *a, **kw: nullcontext(),
        )

        self.guard = guard.start()
        self.addCleanup(guard.stop)

        resolver = patch(
            "cisei_scenario_sdk.project_planner.resolve_project_planner",
            return_value="mesh",
        )

        self.resolver = resolver.start()
        self.addCleanup(resolver.stop)

    def test_MP16_open_mesh_and_build_candidates(self):
        app.build_candidates()

        self.client.open_project.assert_called_once_with(
            self.project,
            planner="mesh",
        )

        self.scenario.add_repeaters.assert_called_once_with(
            geo_base_url="http://features:8080",
        )

        self.scenario.build_candidate_edges.assert_called_once_with()

        self.scenario.show_network.assert_called_once_with(
            kind="candidate",
        )

        self.assertEqual(
            [call[0] for call in self.scenario.method_calls],
            [
                "add_repeaters",
                "build_candidate_edges",
                "show_network",
            ],
        )

        self.assertEqual(app._mesh_stage, "candidates_ready")

    def test_MP17_configuration_required(self):
        app.config = None

        with self.assertRaises(RuntimeError):
            app.build_candidates()

        self.client_factory.assert_not_called()

    def test_MP18_planning_guard_failure(self):
        self.guard.side_effect = RuntimeError("Guard bloqueado")

        with self.assertRaises(RuntimeError):
            app.build_candidates()

        self.client_factory.assert_not_called()
        self.assertIsNone(app._mesh_stage)

    def test_MP19_open_project_failure(self):
        self.client.open_project.side_effect = RuntimeError(
            "Falha simulada"
        )

        with self.assertRaises(RuntimeError):
            app.build_candidates()

        self.scenario.add_repeaters.assert_not_called()
        self.assertIsNone(app._mesh_stage)

    def test_MP20_add_repeaters_failure(self):
        self.scenario.add_repeaters.side_effect = RuntimeError(
            "Falha simulada"
        )

        with self.assertRaises(RuntimeError):
            app.build_candidates()

        self.scenario.build_candidate_edges.assert_not_called()
        self.assertIsNone(app._mesh_stage)

    def test_MP21_candidate_construction_failure(self):
        self.scenario.build_candidate_edges.side_effect = (
            RuntimeError("Falha simulada")
        )

        with self.assertRaises(RuntimeError):
            app.build_candidates()

        self.scenario.show_network.assert_not_called()
        self.assertEqual(app._mesh_stage, "repeaters_ready")



    def test_MP22_mesh_parameter_forwarding(self):
        options = {
            "max_repeaters": 8,
            "max_candidates": 12,
            "segment_threshold": 3.5,
            "search_heuristic": "dual_cone",
            "search_midpoint": True,
            "parent_candidates": 4,
            "corridor_m": 2500.0,
            "final_degree": 5,
        }

        app.config["mesh_options"] = options.copy()

        app.build_candidates()

        self.scenario.add_repeaters.assert_called_once_with(
            geo_base_url="http://features:8080",
            **options,
        )

        self.assertEqual(
            app.config["mesh_options"],
            options,
        )

        self.assertEqual(
            app._mesh_stage,
            "candidates_ready",
        )

    def test_MP23_candidate_parameter_forwarding(self):
        app.config.update(
            limit_m=5000.0,
            degree=6,
            sector_aware=True,
        )

        app.build_candidates()

        self.scenario.build_candidate_edges.assert_called_once_with(
            limit_m=5000.0,
            degree=6,
            sector_aware=True,
        )

    def test_MP24_preserve_zero_and_false(self):
        app.config["mesh_options"] = {
            "max_repeaters": 0,
            "search_midpoint": False,
            "corridor_m": 0.0,
        }

        app.config["sector_aware"] = False

        app.build_candidates()

        self.scenario.add_repeaters.assert_called_once_with(
            geo_base_url="http://features:8080",
            max_repeaters=0,
            search_midpoint=False,
            corridor_m=0.0,
        )

        self.scenario.build_candidate_edges.assert_called_once_with(
            sector_aware=False,
        )

    def test_MP25_omit_unspecified_candidate_parameters(self):
        app.config.update(
            limit_m=5000.0,
            degree=None,
            sector_aware=None,
        )

        app.build_candidates()

        self.scenario.build_candidate_edges.assert_called_once_with(
            limit_m=5000.0,
        )


if __name__ == "__main__":
    unittest.main()
