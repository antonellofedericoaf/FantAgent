import typer


def web(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8000, "--port", min=1, max=65535),
    reload: bool = typer.Option(False, "--reload"),
):
    """Avvia la dashboard web locale."""

    import uvicorn
    from app.web.access_log import logging_config

    uvicorn.run(
        "app.web.main:app",
        host=host,
        port=port,
        reload=reload,
        log_config=logging_config(),
    )
