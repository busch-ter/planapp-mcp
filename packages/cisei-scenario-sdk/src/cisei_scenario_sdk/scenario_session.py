# ============================================================
# PLANAPP / VIBEPLANNER — SCENARIO SESSION
# ============================================================
from __future__ import annotations

import os
import hashlib
import importlib.util
import shutil
import tempfile
import tomllib
from pathlib import Path
from typing import Any

from cisei_scenario_sdk.scenario_project import ScenarioProject, normalize_project
from cisei_scenario_sdk.nodes_compiler import CompilationReport, NodesCompiler
from cisei_scenario_sdk.scenario_builder import ScenarioBuilder, ValidationResult


class ScenarioSession:
    """Coordena a autoria do scenario.toml sobre nodes.csv já preparado.

    Não cria nem recompila nodes.csv. Não chama MCP/Planning Service
    e não executa planejamento.
    """

    def __init__(
        self,
        project: ScenarioProject | Path | str,
        *,
        builder: ScenarioBuilder | None = None,
        nodes_compiler: NodesCompiler | None = None,
        nodes_source: str | None = None,
        prepare_nodes: bool = False,
    ) -> None:
        self.project = normalize_project(project)
        if nodes_source is None:
            nodes_source = "nodes.csv"

        self._nodes_source = self._normalize_nodes_source(nodes_source)
        self.builder = builder or ScenarioBuilder()
        self.nodes_compiler = nodes_compiler or NodesCompiler(self.project.path)
        self._confirmed = False
        self._mesh_confirmation: dict[str, str] | None = None
        self._nodes_report: CompilationReport | None = None

        if prepare_nodes:
            # nodes.csv e um artefato derivado de data/.
            # As fontes em data/ permanecem intactas.
            self.nodes_compiler.compile_from_sources(
                output_path=self.nodes_path,
                overwrite=True,
            )

        if not self.nodes_path.is_file():
            raise FileNotFoundError(
                f"{self.nodes_source} ainda não existe em {self.nodes_path}. "
                "A compilacao a partir de data/ nao produziu o arquivo."
            )

        prepared_rows = NodesCompiler.read_csv(self.nodes_path)
        if self.nodes_compiler.last_report is not None:
            self._nodes_report = self.nodes_compiler.last_report
        else:
            self._nodes_report = CompilationReport(
                output_path=str(self.nodes_path),
                selected_sources=(f"{self.nodes_source} (preexistente e validado)",),
                rows_written=len(prepared_rows),
                strategy="validated_existing",
                assessments=tuple(self.nodes_compiler.analyze_sources()),
            )

        self._configure_nodes_input()

    @property
    def confirmed(self) -> bool:
        if not self._confirmed:
            return False

        pending = self.project_path / ".poles_transaction"

        if pending.exists() or pending.is_symlink():
            self._invalidate_confirmation()
            return False

        planner_missing, planner_errors = (
            self._planner_requirements()
        )

        if planner_missing or planner_errors:
            self._invalidate_confirmation()
            return False

        if (
            self._mesh_confirmation is not None
            or "mesh" in self.builder.spec
        ):
            try:
                current = self._mesh_confirmation_snapshot()
            except Exception:
                self._invalidate_confirmation()
                return False

            if current != self._mesh_confirmation:
                self._invalidate_confirmation()
                return False

        return True

    @property
    def project_path(self) -> Path:
        return Path(self.project.path)

    @property
    def scenario_path(self) -> Path:
        return Path(self.project.scenario_path)

    @staticmethod
    def _normalize_nodes_source(source: str) -> str:
        """Aceita somente um caminho CSV relativo dentro do projeto."""
        if not isinstance(source, str) or not source.strip():
            raise ValueError("nodes_source precisa ser um caminho relativo não vazio.")

        candidate = Path(source.strip())
        if candidate.is_absolute() or ".." in candidate.parts:
            raise ValueError("nodes_source deve permanecer dentro do projeto.")
        if candidate.suffix.lower() != ".csv":
            raise ValueError("nodes_source precisa apontar para um arquivo CSV.")

        return candidate.as_posix()

    @property
    def nodes_source(self) -> str:
        return self._nodes_source

    @property
    def nodes_path(self) -> Path:
        path = (self.project_path / self.nodes_source).resolve()
        root = self.project_path.resolve()
        if path == root or root not in path.parents:
            raise ValueError("O CSV precisa estar dentro do diretório do projeto.")
        return path

    @property
    def features_path(self) -> Path:
        return self.project.features_path

    @property
    def result_path(self) -> Path:
        return self.project.result_path

    @property
    def nodes_report(self) -> dict[str, Any] | None:
        return self._nodes_report.as_dict() if self._nodes_report else None

    def inspect_node_sources(self) -> list[dict[str, Any]]:
        """Inspeciona data/ sem gerar arquivos nem modificar entradas."""
        return [
            {
                "path": assessment.path,
                "recognized_columns": list(assessment.recognized_columns),
                "rows": assessment.rows,
                "usable": assessment.usable,
                "reason": assessment.reason,
            }
            for assessment in self.nodes_compiler.analyze_sources()
        ]

    def status(self) -> dict[str, Any]:
        validation = self.validate()
        return {
            "valid": validation.valid,
            "complete": validation.complete,
            "missing": list(validation.missing),
            "errors": list(validation.errors),
            "warnings": self.compatibility_warnings(),
            "confirmed": self.confirmed,
            "project": str(self.project_path),
            "scenario": str(self.scenario_path),
            "nodes_output": str(self.nodes_path),
            "nodes_ready": self.nodes_path.is_file(),
            "nodes_report": self.nodes_report,
        }

    def _planner_requirements(self):
        """Validate the selected planner against the scenario."""

        from .project_planner import resolve_project_planner
        from .mesh_config import validate_mesh_config

        missing = []
        errors = []

        try:
            planner = resolve_project_planner(
                self.project_path
            )
        except Exception as exc:
            errors.append(
                f"Project planner: {type(exc).__name__}: {exc}"
            )
            return missing, errors

        spec = self.builder.spec
        has_mesh = "mesh" in spec

        if planner == "mesh" and not has_mesh:

            # Enumerate required fields without inserting defaults
            # or modifying the actual scenario specification.
            mesh_missing, mesh_errors = validate_mesh_config(
                {"mesh": {}}
            )

            missing.extend(mesh_missing)
            errors.extend(mesh_errors)

        elif planner in {"cell", "graph"} and has_mesh:

            errors.append(
                f"Planner {planner!r} is incompatible "
                "with the [mesh] section."
            )

        return missing, errors

    def validate(self) -> ValidationResult:
        """Valida a especificação contra o CSV efetivamente configurado."""
        base = self.builder.validate()
        missing = list(base.missing)
        errors = list(base.errors)

        planner_missing, planner_errors = (
            self._planner_requirements()
        )

        missing.extend(planner_missing)
        errors.extend(planner_errors)

        if planner_missing or planner_errors:
            self._invalidate_confirmation()

        poles_pending = self.nodes_path.parent / ".poles_transaction"
        if poles_pending.exists() or poles_pending.is_symlink():
            self._invalidate_confirmation()
            errors.append(
                "Pending pole transaction requires recovery."
            )

        try:
            instances = self.builder.spec.get("instances", {})
            if not isinstance(instances, dict):
                errors.append("instances precisa ser uma tabela.")
            else:
                if instances.get("source") != self.nodes_source:
                    errors.append(
                        f"instances.source precisa ser {self.nodes_source!r}."
                    )
                if instances.get("format") != "csv":
                    errors.append("instances.format precisa ser 'csv'.")
                if instances.get("profile_column") != "device_profile":
                    errors.append(
                        "instances.profile_column precisa ser 'device_profile'."
                    )

            rows = self._read_nodes_rows()
            errors.extend(
                self._device_profile_compatibility_errors(
                    rows, self.builder.spec.get("devices", {})
                )
            )
            if "mesh" in self.builder.spec:
                try:
                    self._validate_mesh_inventory(
                        self.builder.spec,
                        rows,
                    )
                except Exception as exc:
                    errors.append(
                        f"poles.csv: {type(exc).__name__}: {exc}"
                    )

            if not missing and not errors:
                self._validate_generated_toml(
                    self.builder.generate_toml(require_confirmation=False)
                )
        except Exception as exc:
            errors.append(
                f"Não foi possível ler/validar {self.nodes_source}: "
                f"{type(exc).__name__}: {exc}"
            )

        return ValidationResult(
            valid=not list(dict.fromkeys(errors)),
            missing=list(dict.fromkeys(missing)),
            errors=list(dict.fromkeys(errors)),
        )

    def compatibility_warnings(self) -> list[str]:
        """Informa quando a validação adicional do planejador não está disponível."""
        if importlib.util.find_spec("cisei_planning_sdk") is None:
            return [
                "cisei_planning_sdk não está instalado. "
                "A validação adicional de compatibilidade com o planejador "
                "não foi executada."
            ]
        return []

    @staticmethod
    def _device_profile_compatibility_errors(
        rows: list[dict[str, str]],
        devices: Any,
    ) -> list[str]:
        """Bloqueia perfis do CSV sem definição correspondente em [devices]."""
        if not isinstance(devices, dict):
            return [
                "[compatibilidade SDK] [devices] precisa ser uma "
                "tabela de perfis para corresponder ao nodes.csv."
            ]

        missing_profiles: set[str] = set()
        rows_without_profile: list[int] = []

        for row_number, row in enumerate(rows, start=2):
            profile = str(row.get("device_profile") or "").strip()
            if not profile:
                rows_without_profile.append(row_number)
            elif profile not in devices:
                missing_profiles.add(profile)

        errors: list[str] = []
        if missing_profiles:
            errors.append(
                "[compatibilidade SDK] nodes.csv usa device_profile(s) "
                "sem definição correspondente em [devices]: "
                + ", ".join(sorted(missing_profiles))
                + ". Defina explicitamente os perfis técnicos ausentes; "
                "nenhum perfil será criado ou inferido automaticamente."
            )
        if rows_without_profile:
            errors.append(
                "[compatibilidade SDK] nodes.csv contém linhas sem "
                "device_profile: "
                + ", ".join(map(str, rows_without_profile))
                + "."
            )
        return errors

    def _read_nodes_rows(self) -> list[dict[str, str]]:
        if not self.nodes_path.is_file():
            raise FileNotFoundError(
                f"{self.nodes_source} não está disponível em {self.nodes_path}."
            )
        return NodesCompiler.read_csv(self.nodes_path)

    @property
    def poles_path(self) -> Path:
        return self.project_path / "poles.csv"

    def _validate_mesh_inventory(
        self,
        spec: dict[str, Any],
        rows: list[dict[str, str]],
    ) -> list[dict[str, Any]]:
        """Valida postes sem modificar os arquivos do projeto."""
        from .poles_compiler import PolesCompiler

        devices = spec.get("devices", {})

        if not isinstance(devices, dict):
            raise ValueError(
                "[devices] precisa ser uma tabela."
            )

        interfaces = spec.get("interfaces", {})
        metrics = spec.get("metrics", {})

        if not isinstance(interfaces, dict):
            raise ValueError("[interfaces] precisa ser uma tabela.")

        if not isinstance(metrics, dict):
            raise ValueError("[metrics] precisa ser uma tabela.")

        required_techs = set()

        for profile_id in sorted({
            row["device_profile"] for row in rows
        }):
            device = devices.get(profile_id)

            if not isinstance(device, dict):
                raise ValueError(
                    f"Perfil de no desconhecido: {profile_id}"
                )

            for interface_id in device.get("interfaces", []):
                interface = interfaces.get(interface_id)

                if not isinstance(interface, dict):
                    raise ValueError(
                        f"Interface desconhecida: {interface_id}"
                    )

                tech = interface.get("tech")

                if not isinstance(tech, str) or not tech.strip():
                    raise ValueError(
                        f"Tecnologia invalida: {interface_id}"
                    )

                required_techs.add(tech)

        missing_metrics = sorted(
            required_techs.difference(metrics)
        )

        if missing_metrics:
            raise ValueError(
                "Metricas obrigatorias para os nos originais: "
                + ", ".join(
                    f"metrics.{tech}"
                    for tech in missing_metrics
                )
            )

        return PolesCompiler.validate_csv(
            self.poles_path,
            node_ids={
                row["site_id"]
                for row in rows
            },
            device_profiles=set(devices),
        )

    def _validate_generated_toml(self, content: str) -> dict[str, Any]:
        try:
            parsed = tomllib.loads(content)
        except (tomllib.TOMLDecodeError, ValueError) as exc:
            raise ValueError(f"scenario.toml inválido: {exc}") from exc

        instances = parsed.get("instances")
        if not isinstance(instances, dict):
            raise ValueError("scenario.toml precisa conter a tabela [instances].")

        if instances.get("source") != self.nodes_source:
            raise ValueError(
                f"scenario.toml deve usar instances.source = "
                f"{self.nodes_source!r}; recebido: {instances.get('source')!r}."
            )

        if instances.get("format") != "csv":
            raise ValueError("instances.format precisa ser 'csv'.")
        if instances.get("profile_column") != "device_profile":
            raise ValueError("instances.profile_column precisa ser 'device_profile'.")

        rows = self._read_nodes_rows()
        profile_errors = self._device_profile_compatibility_errors(
            rows, parsed.get("devices", {})
        )
        if profile_errors:
            raise ValueError(
                f"scenario.toml incompatível com {self.nodes_source}: "
                + " ".join(profile_errors)
            )

        is_mesh = "mesh" in parsed

        if is_mesh:
            from .mesh_config import validate_mesh_config

            mesh_missing, mesh_errors = validate_mesh_config(
                parsed
            )

            if mesh_missing or mesh_errors:
                raise ValueError(
                    "Configuracao mesh invalida: "
                    + "; ".join(
                        [*mesh_missing, *mesh_errors]
                    )
                )

            self._validate_mesh_inventory(parsed, rows)

        # Validação local pelo SDK. O TOML e o CSV são copiados para um diretório
        # temporário, pois o loader resolve instances.source relativamente ao TOML.
        # Nenhum MCP/Planning Service é chamado e nenhum artefato do projeto é criado.
        if importlib.util.find_spec("cisei_planning_sdk") is None:
            if is_mesh:
                raise RuntimeError(
                    "A validacao mesh exige o Planning SDK "
                    "com suporte a load_poles_bundle."
                )

            import warnings
            warnings.warn(
                "scenario.toml gerado sem validação adicional do "
                "cisei_planning_sdk, pois o pacote não está instalado.",
                UserWarning,
                stacklevel=2,
            )
            return parsed

        try:
            from cisei_planning_sdk.local_io import load_scenario_bundle
        except Exception as exc:
            raise RuntimeError(
                "cisei_planning_sdk está instalado, mas a validação local "
                "não pôde ser carregada: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

        if is_mesh:
            try:
                from cisei_planning_sdk.local_io import load_poles_bundle
            except Exception as exc:
                raise RuntimeError(
                    "Planning SDK sem suporte a load_poles_bundle: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc

        with tempfile.TemporaryDirectory(prefix="scenario-local-validation-") as tmp:
            temp_root = Path(tmp)
            temp_toml = temp_root / "scenario.toml"
            temp_nodes = temp_root / self.nodes_source
            temp_nodes.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.nodes_path, temp_nodes)

            if is_mesh:
                shutil.copy2(
                    self.poles_path,
                    temp_root / "poles.csv",
                )

            temp_toml.write_text(content, encoding="utf-8")
            try:
                bundle = load_scenario_bundle(temp_toml)
            except Exception as exc:
                raise ValueError(
                    "Validação local do SDK falhou: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
            if not isinstance(bundle, dict):
                raise ValueError(
                    "load_scenario_bundle não retornou um dicionário; "
                    f"tipo recebido: {type(bundle).__name__}."
                )

            if is_mesh:
                try:
                    poles = load_poles_bundle(temp_toml)
                except Exception as exc:
                    raise ValueError(
                        "Validacao local mesh do SDK falhou: "
                        f"{type(exc).__name__}: {exc}"
                    ) from exc

                if not isinstance(poles, list) or not poles:
                    raise ValueError(
                        "load_poles_bundle nao retornou "
                        "um inventario valido de postes."
                    )

        return parsed

    @property
    def valid(self) -> bool:
        return self.validate().valid

    @property
    def complete(self) -> bool:
        return self.validate().complete

    @property
    def missing(self) -> list[str]:
        return list(self.validate().missing)

    @property
    def errors(self) -> list[str]:
        return list(self.validate().errors)

    def update(self, values: dict[str, Any]) -> ValidationResult:
        if not isinstance(values, dict):
            raise TypeError("values must be a dictionary")
        if not values:
            raise ValueError("values must not be empty")
        self._reject_conflicting_nodes_input(values)
        self.builder.update(values)
        self._configure_nodes_input()
        self._invalidate_confirmation()
        return self.validate()

    def replace(self, values: dict[str, Any]) -> ValidationResult:
        if not isinstance(values, dict):
            raise TypeError("values must be a dictionary")
        self._reject_conflicting_nodes_input(values)
        self.builder.replace(values)
        self._configure_nodes_input()
        self._invalidate_confirmation()
        return self.validate()

    def to_dict(self) -> dict[str, Any]:
        return self.builder.to_dict()

    def missing_fields(self) -> list[str]:
        return list(self.validate().missing)

    @staticmethod
    def _confirmation_file_digest(path: Path) -> str:
        if path.is_symlink() or not path.is_file():
            raise ValueError(
                f"Arquivo de confirmacao invalido: {path}"
            )

        digest = hashlib.sha256()

        with path.open("rb") as handle:
            for chunk in iter(
                lambda: handle.read(1024 * 1024), b""
            ):
                digest.update(chunk)

        return digest.hexdigest()

    def _mesh_confirmation_snapshot(self) -> dict[str, str]:
        if "mesh" not in self.builder.spec:
            raise ValueError(
                "A especificacao mesh foi removida."
            )

        content = self.builder.generate_toml(
            require_confirmation=False
        )

        return {
            "nodes.csv": self._confirmation_file_digest(
                self.project_path / self.nodes_source
            ),
            "poles.csv": self._confirmation_file_digest(
                self.poles_path
            ),
            "scenario.toml": hashlib.sha256(
                content.encode("utf-8")
            ).hexdigest(),
        }

    def _assert_mesh_confirmation(
        self,
        content: str,
    ) -> None:
        if (
            self._mesh_confirmation is None
            and "mesh" not in self.builder.spec
        ):
            return

        if not self.confirmed:
            raise RuntimeError(
                "Inventarios ou especificacao mesh alterados. "
                "Confirme novamente o cenario."
            )

        digest = hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

        if digest != self._mesh_confirmation["scenario.toml"]:
            self._invalidate_confirmation()
            raise RuntimeError(
                "TOML diferente da especificacao confirmada."
            )

    def _accept_mesh_publication(
        self,
        *,
        approval: dict[str, str],
        published: dict[str, str],
    ) -> None:
        """Preserva a aprovacao apos publicacao transacional."""

        try:
            if not self._confirmed:
                raise RuntimeError(
                    "Confirmacao mesh inexistente."
                )

            if self._mesh_confirmation != approval:
                raise RuntimeError(
                    "Confirmacao mesh divergente."
                )

            required = {
                "nodes.csv",
                "poles.csv",
                "scenario.toml",
            }

            if (
                set(approval) != required
                or set(published) != required
            ):
                raise ValueError(
                    "Conjunto de artefatos mesh invalido."
                )

            for name in ("poles.csv", "scenario.toml"):
                if published[name] != approval[name]:
                    raise RuntimeError(
                        f"Alteracao nao autorizada: {name}"
                    )

            current = self._mesh_confirmation_snapshot()

            if current != published:
                raise RuntimeError(
                    "Artefatos mesh publicados divergentes."
                )

            if (
                self._confirmation_file_digest(
                    self.scenario_path
                )
                != published["scenario.toml"]
            ):
                raise RuntimeError(
                    "TOML publicado diferente do aprovado."
                )

        except Exception:
            self._invalidate_confirmation()
            raise

        # Somente o hash dos nos pode mudar, como
        # resultado da projecao validada pelo workflow.
        self._mesh_confirmation = dict(published)

    def confirm(self) -> ValidationResult:
        poles_pending = self.nodes_path.parent / ".poles_transaction"
        if poles_pending.exists() or poles_pending.is_symlink():
            self._invalidate_confirmation()
            raise RuntimeError(
                "Pending pole transaction requires recovery."
            )

        from copy import deepcopy

        mesh_snapshot = None
        initial_inventory = None
        initial_spec = None

        if "mesh" in self.builder.spec:
            self._invalidate_confirmation()

            initial_spec = deepcopy(self.builder.spec)

            initial_inventory = {
                "nodes.csv": self._confirmation_file_digest(
                    self.project_path / self.nodes_source
                ),
                "poles.csv": self._confirmation_file_digest(
                    self.poles_path
                ),
            }

        validation = self.validate()
        if not validation.valid:
            raise ValueError(
                "Cannot confirm an invalid scenario. Errors: "
                + str(validation.errors)
            )
        if not validation.complete:
            raise ValueError(
                "Cannot confirm an incomplete scenario. Missing: "
                + str(validation.missing)
            )
        if initial_inventory is not None:
            try:
                if self.builder.spec != initial_spec:
                    raise RuntimeError(
                        "Especificacao mesh alterada durante confirmacao."
                    )

                mesh_snapshot = self._mesh_confirmation_snapshot()

                if any(
                    mesh_snapshot[name] != digest
                    for name, digest in initial_inventory.items()
                ):
                    raise RuntimeError(
                        "Inventarios mesh alterados durante confirmacao."
                    )

            except Exception:
                self._invalidate_confirmation()
                raise

        elif "mesh" in self.builder.spec:
            self._invalidate_confirmation()
            raise RuntimeError(
                "Configuracao mesh alterada durante confirmacao."
            )

        self._assert_nodes_ready()
        self._assert_scenario_references_nodes_output()
        self.builder.confirm()

        if mesh_snapshot is not None:
            try:
                result = self.validate()

                if not result.valid or not result.complete:
                    raise ValueError(
                        "Cenario mesh invalido durante confirmacao."
                    )

                if self._mesh_confirmation_snapshot() != mesh_snapshot:
                    raise RuntimeError(
                        "Inventarios ou especificacao mesh "
                        "alterados durante confirmacao."
                    )
            except Exception:
                self._invalidate_confirmation()
                raise

            self._mesh_confirmation = mesh_snapshot
            self._confirmed = True
            return result

        self._confirmed = True
        return self.validate()

    def generate_toml(self) -> str:
        if not self.confirmed:
            raise RuntimeError(
                "Scenario must be explicitly confirmed before generating TOML."
            )
        self._assert_nodes_ready()
        self._assert_scenario_references_nodes_output()
        text = self.builder.generate_toml()
        self._validate_generated_toml(text)
        self._assert_mesh_confirmation(text)
        return text

    def save(self, *, overwrite: bool = False) -> Path:
        """Salva somente scenario.toml; nunca modifica nodes.csv."""
        if not self.confirmed:
            raise RuntimeError(
                "Scenario must be explicitly confirmed before saving the project."
            )
        text = self.generate_toml()
        self._assert_mesh_confirmation(text)
        self._write_text(self.scenario_path, text, overwrite=overwrite)
        return self.scenario_path

    save_scenario = save

    def finalize(self, *, overwrite_scenario: bool = False) -> Path:
        """Persiste somente scenario.toml após validação e confirmação explícita."""
        validation = self.validate()
        if not validation.valid:
            raise ValueError(
                "Cannot finalize an invalid scenario. Errors: "
                + str(validation.errors)
            )
        if not validation.complete:
            raise ValueError(
                "Cannot finalize an incomplete scenario. Missing: "
                + str(validation.missing)
            )
        if not self.confirmed:
            raise RuntimeError(
                "Scenario must be explicitly confirmed before finalization."
            )

        self._assert_nodes_ready()
        self._assert_scenario_references_nodes_output()
        toml_text = self.builder.generate_toml()
        self._validate_generated_toml(toml_text)
        self._assert_mesh_confirmation(toml_text)
        self._write_text(
            self.scenario_path, toml_text, overwrite=overwrite_scenario
        )
        return self.scenario_path

    def _configure_nodes_input(self) -> None:
        """Liga instances ao CSV escolhido explicitamente para esta sessão."""
        instances = self.builder.spec.get("instances")
        if not isinstance(instances, dict):
            raise ValueError("instances precisa ser uma tabela.")

        expected = {
            "source": self.nodes_source,
            "format": "csv",
            "profile_column": "device_profile",
        }
        for key, value in expected.items():
            current = instances.get(key)
            if current is not None and current != value:
                raise ValueError(
                    f"instances.{key} precisa ser {value!r}; "
                    "a sessão não permite alterar a origem dos nós."
                )

        self.builder.update({"instances": expected})

    def _reject_conflicting_nodes_input(self, values: dict[str, Any]) -> None:
        incoming = values.get("instances")
        if incoming is None:
            return
        if not isinstance(incoming, dict):
            raise ValueError("instances precisa ser uma tabela.")

        expected = {
            "source": self.nodes_source,
            "format": "csv",
            "profile_column": "device_profile",
        }
        for key, value in expected.items():
            if key in incoming and incoming[key] is not None:
                if incoming[key] != value:
                    raise ValueError(
                        f"A especificação não pode alterar instances.{key}; "
                        f"o valor esperado é {value!r}."
                    )

    def _assert_nodes_ready(self) -> None:
        if not self.nodes_path.is_file():
            raise FileNotFoundError(
                f"{self.nodes_source} não está disponível em {self.nodes_path}. "
                "Prepare os nós antes de iniciar a conversa com o LLM."
            )
        NodesCompiler.read_csv(self.nodes_path)

    def _assert_scenario_references_nodes_output(self) -> None:
        instances = self.builder.spec.get("instances", {})
        source = instances.get("source") if isinstance(instances, dict) else None

        if source != self.nodes_source:
            raise ValueError(
                f"scenario.toml precisa referenciar o CSV configurado: "
                f"instances.source = {self.nodes_source!r}; recebido {source!r}."
            )

        resolved = (self.project_path / source).resolve()
        if resolved != self.nodes_path.resolve():
            raise ValueError(
                "instances.source não corresponde ao arquivo de nós configurado."
            )

    def _invalidate_confirmation(self) -> None:
        if self._mesh_confirmation is not None or "mesh" in self.builder.spec:
            self.builder.confirmed = False

        self._confirmed = False
        self._mesh_confirmation = None
        self._nodes_report = None

    @staticmethod
    def _write_text(
        destination: Path,
        content: str,
        *,
        overwrite: bool,
        encoding: str = "utf-8",
    ) -> None:
        destination = Path(destination)
        if destination.exists() and not overwrite:
            raise FileExistsError(
                f"O arquivo já existe: {destination}. Para substituí-lo, "
                "informe overwrite=True."
            )

        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".tmp")
        try:
            with temporary.open("w", encoding=encoding, newline="") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            if destination.exists() and not overwrite:
                raise FileExistsError(
                    f"O arquivo já existe: {destination}. Para substituí-lo, "
                    "informe overwrite=True."
                )
            temporary.replace(destination)
        finally:
            if temporary.exists():
                temporary.unlink()

    def __repr__(self) -> str:
        validation = self.validate()
        return (
            "ScenarioSession("
            f"project={self.project.name!r}, "
            f"valid={validation.valid}, "
            f"complete={validation.complete}, "
            f"confirmed={self.confirmed}"
            ")"
        )