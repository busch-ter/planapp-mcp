"""Interface externalizada do notebook CISEI de planejamento.
Uma sessão por kernel; execute as etapas explicitamente e em ordem.
"""


_active_interface = None
_active_interface_intro = None
_mesh_stage = None


def _require_mesh_stage(*allowed):
    if _mesh_stage not in allowed:
        raise RuntimeError(
            f"Etapa Mesh invalida: {_mesh_stage!r}. "
            f"Etapas permitidas: {allowed!r}."
        )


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
    mode = w.RadioButtons(options=[('Projeto existente','existing'),('Novo projeto','new')])
    projects = w.Dropdown(description='Projeto:')
    name = w.Text(description='Nome:')
    refresh = w.Button(description='Atualizar lista')
    create = w.Button(description='Criar projeto')
    upload_nodes = w.FileUpload(accept='.csv', multiple=False, description='nodes.csv')
    upload_toml = w.FileUpload(accept='.toml', multiple=False, description='scenario.toml')
    save_inputs = w.Button(description='Salvar arquivos')
    tech = w.Combobox(description='Tecnologia:', options=['lorawan','lte','wisun'], ensure_option=False)
    planner = w.Dropdown(description='Planner:', options=[('Selecione',None),('Cell','cell'),('Graph','graph'),('Mesh','mesh')])
    limit = w.FloatText(description='Limite (m):', value=2000)
    batch = w.IntText(description='Batch:', value=20)
    degree = w.IntText(description='Degree:', value=0)
    sector = w.Dropdown(description='Setores:', options=[('Padrão SDK',None),('Sim',True),('Não',False)])
    rank = w.FloatText(description='Rank limite:', value=2)
    pool = w.IntText(description='Geo pool:', value=1)
    timeout = w.FloatText(description='Timeout (s):', value=7200)
    mesh_widgets = {
        'max_repeaters': w.IntText(),
        'max_candidates': w.IntText(),
        'segment_threshold': w.FloatText(),
        'search_heuristic': w.Dropdown(
            options=['sector_band', 'dual_cone']
        ),
        'search_midpoint': w.Checkbox(),
        'parent_candidates': w.IntText(),
        'corridor_m': w.FloatText(),
        'final_degree': w.IntText(),
    }

    for key, control in mesh_widgets.items():
        control.description = key
        control.style.description_width = '160px'
        control.layout.width = '380px'

    mesh_box = w.VBox([
        w.HTML('<h3>Parâmetros Mesh</h3>'),
        *mesh_widgets.values(),
    ])
    mesh_box.layout.display = 'none'

    def mesh_options():
        return {
            key: control.value
            for key, control in mesh_widgets.items()
        }

    def validate_mesh_options(values):
        bounds = {
            'max_repeaters': (0, 20),
            'max_candidates': (1, 50),
            'parent_candidates': (1, 20),
            'final_degree': (1, 50),
        }

        for key, (minimum, maximum) in bounds.items():
            value = values[key]
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f'{key}: valor inválido.')

        for key, minimum in (
            ('segment_threshold', 1),
            ('corridor_m', 0),
        ):
            value = values[key]
            if not math.isfinite(value) or value < minimum:
                raise ValueError(f'{key}: valor inválido.')

        if values['search_heuristic'] not in (
            'sector_band', 'dual_cone'
        ):
            raise ValueError('search_heuristic inválida.')

        if type(values['search_midpoint']) is not bool:
            raise ValueError('search_midpoint inválido.')

    status = w.Output()
    apply = w.Button(description='Confirmar configuração', button_style='success', layout=w.Layout(width='240px'))
    config = None
    scenario = None
    geo = None

    def selected_path():
        if not projects.value: raise ValueError('Selecione um projeto.')
        p = PROJECTS_DIR / projects.value
        if p.is_symlink() or p.resolve().parent != PROJECTS_DIR.resolve():
            raise ValueError('Diretório inválido.')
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
        return sorted(ts), 'nodes.csv (indício)'

    def inspect_project(*_):
        global config
        config = None
        with status:
            clear_output()
            tech.disabled = False
            planner.disabled = False
            tech.value = ''; planner.value = None
            limit.disabled = False
            degree.disabled = False
            sector.disabled = False
            rank.disabled = False
            mesh_box.layout.display = 'none'

            for control in (limit, degree, sector, rank):
                control.layout.display = ''

            apply.disabled = True
            try:
                p = selected_path()
                ts, source = detect(p)
                print('Projeto:',p)
                print('Tecnologias:', ', '.join(ts) or 'não identificadas', '| Fonte:',source)
                from cisei_scenario_sdk.project_planner import (
                    resolve_project_planner,
                )

                selected_planner = resolve_project_planner(p)

                if len(ts) == 1:
                    tech.value = ts[0]

                if selected_planner is not None:
                    planner.value = selected_planner
                    planner.disabled = True
                    print('Planner do projeto:', selected_planner)

                elif len(ts) == 1:
                    planner.value = {
                        'lorawan': 'cell',
                        'lte': 'cell',
                        'wisun': 'graph',
                    }.get(ts[0])

                if selected_planner == 'mesh':
                    tech.disabled = True
                    limit.disabled = False
                    degree.disabled = False
                    sector.disabled = False
                    rank.disabled = True

                    for control in (limit, degree, sector, rank):
                        control.layout.display = ''

                    with (p / 'scenario.toml').open('rb') as stream:
                        mesh_spec = tomllib.load(stream)['mesh']

                    values = {
                        **mesh_spec,
                        **mesh_spec.get('network', {}),
                    }

                    initial = {
                        key: values[key]
                        for key in mesh_widgets
                    }

                    validate_mesh_options(initial)

                    for key, control in mesh_widgets.items():
                        control.value = initial[key]

                    mesh_box.layout.display = ''

                    print('poles.csv:', 'OK' if
                          (p / 'poles.csv').is_file()
                          else 'ausente')

                    print(
                        'Mesh: parâmetros carregados do scenario.toml e editáveis.'
                    )
                    apply.disabled = False
                else:
                    apply.disabled = False
                if not (p/'scenario.toml').is_file():
                    print('Falta scenario.toml. Use o ScenarioBuilder existente para este projeto ou carregue o TOML pronto. Depois atualize a lista.')
                print('nodes.csv:', 'OK' if (p/'nodes.csv').is_file() else 'ausente')
            except Exception as e: print(e)

    def reload_projects(*_, select=None):
        old = select or projects.value
        names=sorted(p.name for p in PROJECTS_DIR.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith('.'))
        projects.options=[('Selecione...',None)]+[(x,x) for x in names]
        projects.value=old if old in names else None
        inspect_project()

    def change_mode(*_):
        new_box.layout.display='' if mode.value=='new' else 'none'

    def create_project(_):
        with status:
            clear_output()
            try:
                s=name.value.strip()
                if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',s): raise ValueError('Nome inválido.')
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
                if not pending: raise ValueError('Selecione arquivos para carregar.')
                for f,d in pending:
                    if f.exists() or f.is_symlink(): raise FileExistsError(f'Não sobrescrevo {f.name}.')
                    if f.suffix=='.toml': tomllib.loads(d.decode('utf-8'))
                    else:
                        if not {'site_id','device_profile'} <= set(next(csv.reader(d.decode('utf-8-sig').splitlines()),[])): raise ValueError('CSV sem site_id/device_profile.')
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
                if not isinstance(source,str) or not source: raise ValueError('instances.source ausente.')
                src=(p/source).resolve()
                if not src.is_relative_to(p.resolve()) or not src.is_file(): raise ValueError('Arquivo instances.source inválido ou ausente.')
                from cisei_scenario_sdk.project_planner import (
                    resolve_project_planner,
                )

                selected_planner = resolve_project_planner(
                    p, requested=planner.value
                )

                if selected_planner == 'mesh':
                    from cisei_scenario_sdk.planning_guard import (
                        planning_access,
                    )

                    if not all(
                        math.isfinite(x) and x > 0
                        for x in [
                            timeout.value,
                            batch.value,
                            pool.value,
                        ]
                    ):
                        raise ValueError(
                            'Parametros operacionais invalidos.'
                        )

                    options = mesh_options()
                    validate_mesh_options(options)

                    if not math.isfinite(limit.value) or limit.value <= 0:
                        raise ValueError('Limite de distância inválido.')

                    if degree.value < 0:
                        raise ValueError('Degree inválido.')

                    with planning_access(p):
                        mesh_config = dict(
                            mesh_options=options,
                            limit_m=limit.value,
                            degree=degree.value or None,
                            sector_aware=sector.value,
                            path=p,
                            planner='mesh',
                            batch_size=batch.value,
                            geo_pool_size=pool.value,
                            geo_timeout=timeout.value,
                        )

                    config = mesh_config

                    print('Configuracao Mesh validada:', config)
                    print(
                        'Parâmetros editados serão utilizados nesta '
                        'execução, sem alterar o scenario.toml.'
                    )
                    return

                ts,_=detect(p)
                t=tech.value.strip().lower()
                if planner.value is None or not t: raise ValueError('Escolha tecnologia e planner.')
                if ts and t not in ts: raise ValueError('Tecnologia não declarada no TOML.')
                if not all(math.isfinite(x) and x>0 for x in [limit.value,timeout.value,batch.value,pool.value]) or degree.value<0 or not math.isfinite(rank.value) or rank.value<0: raise ValueError('Parâmetros numéricos inválidos.')
                config=dict(path=p,planner=planner.value,primary_tech=t,limit_m=limit.value,batch_size=batch.value,degree=degree.value or None,sector_aware=sector.value,rank_threshold=rank.value,geo_pool_size=pool.value,geo_timeout=timeout.value)
                print('Configuração confirmada:',config)
                print('Execute a próxima célula para abrir o projeto e construir candidatos.')
            except Exception as e: print('Configuração bloqueada:',e)

    def invalidate(*_):
        global config
        config=None

    new_box=w.HBox([name,create])
    advanced=w.Accordion(children=[w.VBox([degree,sector,rank,pool,timeout])]); advanced.set_title(0,'Parâmetros avançados (degree=0: padrão SDK)'); advanced.selected_index=None
    mode.observe(change_mode,names='value'); projects.observe(inspect_project,names='value')
    for widget in [tech,planner,limit,batch,degree,sector,rank,pool,timeout]: widget.observe(invalidate,names='value')
    for control in mesh_widgets.values():
        control.observe(invalidate, names='value')

    refresh.on_click(reload_projects); create.on_click(create_project); save_inputs.on_click(store_files); apply.on_click(confirm_config)
    # Recebe o projeto selecionado no Scenario Builder.
    from .notebook_intro import consume_planning_context

    planning_context = (
        intro.planning_context
        if intro is not None
        else consume_planning_context(WORKSPACE)
    )

    INITIAL_PROJECT = planning_context.get("project")

    change_mode(); reload_projects(select=INITIAL_PROJECT)
    if INITIAL_PROJECT and projects.value != INITIAL_PROJECT:
        with status:
            print('Projeto recebido não encontrado:', INITIAL_PROJECT)
    title = w.HTML(value="<h2>Planejamento de rede</h2>")

    _active_interface = w.VBox([
        title,
        mode,
        new_box,
        w.HBox([projects, refresh]),
        w.HBox([upload_nodes, upload_toml, save_inputs]),
        tech,
        planner,
        limit,
        batch,
        mesh_box,
        advanced,
        apply,
        status,
    ])

    _active_interface_intro = intro

    display(_active_interface)



def build_candidates():
    global active, candidates, client, geo, key, kwargs, project, scenario
    global _mesh_stage
    if config is None:
        raise RuntimeError('Confirme a configuração na interface primeiro.')
    # Snapshot: alterações na interface não afetam a sessão já aberta.
    active = dict(config)
    _mesh_stage = None

    if active["planner"] == "mesh":
        scenario = None
        candidates = None

    from cisei_scenario_sdk.planning_guard import planning_access

    with planning_access(active['path']):
        if geo is not None:
            geo.close_worker()
            geo = None
        client = PlanningClient('http://network-service:8080', workspace=str(WORKSPACE), timeout=active['geo_timeout'])
        project = PlanningProject(str(active['path']))
        from cisei_scenario_sdk.project_planner import (
            resolve_project_planner,
        )

        resolve_project_planner(
            active['path'],
            requested=active['planner'],
        )

        scenario = client.open_project(
            project,
            planner=active['planner'],
        )

        if active['planner'] == 'mesh':
            print('===== BUSCA DE REPETIDORES MESH =====')

            scenario.add_repeaters(
                geo_base_url='http://features:8080',
                **active.get('mesh_options', {}),
            )

            _mesh_stage = "repeaters_ready"

            print('===== CONSTRUCAO DE CANDIDATOS =====')

            mesh_candidate_options = {
                key: active[key]
                for key in ('limit_m', 'degree', 'sector_aware')
                if key in active and active[key] is not None
            }

            print(
                'Parâmetros de candidatos:',
                mesh_candidate_options,
            )

            candidates = scenario.build_candidate_edges(
                **mesh_candidate_options
            )

            _mesh_stage = "candidates_ready"

            scenario.show_network(kind='candidate')

            return

        kwargs = dict(planner=active['planner'], primary_tech=active['primary_tech'], limit_m=active['limit_m'])
        for key in ('degree','sector_aware'):
            if active[key] is not None: kwargs[key]=active[key]
        if active['planner']=='graph':
            print('Atenção: confirme no backend GraphPlanner se limit_m/degree são aplicados; a interface não altera regras do TOML.')
        candidates = scenario.build_candidate_edges(**kwargs)
        plot_network(scenario.export_result(), kind='candidate', save_path=project.path / 'candidate_network.html');


def show_mesh_study(iteration, *, attempt, kind):
    """Visualiza um estudo de repetidores da sessao Mesh ativa."""

    current = globals().get("scenario")
    current_config = globals().get("active") or {}

    if current is None:
        raise RuntimeError(
            "Abra uma sessao de planejamento primeiro."
        )

    if current_config.get("planner") != "mesh":
        raise RuntimeError(
            "Estudos Mesh exigem uma sessao Mesh."
        )

    _require_mesh_stage(
        "repeaters_ready",
        "candidates_ready",
        "metrics_ready",
        "solved",
        "pruned",
        "saved",
    )

    if type(iteration) is not int or iteration < 1:
        raise ValueError("Iteracao deve ser um inteiro positivo.")

    if type(attempt) is not int or attempt < 1:
        raise ValueError("Tentativa deve ser um inteiro positivo.")

    if kind not in ("candidate", "final"):
        raise ValueError("Kind deve ser candidate ou final.")

    return current.show_mesh_study(
        iteration,
        attempt=attempt,
        kind=kind,
    )


def inspect_candidates():
    global FeaturesNotebook, candidate_links, candidate_panel, geo
    from cisei_features_sdk.notebook import FeaturesNotebook

    geo = FeaturesNotebook("http://features:8080")
    candidate_links = scenario.get_candidate_links()
    if active.get("planner") == "mesh":
        from ..mesh_inspection import show_mesh_link_browser

        candidate_panel = show_mesh_link_browser(
            scenario,
            geo,
            candidate_links,
            kind="candidate",
        )
    else:
        candidate_panel = scenario.show_link_browser(geo, candidate_links)



def compute_metrics():
    global display, inicio, metrics, progresso_lote, time
    global _mesh_stage
    #metrics = scenario.compute_metrics()
    from IPython.display import display
    import time

    inicio = time.monotonic()

    def progresso_lote(progress):
        print(
            f"[{time.monotonic() - inicio:8.1f}s] "
            f"Progresso do lote: {progress}",
            flush=True,
        )

    if active["planner"] == "mesh":
        _require_mesh_stage("candidates_ready")

        metrics = scenario.compute_metrics(
            geo_base_url="http://features:8080",
            geo_timeout=active["geo_timeout"],
            geo_pool_size=active["geo_pool_size"],
            batch_size=active["batch_size"],
            on_batch=progresso_lote,
        )

        _mesh_stage = "metrics_ready"

        scenario.show_metrics()
        return

    metrics = scenario.compute_metrics(
        geo_timeout=active["geo_timeout"],
        geo_pool_size=active["geo_pool_size"],
        batch_size=active["batch_size"],
        on_batch=progresso_lote,
    )
    scenario.show_metrics()



def solve():
    global solution, _mesh_stage

    if active["planner"] == "mesh":
        _require_mesh_stage("metrics_ready")

        solution = scenario.solve()

        _mesh_stage = "solved"
        return

    solution = scenario.solve()



def evaluate_and_save():
    global _mesh_stage

    if active["planner"] == "mesh":
        _require_mesh_stage("solved", "pruned")

        if _mesh_stage == "solved":
            print("===== REMOCAO DE REPETIDORES NAO UTILIZADOS =====")

            scenario.remove_unused_repeaters()

            _mesh_stage = "pruned"

        print("===== SALVAMENTO DO RESULTADO MESH =====")

        scenario.save_result()

        _mesh_stage = "saved"
        return

    scenario.show_evaluation(rank_threshold=active["rank_threshold"])
    scenario.save_result(rank_threshold=active["rank_threshold"])



def show_saved_network():
    global saved_result

    if active["planner"] == "mesh":
        _require_mesh_stage("saved")

    saved_result = scenario.load_result()

    if active["planner"] == "mesh":
        scenario.show_network()
        return

    plot_network(saved_result, kind="final", save_path=project.path / "solution_network.html");



def inspect_solution():
    global solution_links, solution_panel
    solution_links = scenario.get_solution_links()
    if active.get("planner") == "mesh":
        from ..mesh_inspection import show_mesh_link_browser

        solution_panel = show_mesh_link_browser(
            scenario,
            geo,
            solution_links,
            kind="final",
        )
    else:
        solution_panel = scenario.show_link_browser(geo, solution_links)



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
            f"Raio: {radius:8.0f} m | "
            f"Candidatos: {len(rows):6d} | "
            f"Associacoes: {flow:4d}/{required}",
            flush=True,
        )

        return flow


    print("===== BUSCA DO RAIO MINIMO =====")

    low = 0
    high = math.ceil(float(distances.max()))

    assert test_radius(high) == required, (
        "Capacidade integral geometricamente inviavel"
    )

    while high - low > 1:

        mid = (low + high) // 2

        if test_radius(mid) == required:
            high = mid
        else:
            low = mid

    minimum_radius = high

    print("\n===== RESULTADO =====")

    print("Raio minimo:", minimum_radius, "m")
    print("Capacidade por GW:", CAPACITY)
    print("Redundancia:", REDUNDANCY)
    print("Associacoes requeridas:", required)

    test_radius(minimum_radius)
    return minimum_radius
