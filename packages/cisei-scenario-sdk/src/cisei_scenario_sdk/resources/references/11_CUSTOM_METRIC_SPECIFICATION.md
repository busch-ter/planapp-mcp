# 11 — Custom metric specification

Status: Implemented contract, reviewed against network-service
metric_compiler.py and bundled examples on 2026-11-26.
Examples are illustrative, not scenario defaults or calibrated RF models.

## Responsibility

Translate explicit engineering requirements into a metric specification.

Do not ask the technician for programming syntax when the documented
contract suffices.

Do not invent physical parameters, calibration coefficients, thresholds
or propagation terms. Ask only for missing engineering decisions.

Expression names are local computational identifiers, not new engineering
parameters.

Do not execute planning during scenario construction.

## Scenario representation

`metrics.<tech>` is a mapping containing `spec`.

For an inline custom metric, `spec` is a nonempty string containing the
complete TOML or JSON specification, not a nested scenario table.

The SDK also supports local metric files as documented in the scenario
format. Prefer inline when requested.

Example outer TOML:

```toml
[metrics.lorawan]
spec = '''
version = 1
result = "metric"
[expressions]
metric = "1.0 + features.dist_m / params.distance_scale_m"
[parameters]
distance_scale_m = 1000.0
'''
```

The technology and scale above are illustrative only.

## Compiler contract

- `version`: conventionally 1; defaults to 1 in the parser.
  The inspected compiler does not enforce a version value.

- `expressions`: required nonempty mapping of identifier names
  to nonempty expression strings.

- `result`: required name of a declared expression.

- `parameters`: optional mapping of identifiers to finite numeric
  values, excluding booleans. Reference them as `params.<name>`.

- Names must be valid identifiers and cannot start with underscore.

- Expression names cannot collide with approved functions,
  feature paths or reserved names.

- Reserved names include `params`, `features`, `terrain`,
  `vegetation`, `buildings`, `terrain_peak`, `tx`, and `rx`.

- Expressions may reference other expressions by name.

- Dependencies are automatically ordered.

- Cycles are rejected even in unused expressions.

- Only dependencies needed for the result are evaluated.

- Expressions are limited to 4000 characters and a validator
  budget of 200 AST nodes.

## Approved variables

Use the following propagation paths with the `features.` prefix
for the nested feature record.

The compiler also accepts the same paths without that prefix,
but resolves them against the outer record.

These are not automatic aliases or fallbacks.

| Path suffix | Meaning |
|---|---|
| fspl | Free-space path loss, dB |
| delta_diffra | Additional diffraction loss, dB |
| dist_m | Link distance, metres |
| freq_mhz | Frequency, MHz |
| terrain.core | Terrain core obstruction feature |
| terrain.fresnel | Terrain Fresnel obstruction feature |
| terrain.boundary | Terrain boundary obstruction feature |
| vegetation.core | Vegetation core feature |
| vegetation.fresnel | Vegetation Fresnel feature |
| vegetation.boundary | Vegetation boundary feature |
| buildings.core | Building core feature |
| buildings.fresnel | Building Fresnel feature |
| buildings.boundary | Building boundary feature |
| terrain_peak.count | Number of terrain peaks |
| terrain_peak.vv_0 | First terrain peak v_v value |
| terrain_peak.vv_1 | Second terrain peak v_v value |
| terrain_peak.vv_2 | Third terrain peak v_v value |
| terrain_peak.d_norm_0 | First normalized peak position |
| terrain_peak.d_norm_1 | Second normalized peak position |
| terrain_peak.d_norm_2 | Third normalized peak position |
| max_obstruction_angle_rad | Maximum obstruction angle, radians |
| tx_rx_elevation_angle_rad | Terminal elevation angle, radians |
| tx_near_terminal_clearance_m | TX near-terminal clearance, metres |
| rx_near_terminal_clearance_m | RX near-terminal clearance, metres |

The bundled LTE example describes delta_diffra as terrain-only
diffraction.

Do not infer exact units or physical definitions of regional
obstruction features or v_v from their names alone.
Consult the feature producer when necessary.

Peak values resolve from `terrain_peaks_vv`.

Absent peak indices return zero, while malformed existing peaks
fail. A missing peak list is treated as empty.

### Terminal variables

| Variable | Meaning |
|---|---|
| tx.pw | Transmit power, dBm |
| tx.ant_gain | Transmitter antenna gain, dBi |
| rx.ant_gain | Receiver antenna gain, dBi |
| tx.ant_height | Transmitter antenna height |
| rx.ant_height | Receiver antenna height |
| tx.ant_type | Transmitter antenna type |
| rx.ant_type | Receiver antenna type |

There is no `rx.pw`.

Reverse-direction power must be supplied explicitly if required.

Do not assume reciprocal directional gains or losses without
engineering justification.

## Expression language

Supported arithmetic operators:

- Addition: +
- Subtraction: -
- Multiplication: *
- Division: /
- Exponentiation: **
- Unary plus and minus.

Supported comparisons:

- ==
- !=
- <
- <=
- >
- >=

Supported conditional expression:

    a if condition else b

Numeric, Boolean and string literals are accepted, but evaluated
expressions must produce finite numeric results, not booleans.

Numeric constants become floats.

### Approved functions

| Function | Meaning |
|---|---|
| abs(x) | Absolute value |
| min(...) | Minimum |
| max(...) | Maximum |
| sqrt(x) | Square root |
| log(x) | Natural logarithm |
| log10(x) | Base-10 logarithm |
| log1p(x) | Natural logarithm of 1+x |
| exp(x) | Exponential |
| tanh(x) | Hyperbolic tangent |
| relu(x) | Maximum of zero and x |
| clip(x, lower, upper) | Limit x to an interval |
| sigmoid(x) | Logistic sigmoid |
| softplus(x) | Softplus function |
| eq(a,b) | Equality returning numeric 0 or 1 |
| ne(a,b) | Inequality returning numeric 0 or 1 |

For clip, the lower bound must not exceed the upper bound.

Only approved direct positional function calls are allowed.

Unsupported constructs include:

- Keyword arguments.
- Arbitrary Python calls.
- Indexing.
- Containers.
- Imports.
- Assignments.
- Logical and/or/not.
- Modulo.
- Floor division.

## Runtime and validation

Unknown variables, unsupported syntax and cyclic dependencies
fail compilation.

Referenced features must exist and be finite numbers or strings.
Boolean feature values are rejected.

References are resolved before evaluation of each expression,
including references in conditional branches.

Arithmetic and domain errors can fail at runtime.

Intermediate expressions may be negative.

The final metric must be finite and nonnegative.
Zero is accepted by this compiler.

Compilation does not prove availability of runtime features
or planning feasibility.

A high finite cost is not automatic edge pruning.
Acceptance depends on planner policy.

Do not claim compilation or runtime testing unless performed.

## Example: translating a link budget

Illustrative technician requirement:

Add nonnegative free-space and diffraction losses.

Subtract them and 3 dB system loss from transmit power plus
both antenna gains.

Compare received power with -132 dBm sensitivity and reserve
10 dB fading margin.

Cost is 2 at zero remaining margin, decreases by one per
10 dB improvement, and never falls below 1.

These values are example inputs, not defaults.

The corresponding metric specification is:

```toml
version = 1
result = "metric"

[expressions]
path_loss_db = "max(0.0, features.fspl) + max(0.0, features.delta_diffra)"
rx_power_dbm = "tx.pw + tx.ant_gain + rx.ant_gain - path_loss_db - params.system_loss_db"
margin_db = "rx_power_dbm - params.required_rx_dbm - params.fade_margin_db"
metric = "max(1.0, 2.0 - margin_db / params.db_per_cost)"

[parameters]
required_rx_dbm = -132.0
system_loss_db = 3.0
fade_margin_db = 10.0
db_per_cost = 10.0
```

At remaining margins of -10, 0, 5 and 10 dB, costs are
3, 2, 1.5 and 1 respectively.

No additional vegetation or building loss is implied.

## Source references

- `cisei_lib/planners/metric_compiler.py`:
  FEATURE_PATHS, SAFE_FUNCTIONS, parser, AST validator,
  feature resolver, CompiledMetric and compile_metric_spec.

- `examples/metrics/custom_metric.toml`
- `examples/metrics/gain_aware_metric.toml`
- `examples/metrics/e08_copel.toml`
- `examples/metrics/lte450_link_margin.toml`
- `examples/metrics/wisun_link_margin.toml`

- `cisei_lib/resources/metrics/default_metric.toml`
- `cisei_lib/resources/metrics/loss_metric.toml`
- `cisei_lib/resources/metrics/lte_tower_node_metric.toml`
- `cisei_lib/resources/metrics/top_peak_metric.toml`
