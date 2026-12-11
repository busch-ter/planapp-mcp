"""Disponibilizacao dos exemplos didaticos do Scenario SDK."""

from __future__ import annotations

import fcntl
import os
import shutil
import tempfile

from importlib.resources import files
from pathlib import Path


TECHNOLOGY_SUFFIXES = {
    "lte": "LTE",
    "lorawan": "LoRaWAN",
    "wisun": "WiSUN",
    "fhss": "FHSS",
}

SUPPORTED_EXAMPLE_TECHNOLOGIES = tuple(
    TECHNOLOGY_SUFFIXES
)


def selected_technologies(
    technology: str | None = None,
) -> tuple[str, ...]:
    """Retorna as tecnologias solicitadas.

    None representa ausencia de selecao inicial.
    """

    if technology is None:
        return SUPPORTED_EXAMPLE_TECHNOLOGIES

    if not isinstance(technology, str):
        raise ValueError("Tecnologia invalida.")

    if technology not in TECHNOLOGY_SUFFIXES:
        raise ValueError(
            f"Tecnologia nao suportada: {technology!r}"
        )

    return (technology,)


def example_filenames(
    technology: str,
) -> tuple[str, str]:
    """Retorna os dois nomes oficiais de uma tecnologia."""

    selected_technologies(technology)

    suffix = TECHNOLOGY_SUFFIXES[technology]

    return (
        f"CISEI_Exemplo_Geracao_nodes_{suffix}.pdf",
        f"CISEI_Exemplo_Geracao_scenario_{suffix}.pdf",
    )


def _load_documents(
    technologies: tuple[str, ...],
) -> dict[str, dict[str, bytes]]:
    """Carrega e verifica os recursos antes de escrever."""

    resource_root = files(
        "cisei_scenario_sdk"
    ).joinpath("resources", "examples")

    documents = {}

    for technology in technologies:

        documents[technology] = {}

        for filename in example_filenames(technology):

            resource = resource_root.joinpath(
                technology,
                filename,
            )

            if not resource.is_file():
                raise FileNotFoundError(
                    f"Exemplo ausente no SDK: "
                    f"{technology}/{filename}"
                )

            content = resource.read_bytes()

            if not content.startswith(b"%PDF-"):
                raise ValueError(
                    f"Recurso PDF invalido: "
                    f"{technology}/{filename}"
                )

            documents[technology][filename] = content

    return documents


def _check_destination(destination: Path) -> None:
    """Impede substituicao de qualquer destino existente."""

    if destination.is_symlink() or destination.exists():
        raise FileExistsError(
            f"Diretorio de exemplos ja existente: "
            f"{destination}"
        )


def install_project_examples(
    project_root: str | Path,
    technology: str | None = None,
) -> tuple[Path, ...]:
    """Instala exemplos em um projeto recem-criado.

    O diretorio do projeto deve existir.

    Nao altera diretorios de exemplos existentes.
    A publicacao utiliza staging no mesmo filesystem.
    """

    technologies = selected_technologies(technology)

    project = Path(project_root)

    if project.is_symlink() or not project.is_dir():
        raise ValueError(
            f"Diretorio de projeto invalido: {project}"
        )

    project = project.resolve()

    destination = project / "examples"

    _check_destination(destination)

    documents = _load_documents(technologies)

    # Bloqueio cooperativo sobre o diretorio do projeto.
    # Nao cria arquivos adicionais de lock.
    directory_fd = os.open(
        project,
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
    )

    staging = None

    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX)

        _check_destination(destination)

        staging = Path(
            tempfile.mkdtemp(
                prefix=".examples_staging.",
                dir=project,
            )
        )

        for tech, resources in documents.items():

            tech_directory = staging / tech
            tech_directory.mkdir()

            for filename, content in resources.items():

                target = tech_directory / filename

                with target.open("xb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())

                if target.read_bytes() != content:
                    raise IOError(
                        f"Falha na verificacao: {target}"
                    )

        # Reserva o destino sem permitir sobrescrita.
        destination.mkdir(exist_ok=False)

        # Publica a arvore preparada sobre o diretorio
        # vazio reservado exclusivamente nesta operacao.
        try:
            staging.rename(destination)

        except BaseException:
            # Remove somente a reserva vazia.
            # Nunca remove conteudo de terceiros.
            try:
                destination.rmdir()
            except OSError:
                pass

            raise

        staging = None

        os.fsync(directory_fd)

        return tuple(
            destination / tech / filename
            for tech in technologies
            for filename in example_filenames(tech)
        )

    finally:

        try:
            if staging is not None:
                shutil.rmtree(staging)
        finally:
            os.close(directory_fd)
