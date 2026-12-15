"""Link inspection using the appropriate Mesh topology."""

from copy import deepcopy
from typing import Any


class MeshInspectionAdapter:
    """Adapt Mesh topology to the official link inspection API."""

    def __init__(self, scenario: Any, *, kind: str):
        if kind not in ("candidate", "final"):
            raise ValueError(
                f"Invalid Mesh inspection kind: {kind!r}"
            )

        self.scenario = scenario
        self.kind = kind

    def export_scenario(self) -> dict[str, Any]:
        if self.kind == "candidate":
            payload = self.scenario.mesh_preparation
            topology_key = "expanded_scenario"
        else:
            payload = self.scenario.result
            topology_key = "solution_scenario"

        if not isinstance(payload, dict):
            raise RuntimeError(
                f"Mesh topology unavailable: {self.kind}"
            )

        network = payload.get("mesh_network")

        if not isinstance(network, dict):
            raise RuntimeError(
                "Mesh network data unavailable."
            )

        topology = network.get(topology_key)

        if (
            not isinstance(topology, dict)
            or not isinstance(topology.get("sites"), list)
            or not topology["sites"]
        ):
            raise RuntimeError(
                f"Invalid or unavailable Mesh topology: "
                f"{topology_key}"
            )

        return deepcopy(topology)

    def link(self, geo, src_interface, dst_interface):
        from cisei_planning_sdk.link_browser import prepare_link

        return prepare_link(
            self,
            geo,
            src_interface,
            dst_interface,
        )


def show_mesh_link_browser(
    scenario: Any,
    geo: Any,
    edges: list[dict[str, Any]],
    *,
    kind: str,
) -> Any:
    """Display the official panel with the correct Mesh topology."""

    from cisei_planning_sdk.link_panel import LinkInspectionPanel

    adapter = MeshInspectionAdapter(scenario, kind=kind)

    # Validate topology before opening the panel.
    adapter.export_scenario()

    panel = LinkInspectionPanel(adapter, geo, edges)
    panel.show()

    return panel
