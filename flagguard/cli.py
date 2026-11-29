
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
from .audit import AuditLogger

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
            try:
                event = AuditLogger().log_change(
                    environment=environment,
                    feature=feature,
                    previous_state=current["enabled"],
                    new_state=result["enabled"],
                    verified=result["verified"],
                )
                console.print("[green]✓ Change verified and audit record saved.[/green]")
                console.print(f"Audit ID: {event['id']}")
            except OSError:
                console.print(
                    "[bold yellow]Warning: Flag change was verified, "
                    "but the audit record could not be saved.[/bold yellow]"
                )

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

@app.command()
def audit(
    environment: str = typer.Option(
        None, "--environment", "-e",
        help="Filter by environment",
    ),
    feature: str = typer.Option(
        None, "--feature", "-f",
        help="Filter by feature name",
    ),
):
    """Display FlagGuard audit history."""
    try:
        events = AuditLogger().get_events(
            environment=environment,
            feature=feature,
        )

        if not events:
            console.print("[yellow]No audit records found.[/yellow]")
            return

        table = Table(title="FlagGuard Audit History")
        table.add_column("Audit ID", style="cyan", max_width=10)
        table.add_column("Time")
        table.add_column("Environment", no_wrap=True, overflow="fold")
        table.add_column("Feature")
        table.add_column("Change")
        table.add_column("Actor")
        table.add_column("Action")

        for event in events:
            change = (
                f"{event['previous_state']} → {event['new_state']}"
            )

            table.add_row(
                event["id"][:8],
                event["timestamp"],
                event["environment"],
                event["feature"],
                change,
                event["actor"],
                event.get("action", "change"),
            )

        console.print(table)

    except (ValueError, OSError) as exc:
        console.print(f"[red]Audit error: {exc}[/red]")
        raise typer.Exit(1)


@app.command()
def rollback(event_id: str):
    """Restore the state recorded before a previous flag change."""
    try:
        logger = AuditLogger()
        events = logger.read_events()

        target = next(
            (event for event in events if event.get("id") == event_id),
            None,
        )

        if target is None:
            console.print("[red]Audit event not found.[/red]")
            raise typer.Exit(1)

        if target.get("verified") is not True:
            console.print("[red]Cannot roll back an unverified change.[/red]")
            raise typer.Exit(1)

        environment = target["environment"]
        feature = target["feature"]
        previous_state = target["previous_state"]
        recorded_new_state = target["new_state"]

        if not isinstance(previous_state, bool) or not isinstance(
            recorded_new_state, bool
        ):
            console.print("[red]Invalid state in audit event.[/red]")
            raise typer.Exit(1)

        # Only the latest event for this environment/feature can be rolled back.
        related_events = [
            event for event in events
            if event.get("environment", "").casefold() == environment.casefold()
            and event.get("feature", "").casefold() == feature.casefold()
        ]

        if not related_events or related_events[-1].get("id") != event_id:
            console.print(
                "[red]A newer change exists. Roll back the latest event first.[/red]"
            )
            raise typer.Exit(1)

        service = get_service()
        current = service.get_flag(environment, feature)

        if current["enabled"] is not recorded_new_state:
            console.print(
                "[red]Current flag state differs from the audit record. "
                "Rollback cancelled to prevent overwriting another change.[/red]"
            )
            raise typer.Exit(1)

        console.print(f"Environment: {environment}")
        console.print(f"Feature: {feature}")
        console.print(f"Current state: {current['enabled']}")
        console.print(f"Restoring state: {previous_state}")

        if requires_strong_confirmation(environment):
            confirmation = typer.prompt(
                "Production is protected. Type 'Production' to confirm"
            )

            if not validate_strong_confirmation(environment, confirmation):
                console.print("[yellow]Incorrect confirmation. Rollback cancelled.[/yellow]")
                raise typer.Exit()
        elif not typer.confirm("Apply rollback?"):
            console.print("[yellow]Rollback cancelled.[/yellow]")
            raise typer.Exit()

        result = service.set_flag_state(
            environment,
            feature,
            previous_state,
        )

        if not result["verified"]:
            console.print("[red]Rollback could not be verified.[/red]")
            raise typer.Exit(1)

        rollback_event = logger.log_change(
            environment=environment,
            feature=feature,
            previous_state=recorded_new_state,
            new_state=previous_state,
            verified=True,
            action="rollback",
            rollback_of=event_id,
        )

        console.print("[green]✓ Rollback verified and recorded.[/green]")
        console.print(f"Rollback audit ID: {rollback_event['id']}")

    except (ValueError, OSError, FlagGuardError) as exc:
        console.print(f"[red]Rollback error: {exc}[/red]")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
