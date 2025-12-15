"""Pinterest API client using HTML parsing and embedded JSON data."""

import re
import json
import time
from typing import Optional, List, Dict, Any, Tuple
from urllib.parse import urlencode, quote, urlparse
from dataclasses import dataclass

import httpx


@dataclass
class PinMedia:
    """Represents a Pinterest media item (image or video)."""
    id: str
    url: str
    width: int = 0
    height: int = 0
    alt_text: str = ""
    is_video: bool = False
    video_url: Optional[str] = None
    original_url: str = ""
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "url": self.url,
            "width": self.width,
            "height": self.height,
            "alt_text": self.alt_text,
            "is_video": self.is_video,
            "video_url": self.video_url,
            "original_url": self.original_url,
        }


class PinterestAPI:
    """Pinterest API client using HTML parsing and embedded JSON data."""
    
    BASE_URL = "https://www.pinterest.com"
    API_URL = "https://www.pinterest.com/resource"
    
    # Common headers to mimic browser
    DEFAULT_HEADERS = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Referer": "https://www.pinterest.com/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
        "Sec-Ch-Ua-Mobile": "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-User": "?1",
        "Upgrade-Insecure-Requests": "1",
    }
    
    def __init__(
        self,
        timeout: int = 30,
        delay: float = 0.5,
        cookies: Optional[Dict[str, str]] = None,
        verbose: bool = False,
    ):
        self.timeout = timeout
        self.delay = delay
        self.verbose = verbose
        self._cookies = cookies or {}
        self._csrf_token = None
        self._app_version = None
        
        # Create HTTP client
        self.client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers=self.DEFAULT_HEADERS,
        )
        
        # Initialize session
        self._init_session()
    
    def _log(self, message: str):
        """Log message if verbose mode is enabled."""
        if self.verbose:
            print(f"[DEBUG] {message}")
    
    def _init_session(self):
        """Initialize session by visiting Pinterest homepage."""
        try:
            response = self.client.get(self.BASE_URL)
            
            # Extract CSRF token from cookies
            for cookie in response.cookies.jar:
                if cookie.name == "csrftoken":
                    self._csrf_token = cookie.value
                    self._log(f"Got CSRF token: {self._csrf_token[:20]}...")
            
            # Extract app version from HTML
            match = re.search(r'"appVersion":"([^"]+)"', response.text)
            if match:
                self._app_version = match.group(1)
                self._log(f"Got app version: {self._app_version}")
            
        except Exception as e:
            self._log(f"Failed to init session: {e}")
    
    def _extract_initial_props(self, html: str) -> Optional[Dict]:
        """Extract __PWS_INITIAL_PROPS__ JSON data from HTML."""
        start_marker = '<script id="__PWS_INITIAL_PROPS__" type="application/json">'
        start = html.find(start_marker)
        if start == -1:
            return None
        
        json_start = start + len(start_marker)
        end = html.find('</script>', json_start)
        if end == -1:
            return None
        
        json_str = html[json_start:end]
        try:
            return json.loads(json_str)
        except json.JSONDecodeError:
            return None
    
    def _make_api_request(
        self,
        endpoint: str,
        options: Dict[str, Any],
        bookmark: Optional[str] = None,
        referer: Optional[str] = None,
    ) -> Optional[Dict]:
        """Make a request to Pinterest resource API."""
        
        # Build request data
        data = {
            "options": options,
            "context": {},
        }
        
        if bookmark:
            data["options"]["bookmarks"] = [bookmark]
        
        source_url = options.get("source_url", "/")
        
        # Build URL with encoded data
        params = {
            "source_url": source_url,
            "data": json.dumps(data),
        }
        
        # Use API headers for JSON requests
        api_headers = {
            "Accept": "application/json, text/javascript, */*, q=0.01",
            "Accept-Language": "en-US,en;q=0.9",
            "X-Requested-With": "XMLHttpRequest",
            "X-Pinterest-AppState": "active",
            "X-Pinterest-Source-Url": source_url,
            "X-Pinterest-PWS-Handler": "www/[username]/[slug].js",
            "Referer": referer or f"{self.BASE_URL}{source_url}",
        }
        
        if self._csrf_token:
            api_headers["X-CSRFToken"] = self._csrf_token
        
        url = f"{self.API_URL}/{endpoint}/?{urlencode(params)}"
        
        self._log(f"API Request: {endpoint}")
        
        try:
            response = self.client.get(url, headers=api_headers)
            
            if response.status_code == 200:
                return response.json()
            else:
                self._log(f"API request failed with status {response.status_code}")
                return None
                
        except Exception as e:
            self._log(f"API request error: {e}")
            return None
    
    def _extract_image_url(self, images: Dict, prefer_original: bool = True) -> Tuple[str, int, int]:
        """Extract the best quality image URL from Pinterest image data."""
        if not images:
            return "", 0, 0
        
        # Priority order for image sizes
        size_priority = ["orig", "1200x", "736x", "564x", "474x", "236x", "170x"]
        
        for size in size_priority:
            if size in images:
                img = images[size]
                return img.get("url", ""), img.get("width", 0), img.get("height", 0)
        
        # Fallback to first available
        for key, img in images.items():
            if isinstance(img, dict) and "url" in img:
                return img.get("url", ""), img.get("width", 0), img.get("height", 0)
        
        return "", 0, 0
    
    def _parse_pin(self, pin_data: Dict) -> Optional[PinMedia]:
        """Parse a pin object into PinMedia."""
        if not pin_data:
            return None
        
        pin_id = pin_data.get("id", "")
        if not pin_id:
            return None
        
        # Check for video
        is_video = False
        video_url = None
        
        videos = pin_data.get("videos")
        if videos and isinstance(videos, dict):
            video_list = videos.get("video_list", {})
            # Get highest quality video
            for quality in ["V_HLSV4", "V_720P", "V_480P", "V_EXP7"]:
                if quality in video_list:
                    video_url = video_list[quality].get("url")
                    is_video = True
                    break
        
        # Get image URL
        images = pin_data.get("images", {})
        url, width, height = self._extract_image_url(images)
        
        if not url:
            return None
        
        # Get alt text
        alt_text = ""
        grid_title = pin_data.get("grid_title", "")
        description = pin_data.get("description", "")
        alt_text = grid_title or description or ""
        
        # Get original pin URL
        original_url = f"{self.BASE_URL}/pin/{pin_id}/"
        
        return PinMedia(
            id=pin_id,
            url=url,
            width=width,
            height=height,
            alt_text=alt_text,
            is_video=is_video,
            video_url=video_url,
            original_url=original_url,
        )
    
    def _parse_board_info(self, url: str) -> Tuple[str, str]:
        """Extract username and board slug from URL."""
        parsed = urlparse(url)
        path = parsed.path.strip("/")
        parts = path.split("/")
        
        if len(parts) >= 2:
            return parts[0], parts[1]
        elif len(parts) == 1:
            return parts[0], ""
        
        return "", ""
    
    def get_board_feed(
        self,
        board_url: str,
        num: int = 100,
        min_resolution: Optional[Tuple[int, int]] = None,
    ) -> List[PinMedia]:
        """Get pins from a Pinterest board using HTML parsing."""
        
        username, board_slug = self._parse_board_info(board_url)
        if not username or not board_slug:
            self._log(f"Invalid board URL: {board_url}")
            return []
        
        self._log(f"Fetching board: {username}/{board_slug}")
        
        # First, fetch the board page to get initial data and cookies
        page_url = f"{self.BASE_URL}/{username}/{board_slug}/"
        
        try:
            response = self.client.get(page_url)
            if response.status_code != 200:
                self._log(f"Failed to fetch board page: {response.status_code}")
                return []
            
            # Update CSRF token from response cookies
            for cookie in response.cookies.jar:
                if cookie.name == "csrftoken":
                    self._csrf_token = cookie.value
                    self._log(f"Updated CSRF token: {self._csrf_token[:20]}...")
                    
        except Exception as e:
            self._log(f"Error fetching board page: {e}")
            return []
        
        # Extract initial props from HTML
        initial_props = self._extract_initial_props(response.text)
        if not initial_props:
            self._log("Failed to extract initial props from HTML")
            # Fallback: try to extract image URLs directly from HTML
            return self._extract_pins_from_html(response.text, num, min_resolution)
        
        redux_state = initial_props.get("initialReduxState", {})
        
        # Get pins from redux state
        pins_data = redux_state.get("pins", {})
        boards_data = redux_state.get("boards", {})
        resources = redux_state.get("resources", {})
        
        # Get board ID for pagination
        board_id = None
        for bid, board in boards_data.items():
            if board.get("name", "").lower() == board_slug.lower().replace("-", " "):
                board_id = bid
                break
            # Also check URL match
            board_url_path = board.get("url", "")
            if board_slug in board_url_path:
                board_id = bid
                break
        
        if not board_id and boards_data:
            # Just take the first board if we can't match by name
            board_id = list(boards_data.keys())[0]
        
        self._log(f"Found board ID: {board_id}")
        
        # Parse initial pins
        pins = []
        for pin_id, pin_data in pins_data.items():
            pin = self._parse_pin(pin_data)
            if pin:
                if min_resolution:
                    min_w, min_h = min_resolution
                    if pin.width < min_w or pin.height < min_h:
                        continue
                pins.append(pin)
        
        self._log(f"Found {len(pins)} initial pins from HTML")
        
        # Get pagination bookmark from resources
        bookmark = None
        board_feed_resource = resources.get("BoardFeedResource", {})
        for key, value in board_feed_resource.items():
            if isinstance(value, dict):
                bookmark = value.get("nextBookmark")
                if bookmark:
                    break
        
        # Continue fetching more pins if needed
        page = 1
        max_pages = (num // 25) + 15  # Allow more pages for larger boards
        referer = f"{self.BASE_URL}/{username}/{board_slug}/"
        
        while len(pins) < num and bookmark and bookmark != "-end-" and page < max_pages:
            page += 1
            self._log(f"Fetching page {page} with bookmark...")
            
            options = {
                "add_vase": True,
                "board_id": board_id,
                "field_set_key": "react_grid_pin",
                "filter_section_pins": False,
                "is_react": True,
                "page_size": 25,
                "prepend": False,
                "source_url": f"/{username}/{board_slug}/",
            }
            
            api_response = self._make_api_request(
                "BoardFeedResource/get", 
                options, 
                bookmark,
                referer=referer
            )
            
            if not api_response:
                # API failed, supplement with HTML extraction
                self._log("API request failed, supplementing with HTML extraction...")
                html_pins = self._extract_pins_from_html(response.text, num - len(pins), min_resolution)
                
                # Add unique HTML pins
                for html_pin in html_pins:
                    if len(pins) >= num:
                        break
                    # Check if URL already exists
                    if not any(p.url == html_pin.url for p in pins):
                        pins.append(html_pin)
                break
            
            resource_response = api_response.get("resource_response", {})
            data = resource_response.get("data", [])
            
            if not data:
                break
            
            for item in data:
                if len(pins) >= num:
                    break
                
                pin = self._parse_pin(item)
                if pin:
                    # Check for duplicates
                    if any(p.id == pin.id for p in pins):
                        continue
                    
                    if min_resolution:
                        min_w, min_h = min_resolution
                        if pin.width < min_w or pin.height < min_h:
                            continue
                    pins.append(pin)
            
            bookmark = resource_response.get("bookmark")
            time.sleep(self.delay)
        
        self._log(f"Total pins found: {len(pins)}")
        return pins[:num]
    
    def _extract_pins_from_html(
        self,
        html: str,
        num: int = 100,
        min_resolution: Optional[Tuple[int, int]] = None,
    ) -> List[PinMedia]:
        """Fallback: Extract image URLs directly from HTML."""
        
        pins = []
        seen_urls = set()
        
        # Find all original image URLs - use finditer to get full matches
        pattern = r'https://i\.pinimg\.com/originals/[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]+\.(jpg|png|gif|webp)'
        for match in re.finditer(pattern, html):
            if len(pins) >= num:
                break
            
            full_url = match.group(0)
            if full_url in seen_urls:
                continue
            seen_urls.add(full_url)
            
            pin = PinMedia(
                id=f"html_{len(pins)}",
                url=full_url,
                width=0,
                height=0,
                alt_text="",
                is_video=False,
                video_url=None,
                original_url="",
            )
            pins.append(pin)
        
        # Also try 736x converted to originals if we need more
        if len(pins) < num:
            pattern_736 = r'https://i\.pinimg\.com/736x/([a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]+)\.(jpg|png|gif|webp)'
            for match in re.finditer(pattern_736, html):
                if len(pins) >= num:
                    break
                
                path, ext = match.groups()
                full_url = f"https://i.pinimg.com/originals/{path}.{ext}"
                if full_url in seen_urls:
                    continue
                seen_urls.add(full_url)
                
                pin = PinMedia(
                    id=f"html_736_{len(pins)}",
                    url=full_url,
                    width=0,
                    height=0,
                    alt_text="",
                    is_video=False,
                    video_url=None,
                    original_url="",
                )
                pins.append(pin)
        
        self._log(f"Extracted {len(pins)} pins from HTML")
        return pins[:num]
    
    def get_user_pins(
        self,
        username: str,
        num: int = 100,
        min_resolution: Optional[Tuple[int, int]] = None,
    ) -> List[PinMedia]:
        """Get pins from a user's profile using HTML parsing."""
        
        self._log(f"Fetching user pins: {username}")
        
        # Fetch user's pins page
        url = f"{self.BASE_URL}/{username}/_created/"
        
        try:
            response = self.client.get(url)
            if response.status_code != 200:
                self._log(f"Failed to fetch user page: {response.status_code}")
                return []
        except Exception as e:
            self._log(f"Error fetching user page: {e}")
            return []
        
        # Extract initial props
        initial_props = self._extract_initial_props(response.text)
        if not initial_props:
            self._log("Failed to extract initial props, using HTML fallback")
            return self._extract_pins_from_html(response.text, num, min_resolution)
        
        redux_state = initial_props.get("initialReduxState", {})
        pins_data = redux_state.get("pins", {})
        resources = redux_state.get("resources", {})
        
        # Parse initial pins
        pins = []
        for pin_id, pin_data in pins_data.items():
            pin = self._parse_pin(pin_data)
            if pin:
                if min_resolution:
                    min_w, min_h = min_resolution
                    if pin.width < min_w or pin.height < min_h:
                        continue
                pins.append(pin)
        
        self._log(f"Found {len(pins)} initial pins")
        
        # Get pagination bookmark
        bookmark = None
        user_pins_resource = resources.get("UserPinsResource", {})
        for key, value in user_pins_resource.items():
            if isinstance(value, dict):
                bookmark = value.get("nextBookmark")
                if bookmark:
                    break
        
        # Continue fetching more pins
        page = 1
        max_pages = (num // 25) + 10
        
        while len(pins) < num and bookmark and bookmark != "-end-" and page < max_pages:
            page += 1
            self._log(f"Fetching page {page}...")
            
            options = {
                "field_set_key": "react_grid_pin",
                "is_own_profile_pins": False,
                "page_size": 25,
                "redux_normalize_feed": True,
                "username": username,
                "source_url": f"/{username}/_created/",
            }
            
            api_response = self._make_api_request("UserPinsResource/get", options, bookmark)
            
            if not api_response:
                break
            
            resource_response = api_response.get("resource_response", {})
            data = resource_response.get("data", [])
            
            if not data:
                break
            
            for item in data:
                if len(pins) >= num:
                    break
                
                pin = self._parse_pin(item)
                if pin:
                    if any(p.id == pin.id for p in pins):
                        continue
                    if min_resolution:
                        min_w, min_h = min_resolution
                        if pin.width < min_w or pin.height < min_h:
                            continue
                    pins.append(pin)
            
            bookmark = resource_response.get("bookmark")
            time.sleep(self.delay)
        
        return pins[:num]
    
    def search_pins(
        self,
        query: str,
        num: int = 100,
        min_resolution: Optional[Tuple[int, int]] = None,
    ) -> List[PinMedia]:
        """Search for pins on Pinterest."""
        
        self._log(f"Searching for: {query}")
        
        # Fetch search page
        url = f"{self.BASE_URL}/search/pins/?q={quote(query)}"
        
        try:
            response = self.client.get(url)
            if response.status_code != 200:
                self._log(f"Failed to fetch search page: {response.status_code}")
                return []
        except Exception as e:
            self._log(f"Error fetching search page: {e}")
            return []
        
        # Extract initial props
        initial_props = self._extract_initial_props(response.text)
        if not initial_props:
            self._log("Failed to extract initial props, using HTML fallback")
            return self._extract_pins_from_html(response.text, num, min_resolution)
        
        redux_state = initial_props.get("initialReduxState", {})
        pins_data = redux_state.get("pins", {})
        resources = redux_state.get("resources", {})
        
        # Parse initial pins
        pins = []
        for pin_id, pin_data in pins_data.items():
            pin = self._parse_pin(pin_data)
            if pin:
                if min_resolution:
                    min_w, min_h = min_resolution
                    if pin.width < min_w or pin.height < min_h:
                        continue
                pins.append(pin)
        
        self._log(f"Found {len(pins)} initial pins from search")
        
        # Get pagination bookmark
        bookmark = None
        search_resource = resources.get("BaseSearchResource", {})
        for key, value in search_resource.items():
            if isinstance(value, dict):
                bookmark = value.get("nextBookmark")
                if bookmark:
                    break
        
        # Continue fetching more pins
        page = 1
        max_pages = (num // 25) + 10
        
        while len(pins) < num and bookmark and bookmark != "-end-" and page < max_pages:
            page += 1
            self._log(f"Fetching page {page}...")
            
            options = {
                "query": query,
                "redux_normalize_feed": True,
                "rs": "typed",
                "scope": "pins",
                "source_url": f"/search/pins/?q={quote(query)}",
                "page_size": 25,
            }
            
            api_response = self._make_api_request("BaseSearchResource/get", options, bookmark)
            
            if not api_response:
                break
            
            resource_response = api_response.get("resource_response", {})
            data = resource_response.get("data", {})
            results = data.get("results", [])
            
            if not results:
                break
            
            for item in results:
                if len(pins) >= num:
                    break
                
                pin = self._parse_pin(item)
                if pin:
                    if any(p.id == pin.id for p in pins):
                        continue
                    if min_resolution:
                        min_w, min_h = min_resolution
                        if pin.width < min_w or pin.height < min_h:
                            continue
                    pins.append(pin)
            
            bookmark = resource_response.get("bookmark")
            time.sleep(self.delay)
        
        return pins[:num]
    
    def get_pin(self, pin_id: str) -> Optional[PinMedia]:
        """Get a single pin by ID."""
        
        self._log(f"Fetching pin: {pin_id}")
        
        # Fetch pin page
        url = f"{self.BASE_URL}/pin/{pin_id}/"
        
        try:
            response = self.client.get(url)
            if response.status_code != 200:
                self._log(f"Failed to fetch pin page: {response.status_code}")
                return None
        except Exception as e:
            self._log(f"Error fetching pin page: {e}")
            return None
        
        # Extract initial props
        initial_props = self._extract_initial_props(response.text)
        if not initial_props:
            # Fallback to extracting image URL from HTML
            pattern = r'https://i\.pinimg\.com/originals/[a-f0-9/]+\.(jpg|png|gif|webp)'
            match = re.search(pattern, response.text)
            if match:
                return PinMedia(
                    id=pin_id,
                    url=match.group(0),
                    width=0,
                    height=0,
                    alt_text="",
                    is_video=False,
                    video_url=None,
                    original_url=url,
                )
            return None
        
        redux_state = initial_props.get("initialReduxState", {})
        pins_data = redux_state.get("pins", {})
        
        if pin_id in pins_data:
            return self._parse_pin(pins_data[pin_id])
        
        # Try to find the pin in any available data
        for pid, pin_data in pins_data.items():
            pin = self._parse_pin(pin_data)
            if pin:
                return pin
        
        return None
    
    def get_user_boards(self, username: str) -> List[Dict[str, str]]:
        """Get list of boards for a user."""
        
        self._log(f"Fetching boards for: {username}")
        
        # Fetch user profile page
        url = f"{self.BASE_URL}/{username}/"
        
        try:
            response = self.client.get(url)
            if response.status_code != 200:
                self._log(f"Failed to fetch user page: {response.status_code}")
                return []
        except Exception as e:
            self._log(f"Error fetching user page: {e}")
            return []
        
        # Extract initial props
        initial_props = self._extract_initial_props(response.text)
        if not initial_props:
            self._log("Failed to extract initial props")
            return []
        
        redux_state = initial_props.get("initialReduxState", {})
        boards_data = redux_state.get("boards", {})
        resources = redux_state.get("resources", {})
        
        # Parse initial boards
        boards = []
        for board_id, board_data in boards_data.items():
            board_name = board_data.get("name", "")
            board_url = board_data.get("url", "")
            pin_count = board_data.get("pin_count", 0)
            
            if board_name and board_url:
                boards.append({
                    "name": board_name,
                    "url": f"{self.BASE_URL}{board_url}",
                    "pin_count": pin_count,
                })
        
        self._log(f"Found {len(boards)} initial boards")
        
        # Get pagination bookmark
        bookmark = None
        boards_resource = resources.get("BoardsResource", {})
        for key, value in boards_resource.items():
            if isinstance(value, dict):
                bookmark = value.get("nextBookmark")
                if bookmark:
                    break
        
        # Continue fetching more boards
        page = 1
        max_pages = 10
        
        while bookmark and bookmark != "-end-" and page < max_pages:
            page += 1
            self._log(f"Fetching boards page {page}...")
            
            options = {
                "field_set_key": "profile_grid_item",
                "filter_stories": False,
                "page_size": 25,
                "privacy_filter": "all",
                "sort": "last_pinned_to",
                "username": username,
                "source_url": f"/{username}/",
            }
            
            api_response = self._make_api_request("BoardsResource/get", options, bookmark)
            
            if not api_response:
                break
            
            resource_response = api_response.get("resource_response", {})
            data = resource_response.get("data", [])
            
            if not data:
                break
            
            for item in data:
                board_name = item.get("name", "")
                board_url = item.get("url", "")
                pin_count = item.get("pin_count", 0)
                
                if board_name and board_url:
                    # Check for duplicates
                    if not any(b["name"] == board_name for b in boards):
                        boards.append({
                            "name": board_name,
                            "url": f"{self.BASE_URL}{board_url}",
                            "pin_count": pin_count,
                        })
            
            bookmark = resource_response.get("bookmark")
            time.sleep(self.delay)
        
        return boards
    
    def close(self):
        """Close the HTTP client."""
        self.client.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, *args):
        self.close()
