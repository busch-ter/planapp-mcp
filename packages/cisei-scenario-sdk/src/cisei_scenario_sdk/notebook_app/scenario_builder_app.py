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
                candidate = ScenarioBuilderApp(
                    name,
                    workspace=WORKSPACE,
                    code_root=Path.home() / "work" / "planapp-mcp",
                    sdk_base_url="http://cisei-planning-stack-network-service-1:8080",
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

    planning_button = widgets.Button(description="Abrir planejamento", button_style="success", layout=widgets.Layout(width="240px"))
    check_button = widgets.Button(description="Verificar arquivos")
    planning_status = widgets.HTML()
    planning_output = widgets.Output()

    def planning_target():
        name = PROJECT_NAME if app is not None else (projects.value if mode.value == "existing" else None)
        if not name:
            raise ValueError("Selecione um projeto existente.")
        root = PROJECTS_DIR.resolve()
        p = (root / name).resolve()
        if p.parent != root or not p.is_dir():
            raise ValueError("Projeto inválido.")
        return p

    def validate_planning_files(p):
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

    def update_planning(*_):
        import html
        planning_button.disabled = True
        planning_button.layout.display = "none"
        with planning_output:
            clear_output()
        try:
            validate_planning_files(planning_target())
            planning_status.value = "<b>Arquivos aprovados na verificação estrutural.</b>"
            planning_button.disabled = False
            planning_button.layout.display = ""
        except Exception as exc:
            planning_status.value = "Planejamento ainda não disponível: " + html.escape(str(exc))

    def open_planning(_):
        with planning_output:
            clear_output()
            try:
                p = validate_planning_files(planning_target())
                template = Path.cwd() / "CISEI_Planning_and_link_inspection.ipynb"
                if not template.is_file():
                    raise FileNotFoundError(template)
                context = WORKSPACE / ".cisei_planning_context.json"
                temporary = WORKSPACE / (".cisei_context_" + uuid.uuid4().hex)
                try:
                    with temporary.open("x", encoding="utf-8") as f:
                        json.dump({"project": p.name, "created": time.time()}, f)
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
                print("Projeto preparado:", p.name)
            except Exception as exc:
                print("Não foi possível abrir o planejamento:", exc)

    planning_button.on_click(open_planning)
    check_button.on_click(update_planning)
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
