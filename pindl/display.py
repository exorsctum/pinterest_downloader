"""Rich display utilities for beautiful terminal output."""

from typing import List, Optional
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn, TimeRemainingColumn
from rich.text import Text
from rich import box

console = Console()


def print_banner():
    """Print the application banner."""
    banner_text = (
        "╔═══════════════════════════════════════════════════════════╗\n"
        "║          📌 Pinterest Downloader                         ║\n"
        "║     Download boards, pins, and search results            ║\n"
        "╚═══════════════════════════════════════════════════════════╝"
    )
    console.print(banner_text, style="bold red")
    console.print()


def print_success(message: str):
    """Print a success message."""
    console.print(f"[bold green]✓[/bold green] {message}")


def print_error(message: str):
    """Print an error message."""
    console.print(f"[bold red]✗[/bold red] {message}")


def print_warning(message: str):
    """Print a warning message."""
    console.print(f"[bold yellow]⚠[/bold yellow] {message}")


def print_info(message: str):
    """Print an info message."""
    console.print(f"[bold blue]ℹ[/bold blue] {message}")


def print_boards_table(boards: List[dict], username: str):
    """Display boards in a beautiful table."""
    table = Table(
        title=f"📋 Boards for [bold cyan]{username}[/bold cyan]",
        box=box.ROUNDED,
        header_style="bold magenta",
        show_lines=True,
    )
    
    table.add_column("#", style="dim", width=4, justify="right")
    table.add_column("Board Name", style="cyan", min_width=20)
    table.add_column("Pins", style="green", justify="right", width=10)
    table.add_column("URL", style="dim", max_width=50)
    
    for i, board in enumerate(boards, 1):
        table.add_row(
            str(i),
            board.get("name", "Unknown"),
            str(board.get("pin_count", 0)),
            board.get("url", ""),
        )
    
    console.print(table)


def print_download_summary(total: int, success: int, failed: int, output_dir: str):
    """Print download summary in a panel."""
    summary = Table(show_header=False, box=None)
    summary.add_column("Label", style="bold")
    summary.add_column("Value", style="cyan")
    
    summary.add_row("📁 Output Directory", output_dir)
    summary.add_row("📊 Total Requested", str(total))
    summary.add_row("✅ Successfully Downloaded", f"[green]{success}[/green]")
    if failed > 0:
        summary.add_row("❌ Failed", f"[red]{failed}[/red]")
    
    panel = Panel(
        summary,
        title="[bold green]Download Complete[/bold green]",
        border_style="green",
        box=box.ROUNDED,
    )
    console.print(panel)


def create_progress() -> Progress:
    """Create a beautiful progress bar."""
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=40),
        TaskProgressColumn(),
        TimeRemainingColumn(),
        console=console,
    )


def print_pin_info(pin_count: int, board_name: Optional[str] = None):
    """Print information about pins found."""
    if board_name:
        console.print(f"\n[bold]Found [cyan]{pin_count}[/cyan] pins in board [magenta]{board_name}[/magenta][/bold]\n")
    else:
        console.print(f"\n[bold]Found [cyan]{pin_count}[/cyan] pins[/bold]\n")


def confirm_download(num_pins: int, output_dir: str) -> bool:
    """Ask for confirmation before downloading."""
    console.print(f"\n[bold]About to download [cyan]{num_pins}[/cyan] pins to [yellow]{output_dir}[/yellow][/bold]")
    response = console.input("[bold]Continue? [Y/n]: [/bold]").strip().lower()
    return response in ("", "y", "yes")
