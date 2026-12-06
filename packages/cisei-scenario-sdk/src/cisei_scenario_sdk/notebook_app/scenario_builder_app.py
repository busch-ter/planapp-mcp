"""Interface integrada do ScenarioBuilder, extraída do notebook original."""

def launch():
    from pathlib import Path
    from cisei_scenario_sdk.notebook_app import ScenarioBuilderApp


    import ipywidgets as widgets
    from IPython.display import display, clear_output

    WORKSPACE = Path("/home/jovyan/work/cisei_workspace")
    PROJECTS_DIR = WORKSPACE / "projects"
    PROJECT_NAME = None
    app = None
    mode = widgets.RadioButtons(options=[("Projeto existente", "existing"), ("Novo projeto", "new")], description="Modo:")
    projects = widgets.Dropdown(description="Projeto:", layout=widgets.Layout(width="95%"))
    new_name = widgets.Text(description="Nome:", placeholder="Nome do novo projeto", layout=widgets.Layout(width="95%"))
    refresh = widgets.Button(description="Atualizar lista")
    open_project = widgets.Button(description="Abrir projeto", button_style="success")
    status = widgets.Output()
    app_output = widgets.Output()

    import html

    browser_signal = widgets.HTML(
        layout=widgets.Layout(display="none")
    )

    def sync_project_browser(name=None):
        if name:
            root = PROJECTS_DIR.resolve()
            target = root / name

            if (
                target.is_symlink()
                or not target.is_dir()
                or target.resolve().parent != root
            ):
                return

        project = html.escape(name or "", quote=True)

        browser_signal.value = (
            '<span data-cisei-project="'
            + project
            + '"></span>'
        )

    def on_project_selected(_=None):
        if PROJECT_NAME is not None:
            sync_project_browser(PROJECT_NAME)
        elif mode.value == "existing":
            sync_project_browser(projects.value)
        else:
            sync_project_browser()

    display(browser_signal)
    sync_project_browser()


    def refresh_projects(_=None):
        previous = projects.value
        names = sorted(p.name for p in PROJECTS_DIR.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")) if PROJECTS_DIR.is_dir() else []
        projects.options = [("Selecione um projeto", None)] + [(name, name) for name in names]
        projects.value = previous if previous in names else None

    def update_mode(_=None):
        projects.layout.display = "" if mode.value == "existing" else "none"
        refresh.layout.display = "" if mode.value == "existing" else "none"
        new_name.layout.display = "" if mode.value == "new" else "none"

    def activate_project(_):
        nonlocal PROJECT_NAME, app
        if app is not None:
            return
        with status:
            clear_output()
            try:
                name = projects.value if mode.value == "existing" else new_name.value.strip()
                if not name or name in (".", "..") or name.startswith(".") or "/" in name or "\\" in name or any(ord(c) < 32 for c in name):
                    raise ValueError("Selecione ou informe um nome de projeto válido.")
                root = PROJECTS_DIR.resolve()
                target = root / name
                if target.is_symlink() or target.resolve().parent != root:
                    raise ValueError("Caminho de projeto inválido.")
                if mode.value == "new":
                    root.mkdir(parents=True, exist_ok=True)
                    target.mkdir(exist_ok=False)
                elif not target.is_dir():
                    raise ValueError("Projeto inexistente. Atualize a lista.")
                from cisei_scenario_sdk.nodes_transaction import (
                    recover_nodes_transaction,
                )

                from cisei_scenario_sdk.scenario_transaction import (
                    recover_scenario_transaction,
                )

                recovery_root = PROJECTS_DIR / name

                if recovery_root.is_symlink() or not recovery_root.is_dir():
                    raise ValueError("Diretorio de projeto invalido.")

                recover_nodes_transaction(recovery_root)

                if recover_scenario_transaction(recovery_root):
                    print("Transacao de cenario recuperada com sucesso.")

                candidate = ScenarioBuilderApp(
                    name,
                    workspace=WORKSPACE,
                    code_root=Path.home() / "work" / "planapp-mcp",
                    sdk_base_url="http://cisei-planning-stack-network-service-1:8080",
                    on_project_files_changed=update_planning,
                )
                with app_output:
                    clear_output()
                    candidate.render()
                PROJECT_NAME = name
                app = candidate
                sync_project_browser(PROJECT_NAME)
                for control in (mode, projects, new_name, refresh, open_project):
                    control.disabled = True
                print(f"Projeto ativo: {target}")
                update_planning()
            except Exception as exc:
                print(f"Não foi possível abrir o projeto: {exc}")
                refresh_projects()


    import csv, tomllib, os, json, uuid, time
    from IPython.display import Markdown

    planning_button = widgets.Button(
        description="ACESSAR PLANEJADOR",
        button_style="success",
        disabled=True,
        layout=widgets.Layout(width="240px"),
    )
    check_button = widgets.Button(description="Verificar arquivos")
    planning_status = widgets.HTML()
    planning_output = widgets.Output()

    def planning_target():
        name = PROJECT_NAME if app is not None else (projects.value if mode.value == "existing" else None)
        if not name:
            raise ValueError("Selecione um projeto existente.")
        if PROJECTS_DIR.is_symlink():
            raise ValueError("Diretório de projetos inválido.")

        root = PROJECTS_DIR.resolve()
        target = root / name

        if target.is_symlink():
            raise ValueError("Projeto não autorizado.")

        p = target.resolve()

        if p.parent != root or not p.is_dir():
            raise ValueError("Projeto inválido.")

        return p

    def _validate_planning_files_structure(p):
        with (p / "scenario.toml").open("rb") as f:
            spec = tomllib.load(f)
        if not spec.get("scenario", {}).get("working_crs"):
            raise ValueError("working_crs ausente.")
        instances = spec.get("instances", {})
        source = instances.get("source")
        column = instances.get("profile_column")
        if not isinstance(source, str) or not source or not isinstance(column, str) or not column:
            raise ValueError("instances.source ou profile_column ausente.")
        if instances.get("format") != "csv":
            raise ValueError("instances.format deve ser csv.")
        devices = spec.get("devices", {})
        interfaces = spec.get("interfaces", {})
        antennas = spec.get("antennas", {})
        metrics = spec.get("metrics", {})
        if not all(isinstance(x, dict) and x for x in (devices, interfaces, antennas, metrics)):
            raise ValueError("Seções de dispositivos, interfaces, antenas ou métricas ausentes.")
        for key, device in devices.items():
            refs = device.get("interfaces", [])
            if not isinstance(refs, list) or not refs or any(ref not in interfaces for ref in refs):
                raise ValueError(f"Interfaces inválidas no dispositivo {key}.")
        for key, interface in interfaces.items():
            if interface.get("antenna_id") not in antennas or interface.get("tech") not in metrics:
                raise ValueError(f"Antena ou métrica inválida na interface {key}.")
        def check_csv(path, profile_column, check_profiles):
            path = path.resolve()
            if not path.is_relative_to(p) or not path.is_file():
                raise ValueError(f"Arquivo ausente ou inválido: {path.name}.")
            with path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                if not {"site_id", profile_column} <= set(reader.fieldnames or []):
                    raise ValueError(f"Colunas obrigatórias ausentes em {path.name}.")
                ids = set()
                for row in reader:
                    sid = (row.get("site_id") or "").strip()
                    profile = (row.get(profile_column) or "").strip()
                    if not sid or sid in ids or not profile or (check_profiles and profile not in devices):
                        raise ValueError(f"Registro ou perfil inválido em {path.name}: {sid} / {profile}.")
                    ids.add(sid)
                if not ids:
                    raise ValueError(f"{path.name} vazio.")
        src = (p / source).resolve()
        check_csv(p / "nodes.csv", "device_profile", src == (p / "nodes.csv").resolve())
        if src != (p / "nodes.csv").resolve() or column != "device_profile":
            check_csv(src, column, True)
        return p

    def require_resolved_coordinates(project_path):
        """Reject inventories not ready for the planning engine."""

        import csv
        import tomllib
        from pathlib import Path

        from cisei_scenario_sdk.nodes_coordinates import (
            resolve_coordinates,
        )

        root = Path(project_path)

        if root.is_symlink() or not root.is_dir():
            raise ValueError("Diretorio de projeto invalido.")

        scenario_path = root / "scenario.toml"

        if scenario_path.is_symlink():
            raise ValueError("scenario.toml invalido.")

        with scenario_path.open("rb") as handle:
            parsed = tomllib.load(handle)

        working_crs = parsed.get(
            "scenario", {}
        ).get("working_crs")

        source = parsed.get("instances", {}).get("source")

        if not isinstance(source, str) or not source.strip():
            raise ValueError("instances.source invalido.")

        relative = Path(source)

        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Caminho de inventario invalido.")

        inventory = root / relative

        current = root

        for part in relative.parts:
            current = current / part

            if current.is_symlink():
                raise ValueError(
                    "Inventario nao pode utilizar links simbolicos."
                )

        if not inventory.is_file():
            raise ValueError("Inventario nao encontrado.")

        with inventory.open(
            "r",
            encoding="utf-8-sig",
            newline="",
        ) as handle:
            reader = csv.DictReader(handle, strict=True)

            columns = reader.fieldnames or []

            required = {"site_id", "lat", "lon", "x", "y"}

            if (
                len(columns) != len(set(columns))
                or not required.issubset(columns)
            ):
                raise ValueError(
                    "Inventario sem as colunas cartograficas exigidas."
                )

            rows = list(reader)

        if not rows:
            raise ValueError("Inventario vazio.")

        for row in rows:
            if None in row or any(
                value is None for value in row.values()
            ):
                raise ValueError("Registro de inventario invalido.")

        resolved = resolve_coordinates(rows, working_crs)

        pending = sum(
            before["x"] != after["x"]
            or before["y"] != after["y"]
            for before, after in zip(rows, resolved)
        )

        if pending:
            raise ValueError(
                f"Inventario possui {pending} registro(s) "
                "sem coordenadas projetadas. "
                "Valide, confirme e gere novamente o cenario "
                "antes de acessar o planejador."
            )

        return {
            "working_crs": working_crs,
            "rows_checked": len(rows),
            "coordinates_persisted": True,
        }

    def validate_planning_files(p):
        result = _validate_planning_files_structure(p)

        require_resolved_coordinates(p)

        return result


    def require_planning_files(p):
        for transaction_name in (
            ".nodes_transaction",
            ".scenario_transaction",
        ):
            pending = p / transaction_name

            if pending.exists() or pending.is_symlink():
                raise ValueError(
                    "Existe uma transacao pendente. "
                    "Abra o projeto para recuperar a transacao "
                    "antes de acessar o planejador."
                )

        missing = []

        for name in ("nodes.csv", "scenario.toml"):
            path = p / name

            if path.is_symlink():
                raise ValueError(
                    f"Arquivo não autorizado: {name}"
                )

            if not path.is_file():
                missing.append(name)

        if missing:
            raise FileNotFoundError(
                "Arquivos ausentes: " + ", ".join(missing)
            )

        return p

    def update_planning(*_):
        planning_button.disabled = True

        try:
            p = require_planning_files(planning_target())

            planning_button.disabled = False

            planning_status.value = (
                "<b>Projeto disponível:</b> "
                + html.escape(p.name)
                + " — nodes.csv e scenario.toml encontrados."
            )

        except (ValueError, OSError) as exc:
            planning_status.value = (
                "Planejamento ainda não disponível: "
                + html.escape(str(exc))
            )

    def check_planning(_):
        update_planning()

        with planning_output:
            clear_output()

            try:
                p = require_planning_files(
                    planning_target()
                )

                validate_planning_files(p)

                print(
                    "Arquivos aprovados na "
                    "verificação estrutural."
                )

            except Exception as exc:
                print(
                    "Verificação não aprovada:",
                    exc,
                )

    def open_planning(_):
        with planning_output:
            clear_output()
            try:
                from cisei_scenario_sdk.nodes_transaction import _locked

                p = planning_target()

                with _locked(p):
                    require_planning_files(p)

                    validate_planning_files(p)

                    template = (
                        WORKSPACE
                        / "notebooks"
                        / "CISEI_Planning_and_link_inspection.ipynb"
                    )
                    if not template.is_file():
                        raise FileNotFoundError(template)
                    context = WORKSPACE / ".cisei_planning_context.json"
                    temporary = WORKSPACE / (".cisei_context_" + uuid.uuid4().hex)
                    try:
                        with temporary.open("x", encoding="utf-8") as f:
                            json.dump(
                                {
                                    "project": p.name,
                                    "created": time.time(),
                                },
                                f,
                            )

                            f.flush()
                            os.fsync(f.fileno())

                        os.replace(temporary, context)
                    finally:
                        temporary.unlink(missing_ok=True)
                    browser_signal.value = (
                        '<span data-cisei-project="'
                        + html.escape(p.name, quote=True)
                        + '" data-cisei-open-planner="'
                        + uuid.uuid4().hex
                        + '"></span>'
                    )
                    print(
                        "Solicitação de abertura enviada:",
                        p.name,
                    )
            except Exception as exc:
                print("Não foi possível abrir o planejamento:", exc)

            finally:
                update_planning()

    planning_button.on_click(open_planning)
    check_button.on_click(check_planning)
    projects.observe(update_planning, names="value")
    projects.observe(on_project_selected, names="value")
    mode.observe(on_project_selected, names="value")
    mode.observe(update_planning, names="value")

    refresh.on_click(refresh_projects)
    refresh.on_click(update_planning)
    mode.observe(update_mode, names="value")
    open_project.on_click(activate_project)
    refresh_projects()
    update_mode()
    update_planning()
    display(widgets.VBox([mode, projects, new_name, widgets.HBox([refresh, open_project]), status, planning_status, widgets.HBox([check_button, planning_button]), planning_output, app_output]))
