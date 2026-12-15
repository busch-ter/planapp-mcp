"""Interface integrada do ScenarioBuilder, extraída do notebook original."""

# Interface operacional compartilhada durante a sessao do kernel.
_active_interface = None
_active_interface_intro = None


def launch(intro=None):
    global _active_interface, _active_interface_intro
    global browser_signal
    global browser_signal

    if _active_interface is not None:
        if intro is not _active_interface_intro:
            raise RuntimeError(
                "Notebook introduction changed. Restart the kernel "
                "before initializing another interface."
            )

        from IPython.display import display as _redisplay

        _redisplay(browser_signal)

        _redisplay(_active_interface)
        return


    from pathlib import Path
    from cisei_scenario_sdk.notebook_app import ScenarioBuilderApp


    import ipywidgets as widgets
    from IPython.display import display, clear_output

    from html import escape
    from ..i18n import Translator
    from .language_selector import LanguageSelector

    translator = (
        intro.translator if intro is not None
        else Translator()
    )

    WORKSPACE = Path("/home/jovyan/work/cisei_workspace")
    PROJECTS_DIR = WORKSPACE / "projects"
    PROJECT_NAME = None
    app = None
    mode = widgets.RadioButtons(options=[(translator("builder.existing_project"), "existing"), (translator("builder.new_project"), "new")], description=translator("builder.mode") + ":")
    projects = widgets.Dropdown(description=translator("common.project") + ":", layout=widgets.Layout(width="95%"))
    new_name = widgets.Text(description=translator("builder.project_name") + ":", placeholder=translator("builder.new_project_name"), layout=widgets.Layout(width="95%"))
    def technology_options():
        return [
            (translator("builder.technology_unspecified"), None),
            ("LTE", "lte"),
            ("LoRaWAN", "lorawan"),
            ("Wi-SUN", "wisun"),
            ("FHSS", "fhss"),
        ]

    technology = widgets.Dropdown(
        options=technology_options(),
        value=None,
        description=translator("builder.technology") + ":",
        layout=widgets.Layout(width="95%"),
        style={"description_width": "initial"},
    )

    planner_labels = {
        "pt": ("Modalidade de planejamento", "Nao especificada"),
        "en": ("Planning mode", "Unspecified"),
        "es": ("Modalidad de planificacion", "No especificada"),
    }

    def planner_options():
        return [
            (planner_labels[translator.language][1], None),
            ("Cell", "cell"),
            ("Graph", "graph"),
            ("Mesh", "mesh"),
        ]

    planner = widgets.Dropdown(
        options=planner_options(),
        value=None,
        description=planner_labels[translator.language][0] + ":",
        layout=widgets.Layout(width="95%"),
        style={"description_width": "initial"},
    )

    refresh = widgets.Button(description=translator("builder.refresh_projects"))
    open_project = widgets.Button(description=translator("builder.open_project"), button_style="success")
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
        projects.options = [(translator("builder.select_project"), None)] + [(name, name) for name in names]
        projects.value = previous if previous in names else None

    def update_mode(_=None):
        projects.layout.display = "" if mode.value == "existing" else "none"
        refresh.layout.display = "" if mode.value == "existing" else "none"
        new_name.layout.display = "" if mode.value == "new" else "none"
        technology.layout.display = "" if mode.value == "new" else "none"
        planner.layout.display = "" if mode.value == "new" else "none"

    def activate_project(_):
        nonlocal PROJECT_NAME, app
        if app is not None:
            return
        with status:
            clear_output()
            try:
                name = projects.value if mode.value == "existing" else new_name.value.strip()
                if not name or name in (".", "..") or name.startswith(".") or "/" in name or "\\" in name or any(ord(c) < 32 for c in name):
                    raise ValueError(translator("builder.invalid_project_name"))
                root = PROJECTS_DIR.resolve()
                target = root / name
                if target.is_symlink() or target.resolve().parent != root:
                    raise ValueError(translator("builder.invalid_project_path"))
                if mode.value == "new":
                    from cisei_scenario_sdk.project_examples import (
                        install_project_examples,
                        selected_technologies,
                    )

                    selected_technologies(technology.value)

                    root.mkdir(parents=True, exist_ok=True)
                    target.mkdir(exist_ok=False)

                    try:
                        install_project_examples(
                            target,
                            technology.value,
                        )
                    except Exception:
                        # Remove somente o diretorio recem-criado
                        # se estiver completamente vazio.
                        # Nunca remove arquivos ou subdiretorios.
                        try:
                            target.rmdir()
                        except OSError:
                            pass
                        raise

                elif not target.is_dir():
                    raise ValueError(translator("builder.project_not_found"))
                from cisei_scenario_sdk.nodes_transaction import (
                    recover_nodes_transaction,
                )

                from cisei_scenario_sdk.scenario_transaction import (
                    recover_scenario_transaction,
                )

                recovery_root = PROJECTS_DIR / name

                if recovery_root.is_symlink() or not recovery_root.is_dir():
                    raise ValueError(translator("builder.invalid_project_directory"))

                from cisei_scenario_sdk.poles_inventory_publication import (
                    recover_poles_transaction,
                )

                recover_nodes_transaction(recovery_root)
                recover_poles_transaction(recovery_root)

                if recover_scenario_transaction(recovery_root):
                    print(translator("builder.transaction_recovered"))

                candidate = ScenarioBuilderApp(
                    name,
                    workspace=WORKSPACE,
                    code_root=Path.home() / "work" / "planapp-mcp",
                    sdk_base_url="http://cisei-planning-stack-network-service-1:8080",
                    on_project_files_changed=update_planning,
                    translator=translator,
                    preferred_technology=(
                        technology.value
                        if mode.value == "new"
                        else None
                    ),
                    preferred_planner=(
                        planner.value
                        if mode.value == "new"
                        else None
                    ),
                )
                with app_output:
                    clear_output()
                    candidate.render()
                PROJECT_NAME = name
                app = candidate
                sync_project_browser(PROJECT_NAME)
                for control in (mode, projects, new_name, planner, technology, refresh, open_project):
                    control.disabled = True
                print(translator("builder.active_project", path=target))
                update_planning()
            except Exception as exc:
                print(translator("builder.open_project_failed", error=exc))
                refresh_projects()


    import csv, tomllib, os, json, uuid, time
    from IPython.display import Markdown

    planning_button = widgets.Button(
        description=translator("builder.open_planner"),
        button_style="success",
        disabled=True,
        layout=widgets.Layout(width="240px"),
    )
    check_button = widgets.Button(description=translator("builder.check_files"))
    planning_status = widgets.HTML()
    planning_output = widgets.Output()

    def planning_target():
        name = PROJECT_NAME if app is not None else (projects.value if mode.value == "existing" else None)
        if not name:
            raise ValueError(translator("builder.select_existing"))
        if PROJECTS_DIR.is_symlink():
            raise ValueError(translator("builder.invalid_projects_directory"))

        root = PROJECTS_DIR.resolve()
        target = root / name

        if target.is_symlink():
            raise ValueError(translator("builder.unauthorized_project"))

        p = target.resolve()

        if p.parent != root or not p.is_dir():
            raise ValueError(translator("builder.invalid_project"))

        return p

    def _validate_planning_files_structure(p):
        with (p / "scenario.toml").open("rb") as f:
            spec = tomllib.load(f)
        if not spec.get("scenario", {}).get("working_crs"):
            raise ValueError(translator("builder.missing_crs"))
        instances = spec.get("instances", {})
        source = instances.get("source")
        column = instances.get("profile_column")
        if not isinstance(source, str) or not source or not isinstance(column, str) or not column:
            raise ValueError(translator("builder.missing_instances_fields"))
        if instances.get("format") != "csv":
            raise ValueError(translator("builder.invalid_instances_format"))
        devices = spec.get("devices", {})
        interfaces = spec.get("interfaces", {})
        antennas = spec.get("antennas", {})
        metrics = spec.get("metrics", {})
        if not all(isinstance(x, dict) and x for x in (devices, interfaces, antennas, metrics)):
            raise ValueError(translator("builder.missing_sections"))
        for key, device in devices.items():
            refs = device.get("interfaces", [])
            if not isinstance(refs, list) or not refs or any(ref not in interfaces for ref in refs):
                raise ValueError(translator("builder.invalid_device_interfaces", key=key))
        for key, interface in interfaces.items():
            if interface.get("antenna_id") not in antennas or interface.get("tech") not in metrics:
                raise ValueError(translator("builder.invalid_interface", key=key))
        def check_csv(path, profile_column, check_profiles):
            path = path.resolve()
            if not path.is_relative_to(p) or not path.is_file():
                raise ValueError(translator("builder.invalid_file", name=path.name))
            with path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                if not {"site_id", profile_column} <= set(reader.fieldnames or []):
                    raise ValueError(translator("builder.missing_columns", name=path.name))
                ids = set()
                for row in reader:
                    sid = (row.get("site_id") or "").strip()
                    profile = (row.get(profile_column) or "").strip()
                    if not sid or sid in ids or not profile or (check_profiles and profile not in devices):
                        raise ValueError(translator("builder.invalid_record", name=path.name, sid=sid, profile=profile))
                    ids.add(sid)
                if not ids:
                    raise ValueError(translator("builder.empty_file", name=path.name))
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
            raise ValueError(translator("builder.invalid_project_directory"))

        scenario_path = root / "scenario.toml"

        if scenario_path.is_symlink():
            raise ValueError(translator("builder.invalid_scenario_file"))

        with scenario_path.open("rb") as handle:
            parsed = tomllib.load(handle)

        working_crs = parsed.get(
            "scenario", {}
        ).get("working_crs")

        source = parsed.get("instances", {}).get("source")

        if not isinstance(source, str) or not source.strip():
            raise ValueError(translator("builder.invalid_instances_source"))

        relative = Path(source)

        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(translator("builder.invalid_inventory_path"))

        inventory = root / relative

        current = root

        for part in relative.parts:
            current = current / part

            if current.is_symlink():
                raise ValueError(
                    translator("builder.inventory_symlink")
                )

        if not inventory.is_file():
            raise ValueError(translator("builder.inventory_not_found"))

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
                    translator("builder.missing_coordinate_columns")
                )

            rows = list(reader)

        if not rows:
            raise ValueError(translator("builder.empty_inventory"))

        for row in rows:
            if None in row or any(
                value is None for value in row.values()
            ):
                raise ValueError(translator("builder.invalid_inventory_record"))

        resolved = resolve_coordinates(rows, working_crs)

        pending = sum(
            before["x"] != after["x"]
            or before["y"] != after["y"]
            for before, after in zip(rows, resolved)
        )

        if pending:
            raise ValueError(
                translator("builder.pending_coordinates", pending=pending)
            )

        return {
            "working_crs": working_crs,
            "rows_checked": len(rows),
            "coordinates_persisted": True,
        }

    def validate_planning_files(p):
        from cisei_scenario_sdk.planning_guard import (
            require_planning_ready,
        )
        from cisei_scenario_sdk.project_planner import (
            resolve_project_planner,
        )

        if resolve_project_planner(p) == "mesh":
            require_planning_ready(p)
            return p

        result = _validate_planning_files_structure(p)

        require_resolved_coordinates(p)

        return result


    def require_planning_files(p):
        for transaction_name in (
            ".nodes_transaction",
            ".scenario_transaction",
            ".poles_transaction",
        ):
            pending = p / transaction_name

            if pending.exists() or pending.is_symlink():
                raise ValueError(
                    translator("builder.pending_transaction")
                )

        missing = []

        for name in ("nodes.csv", "scenario.toml"):
            path = p / name

            if path.is_symlink():
                raise ValueError(
                    translator("builder.unauthorized_file", name=name)
                )

            if not path.is_file():
                missing.append(name)

        if missing:
            raise FileNotFoundError(
                translator("builder.missing_files", names=", ".join(missing))
            )

        return p

    def update_planning(*_):
        planning_button.disabled = True

        try:
            p = require_planning_files(planning_target())

            planning_button.disabled = False

            planning_status.value = (
                "<b>" + html.escape(translator("builder.project_available")) + "</b> "
                + html.escape(p.name)
                + " — " + html.escape(translator("builder.files_found"))
            )

        except (ValueError, OSError) as exc:
            planning_status.value = (
                html.escape(translator("builder.planning_unavailable")) + " "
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
                    translator("builder.structural_check_ok")
                )

            except Exception as exc:
                print(
                    translator("builder.structural_check_failed"),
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
                        translator("builder.planner_requested"),
                        p.name,
                    )
            except Exception as exc:
                print(translator("builder.planner_open_failed"), exc)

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

    language_title = widgets.HTML(
        value="<h2>" + escape(
            translator("builder.title")
        ) + "</h2>"
    )

    def apply_language(language):
        language_title.value = (
            "<h2>" + escape(
                translator("builder.title")
            ) + "</h2>"
        )


        selected_mode = mode.value
        selected_project = projects.value
        selected_technology = technology.value
        selected_planner = planner.value

        mode.description = translator("builder.mode") + ":"
        mode.options = [
            (translator("builder.existing_project"), "existing"),
            (translator("builder.new_project"), "new"),
        ]
        mode.value = selected_mode

        projects.description = translator("common.project") + ":"

        projects.options = [
            (
                translator("builder.select_project")
                if value is None else label,
                value,
            )
            for label, value in projects.options
        ]
        projects.value = selected_project

        new_name.description = translator("builder.project_name") + ":"
        new_name.placeholder = translator("builder.new_project_name")

        technology.description = translator("builder.technology") + ":"
        technology.options = technology_options()
        technology.value = selected_technology

        planner.description = planner_labels[translator.language][0] + ":"
        planner.options = planner_options()
        planner.value = selected_planner
        refresh.description = translator("builder.refresh_projects")
        open_project.description = translator("builder.open_project")
        check_button.description = translator("builder.check_files")
        planning_button.description = translator("builder.open_planner")

        update_mode()
        update_planning()

        if app is not None:
            app.refresh_language()

    if intro is not None:
        intro.subscribe("builder", apply_language)
        language_header = language_title
    else:
        language_selector = LanguageSelector(
            translator,
            apply_language,
        )

        language_selector.widget.layout.width = "auto"

        language_header = widgets.HBox(
            [
                language_title,
                language_selector.widget,
            ],
            layout=widgets.Layout(
                width="100%",
                justify_content="space-between",
                align_items="center",
            ),
        )

    _active_interface = widgets.VBox([language_header, mode, projects, new_name, planner, technology, widgets.HBox([refresh, open_project]), status, planning_status, widgets.HBox([check_button, planning_button]), planning_output, app_output])
    _active_interface_intro = intro
    display(_active_interface)
