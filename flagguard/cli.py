
import typer
from rich.console import Console
from rich.table import Table

from .config import FlagGuardConfig
from .service import FlagGuardService
from .exceptions import FlagGuardError
from .safety import (
    requires_strong_confirmation,
    validate_strong_confirmation,
)

app = typer.Typer(
    name="flagguard",
    help="A safety-first CLI for managing Flagsmith feature flags.",
    no_args_is_help=True,
)

console = Console()


def get_service() -> FlagGuardService:
    config = FlagGuardConfig.from_env()
    return FlagGuardService(
        client=config.get_client(),
        project_id=config.project_id,
    )


@app.command()
def doctor():
    """Check FlagGuard configuration and Flagsmith connectivity."""
    try:
        service = get_service()
        status = service.get_status()

        if status["connected"]:
            console.print("[green]✓ Flagsmith connection successful[/green]")
        else:
            console.print("[red]✗ Flagsmith is unreachable[/red]")
            raise typer.Exit(1)

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {exc}[/red]")
        raise typer.Exit(1)


@app.command()
def environments():
    """List project environments."""
    try:
        service = get_service()
        table = Table(title="Flagsmith Environments")
        table.add_column("ID")
        table.add_column("Environment")

        for env in service.list_environments():
            table.add_row(str(env["id"]), env["name"])

        console.print(table)

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {exc}[/red]")
        raise typer.Exit(1)


@app.command()
def flags():
    """List project feature flags."""
    try:
        service = get_service()
        table = Table(title="Feature Flags")
        table.add_column("ID")
        table.add_column("Feature")

        for flag in service.list_flags():
            table.add_row(str(flag["id"]), flag["name"])

        console.print(table)

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {exc}[/red]")
        raise typer.Exit(1)


@app.command()
def get(environment: str, feature: str):
    """Inspect a feature flag in an environment."""
    try:
        result = get_service().get_flag(environment, feature)

        console.print(f"Environment: {result['environment']}")
        console.print(f"Feature: {result['feature']}")
        console.print(f"Enabled: {result['enabled']}")

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {exc}[/red]")
        raise typer.Exit(1)


def change_flag(environment: str, feature: str, enabled: bool):
    try:
        service = get_service()
        current = service.get_flag(environment, feature)

        if current["enabled"] == enabled:
            console.print("[yellow]Flag already has the requested state.[/yellow]")
            return

        console.print(f"\nEnvironment: {environment}")
        console.print(f"Feature: {feature}")
        console.print(f"Current state: {current['enabled']}")
        console.print(f"Requested state: {enabled}")

        if environment.casefold() == "production":
            console.print(
                "[bold red]WARNING: You are changing a Production flag.[/bold red]"
            )

        if requires_strong_confirmation(environment):
            confirmation = typer.prompt(
                "Production is protected. Type 'Production' to confirm"
            )

            if not validate_strong_confirmation(environment, confirmation):
                console.print("[yellow]Incorrect confirmation. Change cancelled.[/yellow]")
                raise typer.Exit()
        else:
            if not typer.confirm("Apply this change?"):
                console.print("[yellow]Cancelled.[/yellow]")
                raise typer.Exit()

        result = service.set_flag_state(environment, feature, enabled)

        if result["verified"]:
            console.print("[green]✓ Change verified successfully.[/green]")

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {exc}[/red]")
        raise typer.Exit(1)


@app.command()
def enable(environment: str, feature: str):
    """Enable a feature flag."""
    change_flag(environment, feature, True)


@app.command()
def disable(environment: str, feature: str):
    """Disable a feature flag."""
    change_flag(environment, feature, False)


if __name__ == "__main__":
    app()
