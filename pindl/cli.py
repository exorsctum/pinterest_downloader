"""Main CLI application using Typer and pinterest-dl."""

import re
from pathlib import Path
from typing import Optional, List
from enum import Enum

import typer
from rich.prompt import Prompt, Confirm
from rich.console import Console

from pinterest_dl import PinterestDL
from pinterest_dl.data_model.pinterest_media import PinterestMedia

from . import __version__
from .display import (
    console,
    print_banner,
    print_success,
    print_error,
    print_warning,
    print_info,
    print_boards_table,
    print_download_summary,
    create_progress,
    print_pin_info,
)

app = typer.Typer(
    name="pindl",
    help="📌 Pinterest Downloader - Download boards, pins, and search results beautifully",
    add_completion=False,
    rich_markup_mode="rich",
)


class ClientType(str, Enum):
    """Scraping client type."""
    api = "api"
    chrome = "chrome"
    firefox = "firefox"


def parse_resolution(resolution: str) -> tuple:
    """Parse resolution string like '512x512' into tuple."""
    if not resolution:
        return (0, 0)
    match = re.match(r"(\d+)x(\d+)", resolution)
    if match:
        return (int(match.group(1)), int(match.group(2)))
    return (0, 0)


def extract_username_from_url(url: str) -> Optional[str]:
    """Extract username from Pinterest URL."""
    match = re.search(r"pinterest\.com/([A-Za-z0-9_-]+)", url)
    if match:
        return match.group(1)
    return None


def get_user_boards(username: str, timeout: int = 10, verbose: bool = False) -> List[dict]:
    """Get list of boards for a Pinterest user using pinterest-dl's API."""
    import requests
    import json
    from urllib.parse import urlencode
    
    # We need to scrape boards directly since pinterest-dl doesn't expose this
    # First, get the user page HTML and extract embedded data
    url = f"https://www.pinterest.com/{username}/"
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=timeout)
        html = response.text
        
        # Extract __PWS_INITIAL_PROPS__ JSON
        import re
        start_marker = '<script id="__PWS_INITIAL_PROPS__" type="application/json">'
        start = html.find(start_marker)
        if start == -1:
            return []
        
        json_start = start + len(start_marker)
        end = html.find('</script>', json_start)
        if end == -1:
            return []
        
        json_str = html[json_start:end]
        data = json.loads(json_str)
        
        redux_state = data.get("initialReduxState", {})
        boards_data = redux_state.get("boards", {})
        
        boards = []
        for board_id, board in boards_data.items():
            boards.append({
                "name": board.get("name", "Unknown"),
                "url": f"https://www.pinterest.com{board.get('url', '')}",
                "pin_count": board.get("pin_count", 0),
            })
        
        return boards
        
    except Exception as e:
        if verbose:
            print_error(f"Failed to fetch boards: {e}")
        return []


@app.command()
def download(
    url: str = typer.Argument(..., help="Pinterest URL (board, pin, or user)"),
    output: str = typer.Option("./downloads", "-o", "--output", help="Output directory"),
    num: int = typer.Option(100, "-n", "--num", help="Maximum number of images to download"),
    resolution: Optional[str] = typer.Option(None, "-r", "--resolution", help="Minimum resolution (e.g., 512x512)"),
    video: bool = typer.Option(False, "--video", help="Download videos if available"),
    cookies: Optional[str] = typer.Option(None, "-c", "--cookies", help="Path to cookies file for private boards"),
    client: ClientType = typer.Option(ClientType.api, "--client", help="Scraping client (api/chrome/firefox)"),
    timeout: int = typer.Option(10, "--timeout", help="Request timeout in seconds"),
    delay: float = typer.Option(0.2, "--delay", help="Delay between requests in seconds"),
    verbose: bool = typer.Option(False, "-v", "--verbose", help="Enable verbose output"),
    no_confirm: bool = typer.Option(False, "-y", "--yes", help="Skip confirmation prompt"),
):
    """
    📥 Download images from a Pinterest URL.
    
    Supports boards, pins, and user profiles.
    
    Examples:
        pindl download https://pinterest.com/user/board -o ./images -n 50
        pindl download https://pinterest.com/pin/123456 --video
    """
    print_banner()
    
    print_info(f"URL: [cyan]{url}[/cyan]")
    print_info(f"Output: [yellow]{output}[/yellow]")
    print_info(f"Max images: [green]{num}[/green]")
    
    if resolution:
        print_info(f"Min resolution: [magenta]{resolution}[/magenta]")
    
    # Create output directory
    output_path = Path(output)
    output_path.mkdir(parents=True, exist_ok=True)
    
    min_res = parse_resolution(resolution) if resolution else (0, 0)
    
    try:
        if client == ClientType.api:
            scraper = PinterestDL.with_api(timeout=timeout, verbose=verbose)
        else:
            scraper = PinterestDL.with_browser(
                browser_type=client.value,
                timeout=timeout,
                headless=True,
                verbose=verbose,
            )
        
        if cookies:
            scraper = scraper.with_cookies_path(cookies)
        
        console.print()
        with console.status("[bold green]Scraping Pinterest...[/bold green]", spinner="dots"):
            images = scraper.scrape_and_download(
                url=url,
                output_dir=output,
                num=num,
                download_streams=video,
                min_resolution=min_res,
                delay=delay,
            )
        
        if images:
            print_download_summary(
                total=num,
                success=len(images),
                failed=num - len(images) if len(images) < num else 0,
                output_dir=str(output_path.absolute()),
            )
        else:
            print_warning("No images were downloaded.")
            
    except KeyboardInterrupt:
        print_warning("\nDownload cancelled by user.")
        raise typer.Exit(1)
    except Exception as e:
        print_error(f"Download failed: {e}")
        if verbose:
            console.print_exception()
        raise typer.Exit(1)


@app.command()
def search(
    query: str = typer.Argument(..., help="Search query"),
    output: str = typer.Option("./downloads", "-o", "--output", help="Output directory"),
    num: int = typer.Option(50, "-n", "--num", help="Maximum number of images to download"),
    resolution: Optional[str] = typer.Option(None, "-r", "--resolution", help="Minimum resolution (e.g., 512x512)"),
    video: bool = typer.Option(False, "--video", help="Download videos if available"),
    cookies: Optional[str] = typer.Option(None, "-c", "--cookies", help="Path to cookies file"),
    timeout: int = typer.Option(10, "--timeout", help="Request timeout in seconds"),
    delay: float = typer.Option(0.2, "--delay", help="Delay between requests in seconds"),
    verbose: bool = typer.Option(False, "-v", "--verbose", help="Enable verbose output"),
):
    """
    🔍 Search and download images from Pinterest.
    
    Examples:
        pindl search "cute cats" -o ./cats -n 100
        pindl search "landscape photography" --resolution 1920x1080
    """
    print_banner()
    
    print_info(f"Searching for: [cyan]{query}[/cyan]")
    print_info(f"Output: [yellow]{output}[/yellow]")
    print_info(f"Max images: [green]{num}[/green]")
    
    output_path = Path(output)
    output_path.mkdir(parents=True, exist_ok=True)
    
    min_res = parse_resolution(resolution) if resolution else (0, 0)
    
    try:
        scraper = PinterestDL.with_api(timeout=timeout, verbose=verbose)
        
        if cookies:
            scraper = scraper.with_cookies_path(cookies)
        
        console.print()
        with console.status("[bold green]Searching Pinterest...[/bold green]", spinner="dots"):
            images = scraper.search_and_download(
                query=query,
                output_dir=output,
                num=num,
                download_streams=video,
                min_resolution=min_res,
                delay=delay,
            )
        
        if images:
            print_download_summary(
                total=num,
                success=len(images),
                failed=num - len(images) if len(images) < num else 0,
                output_dir=str(output_path.absolute()),
            )
        else:
            print_warning("No images were found.")
            
    except KeyboardInterrupt:
        print_warning("\nSearch cancelled by user.")
        raise typer.Exit(1)
    except Exception as e:
        print_error(f"Search failed: {e}")
        if verbose:
            console.print_exception()
        raise typer.Exit(1)


@app.command()
def user(
    username: str = typer.Argument(..., help="Pinterest username"),
    timeout: int = typer.Option(10, "--timeout", help="Request timeout in seconds"),
    verbose: bool = typer.Option(False, "-v", "--verbose", help="Enable verbose output"),
):
    """
    👤 List boards for a Pinterest user.
    
    Examples:
        pindl user johndoe
    """
    print_banner()
    
    print_info(f"Fetching boards for: [cyan]{username}[/cyan]")
    console.print()
    
    with console.status("[bold green]Fetching boards...[/bold green]", spinner="dots"):
        boards = get_user_boards(username, timeout=timeout, verbose=verbose)
    
    if boards:
        print_boards_table(boards, username)
        console.print()
        print_success(f"Found {len(boards)} boards")
    else:
        print_warning(f"No boards found for user '{username}'")


@app.command()
def interactive():
    """
    🎯 Interactive mode - guided download experience.
    
    Walk through the download process step by step.
    """
    print_banner()
    
    console.print("[bold]Welcome to interactive mode![/bold]\n")
    
    # Ask for username first
    username = Prompt.ask("[bold cyan]Enter Pinterest username[/bold cyan]")
    
    # Show boards
    console.print()
    with console.status("[bold green]Fetching boards...[/bold green]", spinner="dots"):
        boards = get_user_boards(username, timeout=10)
    
    if not boards:
        print_warning(f"No boards found for '{username}'")
        raise typer.Exit(1)
    
    print_boards_table(boards, username)
    console.print()
    
    # Let user select a board by number or name
    board_input = Prompt.ask(
        "[bold cyan]Enter board number or name[/bold cyan]",
        default="1",
    )
    
    # Try to parse as number first
    try:
        board_idx = int(board_input) - 1
        if 0 <= board_idx < len(boards):
            selected_board = boards[board_idx]
        else:
            print_error("Invalid board number")
            raise typer.Exit(1)
    except ValueError:
        # Try to find by name
        board_name_lower = board_input.lower()
        selected_board = None
        for board in boards:
            if board["name"].lower() == board_name_lower:
                selected_board = board
                break
        
        if not selected_board:
            # Try partial match
            for board in boards:
                if board_name_lower in board["name"].lower():
                    selected_board = board
                    break
        
        if not selected_board:
            print_error(f"Board '{board_input}' not found")
            raise typer.Exit(1)
    
    board_name = selected_board["name"]
    url = selected_board["url"]
    pin_count = selected_board["pin_count"]
    print_success(f"Selected: {board_name} ({pin_count} pins)")
    
    # Ask for number of images
    num_str = Prompt.ask(
        "[bold cyan]How many images to download?[/bold cyan]",
        default=str(min(pin_count, 100)),
    )
    try:
        num = int(num_str)
    except ValueError:
        num = 50
    
    # Ask for output directory
    output = Prompt.ask(
        "[bold cyan]Output directory[/bold cyan]",
        default=f"./downloads/{username}_{board_name.replace(' ', '_')}",
    )
    
    # Ask for minimum resolution
    resolution = Prompt.ask(
        "[bold cyan]Minimum resolution[/bold cyan] (e.g., 512x512, leave empty for any)",
        default="",
    )
    
    # Confirm
    console.print()
    console.print("[bold]Download Settings:[/bold]")
    console.print(f"  • Board: [cyan]{board_name}[/cyan]")
    console.print(f"  • URL: [dim]{url}[/dim]")
    console.print(f"  • Images: [green]{num}[/green]")
    console.print(f"  • Output: [yellow]{output}[/yellow]")
    if resolution:
        console.print(f"  • Min Resolution: [magenta]{resolution}[/magenta]")
    console.print()
    
    if not Confirm.ask("[bold]Start download?[/bold]", default=True):
        print_warning("Download cancelled.")
        raise typer.Exit(0)
    
    # Create output directory
    output_path = Path(output)
    output_path.mkdir(parents=True, exist_ok=True)
    
    min_res = parse_resolution(resolution) if resolution else (0, 0)
    
    try:
        scraper = PinterestDL.with_api(timeout=10, verbose=False)
        
        console.print()
        with console.status("[bold green]Downloading...[/bold green]", spinner="dots"):
            images = scraper.scrape_and_download(
                url=url,
                output_dir=output,
                num=num,
                download_streams=False,
                min_resolution=min_res,
                delay=0.2,
            )
        
        if images:
            print_download_summary(
                total=num,
                success=len(images),
                failed=num - len(images) if len(images) < num else 0,
                output_dir=str(output_path.absolute()),
            )
        else:
            print_warning("No images were downloaded.")
            
    except KeyboardInterrupt:
        print_warning("\nDownload cancelled by user.")
        raise typer.Exit(1)
    except Exception as e:
        print_error(f"Download failed: {e}")
        raise typer.Exit(1)


@app.command()
def login(
    output: str = typer.Option("cookies.json", "-o", "--output", help="Output path for cookies"),
    browser: str = typer.Option("chrome", "--browser", help="Browser to use (chrome/firefox)"),
    headless: bool = typer.Option(False, "--headless", help="Run in headless mode"),
):
    """
    🔐 Login to Pinterest to get cookies for private boards.
    
    This will open a browser window for you to login.
    
    Examples:
        pindl login -o my_cookies.json
        pindl login --browser firefox
    """
    print_banner()
    
    from getpass import getpass
    
    print_info("This will open a browser for Pinterest login.")
    print_info("Your cookies will be saved for accessing private boards.\n")
    
    email = Prompt.ask("[bold cyan]Pinterest email[/bold cyan]")
    password = getpass("Pinterest password: ")
    
    try:
        with console.status("[bold green]Logging in...[/bold green]", spinner="dots"):
            cookies = (
                PinterestDL.with_browser(
                    browser_type=browser,
                    headless=headless,
                )
                .login(email, password)
                .get_cookies(after_sec=7)
            )
        
        # Save cookies
        import json
        with open(output, "w") as f:
            json.dump(cookies, f, indent=2)
        
        print_success(f"Cookies saved to: {output}")
        console.print()
        print_info("You can now use --cookies flag to access private boards:")
        console.print(f"  [dim]pindl download <url> --cookies {output}[/dim]")
        
    except Exception as e:
        print_error(f"Login failed: {e}")
        raise typer.Exit(1)


@app.command()
def version():
    """Show version information."""
    console.print(f"[bold]Pinterest Downloader[/bold] v{__version__}")
    console.print("[dim]Powered by pinterest-dl[/dim]")


if __name__ == "__main__":
    app()
