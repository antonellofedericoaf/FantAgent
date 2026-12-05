"""Start the same bounded workflow used by the dashboard."""
from typing import Optional
import typer
from rich.console import Console
from app.services.import_automation_service import ImportAutomationService


def refresh_all(
    season: Optional[str] = typer.Option(None, "--season", help="Vuoto: stagione corrente."),
    sources: str = typer.Option("api_football,sofascore,diretta,probable_lineups", "--sources", help="Fonti separate da virgola; aggiungi fantacalcio se desiderato."),
    days: int = typer.Option(7, "--days", min=1, max=30),
    event_limit: int = typer.Option(3, "--event-limit", min=1, max=10),
    max_requests: int = typer.Option(7500, "--max-requests", min=10, max=7500),
):
    """Aggiorna insieme le fonti selezionate, senza recupero massivo dello storico."""
    try:
        result = ImportAutomationService().launch({"sources":[s.strip() for s in sources.split(",") if s.strip()],
            "days":days,"event_limit":event_limit,"max_requests":max_requests},season)
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error
    Console().print(f"Import avviato: {result['id']}. Avanzamento e log nella pagina Importazioni.")
