"""Interface externalizada do notebook CISEI de planejamento.
Uma sessão por kernel; execute as etapas explicitamente e em ordem.
"""


def _pt(key, **values):
    from ..i18n import Translator

    translator = globals().get("_planner_translator")

    if translator is None:
        translator = Translator()

    return translator("planner.ui." + key, **values)


# Interface operacional compartilhada durante a sessao do kernel.
_active_interface = None
_active_interface_intro = None


def launch(intro=None):
    global _active_interface, _active_interface_intro

    if _active_interface is not None:
        if intro is not _active_interface_intro:
            raise RuntimeError(
                "Notebook introduction changed. Restart the kernel "
                "before initializing another interface."
            )

        from IPython.display import display as _redisplay

        _redisplay(_active_interface)
        return


    global INITIAL_PROJECT, PROJECTS_DIR, Path, PlanningClient, PlanningProject, WORKSPACE, _claim, _context, _name, _payload, advanced, apply, batch, change_mode, clear_output, config, confirm_config, create, create_project, csv, degree, detect, display, exc, geo, inspect_project, invalidate, json, limit, math, mode, name, new_box, os, planner, plot_network, pool, projects, rank, re, refresh, reload_projects, save_inputs, scenario, sector, selected_path, status, store_files, tech, time, timeout, tomllib, upload_bytes, upload_nodes, upload_toml, uuid, w, widget
    from pathlib import Path
    import csv, tomllib, re, math
    import ipywidgets as w
    from IPython.display import display, clear_output
    from cisei_planning_sdk import PlanningClient, PlanningProject, plot_network

    WORKSPACE = Path('/home/jovyan/work/cisei_workspace')
    PROJECTS_DIR = WORKSPACE / 'projects'
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    # Recebe uma solicitação recente do ScenarioBuilder, uma única vez.
    import json, time, os, uuid
    from .notebook_intro import consume_planning_context

    planning_context = (
        intro.planning_context
        if intro is not None
        else consume_planning_context(WORKSPACE)
    )

    INITIAL_PROJECT = planning_context.get("project")

    from html import escape
    from ..i18n import Translator
    from .language_selector import LanguageSelector

    translator = (
        intro.translator if intro is not None
        else Translator(
            planning_context.get("language", "pt")
        )
    )

    global _planner_translator
    _planner_translator = translator
    refreshing_language = False

    mode = w.RadioButtons(options=[(_pt("existing_project"),'existing'),(_pt("new_project"),'new')])
    projects = w.Dropdown(description=_pt("project"))
    name = w.Text(description=_pt("name"))
    refresh = w.Button(description=_pt("refresh"))
    create = w.Button(description=_pt("create"))
    upload_nodes = w.FileUpload(accept='.csv', multiple=False, description='nodes.csv')
    upload_toml = w.FileUpload(accept='.toml', multiple=False, description='scenario.toml')
    save_inputs = w.Button(description=_pt("save_inputs"))
    tech = w.Combobox(description=_pt("technology"), options=['lorawan','lte','wisun'], ensure_option=False)
    planner = w.Dropdown(description='Planner:', options=[(_pt("select"),None),('Cell','cell'),('Graph','graph')])
    limit = w.FloatText(description=_pt("limit"), value=2000)
    batch = w.IntText(description='Batch:', value=20)
    degree = w.IntText(description='Degree:', value=0)
    sector = w.Dropdown(description=_pt("sectors"), options=[(_pt("sdk_default"),None),(_pt("yes"),True),(_pt("no"),False)])
    rank = w.FloatText(description=_pt("rank_limit"), value=2)
    pool = w.IntText(description='Geo pool:', value=1)
    timeout = w.FloatText(description='Timeout (s):', value=7200)
    status = w.Output()
    apply = w.Button(description=_pt("confirm_config"), button_style='success', layout=w.Layout(width='240px'))
    config = None
    scenario = None
    geo = None

    def selected_path():
        if not projects.value: raise ValueError(_pt("project_required"))
        p = PROJECTS_DIR / projects.value
        if p.is_symlink() or p.resolve().parent != PROJECTS_DIR.resolve():
            raise ValueError(_pt("invalid_directory"))
        return p

    def detect(p):
        f = p / 'scenario.toml'
        if f.is_file():
            with f.open('rb') as stream: spec = tomllib.load(stream)
            ts = sorted({str(v['tech']).strip().lower() for v in spec.get('interfaces',{}).values() if isinstance(v,dict) and v.get('tech')})
            return ts, 'scenario.toml'
        f = p / 'nodes.csv'
        ts = set()
        if f.is_file():
            with f.open(encoding='utf-8-sig',newline='') as stream:
                for row in csv.DictReader(stream):
                    s = str(row.get('device_profile','')).lower()
                    for t, pattern in [('lorawan',r'lora[-_ ]?wan'),('lte',r'(^|[^a-z])lte([^a-z]|$)'),('wisun',r'wi[-_ ]?sun')]:
                        if re.search(pattern,s): ts.add(t)
        return sorted(ts), _pt("nodes_hint")

    def inspect_project(*_):
        global config

        if refreshing_language:
            return

        config = None
        with status:
            clear_output()
            tech.value = ''; planner.value = None
            try:
                p = selected_path()
                ts, source = detect(p)
                print(_pt("project"),p)
                print(_pt("technologies"), ', '.join(ts) or _pt("not_identified"), _pt("source"),source)
                if len(ts)==1:
                    tech.value=ts[0]
                    planner.value={'lorawan':'cell','lte':'cell','wisun':'graph'}.get(ts[0])
                if not (p/'scenario.toml').is_file():
                    print(_pt("missing_toml"))
                print('nodes.csv:', 'OK' if (p/'nodes.csv').is_file() else _pt("missing"))
            except Exception as e: print(e)

    def reload_projects(*_, select=None):
        old = select or projects.value
        names=sorted(p.name for p in PROJECTS_DIR.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith('.'))
        projects.options=[(_pt("select_project"),None)]+[(x,x) for x in names]
        projects.value=old if old in names else None
        inspect_project()

    def change_mode(*_):

        if refreshing_language:
            return

        new_box.layout.display='' if mode.value=='new' else 'none'

    def create_project(_):
        with status:
            clear_output()
            try:
                s=name.value.strip()
                if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',s): raise ValueError(_pt("invalid_name"))
                (PROJECTS_DIR/s).mkdir(exist_ok=False)
                mode.value='existing'; reload_projects(select=s)
            except Exception as e: print(e)

    def upload_bytes(widget):
        v=widget.value
        if not v: return None
        item=next(iter(v.values())) if isinstance(v,dict) else v[0]
        return bytes(item['content'])

    def store_files(_):
        with status:
            clear_output()
            try:
                p=selected_path()
                pending=[(p/f,upload_bytes(u)) for f,u in [('nodes.csv',upload_nodes),('scenario.toml',upload_toml)]]
                pending=[(f,d) for f,d in pending if d is not None]
                if not pending: raise ValueError(_pt("files_required"))
                for f,d in pending:
                    if f.exists() or f.is_symlink(): raise FileExistsError(_pt("protected_file", filename=f.name))
                    if f.suffix=='.toml': tomllib.loads(d.decode('utf-8'))
                    else:
                        if not {'site_id','device_profile'} <= set(next(csv.reader(d.decode('utf-8-sig').splitlines()),[])): raise ValueError(_pt("invalid_csv"))
                for f,d in pending:
                    with f.open('xb') as stream: stream.write(d)
                inspect_project()
            except Exception as e: print(e)

    def confirm_config(_):
        global config
        config=None
        with status:
            clear_output()
            try:
                p=selected_path()
                with (p/'scenario.toml').open('rb') as stream: spec=tomllib.load(stream)
                source=spec.get('instances',{}).get('source')
                if not isinstance(source,str) or not source: raise ValueError(_pt("missing_instances"))
                src=(p/source).resolve()
                if not src.is_relative_to(p.resolve()) or not src.is_file(): raise ValueError(_pt("invalid_instances"))
                ts,_=detect(p)
                t=tech.value.strip().lower()
                if planner.value is None or not t: raise ValueError(_pt("technology_required"))
                if ts and t not in ts: raise ValueError(_pt("undeclared_technology"))
                if not all(math.isfinite(x) and x>0 for x in [limit.value,timeout.value,batch.value,pool.value]) or degree.value<0 or not math.isfinite(rank.value) or rank.value<0: raise ValueError(_pt("invalid_parameters"))
                config=dict(path=p,planner=planner.value,primary_tech=t,limit_m=limit.value,batch_size=batch.value,degree=degree.value or None,sector_aware=sector.value,rank_threshold=rank.value,geo_pool_size=pool.value,geo_timeout=timeout.value)
                print(_pt("config_confirmed"),config)
                print(_pt("next_stage"))
            except Exception as e: print(_pt("config_blocked"),e)

    def invalidate(*_):
        global config

        if refreshing_language:
            return

        config=None

    new_box=w.HBox([name,create])
    advanced=w.Accordion(children=[w.VBox([degree,sector,rank,pool,timeout])]); advanced.set_title(0,_pt("advanced")); advanced.selected_index=None
    mode.observe(change_mode,names='value'); projects.observe(inspect_project,names='value')
    for widget in [tech,planner,limit,batch,degree,sector,rank,pool,timeout]: widget.observe(invalidate,names='value')
    refresh.on_click(reload_projects); create.on_click(create_project); save_inputs.on_click(store_files); apply.on_click(confirm_config)
    change_mode(); reload_projects(select=INITIAL_PROJECT)
    if INITIAL_PROJECT and projects.value != INITIAL_PROJECT:
        with status:
            print(_pt("received_project_missing"), INITIAL_PROJECT)

    language_title = w.HTML(
        value="<h2>" + escape(
            translator("planner.title")
        ) + "</h2>"
    )

    def apply_language(language):

        nonlocal refreshing_language

        refreshing_language = True

        selected_mode = mode.value
        selected_project = projects.value
        selected_planner = planner.value
        selected_sector = sector.value

        try:

            language_title.value = (
                "<h2>" + escape(
                    translator("planner.title")
                ) + "</h2>"
            )

            mode.options = [
                (_pt("existing_project"), "existing"),
                (_pt("new_project"), "new"),
            ]

            mode.value = selected_mode

            projects.options = [
                (_pt("select_project"), None)
                if value is None else (label, value)
                for label, value in projects.options
            ]

            projects.value = selected_project

            planner.options = [
                (_pt("select"), None),
                ("Cell", "cell"),
                ("Graph", "graph"),
            ]

            planner.value = selected_planner

            sector.options = [
                (_pt("sdk_default"), None),
                (_pt("yes"), True),
                (_pt("no"), False),
            ]

            sector.value = selected_sector

            projects.description = _pt("project")
            name.description = _pt("name")
            refresh.description = _pt("refresh")
            create.description = _pt("create")
            save_inputs.description = _pt("save_inputs")
            tech.description = _pt("technology")
            limit.description = _pt("limit")
            sector.description = _pt("sectors")
            rank.description = _pt("rank_limit")
            apply.description = _pt("confirm_config")

            advanced.set_title(0, _pt("advanced"))

        finally:

            refreshing_language = False

    if intro is not None:
        intro.subscribe("planner", apply_language)
        intro.subscribe("planner.views", _update_view_languages)
        language_header = language_title
    else:
        language_selector = LanguageSelector(
            translator,
            apply_language,
        )

        language_selector.widget.layout.width = "auto"

        language_header = w.HBox(
            [
                language_title,
                language_selector.widget,
            ],
            layout=w.Layout(
                width="100%",
                justify_content="space-between",
                align_items="center",
            ),
        )

    _active_interface = w.VBox([language_header, mode,new_box,w.HBox([projects,refresh]),w.HBox([upload_nodes,upload_toml,save_inputs]),tech,planner,limit,batch,advanced,apply,status])
    _active_interface_intro = intro
    display(_active_interface)



# Presentation-only registry. No planning calls are made here.
_planner_views = {}


def _current_language():
    translator = globals().get("_planner_translator")
    return translator.language if translator is not None else "pt"


def _remember_view(key, view):
    if view is not None:
        _planner_views[key] = view
    return view


def _update_view_languages(language):
    for view in tuple(_planner_views.values()):
        view.set_language(language)


def build_candidates():
    global active, candidates, client, geo, key, kwargs, project, scenario
    if config is None:
        raise RuntimeError(_pt("confirmation_required"))
    # Snapshot: alterações na interface não afetam a sessão já aberta.
    active = dict(config)
    from cisei_scenario_sdk.planning_guard import planning_access

    with planning_access(active['path']):
        if geo is not None:
            geo.close_worker()
            geo = None
        client = PlanningClient('http://network-service:8080', workspace=str(WORKSPACE), timeout=active['geo_timeout'])
        project = PlanningProject(str(active['path']))
        scenario = client.open_project(project, planner=active['planner'])
        kwargs = dict(planner=active['planner'], primary_tech=active['primary_tech'], limit_m=active['limit_m'])
        for key in ('degree','sector_aware'):
            if active[key] is not None: kwargs[key]=active[key]
        if active['planner']=='graph':
            print(_pt("graph_warning"))
        candidates = scenario.build_candidate_edges(**kwargs)
        _remember_view(
            "candidate_network",
            plot_network(
                scenario.export_result(),
                kind="candidate",
                save_path=project.path / "candidate_network.html",
                language=_current_language(),
            ),
        )


def inspect_candidates():
    global FeaturesNotebook, candidate_links, candidate_panel, geo
    from cisei_features_sdk.notebook import FeaturesNotebook

    geo = FeaturesNotebook("http://features:8080")
    candidate_links = scenario.get_candidate_links()
    candidate_panel = _remember_view(
        "candidate_panel",
        scenario.show_link_browser(
            geo,
            candidate_links,
            language=_current_language(),
        ),
    )



def compute_metrics():
    global display, inicio, metrics, progresso_lote, time
    #metrics = scenario.compute_metrics()
    from IPython.display import display
    import time

    inicio = time.monotonic()

    def progresso_lote(progress):
        print(
            f"[{time.monotonic() - inicio:8.1f}s] "
            + _pt("batch_progress", progress=progress),
            flush=True,
        )

    metrics = scenario.compute_metrics(
        geo_timeout=active["geo_timeout"],
        geo_pool_size=active["geo_pool_size"],
        batch_size=active["batch_size"],
        on_batch=progresso_lote,
    )
    scenario.show_metrics(language=_current_language())
    _remember_view("metrics", scenario.metrics_view)



def solve():
    global solution
    solution = scenario.solve()



def evaluate_and_save():
    scenario.show_evaluation(
        rank_threshold=active["rank_threshold"],
        language=_current_language(),
    )
    _remember_view("evaluation", scenario.evaluation_view)
    scenario.save_result(rank_threshold=active["rank_threshold"])



def show_saved_network():
    global saved_result
    saved_result = scenario.load_result()
    _remember_view(
        "solution_network",
        plot_network(
            saved_result,
            kind="final",
            save_path=project.path / "solution_network.html",
            language=_current_language(),
        ),
    )



def inspect_solution():
    global solution_links, solution_panel
    solution_links = scenario.get_solution_links()
    solution_panel = _remember_view(
        "solution_panel",
        scenario.show_link_browser(
            geo,
            solution_links,
            language=_current_language(),
        ),
    )



def finish():
    global geo
    if geo is not None:
        geo.close_worker()
        geo = None


def diagnose_sdk():
    global inspect
    # Diagnóstico opcional do SDK
    import inspect

    print(inspect.getsource(scenario.build_candidate_edges))


def study_minimum_radius(meters, gateways, nodes):
    import numpy as np
    import networkx as nx
    import math

    meter_ids = sorted(meters)
    gateway_ids = sorted(gateways)

    meter_xy = np.array([
        [float(nodes[m]["x"]), float(nodes[m]["y"])]
        for m in meter_ids
    ])

    gateway_xy = np.array([
        [float(nodes[g]["x"]), float(nodes[g]["y"])]
        for g in gateway_ids
    ])

    distances = np.linalg.norm(
        meter_xy[:, None, :] - gateway_xy[None, :, :],
        axis=2,
    )

    assert np.isfinite(distances).all()

    CAPACITY = 120
    REDUNDANCY = 2

    required = len(meter_ids) * REDUNDANCY

    def test_radius(radius):

        graph = nx.DiGraph()

        source = ("source",)
        sink = ("sink",)

        for j in range(len(gateway_ids)):
            graph.add_edge(
                source, ("gw", j),
                capacity=CAPACITY,
            )

        for i in range(len(meter_ids)):
            graph.add_edge(
                ("meter", i), sink,
                capacity=REDUNDANCY,
            )

        rows, cols = np.where(
            (distances <= radius) & (distances > 0)
        )

        for i, j in zip(rows, cols):
            graph.add_edge(
                ("gw", int(j)),
                ("meter", int(i)),
                capacity=1,
            )

        flow = nx.maximum_flow_value(
            graph,
            source,
            sink,
            flow_func=nx.algorithms.flow.preflow_push,
        )

        print(
            f"{_pt('radius')}: {radius:8.0f} m | "
            f"{_pt('candidates')}: {len(rows):6d} | "
            f"{_pt('associations')}: {flow:4d}/{required}",
            flush=True,
        )

        return flow


    print(_pt("radius_search"))

    low = 0
    high = math.ceil(float(distances.max()))

    assert test_radius(high) == required, (
        _pt("radius_infeasible")
    )

    while high - low > 1:

        mid = (low + high) // 2

        if test_radius(mid) == required:
            high = mid
        else:
            low = mid

    minimum_radius = high

    print("\n" + _pt("result"))

    print(_pt("minimum_radius"), minimum_radius, "m")
    print(_pt("gateway_capacity"), CAPACITY)
    print(_pt("redundancy"), REDUNDANCY)
    print(_pt("required_associations"), required)

    test_radius(minimum_radius)
    return minimum_radius
