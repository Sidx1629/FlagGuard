
import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from .config import FlagGuardConfig, save_context
from .service import FlagGuardService
from .exceptions import APIError, FlagGuardError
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

organisation_app = typer.Typer(
    help="Manage the active Flagsmith organisation.",
    no_args_is_help=True,
)
project_app = typer.Typer(
    help="Manage the active Flagsmith project.",
    no_args_is_help=True,
)
app.add_typer(organisation_app, name="organisation")
app.add_typer(project_app, name="project")

console = Console()


def get_service() -> FlagGuardService:
    config = FlagGuardConfig.from_env()
    return FlagGuardService(
        client=config.get_client(),
        project_id=config.project_id,
        organisation_id=config.organisation_id,
    )


@app.command()
def doctor():
    """Check FlagGuard configuration and Flagsmith connectivity."""
    try:
        service = get_service()
        status = service.get_status()

        if status["connected"]:
            console.print("[green]✓ Flagsmith connection successful[/green]")
            org = status.get("organisation")
            if isinstance(org, dict) and "name" in org:
                console.print(
                    f"Active organisation: {escape(str(org['name']))} (ID: {org['id']})"
                )
            project = status.get("project")
            if isinstance(project, dict):
                if "name" in project:
                    console.print(
                        f"Active project: {escape(str(project['name']))} (ID: {project['id']})"
                    )
                elif "id" in project:
                    console.print(f"Active project ID: {project['id']}")
        else:
            console.print("[red]✗ Flagsmith is unreachable[/red]")
            raise typer.Exit(1)

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {escape(str(exc))}[/red]")
        raise typer.Exit(1)


def _prompt_selection(items: list[dict], label: str) -> dict:
    selection = typer.prompt(
        f"Select {label} number (or 'q' to cancel)"
    ).strip()

    if selection.casefold() in {"q", "quit", "cancel"}:
        console.print("[yellow]Cancelled.[/yellow]")
        raise typer.Exit()

    try:
        index = int(selection)
    except ValueError as exc:
        raise ValueError(f"Invalid {label} selection") from exc

    if index < 1 or index > len(items):
        raise ValueError(f"Invalid {label} selection")

    return items[index - 1]


@app.command()
def organisations():
    """List organisations accessible to the authenticated API key."""
    try:
        orgs = get_service().list_organisations()
        if not orgs:
            console.print("[yellow]No organisations found.[/yellow]")
            return

        console.print("Available organisations:\n")
        for idx, org in enumerate(orgs, start=1):
            console.print(
                f"{idx}. {escape(org['name'])} (ID: {org['id']})"
            )

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {escape(str(exc))}[/red]")
        raise typer.Exit(1)


@organisation_app.command("switch")
def organisation_switch():
    """Select and save the active organisation."""
    try:
        config = FlagGuardConfig.from_env()
        service = FlagGuardService(
            client=config.get_client(),
            project_id=config.project_id,
            organisation_id=config.organisation_id,
        )
        orgs = service.list_organisations()
        if not orgs:
            console.print("[red]No organisations available to select.[/red]")
            raise typer.Exit(1)

        console.print("Available organisations:\n")
        for idx, org in enumerate(orgs, start=1):
            console.print(
                f"{idx}. {escape(org['name'])} (ID: {org['id']})"
            )

        selected = _prompt_selection(orgs, "organisation")
        new_org_id = selected["id"]

        next_project_id = config.project_id
        cleared_project = False
        if next_project_id is not None:
            org_projects = service.list_projects(new_org_id)
            if not any(p["id"] == next_project_id for p in org_projects):
                next_project_id = None
                cleared_project = True

        save_context(
            organisation_id=new_org_id,
            project_id=next_project_id,
            config_path=config.config_path,
        )
        console.print(
            f"[green]✓ Active organisation set to '{escape(selected['name'])}' "
            f"(ID: {new_org_id}).[/green]"
        )

        if cleared_project:
            console.print(
                "[yellow]Previous project does not belong to this organisation "
                "and was cleared. Run 'flagguard project switch' to select a project.[/yellow]"
            )
        elif next_project_id is None:
            console.print(
                "[yellow]No active project selected. Run 'flagguard project switch' "
                "to select a project.[/yellow]"
            )

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {escape(str(exc))}[/red]")
        raise typer.Exit(1)


@app.command()
def projects():
    """List projects belonging to the active organisation."""
    try:
        service = get_service()
        org_id = service._require_organisation_id()
        org = service.validate_organisation(org_id)
        project_list = service.list_projects(org_id)

        if not project_list:
            console.print(
                f"[yellow]No projects found in '{escape(org['name'])}'.[/yellow]"
            )
            return

        console.print(f"Projects in {escape(org['name'])}:\n")
        for idx, proj in enumerate(project_list, start=1):
            console.print(
                f"{idx}. {escape(proj['name'])} (ID: {proj['id']})"
            )

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {escape(str(exc))}[/red]")
        raise typer.Exit(1)


@project_app.command("switch")
def project_switch():
    """Select and save the active project."""
    try:
        config = FlagGuardConfig.from_env()
        service = FlagGuardService(
            client=config.get_client(),
            project_id=config.project_id,
            organisation_id=config.organisation_id,
        )
        org_id = service._require_organisation_id()
        org = service.validate_organisation(org_id)
        project_list = service.list_projects(org_id)

        if not project_list:
            console.print(
                f"[red]No projects available in '{escape(org['name'])}'.[/red]"
            )
            raise typer.Exit(1)

        console.print(f"Projects in {escape(org['name'])}:\n")
        for idx, proj in enumerate(project_list, start=1):
            console.print(
                f"{idx}. {escape(proj['name'])} (ID: {proj['id']})"
            )

        selected = _prompt_selection(project_list, "project")
        save_context(
            organisation_id=org_id,
            project_id=selected["id"],
            config_path=config.config_path,
        )
        console.print(
            f"[green]✓ Active project set to '{escape(selected['name'])}' "
            f"(ID: {selected['id']}).[/green]"
        )

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {escape(str(exc))}[/red]")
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
            if not isinstance(env, dict) or "id" not in env or not isinstance(
                env.get("name"), str
            ):
                raise APIError("Unexpected environment response format")
            table.add_row(escape(str(env["id"])), escape(env["name"]))

        console.print(table)

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {escape(str(exc))}[/red]")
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
            if not isinstance(flag, dict) or "id" not in flag or not isinstance(
                flag.get("name"), str
            ):
                raise APIError("Unexpected feature response format")
            table.add_row(escape(str(flag["id"])), escape(flag["name"]))

        console.print(table)

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {escape(str(exc))}[/red]")
        raise typer.Exit(1)


@app.command()
def get(environment: str, feature: str):
    """Inspect a feature flag in an environment."""
    try:
        result = get_service().get_flag(environment, feature)

        console.print(f"Environment: {escape(str(result['environment']))}")
        console.print(f"Feature: {escape(str(result['feature']))}")
        console.print(f"Enabled: {result['enabled']}")

    except (ValueError, FlagGuardError) as exc:
        console.print(f"[red]Error: {escape(str(exc))}[/red]")
        raise typer.Exit(1)


def change_flag(environment: str, feature: str, enabled: bool):
    try:
        service = get_service()
        current = service.get_flag(environment, feature)

        if current["enabled"] == enabled:
            console.print("[yellow]Flag already has the requested state.[/yellow]")
            return

        canonical_env = current["environment"]
        canonical_feature = current["feature"]

        console.print(f"\nEnvironment: {escape(canonical_env)}")
        console.print(f"Feature: {escape(canonical_feature)}")
        console.print(f"Current state: {current['enabled']}")
        console.print(f"Requested state: {enabled}")

        if requires_strong_confirmation(canonical_env):
            console.print(
                "[bold red]WARNING: You are changing a Production flag.[/bold red]"
            )
            confirmation = typer.prompt(
                f"Production is protected. Type '{canonical_env}' to confirm"
            )

            if not validate_strong_confirmation(canonical_env, confirmation):
                console.print("[yellow]Incorrect confirmation. Change cancelled.[/yellow]")
                raise typer.Exit()
        else:
            if not typer.confirm("Apply this change?"):
                console.print("[yellow]Cancelled.[/yellow]")
                raise typer.Exit()

        result = service.set_flag_state(
            canonical_env,
            canonical_feature,
            enabled,
            expected_current_state=current["enabled"],
        )

        if not result["changed"]:
            console.print(
                "[yellow]No change applied; flag already has the requested state.[/yellow]"
            )
            return

        if result["verified"]:
            try:
                event = AuditLogger().log_change(
                    environment=canonical_env,
                    feature=canonical_feature,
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
        console.print(f"[red]Error: {escape(str(exc))}[/red]")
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
                escape(event["id"][:8]),
                escape(event["timestamp"]),
                escape(event["environment"]),
                escape(event["feature"]),
                change,
                escape(event["actor"]),
                escape(event.get("action", "change")),
            )

        console.print(table)

    except (ValueError, OSError) as exc:
        console.print(f"[red]Audit error: {escape(str(exc))}[/red]")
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

        canonical_env = current["environment"]
        canonical_feature = current["feature"]

        console.print(f"Environment: {escape(canonical_env)}")
        console.print(f"Feature: {escape(canonical_feature)}")
        console.print(f"Current state: {current['enabled']}")
        console.print(f"Restoring state: {previous_state}")

        if requires_strong_confirmation(canonical_env):
            console.print(
                "[bold red]WARNING: You are rolling back a Production flag.[/bold red]"
            )
            confirmation = typer.prompt(
                f"Production is protected. Type '{canonical_env}' to confirm"
            )

            if not validate_strong_confirmation(canonical_env, confirmation):
                console.print("[yellow]Incorrect confirmation. Rollback cancelled.[/yellow]")
                raise typer.Exit()
        elif not typer.confirm("Apply rollback?"):
            console.print("[yellow]Rollback cancelled.[/yellow]")
            raise typer.Exit()

        result = service.set_flag_state(
            canonical_env,
            canonical_feature,
            previous_state,
            expected_current_state=recorded_new_state,
        )

        if not result["verified"]:
            console.print("[red]Rollback could not be verified.[/red]")
            raise typer.Exit(1)

        if not result["changed"]:
            console.print(
                "[yellow]No change applied; flag already has the target state.[/yellow]"
            )
            return

        try:
            rollback_event = logger.log_change(
                environment=canonical_env,
                feature=canonical_feature,
                previous_state=recorded_new_state,
                new_state=previous_state,
                verified=True,
                action="rollback",
                rollback_of=event_id,
            )
            console.print("[green]✓ Rollback verified and recorded.[/green]")
            console.print(f"Rollback audit ID: {rollback_event['id']}")
        except OSError:
            console.print(
                "[bold yellow]Warning: Rollback was verified, "
                "but the audit record could not be saved.[/bold yellow]"
            )

    except (ValueError, OSError, FlagGuardError) as exc:
        console.print(f"[red]Rollback error: {escape(str(exc))}[/red]")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
