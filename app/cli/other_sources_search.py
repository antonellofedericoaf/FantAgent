import json

import typer
from rich.console import Console

from app.services.other_source_discovery_service import (
    OtherSourceDiscoveryService,
)


console = Console()


def other_sources_search(
    match_id: int,
    limit: int = typer.Option(6, "--limit", min=1, max=10),
):
    """Cerca fonti alternative e salva bozze verificabili."""
    result = OtherSourceDiscoveryService().discover(
        match_id=match_id,
        limit=limit,
        progress=console.print,
    )
    console.print_json(json.dumps(
        result, ensure_ascii=False, default=str
    ))
