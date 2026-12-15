"""Persistencia recuperavel de mapeamentos de nodes.csv aprovados."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import fcntl

from contextlib import contextmanager
from pathlib import Path


TRANSACTION = ".nodes_transaction"
LOCK = ".nodes_transaction.lock"

FILES = (
    "nodes_config.toml",
    "nodes.csv",
)


class NodesTransactionError(RuntimeError):
    """Transacao inconsistente ou recuperacao bloqueada."""


def _digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise NodesTransactionError(
            f"Arquivo transacional invalido: {path.name}"
        )

    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for chunk in iter(
            lambda: stream.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def _sync_directory(path: Path) -> None:
    fd = os.open(
        path,
        os.O_RDONLY | os.O_DIRECTORY,
    )

    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _sync_file(path: Path) -> None:
    with path.open("rb") as stream:
        os.fsync(stream.fileno())


@contextmanager
def _locked(project: Path):

    project.mkdir(parents=True, exist_ok=True)

    fd = os.open(
        project / LOCK,
        os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW,
        0o600,
    )

    try:
        fcntl.flock(fd, fcntl.LOCK_EX)

        provenance = project / "nodes_inventory.json"
        nodes = project / "nodes.csv"

        if provenance.exists() or provenance.is_symlink():
            if (
                provenance.is_symlink()
                or not provenance.is_file()
                or nodes.is_symlink()
                or not nodes.is_file()
            ):
                raise NodesTransactionError(
                    "Generated inventory publication is incomplete "
                    "or unsafe. Explicit recovery is required."
                )

        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _source_snapshot(
    project: Path,
    config_path: Path,
) -> dict[str, str]:

    from .nodes_config_loader import load_generic_config
    from .nodes_source_generic import _resolve_source

    data = project / "data"

    if data.is_symlink() or not data.is_dir():
        raise NodesTransactionError(
            "Diretorio data invalido."
        )

    config = load_generic_config(config_path)

    return {
        source.file: _digest(
            _resolve_source(data, source.file)
        )
        for source in config.sources
    }


def _check_destinations(
    project: Path,
    expected: dict[str, str],
) -> None:

    data_config = (
        project / "data" / "nodes_config.toml"
    )

    if data_config.exists() or data_config.is_symlink():
        raise NodesTransactionError(
            "Configuracao existente em data protegida."
        )

    for name in FILES:
        destination = project / name

        if destination.is_symlink():
            raise NodesTransactionError(
                f"Link simbolico protegido: {name}"
            )

        if destination.exists():
            if _digest(destination) != expected[name]:
                raise NodesTransactionError(
                    f"Arquivo definitivo divergente: {name}"
                )


def _publish(
    source: Path,
    destination: Path,
    expected: str,
) -> None:

    if _digest(source) != expected:
        raise NodesTransactionError(
            "Conteudo transacional alterado."
        )

    if destination.is_symlink():
        raise NodesTransactionError(
            "Destino simbolico protegido."
        )

    if not destination.exists():

        fd, name = tempfile.mkstemp(
            prefix=f".{destination.name}.publish.",
            suffix=".tmp",
            dir=destination.parent,
        )

        temporary = Path(name)

        try:
            with os.fdopen(fd, "wb") as output:
                with source.open("rb") as input_stream:
                    shutil.copyfileobj(
                        input_stream,
                        output,
                        length=1024 * 1024,
                    )

                output.flush()
                os.fsync(output.fileno())

            if _digest(temporary) != expected:
                raise NodesTransactionError(
                    "Copia de publicacao divergente."
                )

            try:
                os.link(temporary, destination)
            except FileExistsError:
                pass

            if _digest(destination) != expected:
                raise NodesTransactionError(
                    f"Destino divergente: {destination.name}"
                )

            _sync_directory(destination.parent)

        finally:
            temporary.unlink(missing_ok=True)

    if _digest(destination) != expected:
        raise NodesTransactionError(
            f"Destino divergente: {destination.name}"
        )

    _sync_directory(destination.parent)



def _load_manifest(path: Path) -> dict:

    import re

    def valid_digest(value):
        return (
            isinstance(value, str)
            and re.fullmatch(
                r"[0-9a-f]{64}",
                value,
            ) is not None
        )

    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError("Manifesto ausente ou simbolico")

        if path.stat().st_size > 4 * 1024 * 1024:
            raise ValueError("Manifesto excede limite")

        def unique_keys(pairs):
            result = {}

            for key, value in pairs:
                if key in result:
                    raise ValueError("Chave duplicada")

                result[key] = value

            return result

        manifest = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=unique_keys,
        )

        if not isinstance(manifest, dict):
            raise ValueError("Estrutura invalida")

        if set(manifest) != {
            "version",
            "approved",
            "sources",
            "files",
        }:
            raise ValueError("Campos invalidos")

        if (
            type(manifest["version"]) is not int
            or manifest["version"] != 1
            or manifest["approved"] is not True
        ):
            raise ValueError("Versao ou aprovacao invalida")

        files = manifest["files"]
        sources = manifest["sources"]

        if (
            not isinstance(files, dict)
            or set(files) != set(FILES)
            or not all(
                valid_digest(value)
                for value in files.values()
            )
        ):
            raise ValueError("Arquivos invalidos")

        if (
            not isinstance(sources, dict)
            or not sources
        ):
            raise ValueError("Fontes invalidas")

        for name, digest in sources.items():

            relative = Path(name)

            if (
                not name
                or relative.is_absolute()
                or ".." in relative.parts
                or not valid_digest(digest)
            ):
                raise ValueError("Identidade de fonte invalida")

        return manifest

    except (
        OSError,
        ValueError,
        TypeError,
        UnicodeError,
        RecursionError,
    ) as exc:

        raise NodesTransactionError(
            "Manifesto transacional invalido. "
            "Nenhum arquivo foi descartado."
        ) from exc


def _recover_locked(project: Path) -> bool:

    from .nodes_compiler import NodesCompiler

    transaction = project / TRANSACTION

    if transaction.is_symlink():
        raise NodesTransactionError(
            "Diretorio transacional simbolico."
        )

    if not transaction.exists():
        return False

    poles_pending = project / ".poles_transaction"
    if poles_pending.exists() or poles_pending.is_symlink():
        raise NodesTransactionError(
            "Pending pole transaction requires recovery."
        )

    if not transaction.is_dir():
        raise NodesTransactionError(
            "Registro transacional invalido."
        )

    manifest = _load_manifest(
        transaction / "manifest.json"
    )

    expected = manifest["files"]

    for name in FILES:
        if _digest(transaction / name) != expected[name]:
            raise NodesTransactionError(
                f"Arquivo transacional divergente: {name}"
            )

    if _source_snapshot(
        project,
        transaction / "nodes_config.toml",
    ) != manifest["sources"]:

        raise NodesTransactionError(
            "Fontes alteradas apos aprovacao."
        )

    # Valida novamente o CSV preparado.
    NodesCompiler(transaction).read_csv(
        transaction / "nodes.csv"
    )

    # Verifica ambos os destinos antes de publicar qualquer um.
    _check_destinations(project, expected)

    for name in FILES:
        _publish(
            transaction / name,
            project / name,
            expected[name],
        )

    _check_destinations(project, expected)

    # Retira atomicamente o registro ativo antes da limpeza.
    # Uma interrupcao durante a limpeza nao impede a retomada.
    retired = Path(
        tempfile.mkdtemp(
            prefix=".nodes_completed.",
            dir=project,
        )
    )

    retired.rmdir()

    os.rename(transaction, retired)

    _sync_directory(project)

    shutil.rmtree(retired)

    _sync_directory(project)

    return True


def recover_nodes_transaction(project_path) -> bool:

    project = Path(project_path).resolve()

    transaction = project / TRANSACTION

    if not transaction.exists() and not transaction.is_symlink():
        return False

    with _locked(project):
        return _recover_locked(project)


def commit_approved_mapping(
    project_path,
    *,
    config_text: str,
    source_snapshot: dict[str, str],
) -> str:

    from .nodes_compiler import NodesCompiler
    from .nodes_source_generic import _resolve_source

    project = Path(project_path).resolve()

    with _locked(project):

        poles_pending = project / ".poles_transaction"
        if poles_pending.exists() or poles_pending.is_symlink():
            raise NodesTransactionError(
                "Pending pole transaction requires recovery."
            )

        transaction = project / TRANSACTION

        if transaction.exists() or transaction.is_symlink():
            raise NodesTransactionError(
                "Existe uma transacao pendente de recuperacao."
            )

        for path in (
            project / "nodes.csv",
            project / "nodes_config.toml",
            project / "data" / "nodes_config.toml",
        ):
            if path.exists() or path.is_symlink():
                raise NodesTransactionError(
                    f"Arquivo existente protegido: {path.name}"
                )

        staging = Path(
            tempfile.mkdtemp(
                prefix=".nodes_staging.",
                dir=project,
            )
        )

        registered = False

        try:
            config = staging / "nodes_config.toml"

            config.write_text(
                config_text,
                encoding="utf-8",
            )

            _sync_file(config)

            if _source_snapshot(
                project,
                config,
            ) != source_snapshot:

                raise NodesTransactionError(
                    "Fontes modificadas apos a proposta."
                )

            staged_data = staging / "data"
            staged_data.mkdir()

            # Copia exclusivamente as fontes aprovadas.
            for name, expected in source_snapshot.items():

                original = _resolve_source(
                    project / "data",
                    name,
                )

                target = staged_data / name

                target.parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                shutil.copyfile(original, target)

                if _digest(target) != expected:
                    raise NodesTransactionError(
                        "Fonte modificada durante a copia."
                    )

            compiler = NodesCompiler(staging)

            compiler.prepare_output(
                overwrite_existing=False,
            )

            compiler.read_csv(
                staging / "nodes.csv"
            )

            if _source_snapshot(
                project,
                config,
            ) != source_snapshot:

                raise NodesTransactionError(
                    "Fontes modificadas durante a compilacao."
                )

            # As copias das fontes nao precisam permanecer
            # no registro transacional.
            shutil.rmtree(staged_data)

            manifest = {
                "version": 1,
                "approved": True,
                "sources": dict(source_snapshot),
                "files": {
                    name: _digest(staging / name)
                    for name in FILES
                },
            }

            manifest_path = staging / "manifest.json"

            manifest_path.write_text(
                json.dumps(
                    manifest,
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                encoding="utf-8",
            )

            for name in (*FILES, "manifest.json"):
                _sync_file(staging / name)

            _sync_directory(staging)

            # Registro atomico da transacao aprovada.
            os.rename(staging, transaction)

            registered = True

            _sync_directory(project)

            _recover_locked(project)

            return manifest["files"]["nodes.csv"]

        finally:
            # Uma transacao registrada nunca e descartada
            # automaticamente em caso de falha.
            if not registered and staging.exists():
                shutil.rmtree(staging)
